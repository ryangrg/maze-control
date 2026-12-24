"""Record which lines of the control program run, and report the ones that never do (T44).

    MAZE_CONTROL_SIM_LINES=<folder> MAZE_CONTROL_SIM=1 python -m sim.button_check
    python -m sim.lines <folder> [--functions]

With MAZE_CONTROL_SIM_LINES set, every simulated program writes the lines it ran to a file
of its own in that folder (sim.load_program() switches the recording on). Several runs
can share one folder: the checks, the walking rat's sessions, a batch. The report adds
them up and compares them with the lines that hold code.

What is recorded: the program file and every module of Ubuntu/mazecontrol. The program's
workers run on threads that Qt starts, which Python's trace hook does not reach by
itself, so the `run` of every class of the program is wrapped to switch the hook on.
The lines that run while the program is imported (the `def` and `class` lines, the
module's constants) are counted as run, because the recording starts after the import.

The report prints, for each file, the share of code lines that ran, and for each function
or method the lines of its body that never ran, as ranges. With --functions it prints
only the functions of which no line ran.

Recording slows the program several times over. It is for a coverage run, never for a
run whose timing is looked at.
"""

import ast
import atexit
import glob
import json
import os
import sys
import threading
from collections.abc import Callable, Iterator
from types import CodeType, FrameType, ModuleType
from typing import Any

ENV_FOLDER = 'MAZE_CONTROL_SIM_LINES'
SAVE_PERIOD = 5.0  # seconds between saves, because some checks end without Python's exit hooks

_ran: dict[str, set[int]] = {}  # file path -> line numbers that ran
_folder = ''


def _trace(frame: FrameType, event: str, arg: object) -> Callable[..., Any] | None:
    """Python's trace hook: follow only frames of the recorded files.

    Args:
        frame: The frame being entered.
        event: The kind of event, 'call' for a hook set with sys.settrace.
        arg: Not used.

    Returns:
        The line hook for a frame of a recorded file, and None for any other frame.
    """
    ran = _ran  # None while Python shuts down
    lines = ran.get(frame.f_code.co_filename) if ran is not None else None
    if lines is None:
        return None
    lines.add(frame.f_lineno)

    def line_hook(frame: FrameType, event: str, arg: object) -> Callable[..., Any]:
        if event == 'line':
            lines.add(frame.f_lineno)
        return line_hook

    return line_hook


def _save() -> None:
    """Write the lines recorded so far to this process's file."""
    path = os.path.join(_folder, f'{os.getpid()}.json')
    with open(path + '.part', 'w') as f:
        # a copy, because other threads add to the sets while this one reads them
        json.dump({name: sorted(lines.copy()) for name, lines in _ran.items()}, f)
    os.replace(path + '.part', path)


def _save_now_and_then() -> None:
    """Save every few seconds, on a thread of its own."""
    stop = threading.Event()
    while not stop.wait(SAVE_PERIOD):
        _save()


def _with_hook(run: Callable[..., Any]) -> Callable[..., Any]:
    """Wrap a worker's run so that the thread Qt started for it is recorded too.

    Args:
        run: The worker's `run` function.

    Returns:
        A function that switches the trace hook on and then calls `run`.
    """

    def traced_run(*args: Any, **kwargs: Any) -> Any:
        sys.settrace(_trace)
        return run(*args, **kwargs)

    return traced_run


def install(program: ModuleType) -> None:
    """Start recording, when MAZE_CONTROL_SIM_LINES names a folder.

    Args:
        program: The control program's module, already imported.
    """
    global _folder
    _folder = os.environ.get(ENV_FOLDER, '')
    if not _folder or _ran:
        return
    os.makedirs(_folder, exist_ok=True)
    code_dir = os.path.dirname(os.path.abspath(str(program.__file__)))
    names = [os.path.abspath(str(program.__file__))]
    names += sorted(glob.glob(os.path.join(code_dir, 'mazecontrol', '*.py')))
    for name in names:
        _ran[name] = set()
    for value in vars(program).values():
        if (
            isinstance(value, type)
            and value.__module__ == program.__name__
            and 'run' in vars(value)
        ):
            value.run = _with_hook(value.run)  # type: ignore[attr-defined]
    threading.settrace(_trace)
    sys.settrace(_trace)
    atexit.register(_save)
    threading.Thread(target=_save_now_and_then, daemon=True).start()


