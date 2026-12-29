"""Track the rat on the maze and stream the camera picture to the control computer.

Runs on the tracker Pi in place of MotionTrack_ZeroMQ_picam2_mwb.py, with the same command line,
ports, messages and frame layout. The control programs launch the tracker by that name, so this
file is installed on the Pi under it.

Two threads share the work. The main thread captures frames and answers the control computer's
requests. The tracking thread finds the rat, writes the result into the picture and publishes it.
Each captured frame is a separate array that one thread owns at a time, so a frame cannot change
while it is being tracked or sent. Captured frames wait in a queue for the tracking thread, so
every frame is tracked and published in the order captured, and a slow frame only makes the
ones behind it late. The session's record needs every frame; a program that acts on the rat's
position should use the newest frame it has received.

If the camera stops delivering frames, the log says so and the program goes on answering
requests, so 'Stop' still ends it.

Requests (REP socket, port 5101): 'Start' begins publishing and is answered with the process ID;
'Stop' ends the program. Frames (PUB socket, port 5102): the picture, height x width x 3 uint8,
packed with msgpack. The first eleven pixels of column 0, channel 0 carry the data: step in rows
0-3 and time stamp (ms) in rows 4-7 as base-100 digits, lowest first; x in row 8, y in row 9,
zone in row 10.
"""

from __future__ import annotations

import argparse
import logging
import os
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, NamedTuple

import cv2
import msgpack
import msgpack_numpy
import numpy as np
import picamera2
import zmq
from libcamera import controls

log = logging.getLogger('tracker')

PORT_REQUEST = 5101
PORT_FRAMES = 5102
REPLY_LINGER_MS = 1000  # time the last answer is given to leave before the socket closes

CAMERA_SETTLE = 4.0  # seconds between starting the camera and the first tracked frame
CAMERA_BUFFERS = 6
CAMERA_WAIT = 1.0  # seconds without a frame before the camera counts as stalled
# Frames that may wait for the tracking. Four let it catch up after a slow frame or two and
# keep the newest frame at most four frame periods late.
QUEUE_FRAMES = 4
BRIGHTNESS = 0.1
ISO_PER_GAIN = 100  # ISO 100 is an analogue gain of 1

# In the home folder, where the launch over ssh starts; the control program copies it from there
START_TIME_FILE = Path('ntp_start_time.csv')

GRID = 240  # tracking units on a side; one unit is one pixel of the low-resolution picture
MAZE_CENTRE = (120, 120)  # tracking units; reported until the rat is first seen
BACKGROUND_HISTORY = 500  # frames
CLOSING_SIZE = 20  # pixels; joins the pieces of one moving rat
BLUR_SIZE = 5  # pixels; removes specks
MAX_CONTOURS = 3  # more moving shapes than this is a change of light, not a rat

# The parts of the picture where the rat cannot be, painted black before tracking.
# Corners are (x, y) in tracking units.
MASK_POLYGONS = (
    # The doors and their shadows at the four outer junctions
    ((92, 0), (92, 52), (113, 52), (113, 41), (126, 41), (126, 53), (145, 53), (145, 0),
     (137, 0), (137, 16), (101, 16), (101, 0)),
    ((187, 92), (239, 92), (239, 101), (223, 101), (223, 138), (239, 138), (239, 146),
     (187, 146), (187, 126), (199, 126), (199, 113), (187, 113)),
    ((92, 186), (114, 186), (114, 198), (126, 198), (126, 186), (147, 186), (147, 239),
     (137, 239), (137, 221), (100, 221), (100, 239), (92, 239)),
    ((0, 93), (52, 93), (52, 112), (43, 112), (43, 126), (53, 126), (53, 147), (0, 147),
     (0, 137), (17, 137), (17, 102), (0, 102)),
    # The outer edge of each junction
    ((115, 0), (120, 0), (120, 7), (115, 7)),
    ((232, 117), (239, 117), (239, 121), (232, 121)),
    ((115, 232), (121, 232), (121, 239), (115, 239)),
    ((0, 117), (8, 117), (8, 122), (0, 122)),
    # The doors of the centre junction
    ((89, 89), (152, 89), (152, 152), (127, 152), (127, 127), (142, 127), (142, 113),
     (127, 113), (127, 98), (114, 98), (114, 113), (99, 113), (99, 127), (113, 127),
     (113, 141), (127, 141), (127, 141), (127, 152), (89, 152)),
)  # fmt: skip
# The open floor between the arms, as opposite corners
MASK_RECTANGLES = (
    ((29, 32), (114, 113)),
    ((126, 29), (207, 113)),
    ((30, 126), (114, 208)),
    ((126, 126), (209, 209)),
)


