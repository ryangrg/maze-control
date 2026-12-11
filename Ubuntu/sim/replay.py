"""Replay one recorded session (a case from sim/make_case.py) and compare it with the recording.

    MAZE_CONTROL_SIM=1 QT_QPA_PLATFORM=offscreen python -m sim.replay <case folder>

The session is set up with the recorded settings and seed, the mock Pi stream replays the
recorded per-frame tracker data on blank frames, and "Place rat in starting arm" is confirmed
when the stream reaches the time the recorded session was started. Afterwards the session_event
rows the run wrote are compared with the recorded ones. Runs in real time, or as fast as the
machine allows with MAZE_CONTROL_SIM_CLOCK=frame. Refuses to run without MAZE_CONTROL_SIM=1.
"""

import csv
import json
import os
import sqlite3
import sys
import time

import sim

if not sim.enabled():
    sys.exit('Set MAZE_CONTROL_SIM=1; a replay must not run against the real rig.')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from sim import clock, pi, record
from sim.devices import FakeInstrument

sys.path.insert(0, sim.CODE_DIR)
import MazeControl_ZMQ as mzc

assert mzc.Instrument is FakeInstrument, 'the serial bus was not replaced'

program = sim.load_program()  # main_ryan, or the one MAZE_CONTROL_SIM_PROGRAM names
from PyQt5.QtCore import QEventLoop, QObject, QTimer, pyqtSlot
from PyQt5.QtWidgets import QApplication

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


def run_until(condition, timeout=None):
    """Run the Qt event loop until condition() is true (checked every millisecond) or the timeout.

    A real event loop handles queued signals at once. Polling processEvents() with short sleeps
    instead made the frame-locked clock wait up to 2 ms of real time at every step.
    """
    loop = QEventLoop()
    deadline = None if timeout is None else time.time() + timeout
    timer = QTimer()
    timer.setInterval(1)
    timer.timeout.connect(
        lambda: (condition() or (deadline is not None and time.time() >= deadline)) and loop.quit()
    )
    timer.start()
    loop.exec_()
    timer.stop()


class SessionEnder(QObject):
    """Clicks the close button and closes the program at fixed session times, so that two runs
    of one condition write the same. Doing this from run_until(), which looks every millisecond
    of real time, let the click fall a few frames earlier or later from run to run.

    frame() is connected to the session video worker's `update_coordinates` and worker_finished()
    to the control worker's `finished`; both run on the GUI thread, which the frame-locked clock
    waits for before it moves on. The button is clicked at the first frame for which
    click_when(time stamp) is true, or, without click_when, when the control worker has finished
    (after its last action vector has lowered the doors). The program is closed once the button
    has been clicked and the control worker has finished.
    """

    def __init__(self, window, click_when=None, on_click=None):
        super().__init__()
        self.window = window
        self.click_when = click_when
        self.on_click = on_click
        self.clicked = self.worker_done = self.done = False

    @pyqtSlot(str, int, int, int, int, int)
    def frame(self, status, step, time_stamp, x, y, zone):
        if not self.clicked and self.click_when is not None and self.click_when(time_stamp):
            self._click()

    @pyqtSlot()
    def worker_finished(self):
        self.worker_done = True
        if self.click_when is None and not self.clicked:
            self._click()
        else:
            self._close()

    def _click(self):
        self.clicked = True
        if self.window.state_session[0] == 1:
            if self.on_click:
                self.on_click()
            self.window.thread_close_session()  # the experimenter's close button
        self._close()

    def _close(self):
        if self.clicked and self.worker_done and not self.done:
            self.done = True
            clock.time_module().sleep(
                3.0137
            )  # session time; an odd length, so the GUI thread wakes alone
            QApplication.processEvents()  # the video worker's last signals
            self.window.close()


def compare(recorded, replayed):
    """Print how the replay's events differ from the recorded ones; return True if they agree."""
    same = True
    if len(recorded) != len(replayed):
        print(f'[SIM] recorded {len(recorded)} events, replay {len(replayed)}')
        same = False
    worst_ms = worst_frames = 0
    different = []
    for rec, rep in zip(recorded, replayed):
        fields = [name for name in EXACT if str(rec[name]) != str(rep[name])]
        if fields:
            different.append(
                (rec['act_idx'], fields, [rec[n] for n in fields], [rep[n] for n in fields])
            )
        worst_ms = max(worst_ms, abs(int(rec['time_stamp']) - int(rep['time_stamp'])))
        worst_frames = max(worst_frames, abs(int(rec['frame']) - int(rep['frame'])))
    for line in different[:10]:
        print('[SIM] differs at action vector', *line)
    compared = min(len(recorded), len(replayed))
    print(
        f'[SIM] {compared - len(different)} of {compared} events equal in {EXACT}; largest difference '
        f'in time stamp {worst_ms} ms, in frame {worst_frames}'
    )
    return same and not different


def main(case_dir):
    case_dir = os.path.abspath(case_dir)  # sim.prepare() changes the working directory
    with open(os.path.join(case_dir, 'case.json')) as f:
        case = json.load(f)
    with open(os.path.join(case_dir, 'sess_data.csv'), newline='') as f:
        recorded = list(csv.DictReader(f))
    source = pi.RecordedSource(os.path.join(case_dir, 'cord_data.csv'))
    last_time_stamp = source.last_time_stamp

    sim.prepare()
    pi.start(source)
    app = QApplication(sys.argv)
    window = program.MainWindow()
    sim.attach(window)
    window.warning_dialog = lambda message: True

    # what selecting the subject in the Subjects tab fills in
    number = case['session_number']
    window.label_subject_id_data.setText('1')
    window.label_subject_name_data.setText(case['subject_name'])
    window.label_sex_data.setText(case['sex'])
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
    assert window.session_general_info['seed'] == case['seed']

    def confirm_at_recorded_time(message):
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
        click_when=lambda time_stamp: source.extra > 0 or time_stamp >= last_time_stamp - 1000,
        on_click=lambda: record.log(
            'replay',
            'close_session_clicked',
            time_stamp=int(window.worker_trsv.session_video_offset_time),
        ),
    )
    window.worker_trsv.update_coordinates.connect(ender.frame)
    window.worker_trsc.finished.connect(ender.worker_finished)
    # the control worker then writes its files, waits 5 s and lowers the doors; then the program closes
    run_until(lambda: ender.done or (window.state_session[0] != 1 and not ender.clicked))
    if not ender.done:  # the session was not running: close as before
        run_until(lambda: window.label_state_video.text() == 'Video: Idle', timeout=30)
        run_until(lambda: False, timeout=1)
        window.close()

    connection = sqlite3.connect(sim.db_path())
    connection.row_factory = sqlite3.Row
    rows = connection.execute(
        """SELECT action_vector_idx AS act_idx, action_vector_type AS act_type, frame, time_stamp, zone,
                  x_coordinate AS x_cord, y_coordinate AS y_cord, time_duration AS time_dur,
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
        f'[SIM] replayed session {case["session_id"]} ({case["session_type"]}, {case["cue_conf"]}); '
        f'recording ends at {last_time_stamp} ms'
    )
    ok = compare(recorded, replayed)
    print('[SIM] replay matches the recording' if ok else '[SIM] replay DIFFERS from the recording')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main(sys.argv[1])
