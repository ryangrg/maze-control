"""The rig checker: run the bus tests one at a time while watching the maze.

    python -m mazecontrol.rig_checker [--settings FOLDER] [--config FILE] [--folder FOLDER]
    python -m mazecontrol.rig_checker --install-launcher [the same options]

Run it from the Ubuntu folder, on the rig, while the control program is closed: only one
program can use the serial port. The window shows the tracker's video and the list of
tests (mazecontrol/rig_tests.py). The person at the window selects a row, presses Run,
watches the maze, and ticks "Looked right" when the barriers did what the row says. The
bus's own result appears in the row. Whoever checks the measurements afterwards stores a
verdict with mazecontrol/rig_progress.py, and it appears in the last column.

Everything is kept in --folder (mazecontrol/rig_progress.py), so the window can be closed
at any time and opened again where it was left.

--settings is the folder with the control program's parameter files (the barriers' move
times and the pumps' values). The default is the Ubuntu folder. --config is the path of
local_config.json (the tracker's address). The default is that file in --settings. These
files are only read.

--install-launcher puts an icon on the desktop that starts the checker with the same
settings.

With MAZE_CONTROL_SIM=1 the window runs without the rig: the devices are the models of
sim/bus.py and the video is the mock tracker's.
"""

import argparse
import datetime
import json
import logging
import os
import shutil
import subprocess
import sys
import time
from typing import Any

import numpy as np
import sim
from PyQt5.QtCore import QPointF, Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QBrush,
    QCloseEvent,
    QColor,
    QIcon,
    QImage,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
)
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from mazecontrol import rig_bus, rig_progress, rig_tests

log = logging.getLogger('maze.rig_checker')

CODE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_FOLDER = '~/maze-control-rig-checker'
CONFIG_FILE = 'local_config.json'
LOG_FILE = 'rig_checker.log'
ICON_FILE = 'rig_checker.png'
LAUNCHER = 'Rig Checker.desktop'
TITLE = 'Rig Checker'

# The tracker, as the control program starts it (main_2s2c_v2.py, WorkerVideoThread)
PI_USER = 'raspberrypi-d'
PORT_REQUEST = 5101
PORT_FRAMES = 5102
TRACKER_ARGUMENTS = '30 1000 480 480 4000 4000'  # fps, threshold, width, height, ISO, shutter
TRACKER_START_WAIT = 3.0  # seconds the tracker's script is given to start
TRACKER_ANSWER_MS = 10000
FRAME_POLL_MS = 500
VIDEO_SIZE = 480
VIDEO_STOP_WAIT_MS = 15000

COLUMNS = ['Part', 'Test', 'Takes', 'Bus result', 'Looked right', 'Your note', 'Checked afterwards']
PART, TEST, TAKES, RESULT, LOOKED, NOTE, REVIEW = range(7)
WIDTHS = {PART: 150, TEST: 280, TAKES: 65, LOOKED: 110, NOTE: 150, REVIEW: 230}
WINDOW_SIZE = (1700, 900)
REVIEW_PERIOD_MS = 2000
INFRARED_DEFAULT = 255
BRIGHTNESS_MAX = 255
ICON_SIZE = 128
AS_PREDICTED = QColor(200, 235, 200)
NOT_AS_PREDICTED = QColor(245, 190, 190)
STOPPED = QColor(245, 235, 170)


