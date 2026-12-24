// LightControl_v2: room lights and infrared lights, 12 V, PWM.
//
// Replaces Modbus_12V_PWM_Light_Control_Maze.ino. The behaviour is the same, with three
// changes: the bus time-outs are short (MazeBus.h), a brightness above 255 is held at 255
// (the old sketch passed it to an 8-bit timer, where 256 came out as 0), and the board
// reports its status.
//
// Holding registers:
//   0  brightness of the room lights, 0 to 255
//   1  brightness of the infrared lights, 0 to 255
//   2  state: always 0, a light change has no duration
//   3  not used (actions run to the end)   4  not used (commands refused)
//   5  not used (reason)   6  restarts (EEPROM)   7  firmware version
//   8, 9  seconds since power-up
//
// The room lights are on pin 3, which is a Timer2 PWM pin, so this sketch must not take
// Timer2 for an interrupt.

#include <EEPROM.h>
#include "MazeBus.h"

// Modbus ID of this board.
#ifndef NODE_ID
#define NODE_ID 21
#endif

const int REG_LIGHTS = 0;
const int REG_LIGHTS_IR = 1;
const int STATUS_BASE = 2;
const int REGISTER_COUNT = STATUS_BASE + STATUS_COUNT;
const int MAX_PWM = 255;
const int RESTART_ADDRESS = 0;  // EEPROM address of the restart count

const int PWM_LIGHTS = 3;
const int PWM_LIGHTS_IR = 9;

MazeBusServer bus;

void setup() {
  bus.beginMaze(NODE_ID);

  unsigned int restarts;
  EEPROM.get(RESTART_ADDRESS, restarts);
  restarts = (restarts == 0xFFFF) ? 1 : restarts + 1;  // 0xFFFF is an EEPROM never written
  EEPROM.put(RESTART_ADDRESS, restarts);

  bus.configureHoldingRegisters(0x00, REGISTER_COUNT);
  for (int i = 0; i < REGISTER_COUNT; i++) {
    bus.holdingRegisterWrite(i, 0);
  }
  bus.holdingRegisterWrite(STATUS_BASE + STATUS_RESTARTS, restarts);
  bus.holdingRegisterWrite(STATUS_BASE + STATUS_VERSION, MAZE_FIRMWARE_VERSION);

  pinMode(PWM_LIGHTS, OUTPUT);
  pinMode(PWM_LIGHTS_IR, OUTPUT);
}

void loop() {
  bus.poll();
  analogWrite(PWM_LIGHTS, constrain(bus.holdingRegisterRead(REG_LIGHTS), 0L, (long)MAX_PWM));
  analogWrite(PWM_LIGHTS_IR, constrain(bus.holdingRegisterRead(REG_LIGHTS_IR), 0L, (long)MAX_PWM));
  bus.writeUptime(STATUS_BASE);
}
