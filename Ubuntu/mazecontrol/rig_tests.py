"""Tests of the Modbus bus while the maze moves (Docs/rig_facts.md, section 1.7).

Each test is one row of the rig checker's list (mazecontrol/rig_checker.py). It sends the
commands the control program sends, times every exchange and says whether the bus did what
the firmware's source predicts. A person watches the maze and confirms what the barriers did.

What the tests rely on, read from the sketches in `Arduino/legacy/`:

- An actuator answers a move command and then moves inside delay(). It does not look at the
  bus until the stroke ends, and it then throws away every byte that arrived meanwhile
  (clearBuffer). So a request sent to a moving barrier is never answered, not even late.
- A stroke lasts midMoveTime + (maxPWM - floor) x decelStep + endMoveTime milliseconds. The
  floor is 100 going up and 70 going down. After a lowering the sketch also writes the cycle
  count to its EEPROM.
- The command register (0) reads 0 again once the stroke has ended, and register 5 counts
  one cycle for each lowering.
- A pump is silent in the same way while it delivers, and leaves the time the delivery took
  in registers 5 to 7.

So the silent time of a stroke is found with single reads sent at planned moments after the
move command: one read per stroke, never a stream of them.

The rules every test keeps (Docs/rig_facts.md, sections 1.4 and 1.5):

- at least SILENCE between two exchanges;
- after an exchange that failed, nothing is sent to any device for QUIET, unless the test
  measures exactly that;
- nothing is sent to a device that is known to be moving, except the one planned read;
- a barrier that a test raised is lowered again before the test ends, whatever happened.
"""

import json
import math
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from functools import partial
from typing import Any, Protocol

ACTUATOR_IDS = [1, 2, 3, 5, 6, 7, 9, 10, 11, 13, 14, 15, 18, 19, 20, 17]
PUMP_IDS = [4, 16, 12, 8]
LIGHT_ID = 21
ACTUATOR_FILE = 'actuator_parameters.json'
PUMP_FILE = 'syringe_pump_parameters_list_30ml.json'
PUMP_ROW = 1  # the row of the 100 ul reward

COMMAND_REGISTER = 0
CYCLES_REGISTER = 5
MAX_PWM_REGISTER = 1
WHITE_REGISTER = 0
INFRARED_REGISTER = 1
PUMP_TIME_REGISTERS = (5, 6, 7)
REGISTER_MAX = 0xFFFF
UP = 1
DOWN = 2
DIRECTIONS = ((UP, 'up'), (DOWN, 'down'))
# what the control program sends with every move (main_2s2c_v2.py, control_actuator)
MAX_PWM = 255
DECEL_STEP_MS = 1
END_MOVE_MS = 300
FLOOR_PWM = {UP: 100, DOWN: 70}
PULSE_WIDTH = 25
STAGGER = 0.25  # seconds the program waits after each barrier command of one change
SHORT_GAPS_MS = (100, 50, 10)  # shorter rests to try in place of STAGGER
# The barriers of each intersection, as places in the program's list (the shared context
# package's door registry). Each intersection has its own power supply (Ryan, 2026-12-25).
INTERSECTIONS = (
    ('East', 0, 3),
    ('North', 3, 6),
    ('West', 6, 9),
    ('South', 9, 12),
    ('Centre', 12, 16),
)

ANSWER_TIMEOUT = 0.30  # seconds; an answer is complete within 24 ms (rig_facts 1.2)
PROGRAM_TIMEOUT = 0.05  # seconds; the control program's time-out for an answer
SILENCE = 0.010  # seconds between two exchanges
QUIET = 2.5  # seconds without traffic after a failed exchange
MARGIN = 0.060  # seconds after a stroke's predicted end at which the barrier must answer
EEPROM_WRITE = 0.015  # seconds the cycle count takes to store after a lowering
HOLD = 3.0  # seconds a barrier stays where a stroke left it
HEALTH_GAP = 0.30  # seconds between the reads of a health check
LIGHT_HOLD = 1.5  # seconds the room lights stay changed
LIGHT_TEST_BRIGHTNESS = 100
EDGE_OFFSETS_MS = (-100, -60, -30, 0, 30)
SURE_BUSY_MS = -100  # a read this long before the predicted end must find the barrier silent
BUSY_READ_AFTER = 0.30  # seconds into a stroke at which the moving barrier is read
SOON_AFTER = 0.10  # seconds after the unanswered read at which another barrier is read
LATER_AFTER = 0.80
TRAFFIC_START = 0.10  # seconds into a stroke at which reads of other barriers begin
TRAFFIC_END = 0.30  # seconds before the predicted end at which they stop
FLIGHT_BEFORE = 0.060  # seconds before the predicted end at which back-to-back reads begin
FLIGHT_AFTER = 0.040
FLIGHT_CHECK = 0.100  # seconds after the predicted end at which the barrier itself is read
FLIGHT_REPEATS = 3
PUMP_MARGIN = 1.5  # seconds after a delivery's predicted end at which the pump is read
PUMP_WAIT = 8.0  # seconds to wait when the delivery's time cannot be predicted
MS = 1000

ANSWER = 'answer'
NO_ANSWER = 'no answer'
EITHER = 'either'
NOTHING_MOVES = 'nothing'
BARRIERS_MOVE = 'barriers'
LIGHTS_CHANGE = 'lights'
PUMPS_RUN = 'pumps'


