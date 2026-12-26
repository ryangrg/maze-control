"""Check the rig checker's tests, bus frames and progress file without the rig.

    python -m sim.rig_tests_check     (from the Ubuntu folder; needs no Qt)

What is checked:

1. frames: the read and write requests equal the examples of the Modbus specification,
   and SerialBus exchanges them with a stand-in device over a pseudo-terminal: a correct
   answer, a wrong checksum, a refusal and no answer.
2. tests: every test of mazecontrol/rig_tests.py runs against the device models of
   sim/bus.py and finds what the firmware predicts. No barrier is left raised.
3. rules: over all those runs, two exchanges are at least SILENCE apart, a failed exchange
   is followed by QUIET (except inside the test that measures it), and nothing is sent to
   a moving barrier except the reads that are planned to go unanswered.
4. faults: a barrier that does not answer its move command, and a stop asked for by the
   user. Each ends the test, is reported and leaves every barrier lowered.
5. progress: runs, ticks, notes and the reviewer's verdicts survive closing the folder.
"""

import os
import subprocess
import sys
import tempfile
import threading
from typing import Any

from mazecontrol import rig_bus, rig_progress, rig_tests

from sim import bus
from sim.rig_bus import FastClock, SimBus

EXAMPLES = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEASURED = 'busy_command'  # the test that breaks the QUIET rule on purpose


def example_rig() -> rig_tests.Rig:
    """Load the rig from the example parameter files, as copies under the real names."""
    folder = tempfile.mkdtemp()
    for name in (rig_tests.ACTUATOR_FILE, rig_tests.PUMP_FILE):
        with open(os.path.join(EXAMPLES, name.replace('.json', '.example.json'))) as source:
            with open(os.path.join(folder, name), 'w') as target:
                target.write(source.read())
    return rig_tests.load_rig(folder)


def device_thread(fd: int, answers: list[bytes]) -> threading.Thread:
    """Answer each request that arrives on a pseudo-terminal with the next prepared answer."""

    def serve() -> None:
        for answer in answers:
            got = b''
            while len(got) < 8:
                got += os.read(fd, 64)
            os.write(fd, answer)

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    return thread


def check_frames() -> None:
    """Compare the frames with the specification's examples and exchange them over a pty."""
    import serial

    assert rig_bus.read_request(1, 0).hex() == '010300000001840a'
    assert (
        rig_bus.write_request(1, 1, [0x000A, 0x0102]).hex()
        == '01100001000204000a0102' + '92' + '30'
    )
    assert rig_bus.write_request(17, 1, [0x000A, 0x0102]).hex() == '11100001000204000a0102c6f0'
    assert rig_bus.read_request(17, 0x6B)[:6].hex() == '1103006b0001'
    try:  # the control program's own library, where it is installed
        import minimalmodbus
    except ImportError:
        minimalmodbus = None
    if minimalmodbus is not None:
        frame = rig_bus.write_request(1, 0, [1, 255, 1450, 1, 300])
        theirs = minimalmodbus._calculate_crc_string(frame[:-2].decode('latin1'))
        assert theirs.encode('latin1') == frame[-2:], (theirs, frame)

    good = bytes([5, 3, 2, 0x12, 0x34])
    good += rig_bus.crc16(good)
    refusal = bytes([5, 0x83, 2])
    refusal += rig_bus.crc16(refusal)
    written = bytes([5, 16, 0, 0, 0, 5])
    written += rig_bus.crc16(written)
    master, slave = os.openpty()
    device_thread(master, [good, good[:-1] + b'\x00', refusal, b'', written])
    port = serial.Serial(os.ttyname(slave), 9600)
    line = rig_bus.SerialBus(port)

    answer = line.read(5, 0, 0.5)
    assert answer.ok and answer.value == 0x1234, answer
    assert line.read(5, 0, 0.5).kind == 'crc'
    assert line.read(5, 0, 0.5).kind == 'refused'
    silent = line.read(5, 0, 0.2)
    assert silent.kind == 'none' and 150 < silent.ms < 400, silent
    assert line.write(5, 0, [1, 255, 1450, 1, 300], 0.5).ok
    line.close()
    print('frames: the specification examples match; 5 exchanges over a pseudo-terminal')


def run_one(test: rig_tests.Test, rig: rig_tests.Rig, line: SimBus, stop: Any = None) -> Any:
    """Run a test against the models and return its outcome."""
    return rig_tests.run_test(test, line, rig, stop or (lambda: False), lambda text: None)


def check_rules(key: str, outcome: rig_tests.Outcome, line: SimBus) -> None:
    """Check the spacing of a run's exchanges and that no moving barrier was written to."""
    previous: dict[str, Any] | None = None
    for exchange in outcome.exchanges:
        if previous is not None:
            gap = exchange['t'] - previous['t'] - previous['ms'] / 1000
            assert gap >= rig_tests.SILENCE - 1e-3, (key, previous, exchange)
            if not previous['ok'] and key != MEASURED:
                assert gap >= rig_tests.QUIET - 1e-3, (key, previous, exchange)
        if not exchange['ok']:
            assert exchange['expect'] != rig_tests.ANSWER, (key, exchange)
        previous = exchange
    for node in line.nodes.values():
        strokes = getattr(node.device, 'strokes', [])
        for (_, _, end), (_, start, _) in zip(strokes, strokes[1:], strict=False):
            assert start >= end, (key, node.name, 'a stroke began before the last one ended')


