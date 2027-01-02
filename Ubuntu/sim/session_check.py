"""Headless check that a session runs in SIL mode.

The simulated tracker drives the real session control worker through the first trials of a
Fixed Cue 1 session.

Run from the Ubuntu folder:
    MAZE_CONTROL_SIM=1 QT_QPA_PLATFORM=offscreen python -m sim.session_check
The subject here goes to whichever zone the pending action vector waits for; at a trial start
it then steps back into the start arm, which is what releases the trial. Refuses to run without
MAZE_CONTROL_SIM=1.
"""

import collections
import os
import sqlite3
import sys
import time
from typing import Any

import sim

if not sim.enabled():
    sys.exit('Set MAZE_CONTROL_SIM=1; this check must not run against the real rig.')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from sim import record
from sim.devices import FakeInstrument
from sim.tracker import subject

sys.path.insert(0, sim.CODE_DIR)

program: Any = sim.load_program()  # main_ryan, or the one MAZE_CONTROL_SIM_PROGRAM names
assert getattr(program, 'modbus', program.mzc).Instrument is FakeInstrument, (
    'the serial bus was not replaced'
)
from PyQt5.QtWidgets import QApplication  # noqa: E402 (Qt is loaded after the simulation guard and the program)

# Two complete trials (pretrial, trial start, trial, ITI, twice). The ITI that follows needs a
# subject that walks a path toward the next start arm, which the scripted subject (T31) will do.
ACTION_VECTORS_TO_RUN = 8
TIME_BUDGET = 180  # seconds of real time
# Trial start (action type 3) waits for the arm's end zone, then for the arm zone next to it
START_ARM_OF_END_ZONE = {9: 10, 3: 7, 13: 12, 19: 15}
# Reward zone -> the start-arm zones the ITI treats as near it (run_action_vector, "Proximal start")
ARMS_NEXT_TO_REWARD_ZONE = {5: (12, 7), 21: (15, 12), 17: (10, 15), 1: (7, 10)}


def pump(app: QApplication, seconds: float) -> None:
    """Keep the GUI thread handling its events for a while.

    Args:
        app: The Qt application.
        seconds: How long to go on, in seconds of real time.
    """
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.01)


def check_session_info(path_to_dir: str, info: dict[str, Any]) -> None:
    """Check that the session data file rebuilds the session's plan.

    Args:
        path_to_dir: The session's data folder.
        info: The program's session information.
    """
    from mazecontrol import pairs, session_info

    found = [name for name in os.listdir(path_to_dir) if session_info.NAME_PART in name]
    assert len(found) == 1 and found[0].endswith('.json'), found
    saved = session_info.read(os.path.join(path_to_dir, found[0]))
    assert saved['format'] == session_info.FORMAT and saved['program'] == 'main_2s2c_v2'
    for key in ('seed', 'session_type', 'cue_conf', 'subject_name', 'session_id', 'reward_volume'):
        assert saved[key] == info[key], (key, saved[key], info[key])
    # the saved seed, session type and cue configuration give the saved pairs again
    rebuilt = pairs.generate(saved['seed'], saved['session_type'], saved['cue_conf'])
    assert rebuilt is not None
    assert [list(pair) for pair in rebuilt] == saved['start_goal_pairs']
    assert len(saved['action_vectors']) == len(saved['action_vectors_readable']) > 0
    assert len(saved['action_vector_header']) == len(saved['action_vectors_readable'][0])
    print(
        f'[SIM] session data file {found[0]}: seed {saved["seed"]} rebuilds its '
        f'{len(rebuilt)} pairs; {len(saved["action_vectors"])} action vectors saved'
    )


def main() -> None:
    """Run the first two trials of a Fixed Cue 1 session and check what the program did.

    The subject is moved to whichever zone the pending action vector waits for. Afterwards the
    recorded device commands, the session_event rows and the session files are checked. Any
    failed assertion ends the check. TIME_BUDGET and the other waits are in real time.
    """
    sim.prepare()
    app = QApplication(sys.argv)
    window = program.MainWindow()
    sim.attach(window)
    # the two dialogs that would wait for a click
    window.run_session_dialog = lambda message: True
    window.warning_dialog = lambda message: True

    # what selecting a subject in the Subjects tab fills in
    window.label_subject_id_data.setText('1')
    window.label_subject_name_data.setText('SIM001')
    window.label_sex_data.setText('F')
    if hasattr(window, 'label_behavior_data'):  # main_2s2c_v2 has no behavior to set (T46)
        window.label_behavior_data.setText('Landmark Guided Task')
    window.label_last_session_data.setText('None')
    window.label_cue_conf_data.setText('N/NE')
    window.label_session_type_data.setText('Fixed Cue 1')
    window.label_delay_data.setText('0')
    window.line_edit_reward_volume.setText('150')
    # Pick the first seed whose first ITI is the simple case: the second trial starts from an arm
    # next to the first reward, so the ITI does not wait for the subject to walk a longer path.
    for sim.seed in range(1, 200):
        window.init_session_data()
        vectors = window.session_general_info['action_vector_list']
        reward_zone, next_start_arm = vectors[3][1], vectors[5][1]
        if next_start_arm in ARMS_NEXT_TO_REWARD_ZONE[reward_zone]:
            break
    assert window.session_general_info['seed'] == sim.seed
    print(f'[SIM] session seed {sim.seed}')

    window.thread_run_session(False)
    worker = window.worker_trsc
    deadline = time.time() + TIME_BUDGET
    arrived = {}  # action vector index -> when the subject reached its trigger zone
    while (
        worker.action_idx < ACTION_VECTORS_TO_RUN
        and worker.thread_open_session
        and time.time() < deadline
    ):
        index = worker.action_idx
        action_vector = worker.action_vector_list[index]
        target = int(action_vector[1])
        if index not in arrived:
            arrived[index] = time.time()
        elif (
            action_vector[0] == 3
            and target in START_ARM_OF_END_ZONE
            and time.time() - arrived[index] > 1
        ):
            target = START_ARM_OF_END_ZONE[target]
        if target != 0 and target != subject.zone:  # trigger zone 0: nothing to wait for
            subject.move_to(target)
        pump(app, 0.05)
    reached = worker.action_idx
    path_to_dir = worker.path_to_dir
    session_id = window.session_general_info['session_id']
    window.thread_close_session()
    pump(app, 3)
    window.close()

    counts = collections.Counter(e['device'].split('[')[0] for e in record.events)
    connection = sqlite3.connect(sim.db_path())
    events = connection.execute(
        'SELECT COUNT(*) FROM session_event WHERE session_id = ?', (session_id,)
    ).fetchone()[0]
    connection.close()
    print(f'[SIM] reached action vector {reached}; commands by device: {dict(counts)}')
    print(f'[SIM] session_event rows: {events}; session files: {sorted(os.listdir(path_to_dir))}')
    assert reached >= ACTION_VECTORS_TO_RUN, (
        'the session did not advance far enough in the time budget'
    )
    assert path_to_dir.startswith(sim.data_dir())
    assert counts['actuator'] > 0 and counts['pump'] > 0 and counts['sound'] > 0
    assert counts['pump'] == 2, 'expected one reward per trial'
    assert events >= ACTION_VECTORS_TO_RUN - 1
    assert any('cord_data' in name for name in os.listdir(path_to_dir))
    if hasattr(program, 'session_info'):  # main_ryan is frozen and writes no session data file
        check_session_info(path_to_dir, window.session_general_info)
    print('[SIM] session check passed')


if __name__ == '__main__':
    main()
