// MazeBus.h: the Modbus RTU bus code that every maze board uses.
//
// It starts the bus with short receive time-outs, keeps the status registers that mean the
// same on every board, lets the control program change and save the time-outs, try and save
// another baud rate, give the board another Modbus ID, and counts restarts in the EEPROM.
// Docs/firmware_common.md is the agreement this file implements.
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
//   29   response time-out program     ms    40 to 500, starts at the saved value or 50
//   30   byte time-out     program     ms    5 to 500, starts at the saved value or 10
//   31   stream time-out   program     ms    5 to 1000, starts at the saved value or 10
//   32   settings command  program           SETTINGS_ code, back to 0 once read
//   33   baud trial        program           BAUD_ code to try, 0 to end the trial. 0 if none
//   34   trial time        program     s     10 to 300, starts at 60. Not saved
//   35   baud rate         board             BAUD_ code of the rate in force
//   36   board ID          board             the Modbus ID in force
//   37   new board ID      program           1 to 247, for SETTINGS_SAVE_ID. Back to 0 with
//                                            every settings command
//
// A changed time-out is used at once but lost at a restart, until SETTINGS_SAVE stores all
// three. SETTINGS_DEFAULTS erases the stored values and puts the defaults in force.
//
// Baud-rate trial: a BAUD_ code written to register 33 is answered at the old rate, then the
// board listens at the new rate for the trial time. SETTINGS_SAVE, which can only arrive at
// the new rate, keeps the rate and stores it. Without it the board returns to the stored rate
// (9600 if none) when the time is up, with ERROR_TRIAL_ENDED, so a rate that does not work
// cannot cut the board off. SETTINGS_DEFAULTS also returns the board to 9600.
//
// Board ID: a board with no saved ID answers at the ID its sketch gives busBegin(), which is 1
// in every sketch, so only one such board may be on a bus. A new ID in register 37 followed by
// SETTINGS_SAVE_ID in register 32 stores it. That request is answered at the old ID, and the
// board answers at the new one from then on and after every restart. SETTINGS_SAVE and
// SETTINGS_DEFAULTS leave the ID alone. Give every board its ID before it joins the others.
//
// EEPROM: addresses 4 and 5 hold the restart count (uint16_t). Addresses 6 to 14 hold the
// saved settings: layout version, three time-outs as uint16_t (low byte first), BAUD_ code,
// CRC-8. Addresses 15 and 16 hold the saved board ID and its complement. Addresses 0 to 3 are the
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
constexpr uint32_t BUS_BAUD = 9600;  // the rate of a board with nothing saved
constexpr int BUS_TX_PIN = 1;
constexpr int BUS_NO_PIN = -1;  // the converter switches direction by itself
constexpr uint8_t BUS_REGISTER_COUNT = 38;
constexpr uint8_t BUS_ID_MIN = 1;  // the range of a Modbus ID. 0 is the broadcast address
constexpr uint8_t BUS_ID_MAX = 247;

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
constexpr uint8_t REG_SETTINGS_COMMAND = 32;
constexpr uint8_t REG_BAUD_TRIAL = 33;
constexpr uint8_t REG_BAUD_TRIAL_S = 34;
constexpr uint8_t REG_BAUD = 35;
constexpr uint8_t REG_BOARD_ID = 36;
constexpr uint8_t REG_NEW_BOARD_ID = 37;

// Values of the settings command register.
constexpr uint16_t SETTINGS_NONE = 0;
constexpr uint16_t SETTINGS_SAVE = 1;      // store the time-outs and the baud rate in force
constexpr uint16_t SETTINGS_DEFAULTS = 2;  // erase the stored ones, use the defaults
constexpr uint16_t SETTINGS_SAVE_ID = 3;   // store the ID in register 37 and answer at it

// Values of the baud registers. BAUD_NONE in the trial register means no trial.
constexpr uint16_t BAUD_NONE = 0;
constexpr uint16_t BAUD_9600 = 1;
constexpr uint16_t BAUD_19200 = 2;
constexpr uint16_t BAUD_38400 = 3;
constexpr uint16_t BAUD_57600 = 4;
constexpr uint16_t BAUD_115200 = 5;
constexpr uint16_t BAUD_250000 = 6;  // exact at 16 MHz, as is 500000
constexpr uint16_t BAUD_500000 = 7;
constexpr uint16_t BAUD_TRIAL_DEFAULT_S = 60;
constexpr uint16_t BAUD_TRIAL_MIN_S = 10;
constexpr uint16_t BAUD_TRIAL_MAX_S = 300;

