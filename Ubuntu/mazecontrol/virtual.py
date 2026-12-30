"""Virtual session mode: the control program run against the simulated maze, from its own window.

The Run Virtual button restarts the program in simulation (the `sim` package): no serial
port, no Pi and no sound card is used. A simulated rat walks each session that is started,
and a second window draws the maze with its barriers, cues and wells. The purpose is for the
person who designed a session type to watch it run. The checks in `sim/` test the data.

Everything a virtual session writes goes to one folder, `virtual_run`, made new at every
switch into virtual mode: a copy of the database (so the subjects are there), copies of the
parameter files, the session files and the logs. The real database and data folder are not
written to. The same button, then named Back To Real Maze, restarts the program on the rig.
"""

import os
import shutil
import sqlite3
import sys

import sim

ENV = 'MAZE_CONTROL_VIRTUAL'
FOLDER = 'virtual_run'
MISTAKES = 0.25  # share of trials on which the simulated rat goes to a wrong well first
# What the speed box offers, and the number of times real time each stands for.
SPEEDS = {'Real time': 1, '2 times real time': 2, '4 times real time': 4, '10 times real time': 10}
DEFAULT_SPEED = '4 times real time'
# The environment variables that make a virtual run, so that going back can remove them.
_KEYS = (
    ENV,
    sim.ENV_FLAG,
    sim.ENV_DIR,
    'MAZE_CONTROL_SIM_CLOCK',
    'MAZE_CONTROL_SIM_PACE',
    'MAZE_CONTROL_SIM_RAT',
    'MAZE_CONTROL_SIM_INSTANCE',
)


def active() -> bool:
    """Say whether the program was started in virtual session mode."""
    return os.environ.get(ENV, '') == '1'


def folder(base: str) -> str:
    """Return the path of the virtual run folder inside `base`."""
    return os.path.join(base, FOLDER)


def prepare(database: str, parameters: str, target: str) -> None:
    """Make the virtual run folder anew, with a copy of the database and the parameter files.

    Args:
        database: Path of the database the program is using. It is read, never written.
        parameters: Folder that holds the program's parameter files.
        target: The virtual run folder. Whatever an earlier virtual run left there is deleted.

    Raises:
        ValueError: If `target` is not named as a virtual run folder, so that nothing else
            can be deleted by mistake.
    """
    if os.path.basename(os.path.normpath(target)) != FOLDER:
        raise ValueError(f'{target} is not a {FOLDER} folder')
    shutil.rmtree(target, ignore_errors=True)
    os.makedirs(target)
    with open(os.path.join(target, '.gitignore'), 'w') as f:
        f.write('*\n')  # the folder ignores itself, so nothing in it can be committed
    source = sqlite3.connect(f'file:{database}?mode=ro', uri=True)
    copy = sqlite3.connect(os.path.join(target, 'MazeControl.db'))
    with copy:
        source.backup(copy)
    copy.close()
    source.close()
    for name in sim.RUNTIME_FILES:
        file = os.path.join(parameters, name + '.json')
        if os.path.exists(file):
            shutil.copyfile(file, os.path.join(target, name + '.json'))


def environment(base: dict[str, str], target: str, speed: float) -> dict[str, str]:
    """Return the environment that starts the program in virtual session mode.

    Args:
        base: The environment of the running program.
        target: The virtual run folder.
        speed: How many times real time a session runs.

    Returns:
        A copy of `base` with the simulation switched on.
    """
    env = real_environment(base)
    env[ENV] = '1'
    env[sim.ENV_FLAG] = '1'
    env[sim.ENV_DIR] = target
    env['MAZE_CONTROL_SIM_CLOCK'] = 'frame'
    env['MAZE_CONTROL_SIM_PACE'] = f'{speed:g}'
    env['MAZE_CONTROL_SIM_RAT'] = f'{MISTAKES:g}'
    if sys.platform.startswith('linux'):
        # a loopback address of its own, so a check running on this machine is not in the way
        env['MAZE_CONTROL_SIM_INSTANCE'] = '99'
    return env


def real_environment(base: dict[str, str]) -> dict[str, str]:
    """Return a copy of `base` without anything that switches the simulation on."""
    return {name: value for name, value in base.items() if name not in _KEYS}


def switch(speed: float | None, database: str, script: str) -> None:
    """Start the program again, in virtual session mode or back on the real maze.

    Call after the window has closed. This program is replaced by the new one.

    Args:
        speed: Times real time for virtual mode, or None to go back to the real maze.
        database: Path of the database the closed window was using.
        script: Path of the control program's file.
    """
    code_dir = os.path.dirname(os.path.abspath(script))
    if speed is None:
        env = real_environment(dict(os.environ))
    else:
        # under the checks the program is already simulated, and works in a scratch folder
        target = folder(sim.run_dir() if sim.enabled() else code_dir)
        prepare(database, os.getcwd(), target)
        env = environment(dict(os.environ), target, speed)
    restart(env, script)


def restart(env: dict[str, str], script: str) -> None:
    """Replace this program by a new run of `script` with the environment `env`."""
    os.chdir(os.path.dirname(os.path.abspath(script)))
    sys.stdout.flush()
    sys.stderr.flush()
    os.execve(sys.executable, [sys.executable, os.path.abspath(script)], env)  # noqa: S606
