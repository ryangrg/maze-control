# What the three sketches have in common

**Status: proposed, 2026-12-27.** The barrier, pump and lights sketches are built separately.
This page fixes what must be the same in all three. A build that needs a change here changes this
page first, then all three sketches. The rules for writing the code are in
`firmware_standard.md`.

## 1. The same on every board

| Item | Value |
|---|---|
| Board | Nano V3 clone, `arduino:avr:nano` |
| Files | `Arduino/src/<board>/main.cpp` and the one copy of `Arduino/lib/MazeBus/MazeBus.h` |
| Build | PlatformIO, one environment for each board type and one for the test sketch |
| Bus | Modbus RTU on D0 and D1, 8N1, at 9600 baud unless another rate was saved (section 4). |
| D2 | Released: `RS485.setPins(1, -1, -1)` before the bus starts. Read in the library (`rig_facts.md`, section 3.1). To be proved on the bench. |
| Libraries | ArduinoModbus 1.0.1, ArduinoRS485 1.0.0, the core's `EEPROM.h`. `platformio.ini` pins them by repository tag. |
| Board ID | `NODE_ID`, first setting in the file |

The pump also uses AccelStepper 1.64. EEPROMEx is no longer needed (section 4).

## 2. Registers

Registers 0 to 19 belong to the sketch. The numbers the control program uses today do not change.
Registers 20 to 35 mean the same on every board, so one Python function reads any of them.

| Register | Name | Written by | Meaning |
|---|---|---|---|
| 0 to 19 | Commands, settings and results | Sketch and program | Different on each type of board |
| 20 | State | Board | 0 idle, 1 to 99 busy (each sketch lists its own), 100 fault |
| 21 | Completed | Board | Actions finished since power-up |
| 22 | Refused | Board | Commands refused since power-up |
| 23 | Last error | Board | Section 3, 0 if the last command was accepted |
| 24 | Restarts | Board | Power-ups and resets, kept in the EEPROM |
| 25 | Version | Board | Firmware version of this sketch |
| 26, 27 | Uptime | Board | Seconds since power-up, low half then high half |
| 28 | Board type | Board | 1 barrier, 2 pump, 3 lights, 0 the test sketch |
| 29 | Response time-out | Program | 40 to 500 ms, starts at the saved value or 50 |
| 30 | Byte time-out | Program | 5 to 500 ms, starts at the saved value or 10 |
| 31 | Stream time-out | Program | 5 to 1000 ms, starts at the saved value or 10 |
| 32 | Settings command | Program | 1 saves the time-outs and the baud rate in force to the EEPROM. 2 erases the saved ones and uses the defaults. Back to 0 once read. |
| 33 | Baud trial | Program | Rate code to try: 1 is 9600, 2 is 19200, 3 is 38400, 4 is 57600, 5 is 115200. 0 ends a trial. Reads 0 when no trial runs. |
| 34 | Trial time | Program | 10 to 300 s, starts at 60. Not saved. |
| 35 | Baud rate | Board | Code of the rate in force |

- v2 put this block at 7, 8 or 2 depending on the board. The new bench script (`Arduino/bench/`,
  not yet written) reads it at 20. `mazecontrol/firmware_bench.py` is v2's and is not carried on.
- Registers 21 and 22 stop at 65,535. They do not go back to 0.
- The block starts at 20 to leave room for new settings, such as the barrier's current sensing.
- An old sketch has no register 25 and answers with a Modbus error. The program can use that to
  tell old firmware from new.
- **Inferred**: reading four registers takes about 22 ms on the wire and up to 38 ms with the USB
  adapter's delay. Reading eight takes up to about 46 ms, too close to the program's 50 ms
  time-out. Read 20 to 23 during a session, and the rest in groups of four between trials.

## 3. Errors

One list for all boards, so a number never has two meanings.

| Code | Meaning | Used by |
|---|---|---|
| 0 | None | All |
| 1 | Busy, an action is running | All |
| 2 | Unknown command | All |
| 3 | Value out of range | All |
| 4 | Pump at its motor-side limit | Pump |
| 5 | Syringe empty | Pump |
| 6 | A button is held | Pump |
| 7 | Stopped by the maximum time | Barrier, pump |
| 8 | Blocked (reserved for current sensing) | Barrier |
| 9 | Saved settings damaged, defaults in use | All |
| 10 | Baud trial not saved in time, the stored rate is back in force | All |

Codes 0 to 6 are v2's. Errors 7 and 8 put the board in the fault state. The next valid command
clears it. Error 9 can only appear at start-up. Error 10 appears when a baud trial runs out.
Neither is counted, and neither is a fault.

## 4. EEPROM

