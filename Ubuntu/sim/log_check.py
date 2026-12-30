"""Check that the program's logging loses nothing: uncaught errors and raw terminal output.

    MAZE_CONTROL_SIM=1 MAZE_CONTROL_SIM_PROGRAM=main_2s2c_v2 python -m sim.log_check

Needs a program that logs through mazecontrol/log.py (main_2s2c_v2, not main_ryan). Each case
runs in a process of its own, because an uncaught error in the main thread ends the process:

- main:   an error raised in the main thread, outside any Qt call. The process ends.
- worker: the session control worker's own run() fails inside its Qt thread.
- slot:   an error raised in a Qt slot that the event loop calls. PyQt5 ends the process on
          such an error unless a sys.excepthook is in place, so this case also checks that
          the process goes on afterwards.
- raw:    text written straight to the output and error descriptors, as a C library would.
- stored: the uptime and crash files of earlier days. The program is started twice: first
          with the data folder missing, as when the data drive is not mounted, then with it
          in place.

In the first three the session log must end with a CRITICAL line followed by the traceback,
and the uptime log must hold the same. In the last the uptime log must hold both lines and
the terminal must still receive them. In 'stored' the earlier days' files must be compressed
with nothing lost, wait in the log folder while the data folder is missing, and be in the
archive folder afterwards.
"""

import gzip
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import sim

CASES = ('main', 'worker', 'slot', 'raw')
ERROR_TEXT = 'deliberate error for sim.log_check'
RAW_OUT = 'raw line written to descriptor 1'
RAW_ERR = 'raw line written to descriptor 2'
STILL_RUNNING = 'the process went on after the error'
SESSION_STEM = 'CHECK_log_1'
CASE_SECONDS = 120  # real seconds allowed for one case
LOOP_MS = 1500  # real milliseconds the event loop runs in the worker and slot cases
OLD_DAY = '2020-01-01'  # the date in the names of the stored case's files of an earlier day
OLD_UPTIME = 'a line from an earlier day\n'
OLD_CRASH = 'a stack from an earlier day\n'
EARLIER_ARCHIVED = 'a line archived before\n'
TODAY_LINE = 'a line written today'
NOT_OURS = 'notes.log'
ARGUMENT_COUNT = 3  # python -m sim.log_check <case> <folder>


def _run_case(case: str, folder: Path) -> None:
    """Run one case inside the child process. See the module text for the cases.

    Args:
        case: One of CASES.
        folder: An empty folder for this case's log files.
    """
    from mazecontrol import log

    if case == 'stored':
        logs = folder / 'logs'
        if not logs.exists():
            logs.mkdir()
            (logs / f'maze_control_{OLD_DAY}.log').write_text(OLD_UPTIME)
            (logs / f'crash_{OLD_DAY}.log').write_text(OLD_CRASH)
            (logs / 'crash_2020-01-02.log').write_text('')
            (logs / NOT_OURS).write_text(OLD_UPTIME)
        log.start_uptime(logs, archive=folder / 'data' / 'Uptime Logs')
        log.get('log').info(TODAY_LINE)
        return

    if case == 'raw':
        log.start_uptime(folder / 'logs')
        log.copy_terminal()
        os.write(1, (RAW_OUT + '\n').encode())
        os.write(2, (RAW_ERR + '\n').encode())
        return

    sim.prepare()
    program: Any = sim.load_program()
    from PyQt5.QtCore import QObject, QThread, QTimer, pyqtSlot
    from PyQt5.QtWidgets import QApplication

    app = QApplication(sys.argv)
    window = program.MainWindow()  # starts the uptime log and the capture of errors
    # The window sends commands of its own when it is made (lights off, the displays), and
    # their threads log the answers. They are let finish first, so that none of their lines
    # falls after the error's traceback, which each log is checked to end with.
    for name in ('modbus_bus', 'display_queue'):
        if hasattr(getattr(window, name, None), 'finish'):
            getattr(window, name).finish()
    log.start_session_file(folder, SESSION_STEM)

    if case == 'main':
        raise RuntimeError(ERROR_TEXT)

    if case == 'worker':
        # The real session worker, made without its set-up, so that its own run() fails at
        # the first thing it needs. It is started the way the program starts it.
        worker = program.WorkerSessionControlThread.__new__(program.WorkerSessionControlThread)
        QObject.__init__(worker)
        thread = QThread()
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        thread.start()
        QTimer.singleShot(LOOP_MS, app.quit)
        app.exec_()
        thread.quit()
        thread.wait()
    else:

        class Failing(QObject):
            @pyqtSlot()
            def fail(self) -> None:
                raise RuntimeError(ERROR_TEXT)

        failing = Failing()
        QTimer.singleShot(0, failing.fail)
        QTimer.singleShot(LOOP_MS, app.quit)
        app.exec_()
    (folder / 'still_running.txt').write_text(STILL_RUNNING)
    del window


def _ends_with_error(text: str, error: str) -> bool:
    """Say whether a log's last CRITICAL line is followed by a traceback that ends in `error`."""
    lines = text.rstrip('\n').split('\n')
    critical = [i for i, line in enumerate(lines) if ' CRITICAL ' in line]
    if not critical:
        return False
    after = lines[critical[-1] + 1 :]
    return (
        bool(after)
        and after[0].startswith('Traceback (most recent call last)')
        and error in after[-1]
    )


