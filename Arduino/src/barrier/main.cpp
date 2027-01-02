// barrier: one barrier's linear actuator, through a BTS7960 motor driver. A stroke has the old
// sketch's shape: full power for the middle time, then the PWM down one value at a time,
// evenly over the ramp time, until just above a floor, then the end time at that power,
// against the end of the travel. A 1 kHz Timer2 interrupt times the stroke, so the board answers
// the bus while the barrier moves (Docs/firmware_common.md, section 7). Current sensing is built in
// and off until register 10 turns it on, so one build serves a board with and without the
// sensing circuit (hardware/barrier/schematic_current_sense.svg).
//
// Holding registers (20 to 37 are MazeBus's, listed in MazeBus.h):
//
//   Reg  Name         Written by  Unit  Range       Meaning
//   0    command      program           0 to 8      1 raise, 2 lower, 3 stop now, 5 set the
//                                                   cycle count from register 6, 6 and 7
//                                                   simulate a raise and a lowering with the
//                                                   built-in LED, 8 save registers 10 to 14.
//                                                   Back to 0 once read
//   1    max PWM      program           0 to 255    motor power of the middle time
//   2    middle time  program     ms    0 to 65535  time at the max PWM
//   3    ramp time    program     ms    0 to 65535  time from the max PWM down to the floor
//                                                   plus 1. Below 20 is refused if the max PWM
//                                                   is above the floor. Up to version 2 this
//                                                   was the time at each PWM value
//   4    end time     program     ms    0 to 65535  time at the last PWM value of the ramp
//   5    cycle count  board                         lowerings run to their end, low 16 bits.
//                                                   Kept in the EEPROM
//   6    new count    program           0 to 65535  the value for command 5
//   7    last stroke  board       ms                how long the last stroke or simulation
//                                                   lasted, also after a stop or a fault. 0
//                                                   from its start
//   8    current R    board       count 0 to 1023   the driver's R_IS on A0, smoothed
//   9    current L    board       count 0 to 1023   the driver's L_IS on A1, smoothed
//   10   sensing      program           0 to 1      1 lets the current end or stop a stroke.
//                                                   0, the start value, only shows it
//   11   fall         program     count 0 to 1023   from the ramp on, a current that falls by
//                                                   this much within 64 ms, for the hold time,
//                                                   ends the stroke as completed: the actuator
//                                                   has switched itself off at the end of its
//                                                   travel. 0 turns this check off
//   12   jam level    program     count 0 to 1023   a current at or above it for the hold time
//                                                   stops the stroke with the fault
//                                                   ERROR_BLOCKED. 0 turns this check off
//   13   hold time    program     ms    1 to 1000   see 11 and 12. 20 at first
//   14   blank time   program     ms    0 to 5000   the jam level is not checked for this long
//                                                   from the stroke's start. 150 at first
//   15   peak         board       count             the largest current of the last stroke
//   16   ended by     board                         how the last stroke or simulation ended:
//                                                   1 its time, 2 the fall, 3 a stop,
//                                                   4 the jam level, 5 the longest time
//   17   position     board                         0 not known, 1 up, 2 down (both shown by
//                                                   the fall of the current), 3 up and 4 down
//                                                   by the stroke's time only. 0 from a
//                                                   restart, during a stroke, and after a
//                                                   stop or a fault
//
// Current: A0 and then A1 are read once in every PWM period (2 ms), starting at the centre
// of the PWM's on-pulse. The driver reports the current only while its upper switch is on,
// so a reading taken there is the motor's current at any PWM value, and the circuit needs no
// filter for the PWM. Each pin is smoothed over about 8 readings (16 ms). A check uses the
// driven side's pin only, L_IS for a raise and R_IS for a lowering, because the other pin
// rests at a value of its own while the driver is on. The end of the travel is found without
// a fixed level: in the ramp and the end time the reading is compared with its highest value
// of the last 64 ms. The end time is the time-out of a stroke with no fall. A
// count is 5 V / 1024 at the pin. Registers 10 to 14
// hold from the next stroke. A change during a stroke is refused with ERROR_BUSY and a value
// out of range with ERROR_RANGE, and the register gets the value in force back. Command 8
// saves registers 10 to 14 in the EEPROM. A board with nothing saved starts with the sensing
// off, and so does one whose saved values are damaged.
//
// The floor is 100 for a raise and 70 for a lowering. The ramp's last value is the floor
// plus 1. With a max PWM at or below the floor a stroke is the middle time alone, as in the
// old sketch. A stroke lasts middle + ramp + end ms. One that would
// last longer than STROKE_LIMIT_MS is refused with ERROR_RANGE, and so is a max PWM above 255.
//
// Registers 1 to 4 keep what the program wrote. Only register 0 goes back to 0, as soon as
// the command is taken or refused. A command during a stroke is refused with ERROR_BUSY and
// is not kept. Stop is always accepted: the motor is switched off at once, and the stroke is
// not counted. An unknown command is refused with ERROR_UNKNOWN.
//
// State register (20): 0 idle, 1 raising, 2 lowering, 6 and 7 simulating, 100 fault.
// A fault (ERROR_MAX_TIME or ERROR_BLOCKED) stops the motor. The next accepted command
// clears it. The interrupt raises ERROR_MAX_TIME if a stroke is still running at
// STROKE_LIMIT_MS, which a stroke that was accepted cannot reach.
//
// EEPROM: addresses 0 to 3, the cycle count (int32_t), where the old sketch kept it
// (Arduino/legacy/ActuatorControl_Modbus_Maze.ino). One is added at the end of each
// lowering. Addresses 21 to 32, the saved sensing values: layout version, registers 10 to
// 14 (low byte first), and a check byte. The rest is MazeBus's.
// Timers: Timer1, 8-bit phase-correct PWM at 490 Hz on OC1A (D9) and OC1B (D10), as the old
// sketch had from analogWrite(). Its overflow interrupt, at the centre of the on-pulse,
// starts the conversion of A0, and the converter's interrupt takes the result and starts A1,
// so analogRead() is not used. Timer2, the 1 kHz interrupt.
// Pins: A0 R_IS and A1 L_IS, inputs, which float on a board with no sensing circuit.
// D10 RPWM, D9 LPWM, D8 R_EN, D7 L_EN, all low until a command. A raise puts the PWM
// on LPWM and a lowering on RPWM, with both enable pins high. The built-in LED shows the
// last simulation, and blinks if the bus did not start.

