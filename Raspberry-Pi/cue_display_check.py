"""Check cue_display.py on any computer, without a monitor.

    python Raspberry-Pi/cue_display_check.py

On a display Pi, whose pygame has no video driver that works without a monitor, the check
uses the monitors, and the pictures appear on them for a few seconds:

    SDL_VIDEODRIVER=x11 DISPLAY=:0 python3 cue_display_check.py

Three checks. The picture after every picture command is the same, pixel for pixel, as the
picture of the script it replaces, for each display Pi (StimulusDisplayRaspiZeroMQ_A.py and
_B.py, run here with a stand-in for their socket). The settings file is refused when a
value is missing or wrong, and the monitor signal command is the Pi's. And the whole
program, started as on a Pi, answers every command, also unknown ones, takes commands sent
with no pause between them without the 200 ms wait of the old scripts, and ends on the exit
command.

Needs pygame and pyzmq. Uses port 5003. Runs with Python 3.7, as on the display Pis.
"""

from __future__ import annotations

import contextlib
import json
import os
import runpy
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')  # no monitor is used unless one is asked for

import pygame  # type: ignore[import-not-found]  # noqa: E402 (after the video driver is chosen; not installed where mypy runs)
import zmq  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cue_display  # noqa: E402

SIZE = (2560, 720)  # two monitors of 1280 x 720 side by side, as on the Pis
PICTURE_COMMANDS = ['1', '2', '3', '4', '5', '6', '7', '2', '1', '5', '3']
PORT = 5003
WAIT_MS = 5000
OLD_LOOP = 0.2  # seconds the old scripts waited before they listened again
QUICK = 20  # commands sent with no pause between them


_set_mode = pygame.display.set_mode


def window(size: tuple[int, int], flags: int = 0) -> Any:
    """Open a picture of the asked size.

    Stands in for pygame.display.set_mode: without a monitor the whole screen has a size
    of its own, so the request for the whole screen is left out.

    Args:
        size: Width and height, in pixels.
        flags: Ignored.

    Returns:
        The picture's surface.
    """
    return _set_mode(size)


class DoneError(Exception):
    """Raised by the stand-in socket when its commands are used up, to end an old script."""


class ScriptedSocket:
    """Stands in for an old script's socket: gives it commands and keeps each picture."""

    def __init__(self, commands: list[str]) -> None:
        self._waiting = list(commands)
        self.answers: list[str] = []
        self.pictures: list[bytes] = []

    def bind(self, address: str) -> None:
        """Take the address and do nothing."""

    def recv_string(self) -> str:
        """Keep the picture the last command left, then give the next command."""
        surface = pygame.display.get_surface()
        if surface is not None and len(self.answers) > 1:  # the first answer is to 'Start'
            self.pictures.append(pygame.image.tostring(surface, 'RGB'))
        if not self._waiting:
            raise DoneError
        return self._waiting.pop(0)

    def send_string(self, text: str) -> None:
        """Keep an answer."""
        self.answers.append(text)

    def close(self) -> None:
        """Do nothing."""


def old_pictures(script: str) -> tuple[list[str], list[bytes]]:
    """Run an old display script on the picture commands.

    Args:
        script: The script's file name in this folder.

    Returns:
        Its answers to the picture commands, and the picture after each, as RGB bytes.
    """
    socket = ScriptedSocket(['Start', *PICTURE_COMMANDS])
    context = SimpleNamespace(socket=lambda kind: socket, term=lambda: None)
    info = SimpleNamespace(current_w=SIZE[0], current_h=SIZE[1])
    clock = SimpleNamespace(tick=lambda rate: None)
    here = os.getcwd()
    os.chdir(HERE)  # the old scripts find the cue image from the working folder
    try:
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(zmq, 'Context', lambda: context))
            stack.enter_context(mock.patch.object(pygame.display, 'Info', lambda: info))
            stack.enter_context(mock.patch.object(pygame.display, 'set_mode', window))
            stack.enter_context(mock.patch.object(pygame.time, 'Clock', lambda: clock))
            stack.enter_context(mock.patch('builtins.print'))
            try:
                runpy.run_path(str(HERE / script), run_name='__main__')
            except DoneError:
                pass
    finally:
        os.chdir(here)
        pygame.quit()
    return socket.answers[1:], socket.pictures


def new_pictures(settings_file: str) -> tuple[list[str], list[bytes]]:
    """Give cue_display.py the picture commands, with one Pi's settings.

    Args:
        settings_file: The settings file's name in this folder.

    Returns:
        Its answers, and the picture after each command, as RGB bytes.
    """
    info = SimpleNamespace(current_w=SIZE[0], current_h=SIZE[1])
    answers, pictures = [], []
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(pygame.display, 'Info', lambda: info))
        stack.enter_context(mock.patch.object(pygame.display, 'set_mode', window))
        screen = cue_display.Screen(cue_display.load_settings(HERE / settings_file))
    try:
        for command in PICTURE_COMMANDS:
            reply, running = cue_display.answer(command, screen, 1)
            assert running, command
            answers.append(reply)
            pictures.append(pygame.image.tostring(pygame.display.get_surface(), 'RGB'))
    finally:
        screen.close()
    return answers, pictures


