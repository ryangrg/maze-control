"""Run the walking rat over a list of conditions, several sessions side by side.

    python -m sim.rat_batch <output folder> [--workers 5] [--only "<session type>"]

Each condition is one whole session (sim/rat_session.py), headless on the frame-locked clock,
in its own scratch folder <output folder>/<run name>/ (database, device log, session files) with
its summary in <output folder>/<run name>.json, its printed output in <run name>.log and a
capture of everything it wrote in <output folder>/captures/<run name>/ (sim/capture.py). Two
batches are compared with `python -m sim.capture compare <folder A>/captures <folder B>/captures`.
A run whose summary and capture exist is skipped, so an interrupted batch can be started again.
Progress is one line per finished run in <output folder>/progress.txt. Linux only: each worker
gets its own loopback address (MAZE_CONTROL_SIM_INSTANCE).

The conditions: every session type below with each of the four cue and goal pairings, as
  - a perfect rat
  - a rat that errs on a quarter of the trials, twice with different seeds
  - a rat that errs on most trials, so that criteria are missed
  - a slow perfect rat, so that the session meets its time limit
"""

import argparse
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Iterator

from sim import capture

# session type -> the "last session" the program is told (it sets the session number)
SESSION_TYPES = {
    'Exposure': 'None',
    'Fixed Cue 1': '2',
    'Fixed Cue 2a': '8',
    'Fixed Cue Rotate': '9',
    'Fixed No Cue': '4',
    'Fixed Cue Switch': '13',
    'Dark Train': '3',
    'Dark Detour': '7',
    'Dark Detour No Cue': '3',
    'Dark Reverse': '7',
    'Rotate Train': '3',
    'Rotate Detour': '8',
    'Rotate Detour Moving': '6',
    'Rotate Reverse': '10',
    'Fixed Cue 1 Twist': '2',
    'Fixed No Cue Twist': '23',
    'Fixed Cue Rotate Twist': '24',
    'Fixed Cue Novel Route Twist': '3',
    'Fixed Cue Switch Twist': '11',
}
if os.environ.get('MAZE_CONTROL_SIM_PROGRAM') == 'main_2s2c_v2':
    # only the new program has this type (to-do T3). main_ryan is frozen without it
    SESSION_TYPES['Fixed Cue On-Off Imaging'] = '3'
PAIRINGS = ['N/NE', 'N/SE', 'N/SW', 'N/NW']
# name, share of trials with a mistake, walking speed (m/s), seed
RATS = [
    ('perfect', 0.0, 0.6, 1),
    ('errs25a', 0.25, 0.6, 2),
    ('errs25b', 0.25, 0.6, 3),
    ('errs70', 0.7, 0.6, 4),
    ('slow', 0.0, 0.2, 5),
]


# One condition: run name, session type, cue and goal pairing, last session, share of trials
# with a mistake, walking speed (m/s), seed
Condition = tuple[str, str, str, str, float, float, int]


def conditions(only: str | None = None) -> Iterator[Condition]:
    """Yield every condition of the batch, in a fixed order.

    The order is session type (as in SESSION_TYPES), then pairing, then rat. Exposure sessions
    are not run with the erring rats, because Exposure has no wrong wells.

    Args:
        only: A session type. When given, only its conditions are yielded.

    Yields:
        One tuple per condition: the run name (session type, pairing and rat name joined with
        two underscores, used for the run's files), the session type, the cue and goal pairing,
        the "last session" the program is told, the share of trials with a mistake, the rat's
        walking speed in metres per second, and the seed.
    """
    for session_type, last_session in SESSION_TYPES.items():
        if only and session_type != only:
            continue
        for pairing in PAIRINGS:
            for name, errors, speed, seed in RATS:
                if session_type == 'Exposure' and name.startswith('errs'):
                    continue  # Exposure has no wrong wells
                run = f'{session_type.replace(" ", "_")}__{pairing.replace("/", "-")}__{name}'
                yield run, session_type, pairing, last_session, errors, speed, seed


