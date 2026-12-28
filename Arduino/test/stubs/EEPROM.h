// Stand-in for the core's EEPROM: 1024 bytes in memory, 0xFF until written.
#ifndef STUB_EEPROM_H
#define STUB_EEPROM_H

#include <stdint.h>
#include <string.h>

struct StubEEPROM {
  static constexpr int SIZE = 1024;
  uint8_t cells[SIZE];
  int writes = 0;  // cells whose content changed
  StubEEPROM() { erase(); }
  void erase() {
    memset(cells, 0xFF, SIZE);
    writes = 0;
  }
  template <typename T>
  T& get(int address, T& value) {
    memcpy(&value, cells + address, sizeof(T));
    return value;
  }
  template <typename T>
  const T& put(int address, const T& value) {
    const uint8_t* bytes = reinterpret_cast<const uint8_t*>(&value);
    for (unsigned i = 0; i < sizeof(T); i++) {
      if (cells[address + i] != bytes[i]) {
        cells[address + i] = bytes[i];
        writes++;
      }
    }
    return value;
  }
};
extern StubEEPROM EEPROM;

#endif
