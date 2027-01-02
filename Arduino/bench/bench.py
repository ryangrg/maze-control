"""Bench tests for one board with the new firmware, on an RS-485 adapter or on the Nano's USB.

Run from the repository's top folder, with pyserial installed:

    python Arduino/bench/bench.py --port PORT --node 21 status
    python Arduino/bench/bench.py --port PORT --node 21 lights
    python Arduino/bench/bench.py --port PORT --node 21 frequency
    python Arduino/bench/bench.py --port PORT --node 21 rates
    python Arduino/bench/bench.py --port PORT --node 21 trial --rate 57600
    python Arduino/bench/bench.py --port PORT --node 21 cut
    python Arduino/bench/bench.py --port PORT --node 1 setid --id 104
    python Arduino/bench/bench.py --port PORT --node 1 barrier
    python Arduino/bench/bench.py --port PORT --node 1 stroke --direction up --middle 300
    python Arduino/bench/bench.py --port PORT --node 1 stop
    python Arduino/bench/bench.py --port PORT --node 1 calibrate --middle 300

On the Nano's own USB port add --settle 2.5: opening that port resets the board. The register
numbers are those of Arduino/lib/MazeBus/MazeBus.h. This script is for a bench, not for the
maze: it changes a board's baud rate and sends damaged frames on purpose.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import struct
import sys
import time
from pathlib import Path
from typing import Any

import matplotlib
import serial
from serial.tools import list_ports

matplotlib.use('Agg')
from matplotlib import pyplot  # noqa: E402

REG_STATE = 20
REG_RESPONSE_TIMEOUT_MS = 29
REG_SETTINGS_COMMAND = 32
REG_BAUD_TRIAL = 33
REG_BAUD_TRIAL_S = 34
REG_BAUD = 35
REG_BOARD_ID = 36
REG_NEW_BOARD_ID = 37
SETTINGS_SAVE = 1
SETTINGS_DEFAULTS = 2
SETTINGS_SAVE_ID = 3
BOARD_ID_MIN = 1
BOARD_ID_MAX = 247
ERROR_RANGE = 3
ERROR_TRIAL_ENDED = 10
BAUD_RATES = {1: 9600, 2: 19200, 3: 38400, 4: 57600, 5: 115200, 6: 250000, 7: 500000}
BAUD_CODES = {rate: code for code, rate in BAUD_RATES.items()}

STATUS_NAMES = (
    'state',
    'completed',
    'refused',
    'last error',
    'restarts',
    'version',
    'uptime low (s)',
    'uptime high (s)',
    'board type',
    'response time-out (ms)',
    'byte time-out (ms)',
    'stream time-out (ms)',
    'settings command',
    'baud trial',
    'trial time (s)',
    'baud code',
    'board ID',
    'new board ID',
)
REG_LAST = REG_STATE + len(STATUS_NAMES) - 1
READ_AT_ONCE = 4  # registers in one request, as the control program reads them

# The lights sketch's PWM frequency register, in units of 10 Hz (Arduino/src/lights/main.cpp).
REG_PWM_FREQUENCY = 2
PWM_UNIT_HZ = 10
PWM_MIN = 3
PWM_MAX = 2000
PWM_DEFAULT = 49
PWM_TRIED = (390, 1000, 2000, 12, 3)
PWM_REFUSED = (0, 2, 2001)

# The barrier sketch's registers and commands (Arduino/src/barrier/main.cpp).
REG_COMMAND = 0
REG_CYCLE_COUNT = 5
REG_LAST_STROKE_MS = 7
REG_CURRENT_R = 8  # registers 8 to 16: the current sensing, from version 2 of the sketch
REG_SENSING = 10
REG_PEAK = 15
COMMAND_SAVE_SENSING = 8
SENSING_NAMES = ('sensing', 'fall', 'jam level', 'hold time (ms)', 'blank time (ms)')
ENDED_BY = ('no stroke yet', 'its time', 'the fall of the current', 'a stop', 'the jam level')
VOLTS_PER_COUNT = 5 / 1024
COMMAND_RAISE = 1
COMMAND_LOWER = 2
COMMAND_STOP = 3
COMMAND_SIMULATE_RAISE = 6
COMMAND_UNKNOWN = 4  # a number the sketch has no command for
STATE_IDLE = 0
STATE_FAULT = 100  # this state and above mean a fault
SENSING_VERSION = 2  # the first version of the barrier sketch with current sensing
ERROR_BUSY = 1
ERROR_UNKNOWN = 2
SIMULATED_MIDDLE_MS = 600
SIMULATED_END_MS = 400
STROKE_POLL_S = 0.02
STROKE_WAIT_S = 12.0  # longer than the sketch's longest stroke, 10 s
TRACE_AFTER_S = 0.5  # how long a trace goes on after its stroke
TRACE_RUNNING_MS = (300, 800)  # the part of a trace taken as the motor running
TRACE_MIN_DROP = 8  # counts the driven line must fall by to count as the motor stopping
REG_POSITION = 17  # from version 4 of the barrier sketch
POSITION_DOWN = 2  # down, shown by the fall of the current
POSITION_VERSION = 4  # the first version of the barrier sketch with register 17
ENDED_BY_FALL = 2
PWM_FULL = 255
RAMP_MIN_MS = 20  # the sketch refuses a shorter ramp
CALIBRATE_FIRST_END_MS = 7000  # the end time of a calibration's first, slow round trip
CALIBRATE_CLOSE_MS = 20  # a middle time this close to what its stroke asks for is kept
CALIBRATE_ROUNDS = 4  # round trips after the first, unless --verify is given
CALIBRATE_FALL = 13  # the fall value a calibration sets if the board has none
CALIBRATE_LAND_MS = 200  # how far into the end time the rod should reach its limit switch
CALIBRATE_REST_S = 3.0  # between two strokes
# Travel in the ramp and in the end time, as shares of the travel at full power. From four
# calibrations of the bench actuator with no barrier on 2027-01-01 (Docs/rig_facts.md, 3.3).
RAMP_TRAVEL_SHARE = 0.85
END_TRAVEL_SHARE = {'up': 0.3, 'down': 0.23}
CALIBRATE_RAMP_MS = 250  # a calibration's ramp and end time, unless --ramp or --end is given
CALIBRATE_END_MS = 800
RAMP_DEFAULT_MS = 310
END_DEFAULT_MS = 300

SILENCE_S = 0.010  # between two exchanges, as the control program keeps
ANSWER_TIMEOUT_S = 0.25
LIGHT_LEVELS = (5, 40, 128, 255, 0)
LIGHT_STEP_S = 1.0
RATE_EXCHANGES = 200
SHORT_TRIAL_S = 10
CUT_STEP_MS = 2
CUT_MAX_DELAY_MS = 40
CUT_TRIES = 5
CUT_ANSWER_TIMEOUT_S = 0.1
CUT_RECOVER_S = 0.4


class NoAnswerError(Exception):
    """The board sent no answer, or one that fails its length or CRC check."""


def crc16(frame: bytes) -> bytes:
    """Return the Modbus RTU CRC of frame, low byte first."""
    crc = 0xFFFF
    for byte in frame:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return struct.pack('<H', crc)


class Board:
    """One board on a serial port, addressed by its Modbus node number."""

    def __init__(self, port: str, node: int, settle_s: float) -> None:
        self.node = node
        self.link = serial.Serial(port, BAUD_RATES[1], timeout=ANSWER_TIMEOUT_S)
        time.sleep(settle_s)

    def set_rate(self, rate: int) -> None:
        """Change this computer's baud rate. The board is not told."""
        self.link.baudrate = rate
        time.sleep(0.05)
        self.link.reset_input_buffer()

    def exchange(self, body: bytes, answer_length: int) -> bytes:
        """Send one request (function code and data) and return the checked answer."""
        frame = bytes([self.node]) + body
        self.link.reset_input_buffer()
        self.link.write(frame + crc16(frame))
        answer = self.link.read(answer_length)
        time.sleep(SILENCE_S)
        if len(answer) != answer_length or crc16(answer[:-2]) != answer[-2:]:
            raise NoAnswerError(answer.hex() or 'nothing received')
        return answer

    def read(self, first: int, count: int) -> list[int]:
        """Read count holding registers from register first."""
        answer = self.exchange(struct.pack('>BHH', 3, first, count), 5 + 2 * count)
        return list(struct.unpack(f'>{count}H', answer[3:-2]))

    def write(self, register: int, value: int) -> None:
        """Write one holding register."""
        self.exchange(struct.pack('>BHH', 6, register, value), 8)

    def write_many(self, first: int, values: list[int]) -> None:
        """Write several holding registers from register first in one request."""
        count = len(values)
        head = struct.pack('>BHHB', 16, first, count, 2 * count)
        self.exchange(head + struct.pack(f'>{count}H', *values), 8)

    def send_raw(self, data: bytes) -> None:
        """Send bytes as they are, with no CRC added and no answer read."""
        self.link.write(data)
        self.link.flush()


