"""Check the simulated bus that answers like the hardware (T45).

    MAZE_CONTROL_SIM=1 python -m sim.bus_check

Three parts. Default mode: every command is answered at once, as before. Firmware mode: an
actuator is deaf while it moves, devices refuse registers they do not have, a transaction
takes its time on the wire, and each kind of injected fault does what it says. Program part
(needs the control program's packages, so it is skipped on a machine without them): the
program's own device classes on top of the bus, where the retry after a failed write (2.5 s
of quiet later) rescues a command sent to a moving actuator if the stroke ends in time, and
loses it if not.
Needs no GUI. The clock is moved by the check itself, so nothing waits.
"""

import logging
import os
import sys
import tempfile
import threading
import time as real_time
from typing import Any

import sim

os.environ[sim.ENV_DIR] = tempfile.mkdtemp(prefix='bus_check_')  # keep the device record apart

from sim import bus, maze, record  # noqa: E402  the record's folder is chosen above
from sim.devices import FakeInstrument  # noqa: E402
from sim.traffic_check import Lines  # noqa: E402

PORT = '/dev/ttyUSB0'
TIMEOUT = 0.05
LIGHTS = 21  # node ID of the room lights
B1, B2, B3 = 1, 2, 3  # node IDs of the first three actuators
UP = [1, 255, 1450, 1, 300]  # the program's move_up for a door with a 1450 ms middle time
DOWN = [2, 255, 1200, 1, 300]
UP_STROKE = (1450 + (255 - 100) * 1 + 300) / 1000
DOWN_STROKE = (1200 + (255 - 70) * 1 + 300) / 1000
WRITE_FIVE = (9 + 10 + 8) * 10 / 9600  # the wire time of a write of five registers


class Clock:
    """A session clock that moves only when something sleeps on it.

    Attributes:
        now: The session time in seconds.
    """

    def __init__(self) -> None:
        self.now = 1000.0

    def time(self) -> float:
        """Return the session time in seconds."""
        return self.now

    def sleep(self, seconds: float) -> None:
        """Move the session time forward."""
        self.now += max(seconds, 0)


def _instrument(address: int) -> FakeInstrument:
    instrument = FakeInstrument(PORT, address)
    instrument.serial.timeout = TIMEOUT
    return instrument


def _error(call: object, *args: object) -> str:
    """Return the class name of the error a call raises, or 'none'."""
    try:
        call(*args)  # type: ignore[operator]  # any callable
    except (OSError, ValueError) as error:
        return type(error).__name__
    return 'none'


def _close(a: float, b: float) -> bool:
    return abs(a - b) < 1e-6


def _default_problems(clock: Clock) -> list[str]:
    """Check that, without the switch, every command is answered at once."""
    os.environ.pop('MAZE_CONTROL_SIM_BUS', None)
    start = clock.now
    door = _instrument(B1)
    door.write_registers(0, UP)
    door.write_registers(0, DOWN)  # at once, during what would be the stroke
    door.write_register(40, 70000)  # no register limit and no value limit
    checks = [
        (door.read_register(0) == 2, 'a register does not keep the last value written'),
        (door.read_register(5) == 0, 'a register never written does not read 0'),
        (clock.now == start, 'a command took session time'),
        (maze.rig.doors_up[0] == 0, 'the door did not follow the last command'),
    ]
    return [f'default mode: {text}' for ok, text in checks if not ok]


def _actuator_problems(clock: Clock) -> list[str]:
    """Check an actuator: deaf while it moves, registers afterwards, limits."""
    door = _instrument(B1)
    start = clock.now
    door.write_registers(0, UP)
    took = clock.now - start
    node = door._node
    assert node is not None and isinstance(node.device, bus.Actuator)
    stroke = node.device.strokes[-1]
    during = _error(door.write_registers, 0, DOWN)
    waited = clock.now - start - took
    door_during = maze.rig.doors_up[0]
    clock.sleep(UP_STROKE)
    command_after, cycles_after_up = door.read_register(0), door.read_register(5)
    door.write_registers(0, DOWN)
    clock.sleep(DOWN_STROKE)
    checks = [
        (_close(took, WRITE_FIVE), f'a write of five registers took {took * 1000:.2f} ms'),
        (
            _close(stroke[2] - stroke[1], UP_STROKE),
            'the stroke does not last what the sketch waits',
        ),
        (during == 'NoResponseError', f'a command to a moving actuator gave {during}'),
        (
            _close(waited, TIMEOUT),
            f'the lost command took {waited * 1000:.0f} ms, not the time-out',
        ),
        (door_during == 1, 'the lost command moved the door'),
        (command_after == 0, 'the command register is not cleared after the stroke'),
        (cycles_after_up == 0, 'raising counted a cycle'),
        (door.read_register(5) == 1, 'lowering did not count a cycle'),
        (_error(door.write_register, 8, 1) == 'IllegalRequestError', 'register 8 was accepted'),
        (
            _error(door.write_registers, 4, [1, 2, 3, 4, 5]) == 'IllegalRequestError',
            'a write past the last register was accepted',
        ),
        (_error(door.write_register, 1, 70000) == 'ValueError', 'a 17-bit value was accepted'),
        (door.read_register(1) == 255, 'a refused write changed a register'),
    ]
    return [f'actuator: {text}' for ok, text in checks if not ok]