// Values of the state register that every board shares. 1 to 99 are the sketch's.
constexpr uint16_t STATE_IDLE = 0;
constexpr uint16_t STATE_FAULT = 100;

// Values of the last-error register. One list for all boards.
constexpr uint16_t ERROR_NONE = 0;
constexpr uint16_t ERROR_BUSY = 1;          // an action is running
constexpr uint16_t ERROR_UNKNOWN = 2;       // unknown command
constexpr uint16_t ERROR_RANGE = 3;         // value out of range
constexpr uint16_t ERROR_PUMP_LIMIT = 4;    // pump at its motor-side limit
constexpr uint16_t ERROR_PUMP_EMPTY = 5;    // syringe empty
constexpr uint16_t ERROR_PUMP_BUTTON = 6;   // a button is held
constexpr uint16_t ERROR_MAX_TIME = 7;      // stopped by the maximum time (a fault)
constexpr uint16_t ERROR_BLOCKED = 8;       // blocked, reserved for current sensing (a fault)
constexpr uint16_t ERROR_SETTINGS = 9;      // saved settings damaged, defaults in use
constexpr uint16_t ERROR_TRIAL_ENDED = 10;  // baud trial not saved in time, stored rate back

// Values of the board-type register.
constexpr uint16_t BOARD_TEST = 0;  // the test sketch for this file
constexpr uint16_t BOARD_BARRIER = 1;
constexpr uint16_t BOARD_PUMP = 2;
constexpr uint16_t BOARD_LIGHTS = 3;

// EEPROM.
constexpr int EEPROM_RESTARTS_ADDRESS = 4;
constexpr uint16_t EEPROM_UNWRITTEN = 0xFFFF;  // what a cell holds before its first write
constexpr int EEPROM_SETTINGS_ADDRESS = 6;
constexpr int EEPROM_ID_ADDRESS = 15;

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

// The baud rates, in the order of their BAUD_ codes from BAUD_9600.
constexpr uint8_t BAUD_COUNT = 7;
constexpr uint32_t BAUD_RATES[BAUD_COUNT] = {9600, 19200, 38400, 57600, 115200, 250000, 500000};

// The saved settings as bytes in the EEPROM: layout version, the time-outs, the BAUD_ code,
// CRC-8. Raise the version when the layout changes, so that values stored in the old one are
// not used.
constexpr uint8_t SETTINGS_LAYOUT = 2;
constexpr uint8_t SETTINGS_BAUD_INDEX = 1 + 2 * TIMEOUT_COUNT;
constexpr uint8_t SETTINGS_CRC_INDEX = SETTINGS_BAUD_INDEX + 1;
constexpr uint8_t SETTINGS_SIZE = SETTINGS_CRC_INDEX + 1;
constexpr uint8_t CELL_UNWRITTEN = 0xFF;
constexpr uint8_t CRC8_POLYNOMIAL = 0x8C;  // the Dallas/Maxim CRC-8, low bit first

enum class Saved : uint8_t { NONE, VALID, DAMAGED };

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
  uint8_t nodeId = BUS_ID_MIN;  // the Modbus ID in force
  uint32_t uptimeS = 0;
  uint32_t lastSecondMs = 0;                      // millis() at the last whole second counted
  uint16_t timeoutMs[TIMEOUT_COUNT] = {0, 0, 0};  // the values in force
  uint16_t baud = BAUD_9600;                      // BAUD_ code of the rate in force
  uint16_t savedBaud = BAUD_9600;                 // the rate a trial returns to
  uint16_t trialBaud = BAUD_NONE;                 // BAUD_ code under trial, BAUD_NONE if none
  uint16_t trialS = BAUD_TRIAL_DEFAULT_S;         // length of a trial
  uint32_t trialStartMs = 0;                      // millis() when the trial began
};

static State bus;

// Write one holding register. The address is always inside the 36 registers that busBegin()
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

inline bool timeoutInRange(uint8_t which, long ms) {
  return ms >= TIMEOUT_MIN_MS[which] && ms <= TIMEOUT_MAX_MS[which];
}

inline bool baudValid(long code) { return code >= BAUD_9600 && code <= BAUD_500000; }

// Listen and answer at another rate (a valid BAUD_ code). The answer to the request that
// asked for the change has left already: the library sends it out in full before poll()
// returns. Bytes that arrive during the change are lost.
inline void useBaud(uint16_t code) {
  RS485.end();
  RS485.begin(BAUD_RATES[code - BAUD_9600], SERIAL_8N1);
  RS485.receive();
  bus.baud = code;
  writeRegister(REG_BAUD, code);
}

