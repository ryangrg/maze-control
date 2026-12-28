# Firmware v2: boards that answer while they move

Three sketches for the maze's Arduino Nano boards, written 2026-12-23. They replace the
sketches one folder up. **Status: parked on 2026-12-23. They compile. Nothing here has run
on a board.** The maze keeps the old sketches for now. This work will be combined later
with firmware that senses the actuator's motor current to detect the end of a stroke.
Bench-test one actuator and one pump off the maze before any board on the maze is flashed.

| Sketch | Boards | Replaces |
|---|---|---|
| `ActuatorControl_v2` | 16 barrier actuators | `ActuatorControl_Modbus_Maze.ino` |
| `SyringePumpControl_v2` | 4 syringe pumps | `SyringePumpControl_Toshiba_AccelStepper.ino` |
| `LightControl_v2` | 1 light board | `Modbus_12V_PWM_Light_Control_Maze.ino` |

`MazeBus.h` is the same file in each folder (an Arduino sketch can only include files from
its own folder). `checks/firmware_check.sh` fails if the copies differ.

## What changes

1. **The board answers at any time.** A timer interrupt times the stroke or steps the
   motor, and `loop()` keeps reading the bus. The old sketches did not answer during a
   stroke or a delivery.
2. **Short bus time-outs** (`MazeBus.h`). With the library's defaults a board ignores the
   next frame for 500 ms after a request to another board that gets no answer, and for up
   to 2 s after a frame with bytes missing (`Docs/rig_facts.md`, section 1.5). The new
   values are 50 ms and 10 ms.
3. **One action at a time.** A command that arrives during an action is refused and
   counted. It is not kept and it is not run later. The write is still acknowledged, so
   the control program must read the state to know (to-do item T62).
4. **Status registers** on every board: state, actions completed, commands refused, the
   reason for the last refusal, restarts, firmware version, seconds since power-up.
5. **Refused values.** Pump: a speed or an acceleration of 0 (T61). Actuator: a PWM above
   255, or a deceleration step of 0 ms with a ramp. Lights: a brightness above 255 is held
   at 255.

The motion is unchanged: the actuator's stroke profile is the old sketch's step for step,
and a delivery has the same step counts, speed, acceleration and pulse width.

## Registers

The command registers keep their old numbers, so the control program's writes work
unchanged. The register tables are at the top of each sketch. The status registers start
at register 7 (actuator), 8 (pump) and 2 (lights).

## Do not flash the maze before the control program is ready

With the old firmware a command to a moving barrier got no answer, and the program sent it
again half a second later, by which time the stroke had usually ended. With v2 the same
command is acknowledged and refused, so a program that does not read the state loses it.
In the simulated sessions this happens to one barrier (A4, the one with the longest
stroke), 297 times in 62 sessions. Flash the maze only together with a control program
that waits for a device to be free and confirms each action (T62).

A mix of old and new boards on one bus works, but the old boards keep their long
time-outs, so the bus rules stay those of the old firmware until every board is flashed.

## Differences to check on the bench

- **Pump step timing.** The interrupt looks at the clock every 50 us, so each step can be
  up to 50 us late. At 1600 steps/s that is about 4 % slower at full speed. The step count
  is exact. Compare the delivery time in registers 5 to 7 with the old sketch's, and weigh
  one delivery.
- **Pump registers 0 to 4** are cleared when the delivery starts. The old sketch cleared
  them when it ended.
- **Pump buttons.** A held button steps 8 (slow) or 32 (fast) steps for each pass of the
  loop, with a bus check in between. The feel of the slow speed may differ slightly.
- **Actuator after a lowering.** The cycle count is written to the EEPROM in the loop,
  which takes about 13 ms. A command in that time is answered that much later.
- **Restart count.** The actuator keeps it at the second EEPROM address of the EEPROMEx
  pool. The cycle count stays at the first, where the old sketch put it. The first start
  after flashing reads an unwritten EEPROM as restart 1.

## Build

```
checks/firmware_check.sh
checks/firmware_check.sh --keep <folder>
```

The first form compiles each sketch once. The second compiles one `.hex` file for each
board ID and keeps them. It needs `arduino-cli` with the `arduino:avr` core, and the
libraries ArduinoModbus (1.0.1 was used), ArduinoRS485, EEPROMEx and AccelStepper (1.64).
Set `ARDUINO_LIBRARIES` if they are not in the sketchbook folder that `arduino-cli`
reports.

## Flash one board

Each board has its own Modbus ID, set at build time. Connect the board by USB and run,
with the board's ID and the port that `arduino-cli board list` shows:

```
arduino-cli compile --upload -p <port> --fqbn arduino:avr:nano \
  --build-property compiler.cpp.extra_flags=-DNODE_ID=<id> Arduino/legacy/v2/ActuatorControl_v2
```

A Nano with the old bootloader needs `--fqbn arduino:avr:nano:cpu=atmega328old`. Keep the
board's old sketch file and ID at hand, so the board can be flashed back.

IDs: actuators A1 to A16 are 1, 2, 3, 5, 6, 7, 9, 10, 11, 13, 14, 15, 18, 19, 20, 17.
Pumps R1 to R4 are 4, 16, 12, 8. The light board is 21.

## Bench test

With one flashed board on an RS-485 adapter, from the repository's top folder:

```
PYTHONPATH=Ubuntu python Arduino/legacy/v2/firmware_bench.py <serial port> actuator <id>
PYTHONPATH=Ubuntu python Arduino/legacy/v2/firmware_bench.py <serial port> actuator <id> --move
```

The first run moves nothing: it reads the status registers and measures how soon the
board answers after a request to an absent board and after a frame cut short. The second
also runs strokes (or a delivery, for `pump`), reads the state during them, sends a second
command that must be refused, and for an actuator stops a stroke part-way. Set the stroke
and delivery values at the top of the script for the device on the bench first.