@dataclass
class Exchange:
    """One request and what came back.

    Attributes:
        ok: Whether the complete, correct answer arrived.
        sent: The bus's time at which the request had left, in seconds.
        done: The bus's time at which the answer was complete or given up, in seconds.
        value: The register's value for an answered read.
        kind: For a failure: 'none' (no byte), 'short', 'crc', 'other device' or 'refused'.
    """

    ok: bool
    sent: float
    done: float
    value: int | None = None
    kind: str = ''

    @property
    def ms(self) -> float:
        """Return the time from the request leaving to the end of the answer, in ms."""
        return (self.done - self.sent) * MS


class Bus(Protocol):
    """What a test needs from the bus: the serial port on the rig, a model in a check."""

    def now(self) -> float:
        """Return the bus's time in seconds."""

    def wait_until(self, moment: float) -> None:
        """Wait for a moment of the bus's time."""

    def read(self, device: int, register: int, timeout: float) -> Exchange:
        """Read one holding register."""

    def write(self, device: int, register: int, values: Sequence[int], timeout: float) -> Exchange:
        """Write consecutive holding registers."""


@dataclass(frozen=True)
class Barrier:
    """One barrier: its name on the maze, its Modbus ID and its calibrated move times in ms."""

    name: str
    device: int
    up_ms: int
    down_ms: int


@dataclass(frozen=True)
class Pump:
    """One syringe pump with the values of its 100 ul delivery."""

    name: str
    device: int
    steps: int
    step_back: int
    speed: int
    acceleration: int


@dataclass(frozen=True)
class Rig:
    """The devices as the parameter files describe them."""

    barriers: list[Barrier]
    pumps: list[Pump]


def load_rig(folder: str) -> Rig:
    """Read the barriers' and the pumps' values from the control program's parameter files.

    Args:
        folder: The folder that holds actuator_parameters.json and the pump parameter file.

    Returns:
        The barriers and pumps in the order of the program's lists.
    """
    with open(os.path.join(folder, ACTUATOR_FILE)) as file:
        actuators = json.load(file)
    with open(os.path.join(folder, PUMP_FILE)) as file:
        pump_row = json.load(file)[PUMP_ROW]
    barriers = [
        Barrier(str(name), device, int(up_ms), int(down_ms))
        for device, (name, up_ms, down_ms) in zip(ACTUATOR_IDS, actuators, strict=True)
    ]
    pumps = [
        Pump(str(row[0]), device, *(int(value) for value in row[1:5]))
        for device, row in zip(PUMP_IDS, pump_row, strict=True)
    ]
    return Rig(barriers, pumps)


def stroke_seconds(middle_ms: int, direction: int) -> float:
    """Return the time the actuator sketch spends in a stroke, in seconds.

    Args:
        middle_ms: The barrier's calibrated move time for the direction, in ms.
        direction: UP or DOWN.

    Returns:
        The time from the start of the stroke to the end of its last delay().
    """
    return (middle_ms + (MAX_PWM - FLOOR_PWM[direction]) * DECEL_STEP_MS + END_MOVE_MS) / MS


def move_seconds(steps: int, speed: int, acceleration: int) -> float:
    """Return the time an AccelStepper move takes from rest to rest, in seconds.

    Args:
        steps: The length of the move in steps.
        speed: The top speed in steps per second, above zero.
        acceleration: The acceleration in steps per second squared, above zero.

    Returns:
        The time of a move that speeds up, holds the top speed if it gets there, and slows
        down again.
    """
    if steps >= speed * speed / acceleration:
        return steps / speed + speed / acceleration
    return 2 * math.sqrt(steps / acceleration)


def delivery_seconds(pump: Pump) -> float | None:
    """Return the predicted time of a pump's delivery in seconds, or None when unknown.

    The pump keeps its last acceleration when it is given 0, so the time cannot be told
    from the parameters then.
    """
    if pump.speed <= 0 or pump.acceleration <= 0:
        return None
    forward = move_seconds(pump.steps, pump.speed, pump.acceleration)
    return forward + move_seconds(pump.step_back, pump.speed, pump.acceleration)


class StopAskedError(Exception):
    """The user asked for the test to stop."""


class AbortError(Exception):
    """The test cannot go on, for the reason in the message."""


@dataclass
class Stroke:
    """A stroke that was started.

    Attributes:
        barrier: The barrier that moves.
        direction: UP or DOWN.
        start: The bus's time at which the move command was answered, in seconds.
        end: The bus's time at which the sketch's stroke is predicted to end, in seconds.
        write_ms: The time the move command's exchange took, in ms.
    """

    barrier: Barrier
    direction: int
    start: float
    end: float
    write_ms: float


@dataclass
class Outcome:
    """What one run of a test gave.

    Attributes:
        ok: Whether everything went as predicted.
        stopped: Whether the user stopped the test.
        summary: One line for the list.
        data: The test's measurements.
        problems: What was not as predicted, one line each.
        exchanges: Every exchange of the run in order, with its time since the run began.
    """

    ok: bool
    stopped: bool
    summary: str
    data: dict[str, Any]
    problems: list[str]
    exchanges: list[dict[str, Any]]