#include <Arduino.h>
#include <MazeBus.h>
#include <util/atomic.h>

// The Modbus ID of a board with no saved ID (MazeBus.h, register 37 sets and saves one).
#ifndef NODE_ID
#define NODE_ID 1
#endif

constexpr uint16_t FIRMWARE_VERSION = 4;

constexpr uint8_t REG_COMMAND = 0;
constexpr uint8_t REG_MAX_PWM = 1;
constexpr uint8_t REG_MIDDLE_MS = 2;
constexpr uint8_t REG_RAMP_MS = 3;
constexpr uint8_t REG_END_MS = 4;
constexpr uint8_t REG_CYCLE_COUNT = 5;
constexpr uint8_t REG_NEW_CYCLE_COUNT = 6;
constexpr uint8_t REG_LAST_STROKE_MS = 7;
constexpr uint8_t REG_CURRENT_R = 8;
constexpr uint8_t REG_CURRENT_L = 9;
constexpr uint8_t REG_SENSING = 10;
constexpr uint8_t REG_FALL = 11;
constexpr uint8_t REG_JAM_LEVEL = 12;
constexpr uint8_t REG_HOLD_MS = 13;
constexpr uint8_t REG_BLANK_MS = 14;
constexpr uint8_t REG_PEAK = 15;
constexpr uint8_t REG_ENDED_BY = 16;
constexpr uint8_t REG_POSITION = 17;

constexpr uint16_t POSITION_UNKNOWN = 0;
constexpr uint16_t POSITION_UP = 1;  // the fall of the current showed the limit switch
constexpr uint16_t POSITION_DOWN = 2;
constexpr uint16_t POSITION_UP_BY_TIME = 3;  // the stroke ran to the end of its time
constexpr uint16_t POSITION_DOWN_BY_TIME = 4;