def _nonblocking_problems(clock: Clock) -> list[str]:
    """Check the draft actuator sketch: answers while moving, one waiting command, stop."""
    os.environ['MAZE_CONTROL_SIM_BUS'] = 'nonblocking'
    door = _instrument(B3)
    os.environ['MAZE_CONTROL_SIM_BUS'] = 'firmware'
    node = door._node
    assert node is not None and isinstance(node.device, bus.NonBlockingActuator)
    door.write_registers(0, UP)
    during = _error(door.write_registers, 0, DOWN)
    state_during, waiting = door.read_register(7), door.read_register(0)
    clock.sleep(UP_STROKE)
    state_next, command_next = door.read_register(7), door.read_register(0)
    strokes = list(node.device.strokes)
    clock.sleep(DOWN_STROKE)
    state_idle, cycles = door.read_register(7), door.read_register(5)
    door.write_registers(0, DOWN)
    door.write_register(0, 3)
    state_stopped = door.read_register(7)
    clock.sleep(DOWN_STROKE)
    cycles_stopped = door.read_register(5)
    door.write_registers(0, UP)
    door.write_registers(0, DOWN)
    door.write_registers(0, UP)
    clock.sleep(2 * UP_STROKE + DOWN_STROKE)
    state_end = door.read_register(7)  # the model catches up when a command reaches it
    replaced = [stroke[0] for stroke in node.device.strokes[-2:]]
    checks = [
        (during == 'none', f'a command to a moving actuator gave {during}'),
        ((state_during, waiting) == (1, 2), 'the second command does not wait in register 0'),
        ((state_next, command_next) == (2, 0), 'the waiting command did not start'),
        (
            len(strokes) == 2 and _close(strokes[1][1], strokes[0][2]),
            'the waiting command did not start when the stroke ended',
        ),
        ((state_idle, cycles) == (0, 1), 'state or cycle count wrong after the lowering'),
        (state_stopped == 0 and len(node.device.stops) == 1, 'command 3 did not stop the stroke'),
        (cycles_stopped == 1, 'a stopped lowering counted a cycle'),
        (replaced == [1, 1], f'a later command did not replace the waiting one: {replaced}'),
        (state_end == 0, 'the actuator is not idle at the end'),
    ]
    return [f'non-blocking actuator: {text}' for ok, text in checks if not ok]


def _pump_problems(clock: Clock) -> list[str]:
    """Check a pump: deaf while it delivers, the time it reports, an acceleration of zero."""
    pump = _instrument(bus.PUMP_IDS[1])
    pump.write_registers(0, [640, 320, 1600, 800, 25])
    during = _error(pump.write_registers, 0, [640, 320, 1600, 800, 25])
    read_during = _error(pump.read_register, 5)
    clock.sleep(3.1)  # 2 x sqrt(640/800) + 2 x sqrt(320/800) = 3.054 s
    time_parts = [pump.read_register(n) for n in (5, 6, 7)]
    cleared = [pump.read_register(n) for n in range(5)]
    pump.write_registers(0, [0, 320, 1600, 800, 25])
    no_steps = _error(pump.read_register, 1), pump.read_register(1)
    fresh = _instrument(bus.PUMP_IDS[2])
    fresh.write_registers(0, [416, 320, 1250, 0, 25])
    clock.sleep(70)
    slow_during = _error(fresh.read_register, 5)
    clock.sleep(7)  # 2 x sqrt(416) + 2 x sqrt(320) = 76.569 s at 1 step/s2
    slow_parts = [fresh.read_register(n) for n in (5, 6, 7)]
    checks = [
        (during == 'NoResponseError', f'a command to a delivering pump gave {during}'),
        (read_during == 'NoResponseError', f'a read of a delivering pump gave {read_during}'),
        (time_parts == [0, 30, 54], f'the delivery time registers hold {time_parts}'),
        (cleared == [0] * 5, f'registers 0 to 4 hold {cleared} after a delivery'),
        (no_steps == ('none', 0), 'a command with no steps kept the pump busy or its registers'),
        (slow_during == 'NoResponseError', 'acceleration 0 after power-up was not 1 step/s2'),
        (slow_parts == [7, 65, 69], f'the slow delivery time registers hold {slow_parts}'),
        (_error(pump.write_register, 8, 1) == 'IllegalRequestError', 'pump register 8 exists'),
    ]
    return [f'pump: {text}' for ok, text in checks if not ok]


