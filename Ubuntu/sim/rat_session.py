r"""Run one whole session with the walking rat and check the program's record of the session.

What the program recorded is checked against what the rat did.

Run from the Ubuntu folder (frame-locked and headless for speed):
    MAZE_CONTROL_SIM=1 MAZE_CONTROL_SIM_CLOCK=frame MAZE_CONTROL_SIM_HEADLESS=1 \
        QT_QPA_PLATFORM=offscreen \
        python -m sim.rat_session "Fixed Cue 1" N/NE --seed 3 --errors 0.25

Add --watch (and leave out the headless and offscreen settings) to see the run in the control
program's window and the simulated room. MAZE_CONTROL_SIM_PACE=4 holds it to four times real
time.

The checks are:
  - the session ran to its last action vector
  - the rat walked through no raised door
  - every trial's error count, turns and wells visited in the program's trial file equal the
    rat's own record (read from the trial table)
  - each trial was rewarded once, at the goal well's pump
  - in a Fixed Cue On-Off session, the cue goes off after the trial that meets the criterion,
    stays off, and is never off before that

One line with a JSON summary is printed, and the exit status is 0 when every check passed and
1 otherwise. Refuses to run without MAZE_CONTROL_SIM=1.
"""

import argparse
import ast
import csv
import glob
import json
import os
import random
import sqlite3
import sys
from typing import Any

import sim

if not sim.enabled():
    sys.exit('Set MAZE_CONTROL_SIM=1; this check must not run against the real rig.')
WATCH = '--watch' in sys.argv
PLATFORM_GIVEN = os.environ.get('QT_QPA_PLATFORM')
if not WATCH:
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from sim import maze, record, vectors  # noqa: E402 (after the simulation guard above)
from sim.rat import Rat, rat  # noqa: E402 (after the simulation guard above)
from sim.replay import SessionEnder, run_until  # noqa: E402 (after the simulation guard above)
from sim.tracker import subject  # noqa: E402 (after the simulation guard above)

if WATCH and PLATFORM_GIVEN is None:
    # sim.replay defaults it to offscreen, and a watched run needs the screen
    os.environ.pop('QT_QPA_PLATFORM', None)

sys.path.insert(0, sim.CODE_DIR)
# main_ryan, or the one MAZE_CONTROL_SIM_PROGRAM names
program: Any = sim.load_program()
from PyQt5.QtWidgets import QApplication  # noqa: E402 (Qt is loaded after the platform is set)

PUMP_OF_WELL = {21: 0, 17: 1, 1: 2, 5: 3}  # action vector columns 23 to 26: NE, SE, SW, NW
CENTRE_ZONE = 11  # the zone at the middle of the maze
WELL_ZONES = (1, 5, 17, 21)  # the zones of the four reward wells
BLANK_DISPLAY = '1'  # the display command that turns the cue off
CUE_OFF_TYPE = 'Fixed Cue On-Off Imaging'
CUE_OFF_FIRST_TRIAL = 16  # the criterion is first checked after this trial
CUE_OFF_WINDOW = 8  # the criterion looks at this many last trials
CUE_OFF_PERFECT = 7  # and wants at least this many of them without an error
# Session types whose goal moves to the opposite corner for the rest of the session, at the
# first ITI after this many trials, whatever the rat's score
GOAL_SWITCH_TYPES = ('Fixed Cue Switch', 'Fixed Cue Switch Twist', 'Dark Reverse', 'Rotate Reverse')
GOAL_SWITCH_AFTER_TRIAL = 16
OPPOSITE = 2  # steps round the four wells to the opposite corner
TRIAL_FILE_ERRORS = 5  # column of the error count in the program's trial file

START_UP_TIMEOUT = 30  # real seconds to wait for the program's start-up commands


def _parse_arguments() -> argparse.Namespace:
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
    return parser.parse_args()


def _run_problems(finished: bool, ended_by: str, reached: int, count: int) -> list[str]:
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
    return problems


