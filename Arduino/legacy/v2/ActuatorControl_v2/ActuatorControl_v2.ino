// ActuatorControl_v2: barrier actuator, driven by a timer interrupt.
//
// Replaces ActuatorControl_Modbus_Maze.ino, which moved the barrier inside delay() and did
// not look at the bus until the stroke ended. Here the stroke is timed by a 1 kHz Timer2
// interrupt, and loop() keeps calling poll(), so the board answers at any time.
//
// The motion is the old sketch's, step for step: full PWM for midMoveTime, then one PWM
// step down every decelStep ms until just above the floor, then endMoveTime at that speed.
//
// One action at a time (Docs/refactor_todo.md, T62): a command that arrives while the
// barrier moves is refused and counted. It is not kept. Stop (3) and reads are always
// accepted.
//
// Holding registers:
//   0  command: 0 nothing, 1 up, 2 down, 3 stop now, 5 set the cycle count from register 6,
//      6 simulate up (LED on), 7 simulate down (LED off). The board sets it back to 0 as
//      soon as it has taken or refused the command.
//   1  maxPWM   2  midMoveTime (ms)   3  decelStep (ms for each PWM step)   4  endMoveTime (ms)
//   5  cycle count (low 16 bits)      6  value for command 5
//   7  state: 0 idle, 1 raising, 2 lowering, 6 or 7 simulating
//   8  strokes run to the end since power-up
//   9  commands refused since power-up
//   10 why the last command was refused (MazeBus.h), 0 if none was
//   11 restarts (EEPROM)   12 firmware version   13, 14 seconds since power-up
//
// Timer2 is used for the interrupt, so PWM on pins 3 and 11 and tone() are not available.
// The motor PWM is on pins 9 and 10 (Timer1).

#include <EEPROMex.h>
#include "MazeBus.h"

// Modbus ID of this board. Set it for each board before flashing, or build with
// -DNODE_ID=<n> (checks/firmware_check.sh does).
#ifndef NODE_ID
#define NODE_ID 15
#endif

const int REG_COMMAND = 0;
const int REG_MAX_PWM = 1;
const int REG_MID_MOVE_TIME = 2;
const int REG_DECEL_STEP = 3;
const int REG_END_MOVE_TIME = 4;
const int REG_CYCLE_COUNT = 5;
const int REG_CYCLE_VALUE = 6;
const int STATUS_BASE = 7;
const int REGISTER_COUNT = STATUS_BASE + STATUS_COUNT;

const int CMD_UP = 1;
const int CMD_DOWN = 2;
const int CMD_STOP = 3;
const int CMD_SET_CYCLE_COUNT = 5;
const int CMD_SIMULATE_UP = 6;
const int CMD_SIMULATE_DOWN = 7;

// Motor driver pins
const int RPWM = 10;  // forward level, PWM
const int LPWM = 9;   // reverse level, PWM
const int REN = 8;    // forward enable
const int LEN = 7;    // reverse enable

// The deceleration ramp stops just above these values (the old sketch's).
const int UP_FLOOR_PWM = 100;
const int DOWN_FLOOR_PWM = 70;

enum Phase { IDLE, MID, DECEL, END, SIMULATE };

// Shared with the interrupt. loop() changes them only with interrupts off.
volatile uint8_t phase = IDLE;
volatile uint8_t activeCmd = 0;    // the command being carried out
volatile uint8_t finishedCmd = 0;  // set by the interrupt when a stroke runs to the end
volatile int pwmPin;               // the pin that carries the PWM for this direction
volatile int floorPWM;
volatile int currentPWM;
volatile unsigned long midMoveTime, decelStep, endMoveTime;
volatile unsigned long ticks;      // ms spent in the current phase or ramp step

MazeBusServer bus;
int cycleAddress;    // EEPROM address of the cycle count (the old sketch's)
int restartAddress;  // EEPROM address of the restart count
unsigned int completed = 0;
unsigned int rejected = 0;