def work(instance: int, jobs: queue.Queue[Condition], out: str, lock: threading.Lock) -> None:
    """Run conditions from the queue one after another until the queue is empty.

    Each condition is run as a separate process (python -m sim.rat_session) at low priority,
    headless on the frame-locked clock, with a time budget of 2400 seconds of real time. Its
    scratch folder from an earlier, interrupted try is deleted first. Afterwards the run is
    captured (sim/capture.py) and one line is added to progress.txt.

    Args:
        instance: This worker's MAZE_CONTROL_SIM_INSTANCE number, which gives its runs their
            own loopback address.
        jobs: The conditions still to run, shared by all workers.
        out: The batch's output folder, as an absolute path.
        lock: Held while a line is written to progress.txt, which all workers share.
    """
    while True:
        try:
            run, session_type, pairing, last_session, errors, speed, seed = jobs.get_nowait()
        except queue.Empty:
            return
        summary_path = os.path.join(out, run + '.json')
        environment = dict(
            os.environ,
            MAZE_CONTROL_SIM='1',
            MAZE_CONTROL_SIM_CLOCK='frame',
            MAZE_CONTROL_SIM_HEADLESS='1',
            QT_QPA_PLATFORM='offscreen',
            OMP_NUM_THREADS='1',
            MAZE_CONTROL_SIM_INSTANCE=str(instance),
            MAZE_CONTROL_SIM_DIR=os.path.join(out, run),
        )
        started = time.time()
        shutil.rmtree(os.path.join(out, run), ignore_errors=True)  # an earlier, interrupted try
        with open(os.path.join(out, run + '.log'), 'w') as log:
            code = subprocess.call(  # noqa: S603 the harness's own module, no shell
                [
                    sys.executable,
                    '-u',
                    '-m',
                    'sim.rat_session',
                    session_type,
                    pairing,
                    '--seed',
                    str(seed),
                    '--errors',
                    str(errors),
                    '--speed',
                    str(speed),
                    '--last-session',
                    last_session,
                    '--timeout',
                    '2400',
                    '--out',
                    summary_path,
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
                env=environment,
                preexec_fn=lambda: os.nice(15),
            )
        try:
            with open(summary_path) as f:
                summary = json.load(f)
            text = (
                f'{summary["reached"]}/{summary["action_vectors"]} trials={summary["trials"]} '
                f'errs={summary["trials_with_errors"]} end={summary["ended_by"]} '
                f'problems={len(summary["problems"])}'
            )
            capture.make(os.path.join(out, run), os.path.join(out, 'captures', run))
        except (OSError, ValueError, KeyError) as problem:
            text = f'NO SUMMARY OR CAPTURE (crashed or timed out): {problem!r}'
        with lock, open(os.path.join(out, 'progress.txt'), 'a') as f:
            f.write(f'{run} | rc={code} | {time.time() - started:.0f}s | {text}\n')


def main() -> None:
    """Read the command line, queue the conditions not yet done and run them on worker threads.

    A condition counts as done when its summary and its capture's MANIFEST.json exist. When all
    workers have ended, the line DONE is added to progress.txt.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument('out')
    parser.add_argument('--workers', type=int, default=5)
    parser.add_argument('--only', help='run one session type')
    parser.add_argument(
        '--names',
        help='a file of run names (first word of each line, as in progress.txt); '
        'only these are run',
    )
    parser.add_argument(
        '--first-instance',
        type=int,
        default=1,
        help='first MAZE_CONTROL_SIM_INSTANCE number; give batches that run at the same '
        'time ranges that do not overlap',
    )
    args = parser.parse_args()
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    jobs: queue.Queue[Condition] = queue.Queue()
    total = 0
    names: set[str] | None = None
    if args.names:
        with open(args.names) as f:
            names = {line.split()[0] for line in f if line.strip()}
    for condition in conditions(args.only):
        if names is not None and condition[0] not in names:
            continue
        total += 1
        if not (
            os.path.exists(os.path.join(out, condition[0] + '.json'))
            and os.path.exists(os.path.join(out, 'captures', condition[0], 'MANIFEST.json'))
        ):
            jobs.put(condition)
    print(f'{total} conditions, {jobs.qsize()} to run, {args.workers} at a time')
    lock = threading.Lock()
    threads = [
        threading.Thread(target=work, args=(instance, jobs, out, lock))
        for instance in range(args.first_instance, args.first_instance + args.workers)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    with open(os.path.join(out, 'progress.txt'), 'a') as f:
        f.write('DONE\n')


if __name__ == '__main__':
    main()
