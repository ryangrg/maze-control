"""The window that shows the nightly upload's reports until a user presses Ok.

    python -m mazecontrol.upload_report     (from the Ubuntu folder)

Started by the upload itself (mazecontrol/upload.py) and at login, so a report written
while nobody was logged in is shown too. Each pending report is shown in turn, oldest
first. The window cannot be closed: pressing Ok moves the report to the 'acknowledged'
folder with the user's name and the time, and the window goes away after the last one.
With nothing pending it never appears.
"""

import datetime
import fcntl
import getpass
import json
import os
import sys
from typing import Any

from mazecontrol import storage, upload

WINDOW_LOCK = 'window.lock'
MOST_FILES_LISTED = 200
WINDOW_SIZE = (900, 600)


def pending_reports(config: dict[str, Any]) -> list[str]:
    """List the reports nobody has acknowledged yet.

    Args:
        config: The settings from local_config.load().

    Returns:
        The reports' paths, oldest first.
    """
    folder = os.path.join(storage.upload_reports(config), upload.PENDING)
    if not os.path.isdir(folder):
        return []
    return sorted(
        os.path.join(folder, name) for name in os.listdir(folder) if name.endswith('.json')
    )


def summary(report: dict[str, Any]) -> tuple[bool, str]:
    """Put a report into words.

    Args:
        report: A report as mazecontrol/upload.py wrote it.

    Returns:
        Whether every file was uploaded and deleted, and the text to show.
    """
    kept = [entry for entry in report['files'] if entry['outcome'] == upload.KEPT]
    complete = not kept and not report['no_remotes']
    lines = [
        f'Upload to Box, {report["started"]} to {report["finished"][-8:]}',
        '',
        'ALL FILES ARE ON BOX AND REMOVED FROM THIS COMPUTER'
        if complete
        else 'SOME FILES ARE STILL ON THIS COMPUTER. THEY ARE LISTED BELOW',
        '',
        f'Uploaded, confirmed by hash and deleted here: {report["files_deleted"]} files, '
        f'{report["gb_deleted"]:.1f} GB',
        f'Kept on this computer: {report["files_kept"]} files, {report["gb_kept"]:.1f} GB',
        f'Free space: {report["free_gb_before"]:.1f} GB before, '
        f'{report["free_gb_after"]:.1f} GB after (a session needs {report["min_free_gb"]:.0f} GB)',
    ]
    if report['no_remotes']:
        lines += ['', 'No Box folder is set (upload_remotes in local_config.json).']
    if report.get('backup_note'):
        lines += ['', report['backup_note']]
    if report['free_gb_after'] < report['min_free_gb']:
        lines += ['', 'THERE IS NOT ENOUGH FREE SPACE TO START A SESSION.']
    if kept:
        lines += ['', 'Kept files and why:']
        lines += [
            f'  {entry["path"]}\n      {entry["reason"]}' for entry in kept[:MOST_FILES_LISTED]
        ]
        if len(kept) > MOST_FILES_LISTED:
            lines.append(f'  and {len(kept) - MOST_FILES_LISTED} more (see the report file)')
    return complete, '\n'.join(lines)


def acknowledge(path: str) -> str:
    """Record that a user has seen a report, and move it out of the pending folder.

    Args:
        path: The pending report.

    Returns:
        The report's new path, in the 'acknowledged' folder.
    """
    with open(path) as file:
        report = json.load(file)
    report['acknowledged_by'] = getpass.getuser()
    report['acknowledged_at'] = datetime.datetime.now().strftime(upload.TIME_FORMAT)
    reports = os.path.dirname(os.path.dirname(path))
    moved = os.path.join(reports, upload.ACKNOWLEDGED, os.path.basename(path))
    os.makedirs(os.path.dirname(moved), exist_ok=True)
    with open(moved + '.part', 'w') as file:
        json.dump(report, file, indent=1)
    os.replace(moved + '.part', moved)
    os.remove(path)
    return moved


def show(config: dict[str, Any]) -> None:
    """Show each pending report until Ok is pressed; return when none is left.

    Args:
        config: The settings from local_config.load().
    """
    from PyQt5.QtGui import QCloseEvent
    from PyQt5.QtWidgets import (
        QApplication,
        QLabel,
        QPlainTextEdit,
        QPushButton,
        QVBoxLayout,
        QWidget,
    )

    class Window(QWidget):
        """One report at a time, with an Ok button as the only way on."""

        def __init__(self) -> None:
            super().__init__()
            self.path = ''
            self.heading = QLabel()
            self.text = QPlainTextEdit()
            self.text.setReadOnly(True)
            self.button = QPushButton('Ok, I have read this report')
            self.button.clicked.connect(self.ok_pressed)
            layout = QVBoxLayout(self)
            for widget in (self.heading, self.text, self.button):
                layout.addWidget(widget)
            self.resize(*WINDOW_SIZE)
            self.next_report()

        def next_report(self) -> None:
            """Show the oldest pending report, or end the program when none is left."""
            waiting = pending_reports(config)
            if not waiting:
                self.path = ''
                app.quit()
                return
            self.path = waiting[0]
            with open(self.path) as file:
                complete, text = summary(json.load(file))
            self.setWindowTitle('Maze Control: upload to Box')
            self.heading.setText(f'Report 1 of {len(waiting)} waiting for Ok')
            self.heading.setStyleSheet('' if complete else 'color: white; background: #b00020;')
            self.text.setPlainText(text)

        def ok_pressed(self) -> None:
            """Acknowledge the report on screen and go on to the next."""
            acknowledge(self.path)
            self.next_report()

        def closeEvent(self, event: QCloseEvent | None) -> None:  # noqa: N802 (Qt's name)
            """Refuse to close while a report waits for Ok."""
            if event is not None and self.path:
                event.ignore()

    app = QApplication(sys.argv)
    window = Window()
    if window.path:
        window.show()
        app.exec()


def main() -> None:
    """Show the pending reports, unless a report window is already open."""
    import local_config

    config = local_config.load()
    reports = storage.upload_reports(config)
    if not pending_reports(config):
        return
    with open(os.path.join(reports, WINDOW_LOCK), 'w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return  # the open window picks the new report up after its Ok
        show(config)


if __name__ == '__main__':
    main()