void setup() {
  bus.beginMaze(NODE_ID);

  // The cycle count keeps the address the old sketch gave it: the first one handed out.
  EEPROM.setMemPool(0, EEPROMSizeNano);
  cycleAddress = EEPROM.getAddress(sizeof(long));
  restartAddress = EEPROM.getAddress(sizeof(int));
  unsigned int restarts = EEPROM.readInt(restartAddress);
  restarts = (restarts == 0xFFFF) ? 1 : restarts + 1;  // 0xFFFF is an EEPROM never written
  EEPROM.writeInt(restartAddress, restarts);

  bus.configureHoldingRegisters(0x00, REGISTER_COUNT);
  for (int i = 0; i < REGISTER_COUNT; i++) {
    bus.holdingRegisterWrite(i, 0);
  }
  bus.holdingRegisterWrite(REG_CYCLE_COUNT, EEPROM.readLong(cycleAddress));
  bus.holdingRegisterWrite(STATUS_BASE + STATUS_RESTARTS, restarts);
  bus.holdingRegisterWrite(STATUS_BASE + STATUS_VERSION, MAZE_FIRMWARE_VERSION);

  pinMode(REN, OUTPUT);
  pinMode(LEN, OUTPUT);
  pinMode(RPWM, OUTPUT);
  pinMode(LPWM, OUTPUT);
  pinMode(LED_BUILTIN, OUTPUT);
  motorOff();

  // Timer2 in CTC mode: 16 MHz / 64 / 250 = 1 kHz
  noInterrupts();
  TCCR2A = _BV(WGM21);
  TCCR2B = _BV(CS22);
  OCR2A = 249;
  TCNT2 = 0;
  TIMSK2 = _BV(OCIE2A);
  interrupts();
}

void loop() {
  bus.poll();  // returns at once when no frame is arriving, and the stroke runs on regardless
  handleCommand();
  handleFinishedStroke();

  noInterrupts();
  uint8_t state = (phase == IDLE) ? 0 : activeCmd;
  interrupts();
  bus.holdingRegisterWrite(STATUS_BASE + STATUS_STATE, state);
  bus.holdingRegisterWrite(STATUS_BASE + STATUS_COMPLETED, completed);
  bus.holdingRegisterWrite(STATUS_BASE + STATUS_REJECTED, rejected);
  bus.writeUptime(STATUS_BASE);
}

// Refuse the command in register 0 and say why.
void refuse(int reason) {
  rejected++;
  bus.holdingRegisterWrite(STATUS_BASE + STATUS_ERROR, reason);
  bus.holdingRegisterWrite(REG_COMMAND, 0);
}

// Take the command in register 0, if there is one.
void handleCommand() {
  int cmd = bus.holdingRegisterRead(REG_COMMAND);
  if (cmd == 0) {
    return;
  }

  if (cmd == CMD_STOP) {  // accepted at any time
    noInterrupts();
    motorOff();
    phase = IDLE;
    finishedCmd = 0;
    interrupts();
    bus.holdingRegisterWrite(REG_COMMAND, 0);
    return;
  }

  noInterrupts();
  bool busy = (phase != IDLE);
  interrupts();
  if (busy) {
    refuse(ERROR_BUSY);
    return;
  }

  switch (cmd) {
    case CMD_UP:
      startStroke(CMD_UP, LPWM, RPWM, UP_FLOOR_PWM);
      return;  // startStroke clears or refuses the command
    case CMD_DOWN:
      startStroke(CMD_DOWN, RPWM, LPWM, DOWN_FLOOR_PWM);
      return;
    case CMD_SET_CYCLE_COUNT:
      EEPROM.writeLong(cycleAddress, bus.holdingRegisterRead(REG_CYCLE_VALUE));
      bus.holdingRegisterWrite(REG_CYCLE_COUNT, bus.holdingRegisterRead(REG_CYCLE_VALUE));
      break;
    case CMD_SIMULATE_UP:
    case CMD_SIMULATE_DOWN:
      noInterrupts();
      activeCmd = cmd;
      midMoveTime = bus.holdingRegisterRead(REG_MID_MOVE_TIME);
      endMoveTime = bus.holdingRegisterRead(REG_END_MOVE_TIME);
      ticks = 0;
      phase = SIMULATE;
      interrupts();
      break;
    default:
      refuse(ERROR_UNKNOWN);
      return;
  }
  bus.holdingRegisterWrite(STATUS_BASE + STATUS_ERROR, ERROR_NONE);
  bus.holdingRegisterWrite(REG_COMMAND, 0);
}

