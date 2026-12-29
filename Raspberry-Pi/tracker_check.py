"""Check motion_tracker.py on any computer, with a stand-in for the camera.

    python Raspberry-Pi/tracker_check.py [launcher ...]

Four checks: the zone of every position, and the data written for a run of pictures, both equal
to those of the tracker it replaces (MotionTrack_ZeroMQ_picam2_mwb.py); what a full queue
drops and logs; a camera that stops delivering; and the whole program,
streaming from a camera whose frames come in bursts faster than the tracking, publishes every
captured frame once and in order, with each picture whole and carrying its own frame's position
and time. With a launcher (a command) the
last check runs that in place of motion_tracker.py.

Needs numpy, opencv-python, pyzmq, msgpack and msgpack-numpy. Uses ports 5101 and 5102.
"""

from __future__ import annotations

import ctypes
import importlib
import multiprocessing
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import cv2
import msgpack
import msgpack_numpy
import numpy as np
import zmq

HERE = Path(__file__).resolve().parent
OLD_TRACKER = 'MotionTrack_ZeroMQ_picam2_mwb'
GRID = 240
SIZE = (480, 480, 3)
THRESHOLD = 1000
PICTURES = 600
STREAMED = 400  # frames read from the running program
LEARNING = 200  # frames left out first, while the background is being learned
WAIT_MS = 10000
STALL_VARIABLE = 'TRACKER_CHECK_STALL'
STALL_AFTER = 30  # frames the stand-in camera gives before it stops, in the stall check
STALL_WAIT = 2.5  # seconds the stall check lets the tracker run without frames
BURST = 3  # frames the stand-in camera gives with no wait between them, so that they queue
BURST_PAUSE = 0.03  # seconds before the next burst, for the tracking to catch up
# The closing step moves the square's centre by up to 4 units at the picture's edge. The places
# below are at least 19 units apart, so this still tells one frame's position from the next.
POSITION_TOLERANCE = 5
# Corners of the square in the stand-in camera's picture, clear of the masks. There are enough
# that each place is empty in most frames, or the square would be learned as background.
SIDE = 12
ALONG = (32, 51, 70, 149, 168, 187)
CORNERS = [(a, side) for a in ALONG for side in (8, 219)]
CORNERS += [(side, a) for a in ALONG for side in (8, 219)]
PLACES = CORNERS[:23]  # a prime number, so that skipping every second frame still visits them all

# The stand-in camera. Every picture is filled with one value, the frame's number modulo 256;
# pixel (0, 1) has the whole number. The small picture has a bright square whose place also
# follows from the number. The capture times go to a file, one line for each frame.
FAKE_CAMERA = f"""
import os
import threading
import time
import cv2
import numpy as np

PLACES = {PLACES}
STALL = int(os.environ.get('{STALL_VARIABLE}', '0'))  # frames before the camera stops


class Job:
    result = None


class Picamera2:
    def create_video_configuration(self, **options):
        return options

    def configure(self, config):
        self.number = 0
        self.times = open('capture_times.txt', 'w')

    def set_controls(self, values):
        pass

    def start(self):
        pass

    def capture_arrays(self, names, wait=None, signal_function=None):
        if signal_function is None:
            return self._produce()
        job = Job()

        def run():
            job.result = self._produce()
            signal_function(job)

        threading.Thread(target=run, daemon=True).start()
        return job

    def wait(self, job):
        return job.result

    def _produce(self):
        if STALL and self.number >= STALL:
            time.sleep(3600)  # the camera has stopped delivering
        if self.number % {BURST} == 0:
            time.sleep({BURST_PAUSE})
        self.number += 1
        picture = np.full((480, 480, 3), self.number % 256, np.uint8)
        picture[0, 1] = [self.number >> shift & 255 for shift in (0, 8, 16)]
        small = np.full((240, 256, 3), 40, np.uint8)
        x, y = PLACES[self.number % len(PLACES)]
        small[y:y + {SIDE}, x:x + {SIDE}] = 220
        self.times.write(f'{{time.time()}}\\n')
        self.times.flush()
        return (picture, cv2.cvtColor(small, cv2.COLOR_BGR2YUV_I420)), {{}}

    def close(self):
        self.times.close()
"""
LOG_FILE = 'tracker_log.txt'
FAKE_CONTROLS = """
class controls:
    class AwbModeEnum:
        Custom = 0
"""


def load(name: str) -> ModuleType:
    """Import a tracker with empty modules in place of the camera's libraries."""
    fakes = {'picamera2': ModuleType('picamera2'), 'libcamera': mock.MagicMock()}
    with (
        mock.patch.dict(sys.modules, fakes),
        mock.patch.object(sys, 'path', [str(HERE), *sys.path]),
    ):
        return importlib.import_module(name)


