"""A serial bus that answers like the rig's Arduino devices (T45).

    MAZE_CONTROL_SIM_BUS=firmware      switch the models on (default: every command is
                                       answered at once, as before)
    MAZE_CONTROL_SIM_BUS=nonblocking   the same, with the actuators running the draft sketch
                                       that answers while it moves (T60)
    MAZE_CONTROL_SIM_BUS_LATENCY_MS=N  time a device takes before it answers (default 0;
                                       not measured on the rig yet)
    MAZE_CONTROL_SIM_BUS_FAULTS=...    faults to inject, see add_fault() and _faults_from()

What the models take from the firmware in `Arduino/legacy/`:

- Each device has a fixed number of holding registers. A command that reaches past them is
  answered with Modbus's "illegal data address" error.
- An actuator is deaf while it moves. The sketch drives the motor with delay() and does not
  poll the bus until the stroke ends, and then throws away what arrived meanwhile
  (clearBuffer). So a command sent to a moving actuator gets no answer and is lost. A stroke
  lasts midMoveTime + (maxPWM - floor) x decelStep + endMoveTime milliseconds, where the floor
  is 100 going up and 70 going down, or midMoveTime alone when maxPWM is not above the floor.
- An actuator clears its command register when the stroke ends, and counts one cycle per
  lowering in register 5. The count is a long in the EEPROM and the register holds 16 bits,
  so the register shows the count modulo 65536.
- The lights keep two registers, the brightness of the white and of the infra-red lights.
- A pump (Arduino/legacy/SyringePumpControl_Toshiba_AccelStepper.ino) is deaf in the same way while
  it delivers: it runs the forward move and the step back inside one loop, then clears
  registers 0 to 4, leaves the measured time in registers 5 to 7 and throws away what
  arrived meanwhile. The AccelStepper library ignores an acceleration of 0, so the pump
  then uses the last one it was given, which is 1 step/s2 after power-up. Each move starts
  and ends at rest: steps/speed + speed/acceleration seconds when it reaches full speed,
  and 2 x sqrt(steps/acceleration) when it does not.

- With MAZE_CONTROL_SIM_BUS=nonblocking an actuator runs the draft
  Arduino/legacy/ActuatorControl_Modbus_Maze_NonBlocking sketch instead: it always answers, a
  command written during a stroke waits in register 0 and starts when the stroke ends (a
  later one replaces it), command 3 stops the motor at once, and register 7 holds the
  running command or 0. Stroke times are the same. The pump is unchanged.

What they do not take from it:

- The pump's sensors and buttons. The model assumes that neither end sensor is tripped and
  that no button is pressed, so the syringe never runs empty.
- Which sketch the boards run. The actuator and pump sketches in `Arduino/legacy/` are assumed.
- Time. A transaction takes the time its bytes need at 9600 baud (10 bits per byte), plus
  the latency above. A command that is not answered takes the instrument's time-out. The
  devices' own reaction time and the motor's real travel time are not measured yet.
- The door itself. The simulated maze still moves a door at the moment its command is
  accepted, not at the end of the stroke.

All times are session time (sim/clock.py), so a run repeats under the frame-locked clock.
"""

import math
import os
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sim import record

try:
    from minimalmodbus import IllegalRequestError, InvalidResponseError, NoResponseError
except ImportError:  # the tooling environment on the Mac has no minimalmodbus

    class NoResponseError(IOError):  # type: ignore[no-redef]
        """Stands in for minimalmodbus's error of the same name: the device did not answer."""

    class InvalidResponseError(IOError):  # type: ignore[no-redef]
        """Stands in for minimalmodbus's error of the same name: the answer was damaged."""

    class IllegalRequestError(IOError):  # type: ignore[no-redef]
        """Stands in for minimalmodbus's error of the same name: the device refused."""


# Node IDs as assigned in the control program (MainWindow.init_shared_objects)
ACTUATOR_IDS = [1, 2, 3, 5, 6, 7, 9, 10, 11, 13, 14, 15, 18, 19, 20, 17]
PUMP_IDS = [4, 16, 12, 8]
LIGHT_ID = 21

BAUD = 9600  # both ends: the sketches' BAUD and the control program's serial.baudrate
BITS_PER_BYTE = 10  # one start bit, eight data bits, one stop bit
DEFAULT_TIMEOUT_S = 0.05  # the control program's timeout_arduino_modbus
REGISTER_MAX = 0xFFFF  # a holding register holds 16 bits

