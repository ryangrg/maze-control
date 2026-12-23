"""Check the data folder's paths and the free-space check that guards a session's start.

    MAZE_CONTROL_SIM=1 MAZE_CONTROL_SIM_PROGRAM=main_2s2c_v2 python -m sim.storage_check

Needs a program that reads its folders from mazecontrol/storage.py (main_2s2c_v2, not
main_ryan). Two parts:

- paths: the folder for each behavior, the default folder, a '~' in the setting, and the
  free space of a folder that does not exist yet, measured on the real drive, and a data
  drive that is not mounted.
- start: the program is started with a drive that has 1 GB free. Pressing Start Session must
  show one message that names the space left and the space needed, start no session and
  make no session folder. With room on the drive the check passes.
- backup: with a full data drive and a backup drive that has room, Start Session must ask
  once. OK chooses the backup folder, and Cancel starts nothing. With both drives full, or
  the backup drive not connected, one message names both drives and no session starts.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from typing import Any

import sim

if not sim.enabled():
    sys.exit('Set MAZE_CONTROL_SIM=1; this check must not run against the real rig.')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from mazecontrol import storage  # noqa: E402 (loaded after the simulation guard)

FULL_DRIVE_GB = '1'
ROOMY_DRIVE_GB = '500'
ENV_CASE = 'MAZE_CONTROL_STORAGE_CASE'
BACKUP_FOLDER = '/somewhere/else/Maze Backup'
# name of each start case: free GB on the data drive, on the backup drive (None: no backup
# drive is set), and the user's answer to the warning
START_CASES: dict[str, tuple[str, str | None, str]] = {
    'full drive': (FULL_DRIVE_GB, None, ''),
    'room on the drive': (ROOMY_DRIVE_GB, None, ''),
    'backup accepted': (FULL_DRIVE_GB, ROOMY_DRIVE_GB, 'ok'),
    'backup refused': (FULL_DRIVE_GB, ROOMY_DRIVE_GB, 'cancel'),
    'both drives full': (FULL_DRIVE_GB, FULL_DRIVE_GB, ''),
    'backup not needed': (ROOMY_DRIVE_GB, FULL_DRIVE_GB, ''),
}


def _check_paths() -> None:
    """Check the folder layout and the settings' defaults without starting the program."""
    config: dict[str, Any] = {'data_dir': '~/somewhere/Maze Data'}
    root = os.path.expanduser('~/somewhere/Maze Data')
    assert storage.data_root(config) == root
    assert storage.data_root({}) == os.path.expanduser(storage.DEFAULT_DATA_DIR)
    session_data = os.path.join(root, 'Session Data')
    assert storage.session_parent(config, 'Landmark Guided Task') == f'{session_data}/LGT Data'
    assert (
        storage.session_parent(config, 'Path Integration Guided Task') == f'{session_data}/PGT Data'
    )
    assert storage.session_parent(config, 'anything else') == f'{session_data}/TestFolder'
    assert storage.uptime_archive(config) == os.path.join(root, 'Uptime Logs')
    assert storage.upload_reports(config) == os.path.join(root, 'Upload Reports')
    assert storage.min_free_gb({}) == storage.DEFAULT_MIN_FREE_GB
    assert storage.min_free_gb({'min_free_gb': 0}) == 0
    assert storage.min_free_gb({'min_free_gb': '75'}) == 75

    # the real drive, through a folder that does not exist yet
    saved = os.environ.pop(sim.ENV_FLAG)
    try:
        with tempfile.TemporaryDirectory() as folder:
            real = shutil.disk_usage(folder).free / storage.BYTES_PER_GB
            measured = storage.free_gb(os.path.join(folder, 'not', 'made', 'yet'))
            assert abs(measured - real) < 1, (measured, real)
            assert storage.space_problem({'min_free_gb': 0}, folder) is None
            message = storage.space_problem({'min_free_gb': real + 1000}, folder)
            assert message and f'{real + 1000:.0f} GB' in message, message

            # the data drive: '/' is a mount point, a plain folder is not
            inside: dict[str, Any] = {'data_dir': os.path.join(folder, 'data'), 'min_free_gb': 0}
            assert storage.mount_problem(inside) is None
            assert storage.mount_problem({**inside, 'data_mount': '/'}) is None
            missing = storage.start_problem({**inside, 'data_mount': folder}, folder)
            assert missing and 'not mounted' in missing, missing
            assert not os.path.exists(inside['data_dir']), 'the data folder was made anyway'
            elsewhere = storage.mount_problem({'data_dir': '/', 'data_mount': '/proc'})
            if os.path.ismount('/proc'):
                assert elsewhere and 'is not on the data drive' in elsewhere, elsewhere

            # the backup folder: used only when the data folder cannot take the session
            backup = os.path.join(folder, 'backup')
            roomy = {**inside, 'backup_data_dir': backup}
            assert storage.backup_root(inside) is None and storage.backup_root(roomy) == backup
            assert storage.placement(roomy) == (inside['data_dir'], None, None)
            full = {**roomy, 'min_free_gb': real + 1000}
            both = storage.placement(full)
            assert both.root is None and both.problem and 'backup drive has' in both.problem, both
            unmounted = {**roomy, 'data_mount': folder}
            chosen = storage.placement(unmounted)
            assert chosen.root == backup and chosen.problem is None, chosen
            assert chosen.warning and 'not mounted' in chosen.warning, chosen
            assert storage.session_parent(roomy, 'Landmark Guided Task', backup) == (
                f'{backup}/Session Data/LGT Data'
            )
            away = storage.placement({**unmounted, 'backup_data_mount': backup})
            assert away.root is None and away.problem, away
            assert 'backup drive is not connected' in away.problem, away
            assert storage.placement({**inside, 'data_mount': folder}).problem == missing
            assert not os.path.exists(backup), 'the backup folder was made by a check'
    finally:
        os.environ[sim.ENV_FLAG] = saved
    print('passed  paths')