def read_status(board: Board) -> list[int]:
    """Return registers 20 to 37, read four at a time."""
    values: list[int] = []
    for first in range(REG_STATE, REG_LAST + 1, READ_AT_ONCE):
        values += board.read(first, min(READ_AT_ONCE, REG_LAST + 1 - first))
    return values


def show_status(board: Board) -> None:
    """Print registers 20 to 37 with their names."""
    values = read_status(board)
    for offset, (name, value) in enumerate(zip(STATUS_NAMES, values, strict=True)):
        print(f'  {REG_STATE + offset:2d}  {name:24s} {value}')
    print(f'  baud rate in force: {BAUD_RATES.get(values[REG_BAUD - REG_STATE], "?")}')


def test_lights(board: Board) -> None:
    """Step the room light and then the infrared light through LIGHT_LEVELS, then refuse 300."""
    for name, register in (('room light', 0), ('infrared light', 1)):
        for level in LIGHT_LEVELS:
            board.write(register, level)
            print(f'  {name} {level:3d}  registers 0 and 1: {board.read(0, 2)}')
            time.sleep(LIGHT_STEP_S)
    before = board.read(REG_STATE, 4)
    board.write(1, 300)
    after = board.read(REG_STATE, 4)
    refused = after[2] == before[2] + 1 and after[3] == ERROR_RANGE and board.read(1, 1) == [0]
    print(f'  300 on the infrared light refused with error 3: {"yes" if refused else "NO"}')


def test_frequency(board: Board) -> None:
    """Set several PWM frequencies of the lights sketch and check the refused values."""
    for value in PWM_TRIED:
        board.write(REG_PWM_FREQUENCY, value)
        taken = board.read(REG_PWM_FREQUENCY, 1)[0] == value
        print(f'  {value * PWM_UNIT_HZ:5d} Hz taken: {"yes" if taken else "NO"}')
        time.sleep(LIGHT_STEP_S)
    in_force = board.read(REG_PWM_FREQUENCY, 1)[0]
    for value in PWM_REFUSED:
        before = board.read(REG_STATE, 4)
        board.write(REG_PWM_FREQUENCY, value)
        after = board.read(REG_STATE, 4)
        kept = board.read(REG_PWM_FREQUENCY, 1)[0] == in_force
        refused = after[2] == before[2] + 1 and after[3] == ERROR_RANGE and kept
        print(f'  value {value} refused with error 3: {"yes" if refused else "NO"}')
    board.write(REG_PWM_FREQUENCY, PWM_DEFAULT)
    print(f'  back at {board.read(REG_PWM_FREQUENCY, 1)[0] * PWM_UNIT_HZ} Hz')


