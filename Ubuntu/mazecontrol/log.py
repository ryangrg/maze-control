"""The control program's logging: one set-up for the whole process, built on `logging`.

Each part of the program asks for its own named logger with get(), for example
get('session'), and writes lines to it with .debug(), .info(), .warning(), .error() and
.critical(). All of them are children of one logger, 'maze', which holds the destinations:

- The terminal shows INFO and above as the bare message. A line logged with printed()
  therefore reads exactly as the print() call it replaced.
- The uptime log (start_uptime()) covers the whole time the program is open: one file per
  day, appended, in a folder kept out of git. Files older than KEEP_DAYS are removed.
- The session log (start_session_file() to end_session_file()) is one file in the session's
  data folder. While it is open, every line goes to both files.

Both files take every line from every thread, DEBUG included, with the time, the level, the
thread and the logger's name, and each line is handed to the operating system as it is
written, so a killed process loses nothing before its last line. The time comes from the
program's own clock (use_clock()), so a simulated run writes the same times every time.

start_uptime() also catches what would otherwise leave no trace: uncaught errors in any
thread (logged as CRITICAL with the traceback), Qt's own messages (logger 'maze.qt') and, on a
hard crash, every thread's stack (a crash file next to the uptime log). copy_terminal() adds
whatever is written straight to the terminal's file descriptors, for example by a C library.
"""

import atexit
import datetime
import faulthandler
import logging
import os
import sys
import threading
import time as real_time
from pathlib import Path
from types import TracebackType
from typing import Any, Protocol, TextIO

KEEP_DAYS = 30  # uptime and crash files older than this many days are removed
UPTIME_PREFIX = 'maze_control'  # uptime files are named <prefix>_<year>-<month>-<day>.log
CRASH_PREFIX = 'crash'

_ROOT = 'maze'  # the name of the logger that every logger from get() is a child of
_QT = f'{_ROOT}.qt'  # Qt's own messages
_ERROR = f'{_ROOT}.error'  # uncaught errors
_TERMINAL = f'{_ROOT}.terminal'  # text written straight to the terminal's file descriptors
_FILE_FORMAT = '%(asctime)s.%(msecs)03d %(levelname)-8s %(threadName)-16s %(name)s: %(message)s'
_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'
_DATE_LENGTH = len('2026-12-11')  # the length of the date at the end of a file's name
_MS_PER_S = 1000
_MS_DIGITS = 3  # decimal places of a second that make a millisecond
_PIPE_READ_BYTES = 65536
_STDOUT_FD = 1
_STDERR_FD = 2
_JOIN_SECONDS = 1.0  # how long the program waits at exit for the terminal copy to finish


class Clock(Protocol):
    """What use_clock() needs: the `time` module or a stand-in with the same time()."""

    def time(self) -> float:
        """Return the time in seconds, on the scale of time.time()."""


_lock = threading.Lock()
_configured = False
_clock: Clock = real_time
_uptime: '_DailyFileHandler | None' = None
_crash_file: TextIO | None = None
# The terminal's own output and error descriptors, kept by copy_terminal(). None before it.
_terminal_out: int | None = None
_terminal_err: int | None = None
_copy_threads: list[threading.Thread] = []


class _TerminalHandler(logging.Handler):
    """Writes each line to the terminal as print() would have.

    logging.StreamHandler keeps the stream it was made with. This one looks sys.stdout up for
    every line, so a stream put in its place later (the simulation's recorder of printed
    lines, a launcher's redirection) still receives the lines. Qt's messages go to the error
    descriptor, where Qt itself wrote them. After copy_terminal() the lines go to the
    terminal's own descriptor, because the uptime log already has them.
    """

    def emit(self, record: logging.LogRecord) -> None:
        """Write one formatted line and its line end in a single call.

        Args:
            record: The line to write, as `logging` hands it over.
        """
        try:
            text = self.format(record) + '\n'
            if record.name == _QT:
                descriptor = _STDERR_FD if _terminal_err is None else _terminal_err
                os.write(descriptor, text.encode(errors='replace'))
            elif (
                _terminal_out is not None
                and sys.__stdout__ is not None
                and sys.stdout is sys.__stdout__
            ):
                sys.__stdout__.flush()
                os.write(_terminal_out, text.encode(errors='replace'))
            else:
                sys.stdout.write(text)
        except Exception:  # noqa: BLE001 a logging fault must never stop the program
            self.handleError(record)


