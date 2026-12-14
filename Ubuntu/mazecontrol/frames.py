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
"""

import logging

import numpy as np

LATE_FACTOR = 1.5  # a frame is late when it comes this many frame periods after the last
MS_PER_S = 1000
# The frame's data pixels, in column 0 of channel 0: four rows of two decimal digits each
STEP_ROWS = (0, 1, 2, 3)  # least significant first
TIME_STAMP_ROWS = (4, 5, 6, 7)
DIGIT_PAIR = 100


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
