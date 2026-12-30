"""Show the cue on one pair of maze monitors, as the control computer commands.

Runs on a display Pi in place of StimulusDisplayRaspiZeroMQ_A.py and _B.py, with the same
port, commands, answers and pictures. The control program launches the display script by
the name StimulusDisplayRaspiZeroMQ.py, so this file is installed on each Pi under it.

Each display Pi drives two monitors as one wide screen. The control computer sends one
command at a time (REP socket) and gets one answer for each. The script waits for a command
and does nothing in between, because the pictures are still images, so a command is taken
as soon as it arrives. A command that changes the picture is answered after the picture is
on the screen, so the time of the answer is the time of the change. Every command is
answered, also one the script does not know, because the control computer waits for the
answer.

Settings come from a JSON file, display.json next to this script unless another is named
on the command line (display_A.json and display_B.json in the repository):

    port        the port to listen on
    cue_right   the command that shows the cue on the right monitor of the pair
    cue_left    the command that shows the cue on the left monitor of the pair

Commands, with the answer in brackets where it is not the command's own number:

    Start   [this process's ID]
    1       black
    2 to 5  the cue for one orientation of the maze: this Pi draws the cue for its two
            commands and shows black for the other two
    6       white
    7       grey
    8       end the program
    9       [9 and the process ID] asks whether the script is running
    10, 11  monitor signal off, on
    other   [unknown and the text] nothing changes

Written for the display Pis as they are: Python 3.7 and pygame 1.9. The log goes to the
standard error stream, which the launcher on the Pi writes to ~/Python/ZMQ_output.txt.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, NamedTuple

import pygame  # type: ignore[import-not-found]  # not installed where mypy runs
import zmq

log = logging.getLogger('display')

HERE = Path(__file__).resolve().parent
SETTINGS_FILE = HERE / 'display.json'
CUE_IMAGE = HERE / 'StaticStim' / 'TriangleStim.png'

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GREY = (113, 113, 113)

START = 'Start'
BLANK = 1
CUES = (2, 3, 4, 5)
ALL_WHITE = 6
ALL_GREY = 7
EXIT = 8
RUNNING = 9
POWER_OFF = 10
POWER_ON = 11
FILLS = {BLANK: BLACK, ALL_WHITE: WHITE, ALL_GREY: GREY}
POWER = {POWER_OFF: False, POWER_ON: True}

POWER_COMMAND = 'vcgencmd'  # the Pi's tool that switches the monitor signal
POWER_TIMEOUT = 5.0  # seconds given to it
REPLY_LINGER_MS = 1000  # time the last answer is given to leave before the socket closes


class Settings(NamedTuple):
    """What tells one display Pi from the other.

    Attributes:
        port: The port the control computer sends commands to.
        cue_right: The command that shows the cue on the right monitor of the pair.
        cue_left: The command that shows the cue on the left monitor of the pair.
    """

    port: int
    cue_right: int
    cue_left: int


def load_settings(path: Path) -> Settings:
    """Read a display Pi's settings from a JSON file.

    Args:
        path: The file, with the whole numbers `port`, `cue_right` and `cue_left`.

    Returns:
        The settings.

    Raises:
        ValueError: If a value is missing, is not a whole number, or a cue command is not
            one of the four cue commands.
    """
    with open(path) as f:
        values = json.load(f)
    for name in Settings._fields:
        if not isinstance(values.get(name), int) or isinstance(values[name], bool):
            raise ValueError(f'{path}: "{name}" must be a whole number')
    settings = Settings(*(values[name] for name in Settings._fields))
    if settings.cue_right not in CUES or settings.cue_left not in CUES:
        raise ValueError(f'{path}: the cue commands must be among {CUES}')
    return settings


class Screen:
    """The pair of monitors, as one picture twice as wide as a monitor.

    Opening it takes the whole screen and hides the mouse pointer.

    Attributes:
        size: Width and height of the picture, in pixels.
    """

    def __init__(self, settings: Settings) -> None:
        pygame.init()
        pygame.mouse.set_visible(False)
        info = pygame.display.Info()
        self.size = (info.current_w, info.current_h)
        self._surface = pygame.display.set_mode(self.size, pygame.FULLSCREEN | pygame.DOUBLEBUF)
        self._cue = pygame.image.load(str(CUE_IMAGE)).convert_alpha()
        self._cue.set_colorkey(WHITE, pygame.RLEACCEL)
        # the cue's top left corner for each of this Pi's two cue commands, in pixels
        self._cue_at = {settings.cue_right: (self.size[0] // 2, 0), settings.cue_left: (0, 0)}

    def show(self, colour: tuple[int, int, int], cue_command: int | None = None) -> None:
        """Fill the picture with one colour, draw the cue if it belongs here, and show it.

        Args:
            colour: Red, green and blue, each 0 to 255.
            cue_command: A cue command, or None for no cue. The cue is drawn only for this
                Pi's two cue commands. For the other two the picture is the colour alone.
        """
        self._surface.fill(colour)
        position = self._cue_at.get(cue_command) if cue_command is not None else None
        if position is not None:
            self._surface.blit(self._cue, position)
        pygame.display.flip()

    def keep_alive(self) -> None:
        """Let pygame handle the desktop's messages, so the window is not taken as hung."""
        pygame.event.pump()

    def close(self) -> None:
        """Give the screen back."""
        pygame.quit()


