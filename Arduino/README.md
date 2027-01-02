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

## How a barrier's stroke is set and calibrated

Design agreed with Ryan on 2027-01-01, for a barrier board with the current sensing circuit
(`hardware/barrier/`) and version 4 or later of the barrier sketch. The bench measurements
behind it are in `Docs/rig_facts.md`, section 3.3. The firmware's rules are in
`Docs/firmware_common.md`, section 7. The control program's side is item T85 of
`Docs/refactor_todo.md`.

### The stroke

A raise or a lowering has three parts, each given as a time in ms:

| Part | What the motor does | Value used |
|---|---|---|
| Middle | Full power | Found by the calibration, for each barrier and each direction |
| Ramp | The power goes down evenly to its lowest value (100 for a raise, 70 for a lowering) | 250 ms |
| End | The lowest power, until the rod reaches its limit switch | 800 ms at most |

The board does not store these times. The control program sends them with every stroke.

### How the board knows that the barrier has arrived

The actuator's limit switch cuts the motor at each end of the travel. The board sees the
motor's current fall and ends the stroke at once. It checks for the fall only in the ramp
and in the end time, never at full power. The end time is therefore only a time-out: a
stroke that runs to the end of it has not been seen to arrive.

The control program can poll the board during and after a stroke. Register 20 is the state
(1 raising, 2 lowering, 0 idle, 100 fault). Register 17 is the barrier's place: 1 up and 2
down when the fall of the current showed the arrival, 3 and 4 when the stroke ended by its
time only, 0 when the place is not known (after a restart, during a stroke, after a stop or
a fault).

### The rule that shapes the calibration

**The rod must never reach an end of its travel at full power, because that can jam the
barrier.** So the travel is never measured with a full-power stroke into the limit switch.
Every stroke of a calibration slows down first.

### Where the rod should arrive

The middle time is chosen so that the rod reaches its limit switch about 200 ms after the
ramp has finished, when it moves at its lowest speed (Ryan, 2027-01-01). The 200 ms is the
target for the motor as it is in the calibration, which is a cold motor when the system has
just been started. A shorter target makes every stroke shorter, and a longer one leaves more
room for a motor that gets faster.

A motor gets faster as it warms up during a day. On the bench a raise became 3.5 % faster
and a lowering 7 % faster over 20 round trips. A warm motor therefore arrives earlier than
200 ms: by that measure a raise at about 50 ms after the ramp, and a lowering in the last
part of the ramp. The fall of the current ends the stroke there too. The target is to be
looked at again after a full run on the maze, from the stroke times of a whole session.

### How a middle time is found

Each stroke's time comes from the board (register 7), exact to the ms. The time between the
end of the ramp and the fall of the current shows how far the rod still had to go:

- A long time in the end part means that the middle time is too short, or that the motor
  has become slower. The middle time is made longer.
- An arrival in the ramp means that the middle time is too long. It is made shorter.

To turn times into distance, a ms of the ramp counts as 0.85 of a ms at full power, and a
ms of the end time as 0.3 (raise) or 0.23 (lowering). These shares were measured on the
bench actuator with no barrier, and are in `bench.py`. They do not have to be exact,
because every adjustment is tried and corrected again.

A calibration goes in round trips:

1. Run a raise and a lowering with the current middle times.
2. Work out from each stroke the middle time that it asks for.
3. If that is within 20 ms of the middle time used, keep the one used. Otherwise adjust it.
4. Repeat until a round trip needed no adjustment. The values given have then been run.
   After four round trips without that, stop and report the barrier as not settled.

### The two occasions

- **First calibration, or a recalibration by hand** (a barrier setup window in the control
  program, still to be built). It starts from a short middle time and a long end time, so
  the rod crawls to each end at the lowest power. On the bench this took three round trips
  from a middle time of 300 ms, about 40 s in all, and two round trips from 1000 ms.
- **Every time the system is started for behavior**, in the morning or later in the day.
  It starts from the values of the last day, so a barrier that has not changed needs one
  round trip. The values and the travel times are to be saved in the session's data file,
  so that a barrier that becomes slower over weeks can be seen.

### The bench command

    python Arduino/bench/bench.py --port PORT --node ID calibrate --middle 300

`PORT` is the RS-485 adapter and `ID` the board's number. The command moves the barrier.

- `--middle` is the first middle time. It must be shorter than the barrier's travel. The
  barrier's values of the last day are the best start.
- `--ramp` and `--end` change the 250 ms and the 800 ms.
- `--verify N` changes the most round trips after the first (4).
- `--fast 115200` polls at 115200 baud for a finer plot.
- The sensing is switched on with the board's fall value, or with 13 counts if the board
  has none. `--keep` saves it in the board.
- The values are printed and saved with a plot in `Arduino/bench/traces/`.

### Not done by the calibration

- **The fall value.** It is the drop of the driven side's reading that counts as an
  arrival. Read the drop from a plot and set about half of it:
  `python Arduino/bench/bench.py --port PORT --node ID sense --sensing 1 --fall 13 --keep`.
  At rest both lines read 0, which `sense` with no values shows.
- **The jam level.** It would end a stroke with a fault when the current rises far above
  its running level. No stalled rod has been measured yet, so it is off (0).
- **One stroke with its trace**, to look at a single raise or lowering:
  `python Arduino/bench/bench.py --port PORT --node ID trace --fast 115200 --direction up --middle 1000 --ramp 250 --end 800`.
  If both lines read 0 during a stroke, the driver has no power or is not enabled.

### What still has to be done on the maze

Every number above is from one actuator on the bench with no barrier mounted. On the maze
each barrier has to be calibrated with its barrier on, and the two shares and the fall
value checked there. Leave a few seconds between strokes: the actuator's duty-cycle rating
has not been checked.
