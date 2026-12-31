"""A window to operate one bench board: status, lights, time-outs, baud rate.

Run from the repository's top folder, with pyserial and PyQt6 (or PyQt5) installed:

    python Arduino/bench/bench_qt.py

It talks to the board with the Bench class of bench.py, in a second thread so that the window
stays usable during the long tests. Like bench.py it is for a bench, not for the maze.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from datetime import datetime
from typing import Any

import serial
from bench import (
    BAUD_RATES,
    PWM_MAX,
    PWM_MIN,
    PWM_UNIT_HZ,
    REG_PWM_FREQUENCY,
    STATUS_NAMES,
    Bench,
    NoAnswerError,
)

try:
    from PyQt6.QtCore import QObject, Qt, QThread, QTimer, pyqtSignal, pyqtSlot
    from PyQt6.QtWidgets import (
        QApplication,
        QCheckBox,
        QComboBox,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QLabel,
        QPlainTextEdit,
        QPushButton,
        QSlider,
        QSpinBox,
        QVBoxLayout,
        QWidget,
    )

    HORIZONTAL = Qt.Orientation.Horizontal
except ImportError:  # the rig's environment has PyQt5
    from PyQt5.QtCore import QObject, Qt, QThread, QTimer, pyqtSignal, pyqtSlot
    from PyQt5.QtWidgets import (
        QApplication,
        QCheckBox,
        QComboBox,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QLabel,
        QPlainTextEdit,
        QPushButton,
        QSlider,
        QSpinBox,
        QVBoxLayout,
        QWidget,
    )

    HORIZONTAL = Qt.Horizontal

Reply = dict[str, Any]
Job = Callable[[], Reply]

REG_STATE = 20
REG_LAST_ERROR = 23
REG_UPTIME_LOW = 26
REG_UPTIME_HIGH = 27
REG_BOARD_TYPE = 28
REG_TIMEOUTS = (29, 30, 31)
REG_BAUD_TRIAL = 33
REG_BAUD_TRIAL_S = 34
REG_BAUD = 35
REG_BOARD_ID = 36
STATE_FAULT = 100
NANO_USB_SETTLE_S = 2.5
POLL_MS = 1000
DEFAULT_TRIAL_CODE = 4  # 57600 baud
ERRORS = (
    'none',
    'busy',
    'unknown command',
    'value out of range',
    'pump at its limit',
    'syringe empty',
    'a button is held',
    'stopped by the maximum time',
    'blocked',
    'saved settings damaged',
    'baud trial ended, stored rate back',
)
BOARDS = ('test sketch', 'barrier', 'pump', 'lights')
LIGHTS = (('Room (D10)', 0), ('Infrared (D9)', 1))
TIMEOUTS = (('Response (40 to 500)', 29), ('Byte (5 to 500)', 30), ('Stream (5 to 1000)', 31))


def name_of(names: tuple[str, ...], value: int) -> str:
    """Return names[value], or an empty string if value has no name."""
    return names[value] if value < len(names) else ''


def meaning(registers: dict[int, int], register: int) -> str:
    """Return a status register's value in words, or an empty string."""
    value = registers[register]
    if register == REG_STATE:
        return 'idle' if value == 0 else 'fault' if value == STATE_FAULT else 'busy'
    if register == REG_UPTIME_LOW:
        return f'{value + 65536 * registers[REG_UPTIME_HIGH]} s since power-up'
    words = {
        REG_LAST_ERROR: name_of(ERRORS, value),
        REG_BOARD_TYPE: name_of(BOARDS, value),
        REG_BAUD_TRIAL: f'trial at {BAUD_RATES[value]}' if value in BAUD_RATES else 'no trial',
        REG_BAUD_TRIAL_S: 's',
        REG_BAUD: f'{BAUD_RATES.get(value, "?")} baud',
        REG_BOARD_ID: 'the Modbus ID in force',
    }
    return words.get(register, 'ms' if register in REG_TIMEOUTS else '')


