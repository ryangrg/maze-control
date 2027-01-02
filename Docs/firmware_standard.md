# Firmware coding standard

**Status: draft, 2026-12-27. Not yet confirmed by Ryan.** Section 12 lists what is still to
be decided. It applies to new and rewritten firmware for the actuator, pump and light boards.
`firmware_common.md` fixes the registers, error codes and behaviour that the three sketches share.
`coding_standard.md` covers the Python code. Its rules on commits (section 7) and on what must
never be committed (section 8) also apply here.

The rules follow common practice for small embedded systems, as found in guides such as
BARR-C and MISRA C++. The code is not checked against either guide and claims no compliance.

## 1. Which code it covers

| Code | Status |
|---|---|
| `Arduino/legacy/*.ino` | Never covered. These sketches run on the maze today and are the record of what it did. |
| `Arduino/legacy/ActuatorControl_Modbus_Maze_NonBlocking/` | Never covered. A draft that v2 replaced. |
| `Arduino/legacy/v2/` | Never covered. Reference only since the fresh start of 2026-12-27. |
| New firmware in `Arduino/src/` and `Arduino/lib/` | Covered from the first line. |

The old sketches, the draft and v2 were moved to `Arduino/legacy/` on 2026-12-27 and stay
there until the new firmware is on the boards (Ryan, 2026-12-27).

## 2. The hardware the code assumes

Every board is treated as a standard Nano V3 clone: ATmega328P, 16 MHz, 5 V, 30 KB of usable
flash, 2 KB of RAM and 1 KB of EEPROM. Facts and their sources are in `rig_facts.md`, section 3.

Each resource has one owner. A sketch that needs a resource owned by something else needs a
change to this table first.

| Resource | Owner |
|---|---|
| D0, D1 and `Serial` | The Modbus bus, on every board |
| D2 | Free once the bus code sets no direction pin. Until then the RS485 library drives it. |
| Timer0 | The Arduino core (`millis`, `micros`, `delay`). Never reconfigured. |
| Timer1 | Actuator and lights: PWM on D9 and D10. Pump: the step pulses. |
| Timer2 | Actuator: the motion interrupt. Pump: free. Lights: free, once the room light is on D10. |

The bus code must not use Timer1 or Timer2, because the boards use them differently.

## 3. Structure

- The firmware is one PlatformIO project in `Arduino/`, edited in VS Code (Ryan, 2026-12-27):

  | Path | Content |
  |---|---|
  | `platformio.ini` | The board, the pinned core and libraries, one environment for each build |
  | `lib/MazeBus/MazeBus.h` | The bus code that all three boards need: start-up, time-outs, status registers, error codes, restart count |
  | `src/bus_test/` | The test sketch for `MazeBus.h`, with no pins of its own |
  | `src/lights/`, `src/barrier/`, `src/pump/` | One `main.cpp` for each type of board, with everything that belongs to that board |
  | `bench/` | The bench script and its tests (Python) |
  | `legacy/` | The old sketches, the draft and v2 |

- There is one copy of `MazeBus.h`. It is changed by its own commit. A build of one board does
  not edit it.
- `MazeBus.h` holds no pins, command registers, motion or firmware version.
- Borrowed libraries are pinned in `platformio.ini` by the tag of their own repository, because
  the PlatformIO registry keeps only the newest version. Their source is not copied into the
  repository.
- The order in each `main.cpp` is the same: description and register table, board ID, settings and
  pins, `setup()`, `loop()`, then the board's own functions.
- Anything that takes time is a state machine with named states (`enum class`).

## 4. Language rules

- C++11, which is what the Arduino AVR core compiles.
- No heap: no `new`, `malloc` or `String`. All storage has a fixed size. The rule covers our
  own code. The ArduinoModbus library allocates its register storage once at start-up and never
  frees it. That call is allowed, its return value is checked, and its bytes are subtracted from
  the free RAM that the memory report gives (section 11).
- Fixed-width types (`uint8_t`, `int16_t`, `uint32_t`) for registers, times, EEPROM and
  anything shared with an interrupt. On this processor `int` has 16 bits, so a product such
  as `200 * 200` overflows. Widen a value before the arithmetic.