def count_exchanges(board: Board, exchanges: int) -> tuple[int, float]:
    """Read four registers exchanges times. Return the failures and the mean time in ms."""
    failures = 0
    start = time.perf_counter()
    for _ in range(exchanges):
        try:
            board.read(REG_STATE, 4)
        except NoAnswerError:
            failures += 1
    mean_ms = (time.perf_counter() - start) / exchanges * 1000 - SILENCE_S * 1000
    return failures, mean_ms


def test_rates(board: Board) -> None:
    """Try each baud rate in a trial, count failed exchanges, and return to the first rate.

    Nothing is saved, so a rate that fails ends by itself when the trial time is up.
    """
    home = BAUD_RATES[board.read(REG_BAUD, 1)[0]]
    board.write(REG_BAUD_TRIAL_S, SHORT_TRIAL_S)
    for code, rate in BAUD_RATES.items():
        board.write(REG_BAUD_TRIAL, code)
        board.set_rate(rate)
        failures, mean_ms = count_exchanges(board, RATE_EXCHANGES)
        print(f'  {rate:6d} baud: {failures} of {RATE_EXCHANGES} failed, {mean_ms:.1f} ms each')
        try:
            board.write(REG_BAUD_TRIAL, 0)
        except NoAnswerError:
            print(f'  no answer at {rate}: waiting {SHORT_TRIAL_S} s for the trial to end')
            time.sleep(SHORT_TRIAL_S + 1)
        board.set_rate(home)
    board.write(REG_BAUD_TRIAL_S, 60)
    print(f'  back at {home} baud, code {board.read(REG_BAUD, 1)[0]}')


def test_trial(board: Board, rate: int, save: bool) -> None:
    """Run one trial at rate. Without save, wait for the board to return by itself.

    With save, store the rate, check it, and then put the defaults back (9600 baud).
    """
    home = BAUD_RATES[board.read(REG_BAUD, 1)[0]]
    board.write(REG_BAUD_TRIAL_S, SHORT_TRIAL_S)
    board.write(REG_BAUD_TRIAL, BAUD_CODES[rate])
    board.set_rate(rate)
    print(f'  at {rate} baud the board reports code {board.read(REG_BAUD, 1)[0]}')
    if save:
        board.write(REG_SETTINGS_COMMAND, SETTINGS_SAVE)
        time.sleep(0.1)
        print(f'  saved. Trial register: {board.read(REG_BAUD_TRIAL, 1)[0]} (0 means kept)')
        board.write(REG_SETTINGS_COMMAND, SETTINGS_DEFAULTS)
        board.set_rate(BAUD_RATES[1])
        time.sleep(0.1)
        print(f'  defaults restored. Baud code: {board.read(REG_BAUD, 1)[0]}')
        board.write(REG_BAUD_TRIAL_S, 60)
        return
    print(f'  not saving. Waiting {SHORT_TRIAL_S + 1} s for the trial to end')
    time.sleep(SHORT_TRIAL_S + 1)
    board.set_rate(home)
    code = board.read(REG_BAUD, 1)[0]
    error = board.read(REG_STATE + 3, 1)[0]
    ended = error == ERROR_TRIAL_ENDED
    print(f'  back at {home} baud: code {code}, last error {error} ({"as" if ended else "NOT"} 10)')
    board.write(REG_BAUD_TRIAL_S, 60)


def answers_after_cut(board: Board, delay_s: float) -> bool:
    """Send a request with its last two bytes missing, wait delay_s, and try one whole request."""
    frame = bytes([board.node]) + struct.pack('>BHH', 3, REG_STATE, 4)
    board.send_raw((frame + crc16(frame))[:-2])
    time.sleep(delay_s)
    board.link.timeout = CUT_ANSWER_TIMEOUT_S
    try:
        board.read(REG_STATE, 4)
        return True
    except NoAnswerError:
        return False
    finally:
        board.link.timeout = ANSWER_TIMEOUT_S
        time.sleep(CUT_RECOVER_S)


def measure_deaf_time(board: Board) -> list[tuple[int, int]]:
    """Return, for each delay in ms after a cut frame, how many of CUT_TRIES requests were answered.

    The delay runs from the end of this computer's write call to the start of the next request,
    so the adapter's own buffering adds a few ms of uncertainty.
    """
    rows = []
    for delay_ms in range(0, CUT_MAX_DELAY_MS + 1, CUT_STEP_MS):
        answered = sum(answers_after_cut(board, delay_ms / 1000) for _ in range(CUT_TRIES))
        rows.append((delay_ms, answered))
    return rows


def deaf_time_ms(rows: list[tuple[int, int]]) -> int | None:
    """Return the shortest delay from which every request was answered, or None."""
    deaf = None
    for delay_ms, answered in reversed(rows):
        if answered < CUT_TRIES:
            break
        deaf = delay_ms
    return deaf


def test_cut_frame(board: Board) -> None:
    """Print how soon after a cut frame the board answers a whole request again."""
    rows = measure_deaf_time(board)
    for delay_ms, answered in rows:
        print(f'  {delay_ms:3d} ms after a cut frame: {answered} of {CUT_TRIES} answered')
    deaf = deaf_time_ms(rows)
    if deaf is None:
        print(f'  the board was still deaf {CUT_MAX_DELAY_MS} ms after a cut frame')
    else:
        print(f'  every request was answered from {deaf} ms after a cut frame')


SWEEP_EXCHANGES = 50
SWEEP_TRIAL_S = 10
DEFAULT_TRIAL_S = 60
SKETCH_REGISTERS = 4  # registers 0 to 3 are shown as the sketch's own

Reply = dict[str, Any]


def follow_stroke(board: Board) -> float | None:
    """Poll the state register until the board is no longer busy.

    Returns the seconds from the first poll to the first answer that is not a busy state, or
    None if the board is still busy after STROKE_WAIT_S.
    """
    start = time.monotonic()
    while time.monotonic() - start < STROKE_WAIT_S:
        state = board.read(REG_STATE, 1)[0]
        if state == STATE_IDLE or state >= STATE_FAULT:
            return time.monotonic() - start
        time.sleep(STROKE_POLL_S)
    return None


