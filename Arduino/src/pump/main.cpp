// pump: a syringe pump. A delivery steps the motor forward and then a shorter way back, to
// stop dripping, with a speed ramp (Docs/firmware_common.md, section 7). Timer1 makes every
// step pulse on D9 by itself and one short interrupt after each pulse sets the time to the
// next, so the board answers the bus during a delivery. Two buttons move the slide by hand.
//
// Holding registers (20 to 35 are MazeBus's, listed in MazeBus.h):
//
//   Reg  Name           Written by  Unit      Range       Meaning
//   0    steps forward  program     steps     1 to 65535  not 0 starts a delivery with 1 to 4
//   1    steps back     program     steps     0 to reg 0  made after the forward steps.
//                                                         More than the steps forward is
//                                                         refused
//   2    speed          program     steps/s   16 to 4000  top speed of both moves
//   3    acceleration   program     steps/s2  20 to 65535 of both moves, up and down
//   4    pulse width    program     us        1 to 100    length of a step pulse, rounded up
//                                                         to a multiple of 4 us
//   5    time, 10 s     board                             time of the last delivery in ms is
//   6    time, 100 ms   board                             reg 5 x 10000 + reg 6 x 100 + reg 7.
//   7    time, ms       board                             0 from the start of a delivery
//   8    stop           program               0 or 1      1 ends a delivery at once. Always
//                                                         accepted, back to 0 once read
//   9    forward made   board       steps                 steps made in the last delivery,
//   10   back made      board       steps                 also after a stop or a fault
//   11   longest step   board       us                    longest time from the end of a step
//                                                         pulse to the end of its interrupt,
//                                                         since power-up. Write 0 to start again
//   12   longest time   program     0.1 s     1 to 600    a delivery that lasts longer is
//                                                         stopped with a fault
//   13   steps backward program     steps     1 to 65535  not 0 starts a move back with 2
//                                                         to 4. It ends at the motor-side
//                                                         sensor if it reaches that sensor
//   14   position, low  board       steps                 where the slide is: steps forward
//   15   position, high board       steps                 minus steps back since power-up or
//                                                         since the slide last reached the
//                                                         motor-side sensor, button moves
//                                                         included. Signed, 32 bits, low half
//                                                         in 14. A move counts when it ends
//   16   travel         board       16 steps              steps from the motor-side sensor to
//                                                         the syringe-side sensor, in units
//                                                         of 16 steps, as last measured. Kept
//                                                         in the EEPROM. 0: never measured
//   17   retreat speed  program     steps/s   0, 16 to    top speed of a delivery's move
//                                             4000        back. 0: the speed in register 2
//   18   turn pause     program     ms        0 to 250    wait between a delivery's last
//                                                         step forward and its first step
//                                                         back. 0: the time of a first step
//                                                         from rest, as in the old sketch
//   19   inputs         board                             what the board reads now, also
//                                                         during a move, as a sum: 1 motor-
//                                                         side sensor active, 2 syringe-side
//                                                         sensor active, 4 forward button
//                                                         held, 8 backward button held
//
// Registers 12, 17 and 18 are settings: they keep their value, hold from the next delivery
// (12 at once), start at 100, 0 and 0 after power-up and are not saved. A value outside the
// range is refused and the one in force comes back.
//
// Coils:
//   0    empty      board    1 while the syringe-side sensor is active
//   1    delivered  board    set to 1 when a delivery has run to its end. The program sets it
//                            back to 0.
//
// Registers 0 to 4 go back to 0 as soon as the command is taken or refused. A delivery is
// refused with ERROR_BUSY during a delivery, ERROR_PUMP_EMPTY at the syringe-side sensor,
// ERROR_PUMP_BUTTON while a button is held and ERROR_RANGE for a value outside its range or
// for more steps back than forward, so no delivery ends behind its start. A delivery is taken
// at the motor-side sensor, because it moves the slide away from that sensor. Nothing is kept for
// later. The old sketch (Arduino/legacy/SyringePumpControl_Toshiba_AccelStepper.ino) took an
// acceleration of 0 and then used the last one. Here it is refused. The sensors and the buttons are
// not acted on during a delivery, as in the old sketch. Only a move back watches the motor-side
// sensor.
//
// A move back (register 13, with 2 to 4 written before it) delivers nothing and is for setting the
// slide up, for example before a syringe is put in. It is taken at the syringe-side sensor and
// refused with ERROR_PUMP_LIMIT at the motor-side sensor. Its other refusals are a delivery's. It
// shows as state 2, reports its steps in register 10 and its time in 5 to 7, counts as completed
// and leaves coil 1 alone. Registers 13 and 2 to 4 go back to 0 once it is taken or refused. One
// that ends at the motor-side sensor sets the position to 0, and so does a button move that
// reaches that sensor.
//
// State register (20): 0 idle, 1 advancing, 2 retreating, 3 moved by a button, 100 fault
// (ERROR_MAX_TIME: the delivery was stopped after the time in register 12).
// The travel (register 16) is measured when a button brings the slide to the syringe-side
// sensor after the position was set to 0 at the motor-side sensor, with no power-down between.
// EEPROM: the restart count and the saved settings (MazeBus.h), and the travel in cells 17 to
// 20: the value, low byte first, then its complement. Cells that do not match mean that the
// travel was never measured, so no other mark is needed.
// Timers: Timer1, fast PWM with ICR1 as the top, 4 us for each count, only during a delivery.
// Timer2 is free.
// Pins: D9 step, D8 direction (high is forward), A0 forward button, A1 backward button,
// A2 motor-side sensor, A3 syringe-side sensor (all four to ground when active, with the
// processor's pull-ups), A4 red light. The built-in LED blinks only if the bus did not start.

