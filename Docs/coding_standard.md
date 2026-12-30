# Coding standard

Drafted 2026-12-10, confirmed by Ryan 2026-12-20. It applies to all new and refactored Python in
this repository. The settings are in `pyproject.toml`. The checks are run by `checks/check.sh`.
The board firmware has its own standard, `firmware_standard.md`.

## 1. Which code it covers

| Code | Status |
|---|---|
| `Ubuntu/sim/` (the simulation harness) | Covered. Passes since 2026-12-11. |
| `Ubuntu/mazecontrol/` (code taken out of the program during the refactor) | Covered from its first line. |
| `Ubuntu/pi_cards/` (backups of the Pis' SD cards) | Covered from its first line. |
| `Raspberry-Pi/motion_tracker.py`, `Raspberry-Pi/tracker_check.py` | Covered from their first line, as Python 3.9 (the Pi's version). |
| `Raspberry-Pi/cue_display.py`, `Raspberry-Pi/cue_display_check.py` | Covered from their first line, as Python 3.7 (the display Pis' version). |
| `Ubuntu/mazecontrol/devices.py` | Excluded for now: a straight copy of `MazeControl_ZMQ.py` with its prints as log calls. Covered once it is reworked. |
| `Ubuntu/main_2s2c_v2.py` | Excluded for now. Each part is covered once the refactor moves it into `mazecontrol/`. |
| `Ubuntu/main_ryan.py`, `Ubuntu/main_2c2s.py` | Never covered. They are frozen records and must not be edited. |
| `Ubuntu/MazeControl_ZMQ.py`, `Ubuntu/local_config.py`, `Ubuntu/zone_overlay_viewer.py`, the older scripts in `Raspberry-Pi/` | Excluded until the refactor reaches them. They are still compiled and scanned. |

The exclusion list is `extend-exclude` in `pyproject.toml`. Removing a file from that list is
how the file comes under the standard.

## 2. Formatting

- `ruff format` formats the code. Nobody formats by hand, and nobody argues about layout.
- Lines are at most 100 characters.
- Strings use single quotes.
- A change that only reformats existing code goes in a commit of its own.

## 3. Lint rules

`ruff check` enforces these. The rule codes are listed in `pyproject.toml`.

- No unused imports, variables or arguments, and no undefined names.
- Imports are sorted and sit at the top of the file.
- Names follow PEP 8: `snake_case` for functions and variables, `CapWords` for classes,
  `UPPER_CASE` for constants.
- No bare `except:`. Catch the exceptions that are expected.
- No mutable default arguments.
- No name that hides a builtin (`list`, `id`, `type`, `input`).
- No commented-out code. Git keeps the old version.
- No bare numbers in comparisons. A time, an address, a zone, a door index or a threshold gets
  a named constant or comes from the configuration.
- A function's complexity (the count of its branches) is at most 10. A longer function is
  split.
- A rule is switched off for one line only with `# noqa: CODE` followed by the reason, and
  only where the rule cannot apply: a name fixed by Qt or by the program's interface, or an
  import that must follow the simulation guard. Two whole-file exceptions are listed in
  `pyproject.toml`: the check scripts compare results with literal expected values, and
  `sim/pi_zones.py` is a line-for-line copy of the Pi tracker's zone rule and stays that way.
- Security (ruff's `S` group, which carries bandit's rules): no command run through a shell
  and none built from a string (pass an argument list), no SQL built by formatting values
  into the text (use query parameters), no `eval` or `exec`, no `pickle` of data from
  outside, no passwords in code. `assert` is for the check scripts only, because Python
  drops it when run with `-O`; program and harness code raises an error. Not applied: the
  rule against the `random` module (S311), which is about secrets and this program has
  none.
- No `print` in program code. The program reports through the logging class
  (`mazecontrol/log.py`). The harness in `Ubuntu/sim/` may print, because its output is
  a report for the person running it.

## 4. Type hints

- Every function has a type hint on each parameter and on its return value.
- mypy checks them, in its normal mode with untyped functions disallowed.
- A library without type information (OpenCV, ZeroMQ, PyAudio) is listed in `pyproject.toml`
  and its values are treated as `Any`.
- `# type: ignore` needs the error code and a reason on the same line.

## 5. Docstrings and comments

Every module, class and public function has a docstring in Google style.

- The first line says what the function does, as one sentence.
- A paragraph after a blank line explains what a reader needs beyond that sentence: the
  method used, the reason for a choice that looks odd, and what the function leaves unchanged.
- `Args:`, `Returns:` and `Raises:` sections follow. Each value states its unit and its
  coordinate frame where one applies (seconds or milliseconds; tracking units, metres or
  pixels; which axis points north).

```python
def world_to_tracking(north: float, east: float) -> tuple[int, int]:
    """Convert a position on the maze floor to the tracker's coordinates.

    The tracker's grid is 240 units on a side with x running south to north and y running
    west to east. The result is rounded to whole units, as the Pi reports them.

    Args:
        north: Distance north of the maze centre, in metres.
        east: Distance east of the maze centre, in metres.

    Returns:
        The position as (x, y) in tracking units, each from 0 to 239.
    """
```

A comment gives the reason behind the code. A comment that restates the code is removed.

Where each kind of explanation belongs:

| Explanation | Place |
|---|---|
| What one function, class or module does, and how to call it | Its docstring |
| Why one line or block is written the way it is | A comment at that line |
| How the parts work together, and why the design is what it is | `Docs/` |
| Facts about the experiment (apparatus, protocol, scoring) | The workspace context package, not this repository |

## 6. Tests

- New code comes with a check that fails when the code is wrong.
- A change to the program is behaviour-preserving unless its commit says otherwise. The proof
  is the capture comparison: the same conditions run through the reference and the changed
  program give equal captures (`python -m sim.capture compare`).
- A commit that changes behaviour on purpose states in its message which capture files are
  expected to differ and how.

## 7. Commits

- One purpose per commit. Structure changes and behaviour changes never share a commit.
- The subject line is `type: summary` in the imperative, at most 72 characters. The types are
  `feat`, `fix`, `refactor`, `docs`, `test`, `style` (formatting only) and `chore`.
- The body says what changed and how it was checked.

## 8. What must never be committed

The repository is public. `checks/check.sh` scans for these and refuses the commit:

- Real network addresses of lab machines. Simulation code uses loopback addresses only.
- Passwords, keys and tokens.
- Email addresses.
- Databases, calibration files and runtime parameter files (the `.example.json` files are the
  committed versions).

## 9. How the checks run

Everything runs locally. There is no hosted CI.

| Command | What it runs | When |
|---|---|---|
| `checks/check.sh` | Format, lint, type check, compile every Python file, the scan of section 8 | Before every commit. The commit hook runs it. |
| `checks/check.sh --fix` | The same, and applies the formatter and the safe lint fixes | While working |
| `checks/card_writer_check.sh` | Writes a Pi backup onto a disk image in a container and compares the two. Needs Docker | Before a commit that touches `Ubuntu/pi_cards/` |
| `checks/rig_check.sh` | Copies the working tree to a scratch folder on the Linux machine and runs the maze, smoke and session checks with both programs | Before a commit that touches `Ubuntu/` |
| `checks/rig_check.sh --set "<session type>"` | The same, then runs that session type's 20 conditions through `main_ryan` and `main_2s2c_v2` and compares the captures | Before a commit that changes the program |

The hook is turned on once per clone with `git config core.hooksPath .githooks`.
`checks/rig_check.sh` reads the machine to use from the environment variable
`MAZE_CONTROL_RIG` (`user@host`), which is never written into the repository.
