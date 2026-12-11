"""Run one whole session with the walking rat and check what the program recorded against what
the rat did.

Run from the Ubuntu folder (frame-locked and headless for speed):
    MAZE_CONTROL_SIM=1 MAZE_CONTROL_SIM_CLOCK=frame MAZE_CONTROL_SIM_HEADLESS=1 QT_QPA_PLATFORM=offscreen \\
        python -m sim.rat_session "Fixed Cue 1" N/NE --seed 3 --errors 0.25

Add --watch (and leave out the headless and offscreen settings) to see the run in the control
program's window and the simulated room; MAZE_CONTROL_SIM_PACE=4 holds it to four times real time.

Checks: the session ran to its last action vector; the rat walked through no raised door; every
trial's error count, turns and wells visited in the program's trial file equal the rat's own
record (read from the trial table); and each trial was rewarded once, at the goal well's pump. Refuses to run without
MAZE_CONTROL_SIM=1.
"""

import argparse
import ast
import csv
import glob
import json
import os
import sqlite3
import sys

import sim

if not sim.enabled():
    sys.exit('Set MAZE_CONTROL_SIM=1; this check must not run against the real rig.')
WATCH = '--watch' in sys.argv
PLATFORM_GIVEN = os.environ.get('QT_QPA_PLATFORM')
if not WATCH:
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from sim import maze, record
from sim.rat import Rat, rat
from sim.replay import SessionEnder, run_until
from sim.tracker import subject

if WATCH and PLATFORM_GIVEN is None:
    os.environ.pop(
        'QT_QPA_PLATFORM', None
    )  # sim.replay defaults it to offscreen; a watched run needs the screen

sys.path.insert(0, sim.CODE_DIR)
program = sim.load_program()  # main_ryan, or the one MAZE_CONTROL_SIM_PROGRAM names
from PyQt5.QtWidgets import QApplication

