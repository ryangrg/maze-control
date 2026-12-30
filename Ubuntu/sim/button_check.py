"""Scripted operator test: click the real buttons of the program's window (T44).

    MAZE_CONTROL_SIM=1 MAZE_CONTROL_SIM_PROGRAM=main_2s2c_v2 python -m sim.button_check

The window is shown offscreen and every action goes through Qt's test functions, as mouse
clicks and key presses on the widgets an experimenter uses. Dialogs are answered by a
timer, also with clicks. After each action the check looks at the recorded device
commands (sim/record.py), the scratch database and the widgets.

Parts, in the order they run:

- start: the two parameter tables show what the parameter files hold, and the pump
  buttons send the row the program starts with. Both tabs are clicked.
- dialog: one subject is added for each item of the Add dialog's boxes, so every item of
  every box is chosen once and compared with the database.
- subject: the Add dialog refuses an empty name, Cancel adds nothing, and OK adds a row
  with the values chosen in the dialog's boxes. The session type and the delay are typed
  into the subjects table with the keyboard, as on the rig. Add To Session fills the
  session tab.
- manual: every barrier button up and down with the stroke times of the table, All
  Barriers UP and DOWN, the room, dim and infrared lights with typed brightness values,
  the four cue buttons, the display buttons, the sound button for silence and for noise,
  and the video stream opened with typed settings and closed.
- parameters: each of the six reward volumes, typed or chosen with the arrow keys, shows
  its row of the pump file and every pump button sends that row. A cell of each table is
  changed with the keyboard and the next command carries the new value.
- vector: a row of the action vector table is clicked and Test Action Vector is pressed.
- session: Start Session, trials with the subject moved to each waited-for zone, Pause
  Session (nothing advances while the dialog is open), resume, a reward with the steps of
  the subject's reward volume, and End Session before the session is complete.
- virtual: Run Virtual (main_2s2c_v2 only) is refused while the video is on, does nothing
  when its dialog is cancelled, and asks for a restart when accepted. The restart is
  replaced by a recorder. The virtual run folder, the environment of the new run and a
  program started again with it are then checked directly.
- close: the window is closed with one changed cell in each table, and the two parameter
  files hold exactly that change. The files are then put back as they were.

Faults of the program are checked as they are today, each with the number of its item in
Docs/refactor_todo.md, so the check fails and is updated when one is fixed.

main_2s2c_v2 checks typed values against mazecontrol/values.py and shows an 'Invalid
value' message for one that is not valid. For that program the check types such values
into every field and table and expects the message, with nothing sent. The frozen
main_ryan has no such checks, and there the check keeps to what that program does.

At the end the check fails if it never clicked a button of the window, or never worked one
of its text fields, boxes, tables or tabs. Refuses to run without MAZE_CONTROL_SIM=1.
"""

import copy
import json
import os
import sqlite3
import sys
import time
from collections.abc import Callable
from functools import partial
from typing import Any

import sim

if not sim.enabled():
    sys.exit('Set MAZE_CONTROL_SIM=1; this check must not run against the real rig.')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from sim import record
from sim.bus import ACTUATOR_IDS
from sim.tracker import subject

program: Any = sim.load_program()
from PyQt5 import sip  # noqa: E402 (Qt is loaded after the simulation guard and the program)
from PyQt5.QtCore import Qt, QTimer  # noqa: E402
from PyQt5.QtTest import QTest  # noqa: E402
from PyQt5.QtWidgets import (  # noqa: E402
    QAbstractButton,
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableView,
    QTabWidget,
    QWidget,
)

SUBJECT = ['BTN001', 'M', 'Landmark Guided Task', 'N/SE', 'Fixed LGT', '100']
SESSION_TYPE = 'Fixed Cue 1'
SESSION_TYPE_COLUMN = 6
DELAY_COLUMN = 10
DIALOG_PERIOD_MS = 50
DIALOG_SETTLE = 0.2  # seconds a dialog is left alone after it appears
PAUSE_HOLD = 3.0  # seconds the pause dialog stays open
ACTION_VECTORS_BEFORE_PAUSE = 4
ACTION_VECTORS_AFTER_PAUSE = 6
TIME_BUDGET = 180.0
# as in sim/session_check.py
START_ARM_OF_END_ZONE = {9: 10, 3: 7, 13: 12, 19: 15}
ARMS_NEXT_TO_REWARD_ZONE = {5: (12, 7), 21: (15, 12), 17: (10, 15), 1: (7, 10)}
BARRIERS = 16
PUMPS = 4
CUES = 4
VOLUMES = ['50', '100', '150', '200', '250', '300']  # the reward volume box, in file order
ACTUATOR_FILE = 'actuator_parameters.json'
PUMP_FILE = 'syringe_pump_parameters_list_30ml.json'
REWARD_SEARCH_LIMIT = 24  # action vectors a session may take to reach its first reward
NOISE_SECONDS = 10  # how long main_ryan's Play Sound holds the window when the field says 1
TIMED_NOISE_SECONDS = 2  # the time typed for the new program's Play Sound

# Faults of the program, checked as they are today (Docs/refactor_todo.md).
START_VOLUME = '100'
# T69: switching the E or the W cue off labels its button 'S CUE OFF' (fixed in main_2s2c_v2).
CUE_LETTERS = 'NESW'
# T70: the Add dialog lists the session type 'None' and refuses it.
REFUSED_SESSION_TYPE_TODAY = 'None'

# main_2s2c_v2 checks typed values (mazecontrol/values.py); main_ryan is frozen without
CHECKED = hasattr(program, 'values')
# T68: the row of pump values in use at start-up and after a 100 ul subject is added. The new
# program has the row of the box (100 ul), main_ryan the row of 150 ul
START_ROW = 1 if CHECKED else 2
DELAY_NOTE = 'not read from the subject' if CHECKED else 'typed, T67'
CUE_OFF_LETTER = CUE_LETTERS if CHECKED else 'NSSS'
REFUSAL = 'Invalid value'

clicked: set[int] = set()  # id() of every button the check has clicked
used: set[int] = set()  # id() of every text field, box, table and tab bar it has worked


class Files:
    """The two parameter files of the scratch folder, as they were when the check started."""

    def __init__(self) -> None:
        self.text = {}
        for name in (ACTUATOR_FILE, PUMP_FILE):
            with open(name) as f:
                self.text[name] = f.read()
        self.actuators: list[list[Any]] = json.loads(self.text[ACTUATOR_FILE])
        self.pumps: list[list[list[Any]]] = json.loads(self.text[PUMP_FILE])

    def restore(self) -> None:
        """Write both files back, character for character."""
        for name, text in self.text.items():
            with open(name, 'w') as f:
                f.write(text)


def pump(seconds: float) -> None:
    """Let the GUI thread handle its events for a while.

    Args:
        seconds: How long to go on, in seconds of real time.
    """
    deadline = time.time() + seconds
    while time.time() < deadline:
        QApplication.processEvents()
        time.sleep(0.01)


def bring_to_front(target: QWidget) -> None:
    """Bring the tab that holds a widget to the front.

    Args:
        target: Any widget of the window.
    """
    widget: QWidget | None = target
    while widget is not None:
        parent = widget.parentWidget()
        tabs = parent.parentWidget() if parent is not None else None
        if isinstance(tabs, QTabWidget):
            tabs.setCurrentWidget(widget)
        widget = parent
    QApplication.processEvents()


