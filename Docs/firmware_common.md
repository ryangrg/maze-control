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

The pump no longer uses AccelStepper (section 7). EEPROMEx is no longer needed (section 4).

## 2. Registers

Registers 0 to 19 belong to the sketch. The numbers the control program uses today do not change.
Registers 20 to 37 mean the same on every board, so one Python function reads any of them.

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
| 32 | Settings command | Program | 1 saves the time-outs and the baud rate in force to the EEPROM. 2 erases the saved ones and uses the defaults. 3 saves the ID in register 37 and uses it at once. Back to 0 once read. |
| 33 | Baud trial | Program | Rate code to try: 1 is 9600, 2 is 19200, 3 is 38400, 4 is 57600, 5 is 115200, 6 is 250000, 7 is 500000. 0 ends a trial. Reads 0 when no trial runs. |
| 34 | Trial time | Program | 10 to 300 s, starts at 60. Not saved. |
| 35 | Baud rate | Board | Code of the rate in force |
| 36 | Board ID | Board | The Modbus ID in force |
| 37 | New board ID | Program | 1 to 247, for settings command 3. Back to 0 with every settings command. |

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
| 8 | Blocked: the current stayed at or above the jam level | Barrier |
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
| 13 | Baud rate code, 1 to 7 | All |
| 14 | CRC-8 of addresses 6 to 13 | All |
| 15 to 16 | Saved board ID, 1 to 247, and its complement | All |
| 17 to 20 | Travel between the two sensors in units of 16 steps (`uint16_t`, low byte first), then its complement | Pump. Empty on the others. |
| 21 to 32 | Saved current-sensing values: layout version, registers 10 to 14 (`uint16_t` each, low byte first), check byte | Barrier. Empty on the others. |
| 33 and up | Free | |

**Saved board ID** (Ryan, 2026-12-31). One build serves every board of a type. A board with no
saved ID answers at ID 1, the default of every sketch, so only one such board may be on a bus.
- To give a board its ID, write the ID to register 37 and then 3 to register 32. The board
  answers that request at the old ID, and it answers at the new ID from then on and after every
  restart. A value outside 1 to 247 is refused with error 3, and the command is refused with
  error 1 during an action.
- Settings commands 1 and 2 leave the ID alone, so a return to the defaults cannot put two
  boards on one ID. A stray write to register 37 does nothing without command 3, and the next
  settings command clears it.
- At start-up a saved ID is used only if the second cell is the complement of the first and the
  ID is 1 to 247. Two unwritten cells mean that none was saved. Anything else is error 9, with
  the sketch's ID.
- Each board gets its ID over USB right after its upload, before it joins the bus
  (`bench.py setid`). The maze's IDs will start at 100 or 101, so a board that still answers at
  1 is one with no ID yet. The control program's table of IDs changes with that renumbering.
- An upload over USB keeps the saved ID (measured on the bench pump, `rig_facts.md`, section 3.2).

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
  within 0.2 % at the three lower rates. At 250000 and 500000 the rate is exact, which is why
  codes 6 and 7 exist. Bytes that arrive while the rate changes are lost.
- Not built: a way to force 9600 on a board whose stored rate nobody knows, such as a pin read
  at start-up. Until then the program finds such a board by trying every rate.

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
| `busBegin(nodeId, boardType, version)` | D2 released, restart count raised, bus started, saved or default baud rate and time-outs set, holding registers 0 to 37 reserved and cleared, the saved board ID used if there is one (else `nodeId`), registers 24, 25 and 28 written. Reports a bus that did not start. |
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
| Command registers | 0 to 6, the last stroke's time in 7, current sensing in 8 to 16, the barrier's place in 17 | 0 to 4, 8 and 13, settings in 12, 17 and 18, results in 5 to 7 and 9 to 11, position in 14 and 15, travel in 16, inputs in 19, coils 0 and 1 | 0 and 1, PWM frequency in 2 |
| Timer0 | `millis()` | `millis()` | `millis()` |
| Timer1 | PWM on D9 and D10 | Step pulses on D9 | PWM on D9 and D10 |
| Timer2 | Motion interrupt, 1 kHz | Free (v2: motion interrupt, 20 kHz) | Free |
| Pins | D7 to D10, A0 and A1 | D8, D9, A0 to A4 | D9, D10 |
| Supply on VIN | 12 V, from the motor supply | 12 V, from the pump's 12 V rail | 12 V, from the lights' supply |
| Maximum time | Stroke | Delivery | None |

