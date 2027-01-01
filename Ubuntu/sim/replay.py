"""Replay one recorded session (a case from sim/make_case.py) and compare it with the recording.

    MAZE_CONTROL_SIM=1 QT_QPA_PLATFORM=offscreen python -m sim.replay <case folder>

The session is set up with the recorded settings and seed, the mock Pi stream replays the
recorded per-frame tracker data on blank frames, and "Place rat in starting arm" is confirmed
when the stream reaches the time the recorded session was started. Afterwards the session_event
rows the run wrote are compared with the recorded ones. Runs in real time, or as fast as the
machine allows with MAZE_CONTROL_SIM_CLOCK=frame. Refuses to run without MAZE_CONTROL_SIM=1.

The run also writes two files into the case folder: replay_events.csv (the session_event rows of
the replay) and replay_device_log.jsonl (the device commands with their session times). The
exit status is 0 when the replay matches the recording and 1 when it differs.
"""

import csv
import json
import os
import sqlite3
import sys
import time
from collections.abc import Callable
from typing import Any

import sim

if not sim.enabled():
    sys.exit('Set MAZE_CONTROL_SIM=1; a replay must not run against the real rig.')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

# The imports from here on come after the guard above on purpose: nothing of the harness or of
# the control program is loaded unless the simulation is switched on.
from sim import clock, pi, record
from sim.devices import FakeInstrument

sys.path.insert(0, sim.CODE_DIR)

# main_ryan, or the one MAZE_CONTROL_SIM_PROGRAM names
program: Any = sim.load_program()
if getattr(program, 'modbus', program.mzc).Instrument is not FakeInstrument:
    raise SystemExit('the serial bus was not replaced')
from PyQt5.QtCore import (  # noqa: E402 (Qt is loaded after the simulation guard and the program)
    QEventLoop,
    QObject,
    QTimer,
    pyqtSlot,
)
from PyQt5.QtWidgets import QApplication  # noqa: E402 (as above)

EVENT_COLUMNS = [
    'act_idx',
    'act_type',
    'frame',
    'time_stamp',
    'zone',
    'x_cord',
    'y_cord',
    'time_dur',
    'start_arm',
    'goal_loc',
    'cue_ort',
]
# what must be equal for the replay to count as the same session
EXACT = ['act_idx', 'act_type', 'zone', 'start_arm', 'goal_loc', 'cue_ort']

# Seconds of session time between the end of the control worker and the closing of the program.
# An odd length, so the GUI thread wakes alone.
CLOSE_WAIT = 3.0137
# Milliseconds of session time between the click on the close button and the last frame of a
# recording (the program waits one second after the click before it stops its workers).
CLOSE_BUTTON_DELAY_MS = 1000
# Differing events printed by compare()
SHOWN = 10


def run_until(condition: Callable[[], object], timeout: float | None = None) -> None:
    """Run the Qt event loop until condition() is true or the timeout has passed.

    The condition is checked every millisecond of real time. A real event loop handles queued
    signals at once. Polling processEvents() with short sleeps instead made the frame-locked
    clock wait up to 2 ms of real time at every step.

    Args:
        condition: Called with no arguments. The loop ends when it returns a true value.
        timeout: Seconds of real time after which the loop ends anyway. None for no limit.
    """
    loop = QEventLoop()
    deadline = None if timeout is None else time.time() + timeout

    def quit_when_due() -> None:
        if condition() or (deadline is not None and time.time() >= deadline):
            loop.quit()

    timer = QTimer()
    timer.setInterval(1)
    timer.timeout.connect(quit_when_due)
    timer.start()
    loop.exec_()
    timer.stop()