def type_into(field: QLineEdit, text: str) -> None:
    """Replace the text of a field with the keyboard.

    Args:
        field: The text field.
        text: The new text. An empty text empties the field.
    """
    bring_to_front(field)
    assert field.isVisible() and field.isEnabled(), 'a text field cannot be typed into'
    QTest.mouseClick(field, Qt.LeftButton)
    QTest.keyClick(field, Qt.Key_A, Qt.ControlModifier)
    if text:
        QTest.keyClicks(field, text)
    else:
        QTest.keyClick(field, Qt.Key_Delete)
    QApplication.processEvents()
    assert field.text() == text, (field.text(), text)
    used.add(id(field))


def cell_point(view: QTableView, row: int, column: int) -> Any:
    """Scroll a cell of a table into view and return its middle.

    Args:
        view: The table.
        row: The cell's row.
        column: The cell's column.

    Returns:
        The middle of the cell, in the coordinates of the table's viewport.
    """
    bring_to_front(view)
    index = view.model().index(row, column)
    view.scrollTo(index)
    QApplication.processEvents()
    used.add(id(view))
    return view.visualRect(index).center()


def type_into_cell(view: QTableView, row: int, column: int, text: str) -> None:
    """Change a cell of a table as an operator does: double-click, type, Return.

    Args:
        view: The table.
        row: The cell's row.
        column: The cell's column.
        text: What to type in place of the cell's value.
    """
    point = cell_point(view, row, column)
    QTest.mouseClick(view.viewport(), Qt.LeftButton, Qt.NoModifier, point)
    QTest.mouseDClick(view.viewport(), Qt.LeftButton, Qt.NoModifier, point)
    QApplication.processEvents()
    editors = [w for w in view.viewport().children() if isinstance(w, QWidget) and w.isVisible()]
    assert len(editors) == 1, f'{len(editors)} editors opened for cell ({row}, {column})'
    QTest.keyClick(editors[0], Qt.Key_A, Qt.ControlModifier)
    QTest.keyClicks(editors[0], text)
    QTest.keyClick(editors[0], Qt.Key_Return)
    QApplication.processEvents()


def shown(view: QTableView, rows_shown: int, columns: int) -> list[list[Any]]:
    """Read the values a table shows.

    Args:
        view: The table.
        rows_shown: How many rows to read.
        columns: How many columns to read.

    Returns:
        One list for each row.
    """
    model = view.model()
    return [[model.index(r, c).data() for c in range(columns)] for r in range(rows_shown)]


def actuator_table(window: Any) -> QTableView:
    """Find the table of barrier stroke times, which the window keeps no name for.

    Args:
        window: The program's main window.

    Returns:
        The table.
    """
    kept = {id(window.syringe_pump_table), id(window.subjects_table)}
    kept |= {id(window.session_subject_table), id(window.action_vec_table)}
    found = [t for t in window.findChildren(QTableView) if id(t) not in kept]
    assert len(found) == 1, len(found)
    return found[0]


def pump_buttons(window: Any) -> list[QPushButton]:
    """Find the four pump buttons, which the window keeps no names for.

    Args:
        window: The program's main window.

    Returns:
        The buttons, in the order Qt lists them (not the order of the pumps).
    """
    buttons = [
        b
        for b in window.findChildren(QPushButton)
        if 'background-color: Lightgreen' in b.styleSheet()
    ]
    assert len(buttons) == PUMPS, len(buttons)
    return buttons


def click_pumps(window: Any) -> dict[int, list[int]]:
    """Click the four pump buttons.

    Args:
        window: The program's main window.

    Returns:
        For each pump, the first four values it was sent: forward steps, backward steps,
        speed and acceleration.
    """
    sent_to = {}
    for button in pump_buttons(window):
        mark = len(record.events)
        click(button)
        sent = commands_from(mark, 'pump')
        assert len(sent) == 1 and sent[0]['register'] == 0, sent
        sent_to[int(sent[0]['device'][len('pump[') : -1])] = sent[0]['values'][:4]
    assert set(sent_to) == set(range(PUMPS)), sent_to  # each button has a pump of its own
    return sent_to


def choose_volume(window: Any, volume: str, typed: bool) -> None:
    """Set the reward volume box.

    Args:
        window: The program's main window.
        volume: One of the box's entries.
        typed: True to type the volume into the box, False to reach it with the arrow keys.
    """
    field = window.line_edit_reward_volume
    box = field.parentWidget()
    assert isinstance(box, QComboBox)
    if typed:
        type_into(field, volume)
        return
    bring_to_front(box)
    target = box.findText(volume)
    assert target >= 0, volume
    for _ in range(3 * box.count()):
        if box.currentIndex() == target and field.text() == volume:
            break
        at = box.currentIndex()
        # at the target with another text typed over it: step away, the next round comes back
        down = at < target or (at == target and target < box.count() - 1)
        QTest.keyClick(box, Qt.Key_Down if down else Qt.Key_Up)
        QApplication.processEvents()
    assert field.text() == volume, (field.text(), volume)
    used.add(id(box))


def click(button: QAbstractButton) -> None:
    """Click a button with the mouse, after bringing its tab to the front.

    Args:
        button: The button. It must be enabled and, once its tab is in front, visible.
    """
    bring_to_front(button)
    assert button.isVisible(), f'the button {button.text()!r} is not visible'
    assert button.isEnabled(), f'the button {button.text()!r} is not enabled'
    clicked.add(id(button))
    QTest.mouseClick(button, Qt.LeftButton)
    QApplication.processEvents()
    sim.settle()


def button_named(parent: QWidget, text: str) -> QPushButton:
    """Find the one push button with a given text.

    Args:
        parent: The widget to search in.
        text: The button's text.

    Returns:
        The button.
    """
    found = [b for b in parent.findChildren(QPushButton) if b.text() == text]
    assert len(found) == 1, f'{len(found)} buttons named {text!r}'
    return found[0]


def commands(device: str, since: int) -> list[dict[str, Any]]:
    """List the commands recorded for one device after a point in the record.

    Args:
        device: The device's name in the record, such as 'actuator[0]' or 'lights'.
        since: The length of record.events at that point.

    Returns:
        The matching events, oldest first.
    """
    sim.settle()
    return [e for e in record.events[since:] if e['device'] == device]


def rows(query: str, *values: object) -> list[tuple[Any, ...]]:
    """Run a query on the scratch database through a connection of its own.

    Args:
        query: The SQL text.
        *values: The query's parameters.

    Returns:
        All rows.
    """
    connection = sqlite3.connect(sim.db_path())
    try:
        return connection.execute(query, values).fetchall()
    finally:
        connection.close()


def key(dialog: Any) -> int:
    """Name a dialog by the address of its Qt object.

    A message box that the program opens with one call has no lasting Python object: Qt
    hands out a new one each time it is asked for, so Python's id() changes from one look
    to the next.

    Args:
        dialog: The dialog.

    Returns:
        The address, which stays the same while the dialog exists.
    """
    address: Any = sip.unwrapinstance(dialog)  # type: ignore[func-returns-value]
    return int(address)


