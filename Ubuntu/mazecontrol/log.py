"""The control program's logging: one set-up for the whole process, built on `logging`.

Each part of the program asks for its own named logger with get(), for example
get('session'), and writes lines to it with .debug(), .info(), .warning(), .error() and
.critical(). All of them are children of one logger, 'maze', which holds the destinations.
The set-up is made once, the first time any logger is asked for, whichever thread asks.

Stage 1 (now): the only destination is the terminal, which shows INFO and above as the bare
message. A line logged with printed() therefore reads exactly as the print() call it replaces.
The session file, the uptime file and the capture of uncaught errors come in the next stage.
"""

import logging
import sys
import threading

_ROOT = 'maze'  # the name of the logger that every logger from get() is a child of
_lock = threading.Lock()
_configured = False


class _TerminalHandler(logging.Handler):
    """Writes each line to whatever sys.stdout is at that moment.

    logging.StreamHandler keeps the stream it was made with. This one looks sys.stdout up for
    every line, so a stream put in its place later (the simulation's recorder of printed
    lines, a launcher's redirection) still receives the lines.
    """

    def emit(self, record: logging.LogRecord) -> None:
        """Write one formatted line and its line end to sys.stdout in a single call.

        Args:
            record: The line to write, as `logging` hands it over.
        """
        try:
            sys.stdout.write(self.format(record) + '\n')
        except Exception:  # noqa: BLE001 a logging fault must never stop the program
            self.handleError(record)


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


def _configure_once() -> None:
    """Give the 'maze' logger its destinations, the first time it is needed."""
    global _configured  # noqa: PLW0603 the one piece of state this module exists to guard
    with _lock:
        if _configured:
            return
        root = logging.getLogger(_ROOT)
        root.setLevel(logging.DEBUG)
        root.propagate = False  # the settings of other libraries' loggers do not reach ours
        terminal = _TerminalHandler()
        terminal.setLevel(logging.INFO)
        terminal.setFormatter(logging.Formatter('%(message)s'))
        root.addHandler(terminal)
        _configured = True