#include <Arduino.h>
#include <MazeBus.h>
#include <util/atomic.h>

// The Modbus ID of a board with no saved ID (MazeBus.h, register 37 sets and saves one).
// The pumps are 4, 16, 12 and 8 on the maze.
#ifndef NODE_ID
#define NODE_ID 1
#endif

constexpr uint16_t FIRMWARE_VERSION = 1;

constexpr uint8_t REG_STEPS_FORWARD = 0;
constexpr uint8_t REG_STEPS_BACK = 1;
constexpr uint8_t REG_SPEED = 2;
constexpr uint8_t REG_ACCELERATION = 3;
constexpr uint8_t REG_PULSE_WIDTH_US = 4;
constexpr uint8_t REG_TIME_10_S = 5;
constexpr uint8_t REG_TIME_100_MS = 6;
constexpr uint8_t REG_TIME_MS = 7;
constexpr uint8_t REG_STOP = 8;
constexpr uint8_t REG_FORWARD_MADE = 9;
constexpr uint8_t REG_BACK_MADE = 10;
constexpr uint8_t REG_LONGEST_STEP_US = 11;
constexpr uint8_t REG_DELIVERY_LIMIT_DS = 12;
constexpr uint8_t REG_BACKWARD_STEPS = 13;
constexpr uint8_t REG_POSITION_LOW = 14;
constexpr uint8_t REG_POSITION_HIGH = 15;
constexpr uint8_t REG_TRAVEL = 16;
constexpr int32_t STEPS_PER_TRAVEL_UNIT = 16;
constexpr int EEPROM_TRAVEL_ADDRESS = 17;  // four cells, after those of MazeBus.h
constexpr uint8_t REG_RETREAT_SPEED = 17;
constexpr uint8_t REG_TURN_PAUSE_MS = 18;
constexpr uint8_t REG_INPUTS = 19;
// Bits of the inputs register.
constexpr uint16_t INPUT_MOTOR_SENSOR = 1;
constexpr uint16_t INPUT_SYRINGE_SENSOR = 2;
constexpr uint16_t INPUT_FORWARD_BUTTON = 4;
constexpr uint16_t INPUT_BACKWARD_BUTTON = 8;
constexpr int COIL_EMPTY = 0;
constexpr int COIL_DELIVERED = 1;
constexpr int COIL_COUNT = 2;

constexpr uint16_t STOP_NONE = 0;
constexpr uint16_t STOP_NOW = 1;

// Limits of a delivery's values. The speed and the pulse width leave at least 150 us of every
// step for the interrupt. The lowest acceleration keeps the first step time inside 16 bits.
constexpr uint16_t SPEED_MIN = 16;
constexpr uint16_t SPEED_MAX = 4000;
constexpr uint16_t ACCELERATION_MIN = 20;
constexpr uint16_t PULSE_WIDTH_MIN_US = 1;
constexpr uint16_t PULSE_WIDTH_MAX_US = 100;
// The longest delivery, in tenths of a second (ds). Register 12 sets it between the two
// limits and no register can raise it above DELIVERY_LIMIT_MAX_DS. Provisional: the deliveries
// of the parameter file take about 3 s (Docs/firmware_standard.md, section 12).
constexpr uint16_t DELIVERY_LIMIT_MIN_DS = 1;
constexpr uint16_t DELIVERY_LIMIT_DEFAULT_DS = 100;
constexpr uint16_t DELIVERY_LIMIT_MAX_DS = 600;
constexpr uint32_t MS_PER_DS = 100;
// A retreat speed of 0 means the speed of the advance. A turn pause of 0 means the time of a
// first step from rest. The longest pause is what Timer1 can count in one turn (262 ms).
constexpr uint16_t RETREAT_SPEED_SAME = 0;
constexpr uint16_t TURN_PAUSE_AUTO = 0;
constexpr uint16_t TURN_PAUSE_MAX_MS = 250;

constexpr uint8_t STEP_PIN = 9;  // OC1A, which Timer1 switches by itself
constexpr uint8_t DIRECTION_PIN = 8;
constexpr uint8_t DIRECTION_BIT = _BV(PB0);  // D8 in port B, for the interrupt
constexpr uint8_t STEP_BIT = _BV(PB1);       // D9 in port B
constexpr uint8_t FORWARD_BUTTON_PIN = A0;
constexpr uint8_t BACKWARD_BUTTON_PIN = A1;
constexpr uint8_t MOTOR_SENSOR_PIN = A2;
constexpr uint8_t SYRINGE_SENSOR_PIN = A3;
constexpr uint8_t RED_LIGHT_PIN = A4;

