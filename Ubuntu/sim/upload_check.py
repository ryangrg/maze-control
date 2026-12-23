"""Check the nightly upload: nothing is deleted unless its copy is confirmed by hash.

    MAZE_CONTROL_SIM=1 python -m sim.upload_check

Needs rclone. A folder on this machine stands in for Box: rclone treats it like any remote
and reports SHA-1 hashes for it. Each case builds a data folder of small files, runs
mazecontrol/upload.py on it and checks what was deleted, what was kept and the report:

- complete:  every file arrives, so every file and the emptied session folder are removed.
- missing:   a file disappears from the remote after the copy. It stays, and the next run
             uploads it again and removes it.
- different: a file on the remote has other contents of the same size. Same result.
- failed:    rclone itself fails. Nothing is deleted.
- open:      a file changed a minute ago. The item is neither copied nor deleted.
- database:  a database file is uploaded and stays.
- unmapped:  a folder without a remote is left alone and named in the report.
- locked:    a second run does nothing while the first holds the lock.
- window:    the report window cannot be closed, and Ok moves the report to 'acknowledged'.
"""

import fcntl
import json
import os
import shutil
import sys
import tempfile
import time
from typing import Any

import sim

if not sim.enabled():
    sys.exit('Set MAZE_CONTROL_SIM=1; this check must not run against the real rig.')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['MAZE_CONTROL_SIM_FREE_GB'] = '200'

from mazecontrol import upload, upload_report  # noqa: E402 (loaded after the simulation guard)

SESSION = 'Session Data/LGT Data/CM000_Fixed Cue 1_1_01012026_090000'
FILES = {
    f'{SESSION}/CM000_vid_1.avi': b'video ' * 50000,
    f'{SESSION}/CM000_cord_data_1.csv': b'1,2,3\n' * 100,
    f'{SESSION}/extra/notes.txt': b'a note',
    'Uptime Logs/uptime_2026-01-01.log.gz': b'compressed log',
}
TWO_HOURS = 7200


