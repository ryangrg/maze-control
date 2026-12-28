// Stand-in for ArduinoRS485: it records what the bus code asked for.
#ifndef STUB_ARDUINO_RS485_H
#define STUB_ARDUINO_RS485_H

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
};
extern StubRS485 RS485;

#endif