| Address | Content | Boards |
|---|---|---|
| 0 to 3 | Cycle count (`int32_t`) | Barrier. Empty on the others. |
| 4 to 5 | Restart count (`uint16_t`) | All |
| 6 | Layout version of the saved settings, 2 today | All |
| 7 to 12 | Response, byte and stream time-out in ms (`uint16_t` each, low byte first) | All |
| 13 | Baud rate code, 1 to 5 | All |
| 14 | CRC-8 of addresses 6 to 13 | All |
| 15 and up | Free | |

**Saved time-outs** (Ryan, 2026-12-27). A time-out written to registers 29 to 31 is used at once
but lost at a restart. Writing 1 to register 32 stores all three.
- At start-up the saved values are used only if the layout version, the CRC, all three ranges and
  the baud code are right. Nine unwritten cells mean that nothing was saved, and the defaults are used. Anything
  else is error 9, also with the defaults.
- A settings command is refused with error 1 during an action, and with error 3 if a time-out
  written in the same request was refused. Nothing is stored then.
- **Inferred**: a save takes up to about 31 ms (9 cells of 3.4 ms), after the command is answered.
  The bus is not polled meanwhile. Cells that do not change are not written. To be measured on the
  bench, together with a request sent right after the save.

**Baud-rate trial** (Ryan, 2026-12-30, asked for a way to test rates without flashing a board).
- The program writes a rate code to register 33. The board answers at the old rate, then listens
  at the new rate for the trial time (register 34).
- Writing 1 to register 32 during the trial keeps the rate and stores it. That request can only
  arrive at the new rate, so a stored rate is one that worked in both directions.
- Without the save, the board returns to the stored rate when the time is up (9600 if none was
  stored) and reports error 10. A rate that does not work therefore cannot cut a board off.
- Writing 0 to register 33 ends a trial early. Writing 2 to register 32 returns the board to 9600.
- A trial is refused with error 1 during an action and with error 3 for a code that is no rate.
- Every board on one bus must use the same rate. The program moves the boards one at a time and
  then changes its own rate, or the trial ends by itself.
- **Inferred**, not measured: at 16 MHz the Nano's rate is about 2 % off at 57600 and 115200 and
  within 0.2 % at the three lower rates. Bytes that arrive while the rate changes are lost.
- Not built: a way to force 9600 on a board whose stored rate nobody knows, such as a pin read
  at start-up. Until then the program finds such a board by trying the five rates.

An EEPROM that was never written reads 65,535 at addresses 4 and 5, on every board at its first
flash. The restart count treats that value as 0, so the first start reads 1.

Address 0 is where the old barrier sketch keeps its count, read from its source and from the
EEPROMEx library. A USB upload is expected to keep it. Read register 5 before and after the first
flash to confirm.

## 5. The same behaviour

**Start-up**, in this order:
1. Outputs to their safe state: motors off, lights off.
2. Restart count read, raised by one and stored.
3. Bus started, with the saved baud rate and time-outs or the defaults. If that fails, the outputs stay safe and the built-in LED blinks.
4. Timer started, on the barrier and the pump.

**Every pass of `loop()`**, with no waiting anywhere:
1. Answer the bus.
2. Apply a changed time-out, or refuse it and put the old value back. A refused time-out is
   counted in register 22 with error 3.
3. Take or refuse a settings command (register 32), then run a baud-rate trial (registers 33 and 34).
4. Take or refuse a new command.
5. Finish an action that has ended.
6. Refresh registers 20 to 28.

**A command** is checked, then accepted or refused. A refused command is counted, its reason goes
to register 23, and the command register goes back to 0. Nothing is kept for later.

## 6. `MazeBus.h`

One copy, in `Arduino/lib/MazeBus/`. Every build includes it, from one source file only,
because the file holds the bus's state. Written 2026-12-27. It compiles for the Nano and its
logic passes 35 unit tests on a computer (`pio test -d Arduino -e native`). It has not run on a
board, and the bench test may still change this table.

| Function | Purpose |
|---|---|
| `busBegin(nodeId, boardType, version)` | D2 released, restart count raised, bus started, saved or default baud rate and time-outs set, holding registers 0 to 35 reserved and cleared, registers 24, 25 and 28 written. Reports a bus that did not start. |
| `busUpdate()` | Answers the bus, applies time-outs, takes a settings command, runs a baud-rate trial, refreshes the status registers |
| `busSetState(state)` | The sketch's state, for register 20 |
| `busAccept()` | Called when the sketch takes a command. Register 23 goes to 0 and a fault is cleared. |
| `busRefuse(reason)` | Counts a refusal and records the reason |
| `busFault(code)` | Error 7 or 8: records the code and sets state 100. It counts nothing, because a fault is not a refused command. |
| `busCompleted()` | Counts a finished action |
| `restartCount()` | Reads, raises and stores the restart count. Called by `busBegin()`. |
| `busRead(reg)`, `busWrite(reg, value)` | The sketch's access to the registers. `busWrite()` reaches registers 0 to 19 only. |
| `busServer()` | The library's server, for what one board alone needs, such as the pump's coils |