def _other_device_problems() -> list[str]:
    """Check the lights, a pump and an address with no device."""
    lights, pump, nobody = _instrument(bus.LIGHT_ID), _instrument(bus.PUMP_IDS[0]), _instrument(99)
    lights.write_register(1, 255)
    rewards = maze.rig.rewards[0]
    pump.write_registers(0, [640, 320, 1600, 800, 25])
    checks = [
        (lights.read_register(1) == 255, 'the lights do not keep their brightness'),
        (_error(lights.write_register, 2, 1) == 'IllegalRequestError', 'lights register 2 exists'),
        (maze.rig.rewards[0] == rewards + 1, 'the pump command gave no reward'),
        (_error(nobody.read_register, 0) == 'NoResponseError', 'an empty address was read'),
        (_error(nobody.write_register, 0, 1) == 'NoResponseError', 'an empty address answered'),
    ]
    return [f'devices: {text}' for ok, text in checks if not ok]


def _fault_problems(clock: Clock) -> list[str]:
    """Check each kind of injected fault, and the faults read from the environment."""
    bus.clear_faults()
    door, lights = _instrument(B2), _instrument(bus.LIGHT_ID)
    name = bus.node_name(B2)
    bus.add_fault(name, 'no_reply', count=2, skip=1)
    lost = [_error(door.write_register, 6, n) for n in range(4)]
    bus.add_fault(name, 'bad_crc', count=1)
    damaged = _error(door.write_registers, 0, UP)  # the door acts, its answer is damaged
    retry = _error(door.write_registers, 0, UP)  # so the retry finds it deaf
    clock.sleep(UP_STROKE)
    lights.write_register(0, 10)
    bus.add_fault('lights', 'wrong_value', count=1)
    wrong_write = _error(lights.write_register, 1, 5)  # on a write: a damaged answer
    bus.add_fault('lights', 'wrong_value', count=1)
    wrong, right = lights.read_register(0), lights.read_register(0)
    bus.add_fault('lights', 'missing')
    missing = [_error(lights.read_register, 0) for _ in range(3)]
    bus.clear_faults()
    bus._faults_from('actuator[3]:no_reply:2, pump[0]:missing, lights:bad_crc::10')
    listed = {
        device: [(f.kind, f.count, f.skip) for f in faults]
        for device, faults in bus._faults.items()
    }
    bus.clear_faults()
    last = record.events[-1]
    checks = [
        (lost == ['none', 'NoResponseError', 'NoResponseError', 'none'], f'no_reply gave {lost}'),
        (damaged == 'InvalidResponseError', f'bad_crc gave {damaged}'),
        (maze.rig.doors_up[1] == 1, 'the door did not act on a command whose answer was damaged'),
        (retry == 'NoResponseError', f'the retry after a damaged answer gave {retry}'),
        (wrong_write == 'InvalidResponseError', f'wrong_value on a write gave {wrong_write}'),
        ((wrong, right) == (11, 10), f'wrong_value read {wrong} then {right}'),
        (missing == ['NoResponseError'] * 3, f'a missing device gave {missing}'),
        (
            listed
            == {
                'actuator[3]': [('no_reply', 2, 0)],
                'pump[0]': [('missing', None, 0)],
                'lights': [('bad_crc', None, 10)],
            },
            f'the fault list was read as {listed}',
        ),
        (_error(bus.add_fault, 'lights', 'smoke') == 'ValueError', 'an unknown fault was accepted'),
        (last.get('error') == 'NoResponseError', 'a failed command is recorded without its error'),
    ]
    return [f'faults: {text}' for ok, text in checks if not ok]