class _DailyFileHandler(logging.Handler):
    """Appends each line to the file of the day it was written on.

    Attributes:
        folder: Where the files are kept.
        prefix: The start of each file's name, before the date.
    """

    def __init__(self, folder: Path, prefix: str) -> None:
        super().__init__()
        self.folder = folder
        self.prefix = prefix
        self._day: datetime.date | None = None
        self._file: TextIO | None = None

    def emit(self, record: logging.LogRecord) -> None:
        """Write one line, first changing to a new file if the day has changed.

        Args:
            record: The line to write, as `logging` hands it over.
        """
        try:
            day = datetime.date.fromtimestamp(record.created)
            if day != self._day or self._file is None:
                self._change_file(day)
            if self._file is not None:
                self._file.write(self.format(record) + '\n')
                self._file.flush()
        except Exception:  # noqa: BLE001 a logging fault must never stop the program
            self.handleError(record)

    def _change_file(self, day: datetime.date) -> None:
        if self._file is not None:
            self._file.close()
        self.folder.mkdir(parents=True, exist_ok=True)
        self._file = open(  # noqa: SIM115 kept open until the day changes or the program ends
            self.folder / f'{self.prefix}_{day.isoformat()}.log', 'a', encoding='utf-8'
        )
        self._day = day
        _remove_old_files(self.folder, day)

    def close(self) -> None:
        """Close the day's file."""
        if self._file is not None:
            self._file.close()
            self._file = None
        super().close()


def get(name: str) -> logging.Logger:
    """Return the logger for one part of the program.

    The same name always gives the same logger, in every module and thread.

    Args:
        name: The part of the program, for example 'session', 'video' or 'devices'. The
            logger's full name is 'maze.' followed by it.

    Returns:
        The logger. Lines written to it go to every destination of the program's logging.
    """
    _configure_once()
    return logging.getLogger(f'{_ROOT}.{name}')


def printed(*parts: object) -> str:
    """Return the text that print(*parts) would write, without the line end.

    For the lines that replaced a print() call and must still read the same: print() turns
    each part into text with str() and joins the parts with single spaces.

    Args:
        *parts: The values that were the arguments of print().

    Returns:
        The joined text.
    """
    return ' '.join(str(part) for part in parts)


def use_clock(clock: Clock) -> None:
    """Take the time of every later line from `clock`.

    Args:
        clock: The program's own time object: the `time` module on the rig, the simulated
            clock in a simulated run.
    """
    global _clock  # noqa: PLW0603 module state, set once at start-up
    _clock = clock


def name_thread(name: str) -> None:
    """Give the calling thread the name that its log lines carry.

    A thread started by Qt has no name of its own (Python calls it 'Dummy-' and a number).

    Args:
        name: The name, for example 'session-control'.
    """
    threading.current_thread().name = name