class Zone(NamedTuple):
    """A zone of the maze: a box, cut to a triangle at the four reward corners.

    The limits are in tracking units and belong to the zone. A position is inside when it is in
    the box and slope_x * x + slope_y * y is at most `limit`. The defaults leave the box whole.
    """

    number: int
    x_min: int
    x_max: int
    y_min: int
    y_max: int
    slope_x: int = 0
    slope_y: int = 0
    limit: int = 0

    def contains(self, x: int, y: int) -> bool:
        """Say whether a position, in tracking units, is inside the zone."""
        in_box = self.x_min <= x <= self.x_max and self.y_min <= y <= self.y_max
        return in_box and self.slope_x * x + self.slope_y * y <= self.limit


# Some zones overlap by a few units. The first match counts, so the order matters.
ZONES = (
    Zone(1, 0, 47, 0, 47, 1, 1, 47),  # reward corner
    Zone(2, 43, 97, 0, 35),
    Zone(3, 98, 138, 0, 35),
    Zone(4, 139, 194, 0, 35),
    Zone(5, 193, 239, 0, 47, -1, 1, -193),  # reward corner
    Zone(6, 0, 34, 45, 100),
    Zone(7, 96, 138, 36, 96),
    Zone(8, 205, 239, 41, 97),
    Zone(9, 0, 34, 101, 139),
    Zone(10, 35, 95, 103, 137),
    Zone(11, 96, 143, 97, 142),
    Zone(12, 144, 204, 98, 139),
    Zone(13, 205, 239, 98, 139),
    Zone(14, 0, 34, 140, 196),
    Zone(15, 102, 137, 143, 204),
    Zone(16, 205, 239, 140, 195),
    Zone(17, 0, 46, 194, 239, 1, -1, -194),  # reward corner
    Zone(18, 43, 97, 205, 239),
    Zone(19, 98, 139, 205, 239),
    Zone(20, 140, 195, 205, 239),
    Zone(21, 192, 239, 192, 239, -1, -1, -431),  # reward corner
)


def zone_at(x: int, y: int) -> int:
    """Return the zone that covers a position.

    Args:
        x: Tracking units from the south edge, 0 to 239.
        y: Tracking units from the west edge, 0 to 239.

    Returns:
        The zone number, 1 to 21, or 0 where no zone covers the position.
    """
    return next((zone.number for zone in ZONES if zone.contains(x, y)), 0)


class Frame(NamedTuple):
    """One captured frame.

    Attributes:
        picture: What is sent, height x width x 3 uint8.
        small: What is tracked, GRID x GRID x 3 uint8. The same view at low resolution.
        time_stamp: Milliseconds from the start of the video to the capture.
    """

    picture: np.ndarray
    small: np.ndarray
    time_stamp: int