`MazeBus.h` uses only `millis()`, so every sketch keeps Timer1 and Timer2 for itself. It must also
work while a motion interrupt runs: an interrupt handler stays short, because the serial hardware
holds only about two received bytes (2 ms at 9600 baud) before one is lost.

The lights sketch is written (`Arduino/src/lights/`, 2026-12-30): register 0 is the room light
and register 1 the infrared light, 0 to 255 each, as in the old sketch. A value above 255 is
refused with error 3. The bench stand-in is a white and a red LED on D10 and D9
(`hardware/dummy_light_module/`). Version 1 passed the bench tests on that board over RS-485
(2026-12-30, `rig_facts.md`, section 3.1) and, built on the `MazeBus.h` with the saved board
ID, over USB at ID 21 (2026-12-31, `rig_facts.md`, section 3.2).

**PWM frequency** (Ryan, 2026-12-31, to tune the lights over the bus with no new upload).
Register 2 of the lights sketch sets the PWM frequency of both lights, from version 2 on.
- The value is the frequency in units of 10 Hz, from 3 (30 Hz) to 2000 (20 kHz). The board
  starts at 49 (490 Hz), the frequency the old sketch had from the Arduino core. The value is
  not saved. Any other value is refused with error 3.
- 20 kHz is the compiled limit. It is a figure from sellers' listings of the XY-MOS module and
  is not verified. The red IRF520 module has no frequency figure (`rig_facts.md`, section 3.2).
- The sketch sets Timer1 up itself: phase-correct PWM that counts to ICR1, with a prescaler of
  1 from 130 Hz up and of 8 below. `analogWrite()` is no longer used. The timer counts to a
  whole number, so the frequency made is the one asked or just above it: 490.02 Hz for 490 Hz.
- Brightness stays 0 to 255 and is scaled to the timer's count. The count is 400 at 20 kHz and
  16,326 at 490 Hz, so no brightness level is lost at any frequency.
- Both lights share Timer1, so they always have the same frequency. A change keeps the
  brightness of both, and both are off for a few microseconds while the timer restarts. An
  accepted frequency clears the last error and is not counted in register 21.
- **Inferred**, not measured: at 20 kHz a brightness of 1 is a pulse of about 0.25 us, shorter
  than a switch module can follow, so the lowest levels may give no light at the highest
  frequencies. At 490 Hz the same level is a pulse of 8 us.
- The aim is the least banding in the tracker camera's frames at every brightness. The test
  is to step through the brightness levels at each frequency and look at the tracker's frames.
  Low brightness is the worst case. **Not measured.** The frequency that is chosen is to be
  recorded in `rig_facts.md` beside the tracker's camera settings, because it changes how the
  lights look to the camera. It then becomes the sketch's start value, or the control program
  sends it at set-up.
- The other values of the sketch stay compiled: both lights off at power-up, a change applied
  at once, 0 to 255, and the pins.
- Version 2 passes 12 unit tests on a computer (`Arduino/test/test_lights/`). On the bench
  light board, over USB, its registers behaved as designed and the board kept ID 21
  (2026-12-31, `rig_facts.md`, section 3.2). The signal on the pins and the lights themselves
  are not measured yet.

The room light moves from D3 to D10 (Ryan, 2026-12-27). The infrared light stays on D9. Both
pins belong to Timer1, so Timer2 is free on the light board, as it is on the pump.
- The move is a change to the wiring: one lead on the one light board, made at the visit of
  its first flash.
