"""Stand-in for the tracker Pi: a mock stream of blank frames that carry the coordinate data.

The real video workers connect to it exactly as they do to the Pi (request port 5101, publish
port 5102 on 127.0.0.1) and decode its frames unchanged. Each frame is 480 x 480 x 3 uint8,
packed with msgpack like the Pi's, with the per-frame data in the first eleven pixels of column
0, channel 0: step in rows 0-3 and time stamp (ms) in rows 4-7 as base-100 digits, lowest first;
x in row 8, y in row 9, zone in row 10. The picture is the simulated maze as the tracker's camera
would see it (sim/draw.py), or blank in a headless run.

Where the data comes from is the `source`: the hand-driven virtual subject (SubjectSource, the
default) or a recorded session's coordinate CSV (RecordedSource). Frames are sent on the
program's clock (sim/clock.py), so they keep pace with it whichever clock is in use.
"""

import csv
import os
import threading
import time as real_time
from collections.abc import Callable
from types import ModuleType

import msgpack
import msgpack_numpy
import numpy as np
import zmq

import sim
from sim import clock, record
from sim.tracker import subject

HOST = sim.HOST
PORT_REQ = 5101
PORT_SUB = 5102
# What sim.clock.time_module() gives: the `time` module itself or one of the two stand-ins
_Clock = ModuleType | clock.ScaledTime | clock.FrameTime
BLANK_LEVEL = 40  # grey level of the blank picture
TRACKING_MAX = 239  # largest tracking coordinate (the grid is 240 units on a side)