def start_uptime(folder: str | Path) -> None:
    """Start the uptime log and the capture of errors. Only the first call has an effect.

    From here on every line also goes to the day's file in `folder`, uncaught errors in any
    thread are logged as CRITICAL with their traceback, Qt's messages are logged, and a hard
    crash writes every thread's stack to the day's crash file in the same folder.

    Args:
        folder: Where the uptime and crash files are kept. It is made if it does not exist.
    """
    global _uptime, _crash_file  # noqa: PLW0603 module state, set once at start-up
    _configure_once()
    with _lock:
        if _uptime is not None:
            return
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        _uptime = _DailyFileHandler(folder, UPTIME_PREFIX)
        _uptime.setLevel(logging.DEBUG)
        _uptime.setFormatter(logging.Formatter(_FILE_FORMAT, datefmt=_DATE_FORMAT))
        logging.getLogger(_ROOT).addHandler(_uptime)

        today = datetime.date.fromtimestamp(_clock.time())
        _crash_file = open(  # noqa: SIM115 kept open for faulthandler until the program ends
            folder / f'{CRASH_PREFIX}_{today.isoformat()}.log', 'a', encoding='utf-8'
        )
        faulthandler.enable(file=_crash_file, all_threads=True)
        sys.excepthook = _log_uncaught
        threading.excepthook = _log_uncaught_in_thread
        _log_qt_messages()
    get('log').debug('uptime log started in %s, process %d', folder, os.getpid())


def copy_terminal() -> None:
    """Copy everything written to the terminal's descriptors into the uptime log as well.

    Text that a C library writes straight to the output or error descriptor never passes
    through Python, so the loggers do not see it. This puts a pipe in place of each descriptor.
    A thread per pipe passes the text on to the terminal and writes each whole line to the
    uptime log under the logger 'maze.terminal'. Call after start_uptime(). Only the first
    call has an effect. The descriptors are put back when the program ends.
    """
    global _terminal_out, _terminal_err  # noqa: PLW0603 module state, set once at start-up
    with _lock:
        if _uptime is None or _terminal_out is not None:
            return
        raw = logging.getLogger(_TERMINAL)
        raw.propagate = False  # these lines are on the terminal already: uptime log only
        raw.addHandler(_uptime)
        sys.stdout.flush()
        sys.stderr.flush()
        kept = []
        for descriptor in (_STDOUT_FD, _STDERR_FD):
            terminal = os.dup(descriptor)
            read_end, write_end = os.pipe()
            os.dup2(write_end, descriptor)
            os.close(write_end)
            thread = threading.Thread(
                target=_pass_on,
                args=(read_end, terminal, raw),
                daemon=True,
                name=f'terminal-copy-{descriptor}',
            )
            thread.start()
            _copy_threads.append(thread)
            kept.append(terminal)
        _terminal_out, _terminal_err = kept
        atexit.register(_give_terminal_back)


def start_session_file(folder: str | Path, stem: str) -> logging.Handler:
    """Also write every line, DEBUG included, to the session's own log file.

    Args:
        folder: The session's data folder, which must exist.
        stem: The file's name without its ending. The file is <folder>/<stem>.log.

    Returns:
        The destination that was added. Pass it to end_session_file() when the session is over.
    """
    _configure_once()
    handler = logging.FileHandler(Path(folder) / f'{stem}.log', encoding='utf-8')
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(logging.Formatter(_FILE_FORMAT, datefmt=_DATE_FORMAT))
    logging.getLogger(_ROOT).addHandler(handler)
    get('log').debug('session log opened: %s', handler.baseFilename)
    return handler


def end_session_file(handler: logging.Handler) -> None:
    """Stop writing to a session's log file and close it.

    Args:
        handler: What start_session_file() returned.
    """
    get('log').debug('session log closed')
    logging.getLogger(_ROOT).removeHandler(handler)
    handler.close()


def _configure_once() -> None:
    """Give the 'maze' logger its terminal destination, the first time it is needed."""
    global _configured  # noqa: PLW0603 the one piece of state this function exists to guard
    with _lock:
        if _configured:
            return
        default_record = logging.getLogRecordFactory()

        def record_with_program_time(*args: Any, **kwargs: Any) -> logging.LogRecord:
            record = default_record(*args, **kwargs)
            # to the nearest millisecond, the precision the files show (logging cuts off)
            now = round(_clock.time(), _MS_DIGITS)
            record.created = now
            record.msecs = round((now - int(now)) * _MS_PER_S)
            return record

        logging.setLogRecordFactory(record_with_program_time)
        root = logging.getLogger(_ROOT)
        root.setLevel(logging.DEBUG)
        root.propagate = False  # the settings of other libraries' loggers do not reach ours
        terminal = _TerminalHandler()
        terminal.setLevel(logging.INFO)
        terminal.setFormatter(logging.Formatter('%(message)s'))
        root.addHandler(terminal)
        _configured = True