def _check_trials(
    session_id: int, path_to_dir: str, exposure: bool, reached: int, problems: list[str]
) -> list[Any]:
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
        if [int(row[TRIAL_FILE_ERRORS]) for row in file_rows] != [int(row[0]) for row in rows]:
            problems.append('the trial file and the trial table disagree on the error counts')
    else:
        problems.append('no trial file was written')
    if not exposure:
        if len(rows) != len([entry for entry in rat.ledger if entry['action_idx'] < reached]):
            problems.append(
                f'{len(rows)} trials in the trial file, {len(rat.ledger)} run by the rat'
            )
        for row, entry in zip(rows, rat.ledger, strict=False):
            errors, turns, visited = (
                int(row[0]),
                [row[1], row[2]],
                [int(z) for z in ast.literal_eval(row[3])],
            )
            want_turns = Rat.expected_turns(entry)
            want_visited = entry['wrong'] + [entry['goal']]
            if errors != len(entry['wrong']) or turns != want_turns or visited != want_visited:
                problems.append(
                    f'trial {entry["trial"]} (start {entry["start_arm"]}, goal {entry["goal"]}): '
                    f'program scored errors {errors}, turns {turns}, wells {visited}; '
                    f'the rat made {len(entry["wrong"])} errors, turns {want_turns}, '
                    f'wells {want_visited}'
                )
    return rows


def _check_rewards(
    exposure: bool, reached: int, rows: list[Any], problems: list[str]
) -> list[dict[str, Any]]:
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
    return rewards


def _planned_pumps(action_vectors: list[Any]) -> list[int]:
    """Return the goal pump of each trial as the session was planned, before it runs."""
    return [
        [int(flag) for flag in vector[vectors.PUMPS]].index(1)
        for vector in action_vectors
        if int(vector[vectors.TYPE]) == vectors.TRIAL
    ]


def _check_goals(
    session_type: str, planned: list[int], rewards: list[dict[str, Any]], problems: list[str]
) -> int | None:
    """Check each reward against the session's plan, not against what the rat was shown.

    The rat reads its goal from the program's current action vectors, so a goal that the
    program moved at the wrong trial, or moved in a session type that has no switch, would
    pass the reward check. Here the goals come from the plan made before the run.

    Returns:
        The trial after which the goal must move, or None for a type without a switch.
    """
    switch = GOAL_SWITCH_AFTER_TRIAL if session_type in GOAL_SWITCH_TYPES else None
    want = [
        (pump + OPPOSITE) % len(PUMP_OF_WELL) if switch is not None and trial >= switch else pump
        for trial, pump in enumerate(planned)
    ]
    got = [int(e['device'][5:-1]) for e in rewards]
    wrong = [trial + 1 for trial, pump in enumerate(got) if pump != want[trial]]
    if wrong:
        problems.append(
            f'rewards differ from the plan (switch after trial {switch}) at trials {wrong[:8]}'
        )
    return switch if switch is not None and len(got) > switch else None


def _criterion_trial() -> int | None:
    """Return the number of the trial after which the cue goes off, worked out from the rat."""
    perfect = [not entry['wrong'] for entry in rat.ledger]
    for trial in range(CUE_OFF_FIRST_TRIAL, len(perfect)):  # the last trial has no ITI after it
        if sum(perfect[trial - CUE_OFF_WINDOW : trial]) >= CUE_OFF_PERFECT:
            return trial
    return None


def _check_cue_off(rewards: list[dict[str, Any]], problems: list[str]) -> int | None:
    criterion = _criterion_trial()
    # a trial ends with its reward, and the cue commands that follow belong to the next ITI
    switch = rewards[criterion - 1]['t'] if criterion is not None else float('inf')
    end = rewards[-1]['t']  # later commands belong to the end of the session
    sent = [
        (e['t'], e['value'])
        for e in record.events
        if e['device'] == 'display' and e['command'] == 'send' and e['t'] <= end
    ]
    first_on = next((t for t, value in sent if value != BLANK_DISPLAY), end)
    early = [t for t, value in sent if value == BLANK_DISPLAY and first_on < t <= switch]
    late = [t for t, value in sent if value != BLANK_DISPLAY and t > switch]
    if early:
        problems.append(f'the cue went off before the criterion, at {early[:3]} s')
    if late:
        problems.append(f'the cue came on after the criterion, at {late[:3]} s')
    if criterion is not None and not any(v == BLANK_DISPLAY and t > switch for t, v in sent):
        problems.append(f'the cue did not go off after trial {criterion}')
    return criterion