class Dialogs:
    """Answers modal dialogs from a timer, with clicks, and keeps what they showed."""

    def __init__(self) -> None:
        self.seen: list[tuple[str, str]] = []
        self.handlers: dict[str, Callable[[Any], None]] = {}
        self._known: dict[int, float] = {}  # key of each open dialog -> when it was first seen
        self._acting: set[int] = set()
        self._timer = QTimer()
        self._timer.timeout.connect(self._look)
        self._timer.start(DIALOG_PERIOD_MS)

    def _look(self) -> None:
        # a closed dialog is forgotten: the next one may get the same address
        open_now = {
            key(w)
            for w in QApplication.topLevelWidgets()
            if isinstance(w, QDialog) and w.isVisible()
        }
        self._known = {name: when for name, when in self._known.items() if name in open_now}
        dialog = QApplication.activeModalWidget()
        if not isinstance(dialog, QDialog):
            # the pause dialog is shown before it is run, and Qt then does not list it as modal
            shown = [
                w
                for w in QApplication.topLevelWidgets()
                if isinstance(w, QDialog) and w.isVisible()
            ]
            if not shown:
                return
            dialog = shown[-1]
        title = dialog.windowTitle()
        if key(dialog) not in self._known:
            self._known[key(dialog)] = time.time()
            text = dialog.text() if isinstance(dialog, QMessageBox) else ''
            self.seen.append((title, text))
        if time.time() - self._known[key(dialog)] < DIALOG_SETTLE or not dialog.isVisible():
            return
        handler = self.handlers.get(title)
        if handler is not None:
            handler(dialog)
        elif isinstance(dialog, QMessageBox):
            self.press(dialog, dialog.button(QMessageBox.Ok))

    def press(
        self, dialog: Any, button: QAbstractButton, before: Callable[[], None] | None = None
    ) -> None:
        """Click a button of a dialog, once the timer's own call has returned.

        A click can open another dialog, which waits inside the click. Qt does not run a
        timer again while its own call is still waiting, so the click is made from a
        separate single-shot timer and this timer stays free to answer the new dialog.

        Args:
            dialog: The dialog the button belongs to. A dialog with a click still under
                way is left alone.
            button: The button to click.
            before: Something to do just before the click, such as filling the fields.
        """
        if key(dialog) in self._acting:
            return
        self._acting.add(key(dialog))

        def run() -> None:
            try:
                if before is not None:
                    before()
                QTest.mouseClick(button, Qt.LeftButton)
            finally:
                self._acting.discard(key(dialog))

        QTimer.singleShot(0, run)

    def titles(self, since: int = 0) -> list[str]:
        """List the titles of the dialogs seen after a point.

        Args:
            since: The length of `seen` at that point.

        Returns:
            The titles, oldest first.
        """
        return [title for title, _text in self.seen[since:]]


def refused(dialogs: Dialogs, action: Callable[[], None]) -> bool:
    """Do something and say whether the program answered with an 'Invalid value' message.

    Args:
        dialogs: The dialog answerer.
        action: What to do, such as a click or a typed table cell.

    Returns:
        True when the message was shown, and answered, within a second of the action.
    """
    since = len(dialogs.seen)
    action()
    deadline = time.time() + 1
    while time.time() < deadline and REFUSAL not in dialogs.titles(since):
        pump(0.05)
    pump(DIALOG_SETTLE + 0.3)  # let the answerer close the message
    return REFUSAL in dialogs.titles(since)


def add_one(window: Any, dialogs: Dialogs, name: str, item: int) -> None:
    """Add one subject through the dialog, with one item chosen in each of its boxes.

    Args:
        window: The program's main window.
        dialogs: The dialog answerer.
        name: The subject's name.
        item: Which item to choose in each box. A box with fewer items wraps around.
    """
    picked: list[str] = []
    seen = len(dialogs.seen)

    def enter() -> None:
        dialog: Any = QApplication.activeModalWidget()
        if dialog.name_field.text():
            return
        QTest.keyClicks(dialog.name_field, name)
        for box in dialog.findChildren(QComboBox):
            box.setCurrentIndex(item % box.count())
            picked.append(box.currentText())

    def fill(dialog: Any) -> None:
        if 'Error!' in dialogs.titles(seen):
            dialogs.press(dialog, dialog.button_box.button(QDialogButtonBox.Cancel))
        else:
            dialogs.press(dialog, dialog.button_box.button(QDialogButtonBox.Ok), before=enter)

    dialogs.handlers['Add Subject'] = fill
    click(button_named(window, 'Add'))
    stored = rows(
        'SELECT sex, behavior, cue_goal_orientation, session_type, reward_volume '
        'FROM subjects WHERE name = ?',
        name,
    )
    if picked[3] == REFUSED_SESSION_TYPE_TODAY:  # T70
        assert 'Error!' in dialogs.titles(seen) and stored == [], (picked, stored)
    else:
        assert 'Error!' not in dialogs.titles(seen), dialogs.seen[seen:]
        assert stored == [(*picked[:4], int(picked[4]))], (picked, stored)


def check_dialog(window: Any, dialogs: Dialogs) -> None:
    """Choose every item of every box of the Add dialog once.

    Args:
        window: The program's main window.
        dialogs: The dialog answerer.
    """
    most = len(VOLUMES)  # the longest of the dialog's lists
    for item in range(most):
        add_one(window, dialogs, f'ITEM{item}', item)
    print(
        f'passed  dialog: {most} subjects, every item of the 5 boxes chosen once; the session '
        f'type {REFUSED_SESSION_TYPE_TODAY!r} is listed and refused (T70)'
    )


def check_start(window: Any, files: Files) -> None:
    """Compare the tables with the parameter files, before anything is touched.

    Args:
        window: The program's main window.
        files: The parameter files as they were when the check started.
    """
    assert shown(actuator_table(window), BARRIERS, 3) == files.actuators
    assert window.actuator_parameters == files.actuators
    assert window.syringe_pump_parameters_list == files.pumps
    assert len(files.pumps) == len(VOLUMES) and all(len(row) == PUMPS for row in files.pumps)
    # T68: main_ryan starts with the box at 100 ul and the row of 150 ul in use
    assert window.line_edit_reward_volume.text() == START_VOLUME
    assert window.syringe_pump_parameters is window.syringe_pump_parameters_list[START_ROW]
    row = files.pumps[START_ROW]
    assert shown(window.syringe_pump_table, PUMPS, 5) == row
    sent = click_pumps(window)
    assert sent == {i: row[i][1:5] for i in range(PUMPS)}, sent
    print(
        f'passed  start: tables match the parameter files; with the box at {START_VOLUME} ul '
        f'the pumps get the {VOLUMES[START_ROW]} ul row ({sent[0][0]} steps; T68)'
    )

    for tabs in window.findChildren(QTabWidget):
        bar = tabs.tabBar()
        for index in (*range(tabs.count() - 1, -1, -1), 0):
            QTest.mouseClick(bar, Qt.LeftButton, Qt.NoModifier, bar.tabRect(index).center())
            QApplication.processEvents()
            assert tabs.currentIndex() == index, (tabs.tabText(index), tabs.currentIndex())
        used.add(id(tabs))
    print('passed  start: every tab reached with a click')


def type_delay(window: Any, table: QTableView, row: int, subject_id: int) -> None:
    """Show that main_ryan's Add To Session leaves the delay empty, then type a delay of 0.

    Args:
        window: The program's main window.
        table: The subjects table.
        row: The subject's row in the table.
        subject_id: The subject's id in the database.
    """
    table.setCurrentIndex(table.model().index(row, 1))
    click(button_named(window, 'Add To Session'))
    assert window.label_delay_data.text() == '', window.label_delay_data.text()
    type_into_cell(table, row, DELAY_COLUMN, '0')
    assert rows('SELECT delay FROM subjects WHERE subject_id = ?', subject_id) == [(0,)]


