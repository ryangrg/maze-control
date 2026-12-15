"""Stand-ins for the Modbus bus, the cue displays and the white noise."""

import types
from collections.abc import Sequence
from typing import Any

from sim import bus, maze, record
from sim.bus import ACTUATOR_IDS, PUMP_IDS, node_name


class FakeInstrument:
    """Takes the place of minimalmodbus.Instrument: records register traffic, opens no port.

    Recording at the register level keeps the real Actuator, SyringePump and RoomLights
    classes in the loop. By default every command is answered at once: holding registers
    keep the last value written, and a read of a register never written returns 0. With
    MAZE_CONTROL_SIM_BUS=firmware the device behind the address answers as its firmware
    would (sim/bus.py): it can be deaf, refuse a register, take time and fail on purpose.
    A command that fails is recorded with an `error` field and raises the error that
    minimalmodbus would raise.

    Attributes:
        port: The serial port name the program asked for. It is kept and never opened.
        address: The Modbus node ID of the device.
        serial: Holds the baudrate and timeout that the program sets on a real instrument.
        registers: The holding registers as the program last wrote them, by register number.
    """

    def __init__(self, port: str, address: int) -> None:
        self.port = port
        self.address = address
        self.serial = types.SimpleNamespace(baudrate=None, timeout=None)
        self.registers: dict[int, int] = {}
        self._node = bus.Node(address) if bus.firmware() else None

    def _apply(self, register: int, values: Sequence[int]) -> None:
        """Keep the simulated maze (sim/maze.py) in step with what the program commands."""
        if register != 0:
            return
        if self.address in ACTUATOR_IDS:
            maze.rig.actuator(ACTUATOR_IDS.index(self.address), values[0])
        elif self.address in PUMP_IDS and len(values) > 1:
            maze.rig.reward(PUMP_IDS.index(self.address), record.now())

    def _write(self, command: str, register: int, data: list[int], **details: object) -> None:
        """Send a write to the device, then store, apply and record it.

        Args:
            command: 'write_register' or 'write_registers', for the record.
            register: The number of the first register.
            data: The values, one per register.
            **details: The command's values as the record shows them.

        Raises:
            OSError: The device did not answer, refused or answered badly (firmware mode).
            ValueError: A value does not fit in a register (firmware mode).
        """
        name = node_name(self.address)
        accepted = True
        try:
            if self._node is not None:
                self._node.write(register, data, self.serial.timeout)
        except bus.InvalidResponseError as error:  # the device acted; its answer was damaged
            details['error'] = type(error).__name__
            raise
        except (OSError, ValueError) as error:
            accepted = False
            details['error'] = type(error).__name__
            raise
        finally:
            if accepted:
                for offset, value in enumerate(data):
                    self.registers[register + offset] = value
                self._apply(register, data)
            record.log(name, command, id=self.address, register=register, **details)

    def write_register(self, register: int, value: int) -> None:
        """Store one holding register, update the simulated maze and record the command.

        Args:
            register: The register number.
            value: The value to store. It is stored and recorded as given.

        Raises:
            OSError: The device did not answer, refused or answered badly (firmware mode).
            ValueError: The value does not fit in a register (firmware mode).
        """
        self._write('write_register', register, [int(value)], value=value)

    def write_registers(self, register: int, values: Sequence[int]) -> None:
        """Store consecutive holding registers, update the simulated maze and record the command.

        Args:
            register: The number of the first register.
            values: The values for that register and the ones after it. Each is converted to
                int before it is stored and recorded.

        Raises:
            OSError: The device did not answer, refused or answered badly (firmware mode).
            ValueError: A value does not fit in a register (firmware mode).
        """
        values = [int(v) for v in values]
        self._write('write_registers', register, values, values=values)

    def read_register(self, register: int) -> int:
        """Return a holding register's value, and record the read.

        Args:
            register: The register number.

        Returns:
            By default the last value written, or 0 for a register never written. In
            firmware mode the value the device holds.

        Raises:
            OSError: The device did not answer, refused or answered badly (firmware mode).
        """
        details: dict[str, object] = {}
        try:
            if self._node is not None:
                details['value'] = self._node.read(register, self.serial.timeout)
            else:
                details['value'] = self.registers.get(register, 0)
        except OSError as error:
            details['error'] = type(error).__name__
            raise
        finally:
            record.log(
                node_name(self.address),
                'read_register',
                id=self.address,
                register=register,
                **details,
            )
        value = details['value']
        return value if isinstance(value, int) else 0


def make_stimulus_display(base: Any) -> Any:
    """Return a StimulusDisplay that records display commands instead of sending them.

    Args:
        base: The program's StimulusDisplay class. Its type is not checked, because the
            program module is chosen at run time.

    Returns:
        An instance of a subclass of `base` whose three sending methods only record.
    """

    class SimStimulusDisplay(base):
        def launchStimulusDisplay(self) -> None:  # noqa: N802  name fixed by the program's interface
            record.log('display', 'launch')

        def send_string_stimulus_display(self, value: str) -> None:
            maze.rig.display_sent(value)
            record.log('display', 'send', value=value)

        def exitScript(self) -> None:  # noqa: N802  name fixed by the program's interface
            record.log('display', 'exit')

    return SimStimulusDisplay()


class SimSoundControl:
    """Takes the place of SoundControl: records noise start, stop and sound type.

    Attributes:
        volume: The last volume set, in percent of the system's master volume. It starts
            at 90.
    """

    def __init__(self) -> None:
        self.volume = 90

    def start_player(self) -> None:
        """Record that the program started the noise player."""
        record.log('sound', 'start_player')

    def stop_player(self) -> None:
        """Record that the program stopped the noise player."""
        record.log('sound', 'stop_player')

    def play_sound(self, sound_type: int | str) -> None:
        """Record that the program asked for a sound.

        Args:
            sound_type: The program's number for the sound. It is recorded as an int.
        """
        record.log('sound', 'play_sound', sound_type=int(sound_type))

    def set_volume(self, volume: int) -> None:
        """Keep and record a new volume.

        Args:
            volume: The volume in percent of the system's master volume. It is kept and
                recorded as given.
        """
        self.volume = volume
        record.log('sound', 'set_volume', volume=volume)