// Timer1 at 16 MHz with a prescaler of 64. A step time is held in 1/256 of a count.
constexpr uint8_t TICK_US = 4;
constexpr uint32_t TICKS_PER_S = 250000;
constexpr uint32_t TICKS_PER_MS = 250;
constexpr uint8_t TIME_SHIFT = 8;
constexpr uint32_t STEP_TIME_MAX = 65535UL << TIME_SHIFT;
// Time of the first step from rest, in counts, is this divided by the square root of the
// acceleration: 0.676 x sqrt(2) x 250000. The factor 0.676 is the AccelStepper library's
// (D. Austin's ramp), so the times stay close to the old sketch's.
constexpr float FIRST_STEP_TICKS = 239002.0F;
constexpr uint16_t LEAD_IN_TICKS = 250;   // 1 ms from the direction pin to the first step
constexpr uint16_t TOP_MARGIN_TICKS = 4;  // the least distance of a new top from the counter
constexpr uint8_t TIMER_MODE_A = _BV(COM1A1) | _BV(WGM11);  // D9 high at 0, low at OCR1A
constexpr uint8_t TIMER_MODE_B = _BV(WGM13) | _BV(WGM12);   // fast PWM, top in ICR1
constexpr uint8_t TIMER_CLOCK = _BV(CS11) | _BV(CS10);      // prescaler 64

// Button moves: half the time of a step in us, and the steps made in one pass of loop().
// A slow group takes 12 ms, the one exception to the 10 ms rule of the standard, section 6.
constexpr uint16_t BUTTON_SLOW_HALF_US = 750;
constexpr uint16_t BUTTON_FAST_HALF_US = 25;
constexpr uint8_t BUTTON_SLOW_STEPS = 8;
constexpr uint8_t BUTTON_FAST_STEPS = 32;
// A second press of the forward button this long after the first selects the fast speed.
constexpr uint32_t FAST_PRESS_MIN_MS = 100;
constexpr uint32_t FAST_PRESS_MAX_MS = 250;
constexpr uint32_t FLASH_HALF_PERIOD_MS = 250;
constexpr uint32_t BLINK_HALF_PERIOD_MS = 250;
constexpr uint16_t MS_PER_10_S = 10000;
constexpr uint16_t MS_PER_100_MS = 100;

enum class PumpState : uint8_t { IDLE = STATE_IDLE, ADVANCING = 1, RETREATING = 2, BUTTON = 3 };

// One delivery, shared with the interrupt. loop() touches it only inside an atomic block,
// or while Timer1 stands still.
struct Delivery {
  PumpState phase;          // ADVANCING or RETREATING while the timer runs, else IDLE
  bool ended;               // set by the interrupt after the last step
  uint16_t moveSteps;       // length of the move that is running
  uint16_t madeSteps;       // steps of it made so far
  uint16_t backSteps;       // length of the move back
  uint16_t forwardMade;     // steps the forward move made
  uint16_t rampSteps;       // steps needed to stop from the present speed
  uint32_t stepTime;        // time to the next step, in 1/256 count
  uint32_t firstTime;       // step time from rest
  uint32_t cruiseTime;      // step time at the top speed
  uint32_t backFirstTime;   // step time from rest of the move back
  uint32_t backCruiseTime;  // step time at the top speed of the move back
  uint32_t pauseTime;       // wait before the first step back
  uint32_t startMs;         // millis() when the delivery was taken
  uint32_t lastedMs;        // how long it took, once ended
  uint16_t longestTicks;    // longest time from a pulse's end to the end of its interrupt
};

volatile Delivery delivery = {PumpState::IDLE, false, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};

bool busStarted = false;
PumpState pumpState = PumpState::IDLE;
bool faulted = false;  // a fault stays until the next accepted command
uint16_t deliveryLimitDs = DELIVERY_LIMIT_DEFAULT_DS;  // the longest delivery in force, 0.1 s
uint16_t retreatSpeed = RETREAT_SPEED_SAME;            // register 17 in force, steps/s
uint16_t turnPauseMs = TURN_PAUSE_AUTO;                // register 18 in force, ms
int32_t position = 0;            // steps forward minus steps back since power-up or the last homing
bool limitWas = false;           // the motor-side sensor in the last pass
bool emptyWas = false;           // the syringe-side sensor in the last pass
bool referenced = false;         // the position was set to 0 at the motor-side sensor
uint16_t travel = 0;             // register 16 in force, units of 16 steps
bool movingBack = false;         // the move that runs is a move back, not a delivery
bool forwardWasDown = false;     // the forward button in the last pass
uint32_t forwardPressMs = 0;     // millis() at the last press of the forward button
uint32_t forwardPressGapMs = 0;  // time between its last two presses

