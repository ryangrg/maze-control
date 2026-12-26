"""Check the logging of device traffic and of the tracker's frames (T53).

    MAZE_CONTROL_SIM=1 python -m sim.traffic_check

Device part: the program's own bus object (mazecontrol/modbus.py) is given a stand-in device
that fails a set number of times. The lines it logs and the number of times it sends are
compared with what is expected. Frame part: a FrameWatch is fed a stream with a gap, a late
frame and a repeated frame. Needs no GUI.
"""

import logging
import sys
import types
from functools import partial
from typing import Any

import numpy as np
from mazecontrol import frames

import sim

DEVICE = 5
TRIES = 3
READ_VALUE = 7  # what the test device answers to a read
FPS = 30
PERIOD_MS = 33


class NoResponseError(IOError):
    """Stands in for minimalmodbus's error of the same name: the device did not answer."""


class FailingDevice:
    """A device that does not answer the first `failures` commands, then answers.

    Attributes:
        address: The Modbus node ID the log lines name.
        sent: How many commands have been sent to it.
    """

    def __init__(self, failures: int) -> None:
        self.address = DEVICE
        self.serial = types.SimpleNamespace()  # takes the settings the bus puts on a port
        self.sent = 0
        self._failures = failures

    def _command(self) -> None:
        self.sent += 1
        if self.sent <= self._failures:
            raise NoResponseError('No communication with the instrument (no answer)')

    def write_register(self, register: int, value: int) -> None:
        """Take one register, or fail."""
        self._command()

    def write_registers(self, register: int, values: list[int]) -> None:
        """Take several registers, or fail."""
        self._command()

    def read_register(self, register: int) -> int:
        """Return a register's value, or fail."""
        self._command()
        return READ_VALUE


def _made(device: FailingDevice, path: str, address: int) -> FailingDevice:
    """Hand the bus a device that already exists, in place of opening a port."""
    return device


class Lines(logging.Handler):
    """Keeps every line of one logger as (level name, text)."""

    def __init__(self, name: str) -> None:
        super().__init__(logging.DEBUG)
        self.lines: list[tuple[str, str]] = []
        logging.getLogger(name).addHandler(self)

    def emit(self, record: logging.LogRecord) -> None:
        """Keep one line."""
        self.lines.append((record.levelname, record.getMessage()))

    def levels(self) -> list[str]:
        """Return the level names of the lines kept, in order."""
        return [level for level, _ in self.lines]


def _device_problems() -> list[str]:
    """Send commands to failing devices and return what is wrong with the lines, if anything."""
    from mazecontrol import modbus

    modbus.time.sleep = lambda seconds: None  # the half-second wait after a failed write
    problems = []
    cases: list[tuple[str, int, int, list[str]]] = [
        # command, failures, commands sent, levels logged
        ('write_register', 0, 1, ['DEBUG']),
        ('write_registers', 1, 2, ['WARNING', 'DEBUG']),
        ('write_register', TRIES, TRIES, ['WARNING', 'WARNING', 'WARNING', 'ERROR']),
        ('write_registers', TRIES, TRIES, ['WARNING', 'WARNING', 'WARNING', 'ERROR']),
        # a read ends at its first answer and returns the value (T58)
        ('read_register', 0, 1, ['DEBUG']),
        ('read_register', 1, 2, ['WARNING', 'DEBUG']),
        ('read_register', TRIES, TRIES, ['WARNING', 'WARNING', 'WARNING', 'ERROR']),
    ]
    for command, failures, sent, levels in cases:
        device = FailingDevice(failures)
        bus = modbus.Bus(connect=partial(_made, device))
        bus.add(DEVICE)
        kept = Lines('maze.devices')
        answered = failures < TRIES
        result: Any
        expected: Any
        if command == 'write_register':
            result, expected = bus.write_register(DEVICE, 0, 1), (True if answered else None)
        elif command == 'write_registers':
            result, expected = bus.write_registers(DEVICE, 0, [1, 2]), (True if answered else None)
        else:
            result, expected = bus.read_register(DEVICE, 5), (READ_VALUE if answered else None)
        logging.getLogger('maze.devices').removeHandler(kept)
        case = f'{command} with {failures} failures'
        if result != expected:
            problems.append(f'{case}: returned {result}, not {expected}')
        if device.sent != sent:
            problems.append(f'{case}: sent {device.sent} times, not {sent}')
        if kept.levels() != levels:
            problems.append(f'{case}: logged {kept.levels()}, not {levels}')
        for level, text in kept.lines:
            if f'device {DEVICE} {command} register' not in text:
                problems.append(f'{case}: a line does not name the device and command: {text}')
            if level == 'WARNING' and 'NoResponseError' not in text:
                problems.append(f'{case}: a failure does not name the error: {text}')
    return problems