def show_stroke_result(board: Board, seen_s: float | None) -> None:
    """Print how a stroke or a simulation ended, from registers 20 to 23, 5 and 7."""
    state, completed, refused, error = board.read(REG_STATE, 4)
    lasted_ms = board.read(REG_LAST_STROKE_MS, 1)[0]
    cycles = board.read(REG_CYCLE_COUNT, 1)[0]
    seen = 'still busy' if seen_s is None else f'{seen_s * 1000:.0f} ms'
    print(f'  ended after {seen} as seen from here, {lasted_ms} ms by the board (register 7)')
    print(f'  state {state}, completed {completed}, refused {refused}, last error {error}')
    print(f'  cycle count {cycles}')
    if board.read(REG_STATE + 5, 1)[0] >= SENSING_VERSION:
        peak, ended_by = board.read(REG_PEAK, 2)
        reason = ENDED_BY[ended_by] if ended_by < len(ENDED_BY) else 'the longest time'
        print(f'  peak current {peak} counts ({peak * VOLTS_PER_COUNT:.2f} V), ended by {reason}')


def show_sensing(board: Board) -> None:
    """Print the two current readings and the sensing values, registers 8 to 14."""
    right, left = board.read(REG_CURRENT_R, 2)
    print(f'  R_IS (A0) {right} counts, {right * VOLTS_PER_COUNT:.2f} V')
    print(f'  L_IS (A1) {left} counts, {left * VOLTS_PER_COUNT:.2f} V')
    values = board.read(REG_SENSING, 4) + board.read(REG_SENSING + 4, 1)
    for name, value in zip(SENSING_NAMES, values, strict=True):
        print(f'  {name:16} {value}')


def set_sensing(board: Board, values: list[int | None], save: bool) -> None:
    """Write the sensing values that are given, show the result, and save it if asked.

    values holds registers 10 to 14 in order, None for one to leave alone. The board refuses
    a value out of range and gives the register its old value back.
    """
    current = board.read(REG_SENSING, 4) + board.read(REG_SENSING + 4, 1)
    wanted = [old if new is None else new for old, new in zip(current, values, strict=True)]
    if wanted != current:
        board.write_many(REG_SENSING, wanted)
        time.sleep(0.05)
        error = board.read(REG_STATE + 3, 1)[0]
        if error:
            print(f'  refused with error {error}')
    if save:
        board.write(REG_COMMAND, COMMAND_SAVE_SENSING)
        time.sleep(0.1)
        print('  saved in the EEPROM')
    show_sensing(board)


def run_stroke(board: Board, direction: str, pwm: int, middle: int, ramp: int, end: int) -> None:
    """Raise or lower the barrier once, as the control program does, and follow it.

    The five registers go in one request. THE MOTOR MOVES: keep clear of the actuator.
    """
    command = COMMAND_RAISE if direction == 'up' else COMMAND_LOWER
    floor = 100 if direction == 'up' else 70
    expected = middle + (ramp + end if pwm > floor else 0)
    print(f'  {direction}: max PWM {pwm}, middle {middle} ms, ramp {ramp} ms, end {end} ms')
    print(f'  the stroke should last {expected} ms')
    board.write_many(REG_COMMAND, [command, pwm, middle, ramp, end])
    state, _, _, error = board.read(REG_STATE, 4)
    if state != command:
        print(f'  not started: state {state}, last error {error}')
        return
    show_stroke_result(board, follow_stroke(board))


def show_motor_stop(rows: list[tuple[float, int, int, int]], column: int) -> None:
    """Print when the driven side's current fell from its running level to its resting level.

    column is the driven line's place in a row. The running level is the median between
    TRACE_RUNNING_MS, the resting level the last reading with the board still busy.
    """
    busy = [row for row in rows if row[3] != STATE_IDLE and row[3] < STATE_FAULT]
    low, high = TRACE_RUNNING_MS
    running_rows = [row[column] for row in busy if low <= row[0] <= high]
    if not running_rows:
        print('  too few samples to find where the motor stopped')
        return
    running = statistics.median(running_rows)
    resting = busy[-1][column]
    if running - resting < TRACE_MIN_DROP:
        # a stroke that the board ended at the fall has no resting sample with the board busy
        print(f'  the driven side read {resting} counts in the last sample before the end')
        print(f'  ({running:.0f} at full power): the stop is not in these samples')
        return
    middle = (running + resting) / 2
    before = busy[0][0]
    for row in busy:
        if row[0] > low and row[column] < middle:
            print(f'  running {running:.0f} counts, resting {resting}')
            print(f'  the motor stopped between {before:.0f} and {row[0]:.0f} ms')
            return
        before = row[0]


def travel_from_stroke(direction: str, middle: int, ramp: int, lasted: int) -> float:
    """Return the travel as ms at full power, from a stroke that ended at the limit switch.

    A ms of the ramp counts as RAMP_TRAVEL_SHARE and a ms of the end time as
    END_TRAVEL_SHARE of a ms at full power.
    """
    in_ramp = min(max(lasted - middle, 0), ramp)
    in_end = max(lasted - middle - ramp, 0)
    return min(lasted, middle) + in_ramp * RAMP_TRAVEL_SHARE + in_end * END_TRAVEL_SHARE[direction]


def middle_for(travel_ms: float, direction: str, ramp: int) -> int:
    """Return the middle time that lets the rod reach its end CALIBRATE_LAND_MS into the end time.

    No allowance is made for a motor that gets faster as it warms up: such a motor reaches
    its end earlier, in the last part of the ramp.
    """
    slow_part = ramp * RAMP_TRAVEL_SHARE + CALIBRATE_LAND_MS * END_TRAVEL_SHARE[direction]
    return max(0, round((travel_ms - slow_part) / 10) * 10)


