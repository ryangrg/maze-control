# Board firmware

The firmware of the maze's Arduino Nano boards: 16 barrier actuators, 4 syringe pumps and 1
light board, all on one Modbus RTU bus. The rules for the code are in
`Docs/firmware_standard.md`. What the three kinds of board share is in
`Docs/firmware_common.md`. Measured facts about the boards are in `Docs/rig_facts.md`.

**Status, 2026-12-30:** the maze runs the sketches in `legacy/`. The new firmware is being
built here, `lib/MazeBus` first. `MazeBus.h`, its test sketch and the lights sketch compile, and
`MazeBus.h` passes its unit tests. The lights sketch has run on a bench Nano and passed the
bench tests over RS-485 (`Docs/rig_facts.md`, section 3.1). Nothing new has run on the maze.
The barrier and pump sketches come next, each built on `MazeBus.h` with `src/lights/main.cpp`
as the example.

| Path | Content |
|---|---|
| `platformio.ini` | The board, the pinned core and libraries, one environment for each build |
| `lib/MazeBus/` | The bus code every board uses |
| `src/bus_test/` | The test sketch for `MazeBus`: a board with no hardware of its own |
| `src/lights/` | The light board's sketch |
| `src/barrier/`, `src/pump/` | One `main.cpp` for each kind of board (not yet written) |
| `bench/` | Bench tests for one board on an RS-485 adapter or the Nano's USB: `bench.py` on the command line, `bench_qt.py` as a window (PyQt6 or PyQt5), `bench_gui.py` as a page in the browser |
| `test/` | Unit tests of `MazeBus` that run on a computer, and stand-ins for the Arduino libraries |
| `legacy/` | The sketches the maze runs today, an earlier draft, and the v2 rewrite of 2026-12-23 |

## Tools

PlatformIO Core 6 and `clang-format`. On a Mac:

```
brew install platformio clang-format
```

The first build downloads the AVR compiler, the Arduino core and the two libraries into
`~/.platformio` and `Arduino/.pio`. In VS Code, the PlatformIO IDE extension opens this folder
as a project.

## Build

From the repository's top folder:

```
pio run -d Arduino -e bus_test
pio run -d Arduino -e bus_test -t upload
pio check -d Arduino -e bus_test
pio test -d Arduino -e native
```

The second command flashes the board on USB. The last runs the unit tests on this computer. Unplug the board's VIN lead and its D0 and D1 leads
first (`Docs/firmware_standard.md`, section 11). If the upload fails on a Nano with the new
bootloader, set `board = nanoatmega328new` in `platformio.ini`.
