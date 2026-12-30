"""Write a backup onto an SD card and compare the card with the backup.

    pkexec python -I write_card.py --backup FOLDER --device /dev/sdX --bytes SIZE --serial TEXT

This part needs the administrator's rights, so it is a program of its own that uses only
Python's standard library. The window (app.py) starts it. It ERASES the device.

Only a card in a USB reader is accepted: a removable USB disk below MAX_BYTES with nothing of
it mounted outside the desktop's folders for removable media. The size and the serial number
the user saw must still match, so a card or a drive that took the same name meanwhile is
refused. The backup's checksums are checked before anything is erased.

The new partitions keep the old disk identifier, because the Pi's start-up files find the
partitions by it. The main partition takes the rest of the card, whatever its size.

Progress goes to standard output as lines 'PROGRESS <percent> <text>'. The last line is
'DONE', 'REFUSED <text>' (nothing was erased) or 'ERROR <text>' (the card is not usable).
"""

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from typing import IO, Any, NamedTuple

MANIFEST = 'manifest.json'
MAX_BYTES = 300_000_000_000  # larger than any card in use, smaller than the data drives
SECTOR = 512
CHUNK = 4 << 20
SPARE_SHARE = 1.1  # the filesystem's own tables, on top of the files
SPARE_BYTES = 500_000_000  # room for the Pi's swap file and its logs
MEDIA = ('/media/', '/run/media/')
LABEL_ID = re.compile(r'0x[0-9a-f]{1,8}')
NODE_WAIT = 10.0  # seconds for the new partitions to appear
BLKFLSBUF = 0x1261  # linux/fs.h: drop the device's cached blocks, so reads come from the card
TAR_DIFFERS = 1  # tar --compare's exit status when a file differs
SHOWN = 5
# The start-up partition's filesystem has no owners or modes and keeps times to 2 seconds
FAT_DIFFERENCES = ('Mod time differs', 'Mode differs', 'Uid differs', 'Gid differs')
ARCHIVES = ('boot', 'root')
Report = Callable[[int, str], None]


class CardError(Exception):
    """The card was not written, or does not match. The message is written for the user."""


class RefusedError(CardError):
    """The work was refused before anything was erased, so the card is unchanged."""


class Card(NamedTuple):
    """A card in a USB reader.

    Attributes:
        device: The path of the whole device.
        size: Its size in bytes.
        name: The reader's maker and model.
        serial: The reader's serial number, or ''.
        mounts: The folders its partitions are mounted at.
    """

    device: str
    size: int
    name: str
    serial: str
    mounts: tuple[str, ...]


def run(command: list[str], text: str | None = None) -> str:
    """Run a command to its end.

    Args:
        command: The argument list.
        text: Text for its standard input.

    Returns:
        Its output.

    Raises:
        CardError: It failed.
    """
    done = subprocess.run(command, input=text, capture_output=True, text=True, check=False)  # noqa: S603 (no shell; fixed programs)
    if done.returncode:
        raise CardError(f'{command[0]} failed: {done.stderr.strip()[-300:]}')
    return done.stdout


def cards_in(listing: dict[str, Any]) -> list[Card]:
    """Pick the cards that may be written from a listing of all drives.

    Args:
        listing: The output of lsblk, as list_cards() asks for it.

    Returns:
        The cards. The computer's own drives and external hard disks are never among them.
    """
    found = []
    for disk in listing['blockdevices']:
        parts = [disk, *(disk.get('children') or [])]
        mounts = tuple(part['mountpoint'] for part in parts if part.get('mountpoint'))
        size = int(disk['size'] or 0)
        usable = disk['type'] == 'disk' and disk['tran'] == 'usb' and disk['rm'] and not disk['ro']
        if usable and 0 < size <= MAX_BYTES and all(item.startswith(MEDIA) for item in mounts):
            name = ' '.join(f'{disk["vendor"] or ""} {disk["model"] or ""}'.split())
            serial = disk['serial'] or ''
            found.append(Card(f'/dev/{disk["name"]}', size, name or 'USB reader', serial, mounts))
    return found