def make_icon() -> QPixmap:
    """Draw the checker's icon: a test tube, half full, leaning to the right.

    Returns:
        The picture, ICON_SIZE pixels on a side with a transparent background.
    """
    picture = QPixmap(ICON_SIZE, ICON_SIZE)
    picture.fill(Qt.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.translate(ICON_SIZE / 2, ICON_SIZE / 2)
    painter.rotate(30)
    glass = QPen(QColor(40, 60, 90), 7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(QColor(70, 170, 120)))
    painter.drawPolygon(
        QPolygonF([QPointF(-15, 0), QPointF(15, 0), QPointF(15, 36), QPointF(-15, 36)])
    )
    painter.drawEllipse(QPointF(0, 36), 15, 15)
    painter.setPen(glass)
    painter.setBrush(Qt.NoBrush)
    painter.drawLine(QPointF(-17, -50), QPointF(-17, 36))
    painter.drawLine(QPointF(17, -50), QPointF(17, 36))
    painter.drawArc(-17, 19, 34, 34, 180 * 16, 180 * 16)
    painter.drawLine(QPointF(-25, -52), QPointF(25, -52))
    painter.end()
    return picture


class VideoThread(QThread):
    """Receives the tracker's frames, as the control program's video worker does.

    Attributes:
        frame: Sent with each frame as the tracker sent it.
        failed: Sent with a line of text when the tracker does not answer.
    """

    frame = pyqtSignal(np.ndarray)
    failed = pyqtSignal(str)

    def __init__(self, host: str) -> None:
        super().__init__()
        self._host = host
        self._running = True

    def stop(self) -> None:
        """Ask the thread to stop the stream and end."""
        self._running = False

    def _launch(self) -> None:
        """Start the tracker's script on the Pi. The mock tracker is already running."""
        if sim.enabled():
            return
        stamp = datetime.datetime.now().strftime('%Y_%m_%d_%H_%M_%S')
        script = (
            f'nohup python3 ~/Code/MotionTrack_ZeroMQ_picam2_mwb.py {TRACKER_ARGUMENTS}'
            f' > ~/Code/Logs/rig_checker_camera_output_{stamp}.txt 2>&1 & exit'
        )
        host = f'{PI_USER}@{self._host}'
        command = ['ssh', '-f', '-o', 'BatchMode=yes', host, f"sh -c '{script}'"]
        subprocess.call(command)  # noqa: S603 (no shell on this side; the host is the local config's)
        time.sleep(TRACKER_START_WAIT)

    @staticmethod
    def _ask(request: Any, word: str) -> str | None:
        """Send the tracker a word and return its answer, or None when none comes."""
        request.send_string(word)
        if not request.poll(TRACKER_ANSWER_MS):
            return None
        return str(request.recv_string())

    def run(self) -> None:
        """Start the stream, pass on its frames until stop(), and stop the stream."""
        import msgpack
        import msgpack_numpy
        import zmq

        context = zmq.Context.instance()
        request = context.socket(zmq.REQ)
        frames = context.socket(zmq.SUB)
        for socket in (request, frames):
            socket.setsockopt(zmq.LINGER, 0)
        request.connect(f'tcp://{self._host}:{PORT_REQUEST}')
        frames.connect(f'tcp://{self._host}:{PORT_FRAMES}')
        frames.setsockopt_string(zmq.SUBSCRIBE, '')
        try:
            self._launch()
            if self._ask(request, 'Start') is None:
                self.failed.emit('The tracker did not answer. Is the Pi on?')
                return
            while self._running:
                if not frames.poll(FRAME_POLL_MS):
                    continue
                try:
                    image = msgpack.unpackb(frames.recv(), object_hook=msgpack_numpy.decode)
                except ValueError:
                    continue  # a frame that cannot be decoded is left out, as in the program
                self.frame.emit(image)
            self._ask(request, 'Stop')
        finally:
            request.close()
            frames.close()


class TestThread(QThread):
    """Runs one test, so that the window and the video keep going meanwhile.

    Attributes:
        said: Sent with each line the test has for the person watching.
        done: Sent with the test's Outcome when it has ended.
        stop_asked: Set by the window when the user presses Stop.
    """

    said = pyqtSignal(str)
    done = pyqtSignal(object)

    def __init__(self, test: rig_tests.Test, bus: rig_tests.Bus, rig: rig_tests.Rig) -> None:
        super().__init__()
        self.test = test
        self._bus = bus
        self._rig = rig
        self.stop_asked = False

    def run(self) -> None:
        """Run the test and send its outcome. A fault of the checker itself is an outcome too."""
        try:
            outcome = rig_tests.run_test(
                self.test, self._bus, self._rig, lambda: self.stop_asked, self.said.emit
            )
        except Exception as error:  # the window must hear of any failure
            log.exception('the test %s failed inside the checker', self.test.key)
            text = f'THE CHECKER FAILED: {error!r}'
            outcome = rig_tests.Outcome(False, False, text, {}, [text], [])
        self.done.emit(outcome)


class Checker(QMainWindow):
    """The checker's window.

    Attributes:
        tests: The tests, in the order of the rows.
        progress: The folder with what has been run and confirmed.
        table: The list of tests.
        running: The running test's thread, or None.
        video: The video's thread, or None.
    """

    def __init__(
        self, rig: rig_tests.Rig, progress: rig_progress.Progress, video_host: str, bus: Any = None
    ) -> None:
        """Build the window and fill the list from the progress folder.

        Args:
            rig: The rig's devices.
            progress: The folder with what has been run and confirmed.
            video_host: The tracker's address.
            bus: The bus to use. The default opens the rig's port at the first use, or the
                models in SIL mode.
        """
        super().__init__()
        self.rig = rig
        self.tests = rig_tests.build(rig)
        self.progress = progress
        self.running: TestThread | None = None
        self.video: VideoThread | None = None
        self._video_host = video_host
        self._bus: Any = bus
        self._filling = False
        self._close_when_done = False
        self._review: dict[str, Any] = {}
        self.setWindowTitle(TITLE)
        self.setWindowIcon(QIcon(make_icon()))
        self.resize(*WINDOW_SIZE)
        self._build()
        self._fill()
        self._select_first_open()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._show_review)
        self._timer.start(REVIEW_PERIOD_MS)

    # ---- layout

    def _build(self) -> None:
        """Create the widgets: video and its buttons on the left, the tests on the right."""
        self.video_label = QLabel('Video is off')
        self.video_label.setFixedSize(VIDEO_SIZE, VIDEO_SIZE)
        self.video_label.setAlignment(Qt.AlignCenter)
        self.video_label.setStyleSheet('background-color: black; color: white')
        self.button_video = QPushButton('Start video')
        self.button_video.clicked.connect(self.toggle_video)
        self.button_infrared_on = QPushButton('IR lights on')
        self.button_infrared_on.clicked.connect(
            lambda: self.set_infrared(self.spin_infrared.value())
        )
        self.button_infrared_off = QPushButton('IR lights off')
        self.button_infrared_off.clicked.connect(lambda: self.set_infrared(0))
        self.spin_infrared = QSpinBox()
        self.spin_infrared.setRange(1, BRIGHTNESS_MAX)
        self.spin_infrared.setValue(INFRARED_DEFAULT)
        self.spin_infrared.setToolTip('Brightness of the IR lights, 1 to 255')
        self.check_empty = QCheckBox('The maze is empty: no rat, nothing on the barriers')
        self.check_pumps = QCheckBox('Allow the pump tests (fluid comes out at the wells)')
        self.label_count = QLabel()

        left = QVBoxLayout()
        left.addWidget(self.video_label)
        buttons = QHBoxLayout()
        buttons.addWidget(self.button_video)
        left.addLayout(buttons)
        lights = QHBoxLayout()
        for widget in (self.button_infrared_on, self.spin_infrared, self.button_infrared_off):
            lights.addWidget(widget)
        left.addLayout(lights)
        left.addWidget(self.check_empty)
        left.addWidget(self.check_pumps)
        left.addWidget(self.label_count)
        left.addStretch(1)

        self.table = QTableWidget(len(self.tests), len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        for column, width in WIDTHS.items():
            self.table.setColumnWidth(column, width)
        self.table.horizontalHeader().setSectionResizeMode(RESULT, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._show_selected)
        self.table.itemChanged.connect(self._item_changed)

        self.label_watch = QLabel()
        self.label_watch.setWordWrap(True)
        self.label_watch.setStyleSheet('font-size: 15pt; font-weight: bold')
        self.label_now = QLabel('Ready')
        self.label_now.setStyleSheet('font-size: 13pt')
        self.button_run = QPushButton('Run the selected test')
        self.button_run.setStyleSheet('font-size: 13pt; padding: 8px')
        self.button_run.clicked.connect(self.run_selected)
        self.button_stop = QPushButton('Stop after this stroke')
        self.button_stop.setStyleSheet('font-size: 13pt; padding: 8px')
        self.button_stop.setEnabled(False)
        self.button_stop.clicked.connect(self.stop_test)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)

        run_row = QHBoxLayout()
        run_row.addWidget(self.button_run)
        run_row.addWidget(self.button_stop)
        run_row.addWidget(self.label_now, 1)
        below = QWidget()
        below_layout = QVBoxLayout(below)
        below_layout.addWidget(self.label_watch)
        below_layout.addLayout(run_row)
        below_layout.addWidget(self.details)
        right = QSplitter(Qt.Vertical)
        right.addWidget(self.table)
        right.addWidget(below)
        right.setStretchFactor(0, 3)
        right.setStretchFactor(1, 2)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.addLayout(left)
        layout.addWidget(right, 1)
        self.setCentralWidget(central)

    # ---- the list

    def _fill(self) -> None:
        """Put every test and its stored progress into the list."""
        self._filling = True
        for row, test in enumerate(self.tests):
            minutes, seconds = divmod(test.seconds, 60)
            takes = f'{minutes} min {seconds} s' if minutes else f'{seconds} s'
            for column, text in ((PART, test.part), (TEST, test.title), (TAKES, takes)):
                item = QTableWidgetItem(text)
                item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
                item.setToolTip(test.watch)
                self.table.setItem(row, column, item)
            for column in (RESULT, LOOKED, REVIEW):
                self.table.setItem(row, column, QTableWidgetItem())
            self.table.setItem(row, NOTE, QTableWidgetItem(self.progress.entry(test.key)['note']))
            self._fill_row(row)
        self._filling = False
        self._show_review()
        self._count()

    def _fill_row(self, row: int) -> None:
        """Show a test's latest run and its tick in its row."""
        was_filling, self._filling = self._filling, True
        test = self.tests[row]
        last = self.progress.last_run(test.key)
        result = self._item(row, RESULT)
        result.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
        looked = self._item(row, LOOKED)
        if last is None:
            result.setText('not run yet')
            looked.setFlags(Qt.ItemIsSelectable)  # nothing to confirm yet
            looked.setCheckState(Qt.Unchecked)
        else:
            verdict = (
                'stopped'
                if last['stopped']
                else 'as predicted'
                if last['ok']
                else 'NOT AS PREDICTED'
            )
            color = STOPPED if last['stopped'] else AS_PREDICTED if last['ok'] else NOT_AS_PREDICTED
            result.setText(f'{verdict}: {last["summary"]}')
            result.setToolTip(last['summary'])
            result.setBackground(QBrush(color))
            looked.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            ticked = self.progress.entry(test.key)['looked_right']
            looked.setCheckState(Qt.Checked if ticked else Qt.Unchecked)
        self._filling = was_filling

    def _item(self, row: int, column: int) -> QTableWidgetItem:
        """Return a cell of the list. Every cell is filled when the window is built."""
        item = self.table.item(row, column)
        if item is None:
            raise LookupError(f'the list has no cell at row {row}, column {column}')
        return item

    def _count(self) -> None:
        """Show how many tests are finished: run as predicted and confirmed by the watcher."""
        finished = sum(self._finished(test) for test in self.tests)
        self.label_count.setText(
            f'{finished} of {len(self.tests)} tests ran as predicted and looked right'
        )

    def _finished(self, test: rig_tests.Test) -> bool:
        """Say whether a test's latest run was as predicted and was confirmed."""
        last = self.progress.last_run(test.key)
        return bool(last and last['ok'] and self.progress.entry(test.key)['looked_right'])

    def _select_first_open(self) -> None:
        """Select the first test that is not finished, which is where the work was left."""
        for row, test in enumerate(self.tests):
            if not self._finished(test):
                self.table.selectRow(row)
                return
        self.table.selectRow(0)

    def selected(self) -> rig_tests.Test | None:
        """Return the selected row's test, or None when no row is selected."""
        row = self.table.currentRow()
        return self.tests[row] if 0 <= row < len(self.tests) else None

    def _show_selected(self) -> None:
        """Show what to watch for the selected test, and the details of its latest run."""
        test = self.selected()
        if test is None:
            return
        self.label_watch.setText(f'Watch for: {test.watch}')
        lines = [f'{test.part}: {test.title}', '']
        last = self.progress.last_run(test.key)
        if last is None:
            lines.append('Not run yet.')
        else:
            lines += [f'Last run {last["at"]}: {last["summary"]}', '']
            try:
                with open(os.path.join(self.progress.folder, last['file'])) as file:
                    run = json.load(file)
                lines += [f'PROBLEM: {problem}' for problem in run['problems']]
                lines += ['Measurements:', json.dumps(run['data'], indent=1)]
            except (OSError, ValueError):
                lines.append('(the file of this run could not be read)')
        review = self._review.get(test.key)
        if review:
            lines += ['', f'Checked afterwards ({review.get("at", "")}): {review.get("note", "")}']
        self.details.setPlainText('\n'.join(lines))

    def _item_changed(self, item: QTableWidgetItem) -> None:
        """Store a tick or a note that the user changed."""
        if self._filling:
            return
        test = self.tests[item.row()]
        if item.column() == LOOKED:
            self.progress.set_looked_right(test.key, item.checkState() == Qt.Checked)
            log.info('%s: looked right = %s', test.key, item.checkState() == Qt.Checked)
            self._count()
        elif item.column() == NOTE:
            self.progress.set_note(test.key, item.text())
            log.info('%s: note: %s', test.key, item.text())

    def _show_review(self) -> None:
        """Read the verdicts that were stored afterwards and show them in the last column."""
        review = self.progress.review()
        if review == self._review and self._item(0, REVIEW).text():
            return
        self._review = review
        self._filling = True
        for row, test in enumerate(self.tests):
            item = self._item(row, REVIEW)
            item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            verdict = review.get(test.key)
            if not isinstance(verdict, dict):
                item.setText('-')
                continue
            ok = bool(verdict.get('ok'))
            item.setText(f'{"OK" if ok else "PROBLEM"}: {verdict.get("note", "")}')
            item.setBackground(QBrush(AS_PREDICTED if ok else NOT_AS_PREDICTED))
        self._filling = False
        self._show_selected()

    # ---- the bus

    def bus(self) -> Any:
        """Return the bus, opened at its first use, or None after telling the user why not."""
        if self._bus is not None:
            return self._bus
        if sim.enabled():
            from sim.rig_bus import SimBus

            self._bus = SimBus()
            return self._bus
        users = rig_bus.port_users()
        if users:
            text = 'Another program is using the serial port. Close it first:\n\n' + '\n'.join(
                users
            )
            QMessageBox.warning(self, TITLE, text)
            return None
        try:
            self._bus = rig_bus.SerialBus()
        except Exception as error:  # whatever keeps the port from opening is told to the user
            QMessageBox.warning(self, TITLE, f'The serial port could not be opened:\n\n{error}')
        return self._bus

    def set_infrared(self, value: int) -> None:
        """Set the infra-red lights' brightness.

        Args:
            value: The brightness from 0 (off) to 255.
        """
        if self.running is not None:
            return
        bus = self.bus()
        if bus is None:
            return
        bus.wait_until(bus.now() + rig_tests.SILENCE)
        answer = bus.write(
            rig_tests.LIGHT_ID, rig_tests.INFRARED_REGISTER, [value], rig_tests.ANSWER_TIMEOUT
        )
        log.info('infra-red lights to %s: %s', value, 'answered' if answer.ok else answer.kind)
        if not answer.ok:
            QMessageBox.warning(
                self, TITLE, 'The lights did not answer. Wait a few seconds and try again.'
            )
            return
        self.label_now.setText(f'IR lights set to {value}')

    # ---- running a test

    def _may_run(self, test: rig_tests.Test) -> bool:
        """Say whether a test may start, and tell the user when it may not."""
        if test.moves == rig_tests.PUMPS_RUN and not self.check_pumps.isChecked():
            QMessageBox.information(
                self, TITLE, 'Tick "Allow the pump tests" first. Fluid will come out.'
            )
            return False
        if test.moves != rig_tests.NOTHING_MOVES and not self.check_empty.isChecked():
            QMessageBox.information(self, TITLE, 'Tick "The maze is empty" first.')
            return False
        if not sim.enabled() and rig_bus.port_users():
            QMessageBox.warning(
                self, TITLE, 'Another program is using the serial port. Close it first.'
            )
            return False
        return True

    def run_selected(self) -> None:
        """Start the selected test."""
        test = self.selected()
        if test is None or self.running is not None or not self._may_run(test):
            return
        bus = self.bus()
        if bus is None:
            return
        log.info('%s: started', test.key)
        self.running = TestThread(test, bus, self.rig)
        self.running.said.connect(self._said)
        self.running.done.connect(self._test_done)
        self.button_run.setEnabled(False)
        self.button_infrared_on.setEnabled(False)
        self.button_infrared_off.setEnabled(False)
        self.button_stop.setEnabled(True)
        self.table.setEnabled(False)
        self.label_now.setText(f'Running: {test.title}')
        self.running.start()

    def _said(self, text: str) -> None:
        """Show what the running test is doing now."""
        self.label_now.setText(f'Now: {text}')

    def stop_test(self) -> None:
        """Ask the running test to stop. A stroke that has started still runs to its end."""
        if self.running is not None:
            self.running.stop_asked = True
            self.button_stop.setEnabled(False)
            self.label_now.setText('Stopping: the barriers are being lowered')

    def _test_done(self, outcome: rig_tests.Outcome) -> None:
        """Store a finished test's outcome and show it in its row."""
        thread = self.running
        if thread is None:
            return
        thread.wait()
        self.running = None
        test = thread.test
        self.progress.add_run(test.key, outcome)
        log.info('%s: %s: %s', test.key, 'ok' if outcome.ok else 'NOT OK', outcome.summary)
        row = self.tests.index(test)
        self._fill_row(row)
        self._count()
        self.button_run.setEnabled(True)
        self.button_infrared_on.setEnabled(True)
        self.button_infrared_off.setEnabled(True)
        self.button_stop.setEnabled(False)
        self.table.setEnabled(True)
        self.table.selectRow(row)
        self._show_selected()
        verdict = (
            'stopped' if outcome.stopped else 'as predicted' if outcome.ok else 'NOT AS PREDICTED'
        )
        self.label_now.setText(f'Finished: {test.title}: {verdict}. Did it look right?')
        if self._close_when_done:
            self.close()

    # ---- video

    def toggle_video(self) -> None:
        """Start the tracker's video, or stop it."""
        if self.video is not None:
            self.button_video.setEnabled(False)
            self.video.stop()
            return
        self.video = VideoThread(self._video_host)
        self.video.frame.connect(self._show_frame)
        self.video.failed.connect(lambda text: QMessageBox.warning(self, TITLE, text))
        self.video.finished.connect(self._video_ended)
        self.button_video.setText('Stop video')
        self.video_label.setText('Starting the video')
        self.video.start()

    def _video_ended(self) -> None:
        """Put the video's button and picture back after the stream has ended."""
        self.video = None
        self.button_video.setText('Start video')
        self.button_video.setEnabled(True)
        self.video_label.setPixmap(QPixmap())
        self.video_label.setText('Video is off')

    def _show_frame(self, frame: np.ndarray) -> None:
        """Draw a frame, turned the way the control program shows it."""
        picture = np.ascontiguousarray(np.rot90(frame[:, :, ::-1]))  # BGR to RGB, 90 degrees left
        height, width, channels = picture.shape
        image = QImage(picture.tobytes(), width, height, width * channels, QImage.Format_RGB888)
        self.video_label.setPixmap(
            QPixmap.fromImage(image).scaled(VIDEO_SIZE, VIDEO_SIZE, Qt.KeepAspectRatio)
        )

    # ---- closing

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt's name)
        """Close the window, but only after a running test has lowered its barriers."""
        if self.running is not None:
            self._close_when_done = True
            self.stop_test()
            self.label_now.setText('Closing as soon as the barriers are down')
            event.ignore()
            return
        if self.video is not None:
            self.video.stop()
            self.video.wait(VIDEO_STOP_WAIT_MS)
        if self._bus is not None:
            self._bus.close()
        log.info('closed')
        event.accept()