def pictures() -> list[np.ndarray]:
    """Make small pictures that lead the tracker through each of its cases.

    Noise throughout; a square that walks along the arms, rests, and is joined by one to four
    others; and stretches with nothing moving.
    """
    random = np.random.default_rng(1)
    made = []
    for index in range(PICTURES):
        picture = random.integers(30, 50, (GRID, GRID, 3), np.uint8)
        others = index // 40 % 6
        for square in range(others):
            x, y = random.integers(0, GRID - 20, 2)
            side = 8 + 3 * square
            cv2.rectangle(picture, (int(x), int(y)), (int(x) + side, int(y) + side), (230,) * 3, -1)
        if index // 25 % 4:
            along = index * 3 % 200
            corner = (along, 10) if index // 200 % 2 else (12, along)
            cv2.rectangle(picture, corner, (corner[0] + 18, corner[1] + 18), (200, 210, 220), -1)
        made.append(picture)
    return made


def old_results(old: Any, small_pictures: list[np.ndarray]) -> list[list[int]]:
    """Run the old tracker's image process on the pictures, one at a time, without a race.

    Returns:
        The eleven values it wrote for each picture.
    """
    small_size = (GRID, GRID, 3)
    process_data = multiprocessing.Array(ctypes.c_uint8, int(np.prod(small_size)))
    send_data = multiprocessing.Array(ctypes.c_uint8, int(np.prod(SIZE)))
    small = np.frombuffer(process_data.get_obj(), 'uint8').reshape(small_size)
    sent = np.frombuffer(send_data.get_obj(), 'uint8').reshape(SIZE)
    old.send_data_np = sent  # the old script reads it as a global
    end, waiting, sending = (SimpleNamespace(value=value) for value in (0, 1, 1))
    stamp = SimpleNamespace(value=0.0)
    arguments = SimpleNamespace(argv=['', '30', str(THRESHOLD)])
    thread = threading.Thread(
        target=old.processImage,
        args=(
            process_data,
            arguments,
            small_size,
            end,
            waiting,
            stamp,
            send_data,
            SIZE,
            sending,
            None,
        ),
    )
    results = []
    pause = threading.Event()  # never set; a wait that the patched sleep below does not affect
    sys.setswitchinterval(1e-4)  # the old script spins while it waits, which holds up this thread
    with mock.patch.object(old.time, 'sleep'):  # it ends with a wait of 5 seconds
        thread.start()
        for index, picture in enumerate(small_pictures):
            np.copyto(small, picture)
            stamp.value = time_stamp(index) / 1000
            waiting.value = 0
            while waiting.value == 0:
                assert thread.is_alive()
                pause.wait(0.0005)
            results.append([int(value) for value in sent[:11, 0, 0]])
        end.value = 1
        thread.join()
    return results


def time_stamp(index: int) -> int:
    """Give a picture's time stamp in milliseconds, spread to reach all four of its digits."""
    return index * 32768 + 125 * (index % 8)


def check_zones(new: Any, old: Any) -> None:
    """Compare the zone at every position."""
    for x in range(GRID):
        for y in range(GRID):
            assert new.zone_at(x, y) == old.return_zone(x, y), (x, y)
    print(f'zones: equal at all {GRID * GRID} positions')


def check_tracking(new: Any, old: Any) -> None:
    """Compare the data written for each picture."""
    small_pictures = pictures()
    expected = old_results(old, [picture.copy() for picture in small_pictures])
    tracker = new.Tracker(THRESHOLD)
    for index, picture in enumerate(small_pictures):
        x, y = tracker.update(picture)
        sent = np.zeros(SIZE, np.uint8)
        new.stamp(sent, index + 1, time_stamp(index), x, y)
        assert sent[:11, 0, 0].tolist() == expected[index], (
            index,
            sent[:11, 0, 0],
            expected[index],
        )
    places = len({tuple(row[8:10]) for row in expected})
    print(f'tracking: equal for all {PICTURES} pictures ({places} different positions)')


def check_queue(new: Any) -> None:
    """Fill the queue past its size: the oldest frames go, each with a line in the log."""
    queue, extra = new.FrameQueue(), 2
    blank = np.zeros(1, np.uint8)
    with mock.patch.object(new.log, 'warning') as warning:
        for index in range(new.QUEUE_FRAMES + extra):
            queue.put(new.Frame(blank, blank, 100 * index))
    assert [call.args[1] for call in warning.call_args_list] == [0, 100]  # their time stamps
    assert (queue.dropped, queue.most_waiting) == (extra, new.QUEUE_FRAMES)
    left = [queue.take().time_stamp for _ in range(new.QUEUE_FRAMES)]
    assert left == [100 * index for index in range(extra, new.QUEUE_FRAMES + extra)]
    queue.close()
    assert queue.take() is None
    print('queue: a full queue drops the oldest frame and logs its time; the rest stay in order')


