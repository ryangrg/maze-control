// MazeBus.h: the Modbus RTU server every maze board uses, with short time-outs.
//
// The same file is in each sketch folder of Arduino/v2 (checks/firmware_check.sh compares
// the copies). Change all of them together.
//
// Why the time-outs are set (Docs/rig_facts.md, section 1.5): the ArduinoModbus library
// reads a frame by counting bytes, and its defaults make a board deaf for a long time
// after anything unexpected on the bus:
//   - 500 ms after a request to another board that gets no answer (response time-out),
//   - up to 2 s after a frame with bytes missing (500 ms byte time-out and the 1000 ms
//     Stream time-out of readBytes).
// At 9600 baud a byte takes about 1 ms and a board answers within about 11 ms, so much
// shorter values are safe.

#ifndef MAZE_BUS_H
#define MAZE_BUS_H

#include <ArduinoRS485.h>
#include <ArduinoModbus.h>
#include <libmodbus/modbus.h>

const unsigned long MAZE_BAUD = 9600;
// How long a board waits for another board's answer before it listens for requests again.
// Longer than the slowest answer (an actuator may be 13 ms into an EEPROM write).
const uint32_t MAZE_RESPONSE_TIMEOUT_US = 50000;
// How long a board waits for the next byte of a frame that has started.
const uint32_t MAZE_BYTE_TIMEOUT_US = 10000;
const unsigned long MAZE_STREAM_TIMEOUT_MS = 10;

// Status registers, the same on every board, counted from the board's first status
// register (STATUS_BASE in each sketch).
const int STATUS_STATE = 0;      // what the board is doing now, 0 is idle
const int STATUS_COMPLETED = 1;  // actions run to the end since power-up
const int STATUS_REJECTED = 2;   // commands refused since power-up
const int STATUS_ERROR = 3;      // why the last command was refused, 0 if none was
const int STATUS_RESTARTS = 4;   // power-ups and resets, kept in the EEPROM
const int STATUS_VERSION = 5;    // firmware version, MAZE_FIRMWARE_VERSION
const int STATUS_UPTIME_LOW = 6; // seconds since power-up, low 16 bits
const int STATUS_UPTIME_HIGH = 7;
const int STATUS_COUNT = 8;

const int MAZE_FIRMWARE_VERSION = 200;

// Reasons for a refused command (STATUS_ERROR).
const int ERROR_NONE = 0;
const int ERROR_BUSY = 1;       // an action was running
const int ERROR_UNKNOWN = 2;    // the command code is not known
const int ERROR_PARAMETER = 3;  // a value that cannot be carried out
const int ERROR_LIMIT = 4;      // pump: the motor-side limit sensor is active
const int ERROR_EMPTY = 5;      // pump: the syringe is empty
const int ERROR_MANUAL = 6;     // pump: a button is held

class MazeBusServer : public ModbusRTUServerClass {
public:
  // Start the server with the short time-outs. Returns 1 on success, 0 on failure.
  int beginMaze(int id) {
    Serial.begin(MAZE_BAUD);
    if (!begin(id, MAZE_BAUD)) {
      return 0;
    }
    modbus_set_response_timeout(_mb, 0, MAZE_RESPONSE_TIMEOUT_US);
    modbus_set_byte_timeout(_mb, 0, MAZE_BYTE_TIMEOUT_US);
    RS485.setTimeout(MAZE_STREAM_TIMEOUT_MS);
    return 1;
  }

  // Write the seconds since power-up into the two uptime registers.
  void writeUptime(int statusBase) {
    unsigned long seconds = millis() / 1000;
    holdingRegisterWrite(statusBase + STATUS_UPTIME_LOW, seconds & 0xFFFF);
    holdingRegisterWrite(statusBase + STATUS_UPTIME_HIGH, seconds >> 16);
  }
};

#endif
