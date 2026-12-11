"""Stand-ins for the Modbus bus, the cue displays and the white noise."""

import types

from sim import maze, record

# Node IDs as assigned in main_ryan.py (MainWindow.init_shared_objects)
ACTUATOR_IDS = [1, 2, 3, 5, 6, 7, 9, 10, 11, 13, 14, 15, 18, 19, 20, 17]
PUMP_IDS = [4, 16, 12, 8]
LIGHT_ID = 21


def node_name(address):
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
    """

    def __init__(self, port, address):
        self.port = port
        self.address = address
        self.serial = types.SimpleNamespace(baudrate=None, timeout=None)
        self.registers = {}

    def _apply(self, register, values):
        """Keep the simulated maze (sim/maze.py) in step with what the program commands."""
        if register != 0:
            return
        if self.address in ACTUATOR_IDS:
            maze.rig.actuator(ACTUATOR_IDS.index(self.address), values[0])
        elif self.address in PUMP_IDS and len(values) > 1:
            maze.rig.reward(PUMP_IDS.index(self.address), record.now())

    def write_register(self, register, value):
        self.registers[register] = value
        self._apply(register, [int(value)])
        record.log(
            node_name(self.address),
            'write_register',
            id=self.address,
            register=register,
            value=value,
        )

    def write_registers(self, register, values):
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

    def read_register(self, register):
        value = self.registers.get(register, 0)
        record.log(
            node_name(self.address),
            'read_register',
            id=self.address,
            register=register,
            value=value,
        )
        return value


def make_stimulus_display(base):
    """Return a StimulusDisplay (class `base`) that records display commands instead of sending them."""

    class SimStimulusDisplay(base):
        def launchStimulusDisplay(self):
            record.log('display', 'launch')

        def send_string_stimulus_display(self, value):
            maze.rig.display_sent(value)
            record.log('display', 'send', value=value)

        def exitScript(self):
            record.log('display', 'exit')

    return SimStimulusDisplay()


class SimSoundControl:
    """Takes the place of SoundControl: records noise start, stop and sound type."""

    def __init__(self):
        self.volume = 90

    def start_player(self):
        record.log('sound', 'start_player')

    def stop_player(self):
        record.log('sound', 'stop_player')

    def play_sound(self, sound_type):
        record.log('sound', 'play_sound', sound_type=int(sound_type))

    def set_volume(self, volume):
        self.volume = volume
        record.log('sound', 'set_volume', volume=volume)