- After the move the old `.hex` no longer fits the wiring, because it drives D3 and the room
  lights would stay off. To put the old firmware back, move the lead back to D3 as well.
- **Unknown**: whether the lead plugs onto a header pin, and whether D10 is unused on that
  board. The photo of the light board (2026-12-30, `rig_facts.md`, section 3.2) does not settle
  either. The old sketch uses only D3 and D9.
- **Inferred**: at power-up the PWM frequency does not change, about 490 Hz on D9 and D10 as
  on D3 with the core's timer settings. The new sketch changes it only when register 2 is
  written. Not measured.

The barrier sketch is written (`Arduino/src/barrier/`, 2026-12-31), without current sensing
(Ryan, 2026-12-31: the interrupt design first, sensing later). It compiles for the Nano
(16,804 bytes) and passes 17 unit tests on a computer, which call the interrupt once for each
ms.
- The stroke is the old sketch's, step for step: the max PWM for the middle time, one PWM
  value down for every deceleration step to the floor plus 1 (floor 100 for a raise, 70 for
  a lowering), then the end time. With a max PWM at or below the floor it is the middle time
  alone. A raise puts the PWM on LPWM (D9) and a lowering on RPWM (D10).
- A Timer2 interrupt every ms runs the stroke and writes the PWM value, so `loop()` only
  answers the bus, takes commands and finishes a stroke that has ended. Timer1 keeps the
  core's setting, 8-bit phase-correct PWM at 490 Hz, written to its registers and not through
  `analogWrite()`.
- Register 0 takes 1 raise, 2 lower, 3 stop, 5 set the cycle count from register 6, 6 and 7
  simulate with the built-in LED. Only register 0 goes back to 0. Registers 1 to 4 keep their
  values, as before. New: register 7 holds the time of the last stroke in ms.
- Refused with error 3: a max PWM above 255, a deceleration step of 0 when there is a ramp
  (from version 3: a ramp time below 20 ms), and a stroke longer than the compiled maximum.
  The old sketch took all three.
- The compiled maximum stroke is 10 s, provisional (`firmware_standard.md`, section 12). The
  interrupt also stops a stroke that still runs at that time, with fault 7. A stroke that was
  accepted cannot reach it, so the guard is for the current sensing to come.
- Stop switches the motor off at once and is accepted in every state. A stopped stroke is not
  counted, and a stopped lowering adds no cycle.
- The cycle count stays in EEPROM cells 0 to 3 as a signed 32-bit number. Four unwritten
  cells count as 0, where the old sketch showed 65,535. Register 5 shows the low 16 bits.
- Version 1 did not read A0 and A1. The current sensing for them is drawn in
  `hardware/barrier/schematic_current_sense.svg`, and version 2 reads them (below). The
  board as built is in `schematic.svg`.
- On the bench board, over USB, the registers behaved as designed and a simulated stroke of
  1000 ms lasted 1000 ms by the board's count (2026-12-31, `rig_facts.md`, section 3.3;
  `bench.py barrier`, `stroke` and `stop`). Through RS-485 it raised and lowered the bench
  actuator and answered the bus during every stroke. **Open**: at one power-up several
  registers held wrong values and two strokes did not move the rod, which has not been
  reproduced (same section).

**Current sensing, built in and off until it is turned on** (Ryan, 2027-01-01: one flash for
every barrier board, and the sensing switched on over the bus when a board gets its circuit).
Version 2 of the barrier sketch, and version 3 for the end of the travel (below). Version 3
passes 38 unit tests on a computer and compiles to 18,568 bytes (version 4: 40 tests, 18,650 bytes). Version 2 ran on the bench
board with the sensing off (`rig_facts.md`, section 3.3). **Not done**: any run of version 3
on a board, and any stroke with the sensing on.
- A0 (R_IS) and then A1 (L_IS) are read once in every PWM period (2 ms), starting at the
  centre of the PWM's on-pulse: Timer1's overflow interrupt starts the first conversion and
  the converter's interrupt starts the second, so nothing waits. The driver reports the
  current only while its upper switch is on, so a reading taken there is the motor's current
  at any PWM value, and the circuit needs no filter for the PWM (Ryan, 2027-01-01, asked
  whether resistors alone would do). Each reading is smoothed over about 8 samples (16 ms).
  Registers 8 and 9 show both, in counts of 5 V / 1024, with the sensing on or off, so a new
  circuit can be checked over the bus before it is trusted.