constexpr uint16_t COMMAND_NONE = 0;
constexpr uint16_t COMMAND_RAISE = 1;
constexpr uint16_t COMMAND_LOWER = 2;
constexpr uint16_t COMMAND_STOP = 3;
constexpr uint16_t COMMAND_SET_CYCLE_COUNT = 5;
constexpr uint16_t COMMAND_SIMULATE_RAISE = 6;
constexpr uint16_t COMMAND_SIMULATE_LOWER = 7;
constexpr uint16_t COMMAND_SAVE_SENSING = 8;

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
// A shorter ramp is refused: a program that still sends the old step time would get a ramp
// of a few ms.
constexpr uint16_t RAMP_MS_MIN = 20;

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

// The analog converter: the 5 V pin as its reference, its interrupt on, and the slowest clock
// (125 kHz), so a conversion takes about 0.1 ms. Two of them fit in the shortest on-pulse of
// a ramp, 0.55 ms at a PWM value of 70.
constexpr uint8_t ADC_REFERENCE = _BV(REFS0);
constexpr uint8_t ADC_START =
    _BV(ADEN) | _BV(ADSC) | _BV(ADIE) | _BV(ADPS2) | _BV(ADPS1) | _BV(ADPS0);
constexpr uint8_t ADC_CHANNEL_MASK = 0x0F;
constexpr uint8_t CURRENT_CHANNELS = 2;  // A0 (R_IS) and A1 (L_IS)
constexpr uint8_t SMOOTH_SHIFT = 3;      // each reading is smoothed over 2^3 samples
// The fall check looks back over RECENT_COUNT x RECENT_STEP_MS = 64 ms.
constexpr uint8_t RECENT_COUNT = 8;
constexpr uint16_t RECENT_STEP_MS = 8;
constexpr uint16_t LEVEL_MAX = 1023;
constexpr uint16_t HOLD_MS_MIN = 1;
constexpr uint16_t HOLD_MS_MAX = 1000;
constexpr uint16_t BLANK_MS_MAX = 5000;

constexpr int EEPROM_CYCLES_ADDRESS = 0;
constexpr int32_t CYCLES_UNWRITTEN = -1;  // four cells that were never written
constexpr int EEPROM_SENSING_ADDRESS = 21;
constexpr uint8_t SENSING_LAYOUT = 2;  // 1 had an end level where the fall is
constexpr uint8_t SENSING_BYTES = 12;  // layout, five values of two bytes, check byte
constexpr uint32_t BLINK_HALF_PERIOD_MS = 250;

enum class Phase : uint8_t { IDLE, MIDDLE, RAMP, END, SIMULATE };
// How a stroke ended. The numbers are those of register 16.
enum class Outcome : uint8_t {
  NONE = 0,
  TIME = 1,
  CURRENT = 2,
  STOPPED = 3,
  BLOCKED = 4,
  MAX_TIME = 5
};

// The sensing values of registers 10 to 14.
struct Sensing {
  uint16_t on;        // 1 lets the current end or stop a stroke
  uint16_t fall;      // count, 0 for no check
  uint16_t jamLevel;  // count, 0 for no check
  uint16_t holdMs;    // how long a fall or the jam level must hold
  uint16_t blankMs;   // no jam check for this long from the stroke's start
};
constexpr Sensing SENSING_DEFAULTS = {0, 0, 0, 20, 150};

// One stroke, shared with the interrupt. loop() touches it only inside an atomic block.
struct Stroke {
  Phase phase;        // IDLE unless a stroke or a simulation runs
  Outcome outcome;    // set by the interrupt when it ends a stroke, NONE until then
  bool raising;       // the PWM is on LPWM (OC1A), else on RPWM (OC1B). Also a simulated raise
  uint8_t pwm;        // the PWM value on the pin
  uint8_t floorPwm;   // the ramp ends just above this value
  uint16_t middleMs;  // time at the max PWM. For a simulation: all of its time
  uint16_t rampMs;    // time from the max PWM down to the floor plus 1
  uint8_t span;       // PWM values the ramp goes down: the max PWM minus the floor
  uint16_t rampSum;   // the span added up every ms, less the ramp time for each value down
  uint16_t endMs;     // time at the ramp's last value
  uint16_t phaseMs;   // time spent in this phase, or at this PWM value of the ramp
  uint16_t lastedMs;  // time since the stroke started
  bool sensing;       // the current may end or stop this stroke
  uint16_t fall;      // the sensing values in force when the stroke started
  uint16_t jamLevel;
  uint16_t holdMs;
  uint16_t blankMs;
  uint16_t lowMs;   // time the current has been the fall value below its recent highest
  uint16_t highMs;  // time the current has been at or above the jam level
  uint16_t peak;    // the largest current of this stroke, count
  uint16_t recent[RECENT_COUNT];  // the driven side's reading, one kept every RECENT_STEP_MS
  uint8_t recentNext;             // where the next one goes
};