def monitor_power(on: bool) -> None:
    """Switch the signal to the monitors on or off, and wait until that is done.

    A failure is logged and not raised: the command is still answered.

    Args:
        on: True for on, False for off.
    """
    tool = shutil.which(POWER_COMMAND)
    if tool is None:
        log.error('%s not found, monitor signal left as it is', POWER_COMMAND)
        return
    try:
        subprocess.run(  # noqa: S603 (a fixed command, no shell)
            [tool, 'display_power', '1' if on else '0'],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=POWER_TIMEOUT,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        log.exception('monitor signal not switched %s', 'on' if on else 'off')


def answer(text: str, screen: Screen, pid: int) -> tuple[str, bool]:
    """Carry out one command and give its answer.

    Args:
        text: The command as received.
        screen: The monitors.
        pid: This process's ID.

    Returns:
        The answer to send, and whether the program goes on (False after the exit command).
    """
    if text == START:
        return str(pid), True
    try:
        command = int(text)
    except ValueError:
        return f'unknown {text}', True
    if command in FILLS:
        screen.show(FILLS[command])
    elif command in CUES:
        screen.show(BLACK, command)
    elif command in POWER:
        monitor_power(POWER[command])
    elif command == RUNNING:
        return f'{RUNNING} {pid}', True
    elif command != EXIT:
        return f'unknown {text}', True
    return str(command), command != EXIT


def serve(server: Any, screen: Screen, pid: int) -> None:
    """Answer commands until the exit command.

    Args:
        server: The REP socket the commands arrive on.
        screen: The monitors.
        pid: This process's ID.
    """
    running = True
    while running:
        text = server.recv_string()
        started = time.perf_counter()
        try:
            screen.keep_alive()
            reply, running = answer(text, screen, pid)
        except pygame.error:
            # the control computer is waiting, so a command that failed is answered too
            log.exception('command %s failed', text)
            reply = f'error {text}'
        server.send_string(reply)
        log.info(
            '%s answered %s after %.1f ms', text, reply, (time.perf_counter() - started) * 1000
        )


def main() -> None:
    """Run the display from launch until the control computer sends the exit command."""
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    settings = load_settings(Path(sys.argv[1]) if len(sys.argv) > 1 else SETTINGS_FILE)
    pid = os.getpid()
    screen = Screen(settings)
    log.info('process %d, %s, picture %d x %d', pid, settings, *screen.size)
    context = zmq.Context()
    try:
        server = context.socket(zmq.REP)
        server.setsockopt(zmq.LINGER, REPLY_LINGER_MS)
        server.bind(f'tcp://*:{settings.port}')
        serve(server, screen, pid)
    finally:
        screen.close()
        context.destroy()
    log.info('closed')


if __name__ == '__main__':
    main()
