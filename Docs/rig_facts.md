# Rig facts

Measured and verified facts about the maze's hardware that the code depends on. Each entry
says what is known, how it is known and when. Plans and decisions belong in
`refactor_todo.md`. Task facts (apparatus geometry, protocol, cohort) belong in the shared
context package.

How sure each entry is:

- **Measured**: observed on the rig, with the date and the method.
- **Read**: read from source code or a data sheet, with the file.
- **Inferred**: a conclusion from measured or read facts that was not tested directly.
- **Unknown**: an open question that someone should settle.

Do not put addresses, serial numbers or account names in this file. The repository is public.

## 1. Modbus bus

### 1.1 Layout

- **Read** (`Ubuntu/main_2s2c_v2.py`, `Ubuntu/mazecontrol/devices.py`): one serial port,
  `/dev/ttyUSB0`, Modbus RTU at 9600 baud, through an FTDI FT232 USB adapter. 21 devices:

  | Devices | Modbus IDs |
  |---|---|
  | 16 barrier actuators | 1, 2, 3, 5, 6, 7, 9, 10, 11, 13, 14, 15, 18, 19, 20, 17 |
  | 4 syringe pumps | 4, 16, 12, 8 |
  | Room lights | 21 |

- **Measured** (2026-12-22): all 21 answer a read of holding register 0.
- **Read** (`Arduino/*.ino`): each board is an Arduino Nano running the ArduinoModbus RTU
  server. Holding registers: 8 on an actuator, 2 on the lights, 3 on the stepback pump
  sketch. The sketches set no time-out, so the library's defaults apply (section 1.5).
- **Unknown**: which ArduinoModbus version is on the boards. The copy in the lab's Arduino
  folder is 1.0.1 with ArduinoRS485 1.0.0. Section 1.5 reads that copy.
- Each intersection's barriers have their own power supply, bought to carry the start
  current of all the barriers of that intersection at once (Ryan, 2026-12-25, from
  memory). Not tested. The intersections are East (A1 to A3), North (A4 to A6), West
  (A7 to A9), South (A10 to A12) and the centre (A13 to A16), from the door registry of
  the shared context package.
- The bus is a two-wire design (Ryan, 2026-12-22), so every board is on the same pair as
  the computer and as every other board.

### 1.2 Speed of one exchange

Measured 2026-12-22 with `Ubuntu/mazecontrol/bus_timing.py`, reads of register 0.

- **Measured**: the FTDI adapter's latency timer is 16 ms, the factory default
  (`/sys/bus/usb-serial/devices/ttyUSB0/latency_timer`). The adapter holds received bytes
  for up to that long before it hands them to the computer.
- **Measured**: with the timer at 16 ms, a read through minimalmodbus with the control
  program's settings takes 27 to 32 ms. The answer is complete at most 24 ms after the
  request.
- **Measured**: with the timer at 1 ms, the answer is complete at most 11.4 ms after the
  request (median about 9 ms, 480 reads). pyserial sets it with
  `serial.Serial.set_low_latency_mode(True)`, which needs no root rights. The setting lasts
  until it is set back, the adapter is unplugged or the computer restarts.
- **Inferred**: the devices are not the slow part. More than half of each exchange at the
  default setting is the adapter waiting.
- **Read** (`devices.py`): the control program's time-out for an answer is 0.05 s. It has
  room at either timer setting.

### 1.3 Spacing between exchanges

Measured 2026-12-22, reads only, devices idle.

- **Measured**: bursts of 16 reads with 1.5 s of rest after each burst, the silence between
  the reads of a burst shortened from 250 ms to 5 ms in ten steps: 480 of 480 answered at
  the 16 ms timer setting, and 480 of 480 at 1 ms. Silences below 5 ms were not tested in
  this form.
- **Measured**: reads without any rest, 20 ms of silence after each answer, for 2, 4, 8,
  16 and 32 s: 1,300 of 1,300 answered.
- **Measured**: damaged answers do occur. One wrong checksum in about 1,700 reads without
  rest (after 16 s of a 64 s step). In an earlier run, two wrong checksums and one short
  answer within 400 reads.
- **Unknown**: how often an exchange is damaged in a real session, where traffic is sparse
  and motors and pumps are running.