// End a trial, if one runs, and show that in its register.
inline void endTrial() {
  bus.trialBaud = BAUD_NONE;
  writeRegister(REG_BAUD_TRIAL, BAUD_NONE);
}

// The CRC-8 of the saved settings, over every byte before the CRC itself.
inline uint8_t settingsCrc(const uint8_t (&bytes)[SETTINGS_SIZE]) {
  uint8_t crc = 0;
  for (uint8_t i = 0; i < SETTINGS_CRC_INDEX; i++) {
    crc ^= bytes[i];
    for (uint8_t bit = 0; bit < 8; bit++) {
      crc = (crc & 1) != 0 ? (crc >> 1) ^ CRC8_POLYNOMIAL : crc >> 1;
    }
  }
  return crc;
}

// Store the time-outs in force and the baud rate to return to. Only cells that change are
// written, about 3.4 ms each, so this takes 31 ms at most. The bus is not answered meanwhile.
// The serial buffer keeps what arrives.
inline void saveSettings() {
  uint8_t bytes[SETTINGS_SIZE];
  bytes[0] = SETTINGS_LAYOUT;
  for (uint8_t which = 0; which < TIMEOUT_COUNT; which++) {
    bytes[1 + 2 * which] = static_cast<uint8_t>(bus.timeoutMs[which] & 0xFF);
    bytes[2 + 2 * which] = static_cast<uint8_t>(bus.timeoutMs[which] >> 8);
  }
  bytes[SETTINGS_BAUD_INDEX] = static_cast<uint8_t>(bus.savedBaud);
  bytes[SETTINGS_CRC_INDEX] = settingsCrc(bytes);
  EEPROM.put(EEPROM_SETTINGS_ADDRESS, bytes);
}

// Return the cells of the saved settings to their unwritten value. Up to 31 ms.
inline void eraseSavedSettings() {
  uint8_t bytes[SETTINGS_SIZE];
  for (uint8_t& byte : bytes) {
    byte = CELL_UNWRITTEN;
  }
  EEPROM.put(EEPROM_SETTINGS_ADDRESS, bytes);
}

// Read the saved settings into ms and baud. They are filled only if the result is
// Saved::VALID: the layout, the CRC, all three ranges and the BAUD_ code must be right.
inline Saved loadSettings(uint16_t (&ms)[TIMEOUT_COUNT], uint16_t& baud) {
  uint8_t bytes[SETTINGS_SIZE];
  EEPROM.get(EEPROM_SETTINGS_ADDRESS, bytes);
  bool unwritten = true;
  for (const uint8_t byte : bytes) {
    unwritten = unwritten && byte == CELL_UNWRITTEN;
  }
  if (unwritten) {
    return Saved::NONE;
  }
  if (bytes[0] != SETTINGS_LAYOUT || bytes[SETTINGS_CRC_INDEX] != settingsCrc(bytes)) {
    return Saved::DAMAGED;
  }
  uint16_t values[TIMEOUT_COUNT];
  for (uint8_t which = 0; which < TIMEOUT_COUNT; which++) {
    values[which] = static_cast<uint16_t>(bytes[1 + 2 * which] |
                                          static_cast<uint16_t>(bytes[2 + 2 * which]) << 8);
    if (!timeoutInRange(which, values[which])) {
      return Saved::DAMAGED;
    }
  }
  if (!baudValid(bytes[SETTINGS_BAUD_INDEX])) {
    return Saved::DAMAGED;
  }
  for (uint8_t which = 0; which < TIMEOUT_COUNT; which++) {
    ms[which] = values[which];
  }
  baud = bytes[SETTINGS_BAUD_INDEX];
  return Saved::VALID;
}

inline bool idValid(long id) { return id >= BUS_ID_MIN && id <= BUS_ID_MAX; }

// Store a board ID (1 to 247) as two cells: the ID and its complement. About 7 ms.
inline void saveId(uint8_t id) {
  const uint8_t bytes[2] = {id, static_cast<uint8_t>(~id)};
  EEPROM.put(EEPROM_ID_ADDRESS, bytes);
}