# Frame lengths in bytes, from the Modbus RTU format (address, function, data, two CRC bytes)
WRITE_ONE_BYTES = 8 + 8  # function 6: request and its echo
WRITE_MANY_REQUEST_BYTES = 9  # function 16: plus two bytes per register
WRITE_MANY_REPLY_BYTES = 8
READ_BYTES = 8 + 7  # function 3, one register
REFUSAL_BYTES = 5  # a device's error answer

# Actuator sketch (Arduino/legacy/ActuatorControl_Modbus_Maze.ino)
COMMAND, MAX_PWM, MID_MOVE_MS, DECEL_STEP_MS, END_MOVE_MS, CYCLES, NEW_CYCLES = range(7)
UP, DOWN, SET_CYCLES, PRETEND_UP, PRETEND_DOWN = 1, 2, 5, 6, 7
STOP, STATE = 3, 7  # the draft non-blocking sketch only: a command and a register
UP_FLOOR_PWM = 100
DOWN_FLOOR_PWM = 70

# Pump sketch (Arduino/legacy/SyringePumpControl_Toshiba_AccelStepper.ino)
STEPS, STEP_BACK, SPEED, ACCELERATION, PULSE_WIDTH, TIME_1, TIME_2, TIME_3 = range(8)
POWER_UP_ACCELERATION = 1.0  # steps/s2: what AccelStepper's constructor sets

FAULT_KINDS = ('no_reply', 'bad_crc', 'wrong_value', 'missing')

clock: Any = record.time  # session time; a check replaces it with a clock it moves itself


def firmware() -> bool:
    """Say whether the device models are switched on (MAZE_CONTROL_SIM_BUS is set to one)."""
    return os.environ.get('MAZE_CONTROL_SIM_BUS', '') in ('firmware', 'nonblocking')


def nonblocking() -> bool:
    """Say whether the actuators run the draft sketch that answers while it moves."""
    return os.environ.get('MAZE_CONTROL_SIM_BUS', '') == 'nonblocking'


def latency() -> float:
    """Return the time a device takes before it answers, in seconds."""
    return float(os.environ.get('MAZE_CONTROL_SIM_BUS_LATENCY_MS', '0') or 0) / 1000


def node_name(address: int) -> str:
    """Return the record's name for the device at a Modbus node address.

    Args:
        address: The Modbus node ID.

    Returns:
        'actuator[i]' or 'pump[i]' with the device's index in the program's lists, 'lights'
        for the room lights, or 'unknown' for any other address.
    """
    if address in ACTUATOR_IDS:
        return f'actuator[{ACTUATOR_IDS.index(address)}]'
    if address in PUMP_IDS:
        return f'pump[{PUMP_IDS.index(address)}]'
    if address == LIGHT_ID:
        return 'lights'
    return 'unknown'


def wire_time(frame_bytes: int) -> float:
    """Return the seconds a number of bytes takes on the bus."""
    return frame_bytes * BITS_PER_BYTE / BAUD


@dataclass
class Fault:
    """One injected fault on one device.

    Attributes:
        kind: 'no_reply' (the command is lost and nothing comes back), 'bad_crc' (the device
            acts on the command, and its answer arrives damaged), 'wrong_value' (a read
            returns the value plus one; on a write it acts like 'bad_crc') or 'missing' (the
            device is not on the bus).
        count: How many commands the fault spoils. None means every command from then on.
        skip: How many commands pass untouched first.
    """

    kind: str
    count: int | None = None
    skip: int = 0


_faults: dict[str, list[Fault]] = {}


def add_fault(device: str, kind: str, count: int | None = None, skip: int = 0) -> None:
    """Inject a fault on one device.

    Args:
        device: The device's record name, for example 'actuator[3]', 'pump[0]' or 'lights'.
        kind: One of FAULT_KINDS, see Fault.
        count: How many commands to spoil. None means every command from then on.
        skip: How many commands to let pass first.

    Raises:
        ValueError: The kind is not one of FAULT_KINDS.
    """
    if kind not in FAULT_KINDS:
        raise ValueError(f'unknown fault {kind!r}; the kinds are {", ".join(FAULT_KINDS)}')
    _faults.setdefault(device, []).append(Fault(kind, count, skip))