def receive(
    launcher: list[str], folder: str, streamed: int = STREAMED, stall_after: int = 0
) -> tuple[list[np.ndarray], int]:
    """Run a tracker as the control program does and take frames from it.

    Args:
        launcher: The command that starts the tracker.
        folder: Where it runs, and where the stand-in camera and the log go.
        streamed: Frames to take, after the first LEARNING.
        stall_after: Frames after which the stand-in camera stops delivering; 0 for never. The
            tracker is then left without frames for STALL_WAIT before it is told to stop.

    Returns:
        The frames, and the program's exit status.
    """
    environment = {'PYTHONPATH': folder, STALL_VARIABLE: str(stall_after)}
    for name, text in (('picamera2.py', FAKE_CAMERA), ('libcamera.py', FAKE_CONTROLS)):
        Path(folder, name).write_text(text)
    command = [*launcher, '30', str(THRESHOLD), '480', '480', '4000', '4000']
    context = zmq.Context()
    with open(Path(folder, LOG_FILE), 'w') as log_file:
        process = subprocess.Popen(  # noqa: S603 (the command is the person's own)
            command, cwd=folder, env=environment, start_new_session=True, stderr=log_file
        )
    try:
        request, subscriber = context.socket(zmq.REQ), context.socket(zmq.SUB)
        for socket, port in ((request, 5101), (subscriber, 5102)):
            socket.setsockopt(zmq.RCVTIMEO, WAIT_MS)
            socket.connect(f'tcp://127.0.0.1:{port}')
        subscriber.setsockopt_string(zmq.SUBSCRIBE, '')
        request.send_string('Start')
        assert int(request.recv_string()) == process.pid
        time.sleep(STALL_WAIT if stall_after else 0)
        for _ in range(LEARNING if streamed else 0):
            subscriber.recv()
        frames = [
            msgpack.unpackb(subscriber.recv(), object_hook=msgpack_numpy.decode)
            for _ in range(streamed)
        ]
        request.send_string('Hello')
        assert request.recv_string() == "Send 'Stop' to close video"
        request.send_string('Stop')
        assert request.recv_string() == 'Closing Video'
        return frames, process.wait(10)
    finally:
        if process.poll() is None:  # with its child processes, if it has any
            os.killpg(process.pid, signal.SIGKILL)
        context.destroy(linger=0)


def check_stream(launcher: list[str]) -> None:
    """Check each frame the running program sends against the camera's own record of it."""
    with tempfile.TemporaryDirectory() as folder:
        frames, status = receive(launcher, folder)
        times = [float(line) for line in Path(folder, 'capture_times.txt').read_text().split()]
        start_time = float(Path(folder, 'ntp_start_time.csv').read_text())
        log_text = Path(folder, LOG_FILE).read_text()
    faults = {
        'lost step': 0,
        'missing frame': 0,
        'torn picture': 0,
        'wrong time': 0,
        'wrong position': 0,
    }
    numbers, previous = [], None
    for frame in frames:
        digits = [int(value) for value in frame[:11, 0, 0]]
        step, sent_time = (
            sum(digits[first + place] * 100**place for place in range(4)) for first in (0, 4)
        )
        number = sum(int(value) << shift for value, shift in zip(frame[0, 1], (0, 8, 16)))
        numbers.append(number)
        faults['lost step'] += previous is not None and step != previous + 1
        faults['missing frame'] += previous is not None and number != numbers[-2] + 1
        faults['torn picture'] += bool((frame[:, 2:] != number % 256).any())
        # Stamped after this frame's capture and before the next one's; 1 ms for the rounding
        since_start = [(moment - start_time) * 1000 for moment in times[number - 1 : number + 1]]
        faults['wrong time'] += not since_start[0] - 1 <= sent_time <= since_start[1]
        faults['wrong position'] += any(
            abs(value - corner - SIDE / 2) > POSITION_TOLERANCE
            for value, corner in zip(digits[8:10], PLACES[number % len(PLACES)])
        )
        previous = step
    print(f'stream: {STREAMED} frames of {numbers[-1] - numbers[0] + 1} captured, {faults}')
    assert not any(faults.values())
    summary = re.search(r'dropped (\d+), most waiting (\d+)', log_text)
    if summary:  # motion_tracker.py's own count; another launcher has none
        print(f'stream: the tracker dropped {summary[1]}, with at most {summary[2]} frames waiting')
        assert int(summary[1]) == 0
        assert int(summary[2]) > 1, 'the bursts did not make frames wait'
    assert status == 0


def check_stall() -> None:
    """Stop the stand-in camera: the tracker logs it, still answers, and ends on 'Stop'."""
    with tempfile.TemporaryDirectory() as folder:
        launcher = [sys.executable, str(HERE / 'motion_tracker.py')]
        _, status = receive(launcher, folder, streamed=0, stall_after=STALL_AFTER)
        log_text = Path(folder, LOG_FILE).read_text()
    assert 'no frame from the camera' in log_text, log_text
    assert status == 0
    print('stall: with the camera stopped the tracker logged it, answered and ended on Stop')


def main() -> None:
    """Run the checks. An assertion fails when one does not pass."""
    new, old = load('motion_tracker'), load(OLD_TRACKER)
    check_zones(new, old)
    check_tracking(new, old)
    check_queue(new)
    if not sys.argv[1:]:  # the old script never ends when the camera stops
        check_stall()
    check_stream(sys.argv[1:] or [sys.executable, str(HERE / 'motion_tracker.py')])
    print('all tracker checks passed')


if __name__ == '__main__':
    main()
