"""Clocks for SIL runs.

main_ryan.py's `time` is whatever time_module() returns. Session time is the time the program
sees through that object, in seconds. Real time is the machine's own clock.

- Real clock (default): the `time` module itself.
- Scaled clock (MAZE_CONTROL_SIM_SPEED=N): N times faster than real. Simple, but a run only
  stays true while the machine keeps up with the frames (on the rig: fine at 2, not at 4).
- Frame-locked clock (MAZE_CONTROL_SIM_CLOCK=frame): session time does not follow the real
  clock at all. Every thread that calls time.sleep() is parked with its wake time, and a
  scheduler thread moves session time straight to the earliest wake time once nothing is still
  reacting to the previous one: every thread it woke is parked again and the GUI thread has
  handled everything queued for it. The mock Pi's frame thread is one of the parked threads
  (it sleeps until each frame is due, sends it, and stays "busy" until the video worker has
  taken it), so the frames set the pace and a run is the same at any machine speed. Every wait
  in the program keeps its length in session time.
  A woken thread that never sleeps on the clock again (it ended, or it waits for a message)
  is given up after GRACE of real time, but only once the operating system shows that no
  thread of the process is still working, so a busy machine cannot move session time early.
"""

import os
import threading
import time as real_time
from types import ModuleType
from typing import Any

# Real seconds without clock activity after which the scheduler looks at whether the threads it
# is waiting for have stopped for good (ended, or waiting for something other than the clock).
GRACE = 0.05
# Where Linux lists this process's threads. Elsewhere the folder does not exist.
_THREADS_DIR = '/proc/self/task'
# The share of a look's real time that the threads may have run, or waited for a processor,
# and still count as stopped. A thread that is still working takes close to all of it.
_IDLE_SHARE = 0.5
_NS_PER_S = 1e9


def _threads_at_work() -> tuple[bool, float] | None:
    """Say whether any other thread of this process is working, from the operating system.

    A woken thread that never sleeps on the clock again has either stopped (it ended, or it
    waits for a message or a lock) or is still working but slowly, because the machine is busy.
    Real time cannot tell the two apart. The operating system can: a working thread is running,
    waiting for a processor or waiting for the disk.

    Returns:
        None where the operating system does not list threads (anything but Linux). Otherwise
        a pair: whether a thread other than the caller is running, waiting for a processor or
        waiting for the disk at this moment, and the seconds that all those threads together
        have run or waited for a processor so far.
    """
    me = str(threading.get_native_id())
    working = False
    total_ns = 0
    try:
        for thread_id in os.listdir(_THREADS_DIR):
            if thread_id == me:
                continue
            try:
                with open(f'{_THREADS_DIR}/{thread_id}/stat') as stat_file:
                    # the state letter follows the thread's name, which is in parentheses
                    state = stat_file.read().rpartition(')')[2].split()[0]
                with open(f'{_THREADS_DIR}/{thread_id}/schedstat') as schedstat_file:
                    ran_ns, waited_ns = schedstat_file.read().split()[:2]
            except (OSError, IndexError, ValueError):
                continue  # the thread ended while it was being read
            working = working or state in ('R', 'D')
            total_ns += int(ran_ns) + int(waited_ns)
    except OSError:
        return None
    return working, total_ns / _NS_PER_S


def speed() -> float:
    """Return the scaled clock's speed as a multiple of real time (MAZE_CONTROL_SIM_SPEED).

    The default is 1, which means the real clock.
    """
    return float(os.environ.get('MAZE_CONTROL_SIM_SPEED', '1'))


def frame_locked() -> bool:
    """Say whether the frame-locked clock is selected (MAZE_CONTROL_SIM_CLOCK=frame)."""
    return os.environ.get('MAZE_CONTROL_SIM_CLOCK', '') == 'frame'


class ScaledTime:
    """Stands in for the `time` module: scaled time() and sleep(), everything else unchanged.

    Attributes:
        speed: How many session seconds pass in one real second.
    """

    def __init__(self, speed: float) -> None:
        self.speed = speed
        self._t0 = real_time.time()

    def time(self) -> float:
        """Return the session time in seconds, on the scale of time.time().

        Session time starts at the real time this clock was made and then runs `speed` times
        faster than real time.
        """
        return self._t0 + (real_time.time() - self._t0) * self.speed

    def sleep(self, seconds: float) -> None:
        """Wait for a length of session time.

        Args:
            seconds: The wait in session seconds. The real wait is this divided by `speed`.
        """
        real_time.sleep(seconds / self.speed)

    def __getattr__(self, name: str) -> Any:
        return getattr(real_time, name)