void outputsSafe();
void blinkLed();
void showState(PumpState state);
void takeStop();
void checkSetting(uint8_t reg, uint16_t& inForce, uint16_t least, uint16_t most, bool zeroToo);
void watchDelivery();
void refuseDelivery(uint16_t reason);
void takeDelivery(bool empty, bool button);
void refuseBackward(uint16_t reason);
void takeBackward(bool limit, bool button);
void endBackwardAtLimit(bool limit);
bool valuesInRange(uint16_t speed, uint16_t acceleration, uint16_t pulseUs);
void startMove(uint16_t forward, uint16_t back, uint16_t speed, uint16_t acceleration,
               uint16_t pulseUs);
void stopTimer();
void reportDelivery(uint16_t forwardMade, uint16_t backMade, uint32_t lastedMs);
void reportLongestStep();
void movePosition(uint16_t forwardMade, uint16_t backMade);
void showPosition();
uint16_t loadTravel();
void measureTravel();
void buttonSteps(bool forward, uint8_t steps, uint16_t halfUs);
void setLight(bool limit, bool empty, bool forwardDown, bool backwardDown);

void setup() {
  outputsSafe();
  busStarted = busBegin(NODE_ID, BOARD_PUMP, FIRMWARE_VERSION);
  busStarted = busStarted && busServer().configureCoils(0, COIL_COUNT) == 1;
  if (!busStarted) {
    pinMode(LED_BUILTIN, OUTPUT);
    return;
  }
  busWrite(REG_DELIVERY_LIMIT_DS, deliveryLimitDs);
  busWrite(REG_RETREAT_SPEED, retreatSpeed);
  busWrite(REG_TURN_PAUSE_MS, turnPauseMs);
  travel = loadTravel();
  busWrite(REG_TRAVEL, travel);
}

void loop() {
  if (!busStarted) {
    blinkLed();
    return;
  }
  busUpdate();
  takeStop();
  checkSetting(REG_DELIVERY_LIMIT_DS, deliveryLimitDs, DELIVERY_LIMIT_MIN_DS, DELIVERY_LIMIT_MAX_DS,
               false);
  checkSetting(REG_RETREAT_SPEED, retreatSpeed, SPEED_MIN, SPEED_MAX, true);
  checkSetting(REG_TURN_PAUSE_MS, turnPauseMs, 1, TURN_PAUSE_MAX_MS, true);
  watchDelivery();
  reportLongestStep();
  showPosition();

  const bool forwardDown = digitalRead(FORWARD_BUTTON_PIN) == LOW;
  const bool backwardDown = digitalRead(BACKWARD_BUTTON_PIN) == LOW;
  const bool limit = digitalRead(MOTOR_SENSOR_PIN) == LOW;
  const bool empty = digitalRead(SYRINGE_SENSOR_PIN) == LOW;
  (void)busServer().coilWrite(COIL_EMPTY, empty ? 1 : 0);  // coil 0 exists, so this cannot fail
  busWrite(REG_INPUTS, (limit ? INPUT_MOTOR_SENSOR : 0) | (empty ? INPUT_SYRINGE_SENSOR : 0) |
                           (forwardDown ? INPUT_FORWARD_BUTTON : 0) |
                           (backwardDown ? INPUT_BACKWARD_BUTTON : 0));
  setLight(limit, empty, forwardDown, backwardDown);
  if (forwardDown && !forwardWasDown) {
    const uint32_t nowMs = millis();
    forwardPressGapMs = nowMs - forwardPressMs;
    forwardPressMs = nowMs;
  }
  forwardWasDown = forwardDown;

  const bool delivering = pumpState == PumpState::ADVANCING || pumpState == PumpState::RETREATING;
  if (limit && !limitWas && !delivering) {
    position = 0;  // a button has brought the slide to its reference
    referenced = true;
  }
  limitWas = limit;
  if (empty && !emptyWas && !delivering) {
    measureTravel();
  }
  emptyWas = empty;
  const bool moveForward = !delivering && forwardDown && !backwardDown && !empty;
  const bool moveBackward = !delivering && backwardDown && !forwardDown && !limit;
  takeDelivery(empty, moveForward || moveBackward);
  takeBackward(limit, moveForward || moveBackward);
  endBackwardAtLimit(limit);
  if (moveForward) {
    const bool fast =
        forwardPressGapMs > FAST_PRESS_MIN_MS && forwardPressGapMs < FAST_PRESS_MAX_MS;
    showState(PumpState::BUTTON);
    buttonSteps(true, fast ? BUTTON_FAST_STEPS : BUTTON_SLOW_STEPS,
                fast ? BUTTON_FAST_HALF_US : BUTTON_SLOW_HALF_US);
  } else if (moveBackward) {
    showState(PumpState::BUTTON);
    buttonSteps(false, BUTTON_FAST_STEPS, BUTTON_FAST_HALF_US);
  } else if (pumpState == PumpState::BUTTON) {
    showState(PumpState::IDLE);
  }
}

