// MazeBus.h: the Modbus RTU bus code that every maze board uses.
//
// It starts the bus with short receive time-outs, keeps the status registers that mean the
// same on every board, lets the control program change the time-outs, and counts restarts in
// the EEPROM. Docs/firmware_common.md is the agreement this file implements.
//
// Holding registers (0 to 19 belong to the board's own sketch):
//
//   Reg  Name              Written by  Unit  Meaning
//   20   state             board             0 idle, 1 to 99 busy (the sketch's), 100 fault
//   21   completed         board             actions finished since power-up, stops at 65535
//   22   refused           board             commands refused since power-up, stops at 65535
//   23   last error        board             ERROR_ code, 0 if the last command was accepted
//   24   restarts          board             power-ups and resets, kept in the EEPROM
//   25   version           board             firmware version of the sketch
//   26   uptime, low half  board       s     seconds since power-up
//   27   uptime, high half board       s
//   28   board type        board             BOARD_ code
//   29   response time-out program     ms    40 to 500, starts at 50
//   30   byte time-out     program     ms    5 to 500, starts at 10
//   31   stream time-out   program     ms    5 to 1000, starts at 10
//
// EEPROM: addresses 4 and 5 hold the restart count (uint16_t). Addresses 0 to 3 are the
// barrier's cycle count and are not touched here.
//
// Pins: D0 and D1 (Serial). D2 is released. Timers: none. Time comes from millis() only.
//
// Why the time-outs are short (Docs/rig_facts.md, section 1.5): the library reads a frame by
// counting bytes. With its defaults a board ignores the bus for 500 ms after a request that
// another board does not answer, and for up to 2 s after a frame with bytes missing.
//
// busUpdate() can take as long as the response time-out. After a complete request to another
// board the library waits inside poll() for that board's answer. A sketch must not rely on
// loop() for the timing of a motion.
//
// Include this file from one source file only. It holds the bus's state.
// No function here may be called from an interrupt.

#ifndef MAZE_BUS_H
#define MAZE_BUS_H

#include <Arduino.h>
#include <ArduinoRS485.h>
#include <EEPROM.h>
#include <ModbusRTUServer.h>
#include <libmodbus/modbus.h>

// The bus.
constexpr uint32_t BUS_BAUD = 9600;
constexpr int BUS_TX_PIN = 1;
constexpr int BUS_NO_PIN = -1;  // the converter switches direction by itself
constexpr uint8_t BUS_REGISTER_COUNT = 32;

// Status and time-out registers.
constexpr uint8_t REG_STATE = 20;
constexpr uint8_t REG_COMPLETED = 21;
constexpr uint8_t REG_REFUSED = 22;
constexpr uint8_t REG_LAST_ERROR = 23;
constexpr uint8_t REG_RESTARTS = 24;
constexpr uint8_t REG_VERSION = 25;
constexpr uint8_t REG_UPTIME_LOW_S = 26;
constexpr uint8_t REG_UPTIME_HIGH_S = 27;
constexpr uint8_t REG_BOARD_TYPE = 28;
constexpr uint8_t REG_RESPONSE_TIMEOUT_MS = 29;
constexpr uint8_t REG_BYTE_TIMEOUT_MS = 30;
constexpr uint8_t REG_STREAM_TIMEOUT_MS = 31;

// Values of the state register that every board shares. 1 to 99 are the sketch's.
constexpr uint16_t STATE_IDLE = 0;
constexpr uint16_t STATE_FAULT = 100;

// Values of the last-error register. One list for all boards.
constexpr uint16_t ERROR_NONE = 0;
constexpr uint16_t ERROR_BUSY = 1;         // an action is running
constexpr uint16_t ERROR_UNKNOWN = 2;      // unknown command
constexpr uint16_t ERROR_RANGE = 3;        // value out of range
constexpr uint16_t ERROR_PUMP_LIMIT = 4;   // pump at its motor-side limit
constexpr uint16_t ERROR_PUMP_EMPTY = 5;   // syringe empty
constexpr uint16_t ERROR_PUMP_BUTTON = 6;  // a button is held
constexpr uint16_t ERROR_MAX_TIME = 7;     // stopped by the maximum time (a fault)
constexpr uint16_t ERROR_BLOCKED = 8;      // blocked, reserved for current sensing (a fault)

// Values of the board-type register.
constexpr uint16_t BOARD_TEST = 0;  // the test sketch for this file
constexpr uint16_t BOARD_BARRIER = 1;
constexpr uint16_t BOARD_PUMP = 2;
constexpr uint16_t BOARD_LIGHTS = 3;

// EEPROM.
constexpr int EEPROM_RESTARTS_ADDRESS = 4;
constexpr uint16_t EEPROM_UNWRITTEN = 0xFFFF;  // what a cell holds before its first write

