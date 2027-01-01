// barrier: one barrier's linear actuator, through a BTS7960 motor driver. A stroke is the old
// sketch's, step for step: full power for the middle time, then one PWM step down for every
// deceleration step until just above a floor, then the end time at that power, against the
// end of the travel. A 1 kHz Timer2 interrupt times the stroke, so the board answers the bus
// while the barrier moves (Docs/firmware_common.md, section 7). There is no current sensing
// yet: the stroke is timed only.
//
// Holding registers (20 to 37 are MazeBus's, listed in MazeBus.h):
//
//   Reg  Name         Written by  Unit  Range       Meaning
//   0    command      program           0 to 7      1 raise, 2 lower, 3 stop now, 5 set the
//                                                   cycle count from register 6, 6 and 7
//                                                   simulate a raise and a lowering with the
//                                                   built-in LED. Back to 0 once read
//   1    max PWM      program           0 to 255    motor power of the middle time
//   2    middle time  program     ms    0 to 65535  time at the max PWM
//   3    decel step   program     ms    0 to 65535  time at each PWM value of the ramp. 0 is
//                                                   refused if the max PWM is above the floor
//   4    end time     program     ms    0 to 65535  time at the last PWM value of the ramp
//   5    cycle count  board                         lowerings run to their end, low 16 bits.
//                                                   Kept in the EEPROM
//   6    new count    program           0 to 65535  the value for command 5
//   7    last stroke  board       ms                how long the last stroke or simulation
//                                                   lasted, also after a stop or a fault. 0
//                                                   from its start
//
// The floor is 100 for a raise and 70 for a lowering. The ramp's last value is the floor
// plus 1. With a max PWM at or below the floor a stroke is the middle time alone, as in the
// old sketch. A stroke lasts middle + (max PWM - floor) x decel step + end ms. One that would
// last longer than STROKE_LIMIT_MS is refused with ERROR_RANGE, and so is a max PWM above 255.
//
// Registers 1 to 4 keep what the program wrote. Only register 0 goes back to 0, as soon as
// the command is taken or refused. A command during a stroke is refused with ERROR_BUSY and
// is not kept. Stop is always accepted: the motor is switched off at once, and the stroke is
// not counted. An unknown command is refused with ERROR_UNKNOWN.
//
// State register (20): 0 idle, 1 raising, 2 lowering, 6 and 7 simulating, 100 fault.
// A fault (ERROR_MAX_TIME) stops the motor. The next accepted command clears it. The
// interrupt raises it if a stroke is still running at STROKE_LIMIT_MS, which a stroke that
// was accepted cannot reach.
//
// EEPROM: addresses 0 to 3, the cycle count (int32_t), where the old sketch kept it
// (Arduino/legacy/ActuatorControl_Modbus_Maze.ino). One is added at the end of each
// lowering. The rest is MazeBus's.
// Timers: Timer1, 8-bit phase-correct PWM at 490 Hz on OC1A (D9) and OC1B (D10), as the old
// sketch had from analogWrite(). Timer2, the 1 kHz interrupt.
// Pins: D10 RPWM, D9 LPWM, D8 R_EN, D7 L_EN, all low until a command. A raise puts the PWM
// on LPWM and a lowering on RPWM, with both enable pins high. The built-in LED shows the
// last simulation, and blinks if the bus did not start.

#include <Arduino.h>
#include <MazeBus.h>
#include <util/atomic.h>

// The Modbus ID of a board with no saved ID (MazeBus.h, register 37 sets and saves one).
#ifndef NODE_ID
#define NODE_ID 1
#endif

constexpr uint16_t FIRMWARE_VERSION = 1;

constexpr uint8_t REG_COMMAND = 0;
constexpr uint8_t REG_MAX_PWM = 1;
constexpr uint8_t REG_MIDDLE_MS = 2;
constexpr uint8_t REG_DECEL_STEP_MS = 3;
constexpr uint8_t REG_END_MS = 4;
constexpr uint8_t REG_CYCLE_COUNT = 5;
constexpr uint8_t REG_NEW_CYCLE_COUNT = 6;
constexpr uint8_t REG_LAST_STROKE_MS = 7;

constexpr uint16_t COMMAND_NONE = 0;
constexpr uint16_t COMMAND_RAISE = 1;
constexpr uint16_t COMMAND_LOWER = 2;
constexpr uint16_t COMMAND_STOP = 3;
constexpr uint16_t COMMAND_SET_CYCLE_COUNT = 5;
constexpr uint16_t COMMAND_SIMULATE_RAISE = 6;
constexpr uint16_t COMMAND_SIMULATE_LOWER = 7;

