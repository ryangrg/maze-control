"""Watch the tracker's frames for gaps in the frame counter and for late frames.

The Pi tracker numbers every frame it captures (the step) and stamps it with the time since
it started, in milliseconds. Both travel in the first pixels of the frame. The control
program can lose frames without noticing, because it only ever sees the frames that arrive.
A FrameWatch is told the step and the time stamp of each frame that arrives, and logs:

- a gap: the step is more than one above the last, so frames in between never arrived;
- a late frame: the step follows the last, but the Pi captured it later than the frame rate
  allows;
- a counter that did not advance: the same or an earlier step, as after a frame that could
  not be decoded or a tracker that restarted.

summary() logs the totals when the stream ends.

A FrameSignal is how a thread waits for the tracker's next frame. The video worker
publishes each frame's values to it, and a thread that acts on the rat's position waits on
it, so that thread looks once for every frame and not at a fixed interval.
"""

import logging
import threading
from typing import NamedTuple

import numpy as np
import sim

LATE_FACTOR = 1.5  # a frame is late when it comes this many frame periods after the last
MS_PER_S = 1000
# The frame's data pixels, in column 0 of channel 0: four rows of two decimal digits each
STEP_ROWS = (0, 1, 2, 3)  # least significant first
TIME_STAMP_ROWS = (4, 5, 6, 7)
DIGIT_PAIR = 100

if sim.enabled():
    import sim.clock  # the frame-locked clock is told who waits for a frame


class FrameValues(NamedTuple):
    """What one frame says about the rat.

    Attributes:
        step: The frame's number from the tracker.
        time_stamp: The tracker's time for the frame, in milliseconds since it started.
        x: The rat's position along the tracker's x axis, in tracking units.
        y: The rat's position along the tracker's y axis, in tracking units.
        zone: The maze zone the rat is in.
    """

    step: int
    time_stamp: int
    x: int
    y: int
    zone: int


class FrameSignal:
    """Wakes waiting threads when a frame arrives, and keeps the newest frame's values.

    Attributes:
        latest: The values of the newest frame published, all zero before the first.
    """

    def __init__(self) -> None:
        """Start with no frame published."""
        self.latest = FrameValues(0, 0, 0, 0, 0)
        self._arrived = threading.Condition()
        self._count = 0
        self._wakes = 0
        # For the simulation's frame-locked clock: each waiting thread, and whether session
        # time is held until that thread has taken the frame just published.
        self._waiting: dict[int, bool] = {}

    @property
    def count(self) -> int:
        """The number of frames published so far."""
        return self._count

    def publish(self, values: FrameValues) -> None:
        """Take in a frame and wake every thread that waits for one.

        Args:
            values: The frame's values.
        """
        with self._arrived:
            self.latest = values
            self._count += 1
            self._wake_waiting()

    def wake(self) -> None:
        """Wake every waiting thread without a frame.

        For a change the waiting threads must see at once, such as the end of a session or
        of the stream: their wait returns the count they already had.
        """
        with self._arrived:
            self._wakes += 1
            self._wake_waiting()

    def _wake_waiting(self) -> None:
        """Wake the waiting threads. The caller holds the condition."""
        if sim.enabled():
            for thread, held in self._waiting.items():
                if not held:
                    # Session time stands still until that thread has reacted
                    self._waiting[thread] = True
                    sim.clock.hold()
        self._arrived.notify_all()

    def wait(self, seen: int, limit: float) -> int:
        """Wait for a frame the caller has not seen yet.

        Returns at once when one has been published since `seen`. The wait also ends on
        wake(), and at the limit, which is there so that a stream that stops cannot hold
        the caller: it then gets `seen` back and can do its other checks.

        Args:
            seen: The count this method returned to the caller last time, 0 at first.
            limit: The longest wait, in seconds of the computer's own clock.

        Returns:
            The number of frames published so far. It equals `seen` when no frame came.
        """
        me = threading.get_ident()
        with self._arrived:
            if self._count == seen:
                if sim.enabled():
                    sim.clock.idle()  # waiting for a frame, not reacting to the clock
                wakes = self._wakes
                self._waiting[me] = False
                self._arrived.wait_for(lambda: self._count != seen or self._wakes != wakes, limit)
                if self._waiting.pop(me):
                    sim.clock.working()
                    sim.clock.release()
            return self._count


def counters(frame: np.ndarray) -> tuple[int, int]:
    """Read the step and the time stamp from a frame's data pixels.

    Args:
        frame: A frame as the tracker sends it, before the program rotates it.

    Returns:
        The step (frames captured since the tracker started) and the time stamp in
        milliseconds since the tracker started.
    """

    def number(rows: tuple[int, ...]) -> int:
        return sum(int(frame[row, 0, 0]) * DIGIT_PAIR**place for place, row in enumerate(rows))

    return number(STEP_ROWS), number(TIME_STAMP_ROWS)


class FrameWatch:
    """Logs gaps, late frames and a counter that does not advance, one line for each.

    Attributes:
        received: Frames seen so far.
        gaps: Places where one or more frames are missing.
        missing: Frames that never arrived, summed over the gaps.
        late: Frames captured later than LATE_FACTOR frame periods after the one before.
        stalled: Frames whose step was not above the last step.
    """

    def __init__(self, fps: float, logger: logging.Logger) -> None:
        """Start watching a stream.

        Args:
            fps: The frame rate the tracker was asked for, in frames per second.
            logger: Where the lines go.
        """
        self._late_ms = LATE_FACTOR * MS_PER_S / fps
        self._period_ms = MS_PER_S / fps
        self._logger = logger
        self._step: int | None = None
        self._time_stamp = 0
        self.received = 0
        self.gaps = 0
        self.missing = 0
        self.late = 0
        self.stalled = 0

    def frame(self, step: int, time_stamp: int) -> None:
        """Take in one frame that arrived.

        Args:
            step: The frame's number from the tracker.
            time_stamp: The tracker's time for the frame, in milliseconds since it started.
        """
        self.received += 1
        last, last_time = self._step, self._time_stamp
        self._step, self._time_stamp = step, time_stamp
        if last is None:
            return
        apart = time_stamp - last_time
        if step <= last:
            self.stalled += 1
            self._logger.warning('frame counter did not advance: step %d after step %d', step, last)
        elif step > last + 1:
            self.gaps += 1
            self.missing += step - last - 1
            self._logger.warning(
                'frame gap: %d missing between step %d and step %d (%d ms apart)',
                step - last - 1,
                last,
                step,
                apart,
            )
        elif apart > self._late_ms:
            self.late += 1
            self._logger.warning(
                'late frame: step %d captured %d ms after step %d, expected %d ms',
                step,
                apart,
                last,
                round(self._period_ms),
            )

    def summary(self) -> None:
        """Log the totals for the stream, as a warning if anything was wrong."""
        clean = not (self.gaps or self.late or self.stalled)
        self._logger.log(
            logging.INFO if clean else logging.WARNING,
            'frames: %d received, %d missing in %d gaps, %d late, %d without a new step',
            self.received,
            self.missing,
            self.gaps,
            self.late,
            self.stalled,
        )
