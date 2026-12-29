"""The maze's Modbus devices: the barriers, the syringe pumps and the room lights.

One `Bus` owns one serial port. Every exchange on that port goes through it, one at a time,
with a short silence after each. A command given to `Bus.post` is sent by the bus's own
thread, in the order posted, so the caller (the window) never waits for the serial port.
The device classes (`Actuator`, `SyringePump`, `RoomLights`) take a bus and a device ID and
turn an action into register writes. The register layouts are those of the sketches in
`Arduino/legacy/`. Measured facts about the bus are in `Docs/rig_facts.md`.
"""

import queue
import threading
import time
from collections.abc import Callable, Sequence
from typing import Any

import sim

from mazecontrol import log

_log = log.get('devices')

# In SIL mode (MAZE_CONTROL_SIM=1) the serial port is replaced by a recorder (sim/__init__.py).
Instrument: Any
if sim.enabled():
    import sim.clock
    import sim.devices

    Instrument = sim.devices.FakeInstrument
    time = sim.clock.time_module()  # type: ignore[assignment]  # waits are session time
else:
    import minimalmodbus

    Instrument = minimalmodbus.Instrument

PORTS = {1: '/dev/ttyUSB0', 2: '/dev/ttyUSB1'}
BAUD_RATE = 9600
TIMEOUT = 0.05  # seconds to wait for a device's answer
# Seconds of silence on the port after every exchange, answered or not. Measured: reads
# were answered in full down to 5 ms (Docs/rig_facts.md, section 1).
SILENCE = 0.010

# Device IDs, in the order of the program's lists (barriers A1 to A16, pumps R1 to R4).
ACTUATOR_IDS = (1, 2, 3, 5, 6, 7, 9, 10, 11, 13, 14, 15, 18, 19, 20, 17)
PUMP_IDS = (4, 16, 12, 8)
LIGHTS_ID = 21

# Actuator registers (ActuatorControl_Modbus_Maze.ino). A move is one write of registers 0
# to 4. The sketch sets the command register back to 0 when the stroke ends.
ACTUATOR_COMMAND = 0
ACTUATOR_CYCLE_COUNT = 5
MOVE_UP = 1
MOVE_DOWN = 2

# Pump registers (SyringePumpControl_Toshiba_AccelStepper.ino). A delivery is one write of
# registers 0 to 4. Afterwards registers 5 to 7 hold the time the delivery took.
PUMP_STEPS = 0
PUMP_TIME_10_S = 5  # tens of seconds
PUMP_TIME_100_MS = 6  # tenths of a second
PUMP_TIME_MS = 7  # milliseconds
PUMP_PULSE_WIDTH = 25

# Light registers: one brightness each, 0 to 255.
LIGHTS_WHITE = 0
LIGHTS_INFRARED = 1
LIGHTS_DEFAULT = 250


