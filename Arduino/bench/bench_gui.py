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
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import serial
from bench import Bench, NoAnswerError

PAGE = Path(__file__).with_name('bench_gui.html')
HTTP_OK = 200
HTTP_BAD_REQUEST = 400
HTTP_NOT_FOUND = 404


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