def _start_case() -> None:
    """Start the program and press Start Session; run in a process of its own."""
    program: Any = sim.load_program()
    from PyQt5.QtWidgets import QApplication, QMessageBox

    name = os.environ[ENV_CASE]
    free, backup_free, answer = START_CASES[name]
    shown: list[tuple[str, str]] = []
    asked: list[tuple[str, str]] = []

    def record_box(_parent: Any, title: str, text: str) -> None:
        shown.append((title, text))

    def answer_box(_parent: Any, title: str, text: str, *_buttons: Any) -> Any:
        asked.append((title, text))
        return QMessageBox.Ok if answer == 'ok' else QMessageBox.Cancel

    QMessageBox.critical = record_box  # type: ignore[assignment,method-assign]
    QMessageBox.warning = answer_box  # type: ignore[assignment,method-assign]
    if backup_free is not None:
        sim.CONFIG['backup_data_dir'] = BACKUP_FOLDER
    sim.prepare()
    app = QApplication(sys.argv)
    window = program.MainWindow()
    sim.attach(window)
    needed = f'{storage.DEFAULT_MIN_FREE_GB:.0f} GB'
    status = window.statusBar().currentMessage()

    if free == ROOMY_DRIVE_GB:
        assert status == '', status
        assert window.storage_check() is True
        assert shown == [] and asked == [], (shown, asked)
        assert window.session_data_root == storage.data_root(sim.CONFIG)
    elif answer == 'ok':
        assert 'backup drive' in status, status
        assert window.storage_check() is True
        assert shown == [] and len(asked) == 1, (shown, asked)
        text = asked[0][1]
        assert '1.0 GB free' in text and needed in text and BACKUP_FOLDER in text, text
        assert window.session_data_root == BACKUP_FOLDER
    else:
        window.thread_run_session(False)
        if answer == 'cancel':
            assert shown == [] and len(asked) == 1, (shown, asked)
        else:
            assert asked == [] and len(shown) == 1, (shown, asked)
            title, text = shown[0]
            assert 'cannot be stored' in title, title
            assert '1.0 GB free' in text and needed in text, text
            assert ('backup drive has 1.0 GB free' in text) == (backup_free is not None), text
            assert 'cannot be started' in status, status
        assert window.session_data_root is None
        assert window.state_session[0] == 0, 'a session was started'
        assert (
            window.button_open_stream_session.isEnabled() is False
        )  # as before a subject is chosen
        folder = sim.data_dir()
        assert not os.path.isdir(folder) or os.listdir(folder) == [], os.listdir(folder)
    assert not os.path.exists(BACKUP_FOLDER)
    app.quit()
    print('case ok')


def _check_start() -> None:
    """Run each start case in a process of its own."""
    for name, (free, backup_free, _answer) in START_CASES.items():
        with tempfile.TemporaryDirectory() as folder:
            env = dict(
                os.environ,
                **{
                    ENV_CASE: name,
                    storage.ENV_SIM_FREE_GB: free,
                    storage.ENV_SIM_BACKUP_FREE_GB: backup_free or '',
                    sim.ENV_DIR: folder,
                },
            )
            done = subprocess.run(  # noqa: S603 (this module, with this interpreter)
                [sys.executable, '-m', 'sim.storage_check', 'case'],
                env=env,
                capture_output=True,
                text=True,
                timeout=300,
                check=False,
            )
            if done.returncode != 0 or 'case ok' not in done.stdout:
                print(done.stdout[-2000:], done.stderr[-4000:])
                sys.exit(f'FAILED  start, {name}')
            print(f'passed  start, {name}')


def main() -> None:
    """Run both parts, or one start case when called with 'case'."""
    if sys.argv[1:] == ['case']:
        _start_case()
        return
    _check_paths()
    _check_start()
    print('storage check passed')


if __name__ == '__main__':
    main()
