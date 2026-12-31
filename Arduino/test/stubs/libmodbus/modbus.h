// Stand-in for libmodbus: the two time-outs and the ID the bus code sets, with the library's
// checks.
#ifndef STUB_MODBUS_H
#define STUB_MODBUS_H

#include <stdint.h>

struct modbus_t {
  uint32_t responseUs = 500000;
  uint32_t byteUs = 500000;
  int slave = -1;  // the ID set after begin(), -1 if none
};

inline int modbus_set_slave(modbus_t* ctx, int slave) {
  if (ctx == nullptr || slave < 0 || slave > 247) {
    return -1;
  }
  ctx->slave = slave;
  return 0;
}

inline int modbus_set_response_timeout(modbus_t* ctx, uint32_t sec, uint32_t usec) {
  if (ctx == nullptr || (sec == 0 && usec == 0) || usec > 999999) {
    return -1;
  }
  ctx->responseUs = sec * 1000000 + usec;
  return 0;
}

inline int modbus_set_byte_timeout(modbus_t* ctx, uint32_t sec, uint32_t usec) {
  if (ctx == nullptr || usec > 999999) {
    return -1;
  }
  ctx->byteUs = sec * 1000000 + usec;
  return 0;
}

#endif