class Bus:
    """One serial port and the devices on it. Sends one command at a time.

    Attributes:
        tries: How many times a command is sent before it is given up.
        path: The serial port's device file.
        timeout: Seconds to wait for a device's answer.
    """

    tries = 3

    def __init__(
        self,
        port: int = 1,
        timeout: float = TIMEOUT,
        connect: Callable[[str, int], Any] | None = None,
    ) -> None:
        """Set the port up. The port is opened when the first device is added.

        Args:
            port: 1 for the first USB serial adapter, 2 for the second.
            timeout: Seconds to wait for a device's answer.
            connect: Makes the connection to one device from the port's path and the device
                ID. The default is a minimalmodbus instrument (a recorder in simulation).
        """
        self.path = PORTS[port]
        self.timeout = timeout
        self._connect = connect or Instrument
        self._connections: dict[int, Any] = {}
        self._lock = threading.RLock()
        self._free_at = 0.0  # the time from which the next exchange may start
        self._posted: queue.Queue[tuple[Callable[..., Any], tuple[Any, ...]]] = queue.Queue()
        self._worker: threading.Thread | None = None
        # For the simulation's frame-locked clock: whether the bus thread is waiting for a
        # command, and whether session time is held until it has taken the one just posted.
        self._state = threading.Lock()
        self._waiting = True
        self._held = False

    def post(self, call: Callable[..., Any], *args: Any) -> None:
        """Hand a device command to the bus's own thread and return at once.

        Posted commands are sent one after another in the order they were posted. A failed
        command is logged by the bus and does not stop the ones after it.

        Args:
            call: A device method, for example an actuator's `move_up`.
            *args: Its arguments.
        """
        if self._worker is None:
            self._worker = threading.Thread(target=self._work, daemon=True, name='modbus-bus')
            self._worker.start()
        with self._state:
            self._posted.put((call, args))
            if sim.enabled() and self._waiting:
                # Session time stands still until the bus thread has taken the command. A
                # bus thread that is already sending needs no hold: it is counted as working,
                # or it is keeping a silence on the clock.
                self._waiting = False
                self._held = True
                sim.clock.hold()

    def _work(self) -> None:
        """Send the posted commands, forever. Runs in the bus's own thread."""
        while True:
            call, args = self._posted.get()
            with self._state:
                if self._held:
                    self._held = False
                    sim.clock.working()
                    sim.clock.release()
            try:
                call(*args)
            except Exception:  # the thread must outlive any one command
                _log.exception('posted command %s%s failed', getattr(call, '__name__', call), args)
            finally:
                with self._state:
                    self._posted.task_done()
                    if sim.enabled() and self._posted.empty():
                        self._waiting = True
                        sim.clock.idle()

    def finish(self, timeout: float = 5.0) -> bool:
        """Wait until every posted command has been sent.

        Args:
            timeout: The longest wait in seconds.

        Returns:
            True when nothing is left to send, False when the wait ran out.
        """
        step = 0.01
        for _ in range(int(timeout / step)):
            if not self._posted.unfinished_tasks:
                return True
            time.sleep(step)
        return not self._posted.unfinished_tasks

    def add(self, device: int) -> None:
        """Open the connection to one device.

        Args:
            device: The device's Modbus ID.
        """
        connection: Any = self._connect(self.path, device)
        connection.serial.baudrate = BAUD_RATE
        connection.serial.timeout = self.timeout
        connection.debug = False
        connection.handle_local_echo = False
        connection.close_port_after_each_call = False
        self._connections[device] = connection

    def _send(
        self,
        device: int,
        what: str,
        register: int,
        values: object,
        call: Callable[[], Any],
        pause: float,
    ) -> Any:
        """Send one command to a device, up to `tries` times, and log every attempt.

        DEBUG for an attempt that was answered, WARNING for one that failed (the error's
        class says how: NoResponseError is a time-out), ERROR when the last attempt failed.
        The first answer ends the sending. No other command uses the port meanwhile.

        Args:
            device: The device's Modbus ID.
            what: The command's name for the log.
            register: The first register.
            values: The values written, for the log.
            call: Sends the command once and returns the device's answer.
            pause: Seconds to wait after a failed attempt.

        Returns:
            True for an answered write, the device's answer for a read, and None when no
            attempt was answered.
        """
        with self._lock:
            for attempt in range(1, self.tries + 1):
                self._keep_silence()
                started = log.now()
                try:
                    answer = call()
                except OSError as error:
                    self._free_at = time.time() + SILENCE
                    _log.warning(
                        'device %s %s register %s %s: failed, attempt %s of %s, %d ms: %s: %s',
                        device, what, register, values, attempt, self.tries,
                        (log.now() - started) * 1000, type(error).__name__, error,
                    )  # fmt: skip
                    if attempt == self.tries:
                        _log.error(
                            'device %s %s register %s %s: gave up after %s attempts',
                            device, what, register, values, self.tries,
                        )  # fmt: skip
                    if pause:
                        time.sleep(pause)
                    continue
                _log.debug(
                    'device %s %s register %s %s: answer %s, attempt %s, %d ms',
                    device, what, register, values, answer, attempt,
                    (log.now() - started) * 1000,
                )  # fmt: skip
                self._free_at = time.time() + SILENCE
                return True if answer is None else answer
        return None

    def _keep_silence(self) -> None:
        """Wait until the silence after the last exchange is over."""
        wait = self._free_at - time.time()
        if wait > 0:
            time.sleep(min(wait, SILENCE))  # never longer, even if the clock was set back

    def write_register(self, device: int, register: int, value: int) -> bool | None:
        """Write one register.

        Returns:
            True when the device answered, None when it did not.
        """
        connection = self._connections[device]
        return self._send(
            device, 'write_register', register, value,
            lambda: connection.write_register(register, value),
            pause=0.50,
        )  # fmt: skip

    def write_registers(self, device: int, register: int, values: Sequence[int]) -> bool | None:
        """Write several registers in one command, from `register` on.

        Returns:
            True when the device answered, None when it did not.
        """
        connection = self._connections[device]
        data = list(values)
        return self._send(
            device, 'write_registers', register, data,
            lambda: connection.write_registers(register, data),
            pause=0.50,
        )  # fmt: skip

    def read_register(self, device: int, register: int) -> int | None:
        """Read one register.

        Returns:
            The register's value, or None when the device did not answer.
        """
        connection = self._connections[device]
        return self._send(
            device, 'read_register', register, '',
            lambda: connection.read_register(register),
            pause=0,
        )  # fmt: skip


