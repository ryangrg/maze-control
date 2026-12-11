"""Stand-ins for the Modbus bus, the cue displays and the white noise."""

import types
from collections.abc import Sequence
from typing import Any

from sim import maze, record

# Node IDs as assigned in main_ryan.py (MainWindow.init_shared_objects)
ACTUATOR_IDS = [1, 2, 3, 5, 6, 7, 9, 10, 11, 13, 14, 15, 18, 19, 20, 17]
PUMP_IDS = [4, 16, 12, 8]
LIGHT_ID = 21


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


class FakeInstrument:
    """Takes the place of minimalmodbus.Instrument: records register traffic, opens no port.

    Recording at the register level keeps the real Actuator, SyringePump and RoomLights
    classes in the loop. Holding registers keep the last value written; a read of a register
    never written returns 0.

    Attributes:
        port: The serial port name the program asked for. It is kept and never opened.
        address: The Modbus node ID of the device.
        serial: Holds the baudrate and timeout that the program sets on a real instrument.
        registers: The holding registers written so far, by register number.
    """

    def __init__(self, port: str, address: int) -> None:
        self.port = port
        self.address = address
        self.serial = types.SimpleNamespace(baudrate=None, timeout=None)
        self.registers: dict[int, int] = {}

    def _apply(self, register: int, values: Sequence[int]) -> None:
        """Keep the simulated maze (sim/maze.py) in step with what the program commands."""
        if register != 0:
            return
        if self.address in ACTUATOR_IDS:
            maze.rig.actuator(ACTUATOR_IDS.index(self.address), values[0])
        elif self.address in PUMP_IDS and len(values) > 1:
            maze.rig.reward(PUMP_IDS.index(self.address), record.now())

    def write_register(self, register: int, value: int) -> None:
        """Store one holding register, update the simulated maze and record the command.

        Args:
            register: The register number.
            value: The value to store. It is stored and recorded as given.
        """
        self.registers[register] = value
        self._apply(register, [int(value)])
        record.log(
            node_name(self.address),
            'write_register',
            id=self.address,
            register=register,
            value=value,
        )

    def write_registers(self, register: int, values: Sequence[int]) -> None:
        """Store consecutive holding registers, update the simulated maze and record the command.

        Args:
            register: The number of the first register.
            values: The values for that register and the ones after it. Each is converted to
                int before it is stored and recorded.
        """
        values = [int(v) for v in values]
        for offset, value in enumerate(values):
            self.registers[register + offset] = value
        self._apply(register, values)
        record.log(
            node_name(self.address),
            'write_registers',
            id=self.address,
            register=register,
            values=values,
        )

    def read_register(self, register: int) -> int:
        """Return the last value written to a holding register, and record the read.

        Args:
            register: The register number.

        Returns:
            The stored value, or 0 for a register never written.
        """
        value = self.registers.get(register, 0)
        record.log(
            node_name(self.address),
            'read_register',
            id=self.address,
            register=register,
            value=value,
        )
        return value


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