volatile Stroke stroke = {};  // phase IDLE, outcome NONE

// The smoothed readings, each the sum of about 2^SMOOTH_SHIFT samples. Written by the
// converter's interrupt only.
volatile uint16_t currentSum[CURRENT_CHANNELS] = {0, 0};

bool busStarted = false;
uint16_t running = COMMAND_NONE;     // the command of the stroke that runs, for register 20
int32_t cycles = 0;                  // the cycle count in force
Sensing sensing = SENSING_DEFAULTS;  // the sensing values in force

void motorOff();
void outputsSafe();
void startTick();
void blinkLed();
int32_t loadCycles();
void showCycles();
Sensing loadSensing();
void saveSensing();
void showSensing();
void showCurrent();
void takeSensing();
void watchStroke();
void takeCommand();
void stopStroke();
void takeStroke(uint16_t command);
void takeSimulation(uint16_t command);
void beginStroke(uint16_t command, Phase phase, uint8_t maxPwm, uint16_t middleMs, uint16_t rampMs,
                 uint16_t endMs);

void setup() {
  outputsSafe();
  busStarted = busBegin(NODE_ID, BOARD_BARRIER, FIRMWARE_VERSION);
  if (!busStarted) {
    return;
  }
  cycles = loadCycles();
  showCycles();
  sensing = loadSensing();
  showSensing();
  startTick();
}