def list_cards() -> list[Card]:
    """List the cards that are plugged in now.

    Returns:
        The cards from cards_in().
    """
    columns = 'NAME,SIZE,TYPE,TRAN,RM,RO,VENDOR,MODEL,SERIAL,MOUNTPOINT'
    return cards_in(json.loads(run(['lsblk', '--json', '--bytes', '--output', columns])))


def needed_bytes(manifest: dict[str, Any]) -> int:
    """Tell how large a card must be for a backup.

    Args:
        manifest: The backup's manifest.

    Returns:
        The smallest size in bytes.
    """
    start = int(manifest['root_start']) * SECTOR
    return start + int(int(manifest['root_used']) * SPARE_SHARE) + SPARE_BYTES


def read_manifest(folder: str) -> dict[str, Any]:
    """Read a backup's manifest and check the values that reach the partitioning program.

    Args:
        folder: The backup's folder.

    Returns:
        The manifest.

    Raises:
        RefusedError: The manifest is missing or not usable.
    """
    try:
        with open(os.path.join(folder, MANIFEST)) as file:
            manifest: dict[str, Any] = json.load(file)
        for name in ('boot_start', 'boot_sectors', 'root_start', 'root_used'):
            manifest[name] = int(manifest[name])
        if not LABEL_ID.fullmatch(manifest['label_id']) or not set(ARCHIVES) <= set(
            manifest['archives']
        ):
            raise ValueError(folder)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise RefusedError('the backup has no usable manifest') from error
    return manifest


