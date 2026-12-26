"""Check the rig checker's window against the simulated rig, with clicks.

    MAZE_CONTROL_SIM=1 python -m sim.rig_checker_check     (from the Ubuntu folder)

The window is shown offscreen. The devices are the models of sim/bus.py in real time, with
the barriers' move times and the tests' holds shortened so the check stays short. Parts:

1. start: every test has a row, nothing has run, the first row is selected and its
   "Looked right" box cannot be ticked yet.
2. guards: a barrier test is refused until "The maze is empty" is ticked, and a pump test
   until the pump tests are allowed. Nothing is sent meanwhile.
3. run: the health test and a stroke test run from the Run button, their rows show the
   result, and the barrier's model made one up and one down stroke.
4. confirm: a tick, a note and a verdict stored afterwards appear in the row and the count.
5. lights and video: the two IR buttons write the brightness and 0, and the video button shows
   frames of the mock tracker and stops.
6. stop: Stop during a barrier change ends the test with every barrier lowered.
7. memory: a second window on the same folder shows the same results and selects the
   first test that is not finished.
8. close: closing during a test waits for the barriers, then closes.
9. launcher: the desktop file names the interpreter, the settings and the folder.

Refuses to run without MAZE_CONTROL_SIM=1.
"""

import dataclasses
import os
import sys
import tempfile
import time
from typing import Any

import sim

if not sim.enabled():
    sys.exit('rig_checker_check: set MAZE_CONTROL_SIM=1 (this check must never reach the rig)')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from mazecontrol import rig_checker, rig_progress, rig_tests  # noqa: E402
from PyQt5.QtCore import Qt, QTimer  # noqa: E402 (Qt is loaded after the simulation guard)
from PyQt5.QtTest import QTest  # noqa: E402
from PyQt5.QtWidgets import QApplication, QMessageBox  # noqa: E402

from sim import bus  # noqa: E402

MOVE_MS = 60  # the shortened calibrated move time of every barrier
HOLD = 0.15  # the shortened hold
WAIT = 60.0  # the longest a test of this check may take, in seconds


def pump(seconds: float) -> None:
    """Let the GUI thread handle its events for a time in seconds."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        QApplication.processEvents()
        time.sleep(0.01)


class Messages:
    """Closes message boxes from a timer and keeps what they said."""

    def __init__(self) -> None:
        self.seen: list[str] = []
        self._timer = QTimer()
        self._timer.timeout.connect(self._look)
        self._timer.start(50)

    def _look(self) -> None:
        box = QApplication.activeModalWidget()
        if isinstance(box, QMessageBox):
            self.seen.append(box.text())
            box.accept()


def row_of(window: Any, key: str) -> int:
    """Return the row of the test with a key."""
    return [test.key for test in window.tests].index(key)


def run_row(window: Any, key: str) -> None:
    """Select a test's row, click Run and wait until the test has ended."""
    window.table.selectRow(row_of(window, key))
    QTest.mouseClick(window.button_run, Qt.LeftButton)
    deadline = time.time() + WAIT
    pump(0.05)
    while window.running is not None:
        assert time.time() < deadline, f'{key} did not end'
        pump(0.05)


def strokes(window: Any, barrier: rig_tests.Barrier) -> list[int]:
    """Return the commands of the strokes a barrier's model has run."""
    node = window.bus().nodes.get(barrier.device)
    return [stroke[0] for stroke in node.device.strokes] if node else []


def text(window: Any, key: str, column: int) -> str:
    """Return the text of one cell of a test's row."""
    return str(window.table.item(row_of(window, key), column).text())


def check_start(window: Any) -> None:
    """Part 1: the list as a new folder shows it."""
    assert window.table.rowCount() == len(window.tests) == 30
    assert window.table.currentRow() == 0
    assert text(window, 'health', rig_checker.RESULT) == 'not run yet'
    looked = window.table.item(0, rig_checker.LOOKED)
    assert not looked.flags() & Qt.ItemIsUserCheckable
    assert window.label_count.text().startswith('0 of 30')
    assert 'Nothing moves' in window.label_watch.text()
    print('start: 30 rows, none run, the first selected')