def _silence_problems(clock: Clock, modbus: Any) -> list[str]:
    """Check that the bus keeps its silence between two commands sent back to back."""
    lights = modbus.RoomLights(modbus.Bus(1, TIMEOUT), LIGHTS)
    waits: list[float] = []
    sleep = clock.sleep

    def counted(seconds: float) -> None:
        waits.append(seconds)
        sleep(seconds)

    clock.sleep = counted  # type: ignore[method-assign]
    try:
        lights.turn_on()  # the first command after a long rest: no wait
        lights.turn_off()
        clock.sleep(1)
        lights.turn_on()
    finally:
        clock.sleep = sleep  # type: ignore[method-assign]
    silences = [wait for wait in waits if 0 < wait <= modbus.SILENCE]
    if len(silences) != 1:
        return [f'program: 3 commands, 2 back to back: waits {waits}, not one silence']
    return []


def _post_problems(modbus: Any) -> list[str]:
    """Check that posted commands run in order on the bus's own thread, past a failure."""
    posted_bus = modbus.Bus(1, TIMEOUT)
    ran: list[tuple[int, int]] = []

    def note(number: int) -> None:
        if number == 2:  # the bus must log this failure and go on
            raise RuntimeError('a failing command')
        ran.append((number, threading.get_ident()))

    quiet = logging.getLogger('maze.devices')
    level = quiet.level
    quiet.setLevel(logging.CRITICAL)  # the failure's traceback is expected
    try:
        for number in range(5):
            posted_bus.post(note, number)
        deadline = real_time.time() + 5
        while len(ran) < 4 and real_time.time() < deadline:
            real_time.sleep(0.01)
    finally:
        quiet.setLevel(level)
    problems = []
    if [number for number, _ in ran] != [0, 1, 3, 4]:
        problems.append(f'program: posted commands ran as {ran}, not 0, 1, 3, 4 in order')
    if any(thread == threading.get_ident() for _, thread in ran):
        problems.append('program: a posted command ran on the thread that posted it')
    if not posted_bus.finish():
        problems.append('program: finish() says commands are left after all of them ran')
    return problems


def _program_problems(clock: Clock) -> list[str] | None:
    """Check the program's own device classes on the bus. None when they cannot be loaded."""
    try:
        from mazecontrol import modbus
    except ImportError as error:
        print(f'program part skipped: {error}')
        return None
    modbus.time = clock  # type: ignore[assignment]  # the check's clock stands in for time
    problems = []
    # (stroke's middle time in ms, levels logged, door up afterwards)
    cases = [
        # The second attempt comes 2.5 s after the first failed, the third 2.5 s later.
        (1450, ['DEBUG', 'WARNING', 'DEBUG'], 0),  # a usual stroke ends before the second
        (3000, ['DEBUG', 'WARNING', 'WARNING', 'DEBUG'], 0),  # a slow one before the third
        (5000, ['DEBUG', 'WARNING', 'WARNING', 'WARNING', 'ERROR'], 1),  # it outlasts all three
    ]
    for middle, levels, door_up in cases:
        door = modbus.Actuator(modbus.Bus(1, TIMEOUT), B3)
        kept = Lines('maze.devices')
        door.move_up(255, middle, 1, 300)
        door.move_down(255, middle, 1, 300)  # sent while the door is still rising
        logging.getLogger('maze.devices').removeHandler(kept)
        clock.sleep(8)
        if kept.levels() != levels:
            problems.append(f'program: middle time {middle}: logged {kept.levels()}, not {levels}')
        if maze.rig.doors_up[2] != door_up:
            problems.append(f'program: middle time {middle}: the door is not where expected')
    problems += _silence_problems(clock, modbus)
    problems += _post_problems(modbus)
    return problems


def main() -> int:
    """Run the three parts and print what is wrong, if anything.

    Returns:
        0 when every part passed, 1 otherwise.
    """
    clock = Clock()
    bus.clock = clock
    record.time = clock  # type: ignore[assignment]  # the record's times follow the check's clock
    problems = _default_problems(clock)
    os.environ['MAZE_CONTROL_SIM_BUS'] = 'firmware'
    problems += _actuator_problems(clock)
    problems += _nonblocking_problems(clock)
    problems += _pump_problems(clock)
    problems += _other_device_problems()
    problems += _fault_problems(clock)
    program = _program_problems(clock)
    problems += program or []
    for problem in problems:
        print('PROBLEM', problem)
    parts = 'default, firmware and faults' + ('' if program is None else ', program')
    print('bus check passed: ' + parts if not problems else 'BUS CHECK FAILED')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