def check_tests(rig: rig_tests.Rig) -> None:
    """Run every test against the models and compare the results with the firmware's rules."""
    tests = rig_tests.build(rig)
    assert len({test.key for test in tests}) == len(tests)
    results = {}
    exchanges = 0
    for test in tests:
        line = SimBus(FastClock())
        outcome = run_one(test, rig, line)
        assert outcome.ok and not outcome.stopped, (test.key, outcome.problems, outcome.summary)
        check_rules(test.key, outcome, line)
        for node in line.nodes.values():
            strokes = getattr(node.device, 'strokes', [])
            assert not strokes or strokes[-1][0] == bus.DOWN, (test.key, node.name, 'left raised')
        results[test.key] = outcome
        exchanges += len(outcome.exchanges)

    assert results['health'].data['answered'] == [True] * 21
    first = rig.barriers[0]
    stroke = results[f'stroke_{first.name}'].data
    assert stroke['up']['predicted_ms'] == first.up_ms + 155 + 300
    assert stroke['down']['predicted_ms'] == first.down_ms + 185 + 300
    assert stroke['cycles_after'] == stroke['cycles_before'] + 1
    edges = [key for key in results if key.startswith('edge_')]
    assert len(edges) == 2
    for key in edges:
        for direction in ('up', 'down'):
            answered = [row['answered'] for row in results[key].data[direction]]
            assert answered == [False, False, False, True, True], (key, direction, answered)
    assert results['lower_all'].data['ended'] == 16
    fast = results['gap_16_10ms'].data['up']
    assert fast['ended'] == 16 and not fast['reset'] and max(fast['spacing_ms']) < 60, fast
    assert len([key for key in results if key.startswith('gap_')]) == 8
    assert results['gap_Centre_10ms'].data['barriers'] == [b.name for b in rig.barriers[12:]]
    busy = results['busy_command'].data
    assert not busy['moving_answered'] and busy['answered_after_quiet'] == 16
    assert results['traffic'].data['up']['answered'] == results['traffic'].data['up']['sent'] > 3
    assert all(end['reads'] >= 2 for end in results['frame_in_flight'].data['ends'])
    assert results['change_all'].data['up']['ended'] == 16
    assert min(results['change_3'].data['up']['spacing_ms']) >= 250
    pump = results[f'pump_{rig.pumps[0].name}'].data
    assert abs(pump['reported_ms'] - pump['predicted_ms']) <= 1, pump
    print(f'tests: {len(tests)} tests as predicted against the models, {exchanges} exchanges')


def check_faults(rig: rig_tests.Rig) -> None:
    """Check a move command that is not answered and a stop that the user asks for."""
    tests = {test.key: test for test in rig_tests.build(rig)}
    first = rig.barriers[0]

    line = SimBus(FastClock())
    bus.add_fault('actuator[0]', 'no_reply', count=1, skip=1)  # after the cycle count's read
    outcome = run_one(tests[f'stroke_{first.name}'], rig, line)
    bus.clear_faults()
    assert not outcome.ok and not outcome.stopped
    assert 'did not answer its move command' in outcome.summary, outcome.summary
    failed = next(e for e in outcome.exchanges if not e['ok'])
    following = outcome.exchanges[outcome.exchanges.index(failed) + 1]
    assert following['values'][0] == rig_tests.DOWN  # lowered, in case it did move
    assert following['t'] - failed['t'] >= rig_tests.QUIET

    line = SimBus(FastClock())
    strokes_seen: list[int] = []

    def stop_after_first_stroke() -> bool:
        strokes_seen.append(len(line.nodes[first.device].device.strokes))  # type: ignore[union-attr]  # an actuator's model
        return strokes_seen[-1] >= 1

    outcome = run_one(tests['change_3'], rig, line, stop_after_first_stroke)
    assert outcome.stopped and not outcome.ok
    moved = [node for node in line.nodes.values() if getattr(node.device, 'strokes', [])]
    assert len(moved) == 1 and [s[0] for s in moved[0].device.strokes] == [bus.UP, bus.DOWN]  # type: ignore[union-attr]  # an actuator's model
    print('faults: an unanswered move command and a stop both end with every barrier lowered')


def check_progress(rig: rig_tests.Rig) -> None:
    """Check that runs, ticks, notes and verdicts are still there when the folder is reopened."""
    folder = tempfile.mkdtemp()
    test = rig_tests.build(rig)[0]
    outcome = run_one(test, rig, SimBus(FastClock()))
    progress = rig_progress.Progress(folder)
    assert progress.last_run(test.key) is None
    path = progress.add_run(test.key, outcome)
    progress.set_looked_right(test.key, True)
    progress.set_note(test.key, 'all quiet')
    command = [
        sys.executable,
        '-m',
        'mazecontrol.rig_progress',
        folder,
        test.key,
        'ok',
        'times',
        'fine',
    ]
    subprocess.run(command, check=True)  # noqa: S603 (this package, with this interpreter)

    again = rig_progress.Progress(folder)
    last = again.last_run(test.key)
    assert last is not None and last['ok'] and last['summary'] == outcome.summary
    assert os.path.exists(path) and os.path.exists(os.path.join(folder, last['file']))
    entry = again.entry(test.key)
    assert entry['looked_right'] and entry['note'] == 'all quiet'
    assert again.review()[test.key]['ok'] and again.review()[test.key]['note'] == 'times fine'
    again.add_run(test.key, outcome)
    assert not rig_progress.Progress(folder).entry(test.key)[
        'looked_right'
    ]  # a new run needs a new look
    with open(os.path.join(folder, rig_progress.REVIEW_FILE), 'w') as file:
        file.write('{half a file')
    assert again.review() == {}
    print('progress: runs, ticks, notes and verdicts survive reopening the folder')


def main() -> None:
    """Run every part in the order of the module's description."""
    rig = example_rig()
    check_frames()
    check_tests(rig)
    check_faults(rig)
    check_progress(rig)
    print('rig tests check passed')


if __name__ == '__main__':
    main()