void loop() {
  if (!busStarted) {
    blinkLed();
    return;
  }
  busUpdate();
  watchStroke();
  showCurrent();
  takeSensing();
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

// Start Timer2's interrupt, once every ms, and Timer1's overflow interrupt, which starts the
// current readings once in every PWM period.
void startTick() {
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    ADMUX = ADC_REFERENCE;
    TIMSK1 = _BV(TOIE1);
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

// The check byte of the saved sensing values: the complement of the sum of the other bytes.
static uint8_t sensingCheck(const uint8_t* bytes) {
  uint8_t sum = 0;
  for (uint8_t i = 0; i < SENSING_BYTES - 1; i++) {
    sum = static_cast<uint8_t>(sum + bytes[i]);
  }
  return static_cast<uint8_t>(~sum);
}

// True if every sensing value is in its range.
static bool sensingValid(const Sensing& values) {
  return values.on <= 1 && values.fall <= LEVEL_MAX && values.jamLevel <= LEVEL_MAX &&
         values.holdMs >= HOLD_MS_MIN && values.holdMs <= HOLD_MS_MAX &&
         values.blankMs <= BLANK_MS_MAX;
}

// Read the saved sensing values from the EEPROM. Cells that were never written, a wrong
// check byte or a value out of range give the defaults, with the sensing off.
Sensing loadSensing() {
  uint8_t bytes[SENSING_BYTES];
  EEPROM.get(EEPROM_SENSING_ADDRESS, bytes);
  if (bytes[0] != SENSING_LAYOUT || bytes[SENSING_BYTES - 1] != sensingCheck(bytes)) {
    return SENSING_DEFAULTS;
  }
  uint16_t words[5];
  for (uint8_t i = 0; i < 5; i++) {
    words[i] = static_cast<uint16_t>(bytes[1 + 2 * i] | (bytes[2 + 2 * i] << 8));
  }
  const Sensing stored = {words[0], words[1], words[2], words[3], words[4]};
  return sensingValid(stored) ? stored : SENSING_DEFAULTS;
}

// Save the sensing values in force. Takes up to about 41 ms, and only when no stroke runs.
void saveSensing() {
  const uint16_t words[5] = {sensing.on, sensing.fall, sensing.jamLevel, sensing.holdMs,
                             sensing.blankMs};
  uint8_t bytes[SENSING_BYTES];
  bytes[0] = SENSING_LAYOUT;
  for (uint8_t i = 0; i < 5; i++) {
    bytes[1 + 2 * i] = static_cast<uint8_t>(words[i] & 0xFF);
    bytes[2 + 2 * i] = static_cast<uint8_t>(words[i] >> 8);
  }
  bytes[SENSING_BYTES - 1] = sensingCheck(bytes);
  EEPROM.put(EEPROM_SENSING_ADDRESS, bytes);  // only the cells that change are written
}

// Show the sensing values in force in registers 10 to 14.
void showSensing() {
  busWrite(REG_SENSING, sensing.on);
  busWrite(REG_FALL, sensing.fall);
  busWrite(REG_JAM_LEVEL, sensing.jamLevel);
  busWrite(REG_HOLD_MS, sensing.holdMs);
  busWrite(REG_BLANK_MS, sensing.blankMs);
}

// Show the two smoothed readings in registers 8 and 9, with the sensing on or off.
void showCurrent() {
  uint16_t sums[CURRENT_CHANNELS];
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    sums[0] = currentSum[0];
    sums[1] = currentSum[1];
  }
  busWrite(REG_CURRENT_R, sums[0] >> SMOOTH_SHIFT);
  busWrite(REG_CURRENT_L, sums[1] >> SMOOTH_SHIFT);
}

// Take or refuse a change to registers 10 to 14. The values hold from the next stroke. A
// fault is not cleared and nothing is counted as accepted.
void takeSensing() {
  const Sensing asked = {busRead(REG_SENSING), busRead(REG_FALL), busRead(REG_JAM_LEVEL),
                         busRead(REG_HOLD_MS), busRead(REG_BLANK_MS)};
  if (asked.on == sensing.on && asked.fall == sensing.fall && asked.jamLevel == sensing.jamLevel &&
      asked.holdMs == sensing.holdMs && asked.blankMs == sensing.blankMs) {
    return;
  }
  if (running != COMMAND_NONE) {
    busRefuse(ERROR_BUSY);
  } else if (!sensingValid(asked)) {
    busRefuse(ERROR_RANGE);
  } else {
    sensing = asked;
  }
  showSensing();
}

// Finish a stroke that the interrupt has ended: report its time, its peak current and how
// it ended, count it, and count a cycle for a lowering. Record a fault if the interrupt
// stopped it at the jam level or at the longest time.
void watchStroke() {
  if (running == COMMAND_NONE) {
    return;
  }
  Outcome outcome = Outcome::NONE;
  uint16_t lastedMs = 0;
  uint16_t peak = 0;
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    outcome = stroke.outcome;
    lastedMs = stroke.lastedMs;
    peak = stroke.peak;
    stroke.outcome = Outcome::NONE;
  }
  if (outcome == Outcome::NONE) {
    return;
  }
  const uint16_t command = running;
  running = COMMAND_NONE;
  busWrite(REG_LAST_STROKE_MS, lastedMs);
  busWrite(REG_PEAK, peak);
  busWrite(REG_ENDED_BY, static_cast<uint16_t>(outcome));
  if (outcome == Outcome::MAX_TIME || outcome == Outcome::BLOCKED) {
    busFault(outcome == Outcome::BLOCKED ? ERROR_BLOCKED : ERROR_MAX_TIME);
    return;
  }
  busCompleted();
  busSetState(STATE_IDLE);
  const bool shown = outcome == Outcome::CURRENT;
  if (command == COMMAND_RAISE) {
    busWrite(REG_POSITION, shown ? POSITION_UP : POSITION_UP_BY_TIME);
  } else if (command == COMMAND_LOWER) {
    busWrite(REG_POSITION, shown ? POSITION_DOWN : POSITION_DOWN_BY_TIME);
  }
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
    case COMMAND_SAVE_SENSING:
      busAccept();
      saveSensing();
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
  uint16_t peak = 0;
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    motorOff();
    stroke.phase = Phase::IDLE;
    stroke.outcome = Outcome::NONE;
    lastedMs = stroke.lastedMs;
    peak = stroke.peak;
  }
  if (running != COMMAND_NONE) {
    busWrite(REG_LAST_STROKE_MS, lastedMs);
    busWrite(REG_PEAK, peak);
    busWrite(REG_ENDED_BY, static_cast<uint16_t>(Outcome::STOPPED));
  }
  if (running == COMMAND_RAISE || running == COMMAND_LOWER) {
    busWrite(REG_POSITION, POSITION_UNKNOWN);  // stopped somewhere on the way
  }
  running = COMMAND_NONE;
  busAccept();
  busSetState(STATE_IDLE);
}

