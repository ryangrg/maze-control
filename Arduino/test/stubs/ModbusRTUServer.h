// Stand-in for the library's Modbus RTU server: holding registers in an array, no bus.
#ifndef STUB_MODBUS_RTU_SERVER_H
#define STUB_MODBUS_RTU_SERVER_H

#include <ArduinoRS485.h>
#include <libmodbus/modbus.h>

// Set by a test to make begin() fail, as when the library cannot get memory.
extern bool stubBeginFails;
// The direction pin at the moment begin() was called.
extern int stubDePinAtBegin;

class ModbusRTUServerClass {
 public:
  int begin(int id, unsigned long baudrate) {
    stubDePinAtBegin = RS485.dePin;
    if (stubBeginFails) {
      return 0;
    }
    nodeId = id;
    baud = baudrate;
    _mb = &stubConnection;
    return 1;
  }
  int configureHoldingRegisters(int start, int count) {
    if (start != 0 || count < 1 || count > MAX_REGISTERS) {
      return 0;
    }
    registerCount = count;
    for (int i = 0; i < count; i++) {
      registers[i] = 0;
    }
    return 1;
  }
  long holdingRegisterRead(int address) {
    return address < 0 || address >= registerCount ? -1 : registers[address];
  }
  int holdingRegisterWrite(int address, uint16_t value) {
    if (address < 0 || address >= registerCount) {
      return 0;
    }
    registers[address] = value;
    return 1;
  }
  int configureCoils(int start, int count) {
    if (start != 0 || count < 1 || count > MAX_COILS) {
      return 0;
    }
    coilCount = count;
    for (int i = 0; i < count; i++) {
      coils[i] = 0;
    }
    return 1;
  }
  int coilRead(int address) { return address < 0 || address >= coilCount ? -1 : coils[address]; }
  int coilWrite(int address, uint8_t value) {
    if (address < 0 || address >= coilCount) {
      return 0;
    }
    coils[address] = value;
    return 1;
  }
  void poll() { polls++; }

  static constexpr int MAX_REGISTERS = 64;
  int nodeId = 0;
  unsigned long baud = 0;
  int registerCount = 0;
  uint16_t registers[MAX_REGISTERS] = {};
  static constexpr int MAX_COILS = 8;
  int coilCount = 0;
  uint8_t coils[MAX_COILS] = {};
  int polls = 0;
  modbus_t stubConnection;

 protected:
  modbus_t* _mb = nullptr;
};

#endif