class Run:
    """One test's use of the bus: sends the exchanges, keeps the rules and the record.

    Attributes:
        bus: The bus.
        rig: The rig's devices.
        say: Called with a line of text for the person watching.
        exchanges: Every exchange so far.
        problems: What was not as predicted so far.
        raised: The barriers that a test raised, or may have raised, and has not lowered.
    """

    def __init__(
        self, bus: Bus, rig: Rig, stop_asked: Callable[[], bool], say: Callable[[str], None]
    ) -> None:
        self.bus = bus
        self.rig = rig
        self.say = say
        self._stop_asked = stop_asked
        self._began = bus.now()
        self._earliest = bus.now()
        self._busy_until: dict[int, float] = {}
        self.exchanges: list[dict[str, Any]] = []
        self.problems: list[str] = []
        self.raised: list[Barrier] = []

    def _exchange(  # noqa: PLR0913 (one exchange has this many properties)
        self,
        device: int,
        register: int,
        values: Sequence[int] | None,
        at: float | None,
        expect: str,
        rest: bool,
        timeout: float = 0.0,
    ) -> Exchange:
        """Send one request at its moment and record it.

        Args:
            device: The device's Modbus ID.
            register: The first register.
            values: The values to write, or None for a read.
            at: The bus's time to send at, in seconds. Never before the rules allow.
            expect: ANSWER, NO_ANSWER or EITHER. Anything else that happens is a problem.
            rest: Whether a failure is followed by QUIET.
            timeout: Seconds to wait for the answer. The default is ANSWER_TIMEOUT.

        Returns:
            The exchange.
        """
        self.bus.wait_until(max(at or 0.0, self._earliest))
        if values is None:
            exchange = self.bus.read(device, register, timeout or ANSWER_TIMEOUT)
        else:
            exchange = self.bus.write(device, register, values, timeout or ANSWER_TIMEOUT)
        self._earliest = exchange.done + (QUIET if rest and not exchange.ok else SILENCE)
        what = 'read' if values is None else 'write'
        self.exchanges.append(
            {
                't': round(exchange.sent - self._began, 4),
                'device': device,
                'what': what,
                'register': register,
                'values': list(values) if values is not None else None,
                'ok': exchange.ok,
                'ms': round(exchange.ms, 1),
                'value': exchange.value,
                'kind': exchange.kind,
                'expect': expect,
            }
        )
        if expect == ANSWER and not exchange.ok:
            self.problems.append(f'device {device}: {what} of register {register} not answered')
        if expect == NO_ANSWER and exchange.ok:
            self.problems.append(f'device {device}: {what} of register {register} was answered')
        return exchange

    def read(
        self,
        device: int,
        register: int = COMMAND_REGISTER,
        at: float | None = None,
        expect: str = ANSWER,
        rest: bool = True,
        timeout: float = 0.0,
    ) -> Exchange:
        """Read one register. The arguments are those of _exchange()."""
        return self._exchange(device, register, None, at, expect, rest, timeout)

    def write(self, device: int, register: int, values: Sequence[int]) -> Exchange:
        """Write registers as soon as the rules allow. An answer is expected."""
        return self._exchange(device, register, values, None, ANSWER, True)

    def rest(self, seconds: float) -> None:
        """Send nothing for a time, counted from now.

        Args:
            seconds: The length of the rest in seconds.
        """
        self._earliest = max(self._earliest, self.bus.now() + seconds)

    def hold(self, seconds: float = 0.0) -> None:
        """Wait, so that the person watching sees where the barriers are.

        Args:
            seconds: The time to wait in seconds. The default is the module's HOLD.
        """
        self.bus.wait_until(self.bus.now() + (seconds or HOLD))

    def check_stop(self) -> None:
        """Stop the test here if the user asked for it.

        Raises:
            StopAskedError: The user asked for the test to stop.
        """
        if self._stop_asked():
            raise StopAskedError

    def expect(self, condition: bool, problem: str) -> None:
        """Record a problem when a condition does not hold."""
        if not condition:
            self.problems.append(problem)

    def start_stroke(self, barrier: Barrier, direction: int) -> Stroke:
        """Send a barrier its move command, as the control program does.

        Args:
            barrier: The barrier to move.
            direction: UP or DOWN.

        Returns:
            The stroke, with its predicted end.

        Raises:
            StopAskedError: The user asked for the test to stop. Nothing was sent.
            AbortError: The command was not answered. The barrier may be moving all the same.
        """
        self.check_stop()
        middle = barrier.up_ms if direction == UP else barrier.down_ms
        self.say(f'{barrier.name} {"up" if direction == UP else "down"}')
        answer = self.write(
            barrier.device,
            COMMAND_REGISTER,
            [direction, MAX_PWM, middle, DECEL_STEP_MS, END_MOVE_MS],
        )
        end = answer.done + stroke_seconds(middle, direction)
        self._busy_until[barrier.device] = end
        if direction == UP and barrier not in self.raised:
            self.raised.append(barrier)
        if not answer.ok:
            raise AbortError(f'{barrier.name} did not answer its move command')
        if direction == DOWN and barrier in self.raised:
            self.raised.remove(barrier)
        return Stroke(barrier, direction, answer.done, end, answer.ms)

    def stroke_with_read(
        self, barrier: Barrier, direction: int, offset: float, expect: str
    ) -> dict[str, Any]:
        """Move a barrier and read it once, at a moment counted from the stroke's predicted end.

        When the read is not answered, the barrier is read again after QUIET, to show that
        it is working.

        Args:
            barrier: The barrier to move.
            direction: UP or DOWN.
            offset: Seconds from the predicted end of the stroke to the read.
            expect: What the read should find: ANSWER, NO_ANSWER or EITHER.

        Returns:
            The move command's time, the predicted stroke time, the read's moment and
            whether it was answered.
        """
        stroke = self.start_stroke(barrier, direction)
        read = self.read(barrier.device, at=stroke.end + offset, expect=expect)
        result: dict[str, Any] = {
            'write_ms': round(stroke.write_ms, 1),
            'predicted_ms': round((stroke.end - stroke.start) * MS),
            'read_at_ms': round((read.sent - stroke.start) * MS),
            'offset_ms': round(offset * MS),
            'answered': read.ok,
        }
        if not read.ok:
            read = self.read(barrier.device, at=stroke.end + SILENCE)
            result['answered_after_quiet'] = read.ok
        if read.ok:
            self.expect(read.value == 0, f'{barrier.name}: command register reads {read.value}')
        return result

    def cycles(self, barrier: Barrier) -> int | None:
        """Read a barrier's count of lowerings, or None when it does not answer."""
        return self.read(barrier.device, CYCLES_REGISTER).value

    def expect_cycles(self, barrier: Barrier, before: int | None, lowerings: int) -> int | None:
        """Read a barrier's count of lowerings and compare it with the count before.

        Args:
            barrier: The barrier.
            before: The count before the strokes.
            lowerings: How many lowerings the test ran.

        Returns:
            The count now.
        """
        after = self.cycles(barrier)
        if before is not None and after is not None:
            counted = (after - before) & REGISTER_MAX
            self.expect(
                counted == lowerings,
                f'{barrier.name}: cycle count rose by {counted}, expected {lowerings}',
            )
        return after

    def lower_raised(self) -> None:
        """Lower every barrier that a test left raised. Used when a test ends early.

        Waits until every stroke that was started has had its time and the bus has been
        quiet, then lowers the barriers one after the other. Failures are recorded and do
        not stop the others.
        """
        if not self.raised:
            return
        self.say('lowering the barriers this test raised')
        self.bus.wait_until(max([self._earliest, *self._busy_until.values()]) + QUIET)
        for barrier in list(self.raised):
            answer = self.write(
                barrier.device,
                COMMAND_REGISTER,
                [DOWN, MAX_PWM, barrier.down_ms, DECEL_STEP_MS, END_MOVE_MS],
            )
            if answer.ok:
                self.raised.remove(barrier)
            self.bus.wait_until(answer.done + stroke_seconds(barrier.down_ms, DOWN) + MARGIN)


