"""Build a replay case from one recorded session (runs where the recorded data is).

    python -m sim.make_case <session_id>
        --processed <folder with sessions.parquet, subjects.parquet>
        --session-dir <the session's raw data folder> --out <cases folder>

Writes <cases folder>/<session_id>/ with case.json (the settings the session was run with, its
seed and the time the session was started), cord_data.csv (the per-frame tracker data, which
the mock Pi stream replays) and sess_data.csv (the recorded session events, which the replay is
compared with). Needs pandas and no GUI. The recorded data is not part of this repository.
"""

import argparse
import glob
import json
import os
import shutil

import pandas as pd  # type: ignore[import-untyped]  # the checks run without pandas-stubs


def main() -> None:
    """Read the command line, then write the case folder for one recorded session.

    The time at which the session was started (ok_time_stamp, milliseconds of session time) is
    worked out from the first event row, because the moment itself was not logged.
    """
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('session_id', type=int)
    parser.add_argument('--processed', required=True)
    parser.add_argument('--session-dir', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--behavior', default='Landmark Guided Task')
    parser.add_argument('--delay', type=int, default=0)
    parser.add_argument('--reward-volume', type=int, default=150)
    args = parser.parse_args()

    sessions = pd.read_parquet(os.path.join(args.processed, 'sessions.parquet'))
    subjects = pd.read_parquet(os.path.join(args.processed, 'subjects.parquet'))
    session = sessions[sessions.session_id == args.session_id].iloc[0]
    subject = subjects[subjects.subject_id == session.subject_id].iloc[0]

    cord_csv = glob.glob(os.path.join(args.session_dir, '*cord_data*.csv'))
    sess_csv = glob.glob(os.path.join(args.session_dir, '*sess_data*.csv'))
    if len(cord_csv) != 1 or len(sess_csv) != 1:
        raise SystemExit('expected one cord_data and one sess_data CSV')
    events = pd.read_csv(sess_csv[0])
    if not (events.session_id == args.session_id).all():
        raise SystemExit('the session folder is not this session')
    # The control worker started when "Place rat in starting arm" was confirmed, which was not
    # logged. The first event row ends at time_stamp and lasted time_dur, both known.
    first = events.iloc[0]
    ok_time_stamp = int(round(first.time_stamp - first.time_dur * 1000))

    case = {
        'session_id': int(session.session_id),
        'subject_name': str(subject['name']),
        'sex': str(subject.sex),
        'behavior': args.behavior,
        'cue_conf': str(session.cue_conf),
        'session_type': str(session.session_type),
        'session_number': str(session.session_number),
        'seed': int(session.seed),
        'delay': args.delay,
        'reward_volume': args.reward_volume,
        'ok_time_stamp': ok_time_stamp,
        'recorded_date': str(session.date),
    }
    out_dir = os.path.join(args.out, str(args.session_id))
    os.makedirs(out_dir, exist_ok=True)
    shutil.copyfile(cord_csv[0], os.path.join(out_dir, 'cord_data.csv'))
    shutil.copyfile(sess_csv[0], os.path.join(out_dir, 'sess_data.csv'))
    with open(os.path.join(out_dir, 'case.json'), 'w') as f:
        json.dump(case, f, indent=4)
    print(f'wrote {out_dir}: {case}')


if __name__ == '__main__':
    main()