// Read the saved board ID into id. It is filled only if the result is Saved::VALID: the
// second cell must be the complement of the first, and the ID must be 1 to 247.
inline Saved loadId(uint8_t& id) {
  uint8_t bytes[2];
  EEPROM.get(EEPROM_ID_ADDRESS, bytes);
  if (bytes[0] == CELL_UNWRITTEN && bytes[1] == CELL_UNWRITTEN) {
    return Saved::NONE;
  }
  if (bytes[1] != static_cast<uint8_t>(~bytes[0]) || !idValid(bytes[0])) {
    return Saved::DAMAGED;
  }
  id = bytes[0];
  return Saved::VALID;
}

// Put all three time-outs in force and show them in their registers.
// Returns false if the library refuses one.
inline bool useTimeouts(const uint16_t (&ms)[TIMEOUT_COUNT]) {
  for (uint8_t which = 0; which < TIMEOUT_COUNT; which++) {
    if (!applyTimeout(which, ms[which])) {
      return false;
    }
    bus.timeoutMs[which] = ms[which];
    writeRegister(REG_RESPONSE_TIMEOUT_MS + which, ms[which]);
  }
  return true;
}

// Clear the last error after an accepted setting. A fault keeps its code until the next
// command of the sketch.
inline void settingAccepted() {
  if (bus.state != STATE_FAULT) {
    bus.lastError = ERROR_NONE;
  }
}

