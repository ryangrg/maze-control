"""
Software-in-the-loop (SIL) mode: run the control program with no rig hardware.

Set the environment variable MAZE_CONTROL_SIM=1 before starting main_ryan.py. In this mode:

- Modbus devices (barriers, pumps, room lights), the cue displays and the white noise are
  replaced by the stand-ins in sim/devices.py, which record each command (sim/record.py) and
  touch no serial port, network host or sound card.
- The tracker Pi is replaced by sim/pi.py, a mock stream on this machine of blank frames that
  carry the coordinate data; the real video workers read it unchanged.
- The program works in a scratch folder (Ubuntu/sim_run, or MAZE_CONTROL_SIM_DIR): an empty
  database built from schema.sql, copies of the *.example.json runtime files and the session
  data folder. The real MazeControl.db and local_config.json are never opened.
"""

import os
import shutil
import sqlite3

ENV_FLAG = 'MAZE_CONTROL_SIM'
ENV_DIR = 'MAZE_CONTROL_SIM_DIR'

CODE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNTIME_FILES = ['actuator_parameters', 'syringe_pump_parameters_list_30ml', 'state_variables_ryan']

# When set, the session is built from this seed instead of one made from the session number and
# the clock (main_ryan.py, add_seed), so a session's trial order can be repeated
seed = None

# Stand-in for local_config.json; nothing connects to these addresses in SIL mode
CONFIG = {'video_pi_host': '127.0.0.1', 'display_a_host': '127.0.0.1', 'display_b_host': '127.0.0.1'}


def enabled():
    return os.environ.get(ENV_FLAG, '') == '1'


def run_dir():
    return os.path.abspath(os.environ.get(ENV_DIR) or os.path.join(CODE_DIR, 'sim_run'))


def db_path():
    return os.path.join(run_dir(), 'MazeControl.db')


def data_dir():
    return os.path.join(run_dir(), 'Session Data')


def prepare():
    """Create the scratch folder, make it the working directory and start the mock Pi.

    The program opens its runtime JSON files by relative path, so changing the working
    directory points all of them at the scratch copies.
    """
    if not enabled():
        raise RuntimeError(f'sim.prepare() called without {ENV_FLAG}=1')
    os.makedirs(data_dir(), exist_ok=True)
    # The scratch folder ignores itself, so nothing in it can be committed
    with open(os.path.join(run_dir(), '.gitignore'), 'w') as f:
        f.write('*\n')
    for name in RUNTIME_FILES:
        target = os.path.join(run_dir(), name + '.json')
        if not os.path.exists(target):
            shutil.copyfile(os.path.join(CODE_DIR, name + '.example.json'), target)
    if not os.path.exists(db_path()):
        with open(os.path.join(CODE_DIR, 'schema.sql')) as f:
            schema = f.read()
        connection = sqlite3.connect(db_path())
        connection.executescript(schema)
        connection.commit()
        connection.close()
    os.chdir(run_dir())
    from sim import pi
    pi.start()
    print(f'[SIM] simulated rig; working folder {run_dir()}')


def attach(window):
    """Call after the main window exists: lets the frame-locked clock wait on the GUI thread and
    lets the mock Pi see whether the session video worker has taken a frame."""
    from sim import clock, pi
    clock.attach_gui()

    def consumed(time_stamp):
        if window.state_session_video[0] != 1:
            return True  # no session video worker to wait for
        try:
            worker = window.worker_trsv
            return (not worker.thread_running) or worker.session_video_offset_time == time_stamp
        except (AttributeError, RuntimeError):
            return True

    pi.start().consumed = consumed