def calibrated_stroke(
    board: Board, direction: str, middle: int, ramp: int, end: int
) -> tuple[int, bool, list[tuple[float, int]]]:
    """Run one stroke with its ramp. THE MOTOR MOVES.

    Returns the stroke's time by the board, whether the fall of the current ended it, and
    the driven side's readings.
    """
    command = COMMAND_RAISE if direction == 'up' else COMMAND_LOWER
    board.write_many(REG_COMMAND, [command, PWM_FULL, middle, ramp, end])
    samples = follow_with_samples(board, 1 if direction == 'up' else 0)
    lasted = board.read(REG_LAST_STROKE_MS, 1)[0]
    ended_by = board.read(REG_PEAK + 1, 1)[0]
    landed = lasted - middle - ramp
    where = f'{landed} ms into the end time' if landed >= 0 else f'{-landed} ms before it'
    print(f'  {direction}: middle {middle} ms, lasted {lasted} ms, ended by {ENDED_BY[ended_by]},')
    print(f'      the end reached {where}')
    time.sleep(CALIBRATE_REST_S)
    return lasted, ended_by == ENDED_BY_FALL, samples


def calibrate(
    board: Board, times: tuple[int, int, int], rounds: int, keep: bool, folder: Path
) -> None:
    """Work out a barrier's middle times from strokes that always slow down before the end.

    times holds the first middle time, the ramp and the end time. The first round trip uses
    the first middle time, which must be shorter than the travel, and a long end time, so the
    rod crawls to each end at the lowest power. Each stroke's time by the board gives the
    travel, and from it the middle time of the next stroke. Up to rounds more round trips
    follow, each trying the last adjustment, until a round trip needs none: its middle times
    are within CALIBRATE_CLOSE_MS of what its own strokes ask for.
    No stroke reaches an end at full power. The sensing must be wired, and is switched on
    with the board's fall value, or CALIBRATE_FALL if that is 0. With keep the sensing is
    saved in the board. The result is printed and saved with a plot in folder. THE MOTOR MOVES.
    """
    first_middle, ramp, end = times
    if board.read(REG_STATE + 5, 1)[0] < POSITION_VERSION:
        print('  the board needs version 4 or later of the barrier sketch')
        return
    fall = board.read(REG_SENSING + 1, 1)[0] or CALIBRATE_FALL
    set_sensing(board, [1, fall, None, None, None], keep)
    if board.read(REG_POSITION, 1)[0] != POSITION_DOWN:
        print('  lowering first: the board does not report the rod down')
        calibrated_stroke(board, 'down', first_middle, ramp, CALIBRATE_FIRST_END_MS)
    middles = {'up': first_middle, 'down': first_middle}
    result: dict[str, Any] = {
        'node': board.node,
        'time': time.strftime('%Y-%m-%d %H:%M:%S'),
        'fall_counts': fall,
        'strokes': [],
    }
    traces: dict[str, list[list[tuple[float, int]]]] = {'up': [], 'down': []}
    for number in range(rounds + 1):
        settled = True
        for direction in ('up', 'down'):
            middle = middles[direction]
            this_end = CALIBRATE_FIRST_END_MS if number == 0 else end
            lasted, by_fall, samples = calibrated_stroke(board, direction, middle, ramp, this_end)
            traces[direction].append(samples)
            if not by_fall:
                print('  not ended by the fall of the current: nothing calibrated')
                return
            travel = travel_from_stroke(direction, middle, ramp, lasted)
            wanted = middle_for(travel, direction, ramp)
            if abs(wanted - middle) > CALIBRATE_CLOSE_MS or number == 0:
                middles[direction] = wanted  # an adjustment, tried in the next round trip
                settled = False
            result['strokes'].append(
                {'direction': direction, 'middle_ms': middle, 'lasted_ms': lasted}
            )
            result[direction] = {
                'travel_ms': round(travel),
                'max_pwm': PWM_FULL,
                'middle_ms': middles[direction],
                'ramp_ms': ramp,
                'end_ms': end,
            }
        if settled:
            break
    result['tried'] = settled
    if settled:
        print('  the last round trip ran with these values and needed no adjustment')
    else:
        print('  NOT SETTLED: the last adjustment has not been tried. Run it again.')
    for direction in ('up', 'down'):
        values = result[direction]
        print(f'  {direction}: travel {values["travel_ms"]} ms as at full power.')
        print(f'      Middle {values["middle_ms"]} ms, ramp {ramp} ms, end {end} ms')
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{time.strftime("%Y%m%d_%H%M%S")}_calibration_node{board.node}.json'
    path.write_text(json.dumps(result, indent=2) + '\n')
    plot_calibration(result, traces, path.with_suffix('.png'))
    print(f'  saved {path} and .png')


def follow_with_samples(board: Board, column: int) -> list[tuple[float, int]]:
    """Poll a running stroke until TRACE_AFTER_S after its end; return the times and readings.

    column is 0 for R_IS and 1 for L_IS. The times are this computer's, in ms from the call.
    """
    start = time.monotonic()
    samples: list[tuple[float, int]] = []
    ended: float | None = None
    while time.monotonic() - start < STROKE_WAIT_S:
        values = board.read(REG_CURRENT_R, REG_STATE - REG_CURRENT_R + 1)
        now = time.monotonic() - start
        samples.append((now * 1000, values[column]))
        if ended is None and (values[-1] == STATE_IDLE or values[-1] >= STATE_FAULT):
            ended = now
        if ended is not None and now - ended > TRACE_AFTER_S:
            break
    return samples