def make_frame(
    step: int, time_stamp: int, x: int, y: int, zone: int, picture: np.ndarray | None = None
) -> np.ndarray:
    """Write a frame's data into the first eleven pixels of column 0, channel 0.

    The layout is the Pi's (see the module docstring): step in rows 0-3 and time stamp in rows
    4-7 as base-100 digits, lowest first, then x, y and zone in rows 8, 9 and 10.

    Args:
        step: The frame's number in the stream.
        time_stamp: Session time of the frame, in milliseconds.
        x: Position along the south-to-north axis, in tracking units (0 to 239).
        y: Position along the west-to-east axis, in tracking units (0 to 239).
        zone: The zone the tracker reports for (x, y), 0 for none.
        picture: The camera picture to write the data into, 480 x 480 x 3 uint8. It is changed
            in place. With None a blank grey picture is made.

    Returns:
        The frame, 480 x 480 x 3 uint8: `picture` itself when one was given.
    """
    frame = np.full((480, 480, 3), BLANK_LEVEL, dtype=np.uint8) if picture is None else picture
    for row in range(4):
        frame[row, 0, 0] = (step // 100**row) % 100
        frame[4 + row, 0, 0] = (time_stamp // 100**row) % 100
    frame[8, 0, 0] = x
    frame[9, 0, 0] = y
    frame[10, 0, 0] = zone
    return frame


SETTLE = 1e-5  # session seconds the tracker parks after a frame (see _send_frames)


class SubjectSource:
    """Frames at a fixed rate reporting where the virtual subject is now."""

    def __init__(self, fps: float = 30) -> None:
        self.fps = fps  # frames per second of session time

    def start(self) -> None:
        """Begin a stream: the next frame is step 1."""
        self.step = 0

    def next(self) -> tuple[float, int, int, int, int, int]:
        """Move the walking rat by one frame and report where the subject is.

        Returns:
            (due, step, time_stamp, x, y, zone). `due` is the session time at which the frame
            is to be sent, in seconds since the stream started. `time_stamp` is the same time
            in whole milliseconds. x and y are in tracking units and zone is the Pi's zone for
            them.
        """
        from sim.rat import rat

        rat.step(1.0 / self.fps)  # the walking rat, when one is running, moves once per frame
        self.step += 1
        due = self.step / self.fps
        # 240-scale coordinates, as the Pi reports them
        return due, self.step, int(due * 1000), subject.x, subject.y, subject.zone


class RecordedSource:
    """Frames replaying a session's coordinate CSV (step, time_stamp, cord_x, cord_y, zone).

    Frames are due at the recorded intervals. After the last row the last frame repeats (`extra`
    counts the repeats), because the video worker waits for frames until it is told to stop.
    """

    def __init__(self, csv_path: str) -> None:
        with open(csv_path, newline='') as f:
            self.rows = [[int(value) for value in row] for row in list(csv.reader(f))[1:]]
        self.extra = 0
        # Some recordings begin with a frame whose data pixels were never set (a step and time
        # stamp in the tens of millions). Such a row is sent like any other, since the program
        # received it, but it is due when the next row is and does not count as the stream's time.
        self.times = [row[1] for row in self.rows]
        for index in range(len(self.rows) - 2, -1, -1):
            if self.times[index] > self.times[index + 1]:
                self.times[index] = self.times[index + 1]
        self.first_time_stamp, self.last_time_stamp = self.times[0], self.times[-1]

    def start(self) -> None:
        """Begin a stream: the next frame is the CSV's first row."""
        self.index = -1
        self.extra = 0

    def next(self) -> tuple[float, int, int, int, int, int]:
        """Report the next recorded row, or the last row again once the rows have run out.

        Returns:
            (due, step, time_stamp, x, y, zone). `due` is the session time at which the frame
            is to be sent, in seconds since the stream started: the recorded interval from the
            first row, plus 1/30 s for each repeat of the last row. The other five values are
            the row as recorded (time_stamp in milliseconds, x and y in tracking units).
        """
        if self.index < len(self.rows) - 1:
            self.index += 1
        else:
            self.extra += 1
        step, time_stamp, x, y, zone = self.rows[self.index]
        due = (self.times[self.index] - self.first_time_stamp) / 1000 + self.extra / 30
        return due, step, time_stamp, x, y, zone


class MockPi:
    """The mock tracker Pi: answers Start and Stop requests and publishes the frames.

    Creating it binds the two ports and starts two daemon threads, one that serves the requests
    and one that sends the frames. Use `start()` at the bottom of this module, which makes a
    single instance per process.

    Attributes:
        source: Where the frame data comes from (SubjectSource or RecordedSource). A change
            takes effect at the next Start.
        streaming: Set between a Start request and the next Stop.
        ready: Barrier the two threads and the constructor meet at once the ports are bound.
        frames: Frames sent since the last Start.
        consumed: Set by the harness (sim.attach). consumed(time_stamp) says whether the video
            worker has taken the frame with that time stamp. None outside the harness.
        took: Set by the harness. took(time_stamp) says whether the session video worker took
            that frame.
        stopping: Set by the harness. Says whether that worker has been told to stop.
        written: Set by the harness. Gives the count of frames the program has written to
            video files.
        hold_at: Frame-locked clock only. After the first frame at or past this time stamp
            (milliseconds) the stream, and with it session time, stands still until
            `hold_released` is set. A replay uses it to start the session at exactly the
            recorded moment.
        hold_max: Time stamps above it (milliseconds) are not real ones (see RecordedSource)
            and do not trigger the hold.
        hold_released: Set by the replay to end the hold.
        displayed: The rat as drawn: the virtual subject, or in a replay a stand-in put where
            the recording says.
    """

    def __init__(self, source: SubjectSource | RecordedSource | None = None) -> None:
        self.source: SubjectSource | RecordedSource = source or SubjectSource()
        self.streaming = threading.Event()
        self.ready = threading.Barrier(3)
        self.frames = 0
        # set by the harness: consumed(time_stamp) -> has the worker taken it?
        self.consumed: Callable[[int], bool] | None = None
        # set by the harness: took(time_stamp) -> did the session video worker take it?
        self.took: Callable[[int], bool] | None = None
        # set by the harness: has that worker been told to stop?
        self.stopping: Callable[[], bool] | None = None
        # set by the harness: frames the program has written to video files
        self.written: Callable[[], int] | None = None
        self._session_stream = False  # this stream's frames are taken by the session video worker
        # Frame-locked clock only: after the first frame at or past `hold_at` (a time stamp) the
        # stream, and with it session time, stands still until `hold_released` is set. A replay
        # uses it to start the session at exactly the recorded moment.
        self.hold_at: int | None = None
        self.hold_max = float('inf')  # time stamps above it are not real ones (see RecordedSource)
        self.hold_released = threading.Event()
        # The rat as drawn: the virtual subject, or in a replay a stand-in put where the
        # recording says
        self.displayed = subject
        self._last_xy: tuple[int, int] | None = None  # tracking units, the last frame drawn
        self._pace = float(os.environ.get('MAZE_CONTROL_SIM_PACE', '0') or 0)
        # (real time in seconds, time stamp in milliseconds) of a paced stream's first frame
        self._pace_start: tuple[float, int] | None = None
        threading.Thread(target=self._serve_requests, daemon=True, name='sim-pi-req').start()
        threading.Thread(target=self._send_frames, daemon=True, name='sim-pi-frames').start()
        self.ready.wait(5)

    def _serve_requests(self) -> None:
        """Answer Start and Stop like the Pi's script."""
        server_rep = zmq.Context.instance().socket(zmq.REP)
        server_rep.bind(f'tcp://{HOST}:{PORT_REQ}')
        self.ready.wait()
        while True:
            message = server_rep.recv_string()
            if message == 'Start':
                self.frames = 0
                self._session_stream = False
                clock.hold()  # no session time passes while the stream gets going (released below)
                self.streaming.set()
                server_rep.send_string('0')  # the Pi answers with its process ID
                record.log('pi', 'start', source=type(self.source).__name__)
            else:
                self.streaming.clear()
                server_rep.send_string('Closing Video')
                record.log('pi', 'stop', frames=self.frames)

    def _send_frames(self) -> None:
        server_pub = zmq.Context.instance().socket(zmq.PUB)
        server_pub.bind(f'tcp://{HOST}:{PORT_SUB}')
        self.ready.wait()
        time = clock.time_module()
        while True:
            self.streaming.wait()
            source = self.source
            source.start()
            # let the worker's subscription settle, so no first frames are lost
            real_time.sleep(0.3)
            t_start = time.time()
            clock.release()
            while self.streaming.is_set():
                due, step, time_stamp, x, y, zone = source.next()
                clock.sleep_until(t_start + due)
                if not self.streaming.is_set():
                    break
                written = self.written() if self.written else 0
                server_pub.send(
                    msgpack.packb(
                        make_frame(step, time_stamp, x, y, zone, self._picture(x, y, zone)),
                        default=msgpack_numpy.encode,
                    )
                )
                self.frames += 1
                self._wait_until_consumed(time, time_stamp, written)
                if clock.frame_locked():
                    # The session worker reacts to a frame at the instant it arrives (it
                    # waits for frames, not for the clock). This thread parks for a moment
                    # of session time, and the clock wakes it only once every thread that
                    # reacts to the frame has finished. Otherwise source.next() below, which
                    # moves the rat by the doors and the session's step, would run while the
                    # session worker is still changing them, and chance would decide the run.
                    time.sleep(SETTLE)

    def _picture(self, x: int, y: int, zone: int) -> np.ndarray | None:
        """Draw the camera picture for a frame, or give None (blank) in a headless run."""
        if sim.headless():
            return None
        from sim import draw, maze, tracker

        if isinstance(self.source, SubjectSource):
            self.displayed = subject
        else:  # a replay: draw a rat where the recorded coordinates put it
            if self.displayed is subject:
                self.displayed = tracker.Subject()
            if (
                zone == 0
                and x == 0
                and y == 0
                or not (0 <= x <= TRACKING_MAX and 0 <= y <= TRACKING_MAX)
            ):
                self.displayed.present = False
            else:
                north, east = maze.tracking_to_world(x, y)
                self.displayed.north, self.displayed.east, self.displayed.present = (
                    north,
                    east,
                    True,
                )
                if (x, y) != self._last_xy and self._last_xy is not None:
                    self.displayed.heading = float(
                        np.degrees(np.arctan2(y - self._last_xy[1], x - self._last_xy[0])) % 360
                    )
                self._last_xy = (x, y)
        return draw.camera_frame(self.displayed, maze.rig.doors_up)

    def _wait_until_consumed(self, time: _Clock, time_stamp: int, written: int) -> None:
        """Hold session time until the video worker has taken the frame.

        Frame-locked clock only. When the frame is taken by the session video worker, the wait
        lasts until that worker has finished with the frame (its last step is to write it to the
        video file, and `written` is the count before sending). Otherwise a stop that falls
        while the worker is still busy with a frame is or is not seen before the next frame, by
        chance. The waits for the worker are in real time and give up 2 seconds after the frame
        was sent. The pace of a watched run (MAZE_CONTROL_SIM_PACE) and a replay's hold
        (`hold_at`) are then applied by the two helpers below, which have no time limit.

        Args:
            time: The program's clock (sim.clock.time_module()), touched while waiting so the
                frame-locked clock knows this thread is busy.
            time_stamp: The frame's time stamp, in milliseconds of session time.
            written: Count of frames written to video files before this frame was sent.
        """
        if not clock.frame_locked() or self.consumed is None:
            return
        deadline = real_time.time() + 2.0
        while self.streaming.is_set() and real_time.time() < deadline:
            # took and written are set together with consumed (sim.attach), which is not None here
            if self.consumed(time_stamp) and not (
                self.took(time_stamp) and self.written() <= written  # type: ignore[misc]  # see above
            ):
                break
            time.touch()
            real_time.sleep(0.0001)
        # once the session video worker that takes this stream is told to stop, wait for its Stop
        if self.took is not None and self.took(time_stamp):
            self._session_stream = True
        # stopping is set together with took (sim.attach)
        if self._session_stream and self.stopping():  # type: ignore[misc]  # see above
            while self.streaming.is_set() and real_time.time() < deadline:
                time.touch()
                real_time.sleep(0.0001)
        self._hold_to_pace(time, time_stamp)
        self._hold_until_released(time, time_stamp)

    def _hold_to_pace(self, time: _Clock, time_stamp: int) -> None:
        # MAZE_CONTROL_SIM_PACE=<n>: a watched run, held to n times real time
        if self._pace:
            if self.frames == 1:
                self._pace_start = (real_time.time(), time_stamp)
            # _pace_start was set at the stream's first frame
            due = self._pace_start[0] + (time_stamp - self._pace_start[1]) / 1000.0 / self._pace  # type: ignore[index]  # see above
            while self.streaming.is_set() and real_time.time() < due:
                time.touch()
                real_time.sleep(0.0005)

    def _hold_until_released(self, time: _Clock, time_stamp: int) -> None:
        if self.hold_at is not None and self.hold_at <= time_stamp <= self.hold_max:
            while self.streaming.is_set() and not self.hold_released.is_set():
                time.touch()
                real_time.sleep(0.0005)
            self.hold_at = None


_pi: MockPi | None = None


def start(source: SubjectSource | RecordedSource | None = None) -> MockPi:
    """Start the mock Pi once per process, or change the running one's source.

    Args:
        source: Where the frames' data comes from. On the first call None gives a
            SubjectSource. On later calls None leaves the source as it is.

    Returns:
        The process's one mock Pi.
    """
    global _pi
    if _pi is None:
        _pi = MockPi(source)
    elif source is not None:
        _pi.source = source
    return _pi