class Rig:
    """A data folder and a stand-in for Box, both in one temporary folder."""

    def __init__(self, top: str, files: dict[str, bytes] | None = None) -> None:
        self.data = os.path.join(top, 'data')
        self.box = os.path.join(top, 'box')
        self.config: dict[str, Any] = {
            'data_dir': self.data,
            'upload_remotes': {
                'Session Data/LGT Data': os.path.join(self.box, 'sessions'),
                'Uptime Logs': os.path.join(self.box, 'logs'),
            },
        }
        for name, contents in (FILES if files is None else files).items():
            self.write(name, contents)

    def write(self, name: str, contents: bytes, age: float = TWO_HOURS) -> None:
        """Write a file in the data folder, last changed `age` seconds ago."""
        path = os.path.join(self.data, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as file:
            file.write(contents)
        os.utime(path, (time.time() - age, time.time() - age))

    def local(self, name: str) -> bool:
        """Say whether a file or folder is still in the data folder."""
        return os.path.exists(os.path.join(self.data, name))

    def remote(self, name: str) -> str:
        """Return the path on the stand-in for Box of a file named as in FILES."""
        for key, folder in self.config['upload_remotes'].items():
            if name.startswith(key + '/'):
                return os.path.join(folder, name[len(key) + 1 :])
        raise KeyError(name)

    def on_box(self, name: str, contents: bytes) -> bool:
        """Say whether Box holds a file with exactly these contents."""
        path = self.remote(name)
        if not os.path.isfile(path):
            return False
        with open(path, 'rb') as file:
            return file.read() == contents

    def run(self, **arguments: Any) -> dict[str, Any]:
        """Run the upload and return its report, with the files keyed by path."""
        path = upload.run(self.config, **arguments)
        assert path is not None
        with open(path) as file:
            report: dict[str, Any] = json.load(file)
        report['by_path'] = {entry['path']: entry for entry in report['files']}
        time.sleep(1.1)  # the next report gets a later name
        return report


def _complete(top: str) -> None:
    rig = Rig(top)
    report = rig.run()
    assert report['files_deleted'] == len(FILES) and report['files_kept'] == 0, report
    for name, contents in FILES.items():
        assert not rig.local(name), name
        assert rig.on_box(name, contents), name
    assert not rig.local(SESSION), 'the emptied session folder was left behind'
    assert rig.local('Session Data/LGT Data') and rig.local('Uptime Logs')
    assert upload_report.summary(report)[0] is True
    assert rig.run()['files'] == []  # a second run finds nothing to do


def _fault(top: str, damage: Any, reason: str) -> None:
    """Damage the video's copy on Box after the first copy; it must stay, then recover."""
    rig = Rig(top)
    video = f'{SESSION}/CM000_vid_1.avi'
    report = rig.run(after_copy=lambda remote: damage(rig, remote, video))
    assert report['by_path'][video]['outcome'] == upload.KEPT, report['by_path'][video]
    assert report['by_path'][video]['reason'] == reason, report['by_path'][video]
    assert rig.local(video) and rig.local(SESSION)
    assert report['files_deleted'] == len(FILES) - 1, report
    complete, text = upload_report.summary(report)
    assert complete is False and video in text and reason in text, text
    again = rig.run()
    assert again['files_deleted'] == 1 and again['files_kept'] == 0, again
    assert not rig.local(SESSION) and rig.on_box(video, FILES[video])


def _remove(rig: Rig, remote: str, video: str) -> None:
    if remote == os.path.dirname(rig.remote(video)):
        os.remove(rig.remote(video))


def _corrupt(rig: Rig, remote: str, video: str) -> None:
    if remote == os.path.dirname(rig.remote(video)):
        with open(rig.remote(video), 'r+b') as file:
            file.write(b'VIDEO ')  # same size, other contents


def _failed(top: str) -> None:
    rig = Rig(top)
    rig.config['rclone'] = shutil.which('false')
    report = rig.run()
    assert report['files_deleted'] == 0 and report['files_kept'] == len(FILES), report
    assert all('the copy to Box failed' in entry['reason'] for entry in report['files'])
    assert all(rig.local(name) for name in FILES)


def _open(top: str) -> None:
    rig = Rig(top)
    rig.write(f'{SESSION}/CM000_vid_1.avi', FILES[f'{SESSION}/CM000_vid_1.avi'], age=60)
    report = rig.run()
    session_files = [name for name in FILES if name.startswith(SESSION)]
    for name in session_files:
        assert rig.local(name) and 'still be in use' in report['by_path'][name]['reason']
    assert not os.path.exists(os.path.join(rig.box, 'sessions')), 'an open session was copied'
    assert report['files_deleted'] == len(FILES) - len(session_files)


def _database(top: str) -> None:
    name = 'Uptime Logs/MazeControl.db'
    rig = Rig(top, {name: b'database'})
    report = rig.run()
    assert rig.local(name) and rig.on_box(name, b'database')
    assert report['by_path'][name]['reason'] == upload.REASON_DATABASE, report


def _unmapped(top: str) -> None:
    name = 'Session Data/PGT Data/PG00_1/PG00_vid_1.avi'
    rig = Rig(top, {name: b'video'})
    report = rig.run()
    assert rig.local(name)
    assert report['by_path'][name]['reason'] == upload.REASON_NO_REMOTE, report
    rig.config['upload_remotes'] = {}
    report = rig.run()
    assert report['no_remotes'] is True and rig.local(name)
    assert 'No Box folder is set' in upload_report.summary(report)[1]


def _backup(top: str) -> None:
    """A session on the backup drive is uploaded and removed like one on the data drive."""
    rig = Rig(top)
    backup = os.path.join(top, 'backup')
    name = 'Session Data/LGT Data/CM000_Backup_2/CM000_vid_2.avi'
    path = os.path.join(backup, name)
    os.makedirs(os.path.dirname(path))
    with open(path, 'wb') as file:
        file.write(b'on the backup drive')
    os.utime(path, (time.time() - TWO_HOURS, time.time() - TWO_HOURS))

    # the drive is not connected: its files stay, and the report says it was skipped
    rig.config.update(backup_data_dir=backup, backup_data_mount=backup)
    report = rig.run()
    assert os.path.isfile(path) and report['backup_folder'] is None, report
    assert report['files_deleted'] == len(FILES), report
    assert upload.BACKUP_NOT_CONNECTED in upload_report.summary(report)[1]

    del rig.config['backup_data_mount']
    report = rig.run()
    listed = upload.BACKUP_PREFIX + name
    assert report['by_path'][listed]['outcome'] == upload.DELETED, report
    assert report['files_deleted'] == 1 and report['backup_note'] is None, report
    assert not os.path.exists(os.path.dirname(path)), 'the emptied session folder was left'
    assert os.path.isdir(os.path.join(backup, 'Session Data', 'LGT Data'))
    assert rig.on_box(name, b'on the backup drive')


def _locked(top: str) -> None:
    rig = Rig(top)
    reports = os.path.join(rig.data, 'Upload Reports')
    os.makedirs(reports)
    with open(os.path.join(reports, upload.LOCK_FILE), 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert upload.run(rig.config) is None
    assert all(rig.local(name) for name in FILES)
    assert not os.path.exists(rig.box)


def _window(top: str) -> None:
    from PyQt5.QtWidgets import QApplication, QPushButton

    rig = Rig(top)
    rig.run()
    rig.write('Uptime Logs/uptime_2026-01-02.log.gz', b'the next day')
    rig.run()
    assert len(upload_report.pending_reports(rig.config)) == 2
    seen: list[int] = []

    def press_ok_twice() -> int:
        window = next(w for w in QApplication.topLevelWidgets() if w.isVisible())
        window.close()
        assert window.isVisible(), 'the window closed without Ok'
        for _ in range(2):
            seen.append(len(upload_report.pending_reports(rig.config)))
            button = window.findChild(QPushButton)
            assert button is not None
            button.click()
        return 0

    QApplication.exec = staticmethod(press_ok_twice)  # type: ignore[method-assign]
    upload_report.show(rig.config)
    assert seen == [2, 1], seen
    assert upload_report.pending_reports(rig.config) == []
    done = os.path.join(rig.data, 'Upload Reports', upload.ACKNOWLEDGED)
    names = sorted(os.listdir(done))
    assert len(names) == 2, names
    with open(os.path.join(done, names[0])) as file:
        report = json.load(file)
    assert report['acknowledged_by'] and report['acknowledged_at'], report


def main() -> None:
    """Run every case in a temporary folder of its own; any failed assertion ends the check."""
    if not shutil.which('rclone'):
        sys.exit('FAILED: rclone is not installed on this machine')
    cases = {
        'complete': _complete,
        'missing': lambda top: _fault(top, _remove, upload.REASON_MISSING),
        'different': lambda top: _fault(top, _corrupt, upload.REASON_DIFFERENT),
        'failed': _failed,
        'open': _open,
        'database': _database,
        'unmapped': _unmapped,
        'backup': _backup,
        'locked': _locked,
        'window': _window,
    }
    for name, case in cases.items():
        with tempfile.TemporaryDirectory() as top:
            case(top)
        print(f'passed  {name}')
    print('upload check passed')


if __name__ == '__main__':
    main()