def plot_calibration(
    result: dict[str, Any], traces: dict[str, list[list[tuple[float, int]]]], path: Path
) -> None:
    """Save one plot of a calibration: every stroke's readings of the driven side.

    One panel for each direction, with the ramp and the end time of the new values shaded.
    """
    figure, panels = pyplot.subplots(2, 1, figsize=(10, 7.5), sharex=True)
    names = {'up': 'Raise, L_IS (A1)', 'down': 'Lowering, R_IS (A0)'}
    for axes, direction in zip(panels, ('up', 'down'), strict=True):
        values = result[direction]
        offset = 0 if direction == 'up' else 1
        for number, samples in enumerate(traces[direction]):
            used = result['strokes'][2 * number + offset]['middle_ms']
            label = f'stroke {number + 1}, middle {used} ms'
            axes.plot(
                [sample[0] for sample in samples],
                [sample[1] for sample in samples],
                marker='.',
                label=label,
            )
        middle = values['middle_ms']
        axes.axvspan(
            middle,
            middle + values['ramp_ms'],
            color='orange',
            alpha=0.15,
            label='ramp, new values',
        )
        axes.axvspan(
            middle + values['ramp_ms'],
            middle + values['ramp_ms'] + values['end_ms'],
            color='gray',
            alpha=0.12,
            label='end time, new values',
        )
        axes.set_title(
            f'{names[direction]}: travel as at full power {values["travel_ms"]} ms, '
            f'new middle {middle} ms, ramp {values["ramp_ms"]} ms, end {values["end_ms"]} ms'
        )
        axes.set_ylabel('counts (4.9 mV each)')
        axes.grid(alpha=0.3)
        axes.legend(fontsize=8)
    panels[-1].set_xlabel('ms from the command')
    figure.suptitle(f'Calibration of node {result["node"]}, {result["time"]}')
    figure.tight_layout()
    figure.savefig(path, dpi=130)
    pyplot.close(figure)


def at_rate(board: Board, rate: int, action: Any) -> None:
    """Run action, in a baud trial at rate if rate is not 0, and end the trial afterwards."""
    if not rate:
        action()
        return
    home = BAUD_RATES[board.read(REG_BAUD, 1)[0]]
    board.write(REG_BAUD_TRIAL, BAUD_CODES[rate])
    board.set_rate(rate)
    try:
        action()
    finally:
        board.write(REG_BAUD_TRIAL, 0)
        board.set_rate(home)


def trace_at_rate(board: Board, rate: int, stroke: list[int], folder: Path) -> None:
    """Run trace_stroke, in a baud trial at rate if rate is not 0. THE MOTOR MOVES.

    The trial is ended afterwards. If that fails, the board returns by itself when its trial
    time is up.
    """
    if not rate:
        trace_stroke(board, stroke, folder)
        return
    home = BAUD_RATES[board.read(REG_BAUD, 1)[0]]
    board.write(REG_BAUD_TRIAL, BAUD_CODES[rate])
    board.set_rate(rate)
    try:
        trace_stroke(board, stroke, folder)
    finally:
        board.write(REG_BAUD_TRIAL, 0)
        board.set_rate(home)


def trace_stroke(board: Board, stroke: list[int], folder: Path) -> None:
    """Run one stroke, poll the two current readings during it, and save a table and a plot.

    stroke holds the command, max PWM, middle time, ramp time and end time. Each poll reads
    registers 8 to 20 in one request, which gives both readings and the state. The time of a
    sample is this computer's, taken when its answer arrives. The polling goes on for
    TRACE_AFTER_S after the stroke, to show the current falling. THE MOTOR MOVES.
    """
    board.write_many(REG_COMMAND, stroke)
    start = time.monotonic()
    rows: list[tuple[float, int, int, int]] = []
    ended: float | None = None
    while time.monotonic() - start < STROKE_WAIT_S:
        values = board.read(REG_CURRENT_R, REG_STATE - REG_CURRENT_R + 1)
        now = time.monotonic() - start
        state = values[-1]
        rows.append((round(now * 1000, 1), values[0], values[1], state))
        if ended is None and (state == STATE_IDLE or state >= STATE_FAULT):
            ended = now
        if ended is not None and now - ended > TRACE_AFTER_S:
            break
    show_stroke_result(board, ended)
    show_motor_stop(rows, 2 if stroke[0] == COMMAND_RAISE else 1)
    print(f'  {len(rows)} samples, {len(rows) / rows[-1][0] * 1000:.0f} a second')
    folder.mkdir(parents=True, exist_ok=True)
    name = time.strftime('%Y%m%d_%H%M%S') + ('_up' if stroke[0] == COMMAND_RAISE else '_down')
    with (folder / f'{name}.csv').open('w', newline='') as table:
        writer = csv.writer(table)
        writer.writerow(['ms', 'r_is_counts', 'l_is_counts', 'state'])
        writer.writerows(rows)
    times = [row[0] for row in rows]
    figure, axes = pyplot.subplots(figsize=(9, 4.5))
    axes.plot(times, [row[1] for row in rows], marker='.', label='R_IS (A0)')
    axes.plot(times, [row[2] for row in rows], marker='.', label='L_IS (A1)')
    if ended is not None:
        axes.axvline(ended * 1000, color='gray', linestyle='--', label='programmed stroke ended')
    axes.set_xlabel('ms from the command')
    axes.set_ylabel('counts (4.9 mV each)')
    axes.set_title(f'{name}: max PWM {stroke[1]}, middle {stroke[2]} ms, ramp {stroke[3]} ms')
    axes.legend()
    axes.grid(alpha=0.3)
    figure.tight_layout()
    figure.savefig(folder / f'{name}.png', dpi=130)
    pyplot.close(figure)
    print(f'  saved {folder / name}.csv and .png')


def stop_barrier(board: Board) -> None:
    """Send the stop command, which switches the motor off at once."""
    board.write(REG_COMMAND, COMMAND_STOP)
    show_stroke_result(board, 0.0)