- The sketch owns the state, the version and the board type, and passes them in. `MazeBus.h`
  holds none of them.
- The pump reserves its coils 0 and 1 itself, after `busBegin()`.
- A function that changes a status value writes its register at once, so the change shows in
  the same pass of `loop()`. `busUpdate()` writes registers 20 to 28 again in every pass, so a
  write from the control program to one of them does not last.
- An accepted time-out sets the last error to 0, unless the board is in the fault state.
- The restart count stops at 65,534, because 65,535 is the unwritten value.
- The built-in LED that blinks when the bus did not start belongs to the sketch, not to
  `MazeBus.h`.
- **Read** (ArduinoModbus 1.0.1): `busUpdate()` does not always return at once. After a complete
  request to another board, the library waits inside `poll()` for that board's answer, for up
  to the response time-out (50 ms, or as much as 500 ms if the program sets it so). It also
  waits while a frame arrives, about 1 ms for each byte. A sketch therefore times a motion
  with an interrupt, never with `loop()`. The test sketch reports the longest pass of `loop()`
  in its register 3, for the bench to measure.

It also holds the register numbers from 20 up and the error codes. It uses no timer and no pin
other than D0, D1 and D2.

## 7. Different in each sketch

| | Barrier | Pump | Lights |
|---|---|---|---|
| Boards | 16 | 4 | 1 |
| Command registers | 0 to 6 | 0 to 7, coils 0 and 1 | 0 and 1 |
| Timer0 | `millis()` | `millis()` | `millis()` |
| Timer1 | PWM on D9 and D10 | Step pulses on D9 (proposed) | PWM on D9 and D10 |
| Timer2 | Motion interrupt, 1 kHz | Free (v2: motion interrupt, 20 kHz) | Free |
| Pins | D7 to D10, later A0 and A1 | D8, D9, A0 to A4 | D9, D10 |
| Supply on VIN | 12 V, from the motor supply | 12 V, from the pump's 12 V rail | To be traced |
| Maximum time | Stroke | Delivery | None |

`MazeBus.h` uses only `millis()`, so every sketch keeps Timer1 and Timer2 for itself. It must also
work while a motion interrupt runs: an interrupt handler stays short, because the serial hardware
holds only about two received bytes (2 ms at 9600 baud) before one is lost.

The lights sketch is written (`Arduino/src/lights/`, 2026-12-30): register 0 is the room light
and register 1 the infrared light, 0 to 255 each, as in the old sketch. A value above 255 is
refused with error 3. It compiles and has not run on a board. The bench stand-in is a white and
a red LED on D10 and D9 (`hardware/dummy_light_module/`).

The room light moves from D3 to D10 (Ryan, 2026-12-27). The infrared light stays on D9. Both
pins belong to Timer1, so Timer2 is free on the light board, as it is on the pump.
- The move is a change to the wiring: one lead on the one light board, made at the visit of
  its first flash.
- After the move the old `.hex` no longer fits the wiring, because it drives D3 and the room
  lights would stay off. To put the old firmware back, move the lead back to D3 as well.
- **Unknown**: whether the lead plugs onto a header pin, and whether D10 is unused on that
  board. The light board has not been photographed. The old sketch uses only D3 and D9.
- **Inferred**: the PWM frequency does not change, about 490 Hz on D3, D9 and D10 with the
  core's default timer settings. Neither light sketch changes them. Not measured.

The pump's v2 sketch calls the AccelStepper library, which uses floating-point arithmetic, from an
interrupt every 50 us. **Inferred**: a call that makes a step takes longer than 50 us. The proposed
design has one Timer1 interrupt for each step and whole-number arithmetic for the ramp. The step
pin is D9, which Timer1 can switch by itself, so the pulse does not depend on the program. The
pump build measures the handler's time before it decides.

The pump's button moves may step in a plain loop, as in v2. Nobody sends the pump a command while
a button is in use (Ryan, 2026-12-27). Only deliveries need the timer.

Each build measures its Nano's VIN and 5 V pins, at rest and while its motor or light starts,
before the first flash. This matters most for the barrier: the analog inputs use the 5 V pin's
voltage as their reference, so the current readings shift with it.

## 8. Order of the builds

1. **`MazeBus.h` first, before the forks.** It is written with a small test sketch
   (`Arduino/src/bus_test/`) that has no pins of its own, proved on one Nano with a converter, and committed.
2. **Lights, barrier and pump** are then built separately from that commit. They use the file as
   it is. A fault found in it is fixed in the main copy, not in one fork.
3. The control program's side (T62) follows, before any board on the maze is flashed.