def install_launcher(settings: str, config: str, folder: str) -> str:
    """Put an icon on the desktop that starts the checker with these settings.

    Args:
        settings: The folder with the parameter files.
        config: The path of local_config.json.
        folder: The progress folder.

    Returns:
        The path of the launcher.
    """
    os.makedirs(folder, exist_ok=True)
    icon = os.path.join(folder, ICON_FILE)
    make_icon().save(icon)
    launcher = os.path.join(os.path.expanduser('~/Desktop'), LAUNCHER)
    command = (
        f'"{sys.executable}" -m mazecontrol.rig_checker --settings "{settings}"'
        f' --config "{config}" --folder "{folder}"'
    )
    lines = [
        '[Desktop Entry]',
        'Type=Application',
        'Version=1.0',
        f'Name={TITLE}',
        'Comment=Bus tests with the maze moving, one at a time, with video',
        f'Icon={icon}',
        'Terminal=false',
        f'Path={CODE_DIR}',
        f'Exec={command}',
        '',
    ]
    with open(launcher, 'w') as file:
        file.write('\n'.join(lines))
    os.chmod(launcher, 0o755)  # noqa: S103 (a desktop launcher must be executable)
    gio = shutil.which('gio')
    if gio:  # the desktop starts a launcher only when it is marked as trusted
        subprocess.call([gio, 'set', launcher, 'metadata::trusted', 'true'])  # noqa: S603 (fixed command)
    return launcher