Action = Callable[[Run], tuple[str, dict[str, Any]]]


@dataclass(frozen=True)
class Test:
    """One row of the checker's list.

    Attributes:
        key: The test's name in the progress file.
        part: The heading the test belongs to.
        title: What the test does, in a few words.
        watch: What a person watching the maze should see.
        moves: NOTHING_MOVES, BARRIERS_MOVE, LIGHTS_CHANGE or PUMPS_RUN.
        seconds: Roughly how long the test takes, in seconds.
        action: The test itself. Returns the line for the list and the measurements.
    """

    key: str
    part: str
    title: str
    watch: str
    moves: str
    seconds: int
    action: Action = field(compare=False)


def _times(exchanges: list[Exchange]) -> str:
    """Put the times of answered exchanges into words, as their range in ms."""
    times = [exchange.ms for exchange in exchanges if exchange.ok]
    if not times:
        return 'no answer'
    return f'{min(times):.0f} to {max(times):.0f} ms'


def health(run: Run) -> tuple[str, dict[str, Any]]:
    """Read every device once, slowly.

    Returns:
        The line for the list and, for each device, whether it answered and how fast.
    """
    devices = [*ACTUATOR_IDS, *PUMP_IDS, LIGHT_ID]
    reads = []
    for device in devices:
        run.check_stop()
        reads.append(run.read(device))
        run.rest(HEALTH_GAP)
    answered = sum(read.ok for read in reads)
    data = {
        'devices': devices,
        'answered': [read.ok for read in reads],
        'ms': [round(read.ms, 1) for read in reads],
    }
    return f'{answered} of {len(devices)} devices answered, {_times(reads)}', data


def lights_blink(run: Run) -> tuple[str, dict[str, Any]]:
    """Change the white room lights for a moment and set them back.

    Returns:
        The line for the list, the brightness found and the times of the two writes.

    Raises:
        AbortError: The lights' board did not answer the first read.
    """
    found = run.read(LIGHT_ID, WHITE_REGISTER)
    if found.value is None:
        raise AbortError('the lights did not answer')
    other = 0 if found.value else LIGHT_TEST_BRIGHTNESS
    writes = []
    try:
        for brightness in (other, found.value):
            run.check_stop()
            run.say(f'room lights to {brightness}')
            writes.append(run.write(LIGHT_ID, WHITE_REGISTER, [brightness]))
            back = run.read(LIGHT_ID, WHITE_REGISTER)
            run.expect(back.value == brightness, f'lights read {back.value}, set {brightness}')
            run.hold(LIGHT_HOLD)
    finally:
        if len(writes) == 1:  # stopped while the lights were changed
            run.write(LIGHT_ID, WHITE_REGISTER, [found.value])
    data = {'found': found.value, 'changed_to': other, 'write_ms': [round(w.ms, 1) for w in writes]}
    return f'lights {found.value} to {other} and back, one-register write {_times(writes)}', data


