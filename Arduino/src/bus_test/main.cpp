// bus_test: a board with no hardware of its own, to prove lib/MazeBus/MazeBus.h on one Nano
// with an RS-485 converter (Docs/firmware_common.md, section 8). It stands in for a real
// board: it takes commands, runs a timed action that moves nothing, refuses and faults.
//
// Holding registers (20 to 35 are MazeBus's, listed in MazeBus.h):
//
//   Reg  Name           Written by  Unit  Range       Meaning
//   0    command        program           0 to 4      COMMAND_ code, back to 0 once read
//   1    duration       program     ms    1 to 10000  length of the timed action
//   2    D2             board             0 to 3      bit 0: D2 is an output. bit 1: D2 is high
//   3    longest pass   board       ms                longest time between two passes of
//                                                     loop(). Write 0 to start again.
//
// State register (20): 0 idle, 1 timed action running, 100 fault.
// EEPROM: the restart count and the saved settings only (MazeBus.h). Timers: none. Pins: the
// built-in LED, which blinks only if the bus did not start.

#include <Arduino.h>
#include <MazeBus.h>

// The Modbus ID of a board with no saved ID (MazeBus.h, register 37 sets and saves one).
// The maze uses 1 to 21.
#ifndef NODE_ID
#define NODE_ID 1
#endif

constexpr uint16_t FIRMWARE_VERSION = 3;

constexpr uint8_t REG_COMMAND = 0;
constexpr uint8_t REG_DURATION_MS = 1;
constexpr uint8_t REG_D2 = 2;
constexpr uint8_t REG_LONGEST_PASS_MS = 3;

constexpr uint16_t COMMAND_NONE = 0;
constexpr uint16_t COMMAND_INSTANT = 1;  // an action that is complete at once
constexpr uint16_t COMMAND_TIMED = 2;    // an action that lasts for the duration register
constexpr uint16_t COMMAND_FAULT = 3;    // act as if an action hit its maximum time
constexpr uint16_t COMMAND_STOP = 4;     // end the timed action. Always accepted.

constexpr uint16_t DURATION_MIN_MS = 1;
constexpr uint16_t DURATION_MAX_MS = 10000;
constexpr uint16_t PASS_MAX_MS = 0xFFFF;
constexpr uint32_t BLINK_HALF_PERIOD_MS = 250;
constexpr uint8_t D2_IS_OUTPUT = 0x01;
constexpr uint8_t D2_IS_HIGH = 0x02;

enum class TestState : uint16_t { IDLE = STATE_IDLE, TIMED = 1 };

bool busStarted = false;
TestState testState = TestState::IDLE;
uint32_t actionStartMs = 0;
uint32_t actionDurationMs = 0;
uint32_t lastPassMs = 0;

void blinkLed();
void measurePass();
void takeCommand();
void startTimedAction();
void finishAction();
void reportD2();

void setup() {
  busStarted = busBegin(NODE_ID, BOARD_TEST, FIRMWARE_VERSION);
  if (!busStarted) {
    pinMode(LED_BUILTIN, OUTPUT);
  }
  lastPassMs = millis();
}

void loop() {
  if (!busStarted) {
    blinkLed();
    return;
  }
  busUpdate();
  measurePass();
  takeCommand();
  finishAction();
  reportD2();
}

// Blink the built-in LED to show that the bus did not start.
void blinkLed() {
  digitalWrite(LED_BUILTIN, (millis() / BLINK_HALF_PERIOD_MS) % 2 == 0 ? HIGH : LOW);
}

// Keep the longest time between two passes of loop(), in ms, in its register. It shows how
// long busUpdate() can hold the loop. The program writes 0 to start a new measurement.
void measurePass() {
  const uint32_t nowMs = millis();
  uint32_t passMs = nowMs - lastPassMs;
  lastPassMs = nowMs;
  if (passMs > PASS_MAX_MS) {
    passMs = PASS_MAX_MS;
  }
  if (passMs > busRead(REG_LONGEST_PASS_MS)) {
    busWrite(REG_LONGEST_PASS_MS, static_cast<uint16_t>(passMs));
  }
}

// Take or refuse a command from the command register.
void takeCommand() {
  const uint16_t command = busRead(REG_COMMAND);
  if (command == COMMAND_NONE) {
    return;
  }
  busWrite(REG_COMMAND, COMMAND_NONE);
  if (command == COMMAND_STOP) {
    busAccept();
    testState = TestState::IDLE;
    busSetState(STATE_IDLE);
    return;
  }
  if (testState != TestState::IDLE) {
    busRefuse(ERROR_BUSY);
    return;
  }
  switch (command) {
    case COMMAND_INSTANT:
      busAccept();
      busCompleted();
      break;
    case COMMAND_TIMED:
      startTimedAction();
      break;
    case COMMAND_FAULT:
      busAccept();
      busFault(ERROR_MAX_TIME);
      break;
    default:
      busRefuse(ERROR_UNKNOWN);
      break;
  }
}

// Start the timed action, or refuse a duration outside 1 to 10000 ms.
void startTimedAction() {
  const uint16_t durationMs = busRead(REG_DURATION_MS);
  if (durationMs < DURATION_MIN_MS || durationMs > DURATION_MAX_MS) {
    busRefuse(ERROR_RANGE);
    return;
  }
  busAccept();
  actionStartMs = millis();
  actionDurationMs = durationMs;
  testState = TestState::TIMED;
  busSetState(static_cast<uint16_t>(TestState::TIMED));
}

// End the timed action once its duration has passed, and count it.
void finishAction() {
  switch (testState) {
    case TestState::TIMED:
      if (millis() - actionStartMs >= actionDurationMs) {
        testState = TestState::IDLE;
        busSetState(STATE_IDLE);
        busCompleted();
      }
      break;
    case TestState::IDLE:
    default:
      break;
  }
}

// Report whether D2 is an output and whether it is high, read from the processor's port
// registers. A released D2 is an input: bit 0 is 0.
void reportD2() {
  uint8_t d2 = 0;
  if (bitRead(DDRD, DDD2) != 0) {
    d2 |= D2_IS_OUTPUT;
  }
  if (bitRead(PIND, PIND2) != 0) {
    d2 |= D2_IS_HIGH;
  }
  busWrite(REG_D2, d2);
}