def main() -> None:
    """Run the session named on the command line, check it, print the summary and exit.

    The program's window is filled in as selecting a subject would fill it, the session is
    started with the given seed, and the walking rat is started when the program asks for the
    rat to be placed. The session runs until the control worker ends it or until --timeout
    seconds of real time have passed. Then the program is closed and its trial table, trial
    file and reward commands are checked against the rat's own record. Never returns: it ends
    with sys.exit(), status 0 when there are no problems and 1 otherwise.
    """
    args = _parse_arguments()

    sim.prepare()
    # held in a variable so that the application object lives until main() ends
    _app = QApplication(sys.argv)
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
    if hasattr(window, 'label_behavior_data'):  # main_2s2c_v2 has no behavior to set (T46)
        window.label_behavior_data.setText(args.behavior)
    window.label_last_session_data.setText(args.last_session)
    window.label_cue_conf_data.setText(args.cue_conf)
    window.label_session_type_data.setText(args.session_type)
    window.label_delay_data.setText('0')
    window.line_edit_reward_volume.setText('150')
    sim.seed = args.seed
    # The program seeds Python's random generator from the session's seed only when it draws
    # start and goal pairs. An Exposure session draws its time-outs without that, so seed here
    # as well, or no two Exposure runs would be the same.
    random.seed(args.seed)
    window.init_session_data()
    action_vectors = window.session_general_info['action_vector_list']
    planned = _planned_pumps(action_vectors)

    def place_rat_and_confirm(message: str) -> bool:
        """Stands in for the "Place rat in starting arm" dialog.

        Puts the rat where the first vector with a trigger zone wants it (the centre if there
        is none), then answers Ok.
        """
        first = next(
            (
                int(v[vectors.TRIGGER_ZONE])
                for v in action_vectors
                if int(v[vectors.TRIGGER_ZONE]) != 0
            ),
            CENTRE_ZONE,
        )
        subject.move_to(
            first if first in maze.REGION_CENTRE and first not in WELL_ZONES else CENTRE_ZONE
        )
        rat.start(window, error_rate=args.errors, seed=args.seed, speed=args.speed)
        return True

    window.run_session_dialog = place_rat_and_confirm
    # An Imaging session pauses at its end until someone presses Ok. Answer at once.
    window.pause_session_dialog = lambda: None
    # The program sends commands of its own when it starts (lights off and, a moment later,
    # the displays). The session is started only once they are out. Otherwise chance decides
    # whether it starts before or after them, and with it every time in the device log.
    queues: list[Any] = [
        getattr(window, name) for name in ('display_queue', 'modbus_bus') if hasattr(window, name)
    ]
    queues = [q for q in queues if hasattr(q, 'finish')]
    run_until(lambda: all(q.finish(0) for q in queues), timeout=START_UP_TIMEOUT)
    window.thread_run_session(False)
    worker = window.worker_trsc
    closer = SessionEnder(window)  # clicks the close button once the control worker has finished
    worker.finished.connect(closer.worker_finished)
    session_id = window.session_general_info['session_id']
    run_until(lambda: not worker.thread_open_session, timeout=args.timeout)
    finished = not worker.thread_open_session
    reached, count = worker.action_idx, len(worker.action_vector_list)
    elapsed, time_limit = program.time.time() - worker.time_start, worker.time_limit
    # the program ends a session at the first ITI after its time limit, and that is not a fault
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
    if finished:
        # the worker writes its files, waits 5 s and lowers the doors. Then the closer ends the run
        run_until(lambda: closer.done, timeout=120)
    if not closer.done:  # out of time budget, or the worker never signalled its end
        worker.finished.disconnect(closer.worker_finished)
        window.thread_close_session()
        run_until(lambda: window.label_state_video.text() == 'Video: Idle', timeout=30)
        run_until(lambda: False, timeout=1)
        window.close()

    problems = _run_problems(finished, ended_by, reached, count)
    exposure = args.session_type == 'Exposure'
    rows = _check_trials(session_id, path_to_dir, exposure, reached, problems)
    rewards = _check_rewards(exposure, reached, rows, problems)
    cue_off: dict[str, int | None] = {}
    if args.session_type == CUE_OFF_TYPE:
        cue_off['cue_off_after_trial'] = _check_cue_off(rewards, problems)
    if not exposure:
        cue_off['goal_switch_after_trial'] = _check_goals(
            args.session_type, planned, rewards, problems
        )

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
        **cue_off,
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