### 1.4 A damaged frame makes the devices deaf

Measured 2026-12-22 by sending a frame that no device can act on, waiting, and then sending
a normal read to a different device.

| Frame sent first | Normal read answered |
|---|---|
| Request cut short (4 of its 8 bytes) | 0 of 55 at waits from 20 ms to 1.5 s. 24 of 24 at waits from 2 s to 8 s. |
| Complete request with a wrong checksum | 0 of 3 at 0.05 s and at 0.2 s. 2 of 3 at 0.5 s. 3 of 3 at 1 s and at 2 s. |

- **Measured**: the deaf time applies to devices other than the one the damaged frame was
  addressed to. Every device that hears the frame is affected.
- **Measured**: a request sent during the deaf time is not answered, and it extends the
  deaf time. A script that kept sending one request every 0.4 s after the first damaged
  answers got no answer from any device for 19 minutes. The devices answered again once
  the bus had been left alone. They did not need a power cycle.
- **Inferred**: the control program waits 0.5 s after a failed write and tries three times
  (`devices.py`). After a frame that was cut short, all three tries fall inside the 2 s
  deaf time, so the command ends in "gave up after 3 attempts".
- **Rule for any program that uses the bus**: after an exchange that fails (no answer,
  short answer or wrong checksum) from a device that is not known to be moving, send
  nothing to any device for at least 2 s. The planned value is 2.5 s.

### 1.5 Where the deaf time comes from

Read from ArduinoModbus 1.0.1 (`src/ModbusRTUServer.cpp`, `src/libmodbus/modbus.c`,
`modbus-rtu.cpp`, `modbus-private.h`) and ArduinoRS485 1.0.0. Version 1.0.9 has the same
time-out values. The first reading, on 2026-12-22, missed `_modbus_rtu_receive` and left two
findings unexplained. It was corrected on 2026-12-23.

How a board receives:

- **Read**: the library does not find the end of a frame by the silence after it. It
  reads the device ID and the function code, works out from the function code how many
  bytes must follow, and waits for exactly that many (`_modbus_receive_msg`).
- **Read**: a frame carries one ID, the board's, in the request and in the answer. The
  board checks the ID only after the whole frame has been received
  (`_modbus_rtu_check_integrity`). A frame for another board is not checked for its
  checksum.
- **Read**: after a complete request for another board, the board expects that board's
  answer next. It reads the next frame as an answer and ignores it
  (`confirmation_to_ignore` in `_modbus_rtu_receive`). It waits for that answer for up to
  `_RESPONSE_TIMEOUT`, 500 ms.
- **Read**: while it waits for the missing bytes of a frame, it allows `_BYTE_TIMEOUT`,
  500 ms. It then reads with `RS485.readBytes()`, which waits up to the Arduino `Stream`
  time-out, 1000 ms by default, when fewer bytes are there than it asked for.
- **Read**: error recovery is off on the server (`MODBUS_ERROR_RECOVERY_NONE`), so the
  library does not flush its buffer after an error.

What follows, with the measurement that confirms each point:

1. **Normal traffic works.** Each board reads the other board's answer as the expected
   answer and ignores it. **Measured**: a read of device 2, 20 ms after device 1 answered
   a read: 5 of 5 answered.
2. **A request that gets no answer makes every other board deaf for 500 ms.** The boards
   wait for the answer, and the next frame from the computer within that time is taken for
   it and ignored. **Measured** (2026-12-23, a valid read sent to an ID that no board has,
   then a read of a real device, 5 tries at each wait): 0 of 5 answered after 0.05, 0.2
   and 0.4 s. 4 of 5 after 0.5 s. 5 of 5 after 0.6, 0.8 and 1.0 s.
3. **The swallowed request can leave bytes behind.** A request read as an answer has a
   different length, so part of it stays in the buffer and is then read as the start of a
   new request. The board waits for the rest (point 4).
4. **A frame with bytes missing holds every board for 2.0 s.** For a read request cut to
   4 bytes the waits are 500 ms, then 1000 ms, then 500 ms. **Measured**: section 1.4,
   first row.
5. **Answer bytes that do not follow a request are read as a request.** A read answer has
   7 bytes and a read request has 8, so the board waits for one more byte (point 4).
   **Measured**: the 7 bytes of device 1's answer sent by the computer, then a read of
   device 2 after 20 ms or 0.5 s: 0 of 5 answered each time.
