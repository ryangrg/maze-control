# Board firmware

The firmware of the maze's Arduino Nano boards: 16 barrier actuators, 4 syringe pumps and 1
light board, all on one Modbus RTU bus. The rules for the code are in
`Docs/firmware_standard.md`. What the three kinds of board share is in
`Docs/firmware_common.md`. Measured facts about the boards are in `Docs/rig_facts.md`.

**Status, 2026-12-31:** the maze runs the sketches in `legacy/`. The new firmware is being
built here, `lib/MazeBus` first. `MazeBus.h`, its test sketch and the lights sketch compile, and
`MazeBus.h` passes its unit tests. The lights sketch has run on a bench Nano and passed the
bench tests over RS-485 (`Docs/rig_facts.md`, section 3.1). Its version 2 adds a register for
the PWM frequency of both lights. Version 2 passes 12 unit tests, and its registers passed the bench tests over USB. The signal
on its pins and the lights themselves are not measured yet. The pump sketch is written
(2026-12-31): it passes 43 unit tests on a computer against a model of Timer1, and its first
build passed the bench tests on one pump (`Docs/rig_facts.md`, section 3.2). `MazeBus.h` now
saves a board's ID, so one build serves every board of a type and each sketch's default ID is 1. Nothing new has run on the maze. The barrier sketch is
written (2026-12-31), timed by a Timer2 interrupt and without current sensing: it passes 17
unit tests on a computer, and its registers passed the bench test over USB with the motor off. It
has not moved an actuator yet.

| Path | Content |
|---|---|
| `platformio.ini` | The board, the pinned core and libraries, one environment for each build |
| `lib/MazeBus/` | The bus code every board uses |
| `src/bus_test/` | The test sketch for `MazeBus`: a board with no hardware of its own |
| `src/lights/` | The light board's sketch |
| `src/pump/` | The syringe pumps' sketch. Its wiring is in `hardware/syringe_pump/schematic.svg`. |
| `src/barrier/` | The barriers' sketch, timed by an interrupt, with no current sensing yet. Not yet run on a board |
| `bench/` | Bench tests for one board on an RS-485 adapter or the Nano's USB: `bench.py` on the command line, `bench_qt.py` as a window (PyQt6 or PyQt5), `bench_gui.py` as a page in the browser |
| `test/` | Unit tests of `MazeBus`, of the lights sketch and of the pump sketch that run on a computer, and stand-ins for the Arduino libraries |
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

The other builds are `-e lights` and `-e pump`. A board with no saved ID answers at ID 1.
Give it its ID over USB right after the upload, before it joins the bus:
`python Arduino/bench/bench.py --port PORT --node 1 --settle 2.5 setid --id 104`.

The second command flashes the board on USB. The last runs the unit tests on this computer. Unplug the board's VIN lead and its D0 and D1 leads
first (`Docs/firmware_standard.md`, section 11). If the upload fails on a Nano with the new
bootloader, set `board = nanoatmega328new` in `platformio.ini`.