def add_to_session(window: Any, table: QTableView, row: int, subject_id: int) -> None:
    """Put the subject into a session with Add To Session, and check the delay.

    main_ryan needs the delay typed first. The new program hides the column and reads
    nothing from it.

    Args:
        window: The program's main window.
        table: The subjects table.
        row: The subject's row in the table.
        subject_id: The subject's id in the database.
    """
    assert table.isColumnHidden(DELAY_COLUMN) == CHECKED
    if not CHECKED:
        type_delay(window, table, row, subject_id)
    table.setCurrentIndex(table.model().index(row, 1))
    if CHECKED:  # a wrong row with the box still at the subject's volume (T68)
        window.syringe_pump_parameters = window.syringe_pump_parameters_list[2]
        assert window.line_edit_reward_volume.text() == SUBJECT[5]
    click(button_named(window, 'Add To Session'))
    assert window.label_delay_data.text() == '0', window.label_delay_data.text()
    if CHECKED:  # the database column is left as the dialog made it, with no value
        assert rows('SELECT delay FROM subjects WHERE subject_id = ?', subject_id) == [(None,)]


def check_subject(window: Any, dialogs: Dialogs) -> None:
    """Add a subject through the dialog and put it into a session.

    Args:
        window: The program's main window.
        dialogs: The dialog answerer.
    """
    add = button_named(window, 'Add')
    state = {'step': 'empty name'}

    def enter() -> None:
        dialog: Any = QApplication.activeModalWidget()
        if dialog.name_field.text():
            return  # filled by an earlier click that has not closed the dialog yet
        QTest.keyClicks(dialog.name_field, SUBJECT[0])
        boxes = dialog.findChildren(QComboBox)
        assert len(boxes) == len(SUBJECT) - 1, len(boxes)
        for box, value in zip(boxes, SUBJECT[1:], strict=True):
            index = box.findText(value)
            assert index >= 0, value
            box.setCurrentIndex(index)

    def fill(dialog: Any) -> None:
        ok = dialog.button_box.button(QDialogButtonBox.Ok)
        if state['step'] == 'empty name' and 'Error!' in dialogs.titles(seen):
            state['step'] = 'cancel'  # the empty name was refused: leave the dialog
        if state['step'] == 'empty name':
            dialogs.press(dialog, ok)
        elif state['step'] == 'cancel':
            dialogs.press(dialog, dialog.button_box.button(QDialogButtonBox.Cancel))
        else:
            dialogs.press(dialog, ok, before=enter)

    before = len(rows('SELECT * FROM subjects'))
    seen = len(dialogs.seen)
    dialogs.handlers['Add Subject'] = fill
    click(add)
    assert dialogs.titles(seen) == ['Add Subject', 'Error!'], dialogs.titles(seen)
    assert 'name' in dialogs.seen[seen + 1][1], dialogs.seen[seen + 1]
    assert len(rows('SELECT * FROM subjects')) == before, 'a subject was added without a name'

    state['step'] = 'fill'
    click(add)
    added = rows(
        'SELECT subject_id, name, sex, behavior, last_session, cue_goal_orientation, '
        'session_type, reward_volume FROM subjects'
    )
    assert len(added) == before + 1, added
    subject_id, *values = added[-1]
    assert values == [*SUBJECT[:3], 'None', SUBJECT[3], SUBJECT[4], int(SUBJECT[5])], values
    print(f'passed  subject: added through the dialog as subject {subject_id}')

    # the session type is typed into the table (the dialog's list has no manuscript type)
    table = window.subjects_table
    model = table.model()
    row = model.rowCount() - 1
    assert model.index(row, 1).data() == SUBJECT[0]
    type_into_cell(table, row, SESSION_TYPE_COLUMN, SESSION_TYPE)
    assert rows('SELECT session_type FROM subjects WHERE subject_id = ?', subject_id) == [
        (SESSION_TYPE,)
    ]

    # with no row chosen, Add To Session changes nothing
    to_session = button_named(window, 'Add To Session')
    table.clearSelection()
    table.setCurrentIndex(model.index(-1, -1))
    click(to_session)
    assert window.label_subject_name_data.text() == '', window.label_subject_name_data.text()
    assert not window.button_open_stream_session.isEnabled()

    # The dialog stores no delay. In main_ryan a session cannot run with an empty one (the
    # session worker stops at int('') in the first trial; Docs/refactor_todo.md, T67): first
    # the fault as it is, then the delay typed into the table, as on the rig. The new
    # program does not read or show the subject's delay, and the session's delay is 0
    add_to_session(window, table, row, subject_id)
    assert window.label_subject_id_data.text() == str(subject_id)
    assert window.label_subject_name_data.text() == SUBJECT[0]
    assert window.label_sex_data.text() == SUBJECT[1]
    assert window.label_behavior_data.text() == SUBJECT[2]
    assert window.label_cue_conf_data.text() == SUBJECT[3]
    assert window.label_session_type_data.text() == SESSION_TYPE
    assert window.line_edit_reward_volume.text() == SUBJECT[5]
    # T68: the subject's volume is the one the box already shows, and Qt reports no change.
    # main_ryan keeps the row it started with. The new program was put on another row
    # before the click, and Add To Session sets the row of the subject's volume all the same
    assert SUBJECT[5] == START_VOLUME
    assert window.syringe_pump_parameters is window.syringe_pump_parameters_list[START_ROW]
    # Add To Session sets two of the text fields for the behaviour
    assert window.line_edit_varThreshold.text() == '200', window.line_edit_varThreshold.text()
    assert window.line_edit_IR_lights.text() == '255', window.line_edit_IR_lights.text()
    assert window.button_open_stream_session.isEnabled(), 'Start Session is not enabled'
    assert len(window.session_general_info['action_vector_list']) > 0
    print(
        'passed  subject: session type typed into the table, subject added to the session '
        f'with a delay of 0 ({DELAY_NOTE}); '
        f'a {SUBJECT[5]} ul subject gets the {VOLUMES[START_ROW]} ul row (T68)'
    )


def check_barriers(window: Any, files: Files) -> None:
    """Click every barrier button twice, then All Barriers UP and DOWN.

    Args:
        window: The program's main window.
        files: The parameter files as they were when the check started.
    """
    for i, button in enumerate(window.button_barrier_list):
        for value, label, state in ((1, 'UP', 1), (2, 'DWN', 0)):
            mark = len(record.events)
            click(button)
            sent = commands(f'actuator[{i}]', mark)
            assert len(sent) == 1, (i, sent)
            # command, PWM, stroke time from the table, ramp step, ramp time
            assert sent[0]['values'] == [value, 255, files.actuators[i][value], 1, 300], sent
            assert sent[0]['id'] == ACTUATOR_IDS[i]
            assert button.text().endswith(label), button.text()
            assert window.state_barrier_list[i] == state
    click(window.button_barrier_list[5])  # one barrier already up: All UP must skip it
    mark = len(record.events)
    click(window.button_all_barriers_up)
    moved = [e['device'] for e in record.events[mark:] if e['device'].startswith('actuator')]
    assert moved == [f'actuator[{i}]' for i in range(BARRIERS) if i != 5], moved  # noqa: PLR2004
    assert list(window.state_barrier_list[:BARRIERS]) == [1] * BARRIERS
    mark = len(record.events)
    click(window.button_all_barriers_down)
    lowered = [e for e in record.events[mark:] if e['device'].startswith('actuator')]
    assert [e['values'][0] for e in lowered] == [2] * BARRIERS, lowered
    assert list(window.state_barrier_list[:BARRIERS]) == [0] * BARRIERS
    mark = len(record.events)
    click(window.button_all_barriers_down)  # all down already: nothing is sent
    assert record.events[mark:] == [], record.events[mark:]
    print('passed  manual: 16 barrier buttons with the stroke times of the file, All UP and DOWN')