// Put every output in its safe state: no step pulse, Timer1 stopped, the light off. The
// buttons and the sensors get their pull-ups.
void outputsSafe() {
  TCCR1A = 0;
  TCCR1B = 0;
  TIMSK1 = 0;
  digitalWrite(STEP_PIN, LOW);
  pinMode(STEP_PIN, OUTPUT);
  digitalWrite(DIRECTION_PIN, LOW);
  pinMode(DIRECTION_PIN, OUTPUT);
  digitalWrite(RED_LIGHT_PIN, LOW);
  pinMode(RED_LIGHT_PIN, OUTPUT);
  pinMode(FORWARD_BUTTON_PIN, INPUT_PULLUP);
  pinMode(BACKWARD_BUTTON_PIN, INPUT_PULLUP);
  pinMode(MOTOR_SENSOR_PIN, INPUT_PULLUP);
  pinMode(SYRINGE_SENSOR_PIN, INPUT_PULLUP);
}

// Blink the built-in LED to show that the bus did not start.
void blinkLed() {
  digitalWrite(LED_BUILTIN, (millis() / BLINK_HALF_PERIOD_MS) % 2 == 0 ? HIGH : LOW);
}

// Remember the pump's state and show it in register 20. Idle shows as the fault state while
// a fault waits for the next accepted command.
void showState(PumpState state) {
  pumpState = state;
  if (state == PumpState::IDLE && faulted) {
    busSetState(STATE_FAULT);
  } else {
    busSetState(static_cast<uint16_t>(state));
  }
}

// Take a stop command (register 8). It ends a delivery at once, between two step pulses.
// The delivery is not counted as completed and coil 1 is not set. Accepted in every state.
void takeStop() {
  const uint16_t asked = busRead(REG_STOP);
  if (asked == STOP_NONE) {
    return;
  }
  busWrite(REG_STOP, STOP_NONE);
  if (asked != STOP_NOW) {
    busRefuse(ERROR_RANGE);
    return;
  }
  faulted = false;
  busAccept();
  if (pumpState == PumpState::ADVANCING || pumpState == PumpState::RETREATING) {
    stopTimer();
    showState(PumpState::IDLE);
  }
}

// Apply a setting register (12, 17 or 18) that the control program has changed: inForce
// takes a value from least to most, and 0 as well if zeroToo is true. A value outside that
// range is refused with ERROR_RANGE and the register gets the value in force back.
void checkSetting(uint8_t reg, uint16_t& inForce, uint16_t least, uint16_t most, bool zeroToo) {
  const uint16_t asked = busRead(reg);
  if (asked == inForce) {
    return;
  }
  if ((asked >= least && asked <= most) || (zeroToo && asked == 0)) {
    inForce = asked;
  } else {
    busWrite(reg, inForce);
    busRefuse(ERROR_RANGE);
  }
}

// Follow a running delivery: show its phase, finish it once the interrupt has made the last
// step, and stop it with a fault after the longest delivery time.
void watchDelivery() {
  if (pumpState != PumpState::ADVANCING && pumpState != PumpState::RETREATING) {
    return;
  }
  bool ended = false;
  PumpState phase = PumpState::IDLE;
  uint16_t forwardMade = 0;
  uint16_t backMade = 0;
  uint32_t lastedMs = 0;
  uint32_t startMs = 0;
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    ended = delivery.ended;
    phase = delivery.phase;
    forwardMade = delivery.forwardMade;
    backMade = delivery.madeSteps;
    lastedMs = delivery.lastedMs;
    startMs = delivery.startMs;
  }
  if (ended) {
    reportDelivery(forwardMade, backMade, lastedMs);
    movePosition(forwardMade, backMade);
    if (!movingBack) {
      (void)busServer().coilWrite(COIL_DELIVERED, 1);  // coil 1 exists, so this cannot fail
    }
    busCompleted();
    showState(PumpState::IDLE);
  } else if (millis() - startMs >= deliveryLimitDs * MS_PER_DS) {
    stopTimer();
    faulted = true;
    pumpState = PumpState::IDLE;
    busFault(ERROR_MAX_TIME);
  } else if (phase != pumpState && phase != PumpState::IDLE) {
    showState(phase);
  }
}

// Refuse the delivery in registers 0 to 4: clear them, count it and record the reason.
void refuseDelivery(uint16_t reason) {
  for (uint8_t reg = REG_STEPS_FORWARD; reg <= REG_PULSE_WIDTH_US; reg++) {
    busWrite(reg, 0);
  }
  busRefuse(reason);
}

// Take or refuse a delivery that the control program has written to registers 0 to 4.
// empty says that the slide is at the syringe-side sensor, button that a button moves the
// pump. A delivery never ends behind its start, so it is taken at the motor-side sensor too
// and the control program can move the slide off that sensor.
void takeDelivery(bool empty, bool button) {
  const uint16_t forward = busRead(REG_STEPS_FORWARD);
  if (forward == 0) {
    return;
  }
  const uint16_t back = busRead(REG_STEPS_BACK);
  const uint16_t speed = busRead(REG_SPEED);
  const uint16_t acceleration = busRead(REG_ACCELERATION);
  const uint16_t pulseUs = busRead(REG_PULSE_WIDTH_US);
  if (pumpState == PumpState::ADVANCING || pumpState == PumpState::RETREATING) {
    refuseDelivery(ERROR_BUSY);
  } else if (empty) {
    refuseDelivery(ERROR_PUMP_EMPTY);
  } else if (button) {
    refuseDelivery(ERROR_PUMP_BUTTON);
  } else if (back > forward || !valuesInRange(speed, acceleration, pulseUs)) {
    refuseDelivery(ERROR_RANGE);
  } else {
    for (uint8_t reg = REG_STEPS_FORWARD; reg <= REG_TIME_MS; reg++) {
      busWrite(reg, 0);
    }
    faulted = false;
    movingBack = false;
    busAccept();
    startMove(forward, back, speed, acceleration, pulseUs);
    showState(PumpState::ADVANCING);
  }
}