// Copy the status values into registers 20 to 28 and 36.
inline void refreshStatus() {
  writeRegister(REG_BOARD_ID, bus.nodeId);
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
// Returns false if one was refused.
inline bool checkTimeouts() {
  bool allAccepted = true;
  for (uint8_t which = 0; which < TIMEOUT_COUNT; which++) {
    const uint8_t reg = REG_RESPONSE_TIMEOUT_MS + which;
    const long asked = bus.server.holdingRegisterRead(reg);
    if (asked == bus.timeoutMs[which]) {
      continue;
    }
    if (timeoutInRange(which, asked) && applyTimeout(which, static_cast<uint16_t>(asked))) {
      bus.timeoutMs[which] = static_cast<uint16_t>(asked);
      settingAccepted();
    } else {
      writeRegister(reg, bus.timeoutMs[which]);
      busRefuse(ERROR_RANGE);
      allAccepted = false;
    }
  }
  return allAccepted;
}

// Take or refuse a settings command. It is refused with ERROR_BUSY during an action, because
// the EEPROM write holds loop(). It is refused with ERROR_RANGE if a time-out written with it
// was refused (timeoutsAccepted is false), so the wrong set is never stored.
// SETTINGS_SAVE_ID is refused with ERROR_RANGE if register 37 does not hold an ID of 1 to 247.
// The answer to its request has left at the old ID before the board changes to the new one.
inline void takeSettingsCommand(bool timeoutsAccepted) {
  const long command = bus.server.holdingRegisterRead(REG_SETTINGS_COMMAND);
  if (command == SETTINGS_NONE) {
    return;
  }
  const long newId = bus.server.holdingRegisterRead(REG_NEW_BOARD_ID);
  writeRegister(REG_SETTINGS_COMMAND, SETTINGS_NONE);
  writeRegister(REG_NEW_BOARD_ID, 0);
  if (command != SETTINGS_SAVE && command != SETTINGS_DEFAULTS && command != SETTINGS_SAVE_ID) {
    busRefuse(ERROR_UNKNOWN);
    return;
  }
  if (bus.state != STATE_IDLE && bus.state != STATE_FAULT) {
    busRefuse(ERROR_BUSY);
    return;
  }
  if (!timeoutsAccepted) {
    busRefuse(ERROR_RANGE);
    return;
  }
  if (command == SETTINGS_SAVE_ID) {
    if (!idValid(newId) ||
        modbus_set_slave(bus.server.connection(), static_cast<int>(newId)) != 0) {
      busRefuse(ERROR_RANGE);
      return;
    }
    bus.nodeId = static_cast<uint8_t>(newId);
    saveId(bus.nodeId);
  } else if (command == SETTINGS_SAVE) {
    bus.savedBaud = bus.baud;  // a rate under trial is kept
    endTrial();
    saveSettings();
  } else {
    eraseSavedSettings();
    bus.savedBaud = BAUD_9600;
    endTrial();
    if (bus.baud != BAUD_9600) {
      useBaud(BAUD_9600);
    }
    if (!useTimeouts(TIMEOUT_DEFAULT_MS)) {
      busRefuse(ERROR_RANGE);
      return;
    }
  }
  settingAccepted();
}

// Apply a trial time that the control program has changed, or refuse one outside its range.
inline void checkTrialTime() {
  const long asked = bus.server.holdingRegisterRead(REG_BAUD_TRIAL_S);
  if (asked == bus.trialS) {
    return;
  }
  if (asked >= BAUD_TRIAL_MIN_S && asked <= BAUD_TRIAL_MAX_S) {
    bus.trialS = static_cast<uint16_t>(asked);
    settingAccepted();
  } else {
    writeRegister(REG_BAUD_TRIAL_S, bus.trialS);
    busRefuse(ERROR_RANGE);
  }
}

// Start, change or end a baud-rate trial that the control program asked for, and end one
// whose time is up. A trial is refused with ERROR_BUSY during an action and with ERROR_RANGE
// for a code that is not a BAUD_ rate.
inline void checkBaudTrial() {
  const long asked = bus.server.holdingRegisterRead(REG_BAUD_TRIAL);
  if (asked != bus.trialBaud) {
    if (asked == BAUD_NONE) {
      endTrial();
      useBaud(bus.savedBaud);
      settingAccepted();
    } else if (!baudValid(asked)) {
      writeRegister(REG_BAUD_TRIAL, bus.trialBaud);
      busRefuse(ERROR_RANGE);
    } else if (bus.state != STATE_IDLE && bus.state != STATE_FAULT) {
      writeRegister(REG_BAUD_TRIAL, bus.trialBaud);
      busRefuse(ERROR_BUSY);
    } else {
      bus.trialBaud = static_cast<uint16_t>(asked);
      bus.trialStartMs = millis();
      useBaud(bus.trialBaud);
      settingAccepted();
    }
    return;
  }
  if (bus.trialBaud == BAUD_NONE) {
    return;
  }
  if (millis() - bus.trialStartMs >= bus.trialS * MS_PER_S) {
    endTrial();
    useBaud(bus.savedBaud);
    if (bus.state != STATE_FAULT) {
      bus.lastError = ERROR_TRIAL_ENDED;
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
// It releases D2, counts the restart, starts the server at the saved board ID, or at nodeId
// if none is saved, with the saved baud rate and time-outs or the defaults, reserves holding
// registers 0 to 37 at 0 and fills the status registers. A saved ID or saved settings that are
// damaged are not used, and the last error is then ERROR_SETTINGS.
// boardType is a BOARD_ code. version is the sketch's firmware version.
// Returns false if the bus did not start. The board then cannot be reached.
inline bool busBegin(uint8_t nodeId, uint16_t boardType, uint16_t version) {
  using namespace mazebus;
  RS485.setPins(BUS_TX_PIN, BUS_NO_PIN, BUS_NO_PIN);
  bus.boardType = boardType;
  bus.version = version;
  bus.restarts = restartCount();
  uint16_t savedMs[TIMEOUT_COUNT] = {0, 0, 0};
  uint16_t savedBaud = BAUD_9600;
  const Saved saved = loadSettings(savedMs, savedBaud);
  bus.savedBaud = savedBaud;
  bus.baud = savedBaud;
  uint8_t savedId = nodeId;
  const Saved savedIdState = loadId(savedId);
  bus.nodeId = savedId;
  if (bus.server.begin(bus.nodeId, BAUD_RATES[savedBaud - BAUD_9600]) != 1) {
    return false;
  }
  if (bus.server.configureHoldingRegisters(0, BUS_REGISTER_COUNT) != 1) {
    return false;
  }
  if (!useTimeouts(saved == Saved::VALID ? savedMs : TIMEOUT_DEFAULT_MS)) {
    return false;
  }
  writeRegister(REG_BAUD, bus.baud);
  writeRegister(REG_BAUD_TRIAL_S, bus.trialS);
  if (saved == Saved::DAMAGED || savedIdState == Saved::DAMAGED) {
    bus.lastError = ERROR_SETTINGS;
  }
  bus.lastSecondMs = millis();
  refreshStatus();
  return true;
}

// Call first in every pass of loop(). It answers a request if one has arrived, applies a
// changed time-out, takes a settings command, runs a baud-rate trial, counts the uptime and
// refreshes the status registers.
// It normally returns at once. See the note on its longest time at the top of this file.
inline void busUpdate() {
  mazebus::bus.server.poll();
  mazebus::takeSettingsCommand(mazebus::checkTimeouts());
  mazebus::checkTrialTime();
  mazebus::checkBaudTrial();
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

// Read one holding register, 0 to 37. Returns 0 for a register that does not exist.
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