def single_stroke(run: Run, barrier: Barrier) -> tuple[str, dict[str, Any]]:
    """Raise and lower one barrier, and read it once just after each stroke's predicted end.

    Returns:
        The line for the list and, for each direction, the measurements of
        Run.stroke_with_read().
    """
    before = run.cycles(barrier)
    data: dict[str, Any] = {'barrier': barrier.name, 'cycles_before': before}
    for direction, label in DIRECTIONS:
        extra = EEPROM_WRITE if direction == DOWN else 0.0
        data[label] = run.stroke_with_read(barrier, direction, MARGIN + extra, ANSWER)
        run.hold()
    data['cycles_after'] = run.expect_cycles(barrier, before, 1)
    parts = [
        f'{label}: command {data[label]["write_ms"]:.0f} ms, '
        f'{"free" if data[label]["answered"] else "SILENT"} at {data[label]["read_at_ms"]} ms'
        for _, label in DIRECTIONS
    ]
    return f'{"; ".join(parts)}; cycles {before} to {data["cycles_after"]}', data


def _edge_words(rows: list[dict[str, Any]]) -> str:
    """Say where the first answered read of an edge search was."""
    answered = [row['offset_ms'] for row in rows if row['answered']]
    if not answered:
        return f'no answer up to {rows[-1]["offset_ms"]:+d} ms'
    return f'first answer at {min(answered):+d} ms'


def silent_edge(run: Run, barrier: Barrier) -> tuple[str, dict[str, Any]]:
    """Find the end of a barrier's silent time to within the steps of EDGE_OFFSETS_MS.

    Each cycle raises and lowers the barrier with one read per stroke, at a moment counted
    from the predicted end of the stroke: early at first, then later.

    Returns:
        The line for the list and each stroke's measurements, by direction.
    """
    before = run.cycles(barrier)
    data: dict[str, Any] = {'barrier': barrier.name, 'up': [], 'down': []}
    for offset_ms in EDGE_OFFSETS_MS:
        expect = NO_ANSWER if offset_ms <= SURE_BUSY_MS else EITHER
        for direction, label in DIRECTIONS:
            data[label].append(run.stroke_with_read(barrier, direction, offset_ms / MS, expect))
            run.hold()
    run.expect_cycles(barrier, before, len(EDGE_OFFSETS_MS))
    words = [f'{label}: {_edge_words(data[label])}' for _, label in DIRECTIONS]
    return f'{"; ".join(words)} (from the predicted end)', data


def busy_command(run: Run, barrier: Barrier, idle: Barrier) -> tuple[str, dict[str, Any]]:
    """Send a request to a moving barrier, and see what the request costs the other boards.

    The moving barrier is read once, which must stay unanswered. Another barrier is read
    0.1 s and 0.8 s after that. Then the bus is left alone for QUIET, and every barrier
    must answer.

    Returns:
        The line for the list and which of the reads were answered.
    """
    before = run.cycles(barrier)
    stroke = run.start_stroke(barrier, UP)
    # the program's short time-out, so that the next read can follow 0.1 s later
    short = partial(run.read, rest=False, timeout=PROGRAM_TIMEOUT)
    lost = short(barrier.device, at=stroke.start + BUSY_READ_AFTER, expect=NO_ANSWER)
    soon = short(idle.device, at=lost.sent + SOON_AFTER, expect=EITHER)
    later = short(idle.device, at=lost.sent + LATER_AFTER, expect=EITHER)
    run.bus.wait_until(stroke.end)
    run.rest(QUIET)
    after_quiet = [run.read(other.device) for other in run.rig.barriers]
    run.hold()
    down = run.stroke_with_read(barrier, DOWN, MARGIN + EEPROM_WRITE, ANSWER)
    run.expect_cycles(barrier, before, 1)
    data = {
        'moving': barrier.name,
        'idle': idle.name,
        'moving_answered': lost.ok,
        'idle_answered_soon': soon.ok,
        'idle_answered_later': later.ok,
        'answered_after_quiet': sum(read.ok for read in after_quiet),
        'down': down,
    }
    words = [
        f'{barrier.name} while moving: {"ANSWERED" if lost.ok else "no answer"}',
        f'{idle.name} 0.1 s later: {"answered" if soon.ok else "no answer"}',
        f'0.8 s later: {"answered" if later.ok else "no answer"}',
        f'after {QUIET} s of quiet {data["answered_after_quiet"]} of {len(after_quiet)} answered',
    ]
    return '; '.join(words), data


