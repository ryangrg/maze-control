"""Nightly upload of the rig's data to Box, with a checked delete of each local file.

    python -m mazecontrol.upload            (from the Ubuntu folder; started by a timer)

The run is separate from the control program. local_config.json names what goes where:

    "upload_remotes": {"Session Data/LGT Data": "<rclone remote>:<folder>", ...}

Each key is a folder inside the data folder (mazecontrol/storage.py). Every file or folder
directly inside it is one item, copied to the remote folder under its own name. A folder
with no entry is not uploaded, and the report says so.

For each item the run:

1. leaves it alone if any of its files changed in the last 'upload_min_age_minutes', because
   a session may still be writing it;
2. copies it with `rclone copy`, which never deletes anything on Box;
3. asks Box for the SHA-1 hash of each file it now holds, computes the same hash of the
   local file, and deletes the local file only when the two are equal.

A file that is missing on Box, whose hash differs, or that could not be checked stays where
it is and is tried again on the next run. A database file is never deleted. Each run writes
a report (JSON) to 'Upload Reports/pending' in the data folder. mazecontrol/upload_report.py
shows the pending reports in a window until a user presses Ok.

Sessions that were recorded to the backup folder ('backup_data_dir') are uploaded and removed
in the same way, with the same 'upload_remotes'. The report lists them with the prefix
BACKUP_PREFIX. When the backup drive is not connected, the report says that it was skipped.
"""

import contextlib
import datetime
import fcntl
import getpass
import hashlib
import json
import logging
import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from typing import Any

from mazecontrol import storage

log = logging.getLogger('maze.upload')

DEFAULT_MIN_AGE_MINUTES = 60.0
DEFAULT_RCLONE = 'rclone'
NEVER_DELETED = ('.db', '.sqlite', '.sqlite3')
PENDING = 'pending'
ACKNOWLEDGED = 'acknowledged'
LOCK_FILE = 'upload.lock'
HASH_BLOCK = 1 << 20
SECONDS_PER_MINUTE = 60
TIME_FORMAT = '%Y-%m-%d %H:%M:%S'

DELETED = 'deleted'
KEPT = 'kept'
REASON_OPEN = 'changed {minutes:.0f} min ago, so it may still be in use; tried again next run'
REASON_COPY_FAILED = 'the copy to Box failed: {error}'
REASON_LIST_FAILED = 'Box could not be asked for its hashes: {error}'
REASON_MISSING = 'not found on Box after the copy'
REASON_NO_HASH = 'Box gave no SHA-1 hash for the file'
REASON_DIFFERENT = 'the hash on Box differs from the local file'
REASON_CHANGED = 'the local file changed while it was being checked'
REASON_DATABASE = 'a database is never deleted (its copy on Box is confirmed)'
REASON_NO_REMOTE = 'no Box folder is set for this folder (upload_remotes in local_config.json)'
BACKUP_PREFIX = 'backup drive: '
BACKUP_NOT_CONNECTED = 'The backup drive was not connected, so nothing on it was uploaded.'

# A stand-in for the test of this module: called after an item is copied and before its
# hashes are read, with the item's remote folder or file.
AfterCopy = Callable[[str], None]


def sha1_of(path: str) -> str:
    """Compute the SHA-1 hash of a file's contents.

    Args:
        path: The file to read.

    Returns:
        The hash as lowercase hexadecimal, the form rclone reports.
    """
    digest = hashlib.sha1(usedforsecurity=False)
    with open(path, 'rb') as file:
        while block := file.read(HASH_BLOCK):
            digest.update(block)
    return digest.hexdigest()