def clear_faults() -> None:
    """Remove every injected fault."""
    _faults.clear()


def _faults_from(text: str) -> None:
    """Inject the faults listed in MAZE_CONTROL_SIM_BUS_FAULTS.

    Args:
        text: Faults separated by commas, each `device:kind`, `device:kind:count` or
            `device:kind:count:skip`. An empty count means every command, for example
            'actuator[3]:no_reply:2,pump[0]:missing,lights:bad_crc::10'.
    """
    for item in filter(None, (part.strip() for part in text.split(','))):
        device, kind, *numbers = item.split(':')
        count = int(numbers[0]) if numbers and numbers[0] else None
        skip = int(numbers[1]) if len(numbers) > 1 and numbers[1] else 0
        add_fault(device, kind, count, skip)


def _next_fault(device: str) -> str | None:
    """Return the kind of fault that spoils this command to a device, if any, and count it."""
    for fault in _faults.get(device, []):
        if fault.skip:
            fault.skip -= 1
            continue
        if fault.count is None:
            return fault.kind
        if fault.count:
            fault.count -= 1
            return fault.kind
    return None


class Device:
    """A device's holding registers. The base class always answers and does nothing else.

    Attributes:
        registers: The holding registers, by register number.
    """

    REGISTERS = 8

    def __init__(self) -> None:
        self.registers = [0] * self.REGISTERS

    def settle(self, now: float) -> None:
        """Bring the device's state up to a session time.

        Args:
            now: The session time in seconds.
        """

    def listening(self) -> bool:
        """Say whether the device is polling the bus, so that a command reaches it."""
        return True

    def written(self, now: float) -> None:
        """React to registers that have just been written and answered.

        Args:
            now: The session time at which the answer was sent, in seconds.
        """


class Lights(Device):
    """Room lights (Arduino/legacy/Modbus_12V_PWM_Light_Control_Maze.ino): white and infrared."""

    REGISTERS = 2


def move_time(steps: int, speed: float, acceleration: float) -> float:
    """Return the seconds an AccelStepper move takes from rest to rest.

    Args:
        steps: The length of the move in steps.
        speed: The top speed in steps per second.
        acceleration: The acceleration in steps per second squared, above zero.

    Returns:
        The time of a move that speeds up, holds the top speed if it gets there and slows
        down again. Infinity when the speed is zero, because the library then never steps.
    """
    if steps <= 0:
        return 0.0
    if speed <= 0:
        return math.inf
    if steps >= speed * speed / acceleration:
        return steps / speed + speed / acceleration
    return 2 * math.sqrt(steps / acceleration)