def test_barrier(board: Board) -> None:
    """Test the barrier sketch with the motor off: a simulation and three refusals.

    The simulation waits for the middle time plus the end time and then lights the built-in
    LED. Nothing is sent to the motor driver.
    """
    before = board.read(REG_STATE, 4)
    total = SIMULATED_MIDDLE_MS + SIMULATED_END_MS
    board.write_many(
        REG_COMMAND, [COMMAND_SIMULATE_RAISE, 255, SIMULATED_MIDDLE_MS, 1, SIMULATED_END_MS]
    )
    busy = board.read(REG_STATE, 1)[0]
    print(f'  simulation taken, state {busy}: {"yes" if busy == COMMAND_SIMULATE_RAISE else "NO"}')
    board.write(REG_COMMAND, COMMAND_SIMULATE_RAISE)
    during = board.read(REG_STATE, 4)
    refused = during[2] == before[2] + 1 and during[3] == ERROR_BUSY
    print(f'  a command during it refused with error 1: {"yes" if refused else "NO"}')
    seen_s = follow_stroke(board)
    after = board.read(REG_STATE, 4)
    lasted_ms = board.read(REG_LAST_STROKE_MS, 1)[0]
    seen = 'still busy' if seen_s is None else f'{seen_s * 1000:.0f} ms'
    counted = after[0] == STATE_IDLE and after[1] == before[1] + 1
    print(f'  it ended after {lasted_ms} ms by the board ({total} asked), {seen} seen from here')
    print(f'  counted as completed, board idle: {"yes" if counted else "NO"}')
    print(f'  time exact: {"yes" if lasted_ms == total else "NO"}')
    board.write(REG_COMMAND, COMMAND_UNKNOWN)
    unknown = board.read(REG_STATE, 4)
    refused = unknown[2] == after[2] + 1 and unknown[3] == ERROR_UNKNOWN
    print(f'  command 4 refused with error 2: {"yes" if refused else "NO"}')
    board.write_many(REG_COMMAND, [COMMAND_RAISE, 256, 100, 1, 100])
    ranged = board.read(REG_STATE, 4)
    refused = ranged[0] == STATE_IDLE and ranged[2] == unknown[2] + 1 and ranged[3] == ERROR_RANGE
    print(f'  a raise with a max PWM of 256 refused with error 3: {"yes" if refused else "NO"}')
    board.write(REG_COMMAND, COMMAND_STOP)
    stopped = board.read(REG_STATE, 4)
    accepted = stopped[2] == ranged[2] and stopped[3] == 0
    print(f'  stop accepted at rest: {"yes" if accepted else "NO"}')
    print(f'  cycle count: {board.read(REG_CYCLE_COUNT, 1)[0]}')


def set_board_id(board: Board, new_id: int) -> None:
    """Give the board another Modbus ID, which it saves, and read the ID back at the new one.

    Only this board may be on the bus at its present ID. The board answers the command at the
    old ID and every later request at the new one.
    """
    if not BOARD_ID_MIN <= new_id <= BOARD_ID_MAX:
        print(f'an ID must be {BOARD_ID_MIN} to {BOARD_ID_MAX}')
        return
    print(f'  ID in force at node {board.node}: {board.read(REG_BOARD_ID, 1)[0]}')
    board.write(REG_NEW_BOARD_ID, new_id)
    board.write(REG_SETTINGS_COMMAND, SETTINGS_SAVE_ID)
    time.sleep(0.05)  # the two EEPROM cells take about 7 ms
    board.node = new_id
    answered = board.read(REG_BOARD_ID, 1)[0]
    print(f'  the board now answers at node {new_id} and reports ID {answered}')


class Bench:
    """The one board the page is connected to, if any."""

    def __init__(self) -> None:
        self.board: Board | None = None

    def need(self) -> Board:
        """Return the connected board, or raise ValueError if there is none."""
        if self.board is None:
            raise ValueError('not connected')
        return self.board

    def ports(self, _: Reply) -> Reply:
        """List the serial ports of this computer."""
        found = [{'device': p.device, 'description': p.description} for p in list_ports.comports()]
        return {'ports': [p for p in found if 'usb' in p['device'].lower()]}

    def connect(self, body: Reply) -> Reply:
        """Open a port for one node. settle is the wait after opening, for a Nano's USB port."""
        self.disconnect({})
        self.board = Board(body['port'], int(body['node']), float(body.get('settle', 0)))
        try:
            return self.status({})
        except NoAnswerError:
            return {'connected': True, 'rate': BAUD_RATES[1], 'note': 'the board does not answer'}

    def disconnect(self, _: Reply) -> Reply:
        """Close the port."""
        if self.board is not None:
            self.board.link.close()
            self.board = None
        return {'connected': False}

    def status(self, _: Reply) -> Reply:
        """Read the sketch's first registers and registers 20 to 37."""
        board = self.need()
        values = board.read(0, SKETCH_REGISTERS)
        registers = dict(enumerate(values))
        for offset, value in enumerate(read_status(board)):
            registers[REG_STATE + offset] = value
        return {'connected': True, 'rate': board.link.baudrate, 'registers': registers}

    def write(self, body: Reply) -> Reply:
        """Write one register, then read everything back."""
        self.need().write(int(body['register']), int(body['value']))
        return self.status({})

    def host_rate(self, body: Reply) -> Reply:
        """Change this computer's baud rate only."""
        self.need().set_rate(int(body['rate']))
        return {'connected': True, 'rate': int(body['rate'])}

    def find(self, _: Reply) -> Reply:
        """Try every baud rate until the board answers."""
        board = self.need()
        for rate in BAUD_RATES.values():
            board.set_rate(rate)
            try:
                return self.status({})
            except NoAnswerError:
                continue
        raise NoAnswerError('no answer at any of the rates')

    def trial(self, body: Reply) -> Reply:
        """Start a trial at a BAUD_ code and follow the board to that rate."""
        board = self.need()
        code = int(body['code'])
        board.write(REG_BAUD_TRIAL, code)
        board.set_rate(BAUD_RATES[code])
        return self.status({})

    def end_trial(self, _: Reply) -> Reply:
        """End a trial. The board returns to its stored rate, which is then looked for."""
        self.need().write(REG_BAUD_TRIAL, 0)
        return self.find({})

    def save(self, _: Reply) -> Reply:
        """Store the time-outs and the baud rate in force in the board's EEPROM."""
        self.need().write(REG_SETTINGS_COMMAND, SETTINGS_SAVE)
        time.sleep(0.1)
        return self.status({})

    def defaults(self, _: Reply) -> Reply:
        """Erase the stored settings. The board returns to 9600 baud."""
        board = self.need()
        board.write(REG_SETTINGS_COMMAND, SETTINGS_DEFAULTS)
        time.sleep(0.1)
        board.set_rate(BAUD_RATES[1])
        return self.status({})

    def sweep(self, _: Reply) -> Reply:
        """Try each rate in a short trial and count the failed exchanges. Nothing is saved."""
        board = self.need()
        home = board.link.baudrate
        board.write(REG_BAUD_TRIAL_S, SWEEP_TRIAL_S)
        rows = []
        for code, rate in BAUD_RATES.items():
            board.write(REG_BAUD_TRIAL, code)
            board.set_rate(rate)
            failures, mean_ms = count_exchanges(board, SWEEP_EXCHANGES)
            rows.append({'rate': rate, 'failed': failures, 'of': SWEEP_EXCHANGES, 'ms': mean_ms})
            try:
                board.write(REG_BAUD_TRIAL, 0)
            except NoAnswerError:
                time.sleep(SWEEP_TRIAL_S + 1)
            board.set_rate(home)
        board.write(REG_BAUD_TRIAL_S, DEFAULT_TRIAL_S)
        return {'sweep': rows, **self.status({})}

    def cut(self, _: Reply) -> Reply:
        """Measure how soon after a cut frame the board answers again (about a minute)."""
        rows = measure_deaf_time(self.need())
        return {'cut': rows, 'tries': CUT_TRIES, 'deaf_ms': deaf_time_ms(rows)}


