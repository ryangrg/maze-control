"""Write a backup onto a disk image and compare the result. Runs as root in a container.

Started by checks/card_writer_check.sh, never directly: it makes and mounts loop devices.
The archives are made with backup.py's own tar command, from a small tree that has what a
Pi's files have: owners, modes, links, a program with file capabilities and long names.
"""

import datetime
import hashlib
import json
import os
import subprocess
import sys

sys.path.insert(0, '/code')
from pi_cards import backup, write_card

IMAGE_BYTES = 2_000_000_000
BOOT, ROOT = '/work/boot', '/work/root'
FOLDER, IMAGE = '/work/backup', '/work/card.img'


def sh(script: str) -> str:
    """Run a script and return its output."""
    done = subprocess.run(['bash', '-ec', script], capture_output=True, text=True, check=False)
    assert done.returncode == 0, (script, done.stderr)
    return done.stdout.strip()


def make_source() -> None:
    """Make the two trees that stand for a Pi's partitions."""
    sh(f"""
    mkdir -p {BOOT}/overlays {ROOT}/etc {ROOT}/home/pi {ROOT}/usr/bin {ROOT}/tmp {ROOT}/var {FOLDER}
    echo "root=PARTUUID=b05a942c-02" > {BOOT}/cmdline.txt
    head -c 3000000 /dev/urandom > {BOOT}/kernel8.img
    echo x > {BOOT}/overlays/a-long-overlay-file-name.dtbo
    echo "PARTUUID=b05a942c-02 / ext4 defaults 0 1" > {ROOT}/etc/fstab
    echo secret > {ROOT}/etc/shadow; chmod 640 {ROOT}/etc/shadow; chown 0:42 {ROOT}/etc/shadow
    head -c 60000000 /dev/urandom > {ROOT}/home/pi/data.bin
    chown -R 1000:1000 {ROOT}/home/pi; chmod 1777 {ROOT}/tmp
    cp /bin/ls {ROOT}/usr/bin/tool; chmod 4755 {ROOT}/usr/bin/tool
    cp /bin/ls {ROOT}/usr/bin/ping; setcap cap_net_raw+ep {ROOT}/usr/bin/ping
    ln {ROOT}/usr/bin/tool {ROOT}/usr/bin/tool2; ln -s tool {ROOT}/usr/bin/link
    mknod {ROOT}/etc/node c 1 3; touch -d 2020-01-01 {ROOT}/etc/fstab
    touch "{ROOT}/home/pi/a name with spaces é"
    echo swap > {ROOT}/var/swap; echo junk > {ROOT}/tmp/junk
    """)


def make_backup() -> None:
    """Archive the trees with the backup's own command, and write the manifest."""
    archives = {}
    for part, tree in {'boot': BOOT, 'root': ROOT}.items():
        path = f'{FOLDER}/{part}.tar.gz'
        with open(path, 'wb') as file:
            done = subprocess.run(
                ['bash', '-c', backup.ARCHIVE.format(mount=tree)],
                stdout=file,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
        assert done.stderr.strip() == 'STATUS 0 0', done.stderr
        backup.check_archive(path, backup.MARKERS[part])
        with open(path, 'rb') as file:
            data = file.read()
        archives[part] = {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}
    manifest = {
        'created': datetime.datetime.now().isoformat(),
        'label_id': '0xb05a942c',
        'boot_start': 8192,
        'boot_sectors': 524288,
        'root_start': 532480,
        'root_used': 70_000_000,
        'archives': archives,
    }
    with open(f'{FOLDER}/manifest.json', 'w') as file:
        json.dump(manifest, file)


def refuses(kind: type, words: str, action, *arguments) -> None:
    """Check that an action fails in the expected way."""
    try:
        action(*arguments)
    except write_card.CardError as error:
        assert type(error) is kind and words in str(error), repr(error)
        print('ok, refused:', str(error)[:110])
    else:
        raise AssertionError(f'no error: {words}')


def quiet(*_: object) -> None:
    """Take a progress report and drop it."""


def main() -> None:
    """Write the image, check it, then damage the parts one at a time."""
    make_source()
    make_backup()
    sh(f'truncate -s {IMAGE_BYTES} {IMAGE}')
    loop = sh(f'losetup --find --show --partscan {IMAGE}')
    try:
        card = write_card.Card(loop, IMAGE_BYTES, 'image', '', ())
        # refusals come first, and must leave the image untouched
        refuses(
            write_card.RefusedError,
            'too small',
            write_card.write,
            card._replace(size=500_000_000),
            FOLDER,
            quiet,
        )
        sh(
            f'cp {FOLDER}/root.tar.gz /work/good; printf x | '
            f'dd of={FOLDER}/root.tar.gz bs=1 seek=5000 conv=notrunc'
        )
        refuses(write_card.RefusedError, 'damaged', write_card.write, card, FOLDER, quiet)
        sh(f'cp /work/good {FOLDER}/root.tar.gz')
        assert int(sh(f'du -B1 {IMAGE} | cut -f1')) == 0, 'the image was touched'
        refuses(
            write_card.RefusedError,
            'no longer the card',
            write_card.find_card,
            loop,
            IMAGE_BYTES,
            '',
        )  # a loop device is never offered as a card

        steps = []
        write_card.write(card, FOLDER, lambda percent, text: steps.append((text, percent)))
        assert steps[-1] == ('Comparing the root files', 100), steps[-1]
        boot, root = write_card.partition_paths(loop)
        table = sh(f'sfdisk -d {loop}')
        assert 'label-id: 0xb05a942c' in table and '532480' in table, table
        assert sh(f'blkid -s PARTUUID -o value {root}') == 'b05a942c-02'
        # an independent comparison, straight from the source tree
        with write_card.mounted(root, 'ro') as target:
            # a folder's link count depends on the kind of filesystem, so only files show theirs
            listing = (
                'find . -path ./lost+found -prune -o ! -path ./var/swap ! -path ./tmp/junk '
                "! -path . ! -path ./var ! -path ./tmp -printf '%p %y %m %U %G %l %T@ ' "
                "\\( -type d -printf '\\n' -o -printf '%n\\n' \\) | sort"
            )
            mine, theirs = sh(f'cd {target}; {listing}'), sh(f'cd {ROOT}; {listing}')
            assert mine == theirs, (mine, theirs)
            assert 'cap_net_raw' in sh(f'getcap {target}/usr/bin/ping')
            assert not os.path.exists(f'{target}/var/swap')
            sh(f'cmp {target}/home/pi/data.bin {ROOT}/home/pi/data.bin')
        print('ok, written and equal')

        # one changed byte on the card must be found
        with write_card.mounted(root, 'rw') as target:
            sh(
                f'f={target}/home/pi/data.bin; touch -r $f /work/time; '
                f'printf zz | dd of=$f bs=1 seek=33000000 conv=notrunc; touch -r /work/time $f'
            )
        refuses(
            write_card.CardError,
            'does not match',
            write_card.compare_files,
            FOLDER,
            'root',
            root,
            quiet,
        )
        with write_card.mounted(boot, 'rw') as target:
            os.remove(f'{target}/kernel8.img')
        refuses(
            write_card.CardError,
            'does not match',
            write_card.compare_files,
            FOLDER,
            'boot',
            boot,
            quiet,
        )
        # writing over a used card must give a good card again
        write_card.write(card, FOLDER, quiet)
        print('ok, written again')
    finally:
        sh(f'losetup -d {loop}')
    print('card writer check passed')


if __name__ == '__main__':
    main()
