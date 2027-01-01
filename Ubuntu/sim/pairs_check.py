"""Check that every session type still gets the start-and-goal pairs it always got.

    python -m sim.pairs_check            compare mazecontrol/pairs.py with the recorded digest
    python -m sim.pairs_check --record   record the digest again (only after a wanted change)

mazecontrol/pairs.py builds a session's pairs from its seed. A change to that module must
not change any session, so this check calls pairs.generate() for every session type, each of
the four cue and goal orientations and a range of seeds, and compares a hash of the results
with sim/assets/pairs_digest.json, which was recorded from the builders as they were in
main_2s2c_v2.py before they moved (T83 in Docs/refactor_todo.md).

It covers the session types that the reference sessions of sim.rat_batch do not run (the
Diff LGT and Imaging types). It needs no window, no rig and no simulated mode.

Some builders try shuffles until one passes their rules, and for some seeds that takes very
long. A call is therefore stopped after DRAW_LIMIT random draws and counted as 'gave up'.
Two builders that draw the same numbers in the same order give up at the same place, so the
comparison still holds.
"""

import argparse
import hashlib
import json
import logging
import os
import sys
from collections.abc import Callable
from typing import Any

from mazecontrol import pairs

DIGEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'pairs_digest.json')
SEEDS = 12
DRAW_LIMIT = 20000  # random draws after which one call is stopped
ORIENTATIONS = ('N/NE', 'N/SE', 'N/SW', 'N/NW')
GOALS = (None, 'Northeast', 'Southwest')  # for the 'predetour' type
# Every name that generate() tests for, and three that it does not know.
SESSION_TYPES = (
    'x Fixed LGT',
    'x Fixed',
    'x Fixed Switch 1',
    'x Fixed Switch N',
    'Rotating LGT 2',
    'Rotating LGT 4A',
    'Rotating LGT 4B',
    'Diff LGT 1',
    'Diff LGT Cue ITI 1',
    'Diff LGT 2a',
    'Diff LGT 2b',
    'Diff LGT 3a',
    'Diff LGT 3b',
    'Diff LGT 4',
    'Diff LGT Switch',
    'Diff LGT Cue Delay',
    'Diff LGT All Cue Delay',
    'Diff LGT Split Cue Delay',
    'Diff LGT Cue Delay 1a',
    'Diff LGT Cue Delay 1b',
    'Fixed Cue 1',
    'Fixed Cue 1 Imaging',
    'Fixed Cue On 1 Imaging',
    'Fixed Cue On-Off Imaging',
    'Fixed Cue 1 Twist',
    'Fixed No Cue Twist',
    'Fixed Cue Novel Route Twist',
    'Fixed Cue 2b',
    'Fixed Cue 2a',
    'Fixed Cue 3',
    'Fixed Cue 3a',
    'Fixed Cue 3a Imaging',
    'Fixed Cue Switch',
    'Fixed Cue Switch Imaging',
    'Fixed Cue On Switch Imaging',
    'Fixed Cue Switch Twist',
    'Dark Train',
    'Fixed No Cue',
    'Fixed No Cue Imaging',
    'Fixed Cue Rotate',
    'Fixed Cue Rotate Imaging',
    'Fixed Cue Rotate Twist',
    'Dark Detour',
    'Dark Detour No Cue',
    'Fixed No Cue Detour',
    'Fixed No Cue Detour Imaging',
    'Fixed Cue 2a Imaging',
    'Fixed Cue On 2a Imaging',
    'Dark Reverse',
    'Fixed No Cue Switch',
    'Fixed No Cue Switch Imaging',
    'Rotate Train',
    'Rotate Train Imaging',
    'Rotate Detour',
    'Rotate Detour Imaging',
    'Rotate Detour Moving',
    'Rotate Detour Moving Imaging',
    'Rotate Detour 1b Moving',
    'Rotate Detour 1b Moving Imaging',
    'Rotate Reverse',
    'Rotate Reverse Imaging',
    'predetour',
    'None',
    'Exposure',
    'not a session type',
)


class GaveUpError(Exception):
    """One call drew more random numbers than DRAW_LIMIT allows."""


def limit_draws(random_module: Any, limit: int) -> list[int]:
    """Make a module's shuffle, randint and choice stop a call that draws too often.

    Args:
        random_module: The `random` module as the builders see it.
        limit: The number of draws after which the next draw raises GaveUpError.

    Returns:
        A one-item list that holds the count of draws. Set it to 0 before each call.
    """
    count = [0]

    def counted(real: Callable[..., Any]) -> Callable[..., Any]:
        def draw(*args: Any, **kwargs: Any) -> Any:
            count[0] += 1
            if count[0] > limit:
                raise GaveUpError
            return real(*args, **kwargs)

        return draw

    for name in ('shuffle', 'randint', 'choice'):
        setattr(random_module, name, counted(getattr(random_module, name)))
    return count


def record(seeds: int = SEEDS, limit: int = DRAW_LIMIT) -> dict[str, str]:
    """Hash what pairs.generate() returns for every session type, orientation and seed.

    An error that a call raises is part of what it does, so its name goes into the hash.

    Args:
        seeds: How many seeds, counted from 0, each case is called with.
        limit: The number of random draws after which a call is stopped.

    Returns:
        One hash for each case, keyed 'session type|orientation|goal'.
    """
    count = limit_draws(pairs.random, limit)
    digest = {}
    for session_type in SESSION_TYPES:
        for orientation in ORIENTATIONS:
            for goal in GOALS if session_type == 'predetour' else (None,):
                hashed = hashlib.sha256()
                for seed in range(seeds):
                    count[0] = 0
                    try:
                        result = repr(pairs.generate(seed, session_type, orientation, goal))
                    except GaveUpError:
                        result = 'gave up'
                    except Exception as error:  # noqa: BLE001 (any error is a result here)
                        result = f'error {type(error).__name__}'
                    hashed.update(result.encode())
                digest[f'{session_type}|{orientation}|{goal}'] = hashed.hexdigest()
    return digest


def main() -> None:
    """Record the digest, or compare the module with it and exit with 1 on a difference."""
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument(
        '--record', action='store_true', help='write the digest instead of comparing'
    )
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)  # the builders log each try
    digest = record()
    if args.record:
        with open(DIGEST, 'w') as file:
            json.dump(digest, file, indent=0, sort_keys=True)
            file.write('\n')
        print(f'recorded {len(digest)} cases in {os.path.normpath(DIGEST)}')
        return
    with open(DIGEST) as file:
        recorded = json.load(file)
    changed = sorted(
        case for case in recorded.keys() | digest.keys() if recorded.get(case) != digest.get(case)
    )
    if changed:
        print(f'FAILED  {len(changed)} of {len(recorded)} cases differ from the recorded pairs:')
        for case in changed[:20]:
            print(f'  {case}')
        sys.exit(1)
    print(
        f'pairs check passed: {len(digest)} cases, {SEEDS} seeds each, equal to the recorded pairs'
    )


if __name__ == '__main__':
    main()