def check_parameters(window: Any, dialogs: Dialogs, files: Files) -> None:
    """Work the two parameter tables: every reward volume, and a typed change in each table.

    Args:
        window: The program's main window.
        dialogs: The dialog answerer.
        files: The parameter files as they were when the check started.
    """
    table = window.syringe_pump_table
    steps = []
    for k, volume in enumerate(VOLUMES):
        choose_volume(window, volume, typed=k % 2 == 0)
        assert window.syringe_pump_parameters is window.syringe_pump_parameters_list[k], volume
        assert shown(table, PUMPS, 5) == files.pumps[k], volume
        sent = click_pumps(window)
        assert sent == {i: files.pumps[k][i][1:5] for i in range(PUMPS)}, (volume, sent)
        steps.append(sent[0][0])
    assert steps == sorted(steps) and len(set(steps)) == len(steps), steps
    print(f'passed  parameters: 6 reward volumes, 4 pump buttons each; forward steps {steps}')

    # a volume that is not in the list leaves the last row in use
    field = window.line_edit_reward_volume
    type_into(field, '125')
    if CHECKED:  # on Return the program says so and puts the volume in use back
        assert refused(dialogs, lambda: QTest.keyClick(field, Qt.Key_Return))
        assert field.text() == VOLUMES[-1], field.text()
    assert window.syringe_pump_parameters is window.syringe_pump_parameters_list[-1]
    assert click_pumps(window)[0] == files.pumps[-1][0][1:5]

    # a typed change of one pump's forward steps: that pump gets it, the others do not
    choose_volume(window, '100', typed=False)
    row = VOLUMES.index('100')
    type_into_cell(table, 0, 1, '555')
    assert window.syringe_pump_parameters_list[row][0][1] == 555  # noqa: PLR2004
    sent = click_pumps(window)
    assert sent[0] == [555, *files.pumps[row][0][2:5]], sent
    assert all(sent[i] == files.pumps[row][i][1:5] for i in range(1, PUMPS)), sent
    choose_volume(window, '250', typed=True)  # the change is still there after another volume
    choose_volume(window, '100', typed=True)
    assert shown(table, PUMPS, 5)[0][1] == 555  # noqa: PLR2004
    type_into_cell(table, 0, 1, str(files.pumps[row][0][1]))
    assert window.syringe_pump_parameters_list == files.pumps
    print('passed  parameters: a typed change of forward steps reaches only its pump')

    strokes = actuator_table(window)
    barrier = 3
    button = window.button_barrier_list[barrier]
    if CHECKED:  # values outside the limits are refused and the tables keep what they had
        bad = (
            (strokes, barrier, 1, '0'),
            (strokes, barrier, 1, '5001'),
            (strokes, barrier, 2, '-5'),
            (table, 0, 1, '0'),
            (table, 0, 1, '70000'),
            (table, 0, 3, '0'),
            (table, 0, 4, '-1'),
        )
        for view, at_row, column, text in bad:
            typed = (view, at_row, column, text)
            assert refused(dialogs, partial(type_into_cell, *typed)), typed
        assert window.actuator_parameters == files.actuators
        assert window.syringe_pump_parameters_list == files.pumps
        print(f'passed  parameters: {len(bad)} values outside the limits refused with a message')

    # a typed change of one barrier's up time; main_ryan's table also accepts 0
    for typed_time in ('999',) if CHECKED else ('999', '0'):
        type_into_cell(strokes, barrier, 1, typed_time)
        mark = len(record.events)
        click(button)
        sent_up = commands(f'actuator[{barrier}]', mark)
        assert [e['values'] for e in sent_up] == [[1, 255, int(typed_time), 1, 300]], sent_up
        mark = len(record.events)
        click(button)
        sent_down = commands(f'actuator[{barrier}]', mark)
        down_time = files.actuators[barrier][2]
        assert [e['values'] for e in sent_down] == [[2, 255, down_time, 1, 300]], sent_down
    type_into_cell(strokes, barrier, 1, str(files.actuators[barrier][1]))
    assert window.actuator_parameters == files.actuators
    print('passed  parameters: a typed up time reaches its barrier')


def check_lights(window: Any, dialogs: Dialogs) -> None:
    """Click the room, dim and infrared light buttons, with typed brightness values.

    Args:
        window: The program's main window.
        dialogs: The dialog answerer.
    """
    room, infrared = window.line_edit_lights, window.line_edit_IR_lights
    before = (room.text(), infrared.text())
    type_into(room, '120')
    type_into(infrared, '60')
    sets = (
        (window.button_room_lights_ON, window.button_room_lights_OFF, 0, 120),
        (window.button_dim_lights_ON, window.button_dim_lights_OFF, 0, 0),  # dim: displays only
        (window.button_IR_lights_ON, window.button_IR_lights_OFF, 1, 60),
    )
    for on, off, register, value in sets:
        mark = len(record.events)
        click(on)
        sent_on = commands('lights', mark)
        assert [(e['register'], e['value']) for e in sent_on] == [(register, value)], sent_on
        assert not on.isEnabled() and off.isEnabled(), on.text()
        mark = len(record.events)
        click(off)
        sent_off = commands('lights', mark)
        assert [(e['register'], e['value']) for e in sent_off] == [(register, 0)], sent_off
        assert on.isEnabled() and not off.isEnabled(), off.text()

    mark = len(record.events)
    if CHECKED:  # a brightness that is not 0 to 255 is refused with a message
        cases = ((room, window.button_room_lights_ON), (infrared, window.button_IR_lights_ON))
        for field, on in cases:
            for text in ('', 'abc', '256', '-1', '12.5'):
                type_into(field, text)
                assert refused(dialogs, partial(click, on)), (on.text(), text)
                assert on.isEnabled(), (on.text(), text)
        told = 'refused with a message'
    else:  # main_ryan: the click raises an error
        type_into(room, '')
        errors: list[type] = []
        hook = sys.excepthook
        sys.excepthook = lambda kind, error, trace: errors.append(kind)
        try:
            click(window.button_room_lights_ON)
        finally:
            sys.excepthook = hook
        assert errors == [ValueError], errors
        assert window.button_room_lights_ON.isEnabled()
        told = 'raises an error'
    assert record.events[mark:] == [], record.events[mark:]
    type_into(room, before[0])
    type_into(infrared, before[1])
    print(f'passed  manual: room lights at 120, dim, infrared at 60; a bad brightness {told}')


