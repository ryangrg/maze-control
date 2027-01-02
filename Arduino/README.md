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
| `src/barrier/` | The barriers' sketch, timed by an interrupt. Versions 1 and 2 ran on the bench board. Version 2 adds current sensing that is off until register 10 turns it on. Version 3 ends a stroke when the current falls at the end of the travel and takes the ramp as a time, and has not run on a board |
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

## Tuning a barrier's stroke from its current

For a barrier board with the current sensing circuit (`hardware/barrier/`). First done on the
bench on 2027-01-01 with an actuator that carried no barrier, so every number from that day
(`Docs/rig_facts.md`, section 3.3) has to be measured again on the rig, with the barrier
mounted. The times and the current change with the load.

`PORT` is the RS-485 adapter and `N` the board's ID. Every step moves the barrier. Leave a
few seconds between strokes.

1. Check the circuit at rest. Both lines read 0 with the motor off:
   `python Arduino/bench/bench.py --port PORT --node N sense`
2. Measure the travel time at full power, with the sensing off. Use a middle time longer
   than the travel, so the rod reaches its limit switch at full power:
   `python Arduino/bench/bench.py --port PORT --node N trace --fast 115200 --direction up --middle 2000 --ramp 155`
   and the same with `--direction down`. The command prints when the motor stopped and saves
   a table and a plot in `Arduino/bench/traces/`. If both lines read 0 during the stroke, the
   driver has no power or is not enabled.
3. Choose the stroke's times. The ramp has to start before the travel time measured in
   step 2, so that the rod reaches the limit switch in the ramp or in the end time. The
   stroke takes three times: `--middle`, `--ramp` and `--end`. On the bench a raise with a
   ramp of 310 ms or more sounded smooth and one of 155 ms sounded sudden. Up to version 2
   the third value was the time at each PWM value and not the ramp time.
4. Run the tuned stroke with the trace and read where the motor stopped. Repeat it about 20
   times in each direction to see how far the stop moves between strokes (about 90 ms on the
   bench in three lowerings).
5. Read the fall of the driven side's reading at the stop from the plots, and set the fall
   value to about half of the smallest one. Then turn the sensing on and save it:
   `python Arduino/bench/bench.py --port PORT --node N sense --sensing 1 --fall 15 --keep`
6. Run the tuned stroke again. It should end by the fall of the current, shortly after the
   motor stops. Set the end time long enough for a slow stroke, because it is the time-out.