class FrameTime:
    """Stands in for the `time` module with scheduler-driven session time (see the module text).

    Attributes:
        now: The session time in seconds, on the scale of time.time(). It starts at the real
            time this clock was made and is moved only by the scheduler thread.
        cv: The condition variable that guards every attribute below and wakes parked threads.
        parked: For each parked thread (by thread ident), the session time at which it wakes.
        busy: The threads woken by the scheduler that have not parked again.
        holds: While above zero, session time stands still (see hold()).
        starting: The number of threads started (QThread.start) that have not parked yet.
        last_activity: The real time, in seconds, of the last clock activity.
        idle_look: The real time of the scheduler's last look at the threads it is waiting for,
            and the seconds they had worked by then. None when there is no such look to compare
            with (see _threads_still_working()).
        changes: A count of the state changes, which the scheduler uses to see that something
            happened while it waited for the GUI thread.
        gui_thread: The GUI thread's ident, or None before attach_gui().
        pinger: The Qt object whose `ping` signal reaches the GUI thread, or None before
            attach_gui().
        pong: The number of the last ping the GUI thread has handled.
        ticks: The number of times the scheduler has moved session time.
    """

    def __init__(self) -> None:
        # Started on a whole second, so that a time written to the millisecond (a log line's)
        # is the same distance from the session's start in every run.
        self.now = float(int(real_time.time()))
        self.cv = threading.Condition()
        self.parked: dict[int, float] = {}  # thread ident -> session time at which it wakes
        self.busy: set[int] = set()  # threads woken by the scheduler that have not parked again
        self.holds = 0  # while above zero, session time stands still (see hold())
        self.starting = 0  # threads started (QThread.start) that have not parked yet
        self.last_activity = real_time.time()
        self.idle_look: tuple[float, float] | None = None
        self.changes = 0
        self.gui_thread: int | None = None
        self.pinger: Any = None
        self.pong = 0
        self.ticks = 0
        threading.Thread(target=self._schedule, daemon=True, name='sim-clock').start()

    def __getattr__(self, name: str) -> Any:
        return getattr(real_time, name)

    def time(self) -> float:
        """Return the session time in seconds, on the scale of time.time()."""
        return self.now

    def sleep(self, seconds: float) -> None:
        """Park the calling thread until session time has advanced by `seconds`.

        The thread is recorded with its wake time and waits until the scheduler thread moves
        session time to that wake time. A wait of zero or less returns at once and does not
        park the thread.

        Args:
            seconds: The wait in session seconds.
        """
        if seconds <= 0:
            return
        me = threading.get_ident()
        with self.cv:
            if me not in self.busy and me != self.gui_thread and self.starting:
                self.starting -= 1  # a thread parking for the first time: it has got going
            self.busy.discard(me)
            self.parked[me] = self.now + seconds
            self._touch()
            while me in self.parked:
                self.cv.wait()

    def hold(self) -> None:
        """Stop session time until release(), for work that takes real time but no session time."""
        with self.cv:
            self.holds += 1

    def release(self) -> None:
        """Undo one hold(). Session time may move again once every hold has been released."""
        with self.cv:
            self.holds -= 1
            self._touch()

    def working(self) -> None:
        """Count the calling thread as reacting, as if the scheduler had just woken it.

        For a thread that waits for work on something other than the clock (a queue): it calls
        this when it takes work and idle() when the work is done, so session time does not
        move while it works.
        """
        with self.cv:
            self.busy.add(threading.get_ident())
            self._touch()

    def idle(self) -> None:
        """Undo working(): the calling thread has finished its work."""
        with self.cv:
            self.busy.discard(threading.get_ident())
            self._touch()

    def thread_starting(self) -> None:
        """Tell the clock that a thread is being started.

        Session time waits until the thread parks for the first time (or the grace period
        passes), so its first wait is counted from the time it was started at.
        """
        with self.cv:
            self.starting += 1
            self._touch()

    def touch(self) -> None:
        """Called by a busy thread that is still working, so the scheduler keeps waiting for it."""
        with self.cv:
            self.last_activity = real_time.time()

    def _threads_still_working(self) -> bool:
        """Decide, after GRACE without clock activity, whether to keep waiting for the threads.

        The first call after any clock activity only notes how much the threads have worked and
        asks for one more GRACE. The next call gives the threads up only if none is working at
        that moment and they worked for less than _IDLE_SHARE of the time in between. So on a
        slow or busy machine the scheduler waits longer instead of moving session time early,
        which made one run in several dozen differ. Call with `cv` held.

        Returns:
            True to wait another GRACE. False when the threads have stopped, and always where
            the operating system does not list threads (GRACE alone decides there).
        """
        look = _threads_at_work()
        if look is None:
            return False
        now = real_time.time()
        working, worked = look
        earlier = self.idle_look
        self.idle_look = (now, worked)
        if (
            earlier is None
            or earlier[0] < self.last_activity
            or working
            or worked - earlier[1] > _IDLE_SHARE * (now - earlier[0])
        ):
            self.last_activity = now
            return True
        self.idle_look = None
        return False

    def _touch(self) -> None:
        self.last_activity = real_time.time()
        self.changes += 1
        self.cv.notify_all()

    def attach_gui(self, pinger: object) -> None:
        """Give the scheduler a way to wait until the GUI thread has handled what is queued for it.

        Call from the GUI thread, because the calling thread is recorded as the GUI thread.

        Args:
            pinger: A Qt object that lives in the GUI thread and has a `ping` signal carrying
                an int, connected to gui_handled().
        """
        with self.cv:
            self.gui_thread = threading.get_ident()
            self.pinger = pinger
            self.busy.discard(self.gui_thread)

    def gui_handled(self, number: int) -> None:
        """Record that the GUI thread has handled a ping, and wake the scheduler.

        The GUI thread runs this as the slot of the pinger's signal, so everything queued for
        the GUI thread before that ping has been handled.

        Args:
            number: The number the scheduler sent with the ping.
        """
        with self.cv:
            self.pong = number
            self.cv.notify_all()

    def _drain_gui(self) -> None:
        """Wait until the GUI thread has run what was queued, or is parked.

        The lock is held on entry and on exit.
        """
        if self.pinger is None:
            return
        number = self.pong + 1
        self.cv.release()
        try:
            self.pinger.ping.emit(number)
        finally:
            self.cv.acquire()
        deadline = real_time.time() + 1.0
        while (
            self.pong < number
            and self.gui_thread not in self.parked
            and real_time.time() < deadline
        ):
            self.cv.wait(0.05)

    def _schedule(self) -> None:
        with self.cv:
            while True:
                # 1. wait until some thread is parked and none is still reacting
                while not self.parked or self.busy or self.holds or self.starting:
                    self.cv.wait(GRACE if self.busy or self.starting else None)
                    if (
                        self.busy or self.starting
                    ) and real_time.time() - self.last_activity >= GRACE:
                        if self._threads_still_working():
                            continue
                        self.busy.clear()
                        self.starting = 0
                # 2. let the GUI thread finish what those threads queued for it
                changes = self.changes
                self._drain_gui()
                if (
                    self.changes != changes
                    or self.busy
                    or self.holds
                    or self.starting
                    or not self.parked
                ):
                    continue
                # 3. move session time to the earliest wake time and release those threads
                self.now = max(self.now, min(self.parked.values()))
                for ident in [i for i, wake in self.parked.items() if wake <= self.now]:
                    del self.parked[ident]
                    if ident != self.gui_thread:
                        self.busy.add(ident)
                self.ticks += 1
                self._touch()