def _remove_old_files(folder: Path, today: datetime.date) -> None:
    """Delete the uptime and crash files in `folder` that are more than KEEP_DAYS old."""
    for prefix in (UPTIME_PREFIX, CRASH_PREFIX):
        for path in folder.glob(f'{prefix}_*.log'):
            try:
                written = datetime.date.fromisoformat(path.stem[-_DATE_LENGTH:])
            except ValueError:
                continue  # not one of ours
            if (today - written).days > KEEP_DAYS:
                path.unlink(missing_ok=True)


def _log_uncaught(
    error_type: type[BaseException], error: BaseException, traceback: TracebackType | None
) -> None:
    """Stands in for sys.excepthook: log an uncaught error with its traceback as CRITICAL."""
    if issubclass(error_type, KeyboardInterrupt):
        sys.__excepthook__(error_type, error, traceback)
        return
    logging.getLogger(_ERROR).critical(
        'Uncaught error in thread %s',
        threading.current_thread().name,
        exc_info=(error_type, error, traceback),
    )


def _log_uncaught_in_thread(args: threading.ExceptHookArgs) -> None:
    """Stands in for threading.excepthook: the same for a thread started with `threading`."""
    if args.exc_value is None or issubclass(args.exc_type, SystemExit):
        return
    logging.getLogger(_ERROR).critical(
        'Uncaught error in thread %s',
        args.thread.name if args.thread is not None else 'unknown',
        exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
    )


def _log_qt_messages() -> None:
    """Send Qt's own messages to the logger 'maze.qt'. Does nothing where PyQt5 is missing."""
    try:
        from PyQt5.QtCore import QMessageLogContext, QtMsgType, qInstallMessageHandler
    except ImportError:
        return
    levels = {
        QtMsgType.QtDebugMsg: logging.DEBUG,
        QtMsgType.QtInfoMsg: logging.INFO,
        QtMsgType.QtWarningMsg: logging.WARNING,
        QtMsgType.QtCriticalMsg: logging.ERROR,
        QtMsgType.QtFatalMsg: logging.CRITICAL,
    }

    def log_message(kind: QtMsgType, context: QMessageLogContext, message: str | None) -> None:
        logging.getLogger(_QT).log(levels.get(kind, logging.WARNING), '%s', message)

    qInstallMessageHandler(log_message)


def _pass_on(read_end: int, terminal: int, raw: logging.Logger) -> None:
    """Pass what arrives on a pipe on to the terminal and log each whole line.

    Runs in its own thread until the pipe is closed.

    Args:
        read_end: The descriptor to read from.
        terminal: The terminal's own descriptor, which gets the text unchanged.
        raw: The logger that gets each line.
    """
    pending = b''
    while True:
        try:
            data = os.read(read_end, _PIPE_READ_BYTES)
        except OSError:
            break
        if not data:
            break
        try:
            os.write(terminal, data)
        except OSError:
            pass  # the terminal is gone (a closed launcher window): the log still gets it
        *lines, pending = (pending + data).split(b'\n')
        for line in lines:
            raw.info('%s', line.decode(errors='replace'))
    if pending:
        raw.info('%s', pending.decode(errors='replace'))
    os.close(read_end)


def _give_terminal_back() -> None:
    """Put the terminal's descriptors back at exit and wait for the copy threads to finish."""
    if _terminal_out is None or _terminal_err is None:
        return
    sys.stdout.flush()
    sys.stderr.flush()
    os.dup2(_terminal_out, _STDOUT_FD)  # closes the pipes' write ends, so the threads end
    os.dup2(_terminal_err, _STDERR_FD)
    for thread in _copy_threads:
        thread.join(_JOIN_SECONDS)