// Refuse the move back in registers 13 and 2 to 4: clear them, count it and record the reason.
void refuseBackward(uint16_t reason) {
  busWrite(REG_BACKWARD_STEPS, 0);
  for (uint8_t reg = REG_SPEED; reg <= REG_PULSE_WIDTH_US; reg++) {
    busWrite(reg, 0);
  }
  busRefuse(reason);
}

// Take or refuse a move back that the control program has written to register 13, after its
// speed, acceleration and pulse width in registers 2 to 4.
// limit says that the slide is at the motor-side sensor, button that a button moves the pump.
void takeBackward(bool limit, bool button) {
  const uint16_t steps = busRead(REG_BACKWARD_STEPS);
  if (steps == 0) {
    return;
  }
  const uint16_t speed = busRead(REG_SPEED);
  const uint16_t acceleration = busRead(REG_ACCELERATION);
  const uint16_t pulseUs = busRead(REG_PULSE_WIDTH_US);
  if (pumpState == PumpState::ADVANCING || pumpState == PumpState::RETREATING) {
    refuseBackward(ERROR_BUSY);
  } else if (limit) {
    refuseBackward(ERROR_PUMP_LIMIT);
  } else if (button) {
    refuseBackward(ERROR_PUMP_BUTTON);
  } else if (!valuesInRange(speed, acceleration, pulseUs)) {
    refuseBackward(ERROR_RANGE);
  } else {
    busWrite(REG_BACKWARD_STEPS, 0);
    for (uint8_t reg = REG_SPEED; reg <= REG_TIME_MS; reg++) {
      busWrite(reg, 0);
    }
    faulted = false;
    movingBack = true;
    busAccept();
    startMove(0, steps, speed, acceleration, pulseUs);
    showState(PumpState::RETREATING);
  }
}

// End a move back that has reached the motor-side sensor (limit is true): stop between two
// step pulses, with no ramp, and report it as completed with the steps it made. The slide is
// then at its reference, so the position becomes 0.
void endBackwardAtLimit(bool limit) {
  if (!movingBack || !limit || pumpState != PumpState::RETREATING) {
    return;
  }
  uint32_t startMs = 0;
  bool ended = false;
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    startMs = delivery.startMs;
    ended = delivery.ended;
  }
  if (ended) {
    return;  // it made its last step in this pass. watchDelivery() reports it
  }
  const uint32_t lastedMs = millis() - startMs;
  stopTimer();
  reportDelivery(0, busRead(REG_BACK_MADE), lastedMs);
  position = 0;
  referenced = true;
  busCompleted();
  showState(PumpState::IDLE);
}

// True if a delivery's speed (steps/s), acceleration (steps/s2) and pulse width (us) are
// all inside their limits. The step counts are checked by the caller.
bool valuesInRange(uint16_t speed, uint16_t acceleration, uint16_t pulseUs) {
  return speed >= SPEED_MIN && speed <= SPEED_MAX && acceleration >= ACCELERATION_MIN &&
         pulseUs >= PULSE_WIDTH_MIN_US && pulseUs <= PULSE_WIDTH_MAX_US;
}