// Start a stroke with the values in registers 1 to 4 and hand it to the interrupt.
//   maxPWM: speed of the first part of the stroke
//   midMoveTime: how long to move at that speed
//   decelStep: time between deceleration steps (ms)
//   endMoveTime: time at the last speed, to reach the end of the stroke
void startStroke(uint8_t cmd, int drivePin, int idlePin, int floor) {
  int maxPWM = bus.holdingRegisterRead(REG_MAX_PWM);
  unsigned long step = bus.holdingRegisterRead(REG_DECEL_STEP);
  // The PWM is one byte. A ramp with a step of 0 ms would run inside one interrupt.
  if (maxPWM < 0 || maxPWM > 255 || (maxPWM > floor && step == 0)) {
    refuse(ERROR_PARAMETER);
    return;
  }

  noInterrupts();
  activeCmd = cmd;
  pwmPin = drivePin;
  floorPWM = floor;
  currentPWM = maxPWM;
  midMoveTime = bus.holdingRegisterRead(REG_MID_MOVE_TIME);
  decelStep = step;
  endMoveTime = bus.holdingRegisterRead(REG_END_MOVE_TIME);
  digitalWrite(REN, HIGH);
  digitalWrite(LEN, HIGH);
  analogWrite(idlePin, 0);
  analogWrite(drivePin, maxPWM);
  ticks = 0;
  finishedCmd = 0;
  phase = MID;
  interrupts();

  bus.holdingRegisterWrite(STATUS_BASE + STATUS_ERROR, ERROR_NONE);
  bus.holdingRegisterWrite(REG_COMMAND, 0);
}

// The slow work after a stroke, kept out of the interrupt (an EEPROM write takes about 13 ms).
void handleFinishedStroke() {
  noInterrupts();
  uint8_t cmd = finishedCmd;
  finishedCmd = 0;
  interrupts();
  if (cmd == 0) {
    return;
  }
  completed++;
  if (cmd == CMD_DOWN) {  // one cycle is counted at each lowering, as before
    EEPROM.writeLong(cycleAddress, EEPROM.readLong(cycleAddress) + 1);
    bus.holdingRegisterWrite(REG_CYCLE_COUNT, EEPROM.readLong(cycleAddress));
  }
}

// Runs every 1 ms whatever loop() is doing, also while poll() reads a frame.
ISR(TIMER2_COMPA_vect) {
  if (phase == IDLE) {
    return;
  }
  ticks++;

  switch (phase) {
    case MID:  // constant speed
      if (ticks >= midMoveTime) {
        ticks = 0;
        if (currentPWM > floorPWM) {
          phase = DECEL;
        } else {
          finishStroke();  // the old sketch skipped the ramp and the end time here too
        }
      }
      break;

    case DECEL:  // one PWM step down every decelStep ms; the last value written is floor + 1
      if (ticks >= decelStep) {
        ticks = 0;
        currentPWM--;
        if (currentPWM > floorPWM) {
          analogWrite(pwmPin, currentPWM);
        } else {
          phase = END;
        }
      }
      break;

    case END:  // slow finish to the end of the stroke
      if (ticks >= endMoveTime) {
        finishStroke();
      }
      break;

    case SIMULATE:
      if (ticks >= midMoveTime + endMoveTime) {
        digitalWrite(LED_BUILTIN, activeCmd == CMD_SIMULATE_UP ? HIGH : LOW);
        finishedCmd = activeCmd;
        phase = IDLE;
      }
      break;
  }
}

// Called from the interrupt when a stroke has run to the end.
void finishStroke() {
  motorOff();
  finishedCmd = activeCmd;
  phase = IDLE;
}

void motorOff() {
  digitalWrite(LEN, LOW);
  digitalWrite(REN, LOW);
  analogWrite(LPWM, 0);
  analogWrite(RPWM, 0);
}
