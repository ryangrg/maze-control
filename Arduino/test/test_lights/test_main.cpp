// Unit tests of the lights sketch (src/lights/main.cpp), run on a computer against
// test/stubs.
//   pio test -d Arduino -e native
// They test the logic: what is accepted and refused, and what is written to Timer1's
// registers. The real PWM signal and the lights need a board (Arduino/bench).

#include <MazeBus.h>
#include <unity.h>

#include "../../src/lights/main.cpp"

uint32_t stubMillis = 0;
StubRS485 RS485;
StubEEPROM EEPROM;
StubBoard stubBoard;
StubPortB PORTB;
bool stubBeginFails = false;
int stubDePinAtBegin = 0;

constexpr uint8_t ROOM_PIN = 10;
constexpr uint8_t INFRARED_PIN = 9;
// Timer1's registers as the Arduino core leaves them: 8-bit PWM with a prescaler of 64.
constexpr uint8_t CORE_TCCR1A = _BV(WGM10);
constexpr uint8_t CORE_TCCR1B = _BV(CS11) | _BV(CS10);
// What the sketch counts to at 490 Hz: 16 MHz / 2 / 490 Hz, rounded down.
constexpr uint16_t TOP_490_HZ = 16326;

void stubPinWritten(uint8_t pin, uint8_t value) { stubBoard.level[pin] = value; }
uint8_t stubReadPinB() { return 0; }
void stubDelayMicroseconds(unsigned int) {}

static uint16_t reg(uint8_t address) { return busRead(address); }
static uint16_t roomCounts() { return stubBoard.ocr1b; }      // D10 is OC1B
static uint16_t infraredCounts() { return stubBoard.ocr1a; }  // D9 is OC1A

// One request from the control program that writes one register, then one pass of loop().
static void programWrites(uint8_t address, uint16_t value) {
  mazebus::bus.server.holdingRegisterWrite(address, value);
  stubMillis++;
  loop();
}

void setUp() {
  EEPROM.erase();
  stubMillis = 1000;
  RS485 = StubRS485();
  stubBoard = StubBoard();
  stubBoard.tccr1a = CORE_TCCR1A;
  stubBoard.tccr1b = CORE_TCCR1B;
  stubBeginFails = false;
  mazebus::bus = mazebus::State();
  busStarted = false;
  brightness[ROOM_LIGHT] = BRIGHTNESS_OFF;
  brightness[INFRARED_LIGHT] = BRIGHTNESS_OFF;
  pwmFrequency = PWM_DEFAULT;
  pwmTop = 0;
  setup();
  loop();
}
void tearDown() {}

void test_setup_leaves_both_lights_off_and_the_board_idle() {
  TEST_ASSERT_TRUE(busStarted);
  TEST_ASSERT_EQUAL(BOARD_LIGHTS, reg(REG_BOARD_TYPE));
  TEST_ASSERT_EQUAL(FIRMWARE_VERSION, reg(REG_VERSION));
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(OUTPUT, stubBoard.mode[ROOM_PIN]);
  TEST_ASSERT_EQUAL(OUTPUT, stubBoard.mode[INFRARED_PIN]);
  TEST_ASSERT_EQUAL(LOW, stubBoard.level[ROOM_PIN]);
  TEST_ASSERT_EQUAL(LOW, stubBoard.level[INFRARED_PIN]);
  TEST_ASSERT_EQUAL(0, reg(ROOM_LIGHT));
  TEST_ASSERT_EQUAL(0, reg(INFRARED_LIGHT));
  TEST_ASSERT_EQUAL(0, roomCounts());
  TEST_ASSERT_EQUAL(0, infraredCounts());
}

void test_setup_starts_the_timer_at_490_hz_on_both_pins() {
  TEST_ASSERT_EQUAL(49, reg(REG_PWM_FREQUENCY));
  TEST_ASSERT_EQUAL(TOP_490_HZ, stubBoard.icr1);
  TEST_ASSERT_EQUAL(_BV(COM1B1) | _BV(COM1A1) | _BV(WGM11), stubBoard.tccr1a);
  TEST_ASSERT_EQUAL(_BV(WGM13) | _BV(CS10), stubBoard.tccr1b);
}