- Elapsed time is `uint32_t`, compared by subtraction: `millis() - start >= limit`. This stays
  correct when the counter wraps after 49.7 days.
- `constexpr` for constants. `#define` only for include guards and build settings.
- No bare numbers for pins, registers, times, limits or commands. The name carries the unit:
  `STROKE_LIMIT_MS`, `SENSE_RESISTOR_OHM`.
- Every `switch` on a state or a command has a `default` that leads to a safe state.
- Every return value that reports a failure is checked.
- Floating point only outside interrupts, and only where integers will not do.

## 5. Names and layout

- `UPPER_CASE` for constants, `camelCase` for functions and variables, `CapWords` for types.
- `clang-format` lays out the code: Google style, lines of at most 100 characters.
- A function does one thing and fits on one screen, about 50 lines.
- No commented-out code. Git keeps the old version.

## 6. Interrupts and timing

- `loop()` never blocks. No `delay()` after `setup()`, and no waiting loop without a limit.
  The one exception is the pump's button moves, in short groups of steps.
  The bus must be polled at least every 10 ms, except during one EEPROM write (about 13 ms
  for the cycle count, up to about 31 ms for a save of the settings).
- An interrupt handler is short and has a known worst-case time, measured on a board. It does
  no bus traffic, no EEPROM access and no waiting.
- A variable shared with an interrupt is `volatile`. Outside the handler, a value of more than
  one byte is read or written inside `ATOMIC_BLOCK(ATOMIC_RESTORESTATE)`, because the
  processor moves one byte at a time. Values that belong together change in one block.
- `Serial.print` is forbidden. `Serial` is the bus, and a stray byte damages other boards'
  frames. Diagnostics go into status registers.

## 7. Safe behaviour

- **Start-up:** outputs are set to their safe state before anything else runs. Motors are off
  and no motion starts without a command.
- **Limits in the firmware:** every motion has a maximum time compiled into the sketch. No
  register value can raise it. The pump's register 12 sets the delivery time in force, up to
  that compiled maximum and no further.
- **Every command is checked** before anything moves. A value out of range is refused with an
  error code. It is not silently corrected.
- **One action at a time.** A command that arrives during an action is refused and counted. A
  stop command is always accepted.
- **On a fault** the motor stops, the state register shows the fault, and the board waits for a
  command. It does not retry by itself.
- **Sensing is an addition, not a replacement.** If current sensing fails, the maximum time
  still ends the stroke.
- **No watchdog timer** (Ryan, 2026-12-27). No board has been known to freeze, and with the old
  Nano bootloader a watchdog reset can leave a board restarting for ever.
- **Restarts are found by asking.** A board cannot send a message by itself, because only the
  control program starts an exchange. Each board counts its restarts and its seconds since
  power-up in status registers. The program reads them at a quiet moment, such as between
  trials. A changed count, or a lower uptime, means the board restarted.

## 8. Registers and EEPROM

- The registers are the contract with the control program. Each sketch opens with one table that
  gives the number, name, unit, range and direction of every register, including the status and
  time-out registers that the bus code handles.
- A register number is never reused for another meaning. A change to the table raises the
  firmware version and lands in the same commit as the matching Python change.
- Every board reports the same status block, in the same order: state, actions completed,
  commands refused, last error, restarts, firmware version, seconds since power-up.
- The EEPROM layout is one table at the top of the sketch. The cycle count keeps the address that
  the old sketch gave it.
- A stored setting carries a layout version and a checksum. If either is wrong, the board uses
  safe defaults and reports an error.
- An EEPROM cell is rated for 100,000 writes. Nothing is written from every pass of `loop()`,
  and a value that has not changed is not written again.

## 9. The Modbus bus

- **The board's ID is a build setting** (Ryan, 2026-12-27), `NODE_ID` at the top of the sketch.
  It is not stored in the EEPROM. After a board is flashed, a read at its ID confirms it before
  the board goes back on the shared bus, because two boards with one ID damage each other's
  answers.