class Worker(QObject):
    """Runs one job at a time on the board, outside the window's thread."""

    done = pyqtSignal(str, object)
    failed = pyqtSignal(str, str)

    @pyqtSlot(str, object)
    def run(self, name: str, job: Job) -> None:
        """Run job and report its result or the reason it failed."""
        try:
            self.done.emit(name, job())
        except NoAnswerError as problem:
            self.failed.emit(name, f'no valid answer: {problem}')
        except (ValueError, KeyError, serial.SerialException) as problem:
            self.failed.emit(name, str(problem))


class BenchWindow(QWidget):
    """The bench window. Every action on the board goes through the worker thread."""

    request = pyqtSignal(str, object)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle('Maze board bench')
        self.bench = Bench()
        self.connected = False
        self.busy = False
        self.waiting: list[tuple[str, Job]] = []
        self.frequency_in_force = 0  # register 2 as last read, units of 10 Hz

        self.thread_ = QThread(self)
        self.worker = Worker()
        self.worker.moveToThread(self.thread_)
        self.request.connect(self.worker.run)
        self.worker.done.connect(self.finish)
        self.worker.failed.connect(self.fail)
        self.thread_.start()

        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumBlockCount(500)
        grid = QGridLayout(self)
        grid.addWidget(self.connection_box(), 0, 0)
        grid.addWidget(self.lights_box(), 0, 1)
        grid.addWidget(self.status_box(), 1, 0, 2, 1)
        grid.addWidget(self.trial_box(), 1, 1)
        grid.addWidget(self.settings_box(), 2, 1)
        log_group = QGroupBox('Log')
        QVBoxLayout(log_group).addWidget(self.log_box)
        grid.addWidget(log_group, 3, 0, 1, 2)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(POLL_MS)
        self.start('ports', lambda: self.bench.ports({}))

    # ---- the boxes of the window ----

    def connection_box(self) -> QGroupBox:
        """Build the box that picks the port and the node and connects."""
        box = QGroupBox('Connection')
        layout = QGridLayout(box)
        self.port = QComboBox()
        self.node = QSpinBox()
        self.node.setRange(1, 247)
        self.node.setValue(21)
        self.nano_usb = QCheckBox("Nano's own USB port (resets the board, waits 2.5 s)")
        self.link = QLabel('Not connected')
        self.host_rate = QComboBox()
        for rate in BAUD_RATES.values():
            self.host_rate.addItem(str(rate), rate)
        self.host_rate.activated.connect(self.set_host_rate)
        layout.addWidget(QLabel('Port'), 0, 0)
        layout.addWidget(self.port, 0, 1, 1, 2)
        layout.addWidget(self.button('Refresh', 'ports', lambda: self.bench.ports({})), 0, 3)
        layout.addWidget(QLabel('Node'), 1, 0)
        layout.addWidget(self.node, 1, 1)
        layout.addWidget(self.nano_usb, 1, 2, 1, 2)
        connect = QPushButton('Connect')
        connect.clicked.connect(self.connect_board)
        layout.addWidget(connect, 2, 0, 1, 2)
        layout.addWidget(
            self.button('Disconnect', 'disconnect', lambda: self.bench.disconnect({})), 2, 2
        )
        layout.addWidget(self.link, 2, 3)
        layout.addWidget(QLabel("Computer's baud rate"), 3, 0, 1, 2)
        layout.addWidget(self.host_rate, 3, 2)
        layout.addWidget(
            self.button("Find the board's rate", 'find', lambda: self.bench.find({})), 3, 3
        )
        return box

    def lights_box(self) -> QGroupBox:
        """Build the box with a slider for each light and a field to write any register."""
        box = QGroupBox('Lights')
        layout = QGridLayout(box)
        self.sliders: dict[int, QSlider] = {}
        self.slider_values: dict[int, QLabel] = {}
        for row, (label, register) in enumerate(LIGHTS):
            slider = QSlider(HORIZONTAL)
            slider.setRange(0, 255)
            value = QLabel('0')
            slider.valueChanged.connect(value.setNum)
            slider.sliderReleased.connect(lambda r=register: self.write(r, self.sliders[r].value()))
            off = QPushButton('Off')
            off.clicked.connect(lambda _=False, r=register: self.write(r, 0))
            self.sliders[register] = slider
            self.slider_values[register] = value
            layout.addWidget(QLabel(label), row, 0)
            layout.addWidget(slider, row, 1, 1, 2)
            layout.addWidget(value, row, 3)
            layout.addWidget(off, row, 4)
        self.raw_register = QSpinBox()
        self.raw_register.setRange(0, 37)
        self.raw_register.setValue(1)
        self.raw_value = QSpinBox()
        self.raw_value.setRange(0, 65535)
        self.raw_value.setValue(300)
        write = QPushButton('Write')
        write.clicked.connect(lambda: self.write(self.raw_register.value(), self.raw_value.value()))
        self.frequency = QSpinBox()
        self.frequency.setRange(PWM_MIN * PWM_UNIT_HZ, PWM_MAX * PWM_UNIT_HZ)
        self.frequency.setSingleStep(PWM_UNIT_HZ)
        self.frequency.setSuffix(' Hz')
        self.frequency.setKeyboardTracking(False)
        self.frequency.editingFinished.connect(self.set_frequency)
        layout.addWidget(QLabel('PWM frequency'), 2, 0)
        layout.addWidget(self.frequency, 2, 1, 1, 2)
        layout.addWidget(QLabel('30 Hz to 20 kHz, both lights'), 2, 3, 1, 2)
        layout.addWidget(QLabel('Write register'), 3, 0)
        layout.addWidget(self.raw_register, 3, 1)
        layout.addWidget(QLabel('value'), 3, 2)
        layout.addWidget(self.raw_value, 3, 3)
        layout.addWidget(write, 3, 4)
        note = QLabel('A value above 255 on register 0 or 1 should be refused with error 3.')
        layout.addWidget(note, 4, 0, 1, 5)
        return box

    def status_box(self) -> QGroupBox:
        """Build the box that shows registers 20 to 37."""
        box = QGroupBox('Status')
        layout = QGridLayout(box)
        self.auto = QCheckBox('Read every second')
        self.auto.setChecked(True)
        layout.addWidget(self.button('Read now', 'status', lambda: self.bench.status({})), 0, 0)
        layout.addWidget(self.auto, 0, 1, 1, 3)
        for column, title in enumerate(('Reg', 'Name', 'Value', 'Meaning')):
            layout.addWidget(QLabel(f'<b>{title}</b>'), 1, column)
        self.status_values: dict[int, tuple[QLabel, QLabel]] = {}
        for offset, name in enumerate(STATUS_NAMES):
            register = REG_STATE + offset
            cells = (QLabel(''), QLabel(''))
            self.status_values[register] = cells
            layout.addWidget(QLabel(str(register)), offset + 2, 0)
            layout.addWidget(QLabel(name), offset + 2, 1)
            layout.addWidget(cells[0], offset + 2, 2)
            layout.addWidget(cells[1], offset + 2, 3)
        layout.setColumnStretch(3, 1)
        return box

    def trial_box(self) -> QGroupBox:
        """Build the box that starts, keeps and ends a baud-rate trial."""
        box = QGroupBox('Baud rate trial')
        layout = QGridLayout(box)
        self.trial_rate = QComboBox()
        for code, rate in BAUD_RATES.items():
            self.trial_rate.addItem(str(rate), code)
        self.trial_rate.setCurrentIndex(DEFAULT_TRIAL_CODE - 1)
        self.trial_time = QSpinBox()
        self.trial_time.setRange(10, 300)
        self.trial_time.setValue(60)
        self.trial_time.setSuffix(' s')
        start = QPushButton('Start trial')
        start.clicked.connect(self.start_trial)
        sweep = QPushButton('Test all five rates')
        sweep.clicked.connect(self.start_sweep)
        layout.addWidget(QLabel('Rate to try'), 0, 0)
        layout.addWidget(self.trial_rate, 0, 1)
        layout.addWidget(QLabel('for'), 0, 2)
        layout.addWidget(self.trial_time, 0, 3)
        layout.addWidget(start, 1, 0, 1, 2)
        layout.addWidget(self.button('Keep and save', 'save', lambda: self.bench.save({})), 1, 2)
        layout.addWidget(
            self.button('End trial', 'end trial', lambda: self.bench.end_trial({})), 1, 3
        )
        layout.addWidget(sweep, 2, 0, 1, 2)
        layout.addWidget(QLabel('About 20 s. Nothing is saved.'), 2, 2, 1, 2)
        self.sweep_cells: dict[int, QLabel] = {}
        for row, rate in enumerate(BAUD_RATES.values()):
            cell = QLabel('not run yet')
            self.sweep_cells[rate] = cell
            layout.addWidget(QLabel(f'{rate} baud'), row + 3, 0, 1, 2)
            layout.addWidget(cell, row + 3, 2, 1, 2)
        note = QLabel('A trial that is not saved ends by itself, with error 10.')
        layout.addWidget(note, 8, 0, 1, 4)
        return box

    def settings_box(self) -> QGroupBox:
        """Build the box for the three time-outs, the stored settings and the deaf time."""
        box = QGroupBox('Time-outs and stored settings')
        layout = QGridLayout(box)
        self.timeouts: dict[int, QSpinBox] = {}
        for row, (label, register) in enumerate(TIMEOUTS):
            field = QSpinBox()
            field.setRange(0, 65535)
            field.setSuffix(' ms')
            self.timeouts[register] = field
            layout.addWidget(QLabel(label), row, 0, 1, 2)
            layout.addWidget(field, row, 2)
        apply = QPushButton('Apply')
        apply.clicked.connect(self.apply_timeouts)
        buttons = QHBoxLayout()
        buttons.addWidget(apply)
        buttons.addWidget(self.button('Save to the board', 'save', lambda: self.bench.save({})))
        buttons.addWidget(
            self.button('Restore defaults', 'defaults', lambda: self.bench.defaults({}))
        )
        layout.addLayout(buttons, 3, 0, 1, 3)
        cut = QPushButton('Measure the deaf time')
        cut.clicked.connect(self.start_cut)
        self.cut_result = QLabel('Sends cut frames. About a minute.')
        layout.addWidget(cut, 4, 0, 1, 2)
        layout.addWidget(self.cut_result, 4, 2)
        return box

    def button(self, text: str, name: str, job: Job) -> QPushButton:
        """Return a button that runs job on the board under the given name."""
        button = QPushButton(text)
        button.clicked.connect(lambda: self.start(name, job))
        return button

    # ---- actions ----

    def log(self, text: str) -> None:
        """Add one line to the log, with the time."""
        self.log_box.appendPlainText(f'{datetime.now():%H:%M:%S}  {text}')

    def start(self, name: str, job: Job) -> None:
        """Run job on the board now, or after the job that is running."""
        if self.busy:
            self.waiting.append((name, job))
            return
        self.busy = True
        self.request.emit(name, job)

    def poll(self) -> None:
        """Read the status once, if connected, wanted and nothing else is running."""
        if self.connected and self.auto.isChecked() and not self.busy:
            self.start('', lambda: self.bench.status({}))

    def connect_board(self) -> None:
        """Open the chosen port for the chosen node."""
        settle = NANO_USB_SETTLE_S if self.nano_usb.isChecked() else 0
        request = {'port': self.port.currentData(), 'node': self.node.value(), 'settle': settle}
        self.start('connect', lambda: self.bench.connect(request))

    def set_host_rate(self) -> None:
        """Change this computer's baud rate to the one chosen."""
        rate = self.host_rate.currentData()
        self.start('computer rate', lambda: self.bench.host_rate({'rate': rate}))

    def write(self, register: int, value: int) -> None:
        """Write one register and read everything back."""
        request = {'register': register, 'value': value}
        self.start(f'write {value} to register {register}', lambda: self.bench.write(request))

    def set_frequency(self) -> None:
        """Write the PWM frequency field to register 2, if it differs from the one in force."""
        value = self.frequency.value() // PWM_UNIT_HZ
        if self.connected and value != self.frequency_in_force:
            self.frequency_in_force = value
            self.write(REG_PWM_FREQUENCY, value)

    def apply_timeouts(self) -> None:
        """Write the three time-out fields to the board."""
        for register, field in self.timeouts.items():
            self.write(register, field.value())

    def start_trial(self) -> None:
        """Set the trial time, then start a trial at the chosen rate."""
        code = self.trial_rate.currentData()
        self.write(REG_BAUD_TRIAL_S, self.trial_time.value())
        self.start(f'trial at {BAUD_RATES[code]}', lambda: self.bench.trial({'code': code}))

    def start_sweep(self) -> None:
        """Test all five baud rates."""
        self.log('testing all five rates, about 20 s')
        self.start('test of all rates', lambda: self.bench.sweep({}))

    def start_cut(self) -> None:
        """Measure how long the board stays deaf after a cut frame."""
        self.log('measuring the deaf time, about a minute')
        self.start('deaf time', lambda: self.bench.cut({}))

    # ---- results ----

    def next_job(self) -> None:
        """Mark the board free and start the next waiting job, if any."""
        self.busy = False
        if self.waiting:
            self.start(*self.waiting.pop(0))

    def fail(self, name: str, reason: str) -> None:
        """Log a failed job. A failed status read marks the board as not answering."""
        if name:
            self.log(f'{name}: {reason}')
        elif self.connected:
            self.link.setText('Connected, no answer')
        self.next_job()

    def finish(self, name: str, result: Reply) -> None:
        """Show the result of a finished job."""
        if name:
            self.log(f'{name}: ok')
        if 'connected' in result:
            self.connected = result['connected']
            note = result.get('note')
            self.link.setText(
                ('Connected, ' + note if note else 'Connected')
                if self.connected
                else 'Not connected'
            )
            if note:
                self.log(note)
        if 'rate' in result:
            self.host_rate.setCurrentIndex(self.host_rate.findData(result['rate']))
        if 'ports' in result:
            self.show_ports(result['ports'])
        if 'sweep' in result:
            for row in result['sweep']:
                text = f'{row["failed"]} of {row["of"]} failed, {row["ms"]:.1f} ms each'
                self.sweep_cells[row['rate']].setText(text)
        if 'cut' in result:
            self.show_cut(result)
        if 'registers' in result:
            self.show_registers(result['registers'])
        self.next_job()

    def show_ports(self, ports: list[dict[str, str]]) -> None:
        """Fill the list of serial ports."""
        self.port.clear()
        for port in ports:
            self.port.addItem(f'{port["device"]} ({port["description"]})', port['device'])

    def show_cut(self, result: Reply) -> None:
        """Show the deaf time and log the answers at each delay."""
        answered = [row for row in result['cut'] if row[1] > 0]
        if result['deaf_ms'] is None:
            self.cut_result.setText('Still deaf at the longest delay tried.')
        else:
            first = answered[0][0]
            self.cut_result.setText(
                f'Deaf for up to {result["deaf_ms"]} ms. First answer at {first} ms.'
            )
        rows = ', '.join(f'{delay}: {count}' for delay, count in result['cut'])
        self.log(f'cut frame, delay in ms: answered of {result["tries"]}\n  {rows}')

    def show_registers(self, registers: dict[int, int]) -> None:
        """Show the status registers and bring the sliders and fields up to date."""
        for register, (value, words) in self.status_values.items():
            value.setText(str(registers[register]))
            words.setText(meaning(registers, register))
        for register, slider in self.sliders.items():
            if not slider.isSliderDown():
                slider.setValue(registers[register])
        for register, field in self.timeouts.items():
            if not field.hasFocus():
                field.setValue(registers[register])
        if not self.frequency.hasFocus():
            self.frequency.setValue(registers[REG_PWM_FREQUENCY] * PWM_UNIT_HZ)
        self.frequency_in_force = registers[REG_PWM_FREQUENCY]
        if not self.trial_time.hasFocus():
            self.trial_time.setValue(registers[REG_BAUD_TRIAL_S])

    def closeEvent(self, event: object) -> None:  # noqa: N802 (the name Qt calls)
        """Stop the worker thread and close the port when the window closes."""
        self.timer.stop()
        self.thread_.quit()
        self.thread_.wait()
        self.bench.disconnect({})
        super().closeEvent(event)  # type: ignore[arg-type]


def main() -> int:
    """Show the bench window until it is closed."""
    app = QApplication(sys.argv)
    window = BenchWindow()
    window.resize(980, 760)
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
