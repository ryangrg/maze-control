// Unit tests of the barrier sketch (src/barrier/main.cpp), run on a computer against
// test/stubs.
//   pio test -d Arduino -e native
// They test the logic: what is accepted and refused, the PWM value at every ms of a stroke,
// and the cycle count. The tests call the Timer2 interrupt themselves, once for each ms. The
// real signals and the actuator need a board (Arduino/bench).

#include <MazeBus.h>
#include <unity.h>

#include "../../src/barrier/main.cpp"

uint32_t stubMillis = 0;
StubRS485 RS485;
StubEEPROM EEPROM;
StubBoard stubBoard;
StubPortB PORTB;
bool stubBeginFails = false;
int stubDePinAtBegin = 0;

void stubPinWritten(uint8_t pin, uint8_t value) { stubBoard.level[pin] = value; }
uint8_t stubReadPinB() { return 0; }
void stubDelayMicroseconds(unsigned int) {}

static uint16_t reg(uint8_t address) { return busRead(address); }
static uint16_t raisePwm() { return stubBoard.ocr1a; }  // LPWM, D9, OC1A
static uint16_t lowerPwm() { return stubBoard.ocr1b; }  // RPWM, D10, OC1B
static bool enabled() {
  return stubBoard.level[R_EN_PIN] == HIGH && stubBoard.level[L_EN_PIN] == HIGH;
}
static bool disabled() {
  return stubBoard.level[R_EN_PIN] == LOW && stubBoard.level[L_EN_PIN] == LOW;
}

// One ms: the interrupt, then one pass of loop().
static void tick() {
  stubTimer2CompareA();
  stubMillis++;
  loop();
}
static void ticks(uint32_t count) {
  for (uint32_t i = 0; i < count; i++) {
    tick();
  }
}

// One request from the control program that writes registers 0 to 4, as it does for a
// stroke, then one pass of loop().
static void programSends(uint16_t command, uint16_t maxPwm, uint16_t middleMs, uint16_t stepMs,
                         uint16_t endMs) {
  mazebus::bus.server.holdingRegisterWrite(REG_MAX_PWM, maxPwm);
  mazebus::bus.server.holdingRegisterWrite(REG_MIDDLE_MS, middleMs);
  mazebus::bus.server.holdingRegisterWrite(REG_DECEL_STEP_MS, stepMs);
  mazebus::bus.server.holdingRegisterWrite(REG_END_MS, endMs);
  mazebus::bus.server.holdingRegisterWrite(REG_COMMAND, command);
  loop();
}
static void programCommands(uint16_t command) {
  mazebus::bus.server.holdingRegisterWrite(REG_COMMAND, command);
  loop();
}

static void restart() {
  stubBoard = StubBoard();
  mazebus::bus = mazebus::State();
  busStarted = false;
  running = COMMAND_NONE;
  cycles = 0;
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    stroke.phase = Phase::IDLE;
    stroke.ended = false;
    stroke.timedOut = false;
  }
  setup();
  loop();
}

void setUp() {
  EEPROM.erase();
  stubMillis = 1000;
  RS485 = StubRS485();
  stubBeginFails = false;
  restart();
}
void tearDown() {}

void test_setup_leaves_the_motor_off_and_the_board_idle() {
  TEST_ASSERT_TRUE(busStarted);
  TEST_ASSERT_EQUAL(BOARD_BARRIER, reg(REG_BOARD_TYPE));
  TEST_ASSERT_EQUAL(FIRMWARE_VERSION, reg(REG_VERSION));
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  for (const uint8_t pin : OUTPUT_PINS) {
    TEST_ASSERT_EQUAL(OUTPUT, stubBoard.mode[pin]);
    TEST_ASSERT_EQUAL(LOW, stubBoard.level[pin]);
  }
  TEST_ASSERT_EQUAL(0, raisePwm());
  TEST_ASSERT_EQUAL(0, lowerPwm());
  TEST_ASSERT_EQUAL(0, reg(REG_CYCLE_COUNT));
}

void test_setup_starts_both_timers() {
  TEST_ASSERT_EQUAL(_BV(COM1A1) | _BV(COM1B1) | _BV(WGM10), stubBoard.tccr1a);
  TEST_ASSERT_EQUAL(_BV(CS11) | _BV(CS10), stubBoard.tccr1b);  // prescaler 64: 490 Hz
  TEST_ASSERT_EQUAL(_BV(WGM21), stubBoard.tccr2a);
  TEST_ASSERT_EQUAL(_BV(CS22), stubBoard.tccr2b);  // prescaler 64
  TEST_ASSERT_EQUAL(249, stubBoard.ocr2a);         // 16 MHz / 64 / 250 = 1 kHz
  TEST_ASSERT_EQUAL(_BV(OCIE2A), stubBoard.timsk2);
}

