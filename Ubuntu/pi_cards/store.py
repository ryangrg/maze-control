"""Which Raspberry Pis are backed up, and where their backups are kept.

    <folder>/<pi>/<date and time>/manifest.json    what the backup holds, with checksums
    <folder>/<pi>/<date and time>/boot.tar.gz      the files of the start-up partition
    <folder>/<pi>/<date and time>/root.tar.gz      the files of the main partition

The folder is 'pi_backup_dir' in local_config.json. It must be outside the folders that the
nightly upload empties. A backup holds the Pi's keys and password hashes, so the folder is
readable by its owner only.
"""

import json
import os
import re
import shutil
from typing import Any, NamedTuple

from mazecontrol import storage

CODE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(CODE_DIR, 'local_config.json')
FOLDER_KEY = 'pi_backup_dir'
EARLIER_KEY = 'pi_backup_earlier'  # the folders used before, which may still hold backups
DEFAULT_FOLDER = '~/Pi Card Backups'
MANIFEST = 'manifest.json'
PRIVATE = 0o700
KEEP = 3  # backups kept for each Pi

# The control programs, by the start of their file names ('main_ryan .py' has a space)
CONTROL_PROGRAMS = ('main_ryan', 'main_2s2c', 'main_2c2s')
FINISHED_NAME = re.compile(r'\d{4}-\d{2}-\d{2}_\d{6}')


class Pi(NamedTuple):
    """One Raspberry Pi of the maze.

    Attributes:
        key: The name of its folder.
        title: The name shown to the user.
        user: The account the rig logs in to.
        host_key: The key of its address in local_config.json.
    """

    key: str
    title: str
    user: str
    host_key: str


PIS = (
    Pi('tracker', 'Motion tracker', 'raspberrypi-d', 'video_pi_host'),
    Pi('display_a', 'Display A', 'pi', 'display_a_host'),
    Pi('display_b', 'Display B', 'pi', 'display_b_host'),
)


class Backup(NamedTuple):
    """One finished backup.

    Attributes:
        path: Its folder.
        manifest: The contents of its manifest file.
    """

    path: str
    manifest: dict[str, Any]


def load_config(path: str = CONFIG_FILE) -> dict[str, Any]:
    """Read the rig's settings.

    Args:
        path: The path of local_config.json.

    Returns:
        The settings.
    """
    with open(path) as file:
        settings: dict[str, Any] = json.load(file)
    return settings


def backup_folder(config: dict[str, Any], override: str | None = None) -> str:
    """Return the folder that holds all backups.

    Args:
        config: The settings from load_config().
        override: A folder to use in place of the configured one.

    Returns:
        The absolute path. The folder may not exist yet.
    """
    folder = override or config.get(FOLDER_KEY) or DEFAULT_FOLDER
    return os.path.abspath(os.path.expanduser(folder))


def folder_problem(config: dict[str, Any], folder: str) -> str | None:
    """Tell why a folder cannot hold the backups.

    Args:
        config: The settings from load_config().
        folder: The absolute path of the folder.

    Returns:
        A message for the user, or None when the folder can be used.
    """
    if not os.path.isdir(folder) or not os.access(folder, os.W_OK | os.X_OK):
        return 'That folder cannot be written to.'
    for session_folder in (storage.data_root(config), storage.backup_root(config)):
        if session_folder is None:
            continue
        inside = os.path.realpath(session_folder)
        if os.path.commonpath([inside, os.path.realpath(folder)]) == inside:
            return (
                'That folder is for session data, which the nightly upload sends away and deletes.'
            )
    return None


def earlier_folders(config: dict[str, Any]) -> list[str]:
    """Return the folders that held the backups before the present one.

    Args:
        config: The settings from load_config().

    Returns:
        The absolute paths, the latest first. A drive among them may not be connected.
    """
    return [os.path.abspath(os.path.expanduser(item)) for item in config.get(EARLIER_KEY) or []]


def save_folder(path: str, folder: str, old: str) -> None:
    """Store the backup folder in the rig's settings. The other settings stay as they are.

    Args:
        path: The path of local_config.json.
        folder: The absolute path of the folder.
        old: The folder used until now, which is remembered.
    """
    config = load_config(path)
    earlier = [old, *(item for item in earlier_folders(config) if item not in (old, folder))]
    settings = {**config, FOLDER_KEY: folder, EARLIER_KEY: earlier}
    temporary = f'{path}.tmp'
    with open(temporary, 'w') as file:
        json.dump(settings, file, indent=4)
        file.write('\n')
    shutil.copymode(path, temporary)
    os.replace(temporary, path)  # in one step, so the settings are never half written


def backups(folder: str, pi: Pi) -> list[Backup]:
    """List a Pi's finished backups.

    Args:
        folder: The folder from backup_folder().
        pi: The Pi.

    Returns:
        The backups, newest first. A folder without a readable manifest is left out.
    """
    parent = os.path.join(folder, pi.key)
    found = []
    for name in sorted(os.listdir(parent), reverse=True) if os.path.isdir(parent) else []:
        path = os.path.join(parent, name)
        if not FINISHED_NAME.fullmatch(name):
            continue
        try:
            with open(os.path.join(path, MANIFEST)) as file:
                found.append(Backup(path, json.load(file)))
        except (OSError, ValueError):
            continue
    return found


def remove_old(folder: str, pi: Pi, keep: int = KEEP) -> list[str]:
    """Delete a Pi's oldest backups.

    Args:
        folder: The folder from backup_folder().
        pi: The Pi.
        keep: How many of the newest backups stay.

    Returns:
        The paths of the deleted backups.
    """
    old = [backup.path for backup in backups(folder, pi)[max(keep, 1) :]]
    for path in old:
        shutil.rmtree(path)
    return old


def is_control_program(arguments: list[str]) -> bool:
    """Tell whether a command line is one of the maze's control programs.

    Args:
        arguments: The process's command line, one item for each argument.

    Returns:
        True when Python runs one of CONTROL_PROGRAMS.
    """
    if not arguments or not os.path.basename(arguments[0]).startswith('python'):
        return False
    return any(os.path.basename(item).startswith(CONTROL_PROGRAMS) for item in arguments[1:])


def control_program_open() -> bool:
    """Tell whether a control program is open on this computer, and so perhaps a session.

    Returns:
        True when one is running.
    """
    for process in os.listdir('/proc') if os.path.isdir('/proc') else []:
        if not process.isdigit():
            continue
        try:
            with open(f'/proc/{process}/cmdline', 'rb') as file:
                line = file.read().decode(errors='replace')
        except OSError:  # the process has ended
            continue
        if is_control_program(line.rstrip('\0').split('\0')):
            return True
    return False