6. **A complete request with a wrong checksum acts like point 2.** The addressed board
   rejects it and does not answer, and the others wait 500 ms for the answer.
   **Measured**: section 1.4, second row.

What it means for the rig:

- **Inferred**: a command sent to a board that does not answer costs the next command.
  The actuator sketch moves a barrier inside `delay()` and the pump sketch steps in a
  loop, and neither polls the bus meanwhile. A command to a moving barrier or a running
  pump gets no answer, so the command sent to any other board within the next 500 ms is
  lost, and with a multi-register write it can leave bytes that hold the boards for up to
  2 s more. Not yet measured with a real stroke (section 1.7).
- **Inferred**: this is what the control program's 0.5 s pause after a failed write
  works around. 0.5 s is at the edge (4 of 5 answered), and it is too short after a
  frame with bytes missing.
- **Rule**: after a request that was not answered, send nothing to any board for more
  than 0.5 s. After any exchange that came back damaged or short, send nothing for more
  than 2 s. One rule of 2.5 s covers both.

### 1.6 Can the deaf time be shortened

- **Read**: nothing on the computer can shorten it. The waits are in the firmware of each
  board, and the stock `ModbusRTUServer` class offers no setting for them.
- **Read**: two changes in the firmware would shorten it, and both need every board
  flashed again:
  1. `RS485.setTimeout(ms)` in the sketch's `setup()` shortens the 1000 ms part. It is a
     standard `Stream` call and needs no change to the library.
  2. The 500 ms byte time-out is set with libmodbus's `modbus_set_byte_timeout()`. The
     server class keeps its `modbus_t*` in a protected member, so the sketch needs a small
     subclass that calls it, or a copy of the library with `_BYTE_TIMEOUT` changed.
- **Read**: the 500 ms wait for another board's answer is the response time-out, set with
  `modbus_set_response_timeout()` in the same way as the byte time-out.
- **Inferred**: at 9600 baud one byte takes about 1 ms on the wire, and a board answers
  within about 11 ms. A response time-out of about 30 ms and byte and stream time-outs of
  about 10 ms would cut the deaf times from 0.5 s and 2 s to tens of milliseconds. Not
  tested. The response time-out must stay longer than the slowest board's answer.
- **Written, not tested (2026-12-23)**: the sketches in `Arduino/v2` set all three
  time-outs through a small subclass (`MazeBus.h`): response 50 ms, byte 10 ms, stream
  10 ms. The response value is above the 30 ms first proposed because an actuator can be
  13 ms into an EEPROM write when a request arrives. They compile for the Nano and have
  not run on a board. `Arduino/v2/README.md` has the bench test.
- The firmware work is T60 in `refactor_todo.md`. Bench-test one actuator and one pump off
  the maze before the rig is flashed.

### 1.7 The bus while the maze moves

Measured 2026-12-25 with the rig checker (`python -m mazecontrol.rig_checker`, tests in
`Ubuntu/mazecontrol/rig_tests.py`): 30 tests, each run once and watched by Ryan on the
tracker's video. Adapter timer at 16 ms. All ran as predicted.

- **Read** (`Arduino/ActuatorControl_Modbus_Maze.ino`, the AccelStepper pump sketch): after
  a stroke or a delivery the sketch empties its serial buffer (`clearBuffer`). A request
  sent to a moving barrier or a running pump is never answered, not even after the motion
  ends. A frame that is on the wire at that moment is cut in two.
- **Measured**: a move command (five registers) is answered in 5 to 21 ms, median 15 ms
  (over 100 commands). A read takes 3 to 25 ms, median 13 ms. A one-register write to the
  lights takes 5 to 19 ms.
- **Measured**: a barrier's silent time is the sketch's stroke time,
  midMoveTime + (255 - floor) x 1 + 300 ms, with the floor 100 going up and 70 going down,
  counted from the answer to the move command. All 16 barriers answered a read sent 60 ms
  (up) or 75 ms (down) after that time, and each cycle count rose by one.
- **Measured** (fastest and slowest barrier, one stroke at each moment): going up, no
  answer 30 ms before the predicted end and an answer at the predicted end. Going down, no
  answer at the predicted end and an answer 30 ms after it. The lowering stores the cycle
  count in the EEPROM before the sketch looks at the bus again.