class FrameQueue:
    """Hands frames from the capture thread to the tracking thread, in the order captured.

    A frame waits here while the tracking is busy, so a slow frame delays the ones after it
    and none is lost. Only when the tracking is so far behind that QUEUE_FRAMES are waiting is
    the oldest of them dropped, and counted.

    Attributes:
        dropped: Frames dropped because the queue was full.
        most_waiting: The largest number of frames that have waited at once.
    """

    def __init__(self) -> None:
        self.dropped = 0
        self.most_waiting = 0
        self._changed = threading.Condition()
        self._frames: deque[Frame] = deque(maxlen=QUEUE_FRAMES)
        self._closed = False

    def put(self, frame: Frame) -> None:
        """Add a frame behind the ones that are waiting.

        When the queue is full the oldest waiting frame is dropped, and the log gets its time
        stamp, which is the time missing from the stream.
        """
        dropped = None
        with self._changed:
            if len(self._frames) == QUEUE_FRAMES:
                dropped = self._frames.popleft()
                self.dropped += 1
            self._frames.append(frame)
            self.most_waiting = max(self.most_waiting, len(self._frames))
            self._changed.notify()
        if dropped is not None:  # logged after the lock is released, so the tracking is not held up
            log.warning(
                'dropped the frame captured at %d ms; the queue was full', dropped.time_stamp
            )

    def take(self) -> Frame | None:
        """Wait for a frame and take the oldest. Returns None once close() has been called."""
        with self._changed:
            self._changed.wait_for(lambda: self._closed or bool(self._frames))
            return None if self._closed else self._frames.popleft()

    def close(self) -> None:
        """End the handover: take() stops waiting and returns None from now on."""
        with self._changed:
            self._closed = True
            self._changed.notify()