- Register 10 turns the sensing on (1) or off (0, the start value). With it off the current
  changes nothing, which a board with no circuit needs, because its A0 and A1 float.
- With it on, a check uses the reading of the driven side only: L_IS for a raise, R_IS for a
  lowering (version 3, see "The end of travel by a fall of the current" below; version 2
  used the larger of the two readings against a fixed end level). A fall of the current by
  the fall value (register 11) within 64 ms, held for the hold time (13), ends the stroke as
  completed: the actuator's limit switch has opened. This check runs only in the ramp and
  the end time. A current at or above the jam level (12) for the hold time stops the stroke
  with fault 8, and this check does not run during the blank time (14) from the stroke's
  start. A value of 0 turns its check off. Neither check runs during a simulation.
- Start values: fall 0, jam level 0, hold time 20 ms, blank time 150 ms. Ranges: fall and jam
  level 0 to 1023, hold time 1 to 1000 ms, blank time 0 to 5000 ms. The hold time has to be
  shorter than the 64 ms window for the fall check to end a stroke. All are **provisional**.
- Registers 10 to 14 hold from the next stroke. A change during a stroke is refused with
  error 1 and a value out of range with error 3, and the register gets its value back. An
  accepted change clears neither an error nor a fault. Command 8 in register 0 saves the
  five values in EEPROM cells 21 to 32. A board with nothing saved, or with damaged cells,
  starts with the sensing off and reports no error for it.
- Register 15 holds the largest current of the last stroke, noted with the sensing on or off.
  Register 16 tells how the last stroke ended: 1 its time, 2 the fall of the current, 3 a
  stop, 4 the jam level, 5 the longest time.
- **Inferred**, not measured: both conversions (0.1 ms each) fit inside the shortest
  on-pulse of a ramp, 0.55 ms at a PWM value of 70. A capacitor at the pin must be small
  enough for the voltage to settle within the first part of the pulse: 100 nF with the 2 kΩ
  to ground settles in about 0.2 ms. To be looked at on the bench with the circuit.
- The jam level is per board, because the driver's current ratio differs widely from chip to
  chip (`rig_facts.md`, section 3.3).

**The end of travel by a fall of the current** (Ryan, 2027-01-01, after the first traces on
the bench, `rig_facts.md` section 3.3). Version 3 of the barrier sketch.
- What the traces showed: with the driver on and the motor stopped, each sense line rests at
  62 to 77 counts and not at 0, and the resting value differs between the two lines. Ryan
  expects it to differ between boards and to drift with temperature, so a fixed end level
  would need a calibration that does not stay true. During the ramp the driven side's
  reading rises (to 125 to 160 counts on a raise), and at the limit switch it falls to the
  resting value within about 30 ms.
- Decision (Ryan): no check in the middle of the stroke, at full power. The stroke is tuned
  by its times so that the rod reaches the limit switch while it decelerates. The board
  looks for the fall from the start of the ramp to the end of the end time, and it ends the
  stroke at once when it sees one. Ryan's start value for the deceleration is about 250 ms. The end time
  (register 4, sent with every stroke) is the time-out: a stroke with no fall ends when it is
  over, as without sensing. A worn barrier can be given a longer end time by the program.
- The check compares the driven side's reading with its own highest value of the last 64 ms
  (eight values, one kept every 8 ms, from the start of the stroke). It needs no resting
  value, so nothing is calibrated and drift does not matter.
- A stroke whose rod reaches the limit switch before the ramp, at full power, has no fall
  left to see and ends by its time.