def main() -> None:
    """Open the window, or install the desktop launcher."""
    parser = argparse.ArgumentParser(description='Run the bus tests while watching the maze.')
    parser.add_argument(
        '--settings', default=CODE_DIR, help='folder with local_config.json and the parameter files'
    )
    parser.add_argument('--folder', default=DEFAULT_FOLDER, help='folder that keeps the progress')
    parser.add_argument(
        '--install-launcher', action='store_true', help='put an icon on the desktop'
    )
    parser.add_argument('--config', help='path of local_config.json, if not in --settings')
    arguments = parser.parse_args()
    settings = os.path.abspath(os.path.expanduser(arguments.settings))
    folder = os.path.abspath(os.path.expanduser(arguments.folder))
    config = os.path.abspath(os.path.expanduser(arguments.config or f'{settings}/{CONFIG_FILE}'))
    app = QApplication(sys.argv)
    if arguments.install_launcher:
        sys.stdout.write(install_launcher(settings, config, folder) + '\n')
        return
    if sim.enabled():
        sim.prepare()
        settings, host = sim.run_dir(), sim.HOST
    else:
        with open(config) as file:
            host = json.load(file)['video_pi_host']
    os.makedirs(folder, exist_ok=True)
    logging.basicConfig(
        filename=os.path.join(folder, LOG_FILE),
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(message)s',
    )
    sys.excepthook = lambda kind, error, trace: log.critical(
        'uncaught', exc_info=(kind, error, trace)
    )
    log.info('opened; settings %s', settings)
    window = Checker(rig_tests.load_rig(settings), rig_progress.Progress(folder), host)
    window.showMaximized()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
