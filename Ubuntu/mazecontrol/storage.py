"""Where the rig keeps its data, and whether the drive has room for one more session.

All data is written to one folder on the computer's own drive (local_config.json, key
'data_dir'). A nightly run copies the folder's contents to Box and removes each file once
its copy there is confirmed (mazecontrol/upload.py), so the folder normally holds one day
of sessions.

    <data_dir>/Session Data/LGT Data/<session folder>     Landmark Guided Task
    <data_dir>/Session Data/PGT Data/<session folder>     Path Integration Guided Task
    <data_dir>/Session Data/TestFolder/<session folder>   any other behavior
    <data_dir>/Uptime Logs                                compressed logs of earlier days
    <data_dir>/Upload Reports                             one report for each nightly run
"""

import os
import shutil
from typing import Any

import sim

DEFAULT_DATA_DIR = '~/Maze Control Data'
# A session is not started with less free space than this. The largest sessions recorded in
# 2025 and 2026 were 45 to 50 GB at the 95th percentile, nearly all of it the video file.
DEFAULT_MIN_FREE_GB = 50.0
BYTES_PER_GB = 1e9

SESSION_DATA = 'Session Data'
UPTIME_LOGS = 'Uptime Logs'
UPLOAD_REPORTS = 'Upload Reports'
BEHAVIOR_FOLDERS = {
    'Landmark Guided Task': 'LGT Data',
    'Path Integration Guided Task': 'PGT Data',
}
OTHER_BEHAVIOR_FOLDER = 'TestFolder'

# In a simulated run this variable stands in for the drive's free space, in GB, so the
# checks can present a full drive. Without it a simulated run always has room: its videos
# are blank frames, and a full drive on the test machine must not fail unrelated checks.
ENV_SIM_FREE_GB = 'MAZE_CONTROL_SIM_FREE_GB'


def data_root(config: dict[str, Any]) -> str:
    """Return the folder that holds all of the rig's data.

    Args:
        config: The settings from local_config.load().

    Returns:
        The absolute path of 'data_dir', or of DEFAULT_DATA_DIR when the key is absent.
    """
    return os.path.abspath(os.path.expanduser(config.get('data_dir') or DEFAULT_DATA_DIR))


def session_parent(config: dict[str, Any], behavior: str) -> str:
    """Return the folder in which a session of the given behavior makes its own folder.

    Args:
        config: The settings from local_config.load().
        behavior: The session's behavior, as the session table stores it.

    Returns:
        The path of the folder. It may not exist yet.
    """
    folder = BEHAVIOR_FOLDERS.get(behavior, OTHER_BEHAVIOR_FOLDER)
    return os.path.join(data_root(config), SESSION_DATA, folder)


def uptime_archive(config: dict[str, Any]) -> str:
    """Return the folder that holds the compressed uptime logs of earlier days.

    Args:
        config: The settings from local_config.load().

    Returns:
        The path of the folder. It may not exist yet.
    """
    return os.path.join(data_root(config), UPTIME_LOGS)


def upload_reports(config: dict[str, Any]) -> str:
    """Return the folder that holds the reports of the nightly upload.

    Args:
        config: The settings from local_config.load().

    Returns:
        The path of the folder. It may not exist yet.
    """
    return os.path.join(data_root(config), UPLOAD_REPORTS)


def free_gb(path: str) -> float:
    """Measure the free space on the drive that holds a path.

    Args:
        path: A file or folder. It need not exist: the nearest existing folder above it
            is measured.

    Returns:
        The free space in GB (10^9 bytes), as a user without root rights can use it.
    """
    if sim.enabled():
        return float(os.environ.get(ENV_SIM_FREE_GB) or 'inf')
    folder = os.path.abspath(path)
    while not os.path.isdir(folder):
        folder = os.path.dirname(folder)
    return shutil.disk_usage(folder).free / BYTES_PER_GB


def min_free_gb(config: dict[str, Any]) -> float:
    """Return the free space a session needs before it may start.

    Args:
        config: The settings from local_config.load().

    Returns:
        The value of 'min_free_gb', or DEFAULT_MIN_FREE_GB when the key is absent.
    """
    value = config.get('min_free_gb')
    return DEFAULT_MIN_FREE_GB if value is None else float(value)


def mount_problem(config: dict[str, Any]) -> str | None:
    """Say why the data folder cannot be used, if its drive is not mounted.

    The setting 'data_mount' names the folder at which the data drive is mounted. Without
    this check a drive that failed to mount would go unnoticed: the data folder would be
    made at the same path on the system drive, which is too small for a day of sessions.

    Args:
        config: The settings from local_config.load().

    Returns:
        None when 'data_mount' is not set, or when a drive is mounted there and the data
        folder is on it. Otherwise a message for the user.
    """
    if not config.get('data_mount'):
        return None
    mount = os.path.abspath(os.path.expanduser(config['data_mount']))
    root = data_root(config)
    if not os.path.ismount(mount):
        return (
            f'The data drive is not mounted at {mount}.\n\n'
            'The session was not started. Nothing was written to the system drive.'
        )
    if os.path.commonpath([mount, root]) != mount:
        return (
            f'The data folder {root} is not on the data drive ({mount}).\n\n'
            'The session was not started. Correct data_dir or data_mount in local_config.json.'
        )
    return None


def start_problem(config: dict[str, Any], folder: str) -> str | None:
    """Say why a session cannot be stored: the drive is missing, or it is too full.

    Args:
        config: The settings from local_config.load().
        folder: The folder the session would be written to.

    Returns:
        None when the session can be stored. Otherwise a message for the user.
    """
    return mount_problem(config) or space_problem(config, folder)


def space_problem(config: dict[str, Any], folder: str) -> str | None:
    """Say why a session cannot be stored in a folder, if the drive is too full.

    Args:
        config: The settings from local_config.load().
        folder: The folder the session would be written to.

    Returns:
        None when there is room. Otherwise a message for the user that names the space
        left and the space needed.
    """
    free = free_gb(folder)
    needed = min_free_gb(config)
    if free >= needed:
        return None
    return (
        f'The data drive has {free:.1f} GB free, and a session needs {needed:.0f} GB.\n\n'
        f'Data folder: {folder}\n\n'
        'The session was not started. Free the space first: check the report of the last '
        'nightly upload, because files that could not be confirmed on Box stay on this '
        'drive.'
    )
