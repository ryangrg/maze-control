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
- **Read** (`Arduino/legacy/*.ino`): each board is an Arduino Nano running the ArduinoModbus RTU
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
- **Read** (the rig's USB device list, 2026-12-30): the adapter's chip is an FTDI FT232R
  (USB vendor 0403, product 6001), the same chip as in the bench adapter on the Mac. Its
  latency timer was at 16 ms again on that day.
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
- **Written, not tested (2026-12-23)**: the sketches in `Arduino/legacy/v2` set all three
  time-outs through a small subclass (`MazeBus.h`): response 50 ms, byte 10 ms, stream
  10 ms. The response value is above the 30 ms first proposed because an actuator can be
  13 ms into an EEPROM write when a request arrives. They compile for the Nano and have
  not run on a board. `Arduino/legacy/v2/README.md` has the bench test.
- The firmware work is T60 in `refactor_todo.md`. Bench-test one actuator and one pump off
  the maze before the rig is flashed.

### 1.7 The bus while the maze moves

Measured 2026-12-25 with the rig checker (`python -m mazecontrol.rig_checker`, tests in
`Ubuntu/mazecontrol/rig_tests.py`): 30 tests, each run once and watched by Ryan on the
tracker's video. Adapter timer at 16 ms. All ran as predicted.

- **Read** (`Arduino/legacy/ActuatorControl_Modbus_Maze.ino`, the AccelStepper pump sketch): after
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
- **Measured** (2026-12-29, one short session run by `main_2s2c_v2.py`, 58 exchanges):
  in a session the barrier commands of one change start 48 ms apart (47 to 49), in changes
  of 2 to 8 barriers. A write of five registers was answered in 37 ms (21 to 45), and the
  bus then keeps its 10 ms of silence. A change of 8 barriers is sent in 0.38 s, and All UP and
  All DOWN (16 barriers) were each sent in 0.72 s, which is before the first stroke ends. Every exchange was
  answered on the first attempt.

### 1.8 What the bus library costs on a board

Read and built 2026-12-27 (ArduinoModbus 1.0.1, ArduinoRS485 1.0.0, PlatformIO's AVR platform
5.1.0, the test sketch in `Arduino/src/bus_test`). Nothing here was measured on a board.

- **Read** (`ModbusRTUServer.cpp`, `modbus.c`, `modbus-rtu.cpp`): `poll()` returns at once only
  when no byte is waiting. Once a frame has started it stays inside `poll()` until the frame is
  complete or a time-out ends the wait. After a complete request to another board, the next
  `poll()` waits for that board's answer for up to the response time-out.
- **Inferred**: with the library's defaults a board's `loop()` can stand still for 500 ms, and
  for up to 2 s after a frame with bytes missing. With the new time-outs the longest wait is
  the response time-out, 50 ms.
- **Read** (same files): `poll()` keeps a 256-byte buffer for the request on the stack, and the
  reply adds one of 260 bytes. The bus therefore needs more than 516 bytes of stack.
- **Built**: a sketch with only the stock server uses 1,039 of the 2,048 bytes of RAM for global
  variables and 12,548 bytes of flash. The test sketch with `MazeBus.h` uses 1,126 bytes of RAM
  and 14,192 bytes of flash, which leaves 922 bytes for the stack and the library's heap
  (the 32 registers take 64 bytes of it).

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

## 3. Boards and parts

Added 2026-12-27 from Ryan's product documents and photos of two bench set-ups, one actuator
and one pump. A photo of the light board followed on 2026-12-30.

### 3.1 RS-485 converter, on every board seen

- The board is a generic design, XY-K485, sold under several brands. The last units bought
  were ACEIRMC (Ryan, 2026-12-27). The brand of the units on the maze is **unknown**.
- **Read** (manual of the DROK version, SKU 2001709006; its part layout matches the two boards
  photographed): supply 3.0 to 30 V, works with 3.3 V and 5 V logic, 110 to 256000 baud, at
  least 40 devices on one network. **Unknown**: whether every brand uses the same chips.
- **Read** (same manual): the converter's TXD pin is its input and RXD its output, so the
  wires are not crossed: D1 (TX) to TXD, D0 (RX) to RXD.
- **Read** (manual): the 120 ohm termination is off unless the `R0` pads are shorted.
  **Unknown**: whether any converter on the maze has them shorted.
- Direction control is automatic (Ryan, 2026-12-27). The logic side has only VCC, TXD, RXD
  and GND.
- **Read** (ArduinoRS485 1.0.0, `RS485.h`): on an AVR board the library's default direction
  pin is D2. **Inferred**: nothing needs that signal, so D2 can be released.
- **Read** (ArduinoRS485 1.0.0, `RS485.cpp`, 2026-12-27): with the default, `begin()` makes D2
  an output at 0 V, and the library raises it to 5 V while the board sends an answer, with a
  50 us wait before and after. Every use of the pin is skipped when its number is -1, so
  `RS485.setPins(1, -1, -1)` before the bus starts leaves D2 untouched: an input, as after a
  reset. The receive-enable pin is already -1 on an AVR board. Not yet measured on a board.
- **Measured** (bench, 2026-12-30, two ACEIRMC units from the same purchase): the four-lead
  cable that plugs into the converter's keyed socket has its colours reversed. The red lead
  comes from GND and the black lead from VCC. Wired by colour, one unit had 5 V across it
  backwards twice. It became hot within seconds and gave off a smell, and it was set aside
  untested. Wire a converter by the labels printed beside its socket, never by lead colour.
- **Measured** (bench, 2026-12-30, the second unit wired by its labels, a USB RS-485 adapter on
  the Mac, the lights sketch on a Nano as node 21, about 20 cm of wire, no termination, 5 V
  from a breadboard supply): the board answered at all five baud rates of the trial with 0
  failures in 200 exchanges each. The mean time for one read of four registers was 38 ms at
  9600, 22 ms at 19200 and 38400, 21 ms at 57600 and 15 ms at 115200. These times include the
  adapter's own delay on the Mac, which was not measured apart.
- **Measured** (same bench): a trial at 57600 that was not saved ended after its 10 s and the
  board returned to 9600 with error 10. A trial at 38400 that was saved was kept, and the
  defaults command returned the board to 9600. Brightness changes were accepted, and 300 was
  refused with error 3.
- **Measured** (same bench, 9600 baud, time-outs 50, 10 and 10 ms): a request with its last
  two bytes missing was followed, after a set delay, by a whole request. With no delay the
  board did not answer (0 of 3). With a delay of 5 ms or more, in 5 ms steps up to 150 ms, it
  answered every time (3 of 3 at each delay). The delay runs from the end of the computer's
  write call, so the adapter's buffering adds a few ms of uncertainty. The board is therefore
  deaf for less than about 10 ms after a cut frame, which agrees with the 10 ms byte time-out.
- **Inferred**: a multimeter on a bare D2 reads about 0 V in both cases. With 10 kohm from D2 to
  the 5 V pin it reads 5 V when D2 is released and 0 V when the library drives it.

### 3.2 Nano

- **Working assumption** (Ryan, 2026-12-27): every board is a standard Nano V3 clone. The
  unknowns below are not being pursued.
- **Read** (photos): Mini-USB connector and an Atmel processor. The leads plug onto the
  header pins; the board is not in a socket.
- **Read** (LAFVIN Nano V3.0 manual, a third-party copy on manuals.plus, 2026-12-27):
  ATmega328P-AU at 16 MHz, CH340G USB chip, 7 to 12 V recommended on VIN, 40 mA per pin (the
  chip's absolute maximum; design for 20 mA). It says to disconnect D0 and D1 for an upload,
  and to try the "Old Bootloader" setting if an upload fails.
- **Read** (photo of the bench actuator, 2026-12-27): red on VIN, black on the GND beside it,
  nothing on RST, red on the 5 V pin. A second black lead is on the other GND, beside D2.
- **Read** (photos of both sides of one loose Nano, 2026-12-27): a diode with its symbol on
  the board beside the USB connector, two resistors marked 102 (1 kohm) beside the 16-pin USB
  chip, a three-pin 5 V regulator in the large surface-mount package (SOT-223), and a
  separate crystal for the USB chip.
- **Inferred**: the diode stops the board's 5 V from feeding the USB port, and the two
  resistors sit between the USB chip and D0 and D1. The processor's clock part looks like a
  ceramic resonator, which is less accurate than a crystal. None of these was measured.
- **Measured** (bench Nano at home, 2026-12-30, upload tool and a serial probe): its bootloader
  answers at 115200 baud and not at 57600, so it is the new bootloader. PlatformIO's
  `nanoatmega328` entry uploads at 57600 and fails on it. The upload worked with avrdude at
  115200. Its USB chip appears on a Mac as `usbserial-` with no driver installed. Which
  bootloader the maze's Nanos have is **unknown**.
- **Measured** (same board, 2026-12-30): the new lights sketch answers Modbus requests sent over
  the Nano's own USB port at 9600 baud, with nothing on D0 and D1. Opening the port resets the
  board, so the first request must wait about 2.5 s. Registers 20 to 35 read as designed, a
  brightness of 40 was accepted and one of 300 was refused with error 3.
- **Measured** (the bench light board, 2026-12-31, over its own USB port with D0 and D1
  unplugged and its supply off): before the upload it answered at ID 21 as board type 3. After
  the upload of the lights build on the `MazeBus.h` with the saved board ID (15,680 bytes) it
  answered at ID 1 and not at 21. `bench.py setid --id 21` moved it to 21, and after a reset
  it answered at 21 and not at 1, with no error. The light test passed: both registers took
  5, 40, 128, 255 and 0, and 300 was refused with error 3. **Not measured**: the lights
  themselves with this build, and the board through RS-485.
- **Measured** (same board and set-up, 2026-12-31, version 2 of the lights build with the
  PWM frequency in register 2): the upload with avrdude at 115200 baud verified 15,924 bytes.
  The board kept its ID: it answered at 21 as version 2 and not at 1. Register 2 read 49
  (490 Hz) after a reset. It took 390, 1000, 2000, 12 and 3 (3.9 kHz, 10 kHz, 20 kHz, 120 Hz
  and 30 Hz), and 0, 2 and 2001 were each refused with error 3. A change to 20 kHz left the
  brightness registers at 5 and 200 and did not count as a completed action. The light test
  passed as before. **Not measured**: the signal on D9 and D10, and the lights themselves (the
  supply was off).
- **Measured** (same board with version 2, 2026-12-31, through the RS-485 adapter on the Mac,
  D0 and D1 on the converter and the supply on): the board answered at ID 21, and nothing
  answered at ID 1 or 4. The light test and the frequency test passed as over USB, and Ryan
  saw the LEDs light during the light test. At each of the five baud rates 0 of 200 reads of
  four registers failed, with 38.0, 22.0, 22.0, 18.6 and 6.4 ms for one read. With both
  lights at 2 of 255 and the frequency at 20 kHz, Ryan saw both LEDs glow dimly. With that
  brightness held and the frequency stepped through 20 kHz, 10 kHz, 3.9 kHz and 490 Hz, three
  seconds each and twice over, he saw no change in their brightness (by eye). The LEDs run
  straight from the Nano's pins here, so this says nothing about a switch module. **Not
  measured**: the signal on D9 and D10.
- **Measured** (three bench boards on one RS-485 cable to the adapter on the Mac, 2026-12-31,
  9600 baud, read-only requests): the light board answered at ID 21 (version 2), the pump at
  ID 4 (version 1) and the barrier at ID 1 (version 1), each idle with no error and each
  reporting its own ID in register 36. Nothing else answered among IDs 1 to 30 and 100 to
  125. It was the first time the three new builds shared one bus.
- **Measured** (same three boards and cable, 2026-12-31): a broadcast works for the baud-rate
  trial. One write of 3 (38400 baud) to register 33 at address 0, sent at 9600 baud, got no
  answer from any board. All three then stopped answering at 9600 and answered at 38400,
  each with the trial and the rate code at 3 and nothing refused. A broadcast of 0 to
  register 33 at 38400 returned all three to 9600, again with no answer and no error.
  **Read** (ArduinoModbus 1.0.1): a board takes a request to address 0 whatever its own ID
  and sends no reply. The control program must therefore never write a register from 0 to 19
  to address 0, because those mean different things on each type of board. **Not measured**:
  a broadcast during a move, a save after a broadcast, and more than three boards.
- **Measured** (same three boards and cable, 2026-12-31): all five baud rates work with three
  boards. The boards were moved by broadcast to each rate in turn and back to 9600 each
  time. At every rate 0 of 200 reads of four registers failed on each board, and 0 of 200
  failed when the three boards were read in turn. One read took 38.0 ms at 9600, 22.0 ms at
  19200 and at 38400, 20.3 to 21.5 ms at 57600 and 10.0 to 12.3 ms at 115200. No board
  counted a refusal or an error. **Inferred**: the 22 ms at 19200 and 38400 is the 16 ms
  latency timer of the adapter on the Mac, not the wire, so these times do not show what the
  rig would gain. **Not measured**: a cable longer than the bench's.
- **Measured** (same three boards, 2026-12-31, the time of one read of four registers from the
  first byte sent to the last byte received, median of 60 on each board, no failures). Through
  the Mac's own driver for the adapter: 35.5 ms at 9600, 19.5 ms at 38400 and 3.5 ms at
  115200. Through a direct connection to the adapter's chip (pyftdi over libusb) with its
  latency timer at 1 ms: 23.1 ms at 9600, 11.0 ms at 38400 and 11.0 ms at 115200. The bytes
  alone take 21.9, 5.5 and 1.8 ms. **Inferred**: a board answers within about 1 to 2 ms of
  the request's end (23.1 against 21.9 ms, and 3.5 against 1.8 ms). The Mac's driver adds
  about 14 ms at 9600 and 38400 and almost nothing at 115200, so it seems to lower the
  timer only at the highest rate. The 11 ms floor of the direct connection is in pyftdi or
  libusb, not in the boards, because the boards answered in 3.5 ms through the other path.
- **Measured** (same day): the chip takes a latency timer of 1 ms from the Mac, but a read
  through the Mac's serial port afterwards still took 22 ms at 38400, so the Mac's driver
  sets the timer again when the port is opened. **Not measured**: the rig's adapter with the
  timer at 1 ms (`set_low_latency_mode` under Linux).
- **Measured** (the three bench boards, 2026-12-31, each Nano on its own USB port): the builds
  with baud codes 6 (250000) and 7 (500000) were uploaded and verified, lights 15,932 bytes,
  pump 20,778 bytes and barrier 16,812 bytes. Each board kept its ID (21, 4 and 1) and its
  version number. On each, 0 of 200 reads of four registers failed at 250000 and at 500000
  over USB, at about 6 ms a read, and the light board refused code 8 with error 3.
- **Measured** (same day, the pump board alone in trials, through its XY-K485 converter and the
  adapter on the Mac): 0 of 200 reads failed at 115200 (12.0 ms a read), at 250000 (6.2 ms)
  and at 500000 (6.1 ms). The converter's automatic direction switching therefore passes
  500000 baud on the bench cable. **Not measured**: the signal's shape, a long cable, and
  these rates while a motor runs.
- **Measured** (the three bench boards on the shared cable, 2026-12-31, after the uploads): all
  seven baud rates work with three boards. The boards were moved by broadcast to each rate
  from 9600 to 500000 and back. At every rate 0 of 300 reads of four registers failed on
  each board, and 0 of 300 failed when the boards were read in turn, which is 1,200 reads a
  rate. No board counted a refusal or an error. Reads sent one straight after another took
  16.0 ms each at every rate from 19200 up, which is the period of the adapter's latency
  timer on the Mac and not a property of the rates. **Not measured**: more reads than
  these, a long cable, 21 boards, and a motor running.
- **Unknown**: the regulator's type (its marking is not readable), and whether every Nano
  on the maze is this version.
- **Barrier: VIN is fed 12 V from the motor supply** (Ryan, 2026-12-27). **Read** (photo): a
  thin red and black pair is clamped in the driver's supply terminals with the supply cable.
  This is within the 7 to 12 V recommended for VIN, at its upper end.
- **Barrier: one shared 5 V rail** (Ryan and photo, 2026-12-27). The red leads of the Nano's 5 V
  pin, the driver's VCC and the RS-485 converter are joined, and so are their grounds.
  **Inferred**: the Nano's regulator is the rail's only source, fed by the 12 V on VIN.
- **Inferred**: the 12 V lead and the 5 V lead are both red, have the same plug and are three
  positions apart on the Nano. Swapping them would put 12 V on the 5 V rail and could destroy the Nano,
  the converter and the driver's logic together.
- **Pump: VIN is fed 12 V** from a 12 V and ground rail (Ryan, 2026-12-27; his 2021 note on
  uploading to the pump says the same). **Read** (photo): the stepper driver sits on a perforated
  board with rails, and the RS-485 converter is beside the Nano.
- **Read** (photo of one pump's Nano, checked against the sketch's pins): red on D1 and white on
  D0, both to the RS-485 converter. Orange on D9 (step) and pale yellow on D8 (direction), both
  to the stepper driver. Dark red on A4 to the red light. Two bright yellow leads on A0 and A1
  to the buttons. Which button is on which pin is not visible.
- **Inferred** (same photo): the two black leads on A2 and A3 go to the limit sensors. The rail
  on the right of the driver board carries 5 V from the Nano's 5 V pin to the converter (yellow)
  and to the driver (green). The white leads of the buttons and the light return to ground there.
- **Unknown** (pump): the wiring diagram has not been found. The driver's pins are covered
  further down in this section.
- **Reported** (Ryan, 2026-12-31, from memory): the red light has no separate series resistor.
  He believes the part has its resistor built in.
- **Read** (a DigiKey order of the lab dated 2020-09-21, in the lab's Orders folder on Box,
  read 2026-12-31): 10 of manufacturer part 5102H1-5V, "LED RED 1/4" HOLE 5V PANEL MOUNT"
  (DigiKey L10021-ND), and 10 of MS-228-6-5-0500, "POWER REED SENSOR M8 THREAD" (DigiKey
  2010-1171-ND). An order of 2020-08-20 has 2 more of the reed sensor and 2 round magnets,
  0.600 in wide and 0.125 in high (DigiKey 469-1038-ND). **Inferred**: these are the pump's
  red light, because Ryan recalls buying the light from DigiKey and the description fits. A
  panel LED rated for 5 V has its resistor built in, which agrees with his report.
  **Reported** (Ryan, 2026-12-31): the reed sensors of that order are the pump's limit sensors.
- **Read** (two close photos of the driver board's capacitor, 2026-12-31): the can is printed
  100 uF and 50 V, with "Chongx", "VEHT" and "-40+105 C". It is an aluminium electrolytic
  capacitor. **Not read**: which lead is the negative one.
- **Read** (photo of a whole pump with its housing open, 2026-12-31): the motor is a
  STEPPERONLINE NEMA 17 with four leads (black, green, red, blue) to the driver board. The two
  buttons sit in the housing wall, each with two spade connectors. Two thin black leads come
  from the motor mount, where the motor-side sensor sits. The white bus cable enters at the
  converter's screw terminal. A second white cable beside the base has a clear part crimped
  into it. What that part is, and what the cable feeds, is **unknown**.
- The pump's schematic, drawn from these photos, is `hardware/syringe_pump/schematic.svg`. Its
  dashed lines and amber notes mark what is inferred or unknown.
- **Measured** (bench pump, 2026-12-31, the new pump sketch built from the working tree on
  commit f21b12c, version 1, board ID 4, over the Nano's own USB port with VIN, D0 and D1
  unplugged and the 12 V off, so the motor did not turn): this Nano's bootloader answers at
  115200 baud. Four deliveries were sent while the state was read continuously (43 to 76 reads
  each, none unanswered). Steps forward/back, speed, acceleration, then the time reported:
  544/320 at 1600 and 800, 2749 ms; 960/320 at 3200 and 3200, 1645 ms; 544/320 at 1250 and
  800, 2749 ms (neither 544-step row reaches its speed); 800/320 at 4000 and 3200, 1550 ms.
  Every delivery reported its exact step counts and went through states 1, 2, 0. The longest
  step interrupt (register 11) was 56 µs in every case, against a 250 µs step at 4000 steps/s.
  **Not measured**: the motor's motion.
- **Measured** (same pump and build, 2026-12-31, VIN, D0 and D1 back in place, 12 V on, a USB
  RS-485 adapter on the converter, no syringe): the board answers at 9600 baud. One delivery of
  544/320 at 1600 and 800 reported 2749 ms, 544 and 320 steps and a longest interrupt of 56 µs,
  with 58 state reads during it and none unanswered. Before it, the state read 3 (moved by a
  button) at times, and a delivery sent in that state was refused with error 6, as designed.
  Ryan was pressing a button then, and saw the motor move forward and then back in the
  delivery.
- **Measured** (same pump, build and wiring, 2026-12-31, through RS-485 with the motor powered,
  the state read continuously and no read unanswered):
  - Deliveries of 416/320 at 1250 and 800 (2541 ms), 960/320 at 3200 and 3200 (1644 ms) and
    800/320 at 4000 and 3200 (1549 ms) each reported their exact step counts. Longest step
    interrupt 56 µs.
  - Stop (register 8 written 1 during the advance of a 2000-step delivery at 800 and 800): the
    state went from 1 to 0 at once, with 326 forward steps made in one run and 1987 in another,
    no back steps, a reported time of 0 and the completed count unchanged. Register 8 read 0
    afterwards. Longest step interrupt 60 µs with the stop writes.
  - Maximum time (200 forward steps at 16 steps/s, which needs 12.5 s): the state went to 100
    with error 7 after 158 steps. The next delivery (100/100 at 800 and 800, 1253 ms) was
    accepted and the state returned to 0.
  - Motor-side sensor (the slide moved onto it with a button): a delivery of 100/100 was
    refused with error 4, the motor did not start and coil 0 (empty) read 0. The sketch then
    refused every delivery at that sensor. That rule was changed afterwards (see below).
  Ryan heard no stall or rattle at 3200 and 4000 steps/s. **Not measured**: whether the motor
  kept every step there (the board counts the pulses it sends, not the motor's motion), a stop
  during the retreat, the syringe-side sensor's refusal, the distance moved and the volume delivered.
- **Measured** (same pump, 2026-12-31, later builds of the working tree, over the Nano's own
  USB port with the motor unpowered):
  - Register 12 (longest delivery time): 100 after power-up. Values of 0 and 601 were refused
    with error 3. With 20 written, a slow delivery was stopped with the fault after 2.04 s.
  - At the motor-side sensor a move back (registers 13 to 16) was refused with error 4, and a
    delivery of 544/320 was accepted there (2750 ms), which the first build refused.
  - Saved board ID (`MazeBus.h`, registers 36 and 37): after the upload the board answered at
    ID 1 and not at 4. `bench.py setid --id 4` moved it to 4 in the same session. After a
    reset, and after a second upload of the same build, it answered at 4 and not at 1, with
    no error.
  - Registers 17 and 18 (retreat speed and turn pause): 15 and 251 were refused with error 3.
    A delivery of 2000/2000 at 2000 steps/s and 4000 steps/s2 reported 2954 ms with both at 0,
    and 5766 ms with a retreat speed of 500 and a pause of 200 ms. Step counts exact, longest
    step interrupt 56 us.
- **Measured** (same pump, 2026-12-31, the build with registers 17 and 18, through RS-485 with
  the 12 V on, slide at the motor-side sensor at the start): a delivery of 544/320, an advance
  of 3000 steps and a slow advance of 800 steps (400 steps/s) were accepted with exact step
  counts. Ryan saw the 800 steps move the slide forward, toward the syringe. After these 4,024
  net steps forward the red light was still on and a move back was still refused with error 4,
  so the slide was still inside the motor-side sensor's zone. At 544 steps for 100 ul these
  steps are about 0.7 ml of travel. **Not measured**: the zone's length.
- **Measured** (same pump, 2026-12-31, the build with the position count, the inputs and the
  travel in registers 14 to 16 and 19, 20,820 bytes, over USB with the motor unpowered, slide at
  the motor-side sensor): the board kept ID 4 through the upload. Register 19 read 1, the
  position 0 and the travel 0 (never measured). A delivery of 100/101 was refused with error 3.
  A delivery of 544/320 was accepted and the position became 224. A move back of 500 (speed in
  registers 2 to 4, steps in register 13) was refused with error 4, and registers 2 to 4 and 13
  read 0 afterwards.
- **Measured** (same pump and build, 2026-12-31, through RS-485 with the 12 V on):
  - The motor-side reed sensor switches on and off at different places. Moving forward from
    the place where it switched on, the board read it as active for 5,000 to 5,250 steps (two
    runs, in stages of 250 steps). Moving back, it switched on again within about 90 steps of
    the same place (two moves back of 20,000 steps at 1600 steps/s stopped after 5,163 and
    4,978 steps). So a delivery that is to leave the sensor's zone after a homing needs about
    5,500 steps forward. At 544 steps for 100 ul that is about 1 ml of travel.
  - A move back that reaches the sensor stops there and sets the position to 0 (three times).
    A move back of 300 and four of 2000 steps that did not reach it ran in full. Ryan saw the
    slide stop at the sensor with no crash.
  - Baud rates (`bench.py rates`, 200 reads each): none failed at 9600, 19,200, 38,400, 57,600
    and 115,200 baud, at 38.0, 22.1, 22.0, 19.9 and 6.3 ms a read. The board went back to 9600.
  - The bus while the motor runs, at 9600 baud: reads of four registers took a median of
    48.1 ms and at most 50.4 ms over 5 s at rest (105 reads), and a median of 48.1 ms and at
    most 50.6 ms during a delivery of 4000/4000 at 3200 steps/s (55 reads). None was
    unanswered, the step counts were exact and the longest step interrupt was 60 us.
  - Travel between the sensors: after a homing, Ryan held the forward button until the slide
    stopped at the syringe-side sensor. The position then read 84,776 steps and register 16
    read 5298 (units of 16 steps), saved by the board. At 544 steps for 100 ul that is about
    15.6 ml. Register 19 read 2 and coil 0 read 1 there, and a delivery was refused with
    error 5. From that end, with 300 in register 12, two moves back of 50,000 steps at 3200
    steps/s homed the slide: the second stopped at the motor-side sensor after 34,883 steps,
    84,883 in all, 107 more than the travel forward (0.13 %). The homing took about 33 s.
  - Registers 17 and 18 with the motor turning: a delivery of 2000/2000 at 2000 steps/s and
    4000 steps/s2 reported 2954 ms with both at 0, 5765 ms with a retreat speed of 500 and a
    pause of 200 ms, and 2954 ms again with both back at 0. Step counts exact each time.
  - A stop during the retreat: register 8 written 0.5 s into the retreat of a 3000/3000
    delivery ended it after 264 steps back. The board went to idle and the position read 2736.
  - The bus during a move at 115,200 baud (a baud trial): reads of four registers took a
    median of 16.2 ms and at most 32.2 ms over 3 s at rest (163 reads), and a median of
    16.0 ms and at most 32.0 ms during a delivery of 4000/4000 at 3200 steps/s (137 reads).
    None was unanswered, the step counts were exact, and the longest step interrupt was 60 us.
    The 16 ms steps are probably the USB adapter's own timer, since `bench.py rates` measured
    6.3 ms a read at this rate.
  **Not measured**: the spread of the travel over several runs, the steps for one mm of
  travel, and the volume delivered.
- **Read** (three photos of the bench pump's driver board, 2026-12-31): the motor is a
  STEPPERONLINE 17HS15-1504S-X1 with four leads (black, green, red, blue) to a four-pin
  housing on the driver board. The driver is a small black carrier with a square chip and a
  trimmer, on header pins in a quarter-size solderable breadboard (rows A to J, columns 1 to
  15, a + and a - rail on each long side). An electrolytic capacitor stands on the board
  beside the driver. An orange and a yellow lead come from the Nano's side to the driver's
  edge. Several white, black, green and red jumper loops join driver pins to the rails or to
  each other. A 12 V barrel plug and a thin black two-wire cable lie beside the motor block.
- **Read** (Ryan's photos of a spare carrier, both sides, 2026-12-31): the driver carrier is
  Pololu's compact TB67S249FTG carrier (board marking md34a, 16 pins). One side reads VMOT,
  GND, B+, B-, A-, A+, FLT, GND, and the other EN, DM0, DM1, DM2, RST, AGC, STEP, DIR.
- **Read** (Pololu's page for item 3096, 2026-12-31): the carrier makes its own logic supply
  and takes 10 to 47 V on VMOT. EN is pulled low (enabled) and RST high, each by 100 kOhm, so
  neither needs a lead. DM0 to DM2 are pulled low, which is standby, so at least one must be
  tied high. All three high is 1/32 step. AGC high lets the chip lower the motor current to
  60 % of the limit at light load. The limit is VREF times 1.25, set by the trimmer. FLT is an
  error output.
- **Read** (the three wiring photos, enlarged, with the carrier's orientation taken from its
  trimmer and its large capacitor): the motor's black, green, blue and red leads sit on A+,
  A-, B- and B+, a red and a black lead on VMOT and GND, and the yellow and orange leads from
  the Nano on DIR and STEP. No lead was seen on FLT.
- **Inferred** (same photos): a green jumper on AGC, and three white jumpers on three pins
  next to each other at the EN end, most likely DM0, DM1 and DM2, all to the 5 V rail. That
  would be 1/32 step, 6400 steps for one turn of the motor. The old sketch's fast button speed
  of 20,000 steps/s with no ramp fits 1/32 step and would stall the motor at a coarser one.
  **Not read**: whether the three white jumpers sit on DM2 to DM0 or one pin over, which rail
  each jumper ends on, a lead on RST or EN, and the trimmer's setting.
- **Reported** (Ryan, 2026-12-31): DM0, DM1, DM2 and AGC each have a jumper straight to the
  5 V rail of the driver board. That settles the pins and the rail of the jumpers above.
  EN and RST have no lead, so the carrier's own resistors hold the driver enabled and out of
  reset. **Unknown**: the current that the trimmer is set to.
- **Measured** (bench pump, 2026-12-31): an advance of 6400 steps at 1000 steps/s turned the
  motor once (Ryan watched it, on the second of two such advances). The driver is therefore
  at 1/32 step, with DM0, DM1 and DM2 all high. The travel between the sensors, 84,776 steps,
  is 13.25 turns of the motor, and the 544 steps of the usual delivery are 0.085 of a turn.
  **Not measured**: the lead of the screw, and so the steps for one mm of travel.
- **Lights**: the 12 V supply of the lights also feeds the Nano's VIN, and the RS-485 converter
  takes its power from the Nano's 5 V pin (Ryan, 2026-12-30). The supply's make and rating are
  **unknown**.
- **Read** (photo of the light board, 2026-12-30): the Nano sits in a grey holder on a wooden
  base with two different switch modules. One is a red single-transistor module with a
  three-pin header marked SIG, VCC and GND, a transistor in a tall package with a metal tab,
  and two blue two-way screw terminals. The other is a blue module with small surface-mounted
  transistors and two blue two-way screw terminals. Red and black supply leads reach both
  modules, some through blue splice connectors.
- **Inferred** (same photo, from the look of the parts): the red module is the common IRF520
  switch module and the blue one the common two-transistor PWM switch module. The part
  markings are not readable in the photo.
- **Read** (old lights sketch): the room light is on D3 and the infrared light on D9.
- **Inferred** (same photo, enlarged): a yellow and a lavender lead sit at one end of the Nano's
  digital pin row, which Ryan gives as the converter's leads on TX1 and RX0. Counted from that
  end, the blue module's blue signal lead is about four pins from the USB end, which is D9. The
  count is uncertain by one pin, but D9 is the only pin near there that the old sketch drives.
  Ryan confirmed D9 on 2026-12-30. By the old sketch the blue module therefore switches the
  infrared light. Ryan also confirmed that day that the room light's signal is on D3, which
  leaves the red module for the room light. Which light each module's output terminals lead
  to has not been traced on the board.
- **Read** (Ryan's photo of a red module off the board, 2026-12-31): one transistor in a
  TO-220 package, bolted to a black heat sink, on a red board with a blue screw terminal and a
  three-pin angled header. The first line of its marking reads `IRF520`. The second line is
  not legible. **Not confirmed**: that the module on the maze's light board is the same type
  as this one. **Inferred** (from memory of the IRF520's data sheet, not read this session):
  its on-resistance is given for 10 V at the gate, so a 5 V signal from the Nano switches it
  on only partly. Its heat then comes mostly from the current it carries, at any PWM
  frequency. No frequency rating of the module was found. **Not measured**: the room light's
  current, and the module's temperature.
- **Read** (photo of a spare blue module, 2026-12-30): two transistors marked `D4184` with the
  Alpha and Omega Semiconductor logo, labelled Q1 and Q2, with resistors R1 to R3, an indicator
  LED and a row of unpopulated pads J1 for the signal input. Ryan read `XY-MOS` on the back of
  the board. **Inferred**: the part is the AOD4184, a transistor made to switch on fully from
  a 5 V signal, and the two are wired in parallel as on other XY-MOS boards.
- **Read** (photo of the back of the same spare, 2026-12-30): the board is marked `XY-MOS`.
  The screw terminals are `VIN+` and `VIN-` on one block and `OUT+` and `OUT-` on the other.
  The pads of J1 are marked `GND` (the half with the square pad) and `TRIG/PWM`. Each half has
  two header-pitch pads and one larger hole, all three joined. Seen from the component side
  with the screw terminals at the top, J1 reads from left to right: TRIG/PWM, TRIG/PWM, GND,
  GND. The resistors are marked 223, 510 and 103.
- **Inferred** (same photos): `VIN+` and `OUT+` are joined by one copper area, so the
  transistors switch the negative side of the load (`OUT-`).
- **Unknown**: the part marking of the red module on the light board itself (the one read on
  2026-12-31 was off the board), and where the RS-485 converter
  sits (it is not visible in the photo).
- **Unknown**: the voltage on any board's VIN or 5 V pin. Not measured.
- **Read** (LAFVIN's store page and its tutorial downloads, 2026-12-27): the maker gives the
  same processor and USB chip, and an external supply of 5 to 12 V. It lists no schematic,
  data sheet or download for the Nano.

### 3.3 Barrier motor driver and actuator

- **Read** (module guide): BTS7960 module, motor supply 6 to 27 V, PWM up to 25 kHz. `R_IS`
  and `L_IS` are its current outputs. **Inferred** (photos): neither is connected.
- **Read** (Infineon BTS 7960 data sheet, rev. 1.1): the current output is the load current
  divided by 8500, with a range of 3000 to 14000 at 5 A. It works only while the high-side
  switch is on. In a fault it gives 4 to 7 mA whatever the load.
- **Unknown**: the value of the module's sense resistors.
- **Read** (PA-15 data sheet): limit switches inside the actuator, not adjustable, with no
  feedback signal. No-load and full-load current are 2.0 and 9.0 A at 12 V, 1.0 and 4.5 A at
  24 V. Duty cycle 20 % (4 minutes on, 16 off).
- **Read** (PA-15 data sheet, 2026-12-30): three versions, by rated load. Speed is in inches per
  second. The current figures above are the same for all three.

  | Rated load (lb) | Speed, no load | Speed, full load |
  |---|---|---|
  | 11 | 9.05 | 4.70 |
  | 22 | 5.50 | 4.00 |
  | 33 | 3.20 | 2.00 |

  Brushed DC motor, ACME screw, noise below 45 dB, IP54, -25 to 65 °C. Case outside diameter
  2.16 in. Hole-to-hole length retracted is the stroke plus 8.93 in. The connector is a 2-pin
  Molex Mini-Fit Jr receptacle 39-01-2025 (pin 1 M-, pin 2 M+).
- **Read** (data sheet, exploded diagram and parts list, pages 7 and 8): the motor is built into
  the tube: an enclosure with the stator, a rotor, two brushes on a brush-holder PCB, a bearing
  at each end, and a motor support ring that holds it in the case. The parts list has no gears.
  The rotor shaft joins the threaded shaft through one drive pin. Two limit switches and two
  diodes sit on a limit switch base between the motor and the shaft base.
- **Read** (Progressive Automations product page, 2026-12-30): the standard PA-15 has a 1:1 gear
  ratio and a 12 VDC motor. 24, 36 and 48 VDC are custom orders.
- **Read** (Progressive Automations repair guide of 2022-02-10, archived copy, 2026-12-30): the
  motor is a unit that can be replaced. To take it out: unscrew the wire relief (14 mm wrench)
  and the end cap (20 mm), loosen two Allen screws and unscrew the motor retaining ring, remove
  three Phillips screws and the shaft seal at the rod end, and push the mechanism out of the
  tube. Unscrew the stroke rod, unsolder the two wires at the limit switch block, remove its two
  screws and two spacers, and punch out the pin that joins the lead screw to the motor shaft.
  The motor's wires pass through the limit switch block, so the switches are in the motor
  circuit. Positive on the actuator's red lead extends the rod. Opening the actuator voids the
  warranty.
- **Read** (Ryan's draft forum post of 2020-07-27, in his Barrier Maze folder under
  `Forum Posts`): the plan was 16 PA-15-11 actuators, the 11 lb version, on Mean Well LRS-350-12
  supplies. **Unknown**: whether the actuators bought are that version, and their stroke. No
  invoice for them is in that folder. The label on an actuator would settle both.
- **Inferred**: with no gearing, the three versions differ in the screw or in the motor winding.
- **Unknown**: the motor's part number, diameter, length, speed, shaft diameter and pin size.
  None is published. No electrical schematic is published either.
- Sources: the data sheet at
  `https://cdn.shopify.com/s/files/1/0061/7735/7891/files/PA-15_Data_Sheet.pdf`. The repair
  guide is gone from the maker's site. The copy is at
  `https://web.archive.org/web/20241106235217/https://www.progressiveautomations.com/blogs/how-to/how-to-repair-your-pa-15-high-speed-linear-actuator`.
- The motor supply is 12 V (Ryan, 2026-12-27).
- **Read** (label of the bench actuator, photo of 2026-12-31): Progressive Automations
  PA-15-12-11, 12 VDC, stroke 12 in, force 11 lb, batch 2206. This is the version of the 2020
  plan. **Unknown**: whether the 16 on the maze are the same.
- **Read** (photos of the bench board, 2026-12-31, a board marked "12V Actuator Tester"): the
  driver module is marked HW-039 and IBT_2, with two BTS7960 chips on a heat sink. Its logic
  header is printed VCC, GND, R_IS, L_IS, R_EN, L_EN, RPWM, LPWM. A two-lead plug (red, black)
  and a four-lead group (blue, red, green, black) are on it. **Inferred**: these are VCC and GND
  and the four control inputs, so R_IS and L_IS are free. Which colour is on which pin cannot
  be read.
- **Read** (same photos): the supply cable (white and black cores) and a thin red and black
  pair share the driver's supply terminals. The actuator's leads were not connected. The
  converter is marked XY-485 and takes two white bus cables in its A+ and B- terminals.
- **Read** (photos of a loose module of the same type, both sides, 2026-12-31): the underside
  is printed M-, M+, B+, B- at the four screw terminals. Seen from above with the capacitor at
  the left, the order is B-, B+, M+, M-. The header's print puts 1 and 2 at RPWM and LPWM and 7
  and 8 at VCC and GND, so the pins are 1 RPWM, 2 LPWM, 3 R_EN, 4 L_EN, 5 R_IS, 6 L_IS, 7 VCC,
  8 GND. A 20-pin chip (U5) sits between the header and the two BTS7960 (U2, U3), with a row of
  small resistors (R2 to R9) whose markings cannot be read in the photo.
- **Measured** (the bench barrier board, "12V Actuator Tester", 2026-12-31, over its own USB
  port): its bootloader answers at 115200 baud, so it is the new one. The firmware it held was
  read back first and kept as `Arduino/legacy/hex/barrier_tester_before_2026-12-31.hex`. The
  barrier build, version 1 without current sensing (16,804 bytes), was uploaded with avrdude
  and verified. The board answered at ID 1 as board type 1, version 1, at 9600 baud.
- **Measured** (same board and set-up, `bench.py barrier`, nothing sent to the motor driver): a
  simulated raise of 1000 ms was taken with state 6, a command during it was refused with
  error 1, and it ended after 1000 ms by the board's own count (939 ms from the computer's
  first poll). It counted as completed. Command 4 was refused with error 2, a raise with a max
  PWM of 256 with error 3, and stop was accepted at rest. The cycle count read 65, so the
  count the old sketch kept in EEPROM cells 0 to 3 outlived the upload. It was not read before
  the upload. **Not measured**: any stroke with the motor, the signals on D7 to D10, and the
  board through RS-485.
- **Measured** (same board, 2026-12-31, through the RS-485 adapter on the Mac, with the 12 V
  supply on and the PA-15-12-11 plugged in): the board answered at ID 1. One raise with a max
  PWM of 255, 300 ms of middle time, 1 ms steps and 300 ms of end time was taken and ended
  after 755 ms by the board's count, the time asked (736 ms from the computer's first poll).
  The board answered every poll during the stroke, about 20 ms apart. It counted the stroke as
  completed, with no error, and its restart count did not change. What the rod did is Ryan's
  to report.
- **Measured** (same board, 2026-12-31): a raise and a lowering of 5 s each at a max PWM of
  255 ran their full time by the board's count, with no error and no restart, and the
  lowering raised the cycle count from 65 to 66. The rod did not move, and Ryan read 0 V
  across M+ and M- during the raise. On the Nano the leads are black on D10, green on D9, red
  on D8 and blue on D7 (Ryan). At the driver header he first read red on pin 1, blue on pin 2,
  black on pin 3 and green on pin 4. **Inferred**: with both readings the PWM pair and the
  enable pair were swapped at the driver, so D8 and D7 held RPWM and LPWM high together and
  both motor terminals sat at the same voltage, which gives 0 V across the motor. The wiring
  that fits the sketch is black on pin 1 (RPWM), green on pin 2 (LPWM), red on pin 3 (R_EN)
  and blue on pin 4 (L_EN). To be confirmed by a stroke.
- **Measured** (same board, 2026-12-31, after the driver end was plugged black, green, red,
  blue on pins 1 to 4 and the supply switched on again): a raise of 755 ms ran and Ryan saw
  the rod move. A raise of 2955 ms ran its full time by the board's count.
- **Measured, not explained** (same power-up, first read at 39 s of uptime, before any stroke
  and with no traffic sent from the Mac since the power-up): registers that should read 0 or
  their start values held other numbers. Refused (22) was 65,535, the stream time-out (31)
  was 181, the baud code (35) was 48,498, registers 10 to 12 were 1798, 1285 and 1285,
  registers 16 to 18 were 3, 768 and 259, and the cycle count (5) was 0 where it was 66
  before the power-down. The board still answered at ID 1 at 9600 baud, and the restart count
  had gone from 4 to 5. Written back to 0, registers 10 to 18 stayed at 0 through 50 reads,
  writes of several registers, four simulated strokes and the long raise. **Unknown**: the
  cause, and whether EEPROM cells 0 to 3 changed. To be tested by switching the supply off
  and on and reading all registers at once.
- **Measured** (same board, 2026-12-31, later in that power-up): a raise of 2955 ms and a
  lowering of 815 ms ran their full time by the board's count and the rod did not move
  (Ryan). **Unknown**: why. The lowering took the cycle count to 67, so the EEPROM had kept 66
  and only register 5 had been wrong.
- **Measured** (same board, 2026-12-31, after the same build was uploaded again over USB and
  the supply switched on again): at 26 s of uptime every register read as designed, with the
  cycle count at 67. A lowering of 2985 ms and two raises of 755 ms each ran their time with
  no error, and Ryan saw the rod go down and then up twice. A second lowering of 2985 ms ran
  as well. So a raise extends the rod on this bench and a lowering retracts it, and the
  wiring black, green, red, blue on driver pins 1 to 4 is right. The registers were clean
  after the strokes. The bad values and the standstill have not been reproduced.
- **Measured** (same board through RS-485, 2026-12-31, `bench.py`): the no-motion tests all
  passed. `barrier`: every check yes, simulated stroke 1000 ms of 1000. `rates`: 0 of 200
  exchanges failed at 9600, 19200, 38400, 57600 and 115200 baud (38.0, 22.0, 22.0, 19.6 and
  6.5 ms each). `trial` at 57600 without saving: the board returned to 9600 by itself with
  last error 10. `cut`: every request answered from 6 ms after a cut frame.
- **Measured** (same board, 2026-12-31, strokes with the motor and a ramp step of 3 ms, four
  registers read as fast as the bus allows during each stroke): at each of the five baud
  rates one lowering (1155 ms) and one raise (1065 ms) ran to the millisecond by the board's
  count, with 0 failed exchanges of 23 to 51 per stroke. A raise sent during a lowering was
  refused as busy and the lowering went on. A stop during a lowering ended it at 409 ms of
  1355, and that lowering was not counted (cycle count 75 after six completed lowerings from
  69). No restart (count 9 throughout) and the registers were clean afterwards. Not observed
  from here: the rod's motion during these strokes.
- **Measured** (2027-01-01, bench board over USB, motor supply off): version 2 of the barrier
  sketch (current sensing built in, off by default) uploaded and verified, 18,240 bytes. The
  board reports version 2 at ID 1 and 9600 baud. The `barrier` test of `bench.py` passed: a
  simulated stroke of 1000 ms lasted 1000 ms by the board, a command during it was refused
  with error 1, command 4 with error 2, a max PWM of 256 with error 3. Cycle count 77.
  Sensing values as started: sensing 0, end level 0, jam level 0, hold 20 ms, blank 150 ms.
- **Measured** (same session): with the sensing module on a breadboard (2 kΩ from each sense
  pin to ground, 100 nF across it, 2 kΩ in series to A0 and A1), registers 8 and 9 read 0
  counts at rest in four readings. Ryan measured the four resistors in place with a meter
  before plugging in (1.987 kΩ on the first, the others about 2 kΩ). Wire colours: A0 blue,
  driver pin 5 orange, ground black, driver pin 6 green, A1 white. **Not tested**: any
  reading with the motor running, so a reading of 0 does not yet show that the sampling works.
- **Measured** (2027-01-01, version 2 over RS-485 at 9600 baud, sensing off): the `trace`
  test of `bench.py` polled registers 8 to 20 at 16 samples a second. A raise of 1065 ms and
  a lowering of 1155 ms (max PWM 255, ramp step 3 ms) both completed by their time, and
  registers 8, 9 and the peak (15) read 0 counts throughout. **Open**: whether the rod moved
  in these two strokes, and so whether the 0 is a fault in the sampling, in the module's
  wiring, or a motor that drew no current.
- **Measured** (2027-01-01, same setup, after Ryan found the rod had not moved in the two
  strokes above and checked the 12 V supply; the board's completed count had returned to 0,
  so it had restarted in between): the first current readings with the motor running, sensing
  off, 16 samples a second. Ryan confirmed the raise moved the rod.
  - Raise, 5000 ms at max PWM 255: L_IS (A1) 147 counts in the first sample, then 99 to 102
    for about 1.35 s, then 77 without change to the end of the stroke. R_IS (A0) 62 to 64
    throughout. Peak register 153. Both read 0 from the first sample after the stroke.
  - Lowering, 3355 ms (ramp step 3 ms): R_IS 143 in the first sample, then 87 to 91 for
    about 1.35 s, then 65. L_IS 74 to 76 throughout. Peak 143. Both 0 after the stroke.
  - So with the driver enabled and the motor stopped by its limit switch, the two lines rest
    at 62 to 77 counts (0.30 to 0.38 V), not at 0, and the running motor adds about 24 counts
    on the line of the driven side. The readings held steady through the lowering's ramp
    (PWM below 255), so the reading in step with the PWM gave no chopped values.
  - **Inferred**: the step at 1.35 s is the actuator's limit switch. **Not measured**: the
    current in amperes, a stalled rod, and why the first two strokes did not move the rod.
- **Measured** (2027-01-01): the restart count was 24 at the two strokes that moved nothing
  and 26 after the two that worked, so the Nano lost power twice in between, while Ryan
  checked the supply and the plugs. The firmware and the commands were the same in all four.
  **Inferred**: in the strokes that moved nothing both sense lines read 0, and in the working
  strokes they rest at 62 to 77 counts whenever the driver is on, so in the failed strokes the
  driver was not powered or not enabled (12 V at B+, 5 V at header pin 7, or the enable
  leads), and the fault was not on the motor side. Which of these it was is not known. This
  is the second time strokes ran to their end with no motion and worked again after a power
  interruption (see the power-up of 2026-12-31 above).
- **Measured** (2027-01-01, bench actuator with no load, 12 V, max PWM 255 with no ramp
  before the stop, polled in a baud trial at 115200, 34 samples a second): the travel time
  from one limit switch to the other, read from the fall of the driven side's current.
  Raise: the motor stopped between 1345 and 1377 ms after the command (running 101 counts,
  resting 77). Lowering: between 1425 and 1457 ms (running 88, resting 64). The smoothing in
  the sketch delays the fall by up to about 16 ms. One stroke each, so the spread between
  strokes is not known. The board returned to 9600 baud after each trial.
- **Measured** (2027-01-01, same setup, 32 to 36 samples a second, end time 600 ms): three
  raises with different ramps, each followed by the same lowering (1050 ms at full power,
  ramp step 3 ms, 555 ms of ramp down to PWM 70).
  - Raise, 975 ms full power, step 3 ms (ramp 465 ms, ends at 1440 ms): motor stopped between
    1584 and 1617 ms. Raise, 1083 ms, step 2 ms (ramp 310 ms, ends at 1393 ms): between 1475
    and 1505 ms. Raise, 1190 ms, step 1 ms (ramp 155 ms, ends at 1345 ms): between 1522 and
    1553 ms. All three reached the limit switch in the end time, at the floor PWM of 100.
  - The three lowerings, with the same command, stopped between 1537 and 1566 ms, 1506 and
    1538 ms, and 1600 and 1632 ms (PWM asked at that moment about 88, 98 and 70). So the stop
    time of the same stroke varied by about 90 ms.
  - During the ramp the driven side's reading rises and does not fall: on the raises from
    about 100 counts to a highest polled value of 138 to 158 just before the stop, on the
    lowerings from about 88 to about 100. The peak register read 151 to 167. **Inferred**,
    not tested: the reading is taken in the on-pulse, and the current in the on-pulse grows
    as the motor slows. A jam level would have to lie above these values or not be checked
    in the ramp.
  - The running level was about 100 counts (raise) and 88 (lowering) in the first two pairs
    and 110 and 101 in the third pair, so it also varies between strokes.
  - **Not measured**: whether the rod arrives more gently with one ramp than another. The
    limit switch cuts the motor, so the current does not show how hard the rod arrives.
- **Measured** (2027-01-01, bench board over USB, motor supply off): version 3 of the barrier
  sketch (the end of travel by a fall of the current, the ramp as a time) uploaded and
  verified, 18,568 bytes. The board reports version 3. The `barrier` test of `bench.py`
  passed (a simulated stroke of 1000 ms lasted 1000 ms by the board, the three refusals as
  before). A raise with a ramp of 19 ms was refused with error 3. Both sense lines read 0,
  and the sensing values started as sensing 0, fall 0, jam level 0, hold 20 ms, blank 150 ms.
  Cycle count 83. **Not tested**: any stroke with the motor, and the sensing switched on.
- **Measured** (2027-01-01, bench board over USB, motor supply off): version 4 (register 17,
  the barrier's place) uploaded and verified, 18,650 bytes. The board reports version 4, the
  `barrier` test passed, and registers 15 to 17 read 0 after the restart. **Not tested**: any
  stroke with the motor.
- **Measured** (2027-01-01, bench board, version 4, no barrier on the rod): 20 round trips
  with the sensing on (fall 15 counts, hold 20 ms), each stroke with a ramp of 250 ms and an
  end time of 600 ms, a raise with a middle of 1100 ms and a lowering with 1150 ms, 14 s of
  rest after every stroke, polled at 115200 baud. All 40 strokes ended by the fall of the
  current, none by its time, none refused, no fault. Register 17 read 1 after a raise and 2
  after a lowering. Times by the board (register 7):
  - Raise: 1467 to 1524 ms, mean 1486, standard deviation 16. The time went down over the
    run, from a mean of 1510 ms in the first five to 1470 ms in the last five.
  - Lowering: 1483 to 1688 ms, mean 1594, standard deviation 52. Strokes 1 to 8 went down
    from 1688 to 1624 ms. Stroke 9 lasted 1483 ms, 141 ms less than stroke 8, and strokes 10
    to 20 rose from 1528 to about 1570 ms.
  - Peak 160 to 166 counts on a raise and 152 to 155 on a lowering.
  **Not known**: why lowering 9 was short. The Mac's samples are about 30 ms apart and do
  not show whether the rod had reached its limit switch or the check ended the stroke on a
  dip just before it. The raise after it lasted as long as the one before it. The traces are
  `Arduino/bench/traces/20270101_1942*` to `20270101_1953*`.
- **Measured** (2027-01-01, bench board, version 4, no barrier on the rod): the `calibrate`
  command of `bench.py`, four runs. Each run measures one raise and one lowering at full
  power, stops the stroke when the current has fallen, and takes about 19 s with one
  checking round trip.
  - Travel at full power: raise 1328, 1338, 1361 and 1330 ms. Lowering 1408, 1409, 1392 and
    1393 ms. Running and resting levels: 99 and 77 counts on a raise, 85 to 87 and 65 to 67
    on a lowering. The fall value came out as 13 counts (0.6 of the smaller drop).
  - Where the rod reached its limit switch with the calibrated values, in ms into the end
    time: raise 302 (middle 1030), 356 (1010), 205 and 201 (1060), 271 (1030). Lowering 246
    (middle 1140), 488 (1080), 396 and 370 (1100), 419 (1100). All ten checking strokes
    ended by the fall of the current.
  - From these: a ms of the 250 ms ramp moves the rod about 0.85 as far as a ms at full
    power, and a ms of the end time about 0.3 as far on a raise and about 0.23 on a
    lowering. These shares are in `bench.py`. They are from this one actuator with no load.
  - The command aims for 150 ms into the end time with a motor 3 % faster than at the
    measurement, so a cold motor arrives later, as seen. The lowering arrived about 100 ms
    later than the shares predict. The end time of 800 ms was never reached.
- **Decided** (Ryan, 2027-01-01): no calibration stroke may reach an end at full power,
  because that can jam a barrier. The `calibrate` command above was rewritten the same day.
  The four runs above stand as measurements of the travel at full power.
- **Measured** (2027-01-01, bench board, version 4, no barrier on the rod): the rewritten
  `calibrate` command, one run from a middle time of 300 ms with a ramp of 250 ms, the
  sensing on and a fall value of 13 counts. All six strokes ended by the fall of the current.
  - First round trip (end time 7000 ms, the rod crawls at the lowest power): the raise
    lasted 2895 ms and the lowering 4116 ms.
  - Second round trip: raise with a middle of 920 ms, 1796 ms, the end reached 626 ms into
    the end time. Lowering with 1050 ms, 1910 ms, 610 ms into the end time.
  - Third round trip: raise with 1020 ms, 1608 ms, 338 ms into the end time. Lowering with
    1110 ms, 1713 ms, 353 ms into the end time.
  - Travel worked out from the third round trip: 1334 ms (raise) and 1404 ms (lowering) as
    at full power, which agrees with the full-power measurements above (1328 to 1361 and
    1392 to 1409 ms). Values given: middle 1040 and 1110 ms.
  - The first, slow round trip gave middle times about 100 and 60 ms too short, so the
    travel shares are less exact over a long crawl. Two more round trips brought them in.
- **Measured** (2027-01-01, same board): the command changed so that it tries each
  adjustment and ends when a round trip needed none (Ryan, 2027-01-01). One run from a
  middle time of 300 ms ended after three round trips. The third ran with a middle of 1020 ms
  (raise) and 1110 ms (lowering), reached the end 323 ms into the end time in both
  directions, and needed no adjustment. The run repeated the run above to within 15 ms on
  the first four strokes.
- **Decided** (Ryan, 2027-01-01): the calibration aims for the rod to reach its end 200 ms
  after the ramp with the motor as it is (cold at start-up), with no allowance for warm-up.
  A target of 300 ms was turned down as too long. The target is to be looked at again after
  a full run on the maze. A round trip counts as settled within 20 ms of middle time.
- **Measured** (2027-01-01, same board, each run from a middle time of 1000 ms, settled in
  the second round trip):
  - Target 150 ms: middle 1080 ms (raise) and 1150 ms (lowering). The end was reached 156
    and 173 ms into the end time, and the strokes lasted 1486 and 1573 ms.
  - Target 200 ms: middle 1050 and 1130 ms. The end was reached 223 and 229 ms into the end
    time, and the strokes lasted 1523 and 1609 ms.
  - With the middle time of 1000 ms the raise reached the end after 401 and 376 ms of end
    time and the lowering after 793 and 774 ms, close to the 800 ms time-out of the later
    round trips. A first middle time far too short needs the long end time of the first
    round trip, which the command gives it.
- **Note** (Ryan, 2027-01-01): the bench actuator carried no barrier in any of the current
  measurements above, so the travel times, the running values and the falls have to be
  measured again on the rig with the barriers mounted. The steps are in `Arduino/README.md`,
  "How a barrier's stroke is set and calibrated".
- **Read** (close-up of that module's resistor row, 2026-12-31): of the eight resistors, seven
  read 103 (10 kohm), four of them mounted upside down. The fifth from the R2/R3 end reads
  differently, perhaps 102 or 202, and is not certain. **Inferred**: the two IS resistors are a
  pair, so both are probably 10 kohm, not the 1 kohm expected below. To be measured from pin 5
  and pin 6 to pin 8.
- **Read** (close-up of the bench board's module, 2026-12-31): this board numbers its
  resistors R1 to R8, where the loose module has R2 to R9, so the two are different versions.
  Its markings, from the R1 end, are 103, 103, 303, 303, 103, 103, 303, 303: four of 10 kohm
  and four of 30 kohm. **Unknown**: which serve the IS pins. Either way the resistor from an
  IS pin to GND is 10 kohm or more, not the 1 kohm first expected. To be measured from pin 5
  and pin 6 to pin 8.
- **Inferred**: with 10 kohm the signal is 1.18 V for each ampere and passes 5 V at about 4 A.
  With 30 kohm it passes 5 V at about 1.4 A. Both are below the actuator's loaded current.
- **Proposed** (2026-12-31, not wired, `hardware/barrier/schematic.svg`): 2.2 kohm from each
  IS pin to GND, beside the module's own resistor, which gives 1.8 or 2.05 kohm in all and
  0.21 to 0.24 V for each ampere. Then R_IS through 10 kohm to A0 and L_IS through 10 kohm to
  A1, with 100 nF from each analog pin to the Nano's GND. In a fault the chip gives 4 to 7 mA,
  which reads as full scale. The added resistor makes the scale depend little on the module's
  version. The scale still needs a calibration, because the chip's ratio is 3000 to 14000.

## 4. Cue displays

### 4.1 How fast the display Pis take a command

Measured 2026-12-29 from the control computer with the control program closed: the display
script started on both Pis as the program starts it, then 20 commands at each spacing (the
cue at north and blank, in turn), each timed from sending to the answer of both Pis.

| Pause after the answer, before the next command | Answer from both Pis, median | Range |
|---|---|---|
| 1000 ms | 4.6 ms | 3.5 to 4.9 ms |
| 250 ms | 4.7 ms | 3.6 to 5.0 ms |
| 100 ms | 100 ms | up to 101 ms |
| 50 ms | 150 ms | up to 151 ms |
| 0 ms | 200 ms | up to 205 ms |

- A display Pi takes one command every 200 ms and no faster. Its loop answers a command,
  draws, and then idles until 200 ms have passed since the loop before (`clock.tick(5)` in
  the display script). In the three lower rows the pause and the answer time add up to
  200 ms each time.
- A command that arrives after 200 ms or more of quiet is answered in about 5 ms. The
  answer is sent before the screen is drawn, so the image follows it by the drawing time
  and one refresh of the monitor. When the image appears has not been measured.
- Rule: two display commands closer than 200 ms are not lost, but the second is held until
  the Pi's loop comes round. The program's 0.25 s wait before a cue command is longer than
  that loop, which may be why it was chosen. No note says so.
- The two Pis behave the same (A about 1 ms faster).
- These numbers are for the display scripts that ran until 2026-12-29
  (`StimulusDisplayRaspiZeroMQ_A.py` and `_B.py`). Section 4.2 has the script that replaced
  them.

### 4.2 The display script without a loop timer

`cue_display.py` replaced both scripts on the Pis on 2026-12-29. It waits for a command,
draws, and answers when the picture is on the screen. The same test as in 4.1, the same
evening:

| Pause after the answer, before the next command | Answer from both Pis, median | Range |
|---|---|---|
| 1000 ms | 13.9 ms | 11.1 to 28.8 ms |
| 250 ms | 11.6 ms | 8.1 to 25.2 ms |
| 100 ms | 11.7 ms | 10.0 to 13.7 ms |
| 50 ms | 10.3 ms | 8.0 to 17.7 ms |
| 0 ms | 10.6 ms | 7.6 to 15.0 ms |

- A display Pi now takes a command at any time. The answer no longer depends on when the
  command before it was sent.
- The answer includes the drawing. By the Pis' own logs, from the command's arrival to the
  picture handed to the screen took 10.3 ms on average on Pi A and 9.3 ms on Pi B, 28 ms at
  most, over 103 commands each. The monitor shows the picture at its next refresh after
  that, which has not been measured.
- The display Pis are Raspberry Pi 4 Model B boards with Python 3.7 and pygame 1.9. Their
  pygame has no video driver that works without a monitor, so a check that draws has to
  use the monitors there.
- The two display Pis' clocks were about two minutes apart on this date. A time stamp in
  one Pi's log cannot be compared with the other's, or with the control computer's,
  without allowing for that.