def check_guards(window: Any, messages: Messages, first: rig_tests.Barrier) -> None:
    """Part 2: tests that move something are refused until their box is ticked."""
    stroke, pump_key = f'stroke_{first.name}', f'pump_{window.rig.pumps[0].name}'
    run_row(window, stroke)
    assert 'maze is empty' in messages.seen[-1], messages.seen
    window.check_empty.setChecked(True)
    run_row(window, pump_key)
    assert 'Allow the pump tests' in messages.seen[-1], messages.seen
    assert window._bus is None  # nothing was sent, the bus was not even opened
    assert text(window, stroke, rig_checker.RESULT) == 'not run yet'
    print('guards: a barrier test and a pump test were refused until their boxes were ticked')


def check_run(window: Any, first: rig_tests.Barrier) -> None:
    """Part 3: two tests run from the button and fill their rows."""
    stroke = f'stroke_{first.name}'
    run_row(window, 'health')
    assert text(window, 'health', rig_checker.RESULT).startswith('as predicted: 21 of 21'), text(
        window, 'health', rig_checker.RESULT
    )
    run_row(window, stroke)
    assert text(window, stroke, rig_checker.RESULT).startswith('as predicted'), text(
        window, stroke, rig_checker.RESULT
    )
    assert strokes(window, first) == [bus.UP, bus.DOWN]
    assert 'Measurements' in window.details.toPlainText()
    assert 'Did it look right' in window.label_now.text()
    assert window.button_run.isEnabled() and not window.button_stop.isEnabled()
    print('run: the health test and a stroke test ran from the button, as predicted')


def check_confirm(window: Any, folder: str) -> None:
    """Part 4: the tick, the note and the verdict stored afterwards."""
    row = row_of(window, 'health')
    looked = window.table.item(row, rig_checker.LOOKED)
    assert looked.flags() & Qt.ItemIsUserCheckable
    looked.setCheckState(Qt.Checked)
    window.table.item(row, rig_checker.NOTE).setText('lights stayed on')
    assert window.label_count.text().startswith('1 of 30'), window.label_count.text()
    rig_progress.Progress(folder).set_review('health', True, 'answer times normal')
    pump(rig_checker.REVIEW_PERIOD_MS / 1000 + 0.5)
    assert text(window, 'health', rig_checker.REVIEW) == 'OK: answer times normal'
    stored = rig_progress.Progress(folder).entry('health')
    assert stored['looked_right'] and stored['note'] == 'lights stayed on'
    print('confirm: the tick, the note and the later verdict are stored and shown')


def check_lights_and_video(window: Any) -> None:
    """Part 5: the IR lights' button and the video's button."""
    lights = window.bus()._node(rig_tests.LIGHT_ID).device
    window.spin_infrared.setValue(200)
    QTest.mouseClick(window.button_infrared_on, Qt.LeftButton)
    assert lights.registers[rig_tests.INFRARED_REGISTER] == 200
    QTest.mouseClick(window.button_infrared_off, Qt.LeftButton)
    assert lights.registers[rig_tests.INFRARED_REGISTER] == 0
    QTest.mouseClick(window.button_infrared_on, Qt.LeftButton)
    assert lights.registers[rig_tests.INFRARED_REGISTER] == 200

    QTest.mouseClick(window.button_video, Qt.LeftButton)
    deadline = time.time() + 20
    while window.video_label.pixmap() is None or window.video_label.pixmap().isNull():
        assert time.time() < deadline, 'no frame arrived'
        pump(0.1)
    QTest.mouseClick(window.button_video, Qt.LeftButton)
    while window.video is not None:
        assert time.time() < deadline + 20, 'the video did not stop'
        pump(0.1)
    assert window.button_video.text() == 'Start video'
    print('lights and video: the IR lights were set to 200, 0 and 200; frames arrived and stopped')