constexpr uint16_t COUNTER_MAX = 0xFFFF;
constexpr uint32_t MS_PER_S = 1000;
constexpr uint32_t US_PER_MS = 1000;

namespace mazebus {

// The three receive time-outs, in the order of their registers.
constexpr uint8_t TIMEOUT_RESPONSE = 0;  // wait for another board's answer
constexpr uint8_t TIMEOUT_BYTE = 1;      // wait for the next byte of a frame
constexpr uint8_t TIMEOUT_STREAM = 2;    // wait inside a read of several bytes
constexpr uint8_t TIMEOUT_COUNT = 3;
constexpr uint16_t TIMEOUT_DEFAULT_MS[TIMEOUT_COUNT] = {50, 10, 10};
constexpr uint16_t TIMEOUT_MIN_MS[TIMEOUT_COUNT] = {40, 5, 5};
constexpr uint16_t TIMEOUT_MAX_MS[TIMEOUT_COUNT] = {500, 500, 1000};

// The library's server, with access to the connection that the library keeps protected.
// The time-outs can only be set through it.
class Server : public ModbusRTUServerClass {
 public:
  modbus_t* connection() { return _mb; }
};

// Everything the bus code remembers. The registers are copies of these values, so a write
// from the control program to a status register does not last.
struct State {
  Server server;
  uint16_t state = STATE_IDLE;
  uint16_t completed = 0;
  uint16_t refused = 0;
  uint16_t lastError = ERROR_NONE;
  uint16_t restarts = 0;
  uint16_t version = 0;
  uint16_t boardType = BOARD_TEST;
  uint32_t uptimeS = 0;
  uint32_t lastSecondMs = 0;                      // millis() at the last whole second counted
  uint16_t timeoutMs[TIMEOUT_COUNT] = {0, 0, 0};  // the values in force
};

static State bus;

// Write one holding register. The address is always inside the 32 registers that busBegin()
// reserved, so the library's range check cannot fail and its result is not used.
inline void writeRegister(uint8_t reg, uint16_t value) {
  (void)bus.server.holdingRegisterWrite(reg, value);
}

// Add one to a counter that stops at 65535.
inline void countUp(uint16_t& counter) {
  if (counter < COUNTER_MAX) {
    counter++;
  }
}

// Put one time-out (TIMEOUT_ index) in force. ms must be inside its range.
// Returns false if the library refuses the value.
inline bool applyTimeout(uint8_t which, uint16_t ms) {
  const uint32_t us = static_cast<uint32_t>(ms) * US_PER_MS;
  switch (which) {
    case TIMEOUT_RESPONSE:
      return modbus_set_response_timeout(bus.server.connection(), 0, us) == 0;
    case TIMEOUT_BYTE:
      return modbus_set_byte_timeout(bus.server.connection(), 0, us) == 0;
    case TIMEOUT_STREAM:
      RS485.setTimeout(ms);
      return true;
    default:
      return false;
  }
}

// Copy the status values into registers 20 to 28.
inline void refreshStatus() {
  writeRegister(REG_STATE, bus.state);
  writeRegister(REG_COMPLETED, bus.completed);
  writeRegister(REG_REFUSED, bus.refused);
  writeRegister(REG_LAST_ERROR, bus.lastError);
  writeRegister(REG_RESTARTS, bus.restarts);
  writeRegister(REG_VERSION, bus.version);
  writeRegister(REG_UPTIME_LOW_S, static_cast<uint16_t>(bus.uptimeS & 0xFFFF));
  writeRegister(REG_UPTIME_HIGH_S, static_cast<uint16_t>(bus.uptimeS >> 16));
  writeRegister(REG_BOARD_TYPE, bus.boardType);
}

// Count the whole seconds that have passed. Correct when millis() wraps after 49.7 days,
// as long as it is called more often than that.
inline void countUptime() {
  const uint32_t elapsedMs = millis() - bus.lastSecondMs;
  if (elapsedMs >= MS_PER_S) {
    const uint32_t seconds = elapsedMs / MS_PER_S;
    bus.uptimeS += seconds;
    bus.lastSecondMs += seconds * MS_PER_S;
  }
}

}  // namespace mazebus

// Count a refused command and record the reason (an ERROR_ code). The sketch sets its own
// command register back to 0.
inline void busRefuse(uint16_t reason) {
  mazebus::countUp(mazebus::bus.refused);
  mazebus::bus.lastError = reason;
  mazebus::refreshStatus();
}

