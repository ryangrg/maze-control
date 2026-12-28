// SyringePumpControl_v2: syringe pump, with the delivery stepped from a timer interrupt.
//
// Replaces SyringePumpControl_Toshiba_AccelStepper.ino, which stepped the motor in a loop
// and did not look at the bus until the delivery ended. Here a 20 kHz Timer2 interrupt
// calls the stepper library, and loop() keeps calling poll(), so the board answers at any
// time.
//
// A delivery is the old sketch's: `steps` forward, then `stepBack` backward, both with the
// same speed, acceleration and pulse width, through the AccelStepper library. The step
// counts are exact. The interrupt looks at the clock every 50 us, so each step can be up
// to 50 us late; the delivery time is reported in registers 5 to 7 as before, for
// comparison with the old sketch on the bench.
//
// One action at a time (Docs/refactor_todo.md, T62): a delivery command that arrives
// during a delivery, while a button is held, or while a limit sensor is active is refused
// and counted. It is not kept. (The old sketch kept it and ran it later.)
//
// Holding registers:
//   0  steps to advance. A value other than 0 starts a delivery with registers 1 to 4.
//      The board sets registers 0 to 4 back to 0 as soon as it has taken or refused the
//      command. (The old sketch cleared them when the delivery ended.)
//   1  steps to retreat after the advance   2  speed (steps/s)   3  acceleration (steps/s2)
//   4  step pulse width (us)
//   5, 6, 7  time of the last delivery in ms: reg5 * 10000 + reg6 * 100 + reg7.
//      Set to 0 when a delivery starts.
//   8  state: 0 idle, 1 advancing, 2 retreating, 3 moved by a button
//   9  deliveries run to the end since power-up
//   10 commands refused since power-up
//   11 why the last command was refused (MazeBus.h), 0 if none was
//   12 restarts (EEPROM)   13 firmware version   14, 15 seconds since power-up
// Coils:
//   0  1 while the syringe-side sensor says the syringe is empty
//   1  set to 1 when a delivery has ended. The client sets it back to 0.
//
// Timer2 is used for the interrupt, so PWM on pins 3 and 11 and tone() are not available.

#include <EEPROM.h>
#include <AccelStepper.h>
#include "MazeBus.h"

// Modbus ID of this board. Set it for each board before flashing, or build with
// -DNODE_ID=<n> (checks/firmware_check.sh does).
#ifndef NODE_ID
#define NODE_ID 4
#endif

const int REG_STEPS = 0;
const int REG_STEP_BACK = 1;
const int REG_SPEED = 2;
const int REG_ACCELERATION = 3;
const int REG_PULSE_WIDTH = 4;
const int REG_TIME_1 = 5;
const int REG_TIME_2 = 6;
const int REG_TIME_3 = 7;
const int STATUS_BASE = 8;
const int REGISTER_COUNT = STATUS_BASE + STATUS_COUNT;
const int COIL_EMPTY = 0;
const int COIL_DELIVERED = 1;

const int STATE_IDLE = 0;
const int STATE_ADVANCING = 1;
const int STATE_RETREATING = 2;
const int STATE_BUTTON = 3;

const int STEP = 9;
const int DIR = 8;
const int BUTTON_1 = 14;   // move the pump forward
const int BUTTON_2 = 15;   // move the pump backward
const int SENSOR_1 = 16;   // limit on the motor side
const int SENSOR_2 = 17;   // limit on the syringe side: empty
const int RED_LIGHT = 18;

// Button moves: half period of a step in us, and steps for each pass of loop(). A slow
// pass takes 12 ms, so the board still answers within the client's time-out while a
// button is held. (The old sketch stepped 32 at a time and did not answer meanwhile.)
const int LOW_SPEED = 750;
const int HIGH_SPEED = 25;
const int SLOW_STEPS = 8;
const int FAST_STEPS = 32;
// A second press of button 1 this long after the first selects the fast speed.
const unsigned long FAST_PRESS_MIN_MS = 100;
const unsigned long FAST_PRESS_MAX_MS = 250;
const unsigned long FLASH_MS = 250;
const int RESTART_ADDRESS = 0;  // EEPROM address of the restart count

// Shared with the interrupt. loop() changes them, and uses `stepper`, only with interrupts
// off or while deliveryPhase is STATE_IDLE.
volatile uint8_t deliveryPhase = STATE_IDLE;
volatile bool deliveryDone = false;
volatile long stepBack;
volatile unsigned long deliveryStart;
volatile unsigned long deliveryTime;