class Pump(Device):
    """A syringe pump running Arduino/legacy/SyringePumpControl_Toshiba_AccelStepper.ino.

    Attributes:
        busy_until: The session time at which the running delivery ends, or None when idle.
        acceleration: The acceleration the stepper library holds, in steps/s2.
        deliveries: The deliveries run so far, as (start time, end time).
    """

    def __init__(self) -> None:
        super().__init__()
        self.busy_until: float | None = None
        self.acceleration = POWER_UP_ACCELERATION
        self.deliveries: list[tuple[float, float]] = []
        self._started = 0.0

    def settle(self, now: float) -> None:
        """End the running delivery if its time has passed, and store the time it took.

        Args:
            now: The session time in seconds.
        """
        if self.busy_until is None or now < self.busy_until:
            return
        took_ms = round((self.busy_until - self._started) * 1000)
        self.busy_until = None
        self.registers[STEPS : PULSE_WIDTH + 1] = [0] * 5
        self.registers[TIME_1], self.registers[TIME_2], self.registers[TIME_3] = (
            (took_ms // 10000) & REGISTER_MAX,
            took_ms % 10000 // 100,
            took_ms % 100,
        )

    def listening(self) -> bool:
        """Say whether the sketch is polling the bus. It does not while it delivers."""
        return self.busy_until is None

    def delivery_time(self) -> float:
        """Return the seconds the command in the registers keeps the sketch busy."""
        speed = self.registers[SPEED]
        forward = move_time(self.registers[STEPS], speed, self.acceleration)
        return forward + move_time(self.registers[STEP_BACK], speed, self.acceleration)

    def written(self, now: float) -> None:
        """Start a delivery when the step count is not zero.

        Args:
            now: The session time at which the answer was sent, in seconds.
        """
        if not self.registers[STEPS]:
            self.registers[STEPS : PULSE_WIDTH + 1] = [0] * 5  # the idle loop clears them
            return
        if self.registers[ACCELERATION]:
            self.acceleration = float(self.registers[ACCELERATION])
        self._started = now
        self.busy_until = now + self.delivery_time()
        self.deliveries.append((now, self.busy_until))


class Actuator(Device):
    """A door actuator running the blocking sketch (Arduino/legacy/ActuatorControl_Modbus_Maze.ino).

    Attributes:
        busy_until: The session time at which the running stroke ends, or None when idle.
        cycles: The number of lowerings counted, as the EEPROM keeps it.
        strokes: The strokes run so far, as (command, start time, end time).
    """

    def __init__(self) -> None:
        super().__init__()
        self.busy_until: float | None = None
        self.cycles = 0
        self.strokes: list[tuple[int, float, float]] = []
        self._running = 0

    def settle(self, now: float) -> None:
        """End the running stroke if its time has passed.

        Args:
            now: The session time in seconds.
        """
        if self.busy_until is None or now < self.busy_until:
            return
        self.busy_until = None
        self.registers[COMMAND] = 0
        if self._running == DOWN:
            self.cycles += 1
            self.registers[CYCLES] = self.cycles & REGISTER_MAX

    def listening(self) -> bool:
        """Say whether the sketch is polling the bus. It does not while a stroke runs."""
        return self.busy_until is None

    def stroke_time(self) -> float:
        """Return the seconds the command in the registers keeps the sketch busy."""
        command = self.registers[COMMAND]
        middle, end = self.registers[MID_MOVE_MS], self.registers[END_MOVE_MS]
        if command in (PRETEND_UP, PRETEND_DOWN):
            return (middle + end) / 1000
        floor = UP_FLOOR_PWM if command == UP else DOWN_FLOOR_PWM
        steps = self.registers[MAX_PWM] - floor
        if steps <= 0:
            return middle / 1000
        return (middle + steps * self.registers[DECEL_STEP_MS] + end) / 1000

    def written(self, now: float) -> None:
        """Start what the command register asks for.

        Args:
            now: The session time at which the answer was sent, in seconds.
        """
        command = self.registers[COMMAND]
        if command in (UP, DOWN, PRETEND_UP, PRETEND_DOWN):
            self._running = command
            self.busy_until = now + self.stroke_time()
            self.strokes.append((command, now, self.busy_until))
        elif command == SET_CYCLES:
            self.cycles = self.registers[NEW_CYCLES]
            self.registers[CYCLES] = self.cycles
            self.registers[COMMAND] = 0


class NonBlockingActuator(Actuator):
    """A door actuator running the draft sketch that answers while it moves (T60).

    Arduino/legacy/ActuatorControl_Modbus_Maze_NonBlocking: a timer interrupt times the stroke and
    the main loop keeps polling the bus. A command written during a stroke waits in register
    0 and starts when the stroke ends; a later command replaces the one that waits.

    Attributes:
        stops: The session times at which a stop command cut a stroke short.
    """

    def __init__(self) -> None:
        super().__init__()
        self.stops: list[float] = []

    def listening(self) -> bool:
        """Say whether the sketch is polling the bus. It always is."""
        return True

    def settle(self, now: float) -> None:
        """End every stroke whose time has passed and start a command that was waiting.

        Args:
            now: The session time in seconds.
        """
        while self.busy_until is not None and now >= self.busy_until:
            ended = self.busy_until
            self.busy_until = None
            if self._running == DOWN:
                self.cycles += 1
                self.registers[CYCLES] = self.cycles & REGISTER_MAX
            self._running = 0
            self._take_command(ended)
        self.registers[STATE] = self._running

    def written(self, now: float) -> None:
        """Stop at once on command 3, otherwise take the command if no stroke is running.

        Args:
            now: The session time at which the answer was sent, in seconds.
        """
        if self.registers[COMMAND] == STOP:
            if self.busy_until is not None:
                self.stops.append(now)
            self.busy_until = None
            self._running = 0
            self.registers[COMMAND] = 0
        elif self.busy_until is None:
            self._take_command(now)
        self.registers[STATE] = self._running

    def _take_command(self, now: float) -> None:
        """Start what register 0 asks for and clear it, as the idle sketch does."""
        command = self.registers[COMMAND]
        if command in (UP, DOWN, PRETEND_UP, PRETEND_DOWN):
            self._running = command
            self.busy_until = now + self.stroke_time()
            self.strokes.append((command, now, self.busy_until))
        elif command == SET_CYCLES:
            self.cycles = self.registers[NEW_CYCLES]
            self.registers[CYCLES] = self.cycles
        self.registers[COMMAND] = 0


def device_for(address: int) -> Device | None:
    """Return a new model of the device at a node address, or None when nothing is there."""
    if address in ACTUATOR_IDS:
        return NonBlockingActuator() if nonblocking() else Actuator()
    if address in PUMP_IDS:
        return Pump()
    if address == LIGHT_ID:
        return Lights()
    return None


class Node:
    """One node address on the bus: the device behind it, the faults and the time it takes.

    Attributes:
        address: The Modbus node ID.
        name: The device's record name.
        device: The device's model, or None when no device has this address.
    """

    def __init__(self, address: int) -> None:
        self.address = address
        self.name = node_name(address)
        self.device = device_for(address)

    def _reach(self, registers: range, timeout: float | None) -> tuple[Device, str | None]:
        """Take a command as far as the device, or raise what the program would see.

        Args:
            registers: The register numbers the command names.
            timeout: The instrument's time-out in seconds, or None for the default.

        Returns:
            The device and the kind of fault that spoils the answer, if any.

        Raises:
            NoResponseError: The device is missing, deaf or the command was lost.
            IllegalRequestError: The command names a register the device does not have.
        """
        fault = _next_fault(self.name)
        device = self.device
        if device is not None:
            device.settle(clock.time())
        if device is None or fault in ('missing', 'no_reply') or not device.listening():
            clock.sleep(DEFAULT_TIMEOUT_S if timeout is None else timeout)
            raise NoResponseError('No communication with the instrument (no answer)')
        if registers.stop > device.REGISTERS:
            clock.sleep(wire_time(REFUSAL_BYTES) + latency())
            raise IllegalRequestError(
                f'Slave reported illegal data address: {self.name} has {device.REGISTERS}'
                f' registers, the command names {registers.start} to {registers.stop - 1}'
            )
        return device, fault

    def write(self, register: int, values: Sequence[int], timeout: float | None) -> None:
        """Write consecutive holding registers.

        Args:
            register: The number of the first register.
            values: The values, one per register.
            timeout: The instrument's time-out in seconds, or None for the default.

        Raises:
            ValueError: A value does not fit in 16 bits. minimalmodbus refuses such a value
                before anything is sent.
            NoResponseError: The command got no answer. Nothing was written.
            IllegalRequestError: The device does not have those registers. Nothing was written.
            InvalidResponseError: The answer arrived damaged. The registers were written.
        """
        for value in values:
            if not 0 <= value <= REGISTER_MAX:
                raise ValueError(f'The register value {value} is not between 0 and 65535')
        device, fault = self._reach(range(register, register + len(values)), timeout)
        if len(values) == 1:
            frame_bytes = WRITE_ONE_BYTES
        else:
            frame_bytes = WRITE_MANY_REQUEST_BYTES + 2 * len(values) + WRITE_MANY_REPLY_BYTES
        clock.sleep(wire_time(frame_bytes) + latency())
        device.registers[register : register + len(values)] = values
        device.written(clock.time())
        if fault is not None:
            raise InvalidResponseError('Checksum error in rtu mode (injected fault)')

    def read(self, register: int, timeout: float | None) -> int:
        """Read one holding register.

        Args:
            register: The register number.
            timeout: The instrument's time-out in seconds, or None for the default.

        Returns:
            The register's value, or that value plus one under a 'wrong_value' fault.

        Raises:
            NoResponseError: The command got no answer.
            IllegalRequestError: The device does not have that register.
            InvalidResponseError: The answer arrived damaged.
        """
        device, fault = self._reach(range(register, register + 1), timeout)
        clock.sleep(wire_time(READ_BYTES) + latency())
        if fault == 'bad_crc':
            raise InvalidResponseError('Checksum error in rtu mode (injected fault)')
        value = device.registers[register]
        return (value + 1) & REGISTER_MAX if fault == 'wrong_value' else value


_faults_from(os.environ.get('MAZE_CONTROL_SIM_BUS_FAULTS', ''))