def check_displays(window: Any) -> None:
    """Click the display buttons and the four cue buttons.

    Args:
        window: The program's main window.
    """
    connected = window.button_disconnect_display.isEnabled()
    if not connected:
        click(window.button_connect_display)
    assert window.button_disconnect_display.isEnabled()
    assert not window.button_connect_display.isEnabled()
    for i, button in enumerate(window.button_cue_list):
        mark = len(record.events)
        click(button)
        assert len(commands('display', mark)) >= 1, (i, record.events[mark:])
        texts = [b.text() for b in window.button_cue_list[:CUES]]
        on_off = ['ON' if j == i else 'OFF' for j in range(CUES)]
        expected = [f'{CUE_LETTERS[j]} CUE\n{on_off[j]}' for j in range(CUES)]
        assert texts == expected, texts
        assert window.state_cue_list[i] == 1
        mark = len(record.events)
        click(button)
        assert len(commands('display', mark)) >= 1, (i, record.events[mark:])
        assert button.text() == f'{CUE_OFF_LETTER[i]} CUE\nOFF', button.text()  # T69
        assert window.state_cue_list[i] == 0
    for button in (window.button_signal_on_display, window.button_signal_off_display):
        click(button)
    click(window.button_cue_list[0])
    mark = len(record.events)
    click(window.button_disconnect_display)
    assert [e['command'] for e in commands('display', mark)] == ['exit'], record.events[mark:]
    assert window.button_cue_list[0].text().endswith('OFF')
    assert window.button_connect_display.isEnabled()
    mark = len(record.events)
    click(window.button_connect_display)
    assert [e['command'] for e in commands('display', mark)] == ['launch'], record.events[mark:]
    print('passed  manual: 4 cue buttons with their texts, display power, disconnect and connect')


def check_sound(window: Any, dialogs: Dialogs) -> None:
    """Click Play Sound.

    The new program takes a time in seconds, plays white noise for that long and does not
    hold the window. main_ryan takes a sound type (0 silence, 1 noise) and holds the window
    for 10 s of noise.

    Args:
        window: The program's main window.
        dialogs: The dialog answerer.
    """
    if not CHECKED:
        held = {}
        for sound_type in ('0', '1'):  # 1 is noise: the click holds the GUI thread for 10 s
            type_into(window.line_edit_sound, sound_type)
            mark = len(record.events)
            began = time.time()
            click(window.button_play_sound)
            held[sound_type] = time.time() - began
            sent = commands('sound', mark)
            assert [e['command'] for e in sent] == ['start_player', 'play_sound', 'stop_player']
            assert sent[1]['sound_type'] == int(sound_type), sent
        assert held['0'] < 1 and held['1'] >= NOISE_SECONDS, held
        print(f'passed  manual: silence, then noise (the window was held {held["1"]:.1f} s)')
        return
    assert window.line_edit_sound.text() == '10', window.line_edit_sound.text()
    type_into(window.line_edit_sound, str(TIMED_NOISE_SECONDS))
    mark = len(record.events)
    began = time.time()
    click(window.button_play_sound)
    held_for = time.time() - began
    sent = commands('sound', mark)
    assert [e['command'] for e in sent] == ['start_player', 'play_sound'], sent
    assert sent[1]['sound_type'] == 1, sent
    assert held_for < 1, held_for
    assert window.button_play_sound.text() == 'Stop Sound', window.button_play_sound.text()
    while 'stop_player' not in [e['command'] for e in commands('sound', mark)]:
        assert time.time() - began < TIMED_NOISE_SECONDS + 2, 'the noise did not end'
        pump(0.05)
    played = time.time() - began
    assert played >= TIMED_NOISE_SECONDS - 0.1, played
    assert window.button_play_sound.text() == 'Play Sound', window.button_play_sound.text()
    # a second click while the noise plays stops it at once, long before the time typed
    type_into(window.line_edit_sound, '600')
    mark = len(record.events)
    click(window.button_play_sound)
    assert window.button_play_sound.text() == 'Stop Sound'
    pump(0.3)
    click(window.button_play_sound)
    sent = [e['command'] for e in commands('sound', mark)]
    assert sent == ['start_player', 'play_sound', 'stop_player'], sent
    assert window.button_play_sound.text() == 'Play Sound'
    assert not window.sound_timer.isActive()
    mark = len(record.events)
    for text in ('0', '3601', '', 'x'):
        type_into(window.line_edit_sound, text)
        assert refused(dialogs, lambda: click(window.button_play_sound)), text
    assert record.events[mark:] == [], record.events[mark:]
    type_into(window.line_edit_sound, '10')
    print(
        f'passed  manual: white noise for the {TIMED_NOISE_SECONDS} s typed (ended after '
        f'{played:.1f} s, the window was held {held_for:.2f} s); '
        '600 s stopped by a second click; 4 invalid times refused'
    )


def check_video(window: Any, dialogs: Dialogs) -> None:
    """Open the video stream with typed settings and close it.

    Args:
        window: The program's main window.
        dialogs: The dialog answerer.
    """
    settings = (
        (window.line_edit_fps, 'fps', '20'),
        (window.line_edit_shutter_speed, 'shutter_speed', '3000'),
        (window.line_edit_iso, 'iso', '800'),
        (window.line_edit_varThreshold, 'varThreshold', '500'),
    )
    before = [field.text() for field, _name, _text in settings]
    for field, _name, text in settings:
        type_into(field, text)
    if not CHECKED:  # main_ryan has a HOST field that no code reads
        host = window.line_edit_host.text()
        type_into(window.line_edit_host, '12345')
        type_into(window.line_edit_host, host)
    else:  # a video setting that is not a whole number above 0 opens no stream
        mark = len(record.events)
        for field, _name, text in settings:
            for bad_text in ('', '0', 'fast'):
                type_into(field, bad_text)
                assert refused(dialogs, lambda: click(window.button_open_video)), bad_text
                assert window.button_open_video.isEnabled() and window.state_video[0] == 0
            type_into(field, text)
        assert record.events[mark:] == [], record.events[mark:]
    mark = len(record.events)
    click(window.button_open_video)
    worker = window.worker_trv
    asked = {name: getattr(worker, name) for _field, name, _text in settings}
    assert asked == {name: int(text) for _field, name, text in settings}, asked
    deadline = time.time() + 8  # the worker waits 3 s before it asks for frames
    while time.time() < deadline and not commands('pi', mark):
        pump(0.1)
    assert commands('pi', mark), 'the video stream was never asked for'
    assert window.button_close_video.isEnabled() and not window.button_open_video.isEnabled()
    pump(1)
    click(window.button_close_video)
    deadline = time.time() + 8
    while time.time() < deadline and not window.button_open_video.isEnabled():
        pump(0.1)
    assert window.button_open_video.isEnabled() and not window.button_close_video.isEnabled()
    assert window.state_video[0] == 0
    for (field, _name, _text), text in zip(settings, before, strict=True):
        type_into(field, text)
    print(f'passed  manual: video stream opened with typed settings {asked} and closed')


def check_vector(window: Any) -> None:
    """Select a row of the action vector table and press Test Action Vector.

    Args:
        window: The program's main window.
    """
    table = window.action_vec_table
    row = next(
        r
        for r, vector in enumerate(window.session_general_info['action_vector_list'])
        if any(vector[2 : 2 + BARRIERS])
    )
    QTest.mouseClick(table.viewport(), Qt.LeftButton, Qt.NoModifier, cell_point(table, row, 0))
    QApplication.processEvents()
    assert int(window.action_vector_idx[0]) == row, window.action_vector_idx
    assert window.button_test_action_vector.isEnabled(), 'Test Action Vector is not enabled'
    mark = len(record.events)
    click(window.button_test_action_vector)
    deadline = time.time() + 20
    while time.time() < deadline and not commands_from(mark, 'actuator'):
        pump(0.1)
    pump(6)  # main_ryan rests 250 ms after each barrier write, main_2s2c_v2 10 ms
    moved = commands_from(mark, 'actuator')
    assert moved, 'the action vector moved no barrier'
    up = [i for i in range(BARRIERS) if window.state_barrier_list[i] == 1]
    print(f'passed  vector: row {row} tested, {len(moved)} barrier commands, barriers up: {up}')
    click(window.button_all_barriers_down)
    click(window.button_initialize_session_data)
    assert len(window.session_general_info['action_vector_list']) > 0


