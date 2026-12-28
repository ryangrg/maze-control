// Stand-in for the Arduino core, for the unit tests of lib/MazeBus on a computer.
#ifndef STUB_ARDUINO_H
#define STUB_ARDUINO_H

#include <stdint.h>

// The time the tests set, in ms.
extern uint32_t stubMillis;
inline uint32_t millis() { return stubMillis; }

#endif