def traffic(run: Run, barrier: Barrier, others: list[Barrier]) -> tuple[str, dict[str, Any]]:
    """Read other barriers at the program's pace while one barrier moves.

    The reads stop before the stroke's predicted end, and the barrier is then read once
    just after it.

    Returns:
        The line for the list and, for each direction, how many reads were answered.
    """
    before = run.cycles(barrier)
    data: dict[str, Any] = {'moving': barrier.name, 'read': [other.name for other in others]}
    for direction, label in DIRECTIONS:
        stroke = run.start_stroke(barrier, direction)
        reads: list[Exchange] = []
        moment = stroke.start + TRAFFIC_START
        while moment < stroke.end - TRAFFIC_END and all(read.ok for read in reads):
            reads.append(run.read(others[len(reads) % len(others)].device, at=moment))
            moment += STAGGER
        extra = EEPROM_WRITE if direction == DOWN else 0.0
        after = run.read(barrier.device, at=stroke.end + MARGIN + extra)
        data[label] = {
            'sent': len(reads),
            'answered': sum(read.ok for read in reads),
            'barrier_answered_after': after.ok,
        }
        run.hold()
    run.expect_cycles(barrier, before, 1)
    words = [
        f'{label}: {data[label]["answered"]} of {data[label]["sent"]} reads answered, '
        f'{barrier.name} {"free" if data[label]["barrier_answered_after"] else "SILENT"} after'
        for _, label in DIRECTIONS
    ]
    return '; '.join(words), data


def _reads_across_end(run: Run, stroke: Stroke, idle: Barrier) -> list[Exchange]:
    """Read an idle barrier back to back across the predicted end of another's stroke."""
    reads: list[Exchange] = []
    moment = stroke.end - FLIGHT_BEFORE
    while moment < stroke.end + FLIGHT_AFTER and all(read.ok for read in reads):
        reads.append(run.read(idle.device, at=moment))
        moment = reads[-1].done + SILENCE
    return reads


def frame_in_flight(run: Run, barrier: Barrier, idle: Barrier) -> tuple[str, dict[str, Any]]:
    """Find out whether a frame on the bus at the moment a stroke ends upsets the barrier.

    The sketch throws away the bytes that arrived during the stroke. A frame that is on
    the wire at that moment is cut in two, and the board may wait for the rest of it. An
    idle barrier is read back to back across the predicted end of each stroke, and the
    barrier that moved is read right after. It may or may not answer: the test reports
    how often it did. After QUIET it must answer.

    Returns:
        The line for the list and each stroke end's result.
    """
    before = run.cycles(barrier)
    ends: list[dict[str, Any]] = []
    for _ in range(FLIGHT_REPEATS):
        for direction, label in DIRECTIONS:
            stroke = run.start_stroke(barrier, direction)
            reads = _reads_across_end(run, stroke, idle)
            extra = EEPROM_WRITE if direction == DOWN else 0.0
            check = run.read(barrier.device, at=stroke.end + FLIGHT_CHECK + extra, expect=EITHER)
            end: dict[str, Any] = {
                'direction': label,
                'reads': len(reads),
                'reads_answered': sum(read.ok for read in reads),
                'barrier_answered': check.ok,
            }
            if not check.ok:
                end['answered_after_quiet'] = run.read(barrier.device).ok
            ends.append(end)
            run.hold()
    run.expect_cycles(barrier, before, FLIGHT_REPEATS)
    answered = sum(end['barrier_answered'] for end in ends)
    data = {'moving': barrier.name, 'idle': idle.name, 'ends': ends}
    return f'{barrier.name} answered right after {answered} of {len(ends)} stroke ends', data


def _boards_reset(run: Run, strokes: list[Stroke]) -> list[str]:
    """Name the barriers whose board no longer holds the values of its last move command.

    The sketch keeps the command's maxPWM in register 1 until the next command. A board
    that was reset, as by a supply that sagged, starts with 0 there.
    """
    values = [run.read(stroke.barrier.device, MAX_PWM_REGISTER).value for stroke in strokes]
    return [s.barrier.name for s, value in zip(strokes, values, strict=True) if value != MAX_PWM]


def barrier_change(
    run: Run, barriers: list[Barrier], gap: float = STAGGER
) -> tuple[str, dict[str, Any]]:
    """Raise and lower several barriers one after the other, as a session does.

    After the last stroke's predicted end every barrier is read: its command register
    must be 0 and it must still hold the command's values. After the lowering every cycle
    count must have risen by one.

    Args:
        run: The test's use of the bus.
        barriers: The barriers to move, in the order of their commands.
        gap: Seconds of rest after each command. The default is the control program's.

    Returns:
        The line for the list, the times of the move commands and their spacing.
    """
    before = [run.cycles(barrier) for barrier in barriers]
    data: dict[str, Any] = {'barriers': [barrier.name for barrier in barriers]}
    for direction, label in DIRECTIONS:
        strokes = []
        for barrier in barriers:
            strokes.append(run.start_stroke(barrier, direction))
            run.rest(gap)
        last = max(stroke.end for stroke in strokes) + MARGIN + EEPROM_WRITE
        ended = [run.read(stroke.barrier.device, at=last) for stroke in strokes]
        still = [s.barrier.name for s, read in zip(strokes, ended, strict=True) if read.value]
        run.expect(not still, f'{label}: the command register is not 0 on {", ".join(still)}')
        reset = _boards_reset(run, strokes)
        run.expect(not reset, f'{label}: BOARD RESET during the change: {", ".join(reset)}')
        starts = [stroke.start for stroke in strokes]
        data[label] = {
            'reset': reset,
            'write_ms': [round(stroke.write_ms, 1) for stroke in strokes],
            'spacing_ms': [round((b - a) * MS) for a, b in zip(starts, starts[1:], strict=False)],
            'ended': sum(read.value == 0 for read in ended),
        }
        run.hold()
    for barrier, count in zip(barriers, before, strict=True):
        run.expect_cycles(barrier, count, 1)
    words = [
        f'{label}: {data[label]["ended"]} of {len(barriers)} strokes ended, '
        f'commands {max(data[label]["spacing_ms"])} ms apart'
        for _, label in DIRECTIONS
    ]
    return '; '.join(words) + '; no board reset', data