AccelStepper stepper(1, STEP, DIR);
MazeBusServer bus;
unsigned int completed = 0;
unsigned int rejected = 0;

// Button 1: time of the last two presses, to tell a double press
unsigned long pressTime = 0;
unsigned long pressInterval = 0;
bool button1WasDown = false;
// Flashing light while the syringe is empty
unsigned long flashStart = 0;
bool lightOn = true;

void setup() {
  bus.beginMaze(NODE_ID);

  unsigned int restarts;
  EEPROM.get(RESTART_ADDRESS, restarts);
  restarts = (restarts == 0xFFFF) ? 1 : restarts + 1;  // 0xFFFF is an EEPROM never written
  EEPROM.put(RESTART_ADDRESS, restarts);

  bus.configureCoils(0x00, 2);
  bus.coilWrite(COIL_EMPTY, 0);
  bus.coilWrite(COIL_DELIVERED, 0);
  bus.configureHoldingRegisters(0x00, REGISTER_COUNT);
  for (int i = 0; i < REGISTER_COUNT; i++) {
    bus.holdingRegisterWrite(i, 0);
  }
  bus.holdingRegisterWrite(STATUS_BASE + STATUS_RESTARTS, restarts);
  bus.holdingRegisterWrite(STATUS_BASE + STATUS_VERSION, MAZE_FIRMWARE_VERSION);

  pinMode(STEP, OUTPUT);
  pinMode(DIR, OUTPUT);
  pinMode(BUTTON_1, INPUT_PULLUP);
  pinMode(BUTTON_2, INPUT_PULLUP);
  pinMode(SENSOR_1, INPUT_PULLUP);
  pinMode(SENSOR_2, INPUT_PULLUP);
  pinMode(RED_LIGHT, OUTPUT);

  // Timer2 in CTC mode: 16 MHz / 8 / 100 = 20 kHz
  noInterrupts();
  TCCR2A = _BV(WGM21);
  TCCR2B = _BV(CS21);
  OCR2A = 99;
  TCNT2 = 0;
  TIMSK2 = _BV(OCIE2A);
  interrupts();
}

void loop() {
  bus.poll();  // returns at once when no frame is arriving, and the delivery runs on regardless

  noInterrupts();
  uint8_t phase = deliveryPhase;
  bool done = deliveryDone;
  deliveryDone = false;
  unsigned long elapsed = deliveryTime;
  interrupts();

  if (done) {
    completed++;
    bus.holdingRegisterWrite(REG_TIME_1, int(elapsed / 10000));
    bus.holdingRegisterWrite(REG_TIME_2, int((elapsed % 10000) / 100));
    bus.holdingRegisterWrite(REG_TIME_3, int(elapsed % 100));
    bus.coilWrite(COIL_DELIVERED, 1);
  }

  bool button1 = (digitalRead(BUTTON_1) == LOW);
  bool button2 = (digitalRead(BUTTON_2) == LOW);
  bool limitMotor = (digitalRead(SENSOR_1) == LOW);
  bool empty = (digitalRead(SENSOR_2) == LOW);
  bool command = (bus.holdingRegisterRead(REG_STEPS) != 0);
  uint8_t state = phase;

  if (button1 && !button1WasDown) {  // a new press: measure the time since the last one
    unsigned long now = millis();
    pressInterval = now - pressTime;
    pressTime = now;
  }
  button1WasDown = button1;

  if (phase != STATE_IDLE) {
    // A delivery is running: the buttons and the sensors are not acted on, as before.
    if (command) {
      refuse(ERROR_BUSY);
    }
  } else if (limitMotor && !button1) {
    digitalWrite(RED_LIGHT, HIGH);
    if (command) {
      refuse(ERROR_LIMIT);
    }
  } else if (empty && !button2) {
    flashLight();
    bus.coilWrite(COIL_EMPTY, 1);
    if (command) {
      refuse(ERROR_EMPTY);
    }
  } else if (button1 && !button2 && !empty) {  // forward while held, fast after a double press
    digitalWrite(RED_LIGHT, LOW);
    state = STATE_BUTTON;
    if (pressInterval > FAST_PRESS_MIN_MS && pressInterval < FAST_PRESS_MAX_MS) {
      stepMotor(FAST_STEPS, HIGH_SPEED);
    } else {
      stepMotor(SLOW_STEPS, LOW_SPEED);
    }
    if (command) {
      refuse(ERROR_MANUAL);
    }
  } else if (button2 && !button1 && !limitMotor) {  // backward while held
    digitalWrite(RED_LIGHT, LOW);
    state = STATE_BUTTON;
    stepMotor(-FAST_STEPS, HIGH_SPEED);
    if (command) {
      refuse(ERROR_MANUAL);
    }
  } else {
    digitalWrite(RED_LIGHT, LOW);
    bus.coilWrite(COIL_EMPTY, 0);
    if (command) {
      state = startDelivery();
    }
  }

  bus.holdingRegisterWrite(STATUS_BASE + STATUS_STATE, state);
  bus.holdingRegisterWrite(STATUS_BASE + STATUS_COMPLETED, completed);
  bus.holdingRegisterWrite(STATUS_BASE + STATUS_REJECTED, rejected);
  bus.writeUptime(STATUS_BASE);
}