namespace mazebus {

// Apply a time-out register that the control program has changed. A value outside its range
// is refused with ERROR_RANGE and the register gets the value in force back.
inline void checkTimeouts() {
  for (uint8_t which = 0; which < TIMEOUT_COUNT; which++) {
    const uint8_t reg = REG_RESPONSE_TIMEOUT_MS + which;
    const long asked = bus.server.holdingRegisterRead(reg);
    if (asked == bus.timeoutMs[which]) {
      continue;
    }
    const bool inRange = asked >= TIMEOUT_MIN_MS[which] && asked <= TIMEOUT_MAX_MS[which];
    if (inRange && applyTimeout(which, static_cast<uint16_t>(asked))) {
      bus.timeoutMs[which] = static_cast<uint16_t>(asked);
      if (bus.state != STATE_FAULT) {
        bus.lastError = ERROR_NONE;  // a fault keeps its code until the next command
      }
    } else {
      writeRegister(reg, bus.timeoutMs[which]);
      busRefuse(ERROR_RANGE);
    }
  }
}

}  // namespace mazebus

// Read the restart count from the EEPROM, raise it by one, store it and return it.
// An EEPROM that was never written counts as 0, so the first start returns 1. The count
// stops at 65534, because 65535 is the unwritten value. Takes about 7 ms (two cells).
inline uint16_t restartCount() {
  uint16_t count = 0;
  EEPROM.get(EEPROM_RESTARTS_ADDRESS, count);
  if (count == EEPROM_UNWRITTEN) {
    count = 0;
  }
  if (count < EEPROM_UNWRITTEN - 1) {
    count++;
    EEPROM.put(EEPROM_RESTARTS_ADDRESS, count);
  }
  return count;
}

// Start the bus. Call once in setup(), after the outputs are in their safe state.
// It releases D2, counts the restart, starts the server at nodeId with the short time-outs,
// reserves holding registers 0 to 31 at 0 and fills the status registers.
// boardType is a BOARD_ code. version is the sketch's firmware version.
// Returns false if the bus did not start. The board then cannot be reached.
inline bool busBegin(uint8_t nodeId, uint16_t boardType, uint16_t version) {
  using namespace mazebus;
  RS485.setPins(BUS_TX_PIN, BUS_NO_PIN, BUS_NO_PIN);
  bus.boardType = boardType;
  bus.version = version;
  bus.restarts = restartCount();
  if (bus.server.begin(nodeId, BUS_BAUD) != 1) {
    return false;
  }
  if (bus.server.configureHoldingRegisters(0, BUS_REGISTER_COUNT) != 1) {
    return false;
  }
  for (uint8_t which = 0; which < TIMEOUT_COUNT; which++) {
    if (!applyTimeout(which, TIMEOUT_DEFAULT_MS[which])) {
      return false;
    }
    bus.timeoutMs[which] = TIMEOUT_DEFAULT_MS[which];
    writeRegister(REG_RESPONSE_TIMEOUT_MS + which, TIMEOUT_DEFAULT_MS[which]);
  }
  bus.lastSecondMs = millis();
  refreshStatus();
  return true;
}

// Call first in every pass of loop(). It answers a request if one has arrived, applies a
// changed time-out, counts the uptime and refreshes the status registers.
// It normally returns at once. See the note on its longest time at the top of this file.
inline void busUpdate() {
  mazebus::bus.server.poll();
  mazebus::checkTimeouts();
  mazebus::countUptime();
  mazebus::refreshStatus();
}

// Set the state register: STATE_IDLE, or 1 to 99 for one of the sketch's busy states.
inline void busSetState(uint16_t state) {
  mazebus::bus.state = state;
  mazebus::refreshStatus();
}

// Call when the sketch takes a command. The last error goes to 0 and a fault is cleared.
inline void busAccept() {
  mazebus::bus.lastError = ERROR_NONE;
  if (mazebus::bus.state == STATE_FAULT) {
    mazebus::bus.state = STATE_IDLE;
  }
  mazebus::refreshStatus();
}

// Record a fault (ERROR_MAX_TIME or ERROR_BLOCKED) and set the fault state. Nothing is
// counted, because a fault is not a refused command. The sketch stops its motor first.
inline void busFault(uint16_t code) {
  mazebus::bus.lastError = code;
  mazebus::bus.state = STATE_FAULT;
  mazebus::refreshStatus();
}

// Count an action that ran to its end.
inline void busCompleted() {
  mazebus::countUp(mazebus::bus.completed);
  mazebus::refreshStatus();
}

// Read one holding register, 0 to 31. Returns 0 for a register that does not exist.
inline uint16_t busRead(uint8_t reg) {
  const long value = mazebus::bus.server.holdingRegisterRead(reg);
  return value < 0 ? 0 : static_cast<uint16_t>(value);
}

// Write one of the sketch's holding registers, 0 to 19. Another register is left alone.
inline void busWrite(uint8_t reg, uint16_t value) {
  if (reg < REG_STATE) {
    mazebus::writeRegister(reg, value);
  }
}

// The library's server, for what only one board needs, such as the pump's coils.
inline ModbusRTUServerClass& busServer() { return mazebus::bus.server; }

#endif  // MAZE_BUS_H