// Start a move whose values were checked: forward and back in steps, speed in steps/s,
// acceleration in steps/s2, pulseUs in us. A forward of 0 makes the move back only, and back
// is then not 0. A delivery's move back takes its top speed and the wait before it from
// registers 17 and 18. Timer1 makes the first step 1 ms later.
// Call only while Timer1 stands still. Not for an interrupt.
void startMove(uint16_t forward, uint16_t back, uint16_t speed, uint16_t acceleration,
               uint16_t pulseUs) {
  const uint32_t cruiseTime = (TICKS_PER_S << TIME_SHIFT) / speed;
  const float firstTicks = FIRST_STEP_TICKS / sqrtf(static_cast<float>(acceleration));
  const uint32_t restTime =
      static_cast<uint32_t>(firstTicks * static_cast<float>(1UL << TIME_SHIFT));
  // If the top speed is reached at once there is no ramp, and the first step takes its time.
  const uint32_t firstTime = restTime < cruiseTime ? cruiseTime : restTime;
  const uint32_t backCruiseTime =
      retreatSpeed != RETREAT_SPEED_SAME ? (TICKS_PER_S << TIME_SHIFT) / retreatSpeed : cruiseTime;
  const uint32_t backFirstTime = restTime < backCruiseTime ? backCruiseTime : restTime;
  const uint32_t pauseTime =
      turnPauseMs != TURN_PAUSE_AUTO ? (turnPauseMs * TICKS_PER_MS) << TIME_SHIFT : backFirstTime;
  const uint16_t pulseTicks = (pulseUs + TICK_US - 1) / TICK_US;
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    delivery.phase = forward != 0 ? PumpState::ADVANCING : PumpState::RETREATING;
    delivery.ended = false;
    delivery.moveSteps = forward != 0 ? forward : back;
    delivery.madeSteps = 0;
    delivery.backSteps = forward != 0 ? back : 0;
    delivery.forwardMade = 0;
    delivery.rampSteps = 0;
    delivery.stepTime = firstTime;
    delivery.firstTime = firstTime;
    delivery.cruiseTime = cruiseTime;
    delivery.backFirstTime = backFirstTime;
    delivery.backCruiseTime = backCruiseTime;
    delivery.pauseTime = pauseTime;
    delivery.startMs = millis();
    delivery.lastedMs = 0;
    digitalWrite(DIRECTION_PIN, forward != 0 ? HIGH : LOW);
    // OCR1A is written with the timer in its normal mode, where the value is used at once.
    // The counter starts just past it, so the first pulse is the one at the next 0.
    TCCR1A = 0;
    TCCR1B = 0;
    OCR1A = pulseTicks - 1;
    ICR1 = LEAD_IN_TICKS;
    TCNT1 = pulseTicks;
    TCCR1A = TIMER_MODE_A;
    TIFR1 = _BV(OCF1A);  // forget a match from before
    TIMSK1 = _BV(OCIE1A);
    TCCR1B = TIMER_MODE_B | TIMER_CLOCK;
  }
}

// Stop Timer1 between two step pulses and give D9 back to the port, low. A pulse that has
// begun is first allowed to end, for PULSE_WIDTH_MAX_US at most, and is counted.
// Not for an interrupt. The steps made are then reported in registers 9 and 10.
void stopTimer() {
  uint16_t forwardMade = 0;
  uint16_t backMade = 0;
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    while ((PINB & STEP_BIT) != 0 && (TCCR1B & TIMER_CLOCK) != 0) {
    }
    TCCR1B = 0;
    TCCR1A = 0;
    TIMSK1 = 0;
    if ((TIFR1 & _BV(OCF1A)) != 0 && delivery.phase != PumpState::IDLE) {
      delivery.madeSteps = delivery.madeSteps + 1;  // its interrupt had not run yet
    }
    TIFR1 = _BV(OCF1A);
    if (delivery.phase == PumpState::ADVANCING) {
      forwardMade = delivery.madeSteps;
    } else {
      forwardMade = delivery.forwardMade;
      backMade = delivery.madeSteps;
    }
    delivery.phase = PumpState::IDLE;
    delivery.ended = false;
  }
  busWrite(REG_FORWARD_MADE, forwardMade);
  busWrite(REG_BACK_MADE, backMade);
  movePosition(forwardMade, backMade);
}

// Add the steps of a move that has ended to the position.
void movePosition(uint16_t forwardMade, uint16_t backMade) {
  position += static_cast<int32_t>(forwardMade) - static_cast<int32_t>(backMade);
}

// Show the position in registers 14 (low half) and 15 (high half).
void showPosition() {
  const uint32_t shown = static_cast<uint32_t>(position);
  busWrite(REG_POSITION_LOW, static_cast<uint16_t>(shown & 0xFFFF));
  busWrite(REG_POSITION_HIGH, static_cast<uint16_t>(shown >> 16));
}

// The saved travel in units of 16 steps, or 0 if none was saved or the cells do not match.
uint16_t loadTravel() {
  uint16_t cells[2];
  EEPROM.get(EEPROM_TRAVEL_ADDRESS, cells);
  return cells[1] == static_cast<uint16_t>(~cells[0]) ? cells[0] : 0;
}

// The slide has just reached the syringe-side sensor. If the position counts from the
// motor-side sensor, it is the travel: show it, and save it if it has changed. About 13 ms
// when it is saved.
void measureTravel() {
  const int32_t units = position / STEPS_PER_TRAVEL_UNIT;
  if (!referenced || units < 1 || units > UINT16_MAX) {
    return;
  }
  travel = static_cast<uint16_t>(units);
  busWrite(REG_TRAVEL, travel);
  const uint16_t cells[2] = {travel, static_cast<uint16_t>(~travel)};
  EEPROM.put(EEPROM_TRAVEL_ADDRESS, cells);  // put() writes only the cells that differ
}

// Write the result of a delivery that ran to its end: the steps made and its time in ms,
// split over registers 5 to 7 as in the old sketch.
void reportDelivery(uint16_t forwardMade, uint16_t backMade, uint32_t lastedMs) {
  busWrite(REG_FORWARD_MADE, forwardMade);
  busWrite(REG_BACK_MADE, backMade);
  busWrite(REG_TIME_10_S, static_cast<uint16_t>(lastedMs / MS_PER_10_S));
  busWrite(REG_TIME_100_MS, static_cast<uint16_t>((lastedMs % MS_PER_10_S) / MS_PER_100_MS));
  busWrite(REG_TIME_MS, static_cast<uint16_t>(lastedMs % MS_PER_100_MS));
}

