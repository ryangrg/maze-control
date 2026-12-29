"""Headless check that the program starts in SIL mode and its device commands are recorded.

Run from the Ubuntu folder:
    MAZE_CONTROL_SIM=1 QT_QPA_PLATFORM=offscreen python -m sim.smoke
Refuses to run without MAZE_CONTROL_SIM=1, so it can never drive the real rig.
"""

import os
import sys
import time
from typing import Any

import sim
import sim.tracker

if not sim.enabled():
    sys.exit('Set MAZE_CONTROL_SIM=1; this check must not run against the real rig.')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from sim import record
from sim.devices import FakeInstrument

sys.path.insert(0, sim.CODE_DIR)

program: Any = sim.load_program()  # main_ryan, or the one MAZE_CONTROL_SIM_PROGRAM names
assert getattr(program, 'modbus', program.mzc).Instrument is FakeInstrument, (
    'the serial bus was not replaced'
)
from PyQt5.QtWidgets import QApplication  # noqa: E402 (Qt is loaded after the simulation guard and the program)


def commands(device: str) -> list[dict[str, Any]]:
    """List the recorded commands sent to one simulated device, oldest first.

    Args:
        device: The device's name in the record (sim/record.py), such as 'pi' or 'actuator[0]'.

    Returns:
        The matching entries of record.events.
    """
    sim.settle()
    return [e for e in record.events if e['device'] == device]


def main() -> None:
    """Start the program in SIL mode and check its device commands one device at a time.

    The checks cover the window and its database, a door raised and lowered, the infrared
    lights, the sound player and the video-only worker reading the mock Pi stream. Any failed
    assertion ends the check. The waits are in real time.
    """
    sim.prepare()
    app = QApplication(sys.argv)
    window = program.MainWindow()
    sim.attach(window)
    assert 'SIMULATION' in window.windowTitle()
    assert window.db_connection.databaseName() == sim.db_path()
    assert commands('display')[0]['command'] == 'launch'

    window.control_actuator(0)
    up = commands('actuator[0]')[-1]
    assert up['id'] == 1 and up['register'] == 0 and up['values'][0] == 1, up
    window.control_actuator(0)
    assert commands('actuator[0]')[-1]['values'][0] == 2

    window.control_IR_lights_on()
    assert commands('lights')[-1]['register'] == 1
    window.control_IR_lights_off()

    window.mp_start_sound_process()
    window.mp_play_sound(1)
    window.mp_stop_sound_process()
    assert [e['command'] for e in commands('sound')] == [
        'start_player',
        'play_sound',
        'stop_player',
    ]

    # the real video-only worker, reading the mock Pi stream (it waits 3 s before asking for frames)
    window.thread_run_video()
    deadline = time.time() + 6
    while time.time() < deadline and not commands('pi'):
        app.processEvents()
        time.sleep(0.02)
    assert commands('pi')[0]['command'] == 'start'
    program.sim.tracker.subject.move_to(7)
    deadline = time.time() + 1
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)
    assert list(window.video_coordinate_stream) == [7, 118, 62], window.video_coordinate_stream
    assert int(program.WorkerVideoThread.zone) == 7
    window.thread_close_video()
    deadline = time.time() + 2
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)
    assert commands('pi')[-1]['command'] == 'stop'

    window.close()
    print(f'[SIM] smoke check passed: {len(record.events)} device commands recorded')


if __name__ == '__main__':
    main()
