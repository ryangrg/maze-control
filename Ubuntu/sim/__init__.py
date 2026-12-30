"""Software-in-the-loop (SIL) mode: run the control program with no rig hardware.

Set the environment variable MAZE_CONTROL_SIM=1 before starting main_ryan.py. In this mode:

- Modbus devices (barriers, pumps, room lights), the cue displays and the white noise are
  replaced by the stand-ins in sim/devices.py, which record each command (sim/record.py) and
  touch no serial port, network host or sound card.
  By default every Modbus command is answered at once. With MAZE_CONTROL_SIM_BUS=firmware the
  devices answer as their firmware would, and faults can be injected (sim/bus.py).
- The tracker Pi is replaced by sim/pi.py, a mock stream on this machine of blank frames that
  carry the coordinate data. The real video workers read it unchanged.
- With MAZE_CONTROL_SIM_RAT set, a walking rat (sim/rat.py) runs each session. Otherwise the
  subject is moved by hand from a panel of zone buttons. A "Simulated room" window (sim/room.py)
  shows the maze from above. For a watched run faster than real time, use the frame-locked
  clock held to a pace: MAZE_CONTROL_SIM_CLOCK=frame MAZE_CONTROL_SIM_PACE=<n times real time>.
- The program works in a scratch folder (Ubuntu/sim_run, or MAZE_CONTROL_SIM_DIR): an empty
  database built from schema.sql, copies of the *.example.json runtime files and the session
  data folder. The real MazeControl.db and local_config.json are never opened.
"""

import os
import shutil
import sqlite3
from types import ModuleType
from typing import Any

ENV_FLAG = 'MAZE_CONTROL_SIM'
ENV_DIR = 'MAZE_CONTROL_SIM_DIR'


CODE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNTIME_FILES = ['actuator_parameters', 'syringe_pump_parameters_list_30ml', 'state_variables_ryan']

# When set, the session is built from this seed instead of one made from the session number and
# the clock (main_ryan.py, add_seed), so a session's trial order can be repeated
seed: int | None = None

# The mock Pi's address. MAZE_CONTROL_SIM_INSTANCE=<n> gives each of several simulated programs
# running side by side its own loopback address (127.0.0.1 + n; Linux answers on all of 127/8),
# so their tracker streams, which use fixed ports, do not collide.
HOST = f'127.0.0.{1 + int(os.environ.get("MAZE_CONTROL_SIM_INSTANCE", "0") or 0)}'

# Stand-in for local_config.json; only the mock Pi is ever connected to in SIL mode
CONFIG = {'video_pi_host': HOST, 'display_a_host': HOST, 'display_b_host': HOST}


def load_program() -> ModuleType:
    """Import the control program under test and return it as a module.

    MAZE_CONTROL_SIM_PROGRAM names it (the file name without .py). The default is main_ryan.
    The harness loads the program only through here, so the same checks run on the original
    and on a refactored copy and their captures can be compared.

    Returns:
        The program's module. Which module it is, is decided at run time.
    """
    import importlib
    import sys

    if CODE_DIR not in sys.path:
        sys.path.insert(0, CODE_DIR)
    program = importlib.import_module(os.environ.get('MAZE_CONTROL_SIM_PROGRAM') or 'main_ryan')
    from sim import lines

    lines.install(program)  # records the lines that run, when MAZE_CONTROL_SIM_LINES is set
    return program


def enabled() -> bool:
    """Say whether SIL mode is switched on (MAZE_CONTROL_SIM=1)."""
    return os.environ.get(ENV_FLAG, '') == '1'


def run_dir() -> str:
    """Return the absolute path of the scratch folder the simulated program works in.

    The folder is MAZE_CONTROL_SIM_DIR when that variable is set, and Ubuntu/sim_run otherwise.
    """
    return os.path.abspath(os.environ.get(ENV_DIR) or os.path.join(CODE_DIR, 'sim_run'))


def db_path() -> str:
    """Return the path of the scratch database, MazeControl.db in the scratch folder."""
    return os.path.join(run_dir(), 'MazeControl.db')


def data_dir() -> str:
    """Return the path of the session data folder inside the scratch folder."""
    return os.path.join(run_dir(), 'Session Data')