// Keep register 11 at the longest step interrupt in us. A 0 written by the control program
// starts the measurement again.
void reportLongestStep() {
  static uint16_t shownUs = 0;  // the value this function wrote last
  uint16_t ticks = 0;
  const bool restart = shownUs != 0 && busRead(REG_LONGEST_STEP_US) == 0;
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    if (restart) {
      delivery.longestTicks = 0;
    }
    ticks = delivery.longestTicks;
  }
  const uint32_t us = static_cast<uint32_t>(ticks) * TICK_US;
  shownUs = us > COUNTER_MAX ? COUNTER_MAX : static_cast<uint16_t>(us);
  busWrite(REG_LONGEST_STEP_US, shownUs);
}

// Make a short group of steps at a fixed speed for a held button. halfUs is half the time
// of one step in us. It waits for the whole group, so it is used only while no delivery runs.
void buttonSteps(bool forward, uint8_t steps, uint16_t halfUs) {
  digitalWrite(DIRECTION_PIN, forward ? HIGH : LOW);
  for (uint8_t step = 0; step < steps; step++) {
    digitalWrite(STEP_PIN, HIGH);
    delayMicroseconds(halfUs);
    digitalWrite(STEP_PIN, LOW);
    delayMicroseconds(halfUs);
  }
  position += forward ? steps : -static_cast<int32_t>(steps);
}

// The red light: on at the motor-side sensor, flashing while the syringe is empty, else off.
// A held button that moves the slide away from a sensor switches the light off.
void setLight(bool limit, bool empty, bool forwardDown, bool backwardDown) {
  bool on = false;
  if (limit && !forwardDown) {
    on = true;
  } else if (empty && !backwardDown) {
    on = (millis() / FLASH_HALF_PERIOD_MS) % 2 == 0;
  }
  digitalWrite(RED_LIGHT_PIN, on ? HIGH : LOW);
}

// Runs once for each step, when Timer1 has ended the step pulse on D9. It counts the step
// and sets the time to the next one in ICR1, or turns the motor around after the last
// forward step, or stops the timer after the last step. One 32-bit division at most.
// Worst-case time: to be measured on a board, reported in register 11.
ISR(TIMER1_COMPA_vect) {
  const uint16_t made = delivery.madeSteps + 1;
  uint32_t stepTime = delivery.stepTime;
  uint16_t rampSteps = delivery.rampSteps;
  uint32_t wait = 0;  // time to the next step if it is not the step time
  delivery.madeSteps = made;
  if (made >= delivery.moveSteps) {
    if (delivery.phase == PumpState::ADVANCING && delivery.backSteps != 0) {
      PORTB &= static_cast<uint8_t>(~DIRECTION_BIT);
      delivery.phase = PumpState::RETREATING;
      delivery.forwardMade = made;
      delivery.moveSteps = delivery.backSteps;
      delivery.madeSteps = 0;
      rampSteps = 0;
      stepTime = delivery.backFirstTime;
      delivery.cruiseTime = delivery.backCruiseTime;
      wait = delivery.pauseTime;  // the pause before the first step back
    } else {
      TCCR1B = 0;
      TCCR1A = 0;
      TIMSK1 = 0;
      if (delivery.phase == PumpState::ADVANCING) {
        delivery.forwardMade = made;
        delivery.madeSteps = 0;
      }
      delivery.lastedMs = millis() - delivery.startMs;
      delivery.phase = PumpState::IDLE;
      delivery.ended = true;
      return;
    }
  } else if (delivery.moveSteps - made <= rampSteps) {
    // Slow down: the steps left are the steps needed to stop.
    stepTime += 2 * stepTime / (4UL * rampSteps - 1);
    rampSteps--;
    if (stepTime > STEP_TIME_MAX) {
      stepTime = STEP_TIME_MAX;
    }
  } else if (stepTime > delivery.cruiseTime) {
    // Speed up, to the top speed at most.
    rampSteps++;
    stepTime -= 2 * stepTime / (4UL * rampSteps + 1);
    if (stepTime < delivery.cruiseTime) {
      stepTime = delivery.cruiseTime;
    }
  }
  delivery.stepTime = stepTime;
  delivery.rampSteps = rampSteps;
  // ICR1 takes a new value at once. A top at or below the counter would be missed, and the
  // next step would come a whole turn of the counter late, so it is kept ahead of the counter.
  if (wait == 0) {
    wait = stepTime;
  }
  uint16_t top = static_cast<uint16_t>(wait >> TIME_SHIFT) - 1;
  const uint16_t counter = TCNT1;
  if (top < counter + TOP_MARGIN_TICKS) {
    top = counter + TOP_MARGIN_TICKS;
  }
  ICR1 = top;
  const uint16_t spent = TCNT1 - OCR1A;
  if (spent > delivery.longestTicks) {
    delivery.longestTicks = spent;
  }
}