def lower_all(run: Run) -> tuple[str, dict[str, Any]]:
    """Send every barrier down, 0.25 s apart, as the program's "all barriers down" does.

    For the start of a sitting, and for a barrier that an earlier test left raised.

    Returns:
        The line for the list and how many barriers answered and ended their stroke.
    """
    strokes = []
    for barrier in run.rig.barriers:
        strokes.append(run.start_stroke(barrier, DOWN))
        run.rest(STAGGER)
    last = max(stroke.end for stroke in strokes) + MARGIN + EEPROM_WRITE
    ended = [run.read(stroke.barrier.device, at=last) for stroke in strokes]
    done = sum(read.value == 0 for read in ended)
    run.expect(done == len(strokes), f'{len(strokes) - done} barriers did not end their stroke')
    data = {'write_ms': [round(stroke.write_ms, 1) for stroke in strokes], 'ended': done}
    return f'{done} of {len(strokes)} barriers answered and ended their lowering', data


def pump_delivery(run: Run, pump: Pump) -> tuple[str, dict[str, Any]]:
    """Run one 100 ul delivery, and read the time the pump says it took.

    Returns:
        The line for the list, the command's time and the predicted and reported times.

    Raises:
        AbortError: The pump did not answer the delivery command.
    """
    run.check_stop()
    run.say(f'pump {pump.name} delivers')
    values = [pump.steps, pump.step_back, pump.speed, pump.acceleration, PULSE_WIDTH]
    command = run.write(pump.device, COMMAND_REGISTER, values)
    if not command.ok:
        raise AbortError(f'pump {pump.name} did not answer its delivery command')
    predicted = delivery_seconds(pump)
    wait = PUMP_WAIT if predicted is None else predicted + PUMP_MARGIN
    idle = run.read(pump.device, at=command.done + wait)
    run.expect(idle.value == 0, f'pump {pump.name}: step register reads {idle.value}')
    parts = [run.read(pump.device, register).value for register in PUMP_TIME_REGISTERS]
    took = None if None in parts else parts[0] * 10000 + parts[1] * 100 + parts[2]  # type: ignore[operator]  # no part is None here
    data = {
        'pump': pump.name,
        'write_ms': round(command.ms, 1),
        'predicted_ms': None if predicted is None else round(predicted * MS),
        'reported_ms': took,
        'read_at_ms': round((idle.sent - command.done) * MS),
        'answered': idle.ok,
    }
    return (
        f'command {command.ms:.0f} ms; the pump reports {took} ms, '
        f'predicted {data["predicted_ms"]} ms; free at {data["read_at_ms"]} ms: {idle.ok}',
        data,
    )


def _stroke_time(barrier: Barrier) -> float:
    """Return roughly how long one raise-and-lower cycle of a test takes, in seconds."""
    return stroke_seconds(barrier.up_ms, UP) + stroke_seconds(barrier.down_ms, DOWN) + 2 * HOLD + 1


