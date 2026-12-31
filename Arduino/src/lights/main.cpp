// lights: the light board. It sets the brightness of the room light and of the infrared
// light from two registers, and the PWM frequency of both from a third
// (Docs/firmware_common.md, section 7). A change is applied at once. There is no timed
// action, so the state register stays at 0.
//
// Holding registers (20 to 37 are MazeBus's, listed in MazeBus.h):
//
//   Reg  Name            Written by  Unit  Range     Meaning
//   0    room light      program           0 to 255  brightness of the room light, 0 is off
//   1    infrared light  program           0 to 255  brightness of the infrared light, 0 is off
//   2    PWM frequency   program     10 Hz 3 to 2000 frequency of both lights, 30 Hz to 20 kHz.
//                                                    Starts at 49 (490 Hz). Not saved
//
// A value outside its range is refused with ERROR_RANGE and the register gets the value in
// force back. An accepted brightness counts as one completed action. An accepted frequency is
// not counted, and it keeps the brightness of both lights.
//
// The frequency the timer makes is at the value asked or just above it: the timer counts
// to a whole number. Both lights are off for a few microseconds when it changes.
//
// State register (20): 0 idle. This board has no busy state and no fault.
// EEPROM: the restart count, the saved settings and the saved board ID only (MazeBus.h).
// Timers: Timer1, phase-correct PWM that counts to ICR1, with OC1B (D10) and OC1A (D9) as
// its outputs. analogWrite() is not used. Timer2 is free.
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

constexpr uint16_t FIRMWARE_VERSION = 2;

constexpr uint8_t LIGHT_COUNT = 2;
constexpr uint8_t ROOM_LIGHT = 0;      // index of a light, and its register
constexpr uint8_t INFRARED_LIGHT = 1;  // index of a light, and its register
constexpr uint8_t LIGHT_PINS[LIGHT_COUNT] = {10, 9};

constexpr uint16_t BRIGHTNESS_OFF = 0;
constexpr uint16_t BRIGHTNESS_MAX = 255;
constexpr uint32_t BLINK_HALF_PERIOD_MS = 250;

// The PWM frequency register, in units of 10 Hz. PWM_MAX is the compiled limit: the switch
// modules' rating is not confirmed above 20 kHz.
constexpr uint8_t REG_PWM_FREQUENCY = 2;
constexpr uint16_t PWM_UNIT_HZ = 10;
constexpr uint16_t PWM_MIN = 3;       // 30 Hz
constexpr uint16_t PWM_MAX = 2000;    // 20 kHz
constexpr uint16_t PWM_DEFAULT = 49;  // 490 Hz, what the old sketch had from the core

// Timer1 counts up to its top and down again, so one period is twice the top:
// top = CPU_HZ / (2 * prescaler * frequency). The prescaler is 1 while the top fits in 16
// bits, which is from 130 Hz up, and 8 below that.
constexpr uint32_t CPU_HZ = 16000000;
constexpr uint32_t PWM_TOP_FACTOR = CPU_HZ / 2 / PWM_UNIT_HZ;  // the top times the register
constexpr uint32_t TIMER_TOP_MAX = 0xFFFF;
constexpr uint8_t PWM_SLOW_PRESCALER = 8;
constexpr uint8_t PWM_CLOCK_FAST = _BV(CS10);                           // prescaler 1
constexpr uint8_t PWM_CLOCK_SLOW = _BV(CS11);                           // prescaler 8
constexpr uint8_t PWM_MODE_A = _BV(COM1B1) | _BV(COM1A1) | _BV(WGM11);  // both outputs, top ICR1
constexpr uint8_t PWM_MODE_B = _BV(WGM13);

bool busStarted = false;
uint16_t brightness[LIGHT_COUNT] = {BRIGHTNESS_OFF, BRIGHTNESS_OFF};  // the values in force
uint16_t pwmFrequency = PWM_DEFAULT;                                  // register 2 in force
uint16_t pwmTop = 0;  // what Timer1 counts to. 0 until the timer is set up

void lightsOff();
void blinkLed();
void takeBrightness(uint8_t light);
void usePwmFrequency(uint16_t frequency);
uint16_t dutyCounts(uint8_t light);
void takePwmFrequency();

void setup() {
  lightsOff();
  busStarted = busBegin(NODE_ID, BOARD_LIGHTS, FIRMWARE_VERSION);
  if (!busStarted) {
    pinMode(LED_BUILTIN, OUTPUT);
    return;
  }
  usePwmFrequency(pwmFrequency);
  busWrite(REG_PWM_FREQUENCY, pwmFrequency);
}

void loop() {
  if (!busStarted) {
    blinkLed();
    return;
  }
  busUpdate();
  takeBrightness(ROOM_LIGHT);
  takeBrightness(INFRARED_LIGHT);
  takePwmFrequency();
}

// Make both light pins outputs at 0 V. The safe state of this board. The pins keep this
// level whenever the timer does not drive them.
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
  if (light == ROOM_LIGHT) {
    OCR1B = dutyCounts(light);
  } else {
    OCR1A = dutyCounts(light);
  }
  busCompleted();
}

// The count at which Timer1 switches a light (ROOM_LIGHT or INFRARED_LIGHT) off, for its
// brightness in force: 0 keeps the pin at 0 V, pwmTop keeps it on, rounded to the nearest
// count between.
uint16_t dutyCounts(uint8_t light) {
  const uint32_t scaled = static_cast<uint32_t>(brightness[light]) * pwmTop;
  return static_cast<uint16_t>((scaled + BRIGHTNESS_MAX / 2) / BRIGHTNESS_MAX);
}

// Put a PWM frequency in force (PWM_MIN to PWM_MAX, in units of 10 Hz) and keep the
// brightness of both lights. The timer is stopped and taken off the pins for the change,
// because a top below the timer's count would let it run on to 65535. In that time the
// compare values are also taken at once and not at the next top.
void usePwmFrequency(uint16_t frequency) {
  uint32_t top = PWM_TOP_FACTOR / frequency;
  uint8_t clock = PWM_CLOCK_FAST;
  if (top > TIMER_TOP_MAX) {
    top /= PWM_SLOW_PRESCALER;
    clock = PWM_CLOCK_SLOW;
  }
  pwmTop = static_cast<uint16_t>(top);
  TCCR1B = 0;
  TCCR1A = 0;
  TCNT1 = 0;
  ICR1 = pwmTop;
  OCR1B = dutyCounts(ROOM_LIGHT);
  OCR1A = dutyCounts(INFRARED_LIGHT);
  TCCR1A = PWM_MODE_A;
  TCCR1B = PWM_MODE_B | clock;
}

// Apply a PWM frequency that the control program has changed, or refuse a value outside its
// range and put the value in force back.
void takePwmFrequency() {
  const uint16_t asked = busRead(REG_PWM_FREQUENCY);
  if (asked == pwmFrequency) {
    return;
  }
  if (asked < PWM_MIN || asked > PWM_MAX) {
    busWrite(REG_PWM_FREQUENCY, pwmFrequency);
    busRefuse(ERROR_RANGE);
    return;
  }
  busAccept();
  pwmFrequency = asked;
  usePwmFrequency(pwmFrequency);
}