class Tracker:
    """Finds the rat as the largest moving shape in the low-resolution picture.

    Attributes:
        position: Where the rat was last seen, as (x, y) in tracking units.
    """

    def __init__(self, threshold: int) -> None:
        """Set up the background model.

        Args:
            threshold: Squared distance from the background, in variances, above which a pixel
                counts as moving.
        """
        self.position = MAZE_CENTRE
        self._background = cv2.createBackgroundSubtractorMOG2(
            history=BACKGROUND_HISTORY, varThreshold=threshold, detectShadows=False
        )
        self._closing = np.ones((CLOSING_SIZE, CLOSING_SIZE), np.uint8)
        self._mask = np.full((GRID, GRID, 3), 255, np.uint8)
        for polygon in MASK_POLYGONS:
            cv2.fillPoly(self._mask, [np.array(polygon, np.int32)], (0, 0, 0))
        for corner, opposite in MASK_RECTANGLES:
            cv2.rectangle(self._mask, corner, opposite, (0, 0, 0), cv2.FILLED)

    def update(self, small: np.ndarray) -> tuple[int, int]:
        """Track one picture.

        The position is the centre of the moving shape's bounding box. It stays where it was
        when nothing moves, and when there are too many shapes to tell which one is the rat.

        Args:
            small: The low-resolution picture, GRID x GRID x 3 uint8. It is not changed.

        Returns:
            The rat's position as (x, y) in tracking units, each from 0 to 239.
        """
        moving = self._background.apply(cv2.bitwise_and(small, self._mask))
        moving = cv2.morphologyEx(moving, cv2.MORPH_CLOSE, self._closing)
        moving = cv2.medianBlur(moving, BLUR_SIZE)
        contours, _ = cv2.findContours(moving, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
        if 1 <= len(contours) <= MAX_CONTOURS:
            x, y, width, height = cv2.boundingRect(max(contours, key=cv2.contourArea))
            self.position = (x + width // 2, y + height // 2)
        return self.position


def stamp(picture: np.ndarray, step: int, time_stamp: int, x: int, y: int) -> None:
    """Write a frame's data into its picture, in the layout the module docstring gives.

    Args:
        picture: The picture to send, height x width x 3 uint8. It is changed in place.
        step: The frame's number, from 1.
        time_stamp: Milliseconds from the start of the video to the capture.
        x: The rat's position, in tracking units.
        y: The rat's position, in tracking units.
    """
    digits = [number // 100**place % 100 for number in (step, time_stamp) for place in range(4)]
    data = (*digits, x, y, zone_at(x, y))
    picture[: len(data), 0, 0] = data


class TrackingThread(threading.Thread):
    """Tracks every frame it is handed and, once told to, publishes it.

    Tracking runs from the first frame, so that the background is learned by the time the
    control program asks for the stream. The steps count tracked frames, published or not.
    Frames still waiting when the control computer says 'Stop' are not tracked.

    Attributes:
        publish: Set to begin publishing.
        steps: Frames tracked so far.
        error: What ended the thread early, or None.
    """

    def __init__(self, frames: FrameQueue, tracker: Tracker, socket: Any) -> None:
        super().__init__(name='tracking')
        self.publish = threading.Event()
        self.steps = 0
        self.error: Exception | None = None
        self._frames = frames
        self._tracker = tracker
        self._socket = socket  # used by this thread alone once it runs

    def run(self) -> None:
        """Track and publish until the queue is closed."""
        try:
            while (frame := self._frames.take()) is not None:
                self._handle(frame)
        except Exception as error:  # the main thread raises it, whatever it is
            self.error = error

    def _handle(self, frame: Frame) -> None:
        """Track one frame and publish it if publishing has begun."""
        self.steps += 1
        x, y = self._tracker.update(frame.small)
        if self.publish.is_set():
            stamp(frame.picture, self.steps, frame.time_stamp, x, y)
            self._socket.send(msgpack.packb(frame.picture, default=msgpack_numpy.encode))


def answer(message: str, publish: threading.Event) -> tuple[str, bool]:
    """Act on a request from the control computer.

    Args:
        message: The request.
        publish: Set when the request is 'Start'.

    Returns:
        The answer to send, and whether the program goes on.
    """
    if message == 'Start' and not publish.is_set():
        publish.set()
        return str(os.getpid()), True
    if not publish.is_set():
        return 'Closing Video: Wrong start message sent', False
    if message == 'Stop':
        return 'Closing Video', False
    return "Send 'Stop' to close video", True


class FrameSource:
    """Takes frames from the camera one at a time, with a limit on the wait for each.

    The camera's plain call waits for ever when the camera stops delivering, and the program
    could then not answer 'Stop'. Here the camera is asked for a frame and signals when it has
    one. After CAMERA_WAIT without a signal the caller gets None and can do its other work; the
    request stays with the camera, so a later call returns the frame if the camera recovers.
    A stall and its end go to the log.

    Time stamps come from the monotonic clock, which does not jump when the Pi's time of day
    is corrected.
    """

    def __init__(self, camera: Any) -> None:
        """Begin the video: time stamps count from this moment.

        Args:
            camera: The running camera.
        """
        self._camera = camera
        self._start = time.monotonic()
        self._arrived = threading.Event()
        self._job: Any = None  # the camera's pending request, or None
        self._asked = 0.0  # monotonic seconds
        self._moment = 0.0  # monotonic seconds, when the frame arrived
        self._stalled = False

    def _signal(self, _job: Any) -> None:
        """Note the arrival of the frame. The camera's own thread calls this."""
        self._moment = time.monotonic()
        self._arrived.set()

    def next_frame(self) -> Frame | None:
        """Wait up to CAMERA_WAIT for the camera's next frame.

        Returns:
            The frame, whose arrays are copies that belong to the caller, or None when the
            camera has not delivered one in that time.
        """
        if self._job is None:
            self._arrived.clear()
            self._asked = time.monotonic()
            self._job = self._camera.capture_arrays(['main', 'lores'], signal_function=self._signal)
        if not self._arrived.wait(CAMERA_WAIT):
            if not self._stalled:
                self._stalled = True
                log.error('no frame from the camera for %.0f s', CAMERA_WAIT)
            return None
        (picture, small), _ = self._camera.wait(self._job)
        self._job = None
        if self._stalled:
            self._stalled = False
            log.warning('the camera gave a frame again after %.1f s', self._moment - self._asked)
        # The camera pads each row of the small picture; the padding is cut off
        small = cv2.cvtColor(small, cv2.COLOR_YUV420p2BGR)[:, :GRID]
        return Frame(picture, small, int((self._moment - self._start) * 1000))


def stream(camera: Any, request: Any, thread: TrackingThread, frames: FrameQueue) -> None:
    """Capture frames and answer requests until the control computer says 'Stop'.

    Args:
        camera: The running camera.
        request: The REP socket the requests come in on.
        thread: The tracking thread, already started.
        frames: The queue to that thread.

    Raises:
        RuntimeError: The tracking thread has failed.
    """
    start_time = (
        time.time()
    )  # read together with the source's own clock, before the file is written
    source = FrameSource(camera)
    START_TIME_FILE.write_text(str(start_time))
    captured = 0
    going = True
    while going:
        frame = source.next_frame()
        if frame is not None:
            frames.put(frame)
            captured += 1
        if thread.error is not None:
            raise RuntimeError('tracking failed') from thread.error
        if request.poll(0):
            message = request.recv_string()
            reply, going = answer(message, thread.publish)
            request.send_string(reply)
            log.info('received %r, answered %r', message, reply)
    log.info(
        'captured %d frames, tracked %d, dropped %d, most waiting %d',
        captured,
        thread.steps,
        frames.dropped,
        frames.most_waiting,
    )


def open_camera(options: argparse.Namespace) -> Any:
    """Start the camera with fixed exposure and automatic white balance off.

    Args:
        options: The command line's values (see parse_arguments).

    Returns:
        The running camera. Its 'main' stream is the picture to send and its 'lores' stream the
        one to track.
    """
    camera = picamera2.Picamera2()
    camera.configure(
        camera.create_video_configuration(
            main={'size': (options.width, options.height), 'format': 'RGB888'},
            lores={'size': (GRID, GRID)},
            buffer_count=CAMERA_BUFFERS,
        )
    )
    frame_duration = 1_000_000 // options.fps  # microseconds
    camera.set_controls(
        {
            'Brightness': BRIGHTNESS,
            'ExposureTime': options.shutter,
            'AwbEnable': False,
            'AwbMode': controls.AwbModeEnum.Custom,
            'FrameDurationLimits': (frame_duration, frame_duration),
            'AeEnable': False,
            'AnalogueGain': options.iso // ISO_PER_GAIN,
        }
    )
    camera.start()
    time.sleep(CAMERA_SETTLE)
    return camera


def parse_arguments() -> argparse.Namespace:
    """Read the command line. Every value is optional and they come in this order."""
    parser = argparse.ArgumentParser(description='Track the rat and stream the camera picture.')
    parser.add_argument('fps', type=int, nargs='?', default=30, help='frames per second')
    parser.add_argument(
        'threshold', type=int, nargs='?', default=200, help='what counts as moving, in variances'
    )
    parser.add_argument('width', type=int, nargs='?', default=480, help='of the picture, pixels')
    parser.add_argument('height', type=int, nargs='?', default=480, help='of the picture, pixels')
    parser.add_argument('iso', type=int, nargs='?', default=800, help='sensitivity')
    parser.add_argument('shutter', type=int, nargs='?', default=8000, help='in microseconds')
    return parser.parse_args()


def main() -> None:
    """Run the tracker from launch until the control computer says 'Stop'."""
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    options = parse_arguments()
    log.info('process %d, %s', os.getpid(), options)

    context = zmq.Context()
    camera = open_camera(options)
    try:
        request = context.socket(zmq.REP)
        request.setsockopt(zmq.LINGER, REPLY_LINGER_MS)
        request.bind(f'tcp://*:{PORT_REQUEST}')
        publisher = context.socket(zmq.PUB)
        publisher.setsockopt(zmq.LINGER, 0)
        publisher.bind(f'tcp://*:{PORT_FRAMES}')
        frames = FrameQueue()
        thread = TrackingThread(frames, Tracker(options.threshold), publisher)
        thread.start()
        try:
            stream(camera, request, thread, frames)
        finally:
            frames.close()
            thread.join()
    finally:
        camera.close()
        context.destroy()
    log.info('closed')


if __name__ == '__main__':
    main()