def _code_lines(code: CodeType) -> Iterator[int]:
    """List the line numbers that hold code in a code object and all those inside it.

    Args:
        code: A compiled module, function or class body.

    Yields:
        Each line number, possibly more than once.
    """
    for _start, _end, line in code.co_lines():
        if line is not None:
            yield line
    for constant in code.co_consts:
        if isinstance(constant, CodeType):
            yield from _code_lines(constant)


def _ranges(lines: list[int]) -> str:
    """Write sorted line numbers as ranges, such as '12-15, 20'.

    Args:
        lines: The line numbers, sorted.

    Returns:
        The ranges, joined with commas.
    """
    parts: list[str] = []
    start = previous = None
    for line in [*lines, None]:
        if start is not None and previous is not None and line != previous + 1:
            parts.append(str(start) if start == previous else f'{start}-{previous}')
            start = None
        if start is None:
            start = line
        previous = line
    return ', '.join(parts)


def _bodies(source: str) -> list[tuple[str, int, int]]:
    """List the functions and methods of a source file.

    Args:
        source: The file's text.

    Returns:
        For each function, its qualified name and the first and last line of its body,
        sorted by first line.
    """
    bodies = []
    stack: list[tuple[ast.AST, str]] = [(ast.parse(source), '')]
    while stack:
        node, prefix = stack.pop()
        for child in ast.iter_child_nodes(node):
            inside = prefix
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                inside = f'{prefix}{child.name}.'
                if not isinstance(child, ast.ClassDef):
                    first = child.body[0].lineno
                    bodies.append((inside[:-1], first, child.end_lineno or first))
            stack.append((child, inside))
    return sorted(bodies, key=lambda body: body[1])


def _report_file(name: str, ran: set[int], functions_only: bool) -> None:
    """Print which code lines inside the functions of one file never ran.

    Args:
        name: The file's path.
        ran: The line numbers that ran.
        functions_only: True to list only the functions of which no line ran.
    """
    with open(name) as f:
        source = f.read()
    bodies = _bodies(source)
    in_bodies: set[int] = set()
    for _name, first, last in bodies:
        in_bodies.update(range(first, last + 1))
    code = set(_code_lines(compile(source, name, 'exec'))) & in_bodies
    share = 100 * len(ran & code) / max(1, len(code))
    print(f'\n{os.path.basename(name)}: {len(ran & code)} of {len(code)} code lines inside')
    print(f'functions ran ({share:.0f} %)')
    never = 0
    for qualified, first, last in bodies:
        own = {line for line in code if first <= line <= last}
        missed = sorted(own - ran)
        if missed and len(missed) == len(own):
            never += 1
            print(f'  never ran   {qualified} (line {first}, {len(own)} lines)')
        elif missed and not functions_only:
            print(f'  {len(missed):4d} of {len(own):4d}  {qualified}: {_ranges(missed)}')
    print(f'{never} of {len(bodies)} functions never ran')


def report(folder: str, functions_only: bool) -> None:
    """Print which code lines of each recorded file never ran.

    Args:
        folder: The folder the runs wrote their files to.
        functions_only: True to list only the functions of which no line ran.
    """
    ran: dict[str, set[int]] = {}
    files = sorted(glob.glob(os.path.join(folder, '*.json')))
    for path in files:
        with open(path) as f:
            for name, lines in json.load(f).items():
                ran.setdefault(name, set()).update(lines)
    print(f'{len(files)} runs in {folder}')
    for name in sorted(ran):
        _report_file(name, ran[name], functions_only)


if __name__ == '__main__':
    if len(sys.argv) < 2:  # noqa: PLR2004
        sys.exit('usage: python -m sim.lines <folder> [--functions]')
    report(sys.argv[1], '--functions' in sys.argv[2:])
