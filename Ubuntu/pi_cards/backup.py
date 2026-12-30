"""Back up the Raspberry Pis' SD cards over the network, while the Pis run.

    python -m pi_cards.backup [tracker] [display_a] [display_b] [--folder FOLDER]

Run it on the rig from the Ubuntu folder, after any change to a Pi. With no name, all three
Pis are backed up, at the same time. No card leaves its Pi. It refuses to start while a
control program is open or the tracker's script runs, because reading a whole card would
slow the Pi during a session.

A backup is the card's files and its partition numbers, not a copy of the card's blocks. A
block copy of a card in use can catch the filesystem halfway through a change, and it fits
only a card of the same size or larger. Files that change while they are read are copied as
they were at that moment; tar reports them and they are listed in the manifest.

A backup gets its final name only after its archives have been read back in full. The Pis
are only read from. store.py describes the folder, and write_card.py puts a backup on a card.
"""

import argparse
import concurrent.futures
import datetime
import hashlib
import json
import logging
import os
import re
import shlex
import shutil
import subprocess
import sys
from typing import Any

from pi_cards import store

log = logging.getLogger('maze.pi_cards')

SSH = ('ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=15', '-o', 'ServerAliveInterval=15')
FACTS_LIMIT = 60  # seconds
CHUNK = 1 << 20
SECTOR = 512
TAR_CHANGED = 1  # tar's exit status when a file changed while it was read
WARNINGS_KEPT = 50
TRACKING = 'yes'

# Prints one 'name=value' line for each fact, then the partition table
FACTS = r"""
set -e
echo "hostname=$(hostname)"
echo "model=$(tr -d '\0' < /proc/device-tree/model)"
echo "system=$(. /etc/os-release; echo "$PRETTY_NAME")"
echo "root_device=$(findmnt -no SOURCE /)"
echo "boot_device=$(findmnt -no SOURCE /boot)"
echo "root_used=$(df -B1 --output=used / | tail -1 | tr -d ' ')"
echo "boot_used=$(df -B1 --output=used /boot | tail -1 | tr -d ' ')"
if pgrep -f '[M]otionTrack|[m]otion_tracker' > /dev/null
then echo tracking=yes; else echo tracking=no; fi
sudo -n sfdisk -d /dev/mmcblk0
"""
# The last line of the error output carries the exit status of tar and of pigz
ARCHIVE = r"""
sudo -n nice -n 10 tar --create --file=- --directory={mount} --one-file-system \
    --numeric-owner --acls --xattrs --xattrs-include='*' \
    --exclude=./var/swap --exclude='./tmp/*' . | nice -n 10 pigz -1 -p 3
status="${{PIPESTATUS[*]}}"
echo "STATUS $status" >&2
"""
PARTS = {'boot': '/boot', 'root': '/'}
MARKERS = {'boot': './cmdline.txt', 'root': './etc/fstab'}  # a file each archive must hold
DEVICES = {'boot_device': '/dev/mmcblk0p1', 'root_device': '/dev/mmcblk0p2'}
PARTITION = re.compile(r'^/dev/mmcblk0p(\d) : start=\s*(\d+), size=\s*(\d+)', re.MULTILINE)
LABEL = re.compile(r'^label-id: (0x[0-9a-f]+)$', re.MULTILINE)


class BackupError(Exception):
    """A backup could not be made. The message is written for the user."""


def remote(address: str, script: str) -> list[str]:
    """Build the command that runs a script on a Pi.

    Args:
        address: The Pi, as user@host.
        script: The bash script.

    Returns:
        The command as an argument list.
    """
    return [*SSH, address, f'bash -c {shlex.quote(script)}']