class Device:
    """One device on a bus.

    Attributes:
        bus: The bus the device is on.
        device: The device's Modbus ID.
    """

    def __init__(self, bus: Bus, device: int) -> None:
        self.bus = bus
        self.device = device
        bus.add(device)


class Actuator(Device):
    """A barrier's linear actuator."""

    def _move(self, direction: int, max_pwm: int, mid_move_time: int, step: int, end: int) -> None:
        self.bus.write_registers(
            self.device, ACTUATOR_COMMAND, [direction, max_pwm, mid_move_time, step, end]
        )

    def move_up(
        self, max_pwm: int, mid_move_time: int, deceleration_step: int, end_move_time: int
    ) -> None:
        """Raise the barrier.

        Args:
            max_pwm: Motor power at full speed, 0 to 255.
            mid_move_time: Milliseconds at full speed.
            deceleration_step: Milliseconds per step of the slowing down.
            end_move_time: Milliseconds at the lowest power, against the end stop.
        """
        self._move(MOVE_UP, max_pwm, mid_move_time, deceleration_step, end_move_time)

    def move_down(
        self, max_pwm: int, mid_move_time: int, deceleration_step: int, end_move_time: int
    ) -> None:
        """Lower the barrier. The arguments are those of `move_up`."""
        self._move(MOVE_DOWN, max_pwm, mid_move_time, deceleration_step, end_move_time)

    def cycle_count(self) -> int | None:
        """Return how many times the barrier has been lowered, or None without an answer."""
        return self.bus.read_register(self.device, ACTUATOR_CYCLE_COUNT)


class RoomLights(Device):
    """The room's white and infra-red lights."""

    def turn_on(self, brightness: int = LIGHTS_DEFAULT) -> None:
        """Set the white lights to a brightness of 0 to 255."""
        self.bus.write_register(self.device, LIGHTS_WHITE, brightness)

    def turn_off(self) -> None:
        """Switch the white lights off."""
        self.bus.write_register(self.device, LIGHTS_WHITE, 0)

    def turn_on_IR(self, brightness: int = LIGHTS_DEFAULT) -> None:  # noqa: N802 (the program's name)
        """Set the infra-red lights to a brightness of 0 to 255."""
        self.bus.write_register(self.device, LIGHTS_INFRARED, brightness)

    def turn_off_IR(self) -> None:  # noqa: N802 (the program's name)
        """Switch the infra-red lights off."""
        self.bus.write_register(self.device, LIGHTS_INFRARED, 0)


class SyringePump(Device):
    """A reward well's syringe pump."""

    def deliver_reward(
        self,
        num_steps: int,
        step_back: int,
        motor_speed: int,
        accel: int,
        pulse_width: int = PUMP_PULSE_WIDTH,
    ) -> None:
        """Deliver one reward.

        Args:
            num_steps: Motor steps forward.
            step_back: Motor steps back afterwards, to stop dripping.
            motor_speed: Top speed in steps per second.
            accel: Acceleration in steps per second squared.
            pulse_width: Step pulse width in microseconds.
        """
        self.bus.write_registers(
            self.device, PUMP_STEPS, [num_steps, step_back, motor_speed, accel, pulse_width]
        )

    def delivery_time(self) -> float | None:
        """Return the seconds the last delivery took, or None when a read was not answered."""
        parts: list[int | None] = []
        for register in (PUMP_TIME_10_S, PUMP_TIME_100_MS, PUMP_TIME_MS):
            if parts:
                time.sleep(0.01)
            parts.append(self.bus.read_register(self.device, register))
        if None in parts:
            return None
        tens, tenths, ms = (part or 0 for part in parts)
        return (tens * 10000 + tenths * 100 + ms) / 1000
