"""Clocks for SIL runs. main_ryan.py's `time` is whatever time_module() returns.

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
"""

import os
import threading
import time as real_time

GRACE = 0.05  # real seconds without clock activity after which a busy thread is taken to have ended


def speed():
    return float(os.environ.get('MAZE_CONTROL_SIM_SPEED', '1'))


def frame_locked():
    return os.environ.get('MAZE_CONTROL_SIM_CLOCK', '') == 'frame'


class ScaledTime:
    """Stands in for the `time` module: scaled time() and sleep(), everything else unchanged."""

    def __init__(self, speed):
        self.speed = speed
        self._t0 = real_time.time()

    def time(self):
        return self._t0 + (real_time.time() - self._t0) * self.speed

    def sleep(self, seconds):
        real_time.sleep(seconds / self.speed)

    def __getattr__(self, name):
        return getattr(real_time, name)


class FrameTime:
    """Stands in for the `time` module with scheduler-driven session time (see the module text)."""

    def __init__(self):
        self.now = real_time.time()
        self.cv = threading.Condition()
        self.parked = {}  # thread ident -> session time at which it wakes
        self.busy = set()  # threads woken by the scheduler that have not parked again
        self.holds = 0  # while above zero, session time stands still (see hold())
        self.starting = 0  # threads started (QThread.start) that have not parked yet
        self.last_activity = real_time.time()
        self.changes = 0
        self.gui_thread = None
        self.pinger = None
        self.pong = 0
        self.ticks = 0
        threading.Thread(target=self._schedule, daemon=True, name='sim-clock').start()

    def __getattr__(self, name):
        return getattr(real_time, name)

    def time(self):
        return self.now

    def sleep(self, seconds):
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

    def hold(self):
        """Stop session time until release(), for work that takes real time but no session time."""
        with self.cv:
            self.holds += 1

    def release(self):
        with self.cv:
            self.holds -= 1
            self._touch()

    def thread_starting(self):
        """A thread is being started. Session time waits until it parks for the first time (or the
        grace period passes), so its first wait is counted from the time it was started at.
        """
        with self.cv:
            self.starting += 1
            self._touch()

    def touch(self):
        """Called by a busy thread that is still working, so the scheduler keeps waiting for it."""
        with self.cv:
            self.last_activity = real_time.time()

    def _touch(self):
        self.last_activity = real_time.time()
        self.changes += 1
        self.cv.notify_all()

    def attach_gui(self, pinger):
        """Give the scheduler a way to wait until the GUI thread has handled what is queued for it."""
        with self.cv:
            self.gui_thread = threading.get_ident()
            self.pinger = pinger
            self.busy.discard(self.gui_thread)

    def gui_handled(self, number):
        with self.cv:
            self.pong = number
            self.cv.notify_all()

    def _drain_gui(self):
        """Wait (lock held on entry and exit) until the GUI thread has run what was queued, or is parked."""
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

    def _schedule(self):
        with self.cv:
            while True:
                # 1. wait until some thread is parked and none is still reacting
                while not self.parked or self.busy or self.holds or self.starting:
                    self.cv.wait(GRACE if self.busy or self.starting else None)
                    if (
                        self.busy or self.starting
                    ) and real_time.time() - self.last_activity >= GRACE:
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


_clock = None


def time_module():
    """The `time` to use: one shared FrameTime or ScaledTime, or the real module."""
    global _clock
    if _clock is None:
        if frame_locked():
            _clock = FrameTime()
        elif speed() != 1:
            _clock = ScaledTime(speed())
        else:
            _clock = real_time
    return _clock


def sleep_until(session_time):
    clock = time_module()
    clock.sleep(
        max(session_time - clock.time(), 0)
    )  # a frame that took long to draw is already due


def attach_gui():
    """Call once from the GUI thread after QApplication exists. Does nothing for the other clocks."""
    clock = time_module()
    if not isinstance(clock, FrameTime):
        return
    from PyQt5.QtCore import QObject, QThread, pyqtSignal

    # tell the clock whenever the program starts a thread
    start_thread = QThread.start

    def start_and_tell_clock(thread, *args):
        clock.thread_starting()
        return start_thread(thread, *args)

    QThread.start = start_and_tell_clock

    class Pinger(QObject):
        ping = pyqtSignal(int)

    pinger = Pinger()
    pinger.ping.connect(clock.gui_handled)  # queued: emitted from the scheduler thread
    clock.attach_gui(pinger)


def hold():
    clock = time_module()
    if isinstance(clock, FrameTime):
        clock.hold()


def release():
    clock = time_module()
    if isinstance(clock, FrameTime):
        clock.release()