class SessionEnder(QObject):
    """Clicks the close button and closes the program at fixed session times.

    Two runs of one condition then write the same. Doing this from run_until(), which looks
    every millisecond of real time, let the click fall a few frames earlier or later from run to
    run.

    frame() is connected to the session video worker's `update_coordinates` and worker_finished()
    to the control worker's `finished`. Both run on the GUI thread, which the frame-locked clock
    waits for before it moves on. The button is clicked at the first frame for which
    click_when(time stamp) is true, or, without click_when, when the control worker has finished
    (after its last action vector has lowered the doors). The program is closed once the button
    has been clicked and the control worker has finished, after a wait of CLOSE_WAIT seconds of
    session time.

    Args:
        window: The control program's main window. Its attribute is typed Any because the
            program module is chosen at run time.
        click_when: Called with each frame's time stamp (milliseconds of session time). The
            close button is clicked at the first frame for which it returns True. None to click
            when the control worker has finished.
        on_click: Called with no arguments just before the click, and only if a session is
            running at that moment.

    Attributes:
        window: The control program's main window.
        click_when: As given.
        on_click: As given.
        clicked: True once the moment for the click has come (the button itself is clicked only
            if a session was running).
        worker_done: True once the control worker has finished.
        done: True once the program's window has been told to close.
    """

    def __init__(
        self,
        window: Any,
        click_when: Callable[[int], bool] | None = None,
        on_click: Callable[[], object] | None = None,
    ) -> None:
        super().__init__()
        self.window = window
        self.click_when = click_when
        self.on_click = on_click
        self.clicked = self.worker_done = self.done = False

    @pyqtSlot(str, int, int, int, int, int)
    def frame(self, status: str, step: int, time_stamp: int, x: int, y: int, zone: int) -> None:
        """Click the close button if this frame is the one click_when() asks for.

        A slot for the session video worker's `update_coordinates` signal. Only the time stamp
        is used.

        Args:
            status: The tracker's status text.
            step: The frame's number in the stream.
            time_stamp: The frame's session time in milliseconds.
            x: The subject's x position in tracking units.
            y: The subject's y position in tracking units.
            zone: The zone the subject is in.
        """
        if not self.clicked and self.click_when is not None and self.click_when(time_stamp):
            self._click()

    @pyqtSlot()
    def worker_finished(self) -> None:
        """Note that the control worker has finished, then click the button or close the program.

        A slot for the control worker's `finished` signal. Without click_when the button is
        clicked now. Otherwise the program is closed if the button has already been clicked.
        """
        self.worker_done = True
        if self.click_when is None and not self.clicked:
            self._click()
        else:
            self._close()

    def _click(self) -> None:
        self.clicked = True
        if self.window.state_session[0] == 1:
            if self.on_click:
                self.on_click()
            self.window.thread_close_session()  # the experimenter's close button
        self._close()

    def _close(self) -> None:
        if self.clicked and self.worker_done and not self.done:
            self.done = True
            clock.time_module().sleep(CLOSE_WAIT)
            QApplication.processEvents()  # the video worker's last signals
            self.window.close()


def compare(recorded: list[dict[str, Any]], replayed: list[dict[str, Any]]) -> bool:
    """Print how the replay's events differ from the recorded ones.

    Events are compared pairwise in order. The columns in EXACT must be equal as text. Time
    stamps and frame numbers may differ, and the largest difference of each is printed.

    Args:
        recorded: The recorded session's events, one dict per row with the EVENT_COLUMNS keys.
        replayed: The replay's events in the same form.

    Returns:
        True if both lists have the same length and every pair agrees in the EXACT columns.
    """
    same = True
    if len(recorded) != len(replayed):
        print(f'[SIM] recorded {len(recorded)} events, replay {len(replayed)}')
        same = False
    worst_ms = worst_frames = 0
    different: list[tuple[Any, list[str], list[Any], list[Any]]] = []
    for rec, rep in zip(recorded, replayed, strict=False):
        fields = [name for name in EXACT if str(rec[name]) != str(rep[name])]
        if fields:
            different.append(
                (rec['act_idx'], fields, [rec[n] for n in fields], [rep[n] for n in fields])
            )
        worst_ms = max(worst_ms, abs(int(rec['time_stamp']) - int(rep['time_stamp'])))
        worst_frames = max(worst_frames, abs(int(rec['frame']) - int(rep['frame'])))
    for line in different[:SHOWN]:
        print('[SIM] differs at action vector', *line)
    compared = min(len(recorded), len(replayed))
    print(
        f'[SIM] {compared - len(different)} of {compared} events equal in {EXACT}; '
        f'largest difference in time stamp {worst_ms} ms, in frame {worst_frames}'
    )
    return same and not different


