"""Bench test for one board that runs the firmware in Arduino/legacy/v2.

    PYTHONPATH=Ubuntu python Arduino/legacy/v2/firmware_bench.py <port> <kind> <device ID> [--move]

Run it from the repository's top folder, with ONE board on an RS-485 adapter on the bench, not on
the maze. kind is actuator, pump or light.

Without --move nothing moves. The script reads the status registers, and then measures
how soon the board answers after the two events that made the old firmware deaf
(Docs/rig_facts.md, section 1.5): a request to a board that does not answer, and a frame
that is cut short. With the v2 time-outs the board should answer from about 60 ms after
the first and 30 ms after the second (the old firmware: 500 ms and 2 s).

With --move the script also runs one action, so connect a free actuator or a pump that
may turn. It reads the state every READ_PERIOD seconds during the action (every read
must be answered), sends a second command meanwhile (it must be refused and counted),
and checks the counters afterwards. For an actuator it then starts a stroke and stops it.
The stroke and delivery values are the constants below. Set them for the device on the
bench before the run.

The script prints one line for each check and ends with exit status 1 if any failed.
"""

import argparse
import logging
import sys
import time

import serial
from mazecontrol.bus_timing import BAUD, crc16

log = logging.getLogger('maze.firmware_bench')

READ_HOLDING = 3
WRITE_MULTIPLE = 16
ABSENT_DEVICE = 99  # an ID that no board has
TIMEOUT = 0.10
VERSION = 200
# the first status register of each kind of board, and the status registers' offsets
STATUS_BASE = {'actuator': 7, 'pump': 8, 'light': 2}
STATE, COMPLETED, REJECTED, ERROR, RESTARTS, FIRMWARE, UPTIME_LOW, UPTIME_HIGH = range(8)
STATUS_COUNT = 8
ERROR_BUSY = 1
ERROR_PARAMETER = 3
WAITS_MS = [150, 100, 80, 60, 40, 30, 20, 10]
TRIES = 3
REST = 0.5
CUT_FRAME_BYTES = 4
READ_PERIOD = 0.10
ACTION_LIMIT = 10.0
STOP_AFTER = 0.3
# an actuator stroke: command, maxPWM, midMoveTime, decelStep, endMoveTime
STROKE = {'up': [1, 255, 1000, 1, 200], 'down': [2, 255, 1000, 1, 200]}
STOP = [3]
# a pump delivery (the 100 ul row): steps, step back, speed, acceleration, pulse width
DELIVERY = [544, 320, 1600, 800, 25]
TIME_REGISTERS = 5


class Board:
    """One board on the bench adapter."""

    def __init__(self, port: str, device: int) -> None:
        self.port = serial.Serial(port, BAUD, timeout=TIMEOUT)
        self.device = device

    def send(self, frame: bytes, answer_bytes: int) -> bytes:
        """Send a frame with its checksum and return what comes back.

        Args:
            frame: The frame without its checksum.
            answer_bytes: The number of bytes to wait for. 0 sends without waiting.

        Returns:
            The bytes received, which may be fewer than asked for.
        """
        self.port.reset_input_buffer()
        self.port.write(frame + crc16(frame))
        self.port.flush()
        return self.port.read(answer_bytes) if answer_bytes else b''

    def read(self, register: int, count: int = 1, device: int | None = None) -> list[int] | None:
        """Read holding registers.

        Args:
            register: The first register.
            count: The number of registers.
            device: The Modbus ID to ask, if not the board's own.

        Returns:
            The values, or None if no complete and correct answer came.
        """
        device = self.device if device is None else device
        frame = bytes([device, READ_HOLDING, 0, register, 0, count])
        answer = self.send(frame, 5 + 2 * count)
        if len(answer) < 5 + 2 * count or crc16(answer[:-2]) != answer[-2:]:
            return None
        return [(answer[3 + 2 * i] << 8) | answer[4 + 2 * i] for i in range(count)]

    def write(self, register: int, values: list[int]) -> bool:
        """Write holding registers in one frame.

        Args:
            register: The first register.
            values: The values, one for each register.

        Returns:
            Whether the board acknowledged the write.
        """
        data = b''.join(bytes([value >> 8, value & 0xFF]) for value in values)
        frame = bytes([self.device, WRITE_MULTIPLE, 0, register, 0, len(values), len(data)]) + data
        answer = self.send(frame, 8)
        return len(answer) == 8 and crc16(answer[:-2]) == answer[-2:]  # noqa: PLR2004

    def status(self, kind: str) -> list[int] | None:
        """Read the eight status registers.

        Args:
            kind: 'actuator', 'pump' or 'light'.

        Returns:
            The values in the order of the offsets above, or None without an answer.
        """
        return self.read(STATUS_BASE[kind], STATUS_COUNT)


class Report:
    """Collects the checks and prints one line for each."""

    def __init__(self) -> None:
        self.failed = 0

    def check(self, passed: bool, text: str) -> None:
        """Record one check.

        Args:
            passed: Whether the check held.
            text: What was checked, with the values seen.
        """
        self.failed += not passed
        log.info('%s  %s', 'ok    ' if passed else 'FAILED', text)