// Take or refuse a raise or a lowering with the values in registers 1 to 4.
void takeStroke(uint16_t command) {
  const uint16_t maxPwm = busRead(REG_MAX_PWM);
  const uint16_t middleMs = busRead(REG_MIDDLE_MS);
  const uint16_t rampMs = busRead(REG_RAMP_MS);
  const uint16_t endMs = busRead(REG_END_MS);
  const uint8_t floorPwm = command == COMMAND_RAISE ? RAISE_FLOOR_PWM : LOWER_FLOOR_PWM;
  const bool ramps = maxPwm > floorPwm;
  // A ramp of a few ms is a jump to the floor.
  if (maxPwm > PWM_MAX || (ramps && rampMs < RAMP_MS_MIN)) {
    busRefuse(ERROR_RANGE);
    return;
  }
  uint32_t totalMs = middleMs;
  if (ramps) {
    totalMs += static_cast<uint32_t>(rampMs) + endMs;
  }
  if (totalMs > STROKE_LIMIT_MS) {
    busRefuse(ERROR_RANGE);
    return;
  }
  beginStroke(command, Phase::MIDDLE, static_cast<uint8_t>(maxPwm), middleMs, rampMs, endMs);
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
void beginStroke(uint16_t command, Phase phase, uint8_t maxPwm, uint16_t middleMs, uint16_t rampMs,
                 uint16_t endMs) {
  const bool raising = command == COMMAND_RAISE || command == COMMAND_SIMULATE_RAISE;
  busAccept();
  busWrite(REG_LAST_STROKE_MS, 0);
  if (phase == Phase::MIDDLE) {
    busWrite(REG_POSITION, POSITION_UNKNOWN);  // on the way, or left there by a fault
  }
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    stroke.raising = raising;
    stroke.pwm = maxPwm;
    stroke.floorPwm = raising ? RAISE_FLOOR_PWM : LOWER_FLOOR_PWM;
    stroke.middleMs = middleMs;
    stroke.rampMs = rampMs;
    stroke.span = maxPwm > stroke.floorPwm ? static_cast<uint8_t>(maxPwm - stroke.floorPwm) : 0;
    stroke.rampSum = 0;
    stroke.endMs = endMs;
    stroke.phaseMs = 0;
    stroke.lastedMs = 0;
    stroke.outcome = Outcome::NONE;
    stroke.sensing = sensing.on != 0;
    stroke.fall = sensing.fall;
    stroke.jamLevel = sensing.jamLevel;
    stroke.holdMs = sensing.holdMs;
    stroke.blankMs = sensing.blankMs;
    stroke.lowMs = 0;
    stroke.highMs = 0;
    stroke.peak = 0;
    stroke.recentNext = 0;
    for (uint8_t i = 0; i < RECENT_COUNT; i++) {
      stroke.recent[i] = 0;
    }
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
static inline void endStroke(Outcome outcome) {
  motorOff();
  stroke.phase = Phase::IDLE;
  stroke.outcome = outcome;
}

// Timer1 is at 0, the centre of the PWM's on-pulse: start the conversion of A0.
ISR(TIMER1_OVF_vect) {
  ADMUX = ADC_REFERENCE;
  ADCSRA = ADC_START;
}

// A conversion is done: take it into its pin's smoothed sum, and after A0 start A1.
ISR(ADC_vect) {
  const uint8_t channel = ADMUX & ADC_CHANNEL_MASK;
  if (channel >= CURRENT_CHANNELS) {
    return;
  }
  const uint16_t sum = currentSum[channel];
  currentSum[channel] = static_cast<uint16_t>(sum - (sum >> SMOOTH_SHIFT) + ADC);
  if (channel == 0) {
    ADMUX = static_cast<uint8_t>(ADC_REFERENCE | 1);
    ADCSRA = ADC_START;
  }
}

// From the interrupt, during a stroke with the motor on, with the driven side's reading: note
// the peak and keep the recent values. With the sensing on, stop the stroke at the jam level
// once the blank time is over, and in the ramp and the end time end it when the current has
// fallen.
static inline void checkCurrent() {
  const uint16_t level = currentSum[stroke.raising ? 1 : 0] >> SMOOTH_SHIFT;
  if (level > stroke.peak) {
    stroke.peak = level;
  }
  if (stroke.lastedMs % RECENT_STEP_MS == 0) {
    stroke.recent[stroke.recentNext] = level;
    stroke.recentNext = static_cast<uint8_t>((stroke.recentNext + 1) % RECENT_COUNT);
  }
  if (!stroke.sensing) {
    return;
  }
  if (stroke.jamLevel != 0 && stroke.lastedMs > stroke.blankMs && level >= stroke.jamLevel) {
    stroke.highMs++;
    if (stroke.highMs >= stroke.holdMs) {
      endStroke(Outcome::BLOCKED);
      return;
    }
  } else {
    stroke.highMs = 0;
  }
  if (stroke.fall == 0 || (stroke.phase != Phase::RAMP && stroke.phase != Phase::END)) {
    return;
  }
  uint16_t highest = 0;
  for (uint8_t i = 0; i < RECENT_COUNT; i++) {
    if (stroke.recent[i] > highest) {
      highest = stroke.recent[i];
    }
  }
  if (highest >= level && highest - level >= stroke.fall) {
    stroke.lowMs++;
    if (stroke.lowMs >= stroke.holdMs) {
      endStroke(Outcome::CURRENT);
    }
  } else {
    stroke.lowMs = 0;
  }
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
          endStroke(Outcome::TIME);  // the old sketch had no ramp and no end time here
        }
      }
      break;
    case Phase::RAMP:  // the PWM down evenly over the ramp time, to the floor plus 1
      stroke.rampSum += stroke.span;
      while (stroke.rampSum >= stroke.rampMs && stroke.pwm > stroke.floorPwm) {
        stroke.rampSum -= stroke.rampMs;
        stroke.pwm--;
      }
      if (stroke.pwm > stroke.floorPwm) {
        if (stroke.raising) {
          OCR1A = stroke.pwm;
        } else {
          OCR1B = stroke.pwm;
        }
      } else if (stroke.endMs == 0) {
        endStroke(Outcome::TIME);
      } else {
        // The end time runs at the floor plus 1, also after a ms that took two values down.
        if (stroke.raising) {
          OCR1A = static_cast<uint8_t>(stroke.floorPwm + 1);
        } else {
          OCR1B = static_cast<uint8_t>(stroke.floorPwm + 1);
        }
        stroke.phaseMs = 0;
        stroke.phase = Phase::END;
      }
      break;
    case Phase::END:  // the ramp's last value, against the end of the travel
      if (stroke.phaseMs >= stroke.endMs) {
        endStroke(Outcome::TIME);
      }
      break;
    case Phase::SIMULATE:
      if (stroke.phaseMs >= stroke.middleMs) {
        digitalWrite(LED_BUILTIN, stroke.raising ? HIGH : LOW);
        endStroke(Outcome::TIME);
      }
      break;
    default:
      endStroke(Outcome::MAX_TIME);
      break;
  }
  if (stroke.phase != Phase::IDLE && stroke.phase != Phase::SIMULATE) {
    checkCurrent();
  }
  if (stroke.phase != Phase::IDLE && stroke.lastedMs >= STROKE_LIMIT_MS) {
    endStroke(Outcome::MAX_TIME);
  }
}