constexpr uint8_t RPWM_PIN = 10;  // OC1B, the PWM of a lowering
constexpr uint8_t LPWM_PIN = 9;   // OC1A, the PWM of a raise
constexpr uint8_t R_EN_PIN = 8;
constexpr uint8_t L_EN_PIN = 7;
constexpr uint8_t OUTPUT_PINS[] = {L_EN_PIN, R_EN_PIN, LPWM_PIN, RPWM_PIN, LED_BUILTIN};

constexpr uint16_t PWM_OFF = 0;
constexpr uint16_t PWM_MAX = 255;
// The ramp stops just above these values (the old sketch's).
constexpr uint8_t RAISE_FLOOR_PWM = 100;
constexpr uint8_t LOWER_FLOOR_PWM = 70;

// The longest stroke the board will run. Provisional until the bench measurements
// (Docs/firmware_standard.md, section 12).
constexpr uint16_t STROKE_LIMIT_MS = 10000;

// Timer1 as the Arduino core sets it for analogWrite(): 8-bit phase-correct PWM, prescaler
// 64, 16 MHz / 64 / 510 = 490 Hz, with both outputs on the pins. A compare value of 0 keeps
// a pin at 0 V and 255 keeps it on.
constexpr uint8_t PWM_MODE_A = _BV(COM1A1) | _BV(COM1B1) | _BV(WGM10);
constexpr uint8_t PWM_MODE_B = _BV(CS11) | _BV(CS10);
// Timer2 counts to its compare value and starts again: 16 MHz / 64 / 250 = 1 kHz.
constexpr uint8_t TICK_MODE_A = _BV(WGM21);
constexpr uint8_t TICK_MODE_B = _BV(CS22);
constexpr uint8_t TICK_TOP = 249;

constexpr int EEPROM_CYCLES_ADDRESS = 0;
constexpr int32_t CYCLES_UNWRITTEN = -1;  // four cells that were never written
constexpr uint32_t BLINK_HALF_PERIOD_MS = 250;

enum class Phase : uint8_t { IDLE, MIDDLE, RAMP, END, SIMULATE };

// One stroke, shared with the interrupt. loop() touches it only inside an atomic block.
struct Stroke {
  Phase phase;        // IDLE unless a stroke or a simulation runs
  bool ended;         // set by the interrupt when a stroke has run to its end
  bool timedOut;      // set by the interrupt when it stopped a stroke at STROKE_LIMIT_MS
  bool raising;       // the PWM is on LPWM (OC1A), else on RPWM (OC1B). Also a simulated raise
  uint8_t pwm;        // the PWM value on the pin
  uint8_t floorPwm;   // the ramp ends just above this value
  uint16_t middleMs;  // time at the max PWM. For a simulation: all of its time
  uint16_t stepMs;    // time at each PWM value of the ramp
  uint16_t endMs;     // time at the ramp's last value
  uint16_t phaseMs;   // time spent in this phase, or at this PWM value of the ramp
  uint16_t lastedMs;  // time since the stroke started
};

volatile Stroke stroke = {Phase::IDLE, false, false, false, 0, 0, 0, 0, 0, 0, 0};

bool busStarted = false;
uint16_t running = COMMAND_NONE;  // the command of the stroke that runs, for register 20
int32_t cycles = 0;               // the cycle count in force

void motorOff();
void outputsSafe();
void startTick();
void blinkLed();
int32_t loadCycles();
void showCycles();
void watchStroke();
void takeCommand();
void stopStroke();
void takeStroke(uint16_t command);
void takeSimulation(uint16_t command);
void beginStroke(uint16_t command, Phase phase, uint8_t maxPwm, uint16_t middleMs, uint16_t stepMs,
                 uint16_t endMs);

void setup() {
  outputsSafe();
  busStarted = busBegin(NODE_ID, BOARD_BARRIER, FIRMWARE_VERSION);
  if (!busStarted) {
    return;
  }
  cycles = loadCycles();
  showCycles();
  startTick();
}

void loop() {
  if (!busStarted) {
    blinkLed();
    return;
  }
  busUpdate();
  watchStroke();
  takeCommand();
}

// Switch the motor off: no PWM on either input and both halves of the driver disabled, so
// the motor coasts. May be called from the interrupt.
void motorOff() {
  OCR1A = PWM_OFF;
  OCR1B = PWM_OFF;
  digitalWrite(L_EN_PIN, LOW);
  digitalWrite(R_EN_PIN, LOW);
}