def main() -> int:
    """Run one bench test. Returns 0, or 1 if the board did not answer."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--port', required=True, help='serial device of the adapter or the Nano')
    parser.add_argument('--node', type=int, default=21, help="the board's Modbus number")
    parser.add_argument('--settle', type=float, default=0.0, help='seconds to wait after opening')
    parser.add_argument(
        'test',
        choices=(
            'status',
            'lights',
            'frequency',
            'rates',
            'trial',
            'cut',
            'setid',
            'barrier',
            'stroke',
            'stop',
            'trace',
            'sense',
            'calibrate',
        ),
    )
    parser.add_argument('--direction', choices=('up', 'down'), default='up', help='stroke')
    parser.add_argument('--pwm', type=int, default=255, help='stroke: the max PWM, 0 to 255')
    parser.add_argument('--middle', type=int, default=300, help='stroke: ms at the max PWM')
    parser.add_argument('--ramp', type=int, default=RAMP_DEFAULT_MS, help='stroke: ms of the ramp')
    parser.add_argument('--end', type=int, default=END_DEFAULT_MS, help='ms at the last PWM value')
    parser.add_argument('--id', type=int, default=0, help='setid: the new Modbus number')
    parser.add_argument('--rate', type=int, choices=sorted(BAUD_CODES), default=57600)
    parser.add_argument('--save', action='store_true', help='trial: save, then restore defaults')
    parser.add_argument('--sensing', type=int, choices=(0, 1), help='sense: 1 on, 0 off')
    parser.add_argument('--fall', type=int, help='sense: counts, 0 for no check')
    parser.add_argument('--jam-level', type=int, help='sense: counts, 0 for no check')
    parser.add_argument('--hold', type=int, help='sense: ms a level must hold')
    parser.add_argument('--blank', type=int, help='sense: ms with no check from the start')
    parser.add_argument('--keep', action='store_true', help='sense: save the values')
    parser.add_argument(
        '--fast', type=int, choices=sorted(BAUD_CODES), default=0, help='trace: baud'
    )
    parser.add_argument(
        '--verify', type=int, default=0, help='calibrate: most round trips after the first'
    )
    parser.add_argument('--out', default='Arduino/bench/traces', help='trace: folder for files')
    args = parser.parse_args()
    try:
        board = Board(args.port, args.node, args.settle)
    except serial.SerialException as problem:
        print(f'cannot open {args.port}: {problem}')
        return 1
    tests = {
        'status': lambda: show_status(board),
        'lights': lambda: test_lights(board),
        'rates': lambda: test_rates(board),
        'frequency': lambda: test_frequency(board),
        'trial': lambda: test_trial(board, args.rate, args.save),
        'setid': lambda: set_board_id(board, args.id),
        'barrier': lambda: test_barrier(board),
        'stroke': lambda: run_stroke(
            board, args.direction, args.pwm, args.middle, args.ramp, args.end
        ),
        'stop': lambda: stop_barrier(board),
        'trace': lambda: trace_at_rate(
            board,
            args.fast,
            [
                COMMAND_RAISE if args.direction == 'up' else COMMAND_LOWER,
                args.pwm,
                args.middle,
                args.ramp,
                args.end,
            ],
            Path(args.out),
        ),
        'sense': lambda: set_sensing(
            board,
            [args.sensing, args.fall, args.jam_level, args.hold, args.blank],
            args.keep,
        ),
        'calibrate': lambda: at_rate(
            board,
            args.fast,
            lambda: calibrate(
                board,
                (
                    args.middle,
                    args.ramp if args.ramp != RAMP_DEFAULT_MS else CALIBRATE_RAMP_MS,
                    args.end if args.end != END_DEFAULT_MS else CALIBRATE_END_MS,
                ),
                args.verify or CALIBRATE_ROUNDS,
                args.keep,
                Path(args.out),
            ),
        ),
        'cut': lambda: test_cut_frame(board),
    }
    try:
        tests[args.test]()
    except NoAnswerError as problem:
        print(f'no valid answer from node {args.node}: {problem}')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
