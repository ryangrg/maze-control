"""A small window with Up, Down and Stop buttons for one bench barrier board.

Run from the repository's top folder, with pyserial and PyQt6 installed:

    python Arduino/bench/barrier_buttons.py
    python Arduino/bench/barrier_buttons.py --port /dev/cu.usbserial-AR0K3VZ7 --node 1

Up and Down send one stroke with the values in the window, as the control program does. Stop
switches the motor off at once. Keys: the up and down arrows, and the space bar for Stop.
THE MOTOR MOVES: keep clear of the actuator. Like bench.py it is for a bench, not for the maze.
"""

from __future__ import annotations

import argparse
import sys

import serial
from bench import (
    COMMAND_LOWER,
    COMMAND_RAISE,
    COMMAND_STOP,
    REG_COMMAND,
    REG_CYCLE_COUNT,
    REG_LAST_STROKE_MS,
    REG_STATE,
    Board,
    NoAnswerError,
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QGridLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

DEFAULT_PORT = '/dev/cu.usbserial-AR0K3VZ7'  # the bench RS-485 adapter
DEFAULT_NODE = 1
POLL_MS = 150
STATE_NAMES = {0: 'idle', 1: 'raising', 2: 'lowering', 6: 'simulating', 7: 'simulating'}
STATE_NAMES[100] = 'FAULT'
BUTTON_STYLE = 'font-size: 28px; padding: 18px;'
STOP_STYLE = BUTTON_STYLE + ' background: #A32D2D; color: white;'


class BarrierWindow(QWidget):
    """Up, Down and Stop for the board on one serial port."""

    def __init__(self, board: Board) -> None:
        super().__init__()
        self.board = board
        self.setWindowTitle(f'Barrier, node {board.node}')
        self.pwm = self.number(255, 0, 255)
        self.up_ms = self.number(1000, 0, 9000)
        self.down_ms = self.number(1000, 0, 9000)
        self.ramp_ms = self.number(310, 20, 5000)
        self.end_ms = self.number(300, 0, 2000)
        self.status = QLabel('')
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setStyleSheet('font-size: 16px;')

        up = self.button('▲  Up', BUTTON_STYLE, lambda: self.stroke(COMMAND_RAISE, self.up_ms))
        lower = lambda: self.stroke(COMMAND_LOWER, self.down_ms)  # noqa: E731
        down = self.button('▼  Down', BUTTON_STYLE, lower)
        stop = self.button('Stop', STOP_STYLE, self.stop)
        QShortcut(QKeySequence(Qt.Key.Key_Up), self, up.click)
        QShortcut(QKeySequence(Qt.Key.Key_Down), self, down.click)
        QShortcut(QKeySequence(Qt.Key.Key_Space), self, stop.click)

        values = QGridLayout()
        rows = (
            ('Max PWM (0 to 255)', self.pwm),
            ('Up: middle time (ms)', self.up_ms),
            ('Down: middle time (ms)', self.down_ms),
            ('Ramp time (ms)', self.ramp_ms),
            ('End time (ms)', self.end_ms),
        )
        for row, (name, box) in enumerate(rows):
            values.addWidget(QLabel(name), row, 0)
            values.addWidget(box, row, 1)

        layout = QVBoxLayout(self)
        layout.addWidget(up)
        layout.addWidget(stop)
        layout.addWidget(down)
        layout.addWidget(self.status)
        layout.addLayout(values)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.show_status)
        self.timer.start(POLL_MS)

    def number(self, value: int, least: int, most: int) -> QSpinBox:
        """Return a number box from least to most that starts at value."""
        box = QSpinBox()
        box.setRange(least, most)
        box.setValue(value)
        box.setFocusPolicy(Qt.FocusPolicy.ClickFocus)  # the arrow keys stay with the buttons
        return box

    def button(self, text: str, style: str, action: object) -> QPushButton:
        """Return a large button that calls action."""
        button = QPushButton(text)
        button.setStyleSheet(style)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(action)
        return button

    def stroke(self, command: int, middle: QSpinBox) -> None:
        """Send one raise or lowering with the values in the window."""
        values = [command, self.pwm.value(), middle.value(), self.ramp_ms.value()]
        self.send(lambda: self.board.write_many(REG_COMMAND, [*values, self.end_ms.value()]))

    def stop(self) -> None:
        """Switch the motor off at once."""
        self.send(lambda: self.board.write(REG_COMMAND, COMMAND_STOP))

    def send(self, request: object) -> None:
        """Send one request and show the board's state, or that it did not answer."""
        try:
            request()
        except (NoAnswerError, serial.SerialException) as problem:
            self.status.setText(f'no answer: {problem}')
            return
        self.show_status()

    def show_status(self) -> None:
        """Read the state, the counters and the last stroke's time and show them."""
        try:
            state, _, refused, error = self.board.read(REG_STATE, 4)
            cycles = self.board.read(REG_CYCLE_COUNT, 1)[0]
            lasted = self.board.read(REG_LAST_STROKE_MS, 1)[0]
        except (NoAnswerError, serial.SerialException):
            self.status.setText('the board does not answer')
            return
        name = STATE_NAMES.get(state, str(state))
        note = f', last error {error}' if error else ''
        counts = f'cycles {cycles}   |   refused {refused}{note}'
        self.status.setText(f'{name}   |   last stroke {lasted} ms   |   {counts}')


def main() -> int:
    """Open the window for one board. Returns 1 if the port cannot be opened."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--port', default=DEFAULT_PORT, help='serial device of the adapter')
    parser.add_argument('--node', type=int, default=DEFAULT_NODE, help="the board's Modbus number")
    parser.add_argument('--settle', type=float, default=0.0, help='seconds to wait after opening')
    args = parser.parse_args()
    try:
        board = Board(args.port, args.node, args.settle)
    except serial.SerialException as problem:
        print(f'cannot open {args.port}: {problem}')
        return 1
    app = QApplication(sys.argv[:1])
    window = BarrierWindow(board)
    window.resize(420, 520)
    window.show()
    window.raise_()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