// Put every output in its safe state, the motor off, and start Timer1's PWM with both
// compare values at 0. The pins are low before they become outputs.
void outputsSafe() {
  for (const uint8_t pin : OUTPUT_PINS) {
    digitalWrite(pin, LOW);
    pinMode(pin, OUTPUT);
  }
  motorOff();
  TCCR1A = PWM_MODE_A;
  TCCR1B = PWM_MODE_B;
}

// Start Timer2's interrupt, once every ms.
void startTick() {
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    TCCR2A = TICK_MODE_A;
    TCCR2B = TICK_MODE_B;
    OCR2A = TICK_TOP;
    TCNT2 = 0;
    TIMSK2 = _BV(OCIE2A);
  }
}

// Blink the built-in LED to show that the bus did not start.
void blinkLed() {
  digitalWrite(LED_BUILTIN, (millis() / BLINK_HALF_PERIOD_MS) % 2 == 0 ? HIGH : LOW);
}

// Read the cycle count from the EEPROM. Cells that were never written count as 0.
int32_t loadCycles() {
  int32_t stored = 0;
  EEPROM.get(EEPROM_CYCLES_ADDRESS, stored);
  return stored == CYCLES_UNWRITTEN ? 0 : stored;
}

// Show the low 16 bits of the cycle count in register 5, as the old sketch did.
void showCycles() { busWrite(REG_CYCLE_COUNT, static_cast<uint16_t>(cycles)); }

// Finish a stroke that the interrupt has ended: report its time, count it, and count a
// cycle for a lowering. Record a fault if the interrupt stopped it at the longest time.
void watchStroke() {
  if (running == COMMAND_NONE) {
    return;
  }
  bool ended = false;
  bool timedOut = false;
  uint16_t lastedMs = 0;
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    ended = stroke.ended;
    timedOut = stroke.timedOut;
    lastedMs = stroke.lastedMs;
    stroke.ended = false;
    stroke.timedOut = false;
  }
  if (!ended && !timedOut) {
    return;
  }
  const uint16_t command = running;
  running = COMMAND_NONE;
  busWrite(REG_LAST_STROKE_MS, lastedMs);
  if (timedOut) {
    busFault(ERROR_MAX_TIME);
    return;
  }
  busCompleted();
  busSetState(STATE_IDLE);
  if (command == COMMAND_LOWER) {  // one cycle for each lowering, as before
    cycles++;
    EEPROM.put(EEPROM_CYCLES_ADDRESS, cycles);  // only the cells that change are written
    showCycles();
  }
}

// Take or refuse the command in register 0.
void takeCommand() {
  const uint16_t command = busRead(REG_COMMAND);
  if (command == COMMAND_NONE) {
    return;
  }
  busWrite(REG_COMMAND, COMMAND_NONE);
  if (command == COMMAND_STOP) {
    stopStroke();
    return;
  }
  if (running != COMMAND_NONE) {
    busRefuse(ERROR_BUSY);
    return;
  }
  switch (command) {
    case COMMAND_RAISE:
    case COMMAND_LOWER:
      takeStroke(command);
      break;
    case COMMAND_SIMULATE_RAISE:
    case COMMAND_SIMULATE_LOWER:
      takeSimulation(command);
      break;
    case COMMAND_SET_CYCLE_COUNT:
      busAccept();
      cycles = busRead(REG_NEW_CYCLE_COUNT);
      EEPROM.put(EEPROM_CYCLES_ADDRESS, cycles);
      showCycles();
      break;
    default:
      busRefuse(ERROR_UNKNOWN);
      break;
  }
}

// Take a stop command: switch the motor off at once and end the stroke. The stroke is not
// counted. Accepted in every state.
void stopStroke() {
  uint16_t lastedMs = 0;
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    motorOff();
    stroke.phase = Phase::IDLE;
    stroke.ended = false;
    stroke.timedOut = false;
    lastedMs = stroke.lastedMs;
  }
  if (running != COMMAND_NONE) {
    busWrite(REG_LAST_STROKE_MS, lastedMs);
  }
  running = COMMAND_NONE;
  busAccept();
  busSetState(STATE_IDLE);
}