void test_a_brightness_goes_to_its_own_pin() {
  programWrites(ROOM_LIGHT, 40);
  TEST_ASSERT_EQUAL(2561, roomCounts());  // 40 / 255 of 16326, rounded
  TEST_ASSERT_EQUAL(0, infraredCounts());
  programWrites(INFRARED_LIGHT, 128);
  TEST_ASSERT_EQUAL(2561, roomCounts());
  TEST_ASSERT_EQUAL(8195, infraredCounts());  // 128 / 255 of 16326, rounded
  TEST_ASSERT_EQUAL(2, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
}

void test_full_brightness_is_the_top_and_off_is_0() {
  programWrites(ROOM_LIGHT, 255);
  TEST_ASSERT_EQUAL(TOP_490_HZ, roomCounts());
  programWrites(ROOM_LIGHT, 1);
  TEST_ASSERT_EQUAL(64, roomCounts());  // 1 / 255 of 16326, rounded
  programWrites(ROOM_LIGHT, 0);
  TEST_ASSERT_EQUAL(0, roomCounts());
}

void test_a_brightness_above_255_is_refused() {
  programWrites(INFRARED_LIGHT, 128);
  programWrites(INFRARED_LIGHT, 256);
  TEST_ASSERT_EQUAL(128, reg(INFRARED_LIGHT));
  TEST_ASSERT_EQUAL(8195, infraredCounts());
  TEST_ASSERT_EQUAL(1, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(1, reg(REG_COMPLETED));
}

void test_a_frequency_sets_the_top_and_the_prescaler() {
  struct Case {
    uint16_t frequency;  // register 2, units of 10 Hz
    uint16_t top;
    uint8_t clock;
  };
  const Case cases[] = {
      {2000, 400, _BV(CS10)},  // 20 kHz
      {1000, 800, _BV(CS10)},  // 10 kHz
      {390, 2051, _BV(CS10)},  // 3.9 kHz
      {13, 61538, _BV(CS10)},  // 130 Hz, the lowest with a prescaler of 1
      {12, 8333, _BV(CS11)},   // 120 Hz, the highest with a prescaler of 8
      {3, 33333, _BV(CS11)},   // 30 Hz
      {49, TOP_490_HZ, _BV(CS10)},
  };
  for (const Case& c : cases) {
    programWrites(REG_PWM_FREQUENCY, c.frequency);
    TEST_ASSERT_EQUAL(c.frequency, reg(REG_PWM_FREQUENCY));
    TEST_ASSERT_EQUAL(c.top, stubBoard.icr1);
    TEST_ASSERT_EQUAL(_BV(WGM13) | c.clock, stubBoard.tccr1b);
    TEST_ASSERT_EQUAL(_BV(COM1B1) | _BV(COM1A1) | _BV(WGM11), stubBoard.tccr1a);
  }
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
}

void test_a_frequency_keeps_the_brightness_and_is_not_counted() {
  programWrites(ROOM_LIGHT, 5);
  programWrites(INFRARED_LIGHT, 255);
  programWrites(REG_PWM_FREQUENCY, 2000);
  TEST_ASSERT_EQUAL(5, reg(ROOM_LIGHT));
  TEST_ASSERT_EQUAL(255, reg(INFRARED_LIGHT));
  TEST_ASSERT_EQUAL(8, roomCounts());  // 5 / 255 of 400, rounded
  TEST_ASSERT_EQUAL(400, infraredCounts());
  TEST_ASSERT_EQUAL(2, reg(REG_COMPLETED));
}

void test_a_brightness_after_a_frequency_uses_the_new_top() {
  programWrites(REG_PWM_FREQUENCY, 2000);
  programWrites(ROOM_LIGHT, 1);
  TEST_ASSERT_EQUAL(2, roomCounts());  // 1 / 255 of 400, rounded: not 0
  programWrites(ROOM_LIGHT, 254);
  TEST_ASSERT_EQUAL(398, roomCounts());  // not the top: the light still switches
}

void test_a_frequency_restarts_the_timer_from_0() {
  stubBoard.tcnt1 = 9000;
  programWrites(REG_PWM_FREQUENCY, 2000);
  TEST_ASSERT_EQUAL(0, stubBoard.tcnt1);
}

void test_a_frequency_outside_its_range_is_refused() {
  programWrites(REG_PWM_FREQUENCY, 390);
  const uint16_t values[] = {0, 2, 2001, 65535};
  for (const uint16_t value : values) {
    programWrites(REG_PWM_FREQUENCY, value);
    TEST_ASSERT_EQUAL(390, reg(REG_PWM_FREQUENCY));
    TEST_ASSERT_EQUAL(2051, stubBoard.icr1);
    TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  }
  TEST_ASSERT_EQUAL(4, reg(REG_REFUSED));
}

void test_an_accepted_frequency_clears_the_last_error() {
  programWrites(ROOM_LIGHT, 300);
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  programWrites(REG_PWM_FREQUENCY, 1000);
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
}

void test_a_bus_that_did_not_start_leaves_the_lights_off_and_blinks() {
  stubBoard = StubBoard();
  stubBoard.tccr1a = CORE_TCCR1A;
  stubBoard.tccr1b = CORE_TCCR1B;
  mazebus::bus = mazebus::State();
  stubBeginFails = true;
  setup();
  TEST_ASSERT_FALSE(busStarted);
  TEST_ASSERT_EQUAL(LOW, stubBoard.level[ROOM_PIN]);
  TEST_ASSERT_EQUAL(LOW, stubBoard.level[INFRARED_PIN]);
  TEST_ASSERT_EQUAL(CORE_TCCR1A, stubBoard.tccr1a);  // the timer does not drive the pins
  TEST_ASSERT_EQUAL(OUTPUT, stubBoard.mode[LED_BUILTIN]);
  stubMillis = 0;
  loop();
  TEST_ASSERT_EQUAL(HIGH, stubBoard.level[LED_BUILTIN]);
  stubMillis = BLINK_HALF_PERIOD_MS;
  loop();
  TEST_ASSERT_EQUAL(LOW, stubBoard.level[LED_BUILTIN]);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_setup_leaves_both_lights_off_and_the_board_idle);
  RUN_TEST(test_setup_starts_the_timer_at_490_hz_on_both_pins);
  RUN_TEST(test_a_brightness_goes_to_its_own_pin);
  RUN_TEST(test_full_brightness_is_the_top_and_off_is_0);
  RUN_TEST(test_a_brightness_above_255_is_refused);
  RUN_TEST(test_a_frequency_sets_the_top_and_the_prescaler);
  RUN_TEST(test_a_frequency_keeps_the_brightness_and_is_not_counted);
  RUN_TEST(test_a_brightness_after_a_frequency_uses_the_new_top);
  RUN_TEST(test_a_frequency_restarts_the_timer_from_0);
  RUN_TEST(test_a_frequency_outside_its_range_is_refused);
  RUN_TEST(test_an_accepted_frequency_clears_the_last_error);
  RUN_TEST(test_a_bus_that_did_not_start_leaves_the_lights_off_and_blinks);
  return UNITY_END();
}