**The ramp is set by its time** (Ryan, 2027-01-01: every barrier will be tuned, and tuning by
times is easier than by a step). Version 3 of the barrier sketch.
- Register 3 is the ramp time in ms: how long the PWM takes to go from the max PWM down to
  the floor plus 1. The old sketch and versions 1 and 2 took the time at each PWM value, so
  a ramp lasted that step multiplied by the number of values (155 for a raise from 255, 185
  for a lowering), and only multiples of 155 or 185 ms could be had.
- The PWM still goes down one value at a time, evenly over the ramp time. A ramp time that
  is the old step multiplied by the number of values gives the same stroke as before, ms for
  ms. A stroke lasts middle time + ramp time + end time.
- A stroke with a ramp and a ramp time below 20 ms is refused with error 3. **Inferred**
  reason for the limit: a program that still sends the old step (1 to 5) would otherwise get
  a ramp of a few ms, which is a sudden stop at the end of the travel. So the control
  program's stroke values have to change to ramp times when a board gets version 3.
- The two floors stay as they are, 100 for a raise and 70 for a lowering, so a barrier is
  tuned by three times for each direction: middle, ramp and end (the time-out).

**Where the barrier is, in register 17** (Ryan, 2027-01-01: the control program has to be able
to poll a board after a raise or a lowering and see whether the barrier is moving up, moving
down, at the top or at the bottom). Version 4 of the barrier sketch.
- The board has no input that tells where the rod is. The actuator's limit switches only cut
  its motor. So register 17 reports what the board can know: 0 not known, 1 up, 2 down, 3 up
  by the stroke's time only, 4 down by the stroke's time only.
- 1 and 2 are set when a stroke ended by the fall of the current, which shows that the rod
  reached the limit switch. 3 and 4 are set when a stroke ended by its time, which is every
  stroke of a board with the sensing off.
- It is 0 from a restart, from the start of a stroke until its end, and after a stop or a
  fault. A simulation does not change it. It is not kept in the EEPROM.
- A poll reads the state (register 20: 1 raising, 2 lowering, 0 idle, 100 fault) for the
  movement and register 17 for the place.
- Saved values of version 2 (layout 1) are not read by version 3 (layout 2), because the
  meaning of register 11 changed. The board then starts with the sensing off.

The pump's v2 sketch calls the AccelStepper library, which uses floating-point arithmetic, from an
interrupt every 50 us. **Inferred**: a call that makes a step takes longer than 50 us. The proposed
design has one Timer1 interrupt for each step and whole-number arithmetic for the ramp. The step
pin is D9, which Timer1 can switch by itself, so the pulse does not depend on the program. The
pump build measures the handler's time before it decides.

The pump sketch is written (`Arduino/src/pump/`, 2026-12-31) to that design. It compiles and
passes 23 unit tests on a computer against a model of Timer1. It has not run on a board.
- Timer1 runs in fast PWM with ICR1 as its top and a prescaler of 64 (4 us for each count). It
  raises D9 at 0 and lowers it at OCR1A, so the pulse has no jitter. One compare interrupt after
  each pulse counts the step and writes the time to the next step into ICR1.
- The ramp is the AccelStepper library's (its first step time and its step-by-step rule) in
  whole numbers, with one 32-bit division in the handler. The model gives 2.749 s for the
  delivery that the old sketch made in 2.75 s on the maze (`rig_facts.md`, section 1.7).
- Registers 0 to 7 and the two coils keep their meaning. New: register 8 stops a delivery, 9 and
  10 report the steps made, 11 the longest time of the step handler, for the bench, and 12
  sets the longest delivery time.
- Limits: speed 16 to 4000 steps/s, acceleration 20 to 65,535 steps/s2, pulse width 1 to 100 us.
  An acceleration of 0 is refused with error 3 (T61). The first row of the example parameter
  file has 0, so the control program must send a real value before a pump is flashed.
- The longest delivery time is in register 12, in tenths of a second: 100 (10 s) after
  power-up, 1 to 600, not saved. The compiled maximum is 60 s, and both numbers are provisional
  (`firmware_standard.md`, section 12). A delivery that lasts longer is stopped with a fault
  (Ryan asked for the register, 2026-12-31).
