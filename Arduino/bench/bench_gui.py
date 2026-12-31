"""A page in the browser to operate one bench board: status, lights, time-outs, baud rate.

Run from the repository's top folder, with pyserial installed, then open the address it prints:

    python Arduino/bench/bench_gui.py

It serves one page on this computer only (127.0.0.1) and talks to the board with the Board
class of bench.py. Like bench.py it is for a bench, not for the maze.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import serial
from bench import (
    BAUD_RATES,
    CUT_TRIES,
    REG_BAUD_TRIAL,
    REG_SETTINGS_COMMAND,
    REG_STATE,
    SETTINGS_DEFAULTS,
    SETTINGS_SAVE,
    STATUS_NAMES,
    Board,
    NoAnswerError,
    count_exchanges,
    deaf_time_ms,
    measure_deaf_time,
)
from serial.tools import list_ports

PAGE = Path(__file__).with_name('bench_gui.html')
HTTP_OK = 200
HTTP_BAD_REQUEST = 400
HTTP_NOT_FOUND = 404
SWEEP_EXCHANGES = 50
SWEEP_TRIAL_S = 10
DEFAULT_TRIAL_S = 60
REG_BAUD_TRIAL_S = 34
SKETCH_REGISTERS = 4  # registers 0 to 3 are shown as the sketch's own

Reply = dict[str, Any]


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
        """Read the sketch's first registers and registers 20 to 35."""
        board = self.need()
        values = board.read(0, SKETCH_REGISTERS)
        registers = dict(enumerate(values))
        for first in range(REG_STATE, REG_STATE + len(STATUS_NAMES), 4):
            for offset, value in enumerate(board.read(first, 4)):
                registers[first + offset] = value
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


BENCH = Bench()
ACTIONS = {
    name: getattr(BENCH, name)
    for name in (
        'ports',
        'connect',
        'disconnect',
        'status',
        'write',
        'host_rate',
        'find',
        'trial',
        'end_trial',
        'save',
        'defaults',
        'sweep',
        'cut',
    )
}


class Handler(BaseHTTPRequestHandler):
    """Serves the page and answers its requests, one at a time."""

    def reply(self, code: int, content_type: str, data: bytes) -> None:
        """Send one complete answer."""
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802 (the name http.server calls)
        """Serve the page."""
        if self.path == '/':
            self.reply(HTTP_OK, 'text/html; charset=utf-8', PAGE.read_bytes())
        else:
            self.reply(HTTP_NOT_FOUND, 'text/plain', b'not found')

    def do_POST(self) -> None:  # noqa: N802 (the name http.server calls)
        """Run one action named by the path, with a JSON body, and answer in JSON."""
        action = ACTIONS.get(self.path.removeprefix('/api/'))
        if action is None:
            self.reply(HTTP_NOT_FOUND, 'text/plain', b'not found')
            return
        length = int(self.headers.get('Content-Length', 0))
        try:
            body = json.loads(self.rfile.read(length) or b'{}')
            result, code = action(body), HTTP_OK
        except NoAnswerError as problem:
            result, code = {'error': f'no valid answer: {problem}'}, HTTP_OK
        except (ValueError, KeyError, serial.SerialException) as problem:
            result, code = {'error': str(problem)}, HTTP_BAD_REQUEST
        self.reply(code, 'application/json', json.dumps(result).encode())

    def log_message(self, *_: object) -> None:
        """Keep the terminal quiet: the page shows what happened."""


def main() -> None:
    """Serve the page until Ctrl-C."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--http-port', type=int, default=int(os.environ.get('PORT', '8790')))
    args = parser.parse_args()
    server = HTTPServer(('127.0.0.1', args.http_port), Handler)
    print(f'Bench page: http://127.0.0.1:{args.http_port}/   (Ctrl-C to stop)')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        BENCH.disconnect({})


if __name__ == '__main__':
    main()