// Take or refuse a raise or a lowering with the values in registers 1 to 4.
void takeStroke(uint16_t command) {
  const uint16_t maxPwm = busRead(REG_MAX_PWM);
  const uint16_t middleMs = busRead(REG_MIDDLE_MS);
  const uint16_t stepMs = busRead(REG_DECEL_STEP_MS);
  const uint16_t endMs = busRead(REG_END_MS);
  const uint8_t floorPwm = command == COMMAND_RAISE ? RAISE_FLOOR_PWM : LOWER_FLOOR_PWM;
  const bool ramps = maxPwm > floorPwm;
  // A ramp with a step of 0 ms would have no length, so the motor would jump to the floor.
  if (maxPwm > PWM_MAX || (ramps && stepMs == 0)) {
    busRefuse(ERROR_RANGE);
    return;
  }
  uint32_t totalMs = middleMs;
  if (ramps) {
    totalMs += static_cast<uint32_t>(maxPwm - floorPwm) * stepMs + endMs;
  }
  if (totalMs > STROKE_LIMIT_MS) {
    busRefuse(ERROR_RANGE);
    return;
  }
  beginStroke(command, Phase::MIDDLE, static_cast<uint8_t>(maxPwm), middleMs, stepMs, endMs);
}

// Take or refuse a simulation: the board waits for the middle time plus the end time in
// registers 2 and 4, with the motor off, and then sets the built-in LED.
void takeSimulation(uint16_t command) {
  const uint32_t totalMs = static_cast<uint32_t>(busRead(REG_MIDDLE_MS)) + busRead(REG_END_MS);
  if (totalMs > STROKE_LIMIT_MS) {
    busRefuse(ERROR_RANGE);
    return;
  }
  beginStroke(command, Phase::SIMULATE, PWM_OFF, static_cast<uint16_t>(totalMs), 0, 0);
}

// Hand a checked stroke or simulation to the interrupt and start the motor (times in ms).
// The first tick comes a full ms later, because Timer2 starts again from 0.
void beginStroke(uint16_t command, Phase phase, uint8_t maxPwm, uint16_t middleMs, uint16_t stepMs,
                 uint16_t endMs) {
  const bool raising = command == COMMAND_RAISE || command == COMMAND_SIMULATE_RAISE;
  busAccept();
  busWrite(REG_LAST_STROKE_MS, 0);
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    stroke.raising = raising;
    stroke.pwm = maxPwm;
    stroke.floorPwm = raising ? RAISE_FLOOR_PWM : LOWER_FLOOR_PWM;
    stroke.middleMs = middleMs;
    stroke.stepMs = stepMs;
    stroke.endMs = endMs;
    stroke.phaseMs = 0;
    stroke.lastedMs = 0;
    stroke.ended = false;
    stroke.timedOut = false;
    if (phase == Phase::MIDDLE) {
      OCR1A = raising ? maxPwm : PWM_OFF;
      OCR1B = raising ? PWM_OFF : maxPwm;
      digitalWrite(R_EN_PIN, HIGH);
      digitalWrite(L_EN_PIN, HIGH);
    }
    TCNT2 = 0;
    stroke.phase = phase;
  }
  running = command;
  busSetState(command);
}

// End the stroke that runs, from the interrupt: the motor off, and a mark for loop().
static inline void endStroke(bool timedOut) {
  motorOff();
  stroke.phase = Phase::IDLE;
  stroke.ended = !timedOut;
  stroke.timedOut = timedOut;
}

// Every ms: move the stroke that runs one ms on.
ISR(TIMER2_COMPA_vect) {
  if (stroke.phase == Phase::IDLE) {
    return;
  }
  stroke.lastedMs++;
  stroke.phaseMs++;
  switch (stroke.phase) {
    case Phase::MIDDLE:  // the max PWM
      if (stroke.phaseMs >= stroke.middleMs) {
        stroke.phaseMs = 0;
        if (stroke.pwm > stroke.floorPwm) {
          stroke.phase = Phase::RAMP;
        } else {
          endStroke(false);  // the old sketch had no ramp and no end time here
        }
      }
      break;
    case Phase::RAMP:  // one PWM value down after every step time, to the floor plus 1
      if (stroke.phaseMs >= stroke.stepMs) {
        stroke.phaseMs = 0;
        stroke.pwm--;
        if (stroke.pwm > stroke.floorPwm) {
          if (stroke.raising) {
            OCR1A = stroke.pwm;
          } else {
            OCR1B = stroke.pwm;
          }
        } else if (stroke.endMs == 0) {
          endStroke(false);
        } else {
          stroke.phase = Phase::END;
        }
      }
      break;
    case Phase::END:  // the ramp's last value, against the end of the travel
      if (stroke.phaseMs >= stroke.endMs) {
        endStroke(false);
      }
      break;
    case Phase::SIMULATE:
      if (stroke.phaseMs >= stroke.middleMs) {
        digitalWrite(LED_BUILTIN, stroke.raising ? HIGH : LOW);
        endStroke(false);
      }
      break;
    default:
      endStroke(true);
      break;
  }
  if (stroke.phase != Phase::IDLE && stroke.lastedMs >= STROKE_LIMIT_MS) {
    endStroke(true);
  }
}
