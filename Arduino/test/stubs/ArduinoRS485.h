// Stand-in for ArduinoRS485: it records what the bus code asked for.
#ifndef STUB_ARDUINO_RS485_H
#define STUB_ARDUINO_RS485_H

#include <stdint.h>

struct StubRS485 {
  int txPin = 1;
  int dePin = 2;  // the library's default on an AVR board
  int rePin = -1;
  unsigned long timeoutMs = 1000;
  void setPins(int tx, int de, int re) {
    txPin = tx;
    dePin = de;
    rePin = re;
  }
  void setTimeout(unsigned long ms) { timeoutMs = ms; }
  // The rate the serial port was last started at, 0 while it is ended or never started here.
  unsigned long baud = 0;
  int begins = 0;
  void begin(unsigned long baudrate, uint16_t) {
    baud = baudrate;
    begins++;
  }
  void end() { baud = 0; }
  void receive() {}
};
extern StubRS485 RS485;

#endif