def build(rig: Rig) -> list[Test]:
    """List the tests for a rig, in the order they should be run.

    Args:
        rig: The rig's devices.

    Returns:
        The tests. Their keys do not change between runs of the program, so the progress
        file of an earlier run still matches.
    """
    barriers = rig.barriers
    by_time = sorted(barriers, key=lambda barrier: barrier.up_ms)
    first, second, third = barriers[0], barriers[5], barriers[10]
    names = ', '.join(barrier.name for barrier in (first, second, third))
    tests = [
        Test(
            'health', 'Start', 'Read every device once', 'Nothing moves.', NOTHING_MOVES, 8, health
        ),
        Test(
            'lights',
            'Start',
            'Change the white room lights and set them back',
            'The white room lights change for a moment and come back.',
            LIGHTS_CHANGE,
            4,
            lights_blink,
        ),
        Test(
            'lower_all',
            'Start',
            f'Send all {len(barriers)} barriers down',
            'Every barrier that is up goes down. A barrier that is down already does not move.',
            BARRIERS_MOVE,
            round(len(barriers) * (STAGGER + 0.05) + by_time[-1].down_ms / MS + 2),
            lower_all,
        ),
    ]
    tests += [
        Test(
            f'stroke_{barrier.name}',
            'Single strokes',
            f'{barrier.name} up, then down',
            f'{barrier.name} rises all the way, stays up for {HOLD:.0f} s and goes fully down.',
            BARRIERS_MOVE,
            round(_stroke_time(barrier)),
            partial(single_stroke, barrier=barrier),
        )
        for barrier in barriers
    ]
    tests += [
        Test(
            f'edge_{barrier.name}',
            'End of the silent time',
            f'{barrier.name}: {len(EDGE_OFFSETS_MS)} cycles with one timed read each',
            f'{barrier.name} rises and goes down {len(EDGE_OFFSETS_MS)} times, fully each time.',
            BARRIERS_MOVE,
            round(len(EDGE_OFFSETS_MS) * (_stroke_time(barrier) + 2 * QUIET)),
            partial(silent_edge, barrier=barrier),
        )
        for barrier in (by_time[0], by_time[-1])
    ]
    tests += [
        Test(
            'busy_command',
            'Traffic during a stroke',
            f'A request to {first.name} while it moves',
            f'{first.name} rises all the way without a stop, stays up for about 6 s and goes down.',
            BARRIERS_MOVE,
            round(_stroke_time(first) + 2 * QUIET + 4),
            partial(busy_command, barrier=first, idle=second),
        ),
        Test(
            'traffic',
            'Traffic during a stroke',
            f'Reads of {second.name} and {third.name} while {first.name} moves',
            f'Only {first.name} moves: up, a pause, down. {second.name}, {third.name} stay down.',
            BARRIERS_MOVE,
            round(_stroke_time(first)),
            partial(traffic, barrier=first, others=[second, third]),
        ),
        Test(
            'frame_in_flight',
            'Traffic during a stroke',
            f'Reads of {second.name} at the moment {first.name} stops',
            f'Only {first.name} moves: up and down {FLIGHT_REPEATS} times, all the way each time.',
            BARRIERS_MOVE,
            round(FLIGHT_REPEATS * (_stroke_time(first) + 2 * QUIET)),
            partial(frame_in_flight, barrier=first, idle=second),
        ),
        Test(
            'change_3',
            'Barrier change as in a session',
            f'{names} up {STAGGER} s apart, then down',
            f'{names} rise one after the other, stay up, and go down one after the other.',
            BARRIERS_MOVE,
            round(max(_stroke_time(barrier) for barrier in (first, second, third)) + 2),
            partial(barrier_change, barriers=[first, second, third]),
        ),
        Test(
            'change_all',
            'Barrier change as in a session',
            f'All {len(barriers)} barriers up {STAGGER} s apart, then down',
            'Every barrier rises, in the order of the list, stays up, and every one goes down.',
            BARRIERS_MOVE,
            round(by_time[-1].up_ms / MS * 2 + 2 * len(barriers) * (STAGGER + 0.05) + 2 * HOLD + 4),
            partial(barrier_change, barriers=list(barriers)),
        ),
    ]
    shortest = SHORT_GAPS_MS[-1]
    groups = [
        (f'gap_{name}_{shortest}ms', f'{name} intersection', barriers[start:end], shortest)
        for name, start, end in INTERSECTIONS
    ]
    groups += [
        (f'gap_{len(barriers)}_{gap_ms}ms', f'All {len(barriers)} barriers', list(barriers), gap_ms)
        for gap_ms in SHORT_GAPS_MS
    ]
    tests += [
        Test(
            key,
            'Shorter gap between barrier commands',
            f'{title}: up with {gap_ms} ms of rest after each command, then down',
            f'{", ".join(b.name for b in group)} rise almost together, all the way, and go down.'
            ' Watch for a barrier that stalls or stops short.',
            BARRIERS_MOVE,
            round(max(_stroke_time(b) for b in group) + 2 * len(group) * (gap_ms / MS + 0.03) + 2),
            partial(barrier_change, barriers=list(group), gap=gap_ms / MS),
        )
        for key, title, group, gap_ms in groups
    ]
    tests += [
        Test(
            f'pump_{pump.name}',
            'Pumps (fluid comes out)',
            f'Pump {pump.name}: one 100 ul delivery',
            f'Pump {pump.name} runs forward and steps back once. Fluid comes out at its well.',
            PUMPS_RUN,
            round((delivery_seconds(pump) or PUMP_WAIT) + PUMP_MARGIN + 1),
            partial(pump_delivery, pump=pump),
        )
        for pump in rig.pumps
    ]
    return tests


def run_test(
    test: Test, bus: Bus, rig: Rig, stop_asked: Callable[[], bool], say: Callable[[str], None]
) -> Outcome:
    """Run one test and bring the maze back to where the test found it.

    Args:
        test: The test.
        bus: The bus.
        rig: The rig's devices.
        stop_asked: Says whether the user asked for the test to stop. A stroke that has
            started still runs to its end, because the firmware has no stop command.
        say: Called with a line of text for the person watching.

    Returns:
        The outcome. A test that was stopped or could not go on is not ok.
    """
    run = Run(bus, rig, stop_asked, say)
    summary = ''
    data: dict[str, Any] = {}
    stopped = False
    try:
        summary, data = test.action(run)
    except StopAskedError:
        stopped = True
        summary = 'stopped before it finished'
    except AbortError as error:
        run.problems.append(str(error))
    finally:
        run.lower_raised()
    if run.raised:
        run.problems.append(f'NOT LOWERED: {", ".join(barrier.name for barrier in run.raised)}')
    if run.problems and not stopped:
        summary = f'{"; ".join(run.problems)}. {summary}'.strip()
    return Outcome(
        not run.problems and not stopped, stopped, summary, data, run.problems, run.exchanges
    )