def parse_facts(text: str) -> dict[str, Any]:
    """Read the output of the FACTS script.

    Args:
        text: The output.

    Returns:
        The facts by name, with the disk's identifier as 'label_id' and the partitions'
        positions in sectors as 'boot_start', 'boot_sectors' and 'root_start'.

    Raises:
        BackupError: The card is not laid out as a start-up and a main partition.
    """
    lines = (line.partition('=') for line in text.splitlines())
    facts: dict[str, Any] = {name: value for name, _, value in lines if name.isidentifier()}
    label = LABEL.search(text)
    found = {number: (int(start), int(size)) for number, start, size in PARTITION.findall(text)}
    expected = all(facts.get(name) in (device, '/dev/root') for name, device in DEVICES.items())
    if label is None or set(found) != {'1', '2'} or not expected:
        raise BackupError('the card does not have the usual two Raspberry Pi partitions')
    facts['label_id'] = label.group(1)
    facts['boot_start'], facts['boot_sectors'] = found['1']
    facts['root_start'] = found['2'][0]
    return facts


def read_facts(address: str) -> dict[str, Any]:
    """Ask a Pi for its system, its used space and its partition table.

    Args:
        address: The Pi, as user@host.

    Returns:
        The facts from parse_facts().

    Raises:
        BackupError: The Pi did not answer, or its tracker is running.
    """
    try:
        done = subprocess.run(  # noqa: S603 (fixed command, address from the local config)
            remote(address, FACTS), capture_output=True, text=True, timeout=FACTS_LIMIT
        )
    except subprocess.TimeoutExpired as error:
        raise BackupError('the Pi did not answer in time') from error
    if done.returncode:
        raise BackupError(f'could not read the Pi: {done.stderr.strip()[-300:]}')
    facts = parse_facts(done.stdout)
    if facts.pop('tracking') == TRACKING:
        raise BackupError('the tracker is running; try again after the session')
    return facts


def copy_part(address: str, part: str, folder: str) -> tuple[dict[str, Any], list[str]]:
    """Copy one partition's files into an archive.

    Args:
        address: The Pi, as user@host.
        part: A key of PARTS.
        folder: The folder the archive is written to.

    Returns:
        The archive's entry for the manifest (name, checksum, size in bytes), and tar's
        warnings.

    Raises:
        BackupError: The copy stopped, or tar could not read a file.
    """
    name = f'{part}.tar.gz'
    digest, size = hashlib.sha256(), 0
    errors_path = os.path.join(folder, f'{part}.log')
    command = remote(address, ARCHIVE.format(mount=PARTS[part]))
    with open(os.path.join(folder, name), 'wb') as archive, open(errors_path, 'wb') as errors:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors)  # noqa: S603 (as above)
        if process.stdout is None:
            raise BackupError('the copy has no output')
        while chunk := process.stdout.read(CHUNK):
            archive.write(chunk)
            digest.update(chunk)
            size += len(chunk)
        code = process.wait()
        archive.flush()
        os.fsync(archive.fileno())
    with open(errors_path, errors='replace') as file:
        lines = file.read().splitlines()
    os.remove(errors_path)
    status = [line.split()[1:] for line in lines if line.startswith('STATUS ')]
    good = status and int(status[-1][0]) <= TAR_CHANGED and status[-1][1] == '0'
    if code or not good:
        raise BackupError(f'copying {PARTS[part]} failed: {" / ".join(lines[-4:])[-400:]}')
    warnings = [line for line in lines if line.startswith('tar: ')]
    return {'name': name, 'sha256': digest.hexdigest(), 'bytes': size}, warnings


def check_archive(path: str, marker: str) -> int:
    """Read an archive back in full.

    Args:
        path: The archive.
        marker: A file it must hold.

    Returns:
        The number of entries.

    Raises:
        BackupError: The archive is damaged or does not hold the marker.
    """
    count, found = 0, False
    command = ['tar', '--list', '--gzip', '--file', path]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)  # noqa: S603 (fixed command)
    if process.stdout is None:
        raise BackupError('the check has no output')
    for line in process.stdout:
        count += 1
        found = found or line.rstrip(b'\n') == marker.encode()
    if process.wait() or not found:
        raise BackupError(f'{os.path.basename(path)} is damaged or incomplete')
    return count


