"""Bench tests for one board with the new firmware, on an RS-485 adapter or on the Nano's USB.

Run from the repository's top folder, with pyserial installed:

    python Arduino/bench/bench.py --port PORT --node 21 status
    python Arduino/bench/bench.py --port PORT --node 21 lights
    python Arduino/bench/bench.py --port PORT --node 21 frequency
    python Arduino/bench/bench.py --port PORT --node 21 rates
    python Arduino/bench/bench.py --port PORT --node 21 trial --rate 57600
    python Arduino/bench/bench.py --port PORT --node 21 cut
    python Arduino/bench/bench.py --port PORT --node 1 setid --id 104

On the Nano's own USB port add --settle 2.5: opening that port resets the board. The register
numbers are those of Arduino/lib/MazeBus/MazeBus.h. This script is for a bench, not for the
maze: it changes a board's baud rate and sends damaged frames on purpose.
"""

from __future__ import annotations

import argparse
import struct
import sys
import time
from typing import Any

import serial
from serial.tools import list_ports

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
BAUD_RATES = {1: 9600, 2: 19200, 3: 38400, 4: 57600, 5: 115200}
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
        """Try the five baud rates until the board answers."""
        board = self.need()
        for rate in BAUD_RATES.values():
            board.set_rate(rate)
            try:
                return self.status({})
            except NoAnswerError:
                continue
        raise NoAnswerError('no answer at any of the five rates')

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
        'test', choices=('status', 'lights', 'frequency', 'rates', 'trial', 'cut', 'setid')
    )
    parser.add_argument('--id', type=int, default=0, help='setid: the new Modbus number')
    parser.add_argument('--rate', type=int, choices=sorted(BAUD_CODES), default=57600)
    parser.add_argument('--save', action='store_true', help='trial: save, then restore defaults')
    args = parser.parse_args()
    try:
        board = Board(args.port, args.node, args.settle)
    except serial.SerialException as problem:
        print(f'cannot open {args.port}: {problem}')
        return 1
    try:
        if args.test == 'status':
            show_status(board)
        elif args.test == 'lights':
            test_lights(board)
        elif args.test == 'rates':
            test_rates(board)
        elif args.test == 'frequency':
            test_frequency(board)
        elif args.test == 'trial':
            test_trial(board, args.rate, args.save)
        elif args.test == 'setid':
            set_board_id(board, args.id)
        else:
            test_cut_frame(board)
    except NoAnswerError as problem:
        print(f'no valid answer from node {args.node}: {problem}')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