def main(case_dir: str) -> None:
    """Replay the case in one folder, write the replay's files there and exit with the result.

    The program's window is filled in as selecting the subject would fill it, the session is
    started with the recorded seed, and the close button is clicked one second of session time
    before the recording's last frame. Never returns: it ends with sys.exit(), status 0 when
    the replay matches the recording and 1 when it differs.

    Args:
        case_dir: A case folder written by sim/make_case.py (case.json, cord_data.csv and
            sess_data.csv).
    """
    case_dir = os.path.abspath(case_dir)  # sim.prepare() changes the working directory
    with open(os.path.join(case_dir, 'case.json')) as f:
        case = json.load(f)
    with open(os.path.join(case_dir, 'sess_data.csv'), newline='') as f:
        recorded = list(csv.DictReader(f))
    source = pi.RecordedSource(os.path.join(case_dir, 'cord_data.csv'))
    last_time_stamp = source.last_time_stamp

    sim.prepare()
    pi.start(source)
    # held in a variable so that the application object lives until main() ends
    _app = QApplication(sys.argv)
    window = program.MainWindow()
    sim.attach(window)
    window.warning_dialog = lambda message: True

    # what selecting the subject in the Subjects tab fills in
    number = case['session_number']
    window.label_subject_id_data.setText('1')
    window.label_subject_name_data.setText(case['subject_name'])
    window.label_sex_data.setText(case['sex'])
    if hasattr(window, 'label_behavior_data'):  # main_2s2c_v2 has no behavior to set (T46)
        window.label_behavior_data.setText(case['behavior'])
    # the inverse of the program's session-number rule (Exposure sessions are '1e' and '2e')
    window.label_last_session_data.setText(
        {'1': 'None', '1e': 'None', '2e': '1e'}.get(number) or str(int(number) - 1)
    )
    window.label_cue_conf_data.setText(case['cue_conf'])
    window.label_session_type_data.setText(case['session_type'])
    window.label_delay_data.setText(str(case['delay']))
    window.line_edit_reward_volume.setText(str(case['reward_volume']))
    sim.seed = case['seed']
    window.init_session_data()
    if window.session_general_info['seed'] != case['seed']:
        raise SystemExit('the program did not take the seed of the case')

    def confirm_at_recorded_time(message: str) -> bool:
        """Stands in for the "Place rat in starting arm" dialog: Ok at the recorded moment."""
        run_until(
            lambda: (
                case['ok_time_stamp']
                <= window.worker_trsv.session_video_offset_time
                <= last_time_stamp
            )
        )
        record.log(
            'replay',
            'session_start_confirmed',
            time_stamp=int(window.worker_trsv.session_video_offset_time),
        )
        return True

    window.run_session_dialog = confirm_at_recorded_time
    mock_pi = pi.start()
    mock_pi.hold_at = case['ok_time_stamp']
    mock_pi.hold_max = last_time_stamp
    window.thread_run_session(False)
    # with the frame-locked clock the stream stood still at the start frame; let it go on once the
    # control worker is running
    run_until(lambda: window.worker_trsc.time_start is not None)
    mock_pi.hold_released.set()
    session_id = window.session_general_info['session_id']
    # The experimenter ends every session with the close button, which waits one second and then
    # stops the control and video workers, so the recording's last frame is one second after the
    # click. Click it at that moment.
    ender = SessionEnder(
        window,
        click_when=lambda time_stamp: (
            source.extra > 0 or time_stamp >= last_time_stamp - CLOSE_BUTTON_DELAY_MS
        ),
        on_click=lambda: record.log(
            'replay',
            'close_session_clicked',
            time_stamp=int(window.worker_trsv.session_video_offset_time),
        ),
    )
    window.worker_trsv.update_coordinates.connect(ender.frame)
    window.worker_trsc.finished.connect(ender.worker_finished)
    # the control worker then writes its files, waits 5 s and lowers the doors. Then the program
    # closes
    run_until(lambda: ender.done or (window.state_session[0] != 1 and not ender.clicked))
    if not ender.done:  # the session was not running: close as before
        run_until(lambda: window.label_state_video.text() == 'Video: Idle', timeout=30)
        run_until(lambda: False, timeout=1)
        window.close()

    connection = sqlite3.connect(sim.db_path())
    connection.row_factory = sqlite3.Row
    rows = connection.execute(
        """SELECT action_vector_idx AS act_idx, action_vector_type AS act_type, frame, time_stamp,
                  zone, x_coordinate AS x_cord, y_coordinate AS y_cord, time_duration AS time_dur,
                  start_arm, goal_location AS goal_loc, cue_orientation AS cue_ort
           FROM session_event WHERE session_id = ? AND action_vector_type != 'Presession'
           ORDER BY rowid""",
        (session_id,),
    ).fetchall()
    connection.close()
    replayed = [dict(row) for row in rows]
    # this run's device commands with their session times, for comparing runs
    with open(os.path.join(case_dir, 'replay_device_log.jsonl'), 'w') as f:
        for event in record.events:
            if event['device'] not in ('pi', 'replay', 'subject'):
                f.write(json.dumps(event) + '\n')
    with open(os.path.join(case_dir, 'replay_events.csv'), 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=EVENT_COLUMNS)
        writer.writeheader()
        writer.writerows(replayed)
    print(
        f'[SIM] replayed session {case["session_id"]} ({case["session_type"]}, '
        f'{case["cue_conf"]}); recording ends at {last_time_stamp} ms'
    )
    ok = compare(recorded, replayed)
    print('[SIM] replay matches the recording' if ok else '[SIM] replay DIFFERS from the recording')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main(sys.argv[1])