// Set the command registers back to 0.
void clearCommand() {
  for (int i = REG_STEPS; i <= REG_PULSE_WIDTH; i++) {
    bus.holdingRegisterWrite(i, 0);
  }
}

// Refuse the delivery in registers 0 to 4 and say why.
void refuse(int reason) {
  rejected++;
  bus.holdingRegisterWrite(STATUS_BASE + STATUS_ERROR, reason);
  clearCommand();
}

// Start the delivery in registers 0 to 4 and hand it to the interrupt.
// Returns the state the board is in afterwards.
uint8_t startDelivery() {
  long steps = bus.holdingRegisterRead(REG_STEPS);
  long back = bus.holdingRegisterRead(REG_STEP_BACK);
  long speed = bus.holdingRegisterRead(REG_SPEED);
  long acceleration = bus.holdingRegisterRead(REG_ACCELERATION);
  int pulseWidth = bus.holdingRegisterRead(REG_PULSE_WIDTH);
  // The stepper library ignores an acceleration of 0 and never steps at a speed of 0
  // (Docs/refactor_todo.md, T61), so neither can be carried out.
  if (speed <= 0 || acceleration <= 0) {
    refuse(ERROR_PARAMETER);
    return STATE_IDLE;
  }

  noInterrupts();
  stepper.setMaxSpeed(speed);
  stepper.setAcceleration(acceleration);
  stepper.setMinPulseWidth(pulseWidth);
  stepper.move(steps);
  stepBack = back;
  deliveryDone = false;
  deliveryStart = millis();
  deliveryPhase = STATE_ADVANCING;
  interrupts();

  bus.holdingRegisterWrite(REG_TIME_1, 0);
  bus.holdingRegisterWrite(REG_TIME_2, 0);
  bus.holdingRegisterWrite(REG_TIME_3, 0);
  bus.holdingRegisterWrite(STATUS_BASE + STATUS_ERROR, ERROR_NONE);
  clearCommand();
  return STATE_ADVANCING;
}

// Runs every 50 us whatever loop() is doing, also while poll() reads a frame.
ISR(TIMER2_COMPA_vect) {
  if (deliveryPhase == STATE_IDLE) {
    return;
  }
  stepper.run();
  if (stepper.distanceToGo() != 0) {
    return;
  }
  if (deliveryPhase == STATE_ADVANCING) {
    stepper.move(-stepBack);  // the same speed, acceleration and pulse width
    deliveryPhase = STATE_RETREATING;
    if (stepBack != 0) {
      return;
    }
  }
  deliveryTime = millis() - deliveryStart;
  deliveryDone = true;
  deliveryPhase = STATE_IDLE;
}

// Step the motor at a fixed speed, for the buttons. Positive steps move forward.
void stepMotor(int stepNum, int pulseTime) {
  digitalWrite(DIR, stepNum > 0 ? HIGH : LOW);
  for (int i = abs(stepNum); i > 0; i--) {
    digitalWrite(STEP, HIGH);
    delayMicroseconds(pulseTime);
    digitalWrite(STEP, LOW);
    delayMicroseconds(pulseTime);
  }
}

// Flash the red light, 250 ms on and 250 ms off.
void flashLight() {
  digitalWrite(RED_LIGHT, lightOn ? HIGH : LOW);
  if (millis() - flashStart > FLASH_MS) {
    lightOn = !lightOn;
    flashStart = millis();
  }
}