def check_stop(window: Any) -> None:
    """Part 6: Stop during a barrier change."""
    window.table.selectRow(row_of(window, 'change_all'))
    QTest.mouseClick(window.button_run, Qt.LeftButton)
    pump(0.6)
    assert window.running is not None and window.button_stop.isEnabled()
    QTest.mouseClick(window.button_stop, Qt.LeftButton)
    deadline = time.time() + WAIT
    while window.running is not None:
        assert time.time() < deadline, 'the stopped test did not end'
        pump(0.05)
    assert text(window, 'change_all', rig_checker.RESULT).startswith('stopped')
    moved = [barrier for barrier in window.rig.barriers[1:] if strokes(window, barrier)]
    assert moved and len(moved) < len(window.rig.barriers) - 1, len(moved)
    assert all(strokes(window, barrier)[-1] == bus.DOWN for barrier in moved)
    print(f'stop: the change of 16 barriers stopped after {len(moved) + 1}, all lowered again')


def check_memory(window: Any, folder: str, first: rig_tests.Barrier) -> Any:
    """Part 7: a second window on the same folder."""
    again = rig_checker.Checker(window.rig, rig_progress.Progress(folder), sim.HOST)
    again.show()
    pump(0.3)
    for key in ('health', f'stroke_{first.name}', 'change_all'):
        assert text(again, key, rig_checker.RESULT) == text(window, key, rig_checker.RESULT)
    looked: Any = again.table.item(0, rig_checker.LOOKED)
    assert looked.checkState() == Qt.Checked
    assert text(again, 'health', rig_checker.NOTE) == 'lights stayed on'
    assert again.table.currentRow() == row_of(again, 'lights')  # the first that is not finished
    assert again.label_count.text().startswith('1 of 30')
    print('memory: a second window shows the stored results and selects the first open test')
    return again


def check_close(window: Any, first: rig_tests.Barrier) -> None:
    """Part 8: closing during a test."""
    window.check_empty.setChecked(True)
    before = len(strokes(window, first))
    window.table.selectRow(row_of(window, f'stroke_{first.name}'))
    QTest.mouseClick(window.button_run, Qt.LeftButton)
    pump(0.3)
    assert window.running is not None
    window.close()
    assert window.isVisible()  # still open: the barrier is moving
    deadline = time.time() + WAIT
    while window.isVisible():
        assert time.time() < deadline, 'the window did not close'
        pump(0.05)
    made = strokes(window, first)[before:]
    assert made and made[-1] == bus.DOWN, made
    print('close: the window waited for the barrier to come down, then closed')


def check_launcher() -> None:
    """Part 9: the desktop launcher, written into a scratch home folder."""
    home = tempfile.mkdtemp()
    os.makedirs(os.path.join(home, 'Desktop'))
    real_home, os.environ['HOME'] = os.environ['HOME'], home
    try:
        path = rig_checker.install_launcher(
            '/settings folder', '/config folder/local_config.json', os.path.join(home, 'progress')
        )
    finally:
        os.environ['HOME'] = real_home
    with open(path) as file:
        content = file.read()
    assert path == os.path.join(home, 'Desktop', rig_checker.LAUNCHER)
    command = f'Exec="{sys.executable}" -m mazecontrol.rig_checker --settings "/settings folder"'
    assert command + ' --config "/config folder/local_config.json" --folder' in content
    assert os.access(path, os.X_OK)
    assert os.path.getsize(os.path.join(home, 'progress', rig_checker.ICON_FILE)) > 0
    print('launcher: the desktop file names the interpreter, the settings and the folder')


def main() -> None:
    """Run every part in one program, in the order of the module's description."""
    sim.prepare()
    app = QApplication(sys.argv)
    rig_tests.HOLD = HOLD
    rig = rig_tests.load_rig(sim.run_dir())
    barriers = [dataclasses.replace(b, up_ms=MOVE_MS, down_ms=MOVE_MS) for b in rig.barriers]
    rig = rig_tests.Rig(barriers, rig.pumps)
    first = rig.barriers[0]
    folder = tempfile.mkdtemp()
    window = rig_checker.Checker(rig, rig_progress.Progress(folder), sim.HOST)
    window.show()
    pump(0.3)
    messages = Messages()

    check_start(window)
    check_guards(window, messages, first)
    check_run(window, first)
    check_confirm(window, folder)
    check_lights_and_video(window)
    check_stop(window)
    again = check_memory(window, folder, first)
    check_close(again, first)
    check_launcher()
    window.close()
    app.quit()
    print('rig checker check passed')


if __name__ == '__main__':
    main()