def back_up(pi: store.Pi, config: dict[str, Any], folder: str) -> str:
    """Make one backup of one Pi, then delete its oldest ones beyond store.KEEP.

    Args:
        pi: The Pi.
        config: The settings, with the Pi's address.
        folder: The folder that holds all backups.

    Returns:
        The path of the new backup.

    Raises:
        BackupError: Nothing was kept, and the older backups are unchanged.
    """
    if not config.get(pi.host_key):
        raise BackupError(f'its address ({pi.host_key}) is not in local_config.json')
    address = f'{pi.user}@{config[pi.host_key]}'
    facts = read_facts(address)
    parent = os.path.join(folder, pi.key)
    os.makedirs(parent, exist_ok=True)
    used = int(facts['root_used']) + int(facts['boot_used'])
    if shutil.disk_usage(parent).free < used:
        raise BackupError(f'not enough room in {folder}: {used / 1e9:.0f} GB could be needed')
    created = datetime.datetime.now()
    final = os.path.join(parent, created.strftime('%Y-%m-%d_%H%M%S'))
    partial = f'{final}.partial'
    os.mkdir(partial, store.PRIVATE)
    try:
        manifest: dict[str, Any] = {
            'pi': pi.key,
            'created': created.isoformat(timespec='seconds'),
            **facts,
            'root_used': int(facts['root_used']),
            'boot_used': int(facts['boot_used']),
            'archives': {},
            'warnings': [],
        }
        for part, marker in MARKERS.items():
            log.info('%s: copying %s', pi.title, PARTS[part])
            entry, warnings = copy_part(address, part, partial)
            entry['entries'] = check_archive(os.path.join(partial, entry['name']), marker)
            manifest['archives'][part] = entry
            manifest['warnings'] += warnings[:WARNINGS_KEPT]
        with open(os.path.join(partial, store.MANIFEST), 'w') as file:
            json.dump(manifest, file, indent=2)
        os.rename(partial, final)
    except BaseException:  # also when the user stops it: half a backup must not stay
        shutil.rmtree(partial, ignore_errors=True)
        raise
    for path in store.remove_old(folder, pi):
        log.info('%s: deleted the old backup %s', pi.title, os.path.basename(path))
    return final


def run(pis: list[store.Pi], config: dict[str, Any], folder: str) -> int:
    """Back up several Pis at the same time.

    Args:
        pis: The Pis.
        config: The settings.
        folder: The folder that holds all backups.

    Returns:
        The number of Pis whose backup failed.
    """
    os.makedirs(folder, store.PRIVATE, exist_ok=True)
    failed = 0
    with concurrent.futures.ThreadPoolExecutor(len(pis)) as pool:
        jobs = {pool.submit(back_up, pi, config, folder): pi for pi in pis}
        for job in concurrent.futures.as_completed(jobs):
            title = jobs[job].title
            try:
                log.info('%s: done, %s', title, job.result())
            except (BackupError, OSError) as error:
                failed += 1
                log.error('%s: FAILED, %s', title, error)
    return failed


def main() -> None:
    """Back up the Pis named on the command line."""
    parser = argparse.ArgumentParser(description="Back up the Raspberry Pis' SD cards.")
    keys = [pi.key for pi in store.PIS]
    parser.add_argument('pis', nargs='*', metavar='pi', help=f'any of {", ".join(keys)}')
    parser.add_argument('--config', default=store.CONFIG_FILE, help='path of local_config.json')
    parser.add_argument('--folder', help=f'backup folder, in place of {store.FOLDER_KEY}')
    arguments = parser.parse_args()
    unknown = set(arguments.pis) - set(keys)
    if unknown:
        parser.error(f'unknown Pi: {", ".join(sorted(unknown))}')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s', stream=sys.stdout)
    if store.control_program_open():
        sys.exit('A control program is open on this computer. Close it, then try again.')
    config = store.load_config(os.path.expanduser(arguments.config))
    pis = [pi for pi in store.PIS if not arguments.pis or pi.key in arguments.pis]
    sys.exit(1 if run(pis, config, store.backup_folder(config, arguments.folder)) else 0)


if __name__ == '__main__':
    main()