def prepare() -> None:
    """Create the scratch folder, make it the working directory and start the mock Pi.

    The program opens its runtime JSON files by relative path, so changing the working
    directory points all of them at the scratch copies.

    Raises:
        RuntimeError: If SIL mode is not switched on (MAZE_CONTROL_SIM is not 1).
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
    from sim import pi, printed

    printed.install()
    pi.start()
    print(f'[SIM] simulated rig; working folder {run_dir()}')


def headless() -> bool:
    """Say whether this is a headless run (MAZE_CONTROL_SIM_HEADLESS=1).

    A headless run is for checking logic only. The session video worker still receives and
    decodes every frame, and the coordinate CSV and database rows are written, but no frame is
    drawn in the window and no video file is written.
    """
    return os.environ.get('MAZE_CONTROL_SIM_HEADLESS', '') == '1'


video_frames_written = 0  # frames the program has handed to a video file, in this process


class _CountingVideoWriter:
    """Stands in for cv2.VideoWriter: counts the frames written.

    In a headless run it writes no file. Writing a frame is the last thing a video worker does
    with it, so the count tells the mock Pi when the worker has finished with a frame (see
    MockPi._wait_until_consumed).
    """

    real: Any = None  # the real cv2.VideoWriter; None in a headless run

    def __init__(self, *args: object) -> None:
        self._writer = self.real(*args) if self.real else None

    def write(self, frame: object) -> None:
        global video_frames_written
        if self._writer:
            self._writer.write(frame)
        video_frames_written += 1

    def release(self) -> None:
        if self._writer:
            self._writer.release()


class _Cv2WithCountedVideoFiles:
    """cv2 as the program sees it: everything unchanged but VideoWriter."""

    VideoWriter = _CountingVideoWriter

    def __init__(self, cv2: ModuleType) -> None:
        self._cv2 = cv2

    def __getattr__(self, name: str) -> Any:
        return getattr(self._cv2, name)


def _count_video_output(window: Any) -> None:
    import sys

    program: Any = sys.modules[type(window).__module__]
    if not isinstance(program.cv2, _Cv2WithCountedVideoFiles):
        _CountingVideoWriter.real = None if headless() else program.cv2.VideoWriter
        program.cv2 = _Cv2WithCountedVideoFiles(program.cv2)
    if headless():
        window.display_video = lambda *args: None  # the slot the video workers' frames are drawn by


_window: Any = None  # the main window given to attach()


def settle() -> None:
    """Wait until the window's bus and cue displays have sent every command posted to them.

    The new program hands its device commands to threads of their own, so a check that reads
    the device record right after a click calls this first. Does nothing for a program
    without them.
    """
    for name in ('modbus_bus', 'display_queue'):
        poster = getattr(_window, name, None)
        if poster is not None:
            poster.finish()


def attach(window: Any) -> None:
    """Connect the harness to the program's main window.

    Call after the main window exists. It lets the frame-locked clock wait on the GUI thread
    and lets the mock Pi see whether the session video worker has taken a frame.

    Args:
        window: The control program's main window. Its type is not checked, because the
            program module is chosen at run time.
    """
    from sim import clock, pi

    global _window
    _window = window
    clock.attach_gui()
    _count_video_output(window)

    def consumed(time_stamp: int) -> bool:
        if window.state_session_video[0] != 1:
            return True  # no session video worker to wait for
        try:
            worker = window.worker_trsv
            return (not worker.thread_running) or worker.session_video_offset_time == time_stamp
        except (AttributeError, RuntimeError):
            return True

    # The session video worker asks the Pi to stop one frame after it is told to. Until that
    # request arrives no session time may pass, or the number of frames sent in between would
    # depend on the machine's speed.
    def took(time_stamp: int) -> bool:
        try:
            return window.worker_trsv.session_video_offset_time == time_stamp
        except (AttributeError, RuntimeError):
            return False

    def stopping() -> bool:
        try:
            return not window.worker_trsv.thread_running
        except (AttributeError, RuntimeError):
            return False

    mock_pi = pi.start()
    mock_pi.consumed, mock_pi.took, mock_pi.stopping = consumed, took, stopping
    mock_pi.written = lambda: video_frames_written

    # MAZE_CONTROL_SIM_RAT=<share of trials with a mistake, e.g. 0 or 0.25>: the walking rat runs
    # every session started in this program (sim/rat.py). Without it the subject is moved by hand.
    if os.environ.get('MAZE_CONTROL_SIM_RAT', '') != '':
        from sim.rat import rat

        rat.start(window, error_rate=float(os.environ['MAZE_CONTROL_SIM_RAT']), place_at_start=True)
