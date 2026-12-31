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
- **Unknown** (pump): the wiring of the driver's enable, sleep and microstep pins, and whether
  the red light has a series resistor. The wiring diagram has not been found.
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
- **Unknown**: the red module's part marking, and where the RS-485 converter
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
- **Unknown**: whether every barrier uses a PA-15, and whether a
  barrier's stroke ends at the actuator's limit switch or before it.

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

