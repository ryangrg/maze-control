"""Check that commands posted to the bus are all sent under the frame-locked clock (T42).

    MAZE_CONTROL_SIM=1 python -m sim.post_check

The program hands its device commands to the bus's own thread (`Bus.post`). Under the
frame-locked clock that thread keeps the bus's silence by sleeping on session time, so
session time has to keep moving while commands wait in the queue. A first version held
session time once per waiting command: with three or more barrier commands posted back to
back it sent the first and then stood still for good. This check posts real barrier
commands back to back, the way a barrier change does, and fails if they are not all sent
within a few real seconds, in the order posted and one silence apart. It then posts cue
display commands that each wait 0.25 s first, as the window does, and checks that they are
sent that far apart without holding the caller.
Needs no GUI. The check selects the frame-locked clock itself.
"""

import os
import sys
import tempfile
import time as real_time
from typing import Any

import sim

os.environ['MAZE_CONTROL_SIM_CLOCK'] = 'frame'  # before anything asks for the clock
os.environ[sim.ENV_DIR] = tempfile.mkdtemp(prefix='post_check_')  # keep the device record apart

from sim import record  # noqa: E402  the clock and the record's folder are chosen above

COUNTS = (1, 2, 3, 5, 16)  # barrier commands posted back to back
LIMIT = 5.0  # real seconds allowed for one group to be sent
STROKE = (255, 1450, 1, 300)  # the program's arguments of a move
WAIT = 0.25  # the session's wait before a cue display command, in session seconds


def _group_problems(modbus: Any, count: int) -> list[str]:
    """Post `count` barrier commands back to back and check that all of them are sent.

    Args:
        modbus: The program's bus module.
        count: How many barriers are moved.

    Returns:
        What is wrong, as text. Empty when all is well.
    """
    ids = modbus.ACTUATOR_IDS[:count]
    posted_bus = modbus.Bus(1)
    doors = [modbus.Actuator(posted_bus, device) for device in ids]
    mark = len(record.events)
    for door in doors:
        posted_bus.post(door.move_up, *STROKE)
    deadline = real_time.time() + LIMIT
    while len(record.events) - mark < count and real_time.time() < deadline:
        real_time.sleep(0.01)
    sent = record.events[mark:]
    if len(sent) < count:
        return [f'{count} commands posted: only {len(sent)} sent after {LIMIT:.0f} s']
    problems = []
    if [event['id'] for event in sent] != list(ids):
        problems.append(f'{count} commands posted: sent to {[e["id"] for e in sent]}, not {ids}')
    times = [event['t'] for event in sent]
    gaps = [round(later - earlier, 3) for earlier, later in zip(times, times[1:], strict=False)]
    silence = modbus.SILENCE
    if any(gap != silence for gap in gaps):
        problems.append(f'{count} commands posted: {gaps} s apart, not {silence} s each')
    return problems


def _wait_problems() -> list[str]:
    """Post three cue display commands that each wait first, as the window does.

    Returns:
        What is wrong, as text. Empty when all is well.
    """
    from mazecontrol import posting

    def wait_then_send(value: int) -> None:
        posting.time.sleep(WAIT)
        record.log('display', 'send', value=value)

    poster = posting.Poster('cue-displays')
    mark = len(record.events)
    started = real_time.time()
    for value in range(3):
        poster.post(wait_then_send, value)
    held = real_time.time() - started
    deadline = real_time.time() + LIMIT
    while len(record.events) - mark < 3 and real_time.time() < deadline:
        real_time.sleep(0.01)
    sent = record.events[mark:]
    if len(sent) < 3:
        return [f'3 display commands posted: only {len(sent)} sent after {LIMIT:.0f} s']
    problems = []
    if [event['value'] for event in sent] != [0, 1, 2]:
        problems.append(f'display commands sent as {[e["value"] for e in sent]}, not 0, 1, 2')
    times = [event['t'] for event in sent]
    gaps = [round(later - earlier, 3) for earlier, later in zip(times, times[1:], strict=False)]
    if gaps != [WAIT, WAIT]:
        problems.append(f'display commands {gaps} s apart, not {WAIT} s each')
    if held > 0.1:
        problems.append(f'posting 3 display commands held the caller for {held:.2f} s')
    return problems


def main() -> int:
    """Post each group of commands and print what is wrong, if anything.

    Returns:
        0 when every group was sent, 1 otherwise.
    """
    from mazecontrol import modbus

    for count in COUNTS:
        problems = _group_problems(modbus, count)
        if problems:
            for problem in problems:
                print('PROBLEM', problem)
            print('POST CHECK FAILED')
            return 1  # after a stand-still the later groups would only repeat it
        real_time.sleep(0.05)  # the bus thread goes back to waiting
    problems = _wait_problems()
    if problems:
        for problem in problems:
            print('PROBLEM', problem)
        print('POST CHECK FAILED')
        return 1
    print(
        f'post check passed: groups of {list(COUNTS)} barrier commands, each sent in order; '
        '3 display commands, each after its wait'
    )
    return 0


if __name__ == '__main__':
    sys.exit(main())