def commands_from(since: int, prefix: str) -> list[dict[str, Any]]:
    """List the commands after a point whose device name starts with a prefix.

    Args:
        since: The length of record.events at that point.
        prefix: The start of the device name, such as 'actuator'.

    Returns:
        The matching events, oldest first.
    """
    sim.settle()
    return [e for e in record.events[since:] if e['device'].startswith(prefix)]


def drive(window: Any, until: int, arrived: dict[int, float]) -> None:
    """Move the subject to each waited-for zone until an action vector is reached.

    Args:
        window: The program's main window.
        until: The index of the action vector to reach.
        arrived: When the subject first saw each action vector, kept between calls.
    """
    worker = window.worker_trsc
    deadline = time.time() + TIME_BUDGET
    while worker.action_idx < until and worker.thread_open_session and time.time() < deadline:
        step(worker, arrived)
        pump(0.05)
    assert worker.action_idx >= until, f'the session stopped at action vector {worker.action_idx}'


def step(worker: Any, arrived: dict[int, float]) -> None:
    """Move the subject once toward what the current action vector waits for.

    Args:
        worker: The session control worker.
        arrived: When the subject first saw each action vector.
    """
    index = worker.action_idx
    action_vector = worker.action_vector_list[index]
    target = int(action_vector[1])
    if index not in arrived:
        arrived[index] = time.time()
    elif (
        action_vector[0] == 3
        and target in START_ARM_OF_END_ZONE
        and time.time() - arrived[index] > 1
    ):  # noqa: PLR2004
        target = START_ARM_OF_END_ZONE[target]
    if target not in (0, subject.zone):
        subject.move_to(target)


def check_session(window: Any, dialogs: Dialogs, files: Files) -> None:
    """Start a session, pause it, resume it and end it early, all with the buttons.

    Args:
        window: The program's main window.
        dialogs: The dialog answerer.
        files: The parameter files as they were when the check started.
    """
    # the subject is put into the session again, from a box that shows another volume
    choose_volume(window, '300', typed=False)
    subjects = window.subjects_table
    last = subjects.model().rowCount() - 1
    QTest.mouseClick(
        subjects.viewport(), Qt.LeftButton, Qt.NoModifier, cell_point(subjects, last, 1)
    )
    click(button_named(window, 'Add To Session'))
    volume_row = VOLUMES.index(SUBJECT[5])
    assert window.line_edit_reward_volume.text() == SUBJECT[5]
    assert window.syringe_pump_parameters is window.syringe_pump_parameters_list[volume_row]
    for sim.seed in range(1, 200):
        click(window.button_initialize_session_data)
        vectors = window.session_general_info['action_vector_list']
        if vectors[5][1] in ARMS_NEXT_TO_REWARD_ZONE[vectors[3][1]]:
            break
    sessions_before = len(rows('SELECT * FROM session'))
    if CHECKED:  # no session starts with a bad video setting or infrared brightness
        start = window.button_open_stream_session
        for field in (window.line_edit_fps, window.line_edit_IR_lights):
            good = field.text()
            type_into(field, '')
            mark = len(record.events)
            assert refused(dialogs, lambda: click(start)), good
            assert window.state_session[0] == 0 and start.isEnabled()
            assert record.events[mark:] == [], record.events[mark:]
            type_into(field, good)
        assert len(rows('SELECT * FROM session')) == sessions_before
        print('passed  session: not started with an empty fps or infrared field')
    seen = len(dialogs.seen)
    session_mark = len(record.events)
    click(window.button_open_stream_session)
    assert window.state_session[0] == 1, f'no session started; dialogs: {dialogs.seen[seen:]}'
    assert not window.button_open_stream_session.isEnabled()
    assert window.button_close_stream_session.isEnabled()
    assert window.button_pause_session.isEnabled()
    assert not window.button_all_barriers_up.isEnabled()
    assert not window.button_open_video.isEnabled()
    assert len(rows('SELECT * FROM session')) == sessions_before + 1
    worker = window.worker_trsc
    arrived: dict[int, float] = {}
    drive(window, ACTION_VECTORS_BEFORE_PAUSE, arrived)

    paused: dict[str, Any] = {}

    def hold(dialog: Any) -> None:
        if 'since' not in paused:
            paused.update(since=time.time(), index=worker.action_idx, flag=worker.pause_session)
        step(worker, arrived)  # the subject goes on to the waited-for zone
        if time.time() - paused['since'] >= PAUSE_HOLD:
            paused.setdefault('end_index', worker.action_idx)
            dialogs.press(dialog, dialog.button(QMessageBox.Ok))

    dialogs.handlers['Session Paused'] = hold
    click(window.button_pause_session)
    assert paused['flag'] is True, 'the worker was not told to pause'
    assert paused['end_index'] == paused['index'], f'the session advanced while paused: {paused}'
    assert worker.pause_session is False
    drive(window, ACTION_VECTORS_AFTER_PAUSE, arrived)
    print(
        f'passed  session: started, held at action vector {paused["index"]} for '
        f'{PAUSE_HOLD:.0f} s of pause, resumed to {worker.action_idx}'
    )

    while not commands_from(session_mark, 'pump') and worker.action_idx < REWARD_SEARCH_LIMIT:
        drive(window, worker.action_idx + 1, arrived)
    rewards = commands_from(session_mark, 'pump')
    assert rewards, f'no reward by action vector {worker.action_idx}'
    for reward in rewards:
        pump_index = int(reward['device'][len('pump[') : -1])
        assert reward['values'][:4] == files.pumps[volume_row][pump_index][1:5], reward
    print(
        f'passed  session: {len(rewards)} reward(s) with the steps of the {SUBJECT[5]} ul row '
        f'({rewards[0]["values"][0]})'
    )

    path_to_dir = worker.path_to_dir
    session_id = window.session_general_info['session_id']
    mark = len(record.events)
    click(window.button_close_stream_session)
    pump(3)
    assert window.state_session[0] == 0
    assert window.button_open_stream_session.isEnabled()
    assert not window.button_close_stream_session.isEnabled()
    assert not window.button_pause_session.isEnabled()
    assert window.button_all_barriers_up.isEnabled()
    assert window.button_open_video.isEnabled()
    assert commands('lights', mark), 'End Session sent nothing to the lights'
    assert 'stop_player' in [e['command'] for e in commands('sound', mark)]
    events = rows('SELECT COUNT(*) FROM session_event WHERE session_id = ?', session_id)[0][0]
    assert events >= ACTION_VECTORS_AFTER_PAUSE - 1, events
    names = sorted(os.listdir(path_to_dir))
    assert any('cord_data' in name for name in names), names
    print(f'passed  session: ended early; {events} session events, files {names}')

    # the subject's row is clicked again: the table below it lists the session just run
    QTest.mouseClick(
        subjects.viewport(), Qt.LeftButton, Qt.NoModifier, cell_point(subjects, last, 1)
    )
    QApplication.processEvents()
    listed = shown(window.session_subject_table, 1, 4)
    assert listed[0][2:4] == [SUBJECT[2], SESSION_TYPE], listed
    used.add(id(window.session_subject_table))
    print(f'passed  session: the subject tab lists the session ({listed[0]})')