def deaf_time(board: Board, first: bytes, label: str) -> None:
    """Find how soon the board answers a read after a frame that it does not answer.

    Args:
        board: The board on the bench.
        first: The complete bytes to send first, checksum included.
        label: The name of the case, for the printed line.
    """
    answered = {}
    for wait in WAITS_MS:
        count = 0
        for _ in range(TRIES):
            board.port.reset_input_buffer()
            board.port.write(first)
            board.port.flush()
            time.sleep(wait / 1000)
            count += board.read(0) is not None
            time.sleep(REST)
        answered[wait] = count
    text = ', '.join(f'{wait} ms: {count}/{TRIES}' for wait, count in answered.items())
    log.info('        %s, then a read after a wait of %s', label, text)


def wait_idle(board: Board, kind: str, report: Report, during: list[int] | None = None) -> float:
    """Read the state until the action ends, and optionally send a command meanwhile.

    Args:
        board: The board on the bench.
        kind: 'actuator' or 'pump'.
        report: Where the checks go.
        during: Registers to write from register 0 after the second read, or None.

    Returns:
        The seconds from the first read to the first read with state 0.
    """
    start = time.perf_counter()
    reads = unanswered = 0
    while time.perf_counter() - start < ACTION_LIMIT:
        state = board.read(STATUS_BASE[kind] + STATE)
        reads += 1
        unanswered += state is None
        if state == [0]:
            break
        if during is not None and reads == 2:  # noqa: PLR2004
            report.check(board.write(0, during), 'a command sent during the action is acknowledged')
        time.sleep(READ_PERIOD)
    elapsed = time.perf_counter() - start
    report.check(unanswered == 0, f'{reads} reads during the action, {unanswered} not answered')
    report.check(elapsed < ACTION_LIMIT, f'the action ended after {elapsed:.2f} s')
    return elapsed


def action(board: Board, kind: str, command: list[int], report: Report) -> None:
    """Run one action, send a second command during it, and check the counters.

    Args:
        board: The board on the bench.
        kind: 'actuator' or 'pump'.
        command: The registers to write from register 0.
        report: Where the checks go.
    """
    before = board.status(kind) or [0] * STATUS_COUNT
    report.check(board.write(0, command), f'command {command} is acknowledged')
    wait_idle(board, kind, report, during=command)
    after = board.status(kind) or [0] * STATUS_COUNT
    report.check(after[COMPLETED] == before[COMPLETED] + 1, f'completed count {after[COMPLETED]}')
    report.check(
        after[REJECTED] == before[REJECTED] + 1 and after[ERROR] == ERROR_BUSY,
        f'the second command was refused: rejected {after[REJECTED]}, reason {after[ERROR]}',
    )
    if kind == 'pump':
        times = board.read(TIME_REGISTERS, 3) or [0, 0, 0]
        log.info('        delivery time %d ms', times[0] * 10000 + times[1] * 100 + times[2])


def moves(board: Board, kind: str, report: Report) -> None:
    """Run the checks that move the device.

    Args:
        board: The board on the bench.
        kind: 'actuator' or 'pump'.
        report: Where the checks go.
    """
    if kind == 'pump':
        action(board, kind, DELIVERY, report)
        before = board.status(kind) or [0] * STATUS_COUNT
        board.write(0, [*DELIVERY[:3], 0, DELIVERY[4]])
        after = board.status(kind) or [0] * STATUS_COUNT
        report.check(
            after[REJECTED] == before[REJECTED] + 1 and after[ERROR] == ERROR_PARAMETER,
            f'an acceleration of 0 is refused: reason {after[ERROR]}',
        )
        return
    action(board, kind, STROKE['up'], report)
    action(board, kind, STROKE['down'], report)
    before = board.status(kind) or [0] * STATUS_COUNT
    board.write(0, STROKE['up'])
    time.sleep(STOP_AFTER)
    report.check(board.write(0, STOP), 'stop is acknowledged during a stroke')
    after = board.status(kind) or [0] * STATUS_COUNT
    report.check(
        after[STATE] == 0 and after[COMPLETED] == before[COMPLETED],
        f'after the stop: state {after[STATE]}, completed count unchanged',
    )
    log.info('        the barrier is part-way up: lower it by hand or with a down command')


def main() -> None:
    """Run the bench test and print the result."""
    parser = argparse.ArgumentParser(description=__doc__.split('\n', maxsplit=1)[0])
    parser.add_argument('port')
    parser.add_argument('kind', choices=sorted(STATUS_BASE))
    parser.add_argument('device', type=int)
    parser.add_argument('--move', action='store_true')
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(message)s', stream=sys.stdout)
    board = Board(arguments.port, arguments.device)
    report = Report()

    status = board.status(arguments.kind)
    report.check(status is not None, f'status registers: {status}')
    if status is None:
        sys.exit(1)
    report.check(status[FIRMWARE] == VERSION, f'firmware version {status[FIRMWARE]}')
    log.info(
        '        restarts %d, %d s since power-up',
        status[RESTARTS],
        status[UPTIME_LOW] | (status[UPTIME_HIGH] << 16),
    )

    absent = bytes([ABSENT_DEVICE, READ_HOLDING, 0, 0, 0, 1])
    deaf_time(board, absent + crc16(absent), 'a request to a board that does not answer')
    deaf_time(board, (absent + crc16(absent))[:CUT_FRAME_BYTES], 'a frame cut short')
    report.check(board.read(0) is not None, 'the board answers after the deaf-time tests')

    if arguments.move and arguments.kind != 'light':
        moves(board, arguments.kind, report)
    board.port.close()
    if report.failed:
        log.info('%d CHECKS FAILED', report.failed)
        sys.exit(1)
    log.info('bench test passed')


if __name__ == '__main__':
    main()
