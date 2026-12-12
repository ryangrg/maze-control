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

In the first three the session log must end with a CRITICAL line followed by the traceback,
and the uptime log must hold the same. In the last the uptime log must hold both lines and
the terminal must still receive them.
"""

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
ARGUMENT_COUNT = 3  # python -m sim.log_check <case> <folder>


def _run_case(case: str, folder: Path) -> None:
    """Run one case inside the child process. See the module text for the cases.

    Args:
        case: One of CASES.
        folder: An empty folder for this case's log files.
    """
    from mazecontrol import log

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


def main() -> None:
    """Run every case, print what was found and exit with status 1 if anything is wrong."""
    if len(sys.argv) == ARGUMENT_COUNT:
        _run_case(sys.argv[1], Path(sys.argv[2]))
        return
    failed = False
    for case in CASES:
        problems = _check_case(case)
        failed = failed or bool(problems)
        print(f'[SIM] log check, {case}: ' + ('passed' if not problems else 'FAILED'))
        for problem in problems:
            print('    ' + problem)
    print('[SIM] log check ' + ('FAILED' if failed else 'passed'))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