def check_sums(folder: str, manifest: dict[str, Any], report: Report) -> None:
    """Compare the archives with the checksums taken when the backup was made.

    Args:
        folder: The backup's folder.
        manifest: Its manifest.
        report: Receives the progress.

    Raises:
        RefusedError: An archive has changed.
    """
    total = sum(manifest['archives'][part]['bytes'] for part in ARCHIVES)
    done = 0
    for part in ARCHIVES:
        digest = hashlib.sha256()
        with open(os.path.join(folder, f'{part}.tar.gz'), 'rb') as file:
            while chunk := file.read(CHUNK):
                digest.update(chunk)
                done += len(chunk)
                report(min(100, 100 * done // total), 'Checking the backup')
        if digest.hexdigest() != manifest['archives'][part]['sha256']:
            raise RefusedError(
                f'the backup is damaged: {part}.tar.gz has changed since it was made'
            )


def partition_paths(device: str) -> tuple[str, str]:
    """Return the paths of a device's first two partitions.

    Args:
        device: The path of the whole device.

    Returns:
        The start-up partition and the main partition.
    """
    base = f'{device}p' if device[-1].isdigit() else device
    return f'{base}1', f'{base}2'


def make_partitions(device: str, manifest: dict[str, Any]) -> None:
    """Erase the device and make the two empty partitions of a Raspberry Pi card.

    Args:
        device: The path of the whole device.
        manifest: The backup's manifest.

    Raises:
        CardError: A step failed.
    """
    table = (
        f'label: dos\nlabel-id: {manifest["label_id"]}\nunit: sectors\n'
        f'start={manifest["boot_start"]}, size={manifest["boot_sectors"]}, type=c\n'
        f'start={manifest["root_start"]}, type=83\n'
    )
    run(['sfdisk', '--quiet', '--wipe', 'always', '--wipe-partitions', 'always', device], table)
    boot, root = partition_paths(device)
    limit = time.monotonic() + NODE_WAIT
    while not (os.path.exists(boot) and os.path.exists(root)):
        if time.monotonic() > limit:
            raise CardError('the new partitions did not appear; take the card out and try again')
        time.sleep(0.2)
    run(['mkfs.vfat', '-F', '32', '-n', 'boot', boot])
    run(['mkfs.ext4', '-F', '-q', '-L', 'rootfs', root])


@contextlib.contextmanager
def mounted(partition: str, options: str) -> Iterator[str]:
    """Mount a partition in a folder of its own for the length of a with block.

    Args:
        partition: The path of the partition.
        options: The mount options.

    Yields:
        The folder.
    """
    folder = tempfile.mkdtemp(prefix='pi-card-')
    try:
        run(['mount', '-o', options, partition, folder])
        try:
            yield folder
        finally:
            run(['umount', folder])  # returns after everything is written
    finally:
        os.rmdir(folder)


def feed(archive: str, command: list[str], output: IO[bytes], report: Callable[[int], None]) -> int:
    """Give an archive to a command's standard input.

    Args:
        archive: The path of the archive.
        command: The argument list.
        output: The file that takes everything the command prints.
        report: Receives the percentage of the archive that was read.

    Returns:
        The command's exit status.
    """
    size, done = os.path.getsize(archive), 0
    environment = {**os.environ, 'LC_ALL': 'C'}
    process = subprocess.Popen(  # noqa: S603 (no shell; tar with fixed arguments)
        command, stdin=subprocess.PIPE, stdout=output, stderr=output, env=environment
    )
    if process.stdin is None:
        raise CardError('tar has no input')
    with open(archive, 'rb') as file, contextlib.suppress(BrokenPipeError):
        while chunk := file.read(CHUNK):
            process.stdin.write(chunk)
            done += len(chunk)
            report(100 * done // size)
    with contextlib.suppress(BrokenPipeError):
        process.stdin.close()
    return process.wait()


def tar_command(action: str, part: str, folder: str) -> list[str]:
    """Build the tar command that extracts or compares one partition.

    Args:
        action: '--extract' or '--compare'.
        part: 'boot' or 'root'.
        folder: Where the partition is mounted.

    Returns:
        The command, which reads the archive from its standard input.
    """
    command = ['tar', action, '--gzip', '--file=-', f'--directory={folder}', '--numeric-owner']
    if part == 'root':
        return [*command, '--acls', '--xattrs', '--xattrs-include=*', '--same-permissions']
    return [*command, '--no-same-owner', '--no-same-permissions']


def copy_files(folder: str, part: str, partition: str, report: Callable[[int], None]) -> None:
    """Extract one archive onto its partition.

    Args:
        folder: The backup's folder.
        part: 'boot' or 'root'.
        partition: The path of the partition.
        report: Receives the percentage.

    Raises:
        CardError: tar failed, for example because the card is full or broken.
    """
    archive = os.path.join(folder, f'{part}.tar.gz')
    with tempfile.TemporaryFile() as output, mounted(partition, 'rw') as target:
        code = feed(archive, tar_command('--extract', part, target), output, report)
        if code:
            raise CardError(f'copying the files failed: {last_lines(output)}')
        report(100)


def last_lines(output: IO[bytes]) -> str:
    """Return the end of a command's output on one line.

    Args:
        output: The file that took the output.

    Returns:
        Up to SHOWN lines, joined.
    """
    output.seek(0)
    lines = output.read().decode(errors='replace').splitlines()
    return ' / '.join(lines[-SHOWN:])


def compare_files(folder: str, part: str, partition: str, report: Callable[[int], None]) -> None:
    """Read one partition back and compare every file with the archive.

    Args:
        folder: The backup's folder.
        part: 'boot' or 'root'.
        partition: The path of the partition.
        report: Receives the percentage.

    Raises:
        CardError: A file differs or is missing.
    """
    archive = os.path.join(folder, f'{part}.tar.gz')
    with open(partition, 'rb') as device:
        fcntl.ioctl(device, BLKFLSBUF)
    with tempfile.TemporaryFile() as output, mounted(partition, 'ro') as target:
        code = feed(archive, tar_command('--compare', part, target), output, report)
        output.seek(0)
        lines = output.read().decode(errors='replace').splitlines()
    if part == 'boot':
        lines = [line for line in lines if not line.endswith(FAT_DIFFERENCES)]
    if lines or code > TAR_DIFFERS or (code and part == 'root'):
        shown = ' / '.join(lines[:SHOWN])
        raise CardError(f'the card does not match the backup ({len(lines)} differences): {shown}')


def write(card: Card, folder: str, report: Report) -> None:
    """Erase a card, write a backup onto it and compare the two.

    Args:
        card: The card. The caller has checked that it may be erased.
        folder: The backup's folder.
        report: Receives the percentage of the current step, and the step's name.

    Raises:
        RefusedError: The card is too small or in use, or the backup is damaged. The card
            is unchanged.
        CardError: A later step failed. The card must not be used.
    """
    manifest = read_manifest(folder)
    if card.size < needed_bytes(manifest):
        need = needed_bytes(manifest) / 1e9
        raise RefusedError(f'the card is too small: this backup needs {need:.0f} GB')
    check_sums(folder, manifest, report)
    # While this lock is held, udev leaves the device alone, so the desktop does not mount the
    # new partitions in the middle of the work
    lock = os.open(card.device, os.O_RDONLY)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RefusedError('another program is using the card') from error
        try:
            for mount in card.mounts:
                run(['umount', mount])
        except CardError as error:
            raise RefusedError(f'the card is in use: {error}') from error
        report(0, 'Erasing the card')
        make_partitions(card.device, manifest)
        partitions = dict(zip(ARCHIVES, partition_paths(card.device), strict=True))
        for part, partition in partitions.items():
            copy_files(folder, part, partition, step(report, f'Writing the {part} files'))
        for part, partition in partitions.items():
            compare_files(folder, part, partition, step(report, f'Comparing the {part} files'))
        run(['e2fsck', '-f', '-n', partitions['root']])
        subprocess.run(['eject', card.device], capture_output=True, check=False)  # noqa: S603, S607 (fixed program; a reader that cannot eject is no fault)
    finally:
        os.close(lock)


def step(report: Report, text: str) -> Callable[[int], None]:
    """Bind a step's name to the progress report.

    Args:
        report: Receives the percentage and the name.
        text: The step's name.

    Returns:
        A function that takes the percentage alone.
    """
    return lambda percent: report(percent, text)


def say(line: str) -> None:
    """Send one line to the window.

    Args:
        line: The line.
    """
    sys.stdout.write(line + '\n')
    sys.stdout.flush()


def find_card(device: str, size: int, serial: str) -> Card:
    """Find the card the user chose, and refuse anything else.

    Args:
        device: The path of the device.
        size: The size in bytes the user was shown.
        serial: The serial number the user was shown.

    Returns:
        The card.

    Raises:
        RefusedError: No such card is plugged in now.
    """
    for card in list_cards():
        if (card.device, card.size, card.serial) == (device, size, serial):
            return card
    raise RefusedError(f'{device} is no longer the card you chose')


def main() -> None:
    """Write the backup named on the command line."""
    parser = argparse.ArgumentParser(description='ERASE an SD card and write a Pi backup on it.')
    parser.add_argument('--backup', required=True, help="the backup's folder")
    parser.add_argument('--device', required=True, help='the whole device, such as /dev/sdX')
    parser.add_argument('--bytes', required=True, type=int, help="the device's size")
    parser.add_argument('--serial', default='', help="the device's serial number")
    arguments = parser.parse_args()
    last = ('', -1)

    def report(percent: int, text: str) -> None:
        nonlocal last
        if (text, percent) != last:
            last = (text, percent)
            say(f'PROGRESS {percent} {text}')

    try:
        card = find_card(arguments.device, arguments.bytes, arguments.serial)
        write(card, arguments.backup, report)
    except RefusedError as error:
        say('REFUSED ' + str(error).replace('\n', ' '))
        sys.exit(1)
    except (CardError, OSError) as error:
        say('ERROR ' + str(error).replace('\n', ' '))
        sys.exit(1)
    say('DONE')


if __name__ == '__main__':
    main()