_clock: ModuleType | ScaledTime | FrameTime | None = None


def time_module() -> ModuleType | ScaledTime | FrameTime:
    """Return the `time` to use: one shared FrameTime or ScaledTime, or the real module.

    The choice is made on the first call, from the environment variables in the module text,
    and every later call returns the same object.

    Returns:
        An object with the `time` module's interface. Its time() and sleep() work in session
        seconds.
    """
    global _clock
    if _clock is None:
        if frame_locked():
            _clock = FrameTime()
        elif speed() != 1:
            _clock = ScaledTime(speed())
        else:
            _clock = real_time
    return _clock


def sleep_until(session_time: float) -> None:
    """Wait until the shared clock reaches a session time.

    Args:
        session_time: The time to wait for, in session seconds on the scale of time.time().
            A time already past gives no wait.
    """
    clock = time_module()
    # a frame that took long to draw is already due
    clock.sleep(max(session_time - clock.time(), 0))


def attach_gui() -> None:
    """Let the frame-locked clock wait on the GUI thread and learn of each thread start.

    Call once from the GUI thread after QApplication exists. Does nothing for the other clocks.
    """
    clock = time_module()
    if not isinstance(clock, FrameTime):
        return
    from PyQt5.QtCore import QObject, QThread, pyqtSignal

    # tell the clock whenever the program starts a thread
    start_thread = QThread.start

    def start_and_tell_clock(thread: QThread, *args: 'QThread.Priority') -> None:
        clock.thread_starting()
        return start_thread(thread, *args)

    # The wrapper replaces a method of the Qt class on purpose, which mypy does not allow
    QThread.start = start_and_tell_clock  # type: ignore[method-assign, assignment]  # see above

    class Pinger(QObject):
        ping = pyqtSignal(int)

    pinger = Pinger()
    pinger.ping.connect(clock.gui_handled)  # queued: emitted from the scheduler thread
    clock.attach_gui(pinger)


def hold() -> None:
    """Stop session time until release(). Does nothing unless the clock is frame-locked."""
    clock = time_module()
    if isinstance(clock, FrameTime):
        clock.hold()


def release() -> None:
    """Undo one hold(). Does nothing unless the clock is frame-locked."""
    clock = time_module()
    if isinstance(clock, FrameTime):
        clock.release()


def working() -> None:
    """Count the calling thread as reacting. Does nothing unless the clock is frame-locked."""
    clock = time_module()
    if isinstance(clock, FrameTime):
        clock.working()


def idle() -> None:
    """Undo working(). Does nothing unless the clock is frame-locked."""
    clock = time_module()
    if isinstance(clock, FrameTime):
        clock.idle()