def check_virtual(window: Any, dialogs: Dialogs) -> None:
    """Click Run Virtual: refused with the video on, cancelled, then accepted.

    The restart itself is replaced by a recorder, because it would end this program. What
    the restart does is then checked piece by piece: the virtual run folder made from the
    database in use, the environment of the new run, and a program started again with it.

    Args:
        window: The program's main window. A program without the button is passed over.
        dialogs: The dialog answerer.
    """
    button = getattr(window, 'button_virtual', None)
    if button is None:
        print('passed  virtual: this program has no Run Virtual button')
        return
    import subprocess

    from mazecontrol import virtual

    assert button.text() == 'Run Virtual', button.text()
    asked: list[Any] = []
    window.restart = asked.append
    answer = [QDialogButtonBox.Cancel]

    def respond(dialog: Any) -> None:
        if isinstance(dialog, QMessageBox):
            dialogs.press(dialog, dialog.button(QMessageBox.Ok))
        else:
            boxes = dialog.findChildren(QDialogButtonBox)
            dialogs.press(dialog, boxes[0].button(answer[0]))

    dialogs.handlers['Virtual Session'] = respond
    window.state_video[0] = 1  # as while the video stream is open
    since = len(dialogs.seen)
    click(button)
    window.state_video[0] = 0
    assert asked == [] and 'End the session' in dialogs.seen[since][1], dialogs.seen[since:]
    click(button)  # the speed dialog, cancelled
    assert asked == [], asked
    answer[0] = QDialogButtonBox.Ok
    click(button)
    assert asked == [virtual.SPEEDS[virtual.DEFAULT_SPEED]], asked
    del dialogs.handlers['Virtual Session']

    target = virtual.folder(sim.run_dir())
    stale = os.path.join(target, 'left_by_an_earlier_run')
    os.makedirs(stale)
    virtual.prepare(window.db_path, os.getcwd(), target)
    assert not os.path.exists(stale), 'the virtual run folder was not made anew'
    copied = sqlite3.connect(os.path.join(target, 'MazeControl.db'))
    names = [row[0] for row in copied.execute('select name from subjects')]
    copied.close()
    assert SUBJECT[0] in names, names
    for name in sim.RUNTIME_FILES:
        with open(name + '.json') as a, open(os.path.join(target, name + '.json')) as b:
            assert json.load(a) == json.load(b), name
    try:
        virtual.prepare(window.db_path, os.getcwd(), sim.run_dir())
        raise AssertionError('a folder not named virtual_run was accepted')
    except ValueError:
        pass
    env = virtual.environment(dict(os.environ), target, 4)
    wanted = {
        virtual.ENV: '1',
        sim.ENV_FLAG: '1',
        sim.ENV_DIR: target,
        'MAZE_CONTROL_SIM_CLOCK': 'frame',
        'MAZE_CONTROL_SIM_PACE': '4',
        'MAZE_CONTROL_SIM_RAT': '0.25',
    }
    assert {name: env.get(name) for name in wanted} == wanted, env
    back = virtual.real_environment(env)
    assert not [name for name in (*wanted, 'MAZE_CONTROL_SIM_INSTANCE') if name in back], back
    assert back['PATH'] == os.environ['PATH']

    script = os.path.join(target, 'started_again.py')
    with open(script, 'w') as f:
        f.write(
            'import os\n'
            f'print(os.environ.get({virtual.ENV!r}), os.environ.get({sim.ENV_DIR!r}), '
            'os.path.basename(os.getcwd()))\n'
        )
    code = (
        'import os, sys; from mazecontrol import virtual; '
        'virtual.restart(virtual.environment(dict(os.environ), sys.argv[1], 2), sys.argv[2])'
    )
    done = subprocess.run(  # noqa: S603 (a fixed command)
        [sys.executable, '-c', code, target, script],
        cwd=sim.CODE_DIR,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.stdout.split() == ['1', target, virtual.FOLDER], (done.stdout, done.stderr[-400:])
    print(
        'passed  virtual: Run Virtual is refused with the video on, does nothing when '
        f'cancelled and asks for a restart at {asked[0]} times real time; the virtual run '
        f'folder is made anew with the database ({len(names)} subjects) and '
        f'{len(sim.RUNTIME_FILES)} parameter files; a program started again gets the '
        'virtual environment, and going back removes it'
    )


def check_coverage(window: Any) -> None:
    """Name every control of the window that the check never worked.

    Args:
        window: The program's main window.
    """
    missed = [
        b.text().replace('\n', ' ')
        for b in window.findChildren(QPushButton)
        if id(b) not in clicked
    ]
    total = len(window.findChildren(QPushButton))
    print(f"clicked {total - len(missed)} of the window's {total} buttons; never clicked: {missed}")
    assert missed == [], missed
    names = {id(value): name for name, value in vars(window).items()}
    for kind, label in (
        (QLineEdit, 'text fields'),
        (QComboBox, 'boxes'),
        (QTableView, 'tables'),
        (QTabWidget, 'tab bars'),
    ):
        found = window.findChildren(kind)
        unused = [names.get(id(w), kind.__name__) for w in found if id(w) not in used]
        print(f"worked {len(found) - len(unused)} of the window's {len(found)} {label}")
        assert unused == [], unused


def check_close(window: Any, files: Files) -> None:
    """Close the window with one changed cell in each table and read the files it writes.

    Args:
        window: The program's main window.
        files: The parameter files as they were when the check started.
    """
    row = VOLUMES.index('100')
    choose_volume(window, '100', typed=True)
    type_into_cell(actuator_table(window), 0, 1, str(files.actuators[0][1] + 1))
    type_into_cell(window.syringe_pump_table, 0, 1, str(files.pumps[row][0][1] + 1))
    actuators, pumps = copy.deepcopy(files.actuators), copy.deepcopy(files.pumps)
    actuators[0][1] += 1
    pumps[row][0][1] += 1
    try:
        window.close()
        pump(0.5)
        with open(ACTUATOR_FILE) as f:
            assert json.load(f) == actuators, 'the saved stroke times are not the changed table'
        with open(PUMP_FILE) as f:
            assert json.load(f) == pumps, 'the saved pump parameters are not the changed table'
    finally:
        files.restore()
    print('passed  close: both parameter files hold the typed changes, and nothing else changed')


def main() -> None:
    """Run every part in one program, in the order of the module's description."""
    sim.prepare()
    app = QApplication(sys.argv)
    window = program.MainWindow()
    sim.attach(window)
    window.show()
    pump(0.5)
    dialogs = Dialogs()
    files = Files()

    check_start(window, files)
    check_dialog(window, dialogs)
    check_subject(window, dialogs)
    check_barriers(window, files)
    check_lights(window, dialogs)
    check_displays(window)
    check_sound(window, dialogs)
    check_video(window, dialogs)
    check_parameters(window, dialogs, files)
    check_vector(window)
    check_session(window, dialogs, files)
    check_virtual(window, dialogs)
    check_coverage(window)
    check_close(window, files)
    app.quit()
    print('button check passed')


if __name__ == '__main__':
    main()