def _frame(step: int, time_stamp: int) -> np.ndarray:
    """Return a frame that carries a step and a time stamp the way the tracker writes them."""
    frame = np.zeros((480, 480, 3), dtype=np.uint8)
    for rows, number in ((frames.STEP_ROWS, step), (frames.TIME_STAMP_ROWS, time_stamp)):
        for place, row in enumerate(rows):
            frame[row, 0, 0] = number // frames.DIGIT_PAIR**place % frames.DIGIT_PAIR
    return frame


def _frame_problems() -> list[str]:
    """Feed a FrameWatch a faulty stream and return what is wrong with the lines, if anything."""
    problems = []
    for step, time_stamp in ((1, 33), (123456, 7654321), (99999999, 99999999)):
        if frames.counters(_frame(step, time_stamp)) != (step, time_stamp):
            problems.append(f'step {step} and time stamp {time_stamp} are not read back')

    kept = Lines('maze.traffic_check')
    watch = frames.FrameWatch(FPS, logging.getLogger('maze.traffic_check'))
    stream = [
        (1, 33),
        (2, 66),
        (3, 100),  # on time
        (7, 233),  # steps 4 to 6 never arrived
        (8, 266),
        (9, 366),  # captured 100 ms after step 8
        (9, 366),  # the same frame again
        (10, 400),
    ]
    for step, time_stamp in stream:
        watch.frame(step, time_stamp)
    watch.summary()
    expected = [
        'frame gap: 3 missing between step 3 and step 7 (133 ms apart)',
        f'late frame: step 9 captured 100 ms after step 8, expected {PERIOD_MS} ms',
        'frame counter did not advance: step 9 after step 9',
        'frames: 8 received, 3 missing in 1 gaps, 1 late, 1 without a new step',
    ]
    if kept.lines != [('WARNING', text) for text in expected]:
        problems.append(f'the faulty stream logged {kept.lines}')

    kept.lines.clear()
    watch = frames.FrameWatch(FPS, logging.getLogger('maze.traffic_check'))
    for step in range(1, 301):
        watch.frame(step, round(step * 1000 / FPS))
    watch.summary()
    clean = [('INFO', 'frames: 300 received, 0 missing in 0 gaps, 0 late, 0 without a new step')]
    if kept.lines != clean:
        problems.append(f'a clean stream logged {kept.lines}')
    return problems


def main() -> None:
    """Run both parts, print what was found and exit with status 1 if anything is wrong."""
    if not sim.enabled():
        raise SystemExit('Set MAZE_CONTROL_SIM=1; the device module must not open the real bus.')
    failed = False
    for part, check in (('devices', _device_problems), ('frames', _frame_problems)):
        problems = check()
        failed = failed or bool(problems)
        print(f'[SIM] traffic check, {part}: ' + ('passed' if not problems else 'FAILED'))
        for problem in problems:
            print('    ' + problem)
    print('[SIM] traffic check ' + ('FAILED' if failed else 'passed'))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
