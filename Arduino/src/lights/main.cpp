// lights: the light board. It sets the brightness of the room light and of the infrared
// light from two registers (Docs/firmware_common.md, section 7). A change is applied at
// once. There is no timed action, so the state register stays at 0.
//
// Holding registers (20 to 37 are MazeBus's, listed in MazeBus.h):
//
//   Reg  Name            Written by  Unit  Range     Meaning
//   0    room light      program           0 to 255  brightness of the room light, 0 is off
//   1    infrared light  program           0 to 255  brightness of the infrared light, 0 is off
//
// A value above 255 is refused with ERROR_RANGE and the register gets the value in force
// back. An accepted change counts as one completed action.
//
// State register (20): 0 idle. This board has no busy state and no fault.
// EEPROM: the restart count, the saved settings and the saved board ID only (MazeBus.h).
// Timers: Timer1, PWM at about 490 Hz with the core's settings. Timer2 is free.
// Pins: D10 room light, D9 infrared light, both off until a command. The built-in LED blinks
// only if the bus did not start.
//
// The old sketch (Arduino/legacy/Modbus_12V_PWM_Light_Control_Maze.ino) drove the room light
// on D3. With this firmware the room light's lead must be on D10.

#include <Arduino.h>
#include <MazeBus.h>

// The Modbus ID of a board with no saved ID (MazeBus.h, register 37 sets and saves one).
// The light board is 21 on the maze.
#ifndef NODE_ID
#define NODE_ID 1
#endif

constexpr uint16_t FIRMWARE_VERSION = 1;

constexpr uint8_t LIGHT_COUNT = 2;
constexpr uint8_t ROOM_LIGHT = 0;      // index of a light, and its register
constexpr uint8_t INFRARED_LIGHT = 1;  // index of a light, and its register
constexpr uint8_t LIGHT_PINS[LIGHT_COUNT] = {10, 9};

constexpr uint16_t BRIGHTNESS_OFF = 0;
constexpr uint16_t BRIGHTNESS_MAX = 255;
constexpr uint32_t BLINK_HALF_PERIOD_MS = 250;

bool busStarted = false;
uint16_t brightness[LIGHT_COUNT] = {BRIGHTNESS_OFF, BRIGHTNESS_OFF};  // the values in force

void lightsOff();
void blinkLed();
void takeBrightness(uint8_t light);

void setup() {
  lightsOff();
  busStarted = busBegin(NODE_ID, BOARD_LIGHTS, FIRMWARE_VERSION);
  if (!busStarted) {
    pinMode(LED_BUILTIN, OUTPUT);
  }
}

void loop() {
  if (!busStarted) {
    blinkLed();
    return;
  }
  busUpdate();
  takeBrightness(ROOM_LIGHT);
  takeBrightness(INFRARED_LIGHT);
}

// Make both light pins outputs at 0 V. The safe state of this board.
void lightsOff() {
  for (const uint8_t pin : LIGHT_PINS) {
    digitalWrite(pin, LOW);
    pinMode(pin, OUTPUT);
  }
}

// Blink the built-in LED to show that the bus did not start.
void blinkLed() {
  digitalWrite(LED_BUILTIN, (millis() / BLINK_HALF_PERIOD_MS) % 2 == 0 ? HIGH : LOW);
}

// Apply a brightness that the control program has changed (light is ROOM_LIGHT or
// INFRARED_LIGHT), or refuse a value above 255 and put the value in force back.
void takeBrightness(uint8_t light) {
  const uint16_t asked = busRead(light);
  if (asked == brightness[light]) {
    return;
  }
  if (asked > BRIGHTNESS_MAX) {
    busWrite(light, brightness[light]);
    busRefuse(ERROR_RANGE);
    return;
  }
  busAccept();
  brightness[light] = asked;
  analogWrite(LIGHT_PINS[light], static_cast<int>(asked));
  busCompleted();
}
