"""A queue of commands with its own thread, for a device that must not hold the window.

The window (or any thread) hands a command to `Poster.post` and goes on at once. The
poster's thread runs the posted commands one after another, in the order posted. The
Modbus bus has one (`mazecontrol/modbus.py`) and the cue displays have one.
"""

import queue
import threading
import time
from collections.abc import Callable
from typing import Any

import sim

from mazecontrol import log

_log = log.get('devices')

if sim.enabled():
    import sim.clock

    time = sim.clock.time_module()  # type: ignore[assignment]  # waits are session time


class Poster:
    """Runs posted commands in order on a thread of its own.

    Attributes:
        name: The thread's name, which its log lines carry.
    """

    def __init__(self, name: str) -> None:
        """Set the queue up. The thread starts with the first posted command.

        Args:
            name: The thread's name, for example 'modbus-bus'.
        """
        self.name = name
        self._posted: queue.Queue[tuple[Callable[..., Any], tuple[Any, ...]]] = queue.Queue()
        self._worker: threading.Thread | None = None
        # For the simulation's frame-locked clock: whether the thread is waiting for a
        # command, and whether session time is held until it has taken the one just posted.
        self._state = threading.Lock()
        self._waiting = True
        self._held = False

    def post(self, call: Callable[..., Any], *args: Any) -> None:
        """Hand a command to the poster's thread and return at once.

        Posted commands run one after another in the order they were posted. A command
        that raises is logged and does not stop the ones after it.

        Args:
            call: The command, for example an actuator's `move_up`.
            *args: Its arguments.
        """
        if self._worker is None:
            self._worker = threading.Thread(target=self._work, daemon=True, name=self.name)
            self._worker.start()
        with self._state:
            self._posted.put((call, args))
            if sim.enabled() and self._waiting:
                # Session time stands still until the thread has taken the command. A
                # thread that is already working needs no hold: it is counted as working,
                # or it is waiting on the clock.
                self._waiting = False
                self._held = True
                sim.clock.hold()

    def _work(self) -> None:
        """Run the posted commands, forever. Runs in the poster's own thread."""
        while True:
            call, args = self._posted.get()
            with self._state:
                if self._held:
                    self._held = False
                    sim.clock.working()
                    sim.clock.release()
            try:
                call(*args)
            except Exception:  # the thread must outlive any one command
                _log.exception('posted command %s%s failed', getattr(call, '__name__', call), args)
            finally:
                with self._state:
                    self._posted.task_done()
                    if sim.enabled() and self._posted.empty():
                        self._waiting = True
                        sim.clock.idle()

    def finish(self, timeout: float = 5.0) -> bool:
        """Wait until every posted command has run.

        Args:
            timeout: The longest wait in seconds.

        Returns:
            True when nothing is left to run, False when the wait ran out.
        """
        step = 0.01
        for _ in range(int(timeout / step)):
            if not self._posted.unfinished_tasks:
                return True
            time.sleep(step)
        return not self._posted.unfinished_tasks