def _check_case(case: str) -> list[str]:
    """Run one case in a child process and return what is wrong with its logs, if anything."""
    problems = []
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch)
        environment = dict(os.environ, MAZE_CONTROL_SIM_DIR=str(folder / 'run'))
        environment.setdefault('QT_QPA_PLATFORM', 'offscreen')
        child = subprocess.run(  # noqa: S603 runs this module again with the same interpreter
            [sys.executable, '-m', 'sim.log_check', case, str(folder)],
            capture_output=True,
            text=True,
            timeout=CASE_SECONDS,
            env=environment,
            check=False,
        )
        logs = folder / 'logs' if case == 'raw' else folder / 'run' / 'logs'
        uptime = ''.join(path.read_text() for path in sorted(logs.glob('maze_control_*.log')))
        if case == 'raw':
            for line, stream in ((RAW_OUT, child.stdout), (RAW_ERR, child.stderr)):
                if line not in uptime:
                    problems.append(f'"{line}" is not in the uptime log')
                if line not in stream:
                    problems.append(f'"{line}" did not reach the terminal')
            return problems

        error = ERROR_TEXT if case != 'worker' else 'AttributeError'
        session = (folder / f'{SESSION_STEM}.log').read_text()
        if not _ends_with_error(session, error):
            problems.append('the session log does not end with a CRITICAL line and the traceback')
        if not _ends_with_error(uptime, error):
            problems.append('the uptime log does not end with a CRITICAL line and the traceback')
        went_on = (folder / 'still_running.txt').exists()
        if case == 'main' and (child.returncode == 0 or went_on):
            problems.append('the process did not end on an error in the main thread')
        if case != 'main' and (child.returncode != 0 or not went_on):
            problems.append(
                f'the process did not go on after the error (status {child.returncode})'
            )
        if problems:
            problems.append(
                'session log:\n' + session[-2000:] + '\noutput:\n' + child.stderr[-2000:]
            )
    return problems


def _unpacked(path: Path) -> str:
    """Return the text of a compressed file, or a note that it is missing."""
    if not path.exists():
        return f'<{path.name} is missing>'
    with gzip.open(path, 'rt') as packed:
        return packed.read()


def _check_stored() -> list[str]:
    """Run the stored case twice and return what is wrong with the files, if anything."""
    problems = []
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch)
        logs = folder / 'logs'
        archive = folder / 'data' / 'Uptime Logs'
        uptime_name = f'maze_control_{OLD_DAY}.log.gz'
        crash_name = f'crash_{OLD_DAY}.log.gz'

        def start_program() -> None:
            child = subprocess.run(  # noqa: S603 runs this module again, same interpreter
                [sys.executable, '-m', 'sim.log_check', 'stored', str(folder)],
                capture_output=True,
                text=True,
                timeout=CASE_SECONDS,
                check=False,
            )
            if child.returncode != 0:
                problems.append(f'the program failed:\n{child.stderr[-2000:]}')

        def names(place: Path) -> list[str]:
            return sorted(path.name for path in place.iterdir()) if place.is_dir() else []

        start_program()  # the data folder is missing
        today = [name for name in names(logs) if name.endswith('.log') and name != NOT_OURS]
        held = [
            (_unpacked(logs / uptime_name) == OLD_UPTIME, 'old uptime file not compressed whole'),
            (_unpacked(logs / crash_name) == OLD_CRASH, 'old crash file not compressed whole'),
            (
                len(today) == len(('uptime', 'crash')) and OLD_DAY not in ''.join(today),
                f'uncompressed files are {today}',
            ),
            (not (folder / 'data').exists(), 'the program made the data folder'),
        ]
        problems += [f'data folder missing: {text}' for passed, text in held if not passed]

        archive.mkdir(parents=True)
        with gzip.open(archive / uptime_name, 'wt') as packed:
            packed.write(EARLIER_ARCHIVED)
        start_program()  # the data folder is in place
        left = names(logs)
        uptime = ''.join(path.read_text() for path in sorted(logs.glob('maze_control_*.log')))
        stored = [
            (
                _unpacked(archive / uptime_name) == EARLIER_ARCHIVED + OLD_UPTIME,
                'the archived uptime file does not hold both parts',
            ),
            (
                _unpacked(archive / crash_name) == OLD_CRASH,
                'the old crash file is not in the archive whole',
            ),
            (
                names(archive) == sorted([uptime_name, crash_name]),
                f'the archive holds {names(archive)}',
            ),
            (
                not [n for n in left if n.endswith(('.gz', '.part')) or OLD_DAY in n],
                f'the log folder still holds {left}',
            ),
            (NOT_OURS in left, 'a file that is not a log of the program was removed'),
            (
                uptime.count(TODAY_LINE) == len(('first start', 'second start')),
                "today's uptime file does not hold the lines of both starts",
            ),
        ]
        problems += [text for passed, text in stored if not passed]
    return problems


def main() -> None:
    """Run every case, print what was found and exit with status 1 if anything is wrong."""
    if len(sys.argv) == ARGUMENT_COUNT:
        _run_case(sys.argv[1], Path(sys.argv[2]))
        return
    failed = False
    for case in (*CASES, 'stored'):
        problems = _check_stored() if case == 'stored' else _check_case(case)
        failed = failed or bool(problems)
        print(f'[SIM] log check, {case}: ' + ('passed' if not problems else 'FAILED'))
        for problem in problems:
            print('    ' + problem)
    print('[SIM] log check ' + ('FAILED' if failed else 'passed'))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