- The sensors and the buttons are not acted on during a delivery, as in the old sketch.
  A delivery that starts short of the syringe-side sensor can therefore run past it, by up to
  the 65,535 steps of one command. The sketch also has no guard against a sensor that has
  failed or a lead that has come off, which both read as "not at the sensor". Ryan reviewed
  both points on 2026-12-31 and left them as they are for this rig.
- A delivery with more steps back than forward is refused with error 3, wherever the slide
  is, so no delivery ends behind its start and none can run the slide into the motor-side end
  (Ryan, 2026-12-31). A delivery is therefore taken at the motor-side sensor, and the control
  program can move the slide off that sensor. The old sketch refused every delivery there. At the syringe-side sensor every delivery is refused (error 5)
  (Ryan, 2026-12-31).
- Registers 14 and 15 hold the slide's position as a signed 32-bit count (low half in 14):
  steps forward minus steps back since power-up, or since the slide last reached the
  motor-side sensor, by a move back or by the backward button, which sets it to 0. A delivery
  that runs inside that sensor's zone does not set it to 0 again. Button moves are counted, and a move counts when it
  ends. On the bench the motor-side sensor stays active for about 5,000 steps forward of the
  place where it switches on (rig_facts.md, section 3.2), so the position's 0 is that place
  and not the place where the sensor lets go. With a measured volume for one step, the control program can follow the volume left in
  a syringe from this count, also after someone has used the buttons (Ryan, 2026-12-31). The
  count is lost at a power-down, so the program reads it at set-up. The volume for one step is
  not measured yet (T68).
- Register 16 holds the travel from the motor-side sensor to the syringe-side sensor in units
  of 16 steps, because the travel of a large syringe passes the 65,535 of one register (Ryan
  asked for it, 2026-12-31). The board measures it when a button brings the slide to the
  syringe-side sensor after the position was set to 0 at the motor-side sensor, with no
  power-down between. It saves the value in EEPROM cells 17 to 20 with its complement, and it
  shows 0 until a pump has made that run once. Cells that do not match read as 0, so no
  separate mark is kept. A delivery does not measure it, because a delivery does not stop at a
  sensor. The count is open loop: a missed step, the play of the screw and the reed sensors'
  switching points make the value differ a little from run to run. How much is to measure.
  The bench pump's travel is 84,776 steps, more than one move of 65,535, so a homing from the
  syringe-side end takes two moves back and a longer time in register 12 (rig_facts.md,
  section 3.2).
- Register 19 shows what the board reads at its inputs, also during a move, as a sum: 1 for
  the motor-side sensor, 2 for the syringe-side sensor, 4 for the forward button and 8 for the
  backward button (Ryan asked for it, 2026-12-31). Coil 0 still shows the syringe-side sensor.
- Registers 17 and 18 set a delivery's move back apart from its advance: 17 is the top speed
  of the move back (0, the start value, means the speed in register 2), and 18 is the wait
  between the last step forward and the first step back in ms, up to 250 (0, the start value,
  means the time of a first step from rest, as before). They are for tests of dripping. Both
  hold from the next delivery and are not saved (Ryan, 2026-12-31).
- A move back (register 13: steps, written after the speed, acceleration and pulse width in
  registers 2 to 4) moves the slide backward only. It is taken at the syringe-side sensor, refused at the motor-side sensor
  (error 4), and it ends, as completed, when it reaches the motor-side sensor. It does not set
  coil 1. With it the control program can bring the slide to the motor-side sensor and then
  off it with a delivery, to make a pump ready for a new syringe (Ryan, 2026-12-31). A full
  travel may need a longer time in register 12. The control program does not use it yet.
- Measured on the bench pump, 2026-12-31 (`rig_facts.md`, section 3.2): the handler takes 56 to
  60 us at most, and the motor ran without a stall that could be heard at 3200 and 4000
  steps/s.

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