- **The three receive time-outs can be changed without flashing** (Ryan, 2026-12-27, asked that
  they can be changed. The register method below is proposed). Each has a default in the bus
  code and a holding register placed after the status block.

  | Time-out | Library default | Our default | Allowed range |
  |---|---|---|---|
  | Response: wait for another board's answer | 500 ms | 50 ms | 40 to 500 ms |
  | Byte: wait for the next byte of a frame | 500 ms | 10 ms | 5 to 500 ms |
  | Stream: wait inside a read of several bytes | 1000 ms | 10 ms | 5 to 1000 ms |

- A changed time-out is held in RAM until a separate save command stores it in the EEPROM (Ryan,
  2026-12-27). An unsaved value is gone after a power cycle. A saved one is not, so a second
  command erases it and brings the defaults back. A value outside its range is refused and is
  never stored or loaded.
- **The response time-out must fit the control program.** It is longer than the slowest answer:
  up to 25 ms measured, plus 13 ms if the board is writing its EEPROM. It is shorter than the
  program's own time-out plus its silence (`TIMEOUT` and `SILENCE` in
  `Ubuntu/mazecontrol/modbus.py`, 50 + 10 ms today). If it is longer than that, the next request
  after an unanswered one can be lost. Change both sides together.
- Our defaults and ranges have not been tested on a board. The cut-frame test of `rig_facts.md`,
  section 1.4, is repeated on the bench before they are used.
- Until every board on the maze has the new time-outs, the program keeps its rule of 2.5 s of
  quiet after a failed exchange. One old board is still deaf for up to 2 s.

## 10. Comments

- Each file opens with what the board does, its register table and the timers it uses.
- Each function has a comment that says what it does, its units and whether it may be called
  from an interrupt.
- Other comments give the reason for the code. A value taken from a data sheet or a measurement
  names its source.

## 11. Checks and release

| Step | What it proves | Today |
|---|---|---|
| Format (`clang-format`) | Layout | `Arduino/.clang-format`. Run by `checks/check.sh`, and so before every commit (Ryan, 2027-01-01). `checks/check.sh --fix` applies it. |
| Static analysis (`pio check`, which runs `cppcheck`) | Common C++ mistakes | `pio check -d Arduino` for the four builds. Run by `checks/check.sh`, which fails on a finding of medium or high weight. |
| Unit tests on a computer | The logic of `MazeBus.h`, against stand-ins for the libraries | `pio test -d Arduino -e native`, 42 tests, 43 of the pump sketch against a model of Timer1, 12 of the lights sketch and 40 of the barrier sketch. Run by `checks/check.sh`. The three firmware steps add about 40 s. They run only when a file under `Arduino/src`, `lib` or `test`, `platformio.ini` or `.clang-format` differs from the last commit, or with `checks/check.sh --firmware`. When they run, a missing `clang-format` or PlatformIO fails the check (Ryan, 2027-01-01). |
| Compile with all warnings, none allowed in our code | It builds for the Nano | `pio run -d Arduino`, with `-Wall -Wextra` on our code. Warnings do not yet fail the build. `checks/firmware_check.sh` builds only v2. |
| Memory report | At least 500 bytes of RAM free after global variables | Printed, no limit set |
| Bench test on one board | Timing, motion, faults and bus behaviour | New script in `Arduino/bench/`, not yet written |

- Library versions are pinned in `platformio.ini`.
- Firmware goes onto the maze only after a bench test of that exact commit. The date, commit
  and boards are recorded.
- The previous `.hex` file for each board is kept, so the board can be put back.
  The light board also needs its room-light lead moved back from D10 to D3
  (`firmware_common.md`, section 7).
- **To flash over USB:** supply off, unplug the VIN lead and the D0 and D1 leads, connect USB,
  flash, disconnect USB, plug the leads back in, restore power, read the version register. If a
  board is ever fed on its 5 V pin, that lead is unplugged too.
- **The VIN lead is marked** before the first flash, so that it cannot be put on the 5 V pin. On
  the barrier both leads are red, and VIN carries 12 V.

## 12. To be decided

The compiled maximum stroke and delivery times. The bench measurements decide them.