def _rclone(config: dict[str, Any], *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run rclone and return the finished process; a failure is in its return code."""
    command = [config.get('rclone') or DEFAULT_RCLONE, *arguments]
    return subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603 (no shell; the program is named in the local config)


def _last_line(text: str) -> str:
    """Return the last line of a program's error output that is not empty."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else 'no error text'


def _files_of(item: str) -> list[str]:
    """List the files of an item: the item itself, or every file below the folder."""
    if os.path.isfile(item):
        return [item]
    found: list[str] = []
    for folder, _folders, names in os.walk(item):
        found.extend(os.path.join(folder, name) for name in names)
    return sorted(found)


def _remote_hashes(config: dict[str, Any], remote: str, is_file: bool) -> dict[str, str] | str:
    """Read the SHA-1 hash of each file Box holds for one item.

    Args:
        config: The settings from local_config.load().
        remote: The item's folder or file on Box, as rclone names it.
        is_file: True when the item is one file.

    Returns:
        The hashes by path relative to the item ('' for a file item), or the error text
        when Box could not be read.
    """
    arguments = ['lsjson', '--hash', '--hash-type', 'sha1', '--files-only']
    done = _rclone(config, *arguments, *([] if is_file else ['-R']), remote)
    if done.returncode != 0:
        return _last_line(done.stderr)
    try:
        entries = json.loads(done.stdout)
    except json.JSONDecodeError as error:
        return f'unreadable answer ({error})'
    return {
        ('' if is_file else entry['Path']): (entry.get('Hashes') or {}).get('sha1', '')
        for entry in entries
    }


def _check_and_delete(path: str, relative: str, hashes: dict[str, str]) -> tuple[str, str]:
    """Delete one local file if Box holds an identical copy.

    Args:
        path: The local file.
        relative: Its path relative to the item, as Box lists it.
        hashes: The hashes Box reported for the item.

    Returns:
        The outcome (DELETED or KEPT) and, for a kept file, the reason.
    """
    if relative not in hashes:
        return KEPT, REASON_MISSING
    if not hashes[relative]:
        return KEPT, REASON_NO_HASH
    before = os.stat(path)
    if sha1_of(path) != hashes[relative].lower():
        return KEPT, REASON_DIFFERENT
    after = os.stat(path)
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        return KEPT, REASON_CHANGED
    if path.lower().endswith(NEVER_DELETED):
        return KEPT, REASON_DATABASE
    os.remove(path)
    return DELETED, ''


def _remove_empty_folders(item: str) -> None:
    """Remove an item's folders that hold nothing any more, the item's own folder last."""
    if not os.path.isdir(item):
        return
    for folder, _folders, _names in os.walk(item, topdown=False):
        with contextlib.suppress(OSError):  # not empty: a file was kept
            os.rmdir(folder)


def _upload_item(
    config: dict[str, Any], item: str, remote: str, now: float, after_copy: AfterCopy | None
) -> list[dict[str, Any]]:
    """Upload one item, check each of its files against Box and delete the confirmed ones.

    Args:
        config: The settings from local_config.load().
        item: The local file or folder.
        remote: The item's file or folder on Box, as rclone names it.
        now: The run's start, in seconds since the epoch.
        after_copy: Called between the copy and the check; used by the test only.

    Returns:
        One entry for each of the item's files: its path, size, outcome and reason.
    """
    is_file = os.path.isfile(item)
    files = _files_of(item)
    entries: list[dict[str, Any]] = [
        {'path': path, 'bytes': os.path.getsize(path), 'outcome': KEPT, 'reason': ''}
        for path in files
    ]

    def all_kept(reason: str) -> list[dict[str, Any]]:
        for entry in entries:
            entry['reason'] = reason
        return entries

    if not files:
        _remove_empty_folders(item)
        return []
    minutes = (now - max(os.path.getmtime(path) for path in files)) / SECONDS_PER_MINUTE
    min_age = config.get('upload_min_age_minutes')
    if minutes < (DEFAULT_MIN_AGE_MINUTES if min_age is None else float(min_age)):
        return all_kept(REASON_OPEN.format(minutes=max(minutes, 0)))

    copied = _rclone(config, 'copyto' if is_file else 'copy', item, remote)
    if copied.returncode != 0:
        return all_kept(REASON_COPY_FAILED.format(error=_last_line(copied.stderr)))
    if after_copy is not None:
        after_copy(remote)
    hashes = _remote_hashes(config, remote, is_file)
    if isinstance(hashes, str):
        return all_kept(REASON_LIST_FAILED.format(error=hashes))

    for entry in entries:
        relative = '' if is_file else os.path.relpath(entry['path'], item).replace(os.sep, '/')
        try:
            entry['outcome'], entry['reason'] = _check_and_delete(entry['path'], relative, hashes)
        except OSError as error:
            entry['reason'] = f'could not be checked or deleted: {error}'
        entry['on_box'] = entry['outcome'] == DELETED or entry['reason'] == REASON_DATABASE
    _remove_empty_folders(item)
    return entries


def _backup(config: dict[str, Any]) -> tuple[str | None, str | None]:
    """Find the backup folder, if the run can upload from it.

    Args:
        config: The settings from local_config.load().

    Returns:
        The backup folder when it is set and exists on a connected drive, else None; and
        a note for the report when it is set but its drive is not connected.
    """
    root = storage.backup_root(config)
    if root is None:
        return None, None
    if config.get('backup_data_mount'):
        mount = os.path.abspath(os.path.expanduser(config['backup_data_mount']))
        if not os.path.ismount(mount) or os.path.commonpath([mount, root]) != mount:
            return None, BACKUP_NOT_CONNECTED
    return (root if os.path.isdir(root) else None), None


def _items(config: dict[str, Any], root: str) -> Iterator[tuple[str, str | None]]:
    """Yield each item of the data folder, or of the backup folder, with its place on Box.

    Args:
        config: The settings from local_config.load().
        root: The data folder or the backup folder.

    Yields:
        The item's local path, and its file or folder on Box. The second is None for the
        contents of a folder that has no entry in 'upload_remotes'.
    """
    remotes = {
        os.path.normpath(os.path.join(root, key)): str(value).rstrip('/')
        for key, value in (config.get('upload_remotes') or {}).items()
    }
    for folder, remote in sorted(remotes.items()):
        if os.path.isdir(folder):
            for name in sorted(os.listdir(folder)):
                yield os.path.join(folder, name), f'{remote}/{name}'
    reports = storage.upload_reports(config)
    for folder, folders, names in os.walk(root):
        if folder in remotes or folder == reports:
            folders[:] = []
            continue
        for name in sorted(names):
            yield os.path.join(folder, name), None


@contextlib.contextmanager
def _single_run(reports: str) -> Iterator[bool]:
    """Hold the lock that keeps two runs from working on the same files.

    Args:
        reports: The reports folder, which holds the lock file.

    Yields:
        True when this run holds the lock, False when another run does.
    """
    with open(os.path.join(reports, LOCK_FILE), 'w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True


def run(config: dict[str, Any], after_copy: AfterCopy | None = None) -> str | None:
    """Upload the data folder, delete what Box confirms and write the run's report.

    Args:
        config: The settings from local_config.load().
        after_copy: Called between an item's copy and its check; used by the test only.

    Returns:
        The path of the report, or None when another run was already working.
    """
    root = storage.data_root(config)
    reports = storage.upload_reports(config)
    os.makedirs(os.path.join(reports, PENDING), exist_ok=True)
    os.makedirs(os.path.join(reports, ACKNOWLEDGED), exist_ok=True)
    started = time.time()
    free_before = storage.free_gb(root)
    backup, backup_note = _backup(config)
    if backup_note:
        log.warning(backup_note)
    files: list[dict[str, Any]] = []
    with _single_run(reports) as alone:
        if not alone:
            log.warning('another upload is running; this run did nothing')
            return None
        for folder, prefix in ((root, ''), (backup, BACKUP_PREFIX)):
            if folder is None:
                continue
            found: list[dict[str, Any]] = []
            for item, remote in _items(config, folder):
                if remote is None:
                    found.append(
                        {
                            'path': item,
                            'bytes': os.path.getsize(item),
                            'outcome': KEPT,
                            'reason': REASON_NO_REMOTE,
                        }
                    )
                    continue
                log.info('uploading %s', item)
                found.extend(_upload_item(config, item, remote, started, after_copy))
            for entry in found:
                entry['path'] = prefix + os.path.relpath(entry['path'], folder)
            files.extend(found)

    for entry in files:
        if entry['outcome'] == KEPT:
            log.warning('kept %s: %s', entry['path'], entry['reason'])
    deleted = [entry for entry in files if entry['outcome'] == DELETED]
    kept = [entry for entry in files if entry['outcome'] == KEPT]
    report = {
        'started': time.strftime(TIME_FORMAT, time.localtime(started)),
        'finished': time.strftime(TIME_FORMAT),
        'data_folder': root,
        'run_by': getpass.getuser(),
        'no_remotes': not config.get('upload_remotes'),
        'files_deleted': len(deleted),
        'gb_deleted': sum(entry['bytes'] for entry in deleted) / storage.BYTES_PER_GB,
        'files_kept': len(kept),
        'gb_kept': sum(entry['bytes'] for entry in kept) / storage.BYTES_PER_GB,
        'free_gb_before': free_before,
        'free_gb_after': storage.free_gb(root),
        'min_free_gb': storage.min_free_gb(config),
        'backup_folder': backup,
        'backup_note': backup_note,
        'files': files,
    }
    stamp = datetime.datetime.fromtimestamp(started).strftime('%Y%m%d_%H%M%S')
    path = os.path.join(reports, PENDING, f'upload_{stamp}.json')
    with open(path + '.part', 'w') as file:
        json.dump(report, file, indent=1)
    os.replace(path + '.part', path)
    log.info('%d files deleted, %d kept; report %s', len(deleted), len(kept), path)
    return path


def main() -> None:
    """Run the upload with the rig's settings, then open the report window if it can."""
    import local_config
    import sim

    if sim.enabled():
        sys.exit('The upload does not run in simulation mode (MAZE_CONTROL_SIM is set).')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    config = local_config.load()
    if problem := storage.mount_problem(config):
        # no report is written: its folder is on the drive that is missing
        sys.exit('The upload did not run. ' + problem.split('\n')[0])
    path = run(config)
    if path and '--no-window' not in sys.argv and os.environ.get('DISPLAY'):
        subprocess.Popen(  # noqa: S603 (this package, with this interpreter)
            [sys.executable, '-m', 'mazecontrol.upload_report'], start_new_session=True
        )


if __name__ == '__main__':
    main()