- **Measured**: all 20 reads sent to a barrier before the end of its stroke went
  unanswered, and the barrier answered after 2.5 s of quiet each time.
- **Measured** (one run): after a read of a moving barrier went unanswered, a read of an
  idle barrier 0.1 s later was not answered, and neither was a second one 0.8 s after the
  lost read. After 2.5 s of quiet all 16 barriers answered. This confirms section 1.5,
  points 2 and 3, with a real stroke: the program's 0.5 s pause is too short.
- **Measured**: reads of two idle barriers every 0.25 s during another barrier's stroke
  were all answered (13 of 13), and the moving barrier answered after its stroke.
- **Measured** (three cycles of one barrier, the same timing each cycle): with reads of an
  idle barrier back to back across the end of the stroke, the barrier that had moved did
  not answer 115 ms after the predicted end of all three lowerings, and answered after
  2.5 s of quiet. After all three raisings it answered at 100 ms. So a frame on the wire
  when a stroke ends can leave that barrier deaf for a time.
- **Inferred**: in a session a barrier can miss a command sent to it within about 2 s of
  the end of its own stroke, when another command was on the wire at that end.
- **Measured**: three barriers, and all 16, raised and lowered with 0.25 s of rest after
  each command (288 ms from command to command): every command was answered, and every
  command register read 0 after the last stroke.
- **Measured** (four pumps, one delivery of 544 steps forward and 320 back at 1600 steps/s
  and 800 steps/s2): each pump reports 2.75 s for the delivery. The AccelStepper formula
  gives 2.91 s. Each answered a read 4.4 s after the command. Where its silent time ends
  was not searched.
- **Measured** (shorter rests, one run each): all 16 barriers raised and lowered with
  commands 80 ms apart (50 ms of rest) and 48 ms apart (10 ms of rest). Every command was
  answered, every stroke ended, every cycle count rose by one and no board was reset. At
  those spacings all 16 commands are out (1.2 s and 0.7 s) before the shortest stroke ends
  (1.5 s). Groups of 3 and of 8 barriers passed at 144, 80 and 48 ms.
- **Measured** (one run): all 16 with commands 144 ms apart (100 ms of rest). The
  commands take 2.2 s, so the first strokes end while later commands are on the wire.
  After the lowering, the first barrier did not answer a read 2.2 s after its stroke
  ended, 1.7 s after the last command to another barrier. It had lowered (cycle count up
  by one) and answered after 2.5 s of quiet. This is the fault of the frame-in-flight
  test, seen in a barrier change. The same change 288 ms apart passed once, so the fault
  depends on where a frame falls against the end of a stroke.
- **Inferred**: a barrier change is safest when every command is sent before the first
  stroke ends, and nothing is sent to a barrier for 2.5 s after the last traffic that
  overlapped the end of its stroke.
- **Unknown**: the spacing of the barrier commands in a real session, where the program's
  own code sends them.

## 2. Control computer storage

Checked 2026-12-22.

- **Measured**: system drive, a 250 GB SATA SSD, about 108 GB free.
- **Measured**: data drive, a 500 GB SATA SSD, ext4, mounted at `/mnt/maze-data` through
  `/etc/fstab` by UUID, 453 GB free. It mounts at start-up without a login.
- **Measured**: backup drive, a 5 TB external USB disk labelled `WD_BLACK` (2.5 inch,
  4800 rpm, about 110 MB/s), exFAT, 3.6 TB free. It mounts at
  `/media/<user>/WD_BLACK` only after a user logs in at the desktop. SMART passed with
  no reallocated, pending or uncorrectable sectors, 4,375 power-on hours. No full surface
  scan has been run.
- **Measured**: the backup drive already holds `Maze Control Data/Session Data/LGT Data`
  with 32 older session folders. The nightly upload removes what Box confirms, so the
  backup folder in `local_config.json` must be a new, empty folder.
- **Measured** (from file sizes on Box, 2025 and 2026): a session's video has a median of
  30 GB, a 95th percentile of about 45 GB and a maximum of 113 GB. 44 of 221 recording
  days exceeded 100 GB in total. The largest day was 201 GB.