def check_pictures() -> None:
    """Compare the pictures and answers with those of the two old scripts."""
    for pi in 'AB':
        old_answers, old = old_pictures(f'StimulusDisplayRaspiZeroMQ_{pi}.py')
        new_answers, new = new_pictures(f'display_{pi}.json')
        assert old_answers == new_answers == PICTURE_COMMANDS, (old_answers, new_answers)
        assert len(old) == len(new) == len(PICTURE_COMMANDS), (len(old), len(new))
        different = [c for c, a, b in zip(PICTURE_COMMANDS, old, new) if a != b]
        assert not different, f'Pi {pi}: pictures differ after commands {different}'
        kinds = len(set(new))
        assert kinds == 5, f'Pi {pi}: {kinds} different pictures, expected 5'
        print(
            f'passed  pictures: Pi {pi}, {len(new)} commands, {kinds} different pictures, '
            f'each equal to the old script at {SIZE[0]} x {SIZE[1]}'
        )


def check_settings_and_power() -> None:
    """Check what the settings file refuses, and the command for the monitor signal."""
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / 'display.json'
        for bad in (
            {},
            {'port': 5001, 'cue_right': 2},
            {'port': '5001', 'cue_right': 2, 'cue_left': 3},
            {'port': 5001, 'cue_right': 2, 'cue_left': 9},
            {'port': 5001, 'cue_right': True, 'cue_left': 3},
        ):
            file.write_text(json.dumps(bad))
            try:
                cue_display.load_settings(file)
            except ValueError:
                continue
            raise AssertionError(f'accepted {bad}')
    assert cue_display.load_settings(HERE / 'display_A.json') == (5001, 2, 3)
    assert cue_display.load_settings(HERE / 'display_B.json') == (5002, 4, 5)
    for on, digit in ((True, '1'), (False, '0')):
        with contextlib.ExitStack() as stack:
            stack.enter_context(
                mock.patch.object(cue_display.shutil, 'which', lambda name: '/usr/bin/' + name)
            )
            run = stack.enter_context(mock.patch.object(cue_display.subprocess, 'run'))
            cue_display.monitor_power(on)
        assert run.call_args[0][0] == ['/usr/bin/vcgencmd', 'display_power', digit], run.call_args
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(cue_display.shutil, 'which', lambda name: None))
        run = stack.enter_context(mock.patch.object(cue_display.subprocess, 'run'))
        stack.enter_context(mock.patch.object(cue_display.log, 'error'))
        cue_display.monitor_power(True)
    assert not run.called
    print("passed  settings: 5 wrong files refused, both Pis' files read; monitor signal command")


def ask(client: Any, text: str) -> tuple[str, float]:
    """Send one command to the running program.

    Args:
        client: The REQ socket.
        text: The command.

    Returns:
        The answer, and the seconds it took.
    """
    started = time.perf_counter()
    client.send_string(text)
    assert client.poll(WAIT_MS), f'no answer to {text!r}'
    return client.recv_string(), time.perf_counter() - started


def check_program() -> None:
    """Start the program as on a Pi and talk to it over its socket."""
    with tempfile.TemporaryDirectory() as folder:
        settings = Path(folder) / 'display.json'
        settings.write_text(json.dumps({'port': PORT, 'cue_right': 2, 'cue_left': 3}))
        program = subprocess.Popen(  # noqa: S603 (this check's own program)
            [sys.executable, str(HERE / 'cue_display.py'), str(settings)],
            stderr=subprocess.PIPE,
            text=True,
        )
        context = zmq.Context()
        client = context.socket(zmq.REQ)
        client.setsockopt(zmq.LINGER, 0)
        client.connect(f'tcp://127.0.0.1:{PORT}')
        try:
            assert ask(client, 'Start')[0] == str(program.pid)
            assert ask(client, '9')[0] == f'9 {program.pid}'
            for text in ('1', '2', '3', '4', '5', '6', '7'):
                assert ask(client, text)[0] == text, text
            for text in ('12', 'abc', '', '-1', '2.5'):
                assert ask(client, text)[0] == f'unknown {text}', text
            assert ask(client, '2')[0] == '2', 'no longer answering after unknown commands'
            times = [ask(client, '21'[i % 2])[1] for i in range(QUICK)]
            assert max(times) < OLD_LOOP / 2, (
                f'slowest of {QUICK} quick commands: {max(times):.3f} s'
            )
            assert ask(client, '8')[0] == '8'
            assert program.wait(timeout=10) == 0
        finally:
            client.close()
            context.destroy()
            if program.poll() is None:
                program.kill()
        log = program.stderr.read() if program.stderr else ''
    assert f'process {program.pid}' in log and 'closed' in log, log[-400:]
    assert log.count(' answered ') == 16 + QUICK, log.count(' answered ')
    print(
        f'passed  program: every command answered, 5 unknown ones too; {QUICK} commands with '
        f'no pause answered in {max(times) * 1000:.1f} ms at most (old scripts: 200 ms); '
        'ended on the exit command with a log line for each command'
    )


if __name__ == '__main__':
    check_pictures()
    check_settings_and_power()
    check_program()
    print('cue display check passed')
