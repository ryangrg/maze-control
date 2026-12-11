"""Check that the mock Pi stream carries a recorded coordinate CSV through unchanged.

Run from the Ubuntu folder:  python -m sim.stream_check <cord_data.csv> [speed]
It plays the CSV through sim/pi.py, reads the frames back the way the video worker does and
compares every decoded row with the CSV. Needs no GUI and no MAZE_CONTROL_SIM.
"""

import csv
import os
import sys
import time

import msgpack
import msgpack_numpy
import numpy as np
import zmq

if len(sys.argv) > 2:
    os.environ['MAZE_CONTROL_SIM_SPEED'] = sys.argv[2]  # before the clock is created

from sim import pi


def decode(frame: np.ndarray) -> list[int]:
    """Decode a frame's data pixels the way the video worker does.

    The arithmetic is the worker's (main_ryan.py, WorkerSessionVideoThread.run).

    Args:
        frame: A frame from the mock Pi, 480 x 480 x 3 uint8.

    Returns:
        [step, time_stamp, x, y, zone], with time_stamp in milliseconds and x and y in tracking
        units: the columns of a coordinate CSV row.
    """
    step = int(frame[3, 0, 0] * 1e6 + frame[2, 0, 0] * 1e4 + frame[1, 0, 0] * 1e2 + frame[0, 0, 0])
    time_stamp = int(
        frame[7, 0, 0] * 1e6 + frame[6, 0, 0] * 1e4 + frame[5, 0, 0] * 1e2 + frame[4, 0, 0]
    )
    return [step, time_stamp, int(frame[8, 0, 0]), int(frame[9, 0, 0]), int(frame[10, 0, 0])]


def main(csv_path: str, speed: float) -> None:
    """Play a coordinate CSV through the mock Pi and compare the decoded frames with it.

    Prints the result and fails an assertion if any frame differs from its CSV row.

    Args:
        csv_path: Path of a session's coordinate CSV (step, time_stamp, cord_x, cord_y, zone).
        speed: The clock speed the run was started with, as a multiple of real time. It is only
            printed. The speed itself is set through MAZE_CONTROL_SIM_SPEED before sim.pi is
            imported (see the top of this file).
    """
    with open(csv_path, newline='') as f:
        rows = [[int(value) for value in row] for row in list(csv.reader(f))[1:]]
    pi.start(pi.RecordedSource(csv_path))
    context = zmq.Context.instance()
    client_req = context.socket(zmq.REQ)
    client_req.connect(f'tcp://{pi.HOST}:{pi.PORT_REQ}')
    client_sub = context.socket(zmq.SUB)
    client_sub.connect(f'tcp://{pi.HOST}:{pi.PORT_SUB}')
    client_sub.setsockopt_string(zmq.SUBSCRIBE, '')
    time.sleep(0.5)
    t0 = time.time()
    client_req.send_string('Start')
    client_req.recv_string()
    decoded: list[list[int]] = []
    while len(decoded) < len(rows):
        frame = msgpack.unpackb(client_sub.recv(), object_hook=msgpack_numpy.decode)
        assert frame.shape == (480, 480, 3) and frame.dtype.name == 'uint8'
        decoded.append(decode(frame))
    elapsed = time.time() - t0
    client_req.send_string('Stop')
    client_req.recv_string()
    equal = sum(a == b for a, b in zip(decoded, rows, strict=False))
    recorded = (rows[-1][1] - rows[0][1]) / 1000
    print(
        f'[SIM] {equal} of {len(rows)} frames equal the CSV; {recorded:.1f} s of recording '
        f'played in {elapsed:.1f} s (speed {speed:g})'
    )
    assert equal == len(rows)


if __name__ == '__main__':
    main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 1.0)