void test_a_raise_runs_the_old_stroke_on_lpwm() {
  programSends(COMMAND_RAISE, 255, 500, 2, 300);
  TEST_ASSERT_EQUAL(COMMAND_NONE, reg(REG_COMMAND));
  TEST_ASSERT_EQUAL(255, reg(REG_MAX_PWM));  // registers 1 to 4 keep their values
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  TEST_ASSERT_TRUE(enabled());
  TEST_ASSERT_EQUAL(255, raisePwm());
  TEST_ASSERT_EQUAL(0, lowerPwm());

  ticks(500);  // the middle time, then the ramp holds the max PWM for one more step
  TEST_ASSERT_EQUAL(255, raisePwm());
  ticks(1);
  TEST_ASSERT_EQUAL(255, raisePwm());
  ticks(1);
  TEST_ASSERT_EQUAL(254, raisePwm());
  ticks(2);
  TEST_ASSERT_EQUAL(253, raisePwm());
  ticks(2 * (253 - 101));  // down to the floor plus 1
  TEST_ASSERT_EQUAL(101, raisePwm());
  ticks(2 + 300 - 1);  // its own step, then the end time
  TEST_ASSERT_EQUAL(101, raisePwm());
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  ticks(1);
  TEST_ASSERT_EQUAL(0, raisePwm());
  TEST_ASSERT_TRUE(disabled());
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(1, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(500 + (255 - 100) * 2 + 300, reg(REG_LAST_STROKE_MS));
  TEST_ASSERT_EQUAL(0, reg(REG_CYCLE_COUNT));  // a raise is not a cycle
  TEST_ASSERT_EQUAL(0, lowerPwm());
}

void test_a_lowering_runs_on_rpwm_to_its_own_floor_and_counts_a_cycle() {
  programSends(COMMAND_LOWER, 200, 400, 1, 100);
  TEST_ASSERT_EQUAL(COMMAND_LOWER, reg(REG_STATE));
  TEST_ASSERT_TRUE(enabled());
  TEST_ASSERT_EQUAL(200, lowerPwm());
  TEST_ASSERT_EQUAL(0, raisePwm());
  ticks(400 + (200 - 70));
  TEST_ASSERT_EQUAL(71, lowerPwm());
  ticks(99);
  TEST_ASSERT_EQUAL(COMMAND_LOWER, reg(REG_STATE));
  ticks(1);
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(0, lowerPwm());
  TEST_ASSERT_TRUE(disabled());
  TEST_ASSERT_EQUAL(400 + 130 + 100, reg(REG_LAST_STROKE_MS));
  TEST_ASSERT_EQUAL(1, reg(REG_CYCLE_COUNT));
  int32_t stored = 0;
  EEPROM.get(EEPROM_CYCLES_ADDRESS, stored);
  TEST_ASSERT_EQUAL(1, stored);
}

void test_a_max_pwm_at_the_floor_is_the_middle_time_alone() {
  programSends(COMMAND_RAISE, 100, 250, 5, 300);
  TEST_ASSERT_EQUAL(100, raisePwm());
  ticks(249);
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  ticks(1);
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(0, raisePwm());
  TEST_ASSERT_EQUAL(250, reg(REG_LAST_STROKE_MS));
}

void test_the_stroke_does_not_depend_on_loop() {
  programSends(COMMAND_RAISE, 255, 100, 1, 50);
  for (int i = 0; i < 100 + 155 + 50; i++) {
    stubTimer2CompareA();  // loop() is held up, as during a long poll of the bus
  }
  TEST_ASSERT_EQUAL(0, raisePwm());
  TEST_ASSERT_TRUE(disabled());
  loop();
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(1, reg(REG_COMPLETED));
}

void test_a_command_during_a_stroke_is_refused_and_not_kept() {
  programSends(COMMAND_RAISE, 255, 500, 1, 300);
  ticks(100);
  programSends(COMMAND_LOWER, 255, 500, 1, 300);
  TEST_ASSERT_EQUAL(COMMAND_NONE, reg(REG_COMMAND));
  TEST_ASSERT_EQUAL(1, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(ERROR_BUSY, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(255, raisePwm());
  TEST_ASSERT_EQUAL(0, lowerPwm());
  ticks(400 + 155 + 300);
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(1, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(0, reg(REG_CYCLE_COUNT));  // the refused lowering never ran
}

void test_stop_ends_a_stroke_at_once_and_is_not_counted() {
  programSends(COMMAND_LOWER, 255, 500, 1, 300);
  ticks(120);
  programCommands(COMMAND_STOP);
  TEST_ASSERT_EQUAL(COMMAND_NONE, reg(REG_COMMAND));
  TEST_ASSERT_EQUAL(0, lowerPwm());
  TEST_ASSERT_TRUE(disabled());
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(120, reg(REG_LAST_STROKE_MS));
  ticks(2000);
  TEST_ASSERT_EQUAL(0, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(0, reg(REG_CYCLE_COUNT));
  programCommands(COMMAND_STOP);  // also accepted at rest
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
}

void test_values_out_of_range_are_refused_and_nothing_moves() {
  programSends(COMMAND_RAISE, 256, 500, 1, 300);  // above 255
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  programSends(COMMAND_RAISE, 255, 500, 0, 300);  // a ramp with no step time
  programSends(COMMAND_LOWER, 71, 500, 0, 300);
  programSends(COMMAND_RAISE, 255, 9000, 5, 300);  // 10075 ms, above the longest stroke
  programSends(COMMAND_SIMULATE_RAISE, 0, 6000, 0, 4001);
  TEST_ASSERT_EQUAL(5, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(COMMAND_NONE, reg(REG_COMMAND));
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_TRUE(disabled());
  TEST_ASSERT_EQUAL(0, raisePwm());
  TEST_ASSERT_EQUAL(0, lowerPwm());
  programSends(COMMAND_RAISE, 100, 500, 0, 300);  // no ramp, so a step of 0 is allowed
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
}

void test_the_longest_stroke_is_accepted_and_ends_without_a_fault() {
  programSends(COMMAND_RAISE, 255, STROKE_LIMIT_MS - 155 - 300, 1, 300);
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  ticks(STROKE_LIMIT_MS);
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(1, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(STROKE_LIMIT_MS, reg(REG_LAST_STROKE_MS));
}

void test_an_unknown_command_is_refused() {
  programCommands(4);
  TEST_ASSERT_EQUAL(COMMAND_NONE, reg(REG_COMMAND));
  TEST_ASSERT_EQUAL(1, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(ERROR_UNKNOWN, reg(REG_LAST_ERROR));
  programCommands(8);
  TEST_ASSERT_EQUAL(2, reg(REG_REFUSED));
  TEST_ASSERT_TRUE(disabled());
}

void test_command_5_sets_the_cycle_count() {
  mazebus::bus.server.holdingRegisterWrite(REG_NEW_CYCLE_COUNT, 1234);
  programCommands(COMMAND_SET_CYCLE_COUNT);
  TEST_ASSERT_EQUAL(1234, reg(REG_CYCLE_COUNT));
  TEST_ASSERT_EQUAL(0, reg(REG_COMPLETED));
  programSends(COMMAND_LOWER, 70, 10, 0, 0);
  ticks(10);
  TEST_ASSERT_EQUAL(1235, reg(REG_CYCLE_COUNT));
  restart();
  TEST_ASSERT_EQUAL(1235, reg(REG_CYCLE_COUNT));  // kept in the EEPROM
}

void test_a_count_above_65535_is_kept_whole_in_the_eeprom() {
  const int32_t before = 70000;
  EEPROM.put(EEPROM_CYCLES_ADDRESS, before);
  restart();
  TEST_ASSERT_EQUAL(70000 - 65536, reg(REG_CYCLE_COUNT));  // the low 16 bits
  programSends(COMMAND_LOWER, 70, 10, 0, 0);
  ticks(10);
  int32_t stored = 0;
  EEPROM.get(EEPROM_CYCLES_ADDRESS, stored);
  TEST_ASSERT_EQUAL(70001, stored);
}

void test_a_simulation_waits_with_the_motor_off_and_sets_the_led() {
  programSends(COMMAND_SIMULATE_RAISE, 255, 200, 1, 100);
  TEST_ASSERT_EQUAL(COMMAND_SIMULATE_RAISE, reg(REG_STATE));
  TEST_ASSERT_TRUE(disabled());
  TEST_ASSERT_EQUAL(0, raisePwm());
  ticks(299);
  TEST_ASSERT_EQUAL(LOW, stubBoard.level[LED_BUILTIN]);
  ticks(1);
  TEST_ASSERT_EQUAL(HIGH, stubBoard.level[LED_BUILTIN]);
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(1, reg(REG_COMPLETED));
  programSends(COMMAND_SIMULATE_LOWER, 255, 200, 1, 100);
  ticks(300);
  TEST_ASSERT_EQUAL(LOW, stubBoard.level[LED_BUILTIN]);
  TEST_ASSERT_EQUAL(2, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(0, reg(REG_CYCLE_COUNT));  // a simulated lowering is not a cycle
}

void test_the_interrupt_stops_a_stroke_at_the_longest_time_with_a_fault() {
  programSends(COMMAND_LOWER, 255, 500, 1, 300);
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    stroke.middleMs = 60000;  // a stroke that could not have been accepted
  }
  ticks(STROKE_LIMIT_MS - 1);
  TEST_ASSERT_EQUAL(COMMAND_LOWER, reg(REG_STATE));
  TEST_ASSERT_TRUE(enabled());
  ticks(1);
  TEST_ASSERT_EQUAL(0, lowerPwm());
  TEST_ASSERT_TRUE(disabled());
  TEST_ASSERT_EQUAL(STATE_FAULT, reg(REG_STATE));
  TEST_ASSERT_EQUAL(ERROR_MAX_TIME, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(0, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(0, reg(REG_CYCLE_COUNT));
  TEST_ASSERT_EQUAL(STROKE_LIMIT_MS, reg(REG_LAST_STROKE_MS));
  programSends(COMMAND_RAISE, 255, 500, 1, 300);  // the next accepted command clears it
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
}

void test_a_settings_command_is_refused_during_a_stroke() {
  programSends(COMMAND_RAISE, 255, 500, 1, 300);
  mazebus::bus.server.holdingRegisterWrite(REG_SETTINGS_COMMAND, SETTINGS_SAVE);
  tick();
  TEST_ASSERT_EQUAL(ERROR_BUSY, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
}

void test_a_bus_that_did_not_start_leaves_the_motor_off_and_blinks() {
  stubBoard = StubBoard();
  mazebus::bus = mazebus::State();
  stubBeginFails = true;
  setup();
  TEST_ASSERT_FALSE(busStarted);
  TEST_ASSERT_TRUE(disabled());
  TEST_ASSERT_EQUAL(0, raisePwm());
  TEST_ASSERT_EQUAL(0, lowerPwm());
  TEST_ASSERT_EQUAL(0, stubBoard.timsk2);  // no stroke can start
  stubMillis = 0;
  loop();
  TEST_ASSERT_EQUAL(HIGH, stubBoard.level[LED_BUILTIN]);
  stubMillis = BLINK_HALF_PERIOD_MS;
  loop();
  TEST_ASSERT_EQUAL(LOW, stubBoard.level[LED_BUILTIN]);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_setup_leaves_the_motor_off_and_the_board_idle);
  RUN_TEST(test_setup_starts_both_timers);
  RUN_TEST(test_a_raise_runs_the_old_stroke_on_lpwm);
  RUN_TEST(test_a_lowering_runs_on_rpwm_to_its_own_floor_and_counts_a_cycle);
  RUN_TEST(test_a_max_pwm_at_the_floor_is_the_middle_time_alone);
  RUN_TEST(test_the_stroke_does_not_depend_on_loop);
  RUN_TEST(test_a_command_during_a_stroke_is_refused_and_not_kept);
  RUN_TEST(test_stop_ends_a_stroke_at_once_and_is_not_counted);
  RUN_TEST(test_values_out_of_range_are_refused_and_nothing_moves);
  RUN_TEST(test_the_longest_stroke_is_accepted_and_ends_without_a_fault);
  RUN_TEST(test_an_unknown_command_is_refused);
  RUN_TEST(test_command_5_sets_the_cycle_count);
  RUN_TEST(test_a_count_above_65535_is_kept_whole_in_the_eeprom);
  RUN_TEST(test_a_simulation_waits_with_the_motor_off_and_sets_the_led);
  RUN_TEST(test_the_interrupt_stops_a_stroke_at_the_longest_time_with_a_fault);
  RUN_TEST(test_a_settings_command_is_refused_during_a_stroke);
  RUN_TEST(test_a_bus_that_did_not_start_leaves_the_motor_off_and_blinks);
  return UNITY_END();
}