PUMP_OF_WELL = {21: 0, 17: 1, 1: 2, 5: 3}  # action vector columns 23 to 26: NE, SE, SW, NW


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('session_type')
    parser.add_argument('cue_conf')
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument(
        '--errors', type=float, default=0.0, help='share of trials with a wrong-well visit'
    )
    parser.add_argument('--behavior', default='Landmark Guided Task')
    parser.add_argument('--last-session', default='None')
    parser.add_argument(
        '--speed', type=float, default=0.6, help="the rat's walking speed, metres per second"
    )
    parser.add_argument('--timeout', type=float, default=1800, help='seconds of real time')
    parser.add_argument('--out', help='write a JSON summary here')
    parser.add_argument(
        '--watch',
        action='store_true',
        help='show the control program and the simulated room while the session runs '
        '(set MAZE_CONTROL_SIM_CLOCK=frame and MAZE_CONTROL_SIM_PACE for the speed)',
    )
    args = parser.parse_args()

    sim.prepare()
    app = QApplication(sys.argv)
    window = program.MainWindow()
    sim.attach(window)
    if args.watch:
        window.show()
        from sim.room import RoomWindow

        room_window = RoomWindow(window)
        room_window.show()
    window.warning_dialog = lambda message: True
    window.label_subject_id_data.setText('1')
    window.label_subject_name_data.setText('SIM001')
    window.label_sex_data.setText('F')
    window.label_behavior_data.setText(args.behavior)
    window.label_last_session_data.setText(args.last_session)
    window.label_cue_conf_data.setText(args.cue_conf)
    window.label_session_type_data.setText(args.session_type)
    window.label_delay_data.setText('0')
    window.line_edit_reward_volume.setText('150')
    sim.seed = args.seed
    window.init_session_data()
    vectors = window.session_general_info['action_vector_list']

    def place_rat_and_confirm(message):
        """Stands in for the "Place rat in starting arm" dialog: put the rat where the first
        vector with a trigger zone wants it (the centre if there is none), then Ok.
        """
        first = next((int(v[1]) for v in vectors if int(v[1]) != 0), 11)
        subject.move_to(
            first if first in maze.REGION_CENTRE and first not in (1, 5, 17, 21) else 11
        )
        rat.start(window, error_rate=args.errors, seed=args.seed, speed=args.speed)
        return True

    window.run_session_dialog = place_rat_and_confirm
    window.thread_run_session(False)
    worker = window.worker_trsc
    closer = SessionEnder(window)  # clicks the close button once the control worker has finished
    worker.finished.connect(closer.worker_finished)
    session_id = window.session_general_info['session_id']
    run_until(lambda: not worker.thread_open_session, timeout=args.timeout)
    finished = not worker.thread_open_session
    reached, count = worker.action_idx, len(worker.action_vector_list)
    elapsed, time_limit = program.time.time() - worker.time_start, worker.time_limit
    # the program ends a session at the first ITI after its time limit; that is not a fault
    ended_by = (
        'time budget'
        if not finished
        else 'last action vector'
        if reached == count
        else 'time limit'
        if elapsed > time_limit
        else 'unknown'
    )
    path_to_dir = worker.path_to_dir
    if (
        finished
    ):  # the worker writes its files, waits 5 s and lowers the doors; then the closer ends the run
        run_until(lambda: closer.done, timeout=120)
    if not closer.done:  # out of time budget, or the worker never signalled its end
        worker.finished.disconnect(closer.worker_finished)
        window.thread_close_session()
        run_until(lambda: window.label_state_video.text() == 'Video: Idle', timeout=30)
        run_until(lambda: False, timeout=1)
        window.close()

    problems = []
    if not finished:
        problems.append(f'the session stopped at action vector {reached} of {count} (time budget)')
    elif ended_by == 'unknown':
        problems.append(
            f'the session ended at action vector {reached} of {count} before its time limit'
        )
    if rat.crossings:
        problems.append(
            f'the rat walked through {len(rat.crossings)} raised doors: {rat.crossings[:3]}'
        )

    # The trial table is the record checked. The trial file's wells-visited column is not usable:
    # every row holds the same list object, so all rows show the last trial's wells (to-do T48).
    connection = sqlite3.connect(sim.db_path())
    rows = connection.execute(
        """SELECT errors, turn_1, turn_2, goal_zones_visited FROM trial
                                 WHERE session_id = ? ORDER BY trial_number""",
        (session_id,),
    ).fetchall()
    connection.close()
    trial_files = glob.glob(os.path.join(path_to_dir, '*trial_data*.csv'))
    if trial_files:
        with open(trial_files[0], newline='') as f:
            file_rows = list(csv.reader(f))[1:]
        if [int(row[5]) for row in file_rows] != [int(row[0]) for row in rows]:
            problems.append('the trial file and the trial table disagree on the error counts')
    else:
        problems.append('no trial file was written')
    exposure = args.session_type == 'Exposure'
    if not exposure:
        if len(rows) != len([entry for entry in rat.ledger if entry['action_idx'] < reached]):
            problems.append(
                f'{len(rows)} trials in the trial file, {len(rat.ledger)} run by the rat'
            )
        for row, entry in zip(rows, rat.ledger):
            errors, turns, visited = (
                int(row[0]),
                [row[1], row[2]],
                [int(z) for z in ast.literal_eval(row[3])],
            )
            want_turns = Rat.expected_turns(entry)
            want_visited = entry['wrong'] + [entry['goal']]
            if errors != len(entry['wrong']) or turns != want_turns or visited != want_visited:
                problems.append(
                    f'trial {entry["trial"]} (start {entry["start_arm"]}, goal {entry["goal"]}): program '
                    f'scored errors {errors}, turns {turns}, wells {visited}; the rat made '
                    f'{len(entry["wrong"])} errors, turns {want_turns}, wells {want_visited}'
                )

    rewards = [
        e
        for e in record.events
        if e['device'].startswith('pump')
        and e['command'] == 'write_registers'
        and e['register'] == 0
    ]
    if not exposure:
        want = [
            PUMP_OF_WELL[entry['goal']] for entry in rat.ledger if entry['action_idx'] < reached
        ]
        got = [int(e['device'][5:-1]) for e in rewards]
        if got != want[: len(got)] or len(got) < len(rows):
            problems.append(f'rewards at pumps {got}, expected {want}')

    summary = {
        'program': program.__name__,
        'session_type': args.session_type,
        'cue_conf': args.cue_conf,
        'seed': args.seed,
        'error_rate': args.errors,
        'speed': args.speed,
        'action_vectors': count,
        'reached': reached,
        'ended_by': ended_by,
        'time_limit': time_limit,
        'trials': len(rows),
        'rewards': len(rewards),
        'trials_with_errors': sum(1 for entry in rat.ledger if entry['wrong']),
        'session_seconds': round(record.now(), 1),
        'problems': problems,
    }
    if args.out:  # with the rat's own record of each trial, for later analysis
        with open(args.out, 'w') as f:
            json.dump({**summary, 'ledger': rat.ledger, 'door_crossings': rat.crossings}, f)
    print('[SIM] ' + json.dumps(summary))
    print('[SIM] rat session passed' if not problems else '[SIM] rat session FAILED')
    sys.exit(0 if not problems else 1)


if __name__ == '__main__':
    main()
