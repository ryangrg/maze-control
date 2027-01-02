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

// What the analog converter reads at A0 (R_IS) and A1 (L_IS), in counts.
static uint16_t pinCount[CURRENT_CHANNELS] = {0, 0};
static void currentIs(uint16_t count) {  // the same on both pins
  pinCount[0] = count;
  pinCount[1] = count;
}
constexpr uint8_t R_IS = 0;  // the driven side of a lowering
constexpr uint8_t L_IS = 1;  // the driven side of a raise

// One PWM period: Timer1 passes 0, and the two conversions it starts are done.
static void pwmPeriod() {
  stubTimer1Overflow();
  for (uint8_t i = 0; i < CURRENT_CHANNELS; i++) {
    stubBoard.adc = pinCount[stubBoard.admux & ADC_CHANNEL_MASK];
    stubAdcDone();
  }
}

// One ms: a PWM period every second ms, the 1 kHz interrupt, then one pass of loop().
static void tick() {
  if (stubMillis % 2 == 0) {
    pwmPeriod();
  }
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
static void programSends(uint16_t command, uint16_t maxPwm, uint16_t middleMs, uint16_t rampMs,
                         uint16_t endMs) {
  mazebus::bus.server.holdingRegisterWrite(REG_MAX_PWM, maxPwm);
  mazebus::bus.server.holdingRegisterWrite(REG_MIDDLE_MS, middleMs);
  mazebus::bus.server.holdingRegisterWrite(REG_RAMP_MS, rampMs);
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
  sensing = SENSING_DEFAULTS;
  pinCount[0] = 0;
  pinCount[1] = 0;
  ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
    stroke.phase = Phase::IDLE;
    stroke.outcome = Outcome::NONE;
    currentSum[0] = 0;
    currentSum[1] = 0;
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
  programSends(COMMAND_RAISE, 255, 500, 310, 300);
  TEST_ASSERT_EQUAL(COMMAND_NONE, reg(REG_COMMAND));
  TEST_ASSERT_EQUAL(255, reg(REG_MAX_PWM));  // registers 1 to 4 keep their values
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  TEST_ASSERT_TRUE(enabled());
  TEST_ASSERT_EQUAL(255, raisePwm());
  TEST_ASSERT_EQUAL(0, lowerPwm());

  ticks(500);  // the middle time, then one value down every 2 ms
  TEST_ASSERT_EQUAL(255, raisePwm());
  ticks(1);
  TEST_ASSERT_EQUAL(255, raisePwm());
  ticks(1);
  TEST_ASSERT_EQUAL(254, raisePwm());
  ticks(2);
  TEST_ASSERT_EQUAL(253, raisePwm());
  ticks(2 * (253 - 101));  // down to the floor plus 1
  TEST_ASSERT_EQUAL(101, raisePwm());
  ticks(2 + 300 - 1);  // the ramp's last 2 ms, then the end time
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
  programSends(COMMAND_LOWER, 200, 400, 130, 100);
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

void test_a_ramp_time_of_any_length_goes_down_evenly() {
  programSends(COMMAND_RAISE, 255, 400, 250, 300);  // 155 values in 250 ms
  ticks(400 + 125);
  TEST_ASSERT_UINT16_WITHIN(1, 178, raisePwm());  // half way
  ticks(125);
  TEST_ASSERT_EQUAL(101, raisePwm());  // the floor plus 1, and the end time has begun
  ticks(299);
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  ticks(1);
  TEST_ASSERT_EQUAL(950, reg(REG_LAST_STROKE_MS));
  programSends(COMMAND_LOWER, 255, 400, 100, 300);  // 185 values in 100 ms, two in some ms
  ticks(400 + 50);
  TEST_ASSERT_UINT16_WITHIN(1, 163, lowerPwm());
  ticks(50);
  TEST_ASSERT_EQUAL(71, lowerPwm());
  ticks(300);
  TEST_ASSERT_EQUAL(800, reg(REG_LAST_STROKE_MS));
}

void test_a_ramp_shorter_than_20_ms_is_refused() {
  programSends(COMMAND_RAISE, 255, 500, 19, 300);  // as from a program that sends a step
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_TRUE(disabled());
  programSends(COMMAND_RAISE, 255, 500, 20, 300);
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
}

void test_the_stroke_does_not_depend_on_loop() {
  programSends(COMMAND_RAISE, 255, 100, 155, 50);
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
  programSends(COMMAND_RAISE, 255, 500, 155, 300);
  ticks(100);
  programSends(COMMAND_LOWER, 255, 500, 185, 300);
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
  programSends(COMMAND_LOWER, 255, 500, 185, 300);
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
  programSends(COMMAND_RAISE, 256, 500, 155, 300);  // above 255
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  programSends(COMMAND_RAISE, 255, 500, 0, 300);  // a ramp with no time
  programSends(COMMAND_LOWER, 71, 500, 0, 300);
  programSends(COMMAND_RAISE, 255, 9000, 775, 300);  // 10075 ms, above the longest stroke
  programSends(COMMAND_SIMULATE_RAISE, 0, 6000, 0, 4001);
  TEST_ASSERT_EQUAL(5, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(COMMAND_NONE, reg(REG_COMMAND));
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_TRUE(disabled());
  TEST_ASSERT_EQUAL(0, raisePwm());
  TEST_ASSERT_EQUAL(0, lowerPwm());
  programSends(COMMAND_RAISE, 100, 500, 0, 300);  // no ramp, so a ramp time of 0 is allowed
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
}

void test_the_longest_stroke_is_accepted_and_ends_without_a_fault() {
  programSends(COMMAND_RAISE, 255, STROKE_LIMIT_MS - 155 - 300, 155, 300);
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
  programCommands(9);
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
  programSends(COMMAND_LOWER, 255, 500, 185, 300);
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
  programSends(COMMAND_RAISE, 255, 500, 155, 300);  // the next accepted command clears it
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
}

void test_a_settings_command_is_refused_during_a_stroke() {
  programSends(COMMAND_RAISE, 255, 500, 155, 300);
  mazebus::bus.server.holdingRegisterWrite(REG_SETTINGS_COMMAND, SETTINGS_SAVE);
  tick();
  TEST_ASSERT_EQUAL(ERROR_BUSY, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
}

// Write the sensing registers as the control program does, then one pass of loop().
static void programSetsSensing(uint16_t on, uint16_t fall, uint16_t jamLevel, uint16_t holdMs,
                               uint16_t blankMs) {
  mazebus::bus.server.holdingRegisterWrite(REG_SENSING, on);
  mazebus::bus.server.holdingRegisterWrite(REG_FALL, fall);
  mazebus::bus.server.holdingRegisterWrite(REG_JAM_LEVEL, jamLevel);
  mazebus::bus.server.holdingRegisterWrite(REG_HOLD_MS, holdMs);
  mazebus::bus.server.holdingRegisterWrite(REG_BLANK_MS, blankMs);
  loop();
}

void test_setup_starts_the_converter_with_the_sensing_off() {
  TEST_ASSERT_EQUAL(_BV(TOIE1), stubBoard.timsk1);  // a reading in every PWM period
  TEST_ASSERT_EQUAL(0, stubBoard.adcsra);           // none before the first period
  stubTimer1Overflow();
  TEST_ASSERT_EQUAL(ADC_REFERENCE, stubBoard.admux);  // A0 first
  TEST_ASSERT_EQUAL(ADC_START, stubBoard.adcsra);
  stubAdcDone();
  TEST_ASSERT_EQUAL(ADC_REFERENCE | 1, stubBoard.admux);  // then A1
  stubAdcDone();
  TEST_ASSERT_EQUAL(ADC_REFERENCE | 1, stubBoard.admux);  // and no third
  TEST_ASSERT_EQUAL(0, reg(REG_SENSING));
  TEST_ASSERT_EQUAL(0, reg(REG_FALL));
  TEST_ASSERT_EQUAL(0, reg(REG_JAM_LEVEL));
  TEST_ASSERT_EQUAL(20, reg(REG_HOLD_MS));
  TEST_ASSERT_EQUAL(150, reg(REG_BLANK_MS));
}

void test_both_readings_are_shown_at_rest_with_the_sensing_off() {
  pinCount[0] = 400;
  pinCount[1] = 90;
  ticks(200);
  TEST_ASSERT_UINT16_WITHIN(2, 400, reg(REG_CURRENT_R));
  TEST_ASSERT_UINT16_WITHIN(2, 90, reg(REG_CURRENT_L));
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
}

void test_with_the_sensing_off_no_current_changes_a_stroke() {
  // Levels are set but the sensing is off, as on a board with no circuit and floating pins.
  programSetsSensing(0, 50, 600, 20, 150);
  const uint16_t counts[] = {0, 1023};
  for (const uint16_t count : counts) {
    currentIs(count);
    programSends(COMMAND_RAISE, 255, 500, 155, 300);
    ticks(954);
    TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
    ticks(1);
    TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
    TEST_ASSERT_EQUAL(955, reg(REG_LAST_STROKE_MS));
    TEST_ASSERT_EQUAL(1, reg(REG_ENDED_BY));  // its time
  }
  TEST_ASSERT_EQUAL(2, reg(REG_COMPLETED));
  TEST_ASSERT_UINT16_WITHIN(2, 1023, reg(REG_PEAK));  // the peak is noted all the same
}

void test_a_fall_of_the_current_in_the_end_time_ends_the_stroke_as_completed() {
  programSetsSensing(1, 15, 0, 20, 150);
  pinCount[R_IS] = 90;  // the motor runs
  pinCount[L_IS] = 75;  // the other side rests at a value of its own
  programSends(COMMAND_LOWER, 255, 400, 185, 600);
  ticks(400);
  pinCount[R_IS] = 120;  // the reading rises while the motor slows
  ticks(285);            // 100 ms into the end time
  TEST_ASSERT_EQUAL(COMMAND_LOWER, reg(REG_STATE));
  pinCount[R_IS] = 65;  // the actuator's limit switch opens
  ticks(60);
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_TRUE(disabled());
  TEST_ASSERT_EQUAL(0, lowerPwm());
  TEST_ASSERT_EQUAL(2, reg(REG_ENDED_BY));  // the fall
  TEST_ASSERT_EQUAL(1, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(1, reg(REG_CYCLE_COUNT));  // a lowering that ended this way is a cycle
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
  // 685 ms, then the smoothing falls by 15 within about 8 ms, then the 20 ms hold
  TEST_ASSERT_UINT16_WITHIN(12, 714, reg(REG_LAST_STROKE_MS));
  TEST_ASSERT_UINT16_WITHIN(2, 120, reg(REG_PEAK));
}

void test_a_fall_of_the_current_in_the_ramp_ends_the_stroke() {
  programSetsSensing(1, 15, 0, 20, 150);
  pinCount[L_IS] = 100;
  pinCount[R_IS] = 63;
  programSends(COMMAND_RAISE, 255, 400, 310, 300);
  ticks(500);  // 100 ms into the ramp
  pinCount[L_IS] = 77;
  ticks(60);
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_TRUE(disabled());
  TEST_ASSERT_EQUAL(0, raisePwm());
  TEST_ASSERT_EQUAL(2, reg(REG_ENDED_BY));
  TEST_ASSERT_UINT16_WITHIN(15, 535, reg(REG_LAST_STROKE_MS));
}

void test_a_fall_at_full_power_is_not_checked_and_the_stroke_ends_by_its_time() {
  programSetsSensing(1, 15, 0, 20, 150);
  currentIs(100);
  programSends(COMMAND_RAISE, 255, 600, 155, 300);  // 1055 ms in all
  ticks(300);
  currentIs(60);  // the limit switch opens before the ramp
  ticks(754);
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  ticks(1);
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(1055, reg(REG_LAST_STROKE_MS));
  TEST_ASSERT_EQUAL(1, reg(REG_ENDED_BY));  // its time: the end time is the time-out
}

void test_a_dip_smaller_than_the_fall_value_does_not_end_the_stroke() {
  programSetsSensing(1, 15, 0, 20, 150);
  currentIs(100);
  programSends(COMMAND_RAISE, 255, 400, 155, 300);  // 855 ms in all
  ticks(600);
  currentIs(90);  // 10 below, in the end time
  ticks(254);
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  ticks(1);
  TEST_ASSERT_EQUAL(1, reg(REG_ENDED_BY));
}

void test_a_fall_shorter_than_the_hold_time_does_not_end_the_stroke() {
  programSetsSensing(1, 15, 0, 20, 150);
  currentIs(100);
  programSends(COMMAND_RAISE, 255, 400, 155, 300);
  ticks(600);
  currentIs(40);
  ticks(6);  // deep, but so short that the smoothed reading is back within the 20 ms
  currentIs(100);
  ticks(248);
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  ticks(1);
  TEST_ASSERT_EQUAL(855, reg(REG_LAST_STROKE_MS));
  TEST_ASSERT_EQUAL(1, reg(REG_ENDED_BY));
}

void test_a_fall_value_of_0_turns_the_check_off() {
  programSetsSensing(1, 0, 0, 20, 150);
  currentIs(100);
  programSends(COMMAND_RAISE, 255, 400, 155, 300);
  ticks(600);
  currentIs(0);
  ticks(255);
  TEST_ASSERT_EQUAL(855, reg(REG_LAST_STROKE_MS));
  TEST_ASSERT_EQUAL(1, reg(REG_ENDED_BY));
}

void test_a_current_at_the_jam_level_stops_the_stroke_with_a_fault() {
  programSetsSensing(1, 0, 600, 20, 150);
  currentIs(300);
  programSends(COMMAND_LOWER, 255, 2000, 185, 300);
  ticks(500);
  currentIs(900);  // the barrier is blocked
  ticks(100);
  TEST_ASSERT_EQUAL(STATE_FAULT, reg(REG_STATE));
  TEST_ASSERT_EQUAL(ERROR_BLOCKED, reg(REG_LAST_ERROR));
  TEST_ASSERT_TRUE(disabled());
  TEST_ASSERT_EQUAL(0, lowerPwm());
  TEST_ASSERT_EQUAL(4, reg(REG_ENDED_BY));
  TEST_ASSERT_EQUAL(0, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(0, reg(REG_CYCLE_COUNT));
  TEST_ASSERT_UINT16_WITHIN(25, 535, reg(REG_LAST_STROKE_MS));
  programSends(COMMAND_RAISE, 255, 500, 155, 300);  // the next accepted command clears it
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
}

void test_a_peak_shorter_than_the_hold_time_does_not_stop_the_stroke() {
  programSetsSensing(1, 0, 600, 100, 150);
  currentIs(300);
  programSends(COMMAND_RAISE, 255, 2000, 155, 300);
  ticks(500);
  currentIs(900);
  ticks(60);  // above the jam level for less than 100 ms
  currentIs(300);
  ticks(200);
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  ticks(1695);  // 2455 ms in all
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(2455, reg(REG_LAST_STROKE_MS));
  TEST_ASSERT_EQUAL(1, reg(REG_ENDED_BY));
  TEST_ASSERT_UINT16_WITHIN(15, 890, reg(REG_PEAK));  // 60 ms is too short to settle
}

void test_only_the_driven_side_is_checked() {
  programSetsSensing(1, 15, 600, 20, 150);
  pinCount[L_IS] = 100;  // a raise drives this side
  pinCount[R_IS] = 900;  // above the jam level on the other side
  programSends(COMMAND_RAISE, 255, 400, 155, 300);
  ticks(600);
  pinCount[R_IS] = 0;  // and a fall on the other side, in the end time
  ticks(254);
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
  ticks(1);
  TEST_ASSERT_EQUAL(1, reg(REG_ENDED_BY));
  TEST_ASSERT_UINT16_WITHIN(2, 100, reg(REG_PEAK));
  pinCount[R_IS] = 100;  // a lowering drives the other side
  pinCount[L_IS] = 900;
  programSends(COMMAND_LOWER, 255, 400, 185, 300);
  ticks(100);
  pinCount[R_IS] = 900;
  ticks(200);
  TEST_ASSERT_EQUAL(STATE_FAULT, reg(REG_STATE));
  TEST_ASSERT_EQUAL(ERROR_BLOCKED, reg(REG_LAST_ERROR));
}

void test_a_simulation_is_not_ended_by_the_current() {
  programSetsSensing(1, 50, 600, 20, 0);
  currentIs(0);
  programSends(COMMAND_SIMULATE_RAISE, 0, 400, 0, 100);
  ticks(499);
  TEST_ASSERT_EQUAL(COMMAND_SIMULATE_RAISE, reg(REG_STATE));
  ticks(1);
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(1, reg(REG_ENDED_BY));
}

void test_a_stop_is_reported_in_the_ended_by_register() {
  programSends(COMMAND_RAISE, 255, 500, 155, 300);
  ticks(100);
  programCommands(COMMAND_STOP);
  TEST_ASSERT_EQUAL(3, reg(REG_ENDED_BY));
}

void test_sensing_values_out_of_range_are_refused_and_put_back() {
  programSetsSensing(2, 0, 0, 20, 150);
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(0, reg(REG_SENSING));
  programSetsSensing(1, 1024, 0, 20, 150);
  TEST_ASSERT_EQUAL(0, reg(REG_SENSING));  // nothing of a refused request is kept
  TEST_ASSERT_EQUAL(0, reg(REG_FALL));
  programSetsSensing(1, 0, 1024, 20, 150);
  TEST_ASSERT_EQUAL(0, reg(REG_JAM_LEVEL));
  programSetsSensing(1, 0, 0, 0, 150);
  TEST_ASSERT_EQUAL(20, reg(REG_HOLD_MS));
  programSetsSensing(1, 0, 0, 1001, 150);
  TEST_ASSERT_EQUAL(20, reg(REG_HOLD_MS));
  programSetsSensing(1, 0, 0, 20, 5001);
  TEST_ASSERT_EQUAL(150, reg(REG_BLANK_MS));
  TEST_ASSERT_EQUAL(6, reg(REG_REFUSED));
  programSetsSensing(1, 1023, 1023, 1000, 5000);  // the largest values are taken
  TEST_ASSERT_EQUAL(1, reg(REG_SENSING));
  TEST_ASSERT_EQUAL(5000, reg(REG_BLANK_MS));
  TEST_ASSERT_EQUAL(6, reg(REG_REFUSED));
}

void test_a_sensing_change_during_a_stroke_is_refused_and_put_back() {
  programSends(COMMAND_RAISE, 255, 500, 155, 300);
  programSetsSensing(1, 50, 600, 20, 150);
  TEST_ASSERT_EQUAL(ERROR_BUSY, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(0, reg(REG_SENSING));
  TEST_ASSERT_EQUAL(0, reg(REG_JAM_LEVEL));
  TEST_ASSERT_EQUAL(COMMAND_RAISE, reg(REG_STATE));
}

void test_command_8_saves_the_sensing_values_for_the_next_start() {
  programSetsSensing(1, 40, 700, 35, 250);
  restart();  // not saved: the defaults are back
  TEST_ASSERT_EQUAL(0, reg(REG_SENSING));
  programSetsSensing(1, 40, 700, 35, 250);
  programCommands(COMMAND_SAVE_SENSING);
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
  restart();
  TEST_ASSERT_EQUAL(1, reg(REG_SENSING));
  TEST_ASSERT_EQUAL(40, reg(REG_FALL));
  TEST_ASSERT_EQUAL(700, reg(REG_JAM_LEVEL));
  TEST_ASSERT_EQUAL(35, reg(REG_HOLD_MS));
  TEST_ASSERT_EQUAL(250, reg(REG_BLANK_MS));
  TEST_ASSERT_EQUAL(0, reg(REG_CYCLE_COUNT));  // the cycle count's cells are untouched
}

void test_damaged_saved_sensing_values_give_the_defaults() {
  programSetsSensing(1, 40, 700, 35, 250);
  programCommands(COMMAND_SAVE_SENSING);
  EEPROM.cells[EEPROM_SENSING_ADDRESS + 3]++;  // one cell changed
  restart();
  TEST_ASSERT_EQUAL(0, reg(REG_SENSING));
  TEST_ASSERT_EQUAL(20, reg(REG_HOLD_MS));
  TEST_ASSERT_EQUAL(150, reg(REG_BLANK_MS));
}

void test_saved_values_of_the_older_layout_are_not_read() {
  programSetsSensing(1, 40, 700, 35, 250);
  programCommands(COMMAND_SAVE_SENSING);
  EEPROM.cells[EEPROM_SENSING_ADDRESS]--;                      // layout 1, with an end level
  EEPROM.cells[EEPROM_SENSING_ADDRESS + SENSING_BYTES - 1]++;  // and a check byte that fits
  restart();
  TEST_ASSERT_EQUAL(0, reg(REG_SENSING));
  TEST_ASSERT_EQUAL(0, reg(REG_FALL));
}

void test_the_position_register_follows_the_strokes() {
  TEST_ASSERT_EQUAL(0, reg(REG_POSITION));  // not known after a restart
  currentIs(100);
  programSends(COMMAND_RAISE, 255, 400, 155, 300);
  TEST_ASSERT_EQUAL(0, reg(REG_POSITION));
  ticks(855);
  TEST_ASSERT_EQUAL(3, reg(REG_POSITION));  // up, by its time only
  programSends(COMMAND_SIMULATE_LOWER, 0, 50, 0, 0);
  ticks(50);
  TEST_ASSERT_EQUAL(3, reg(REG_POSITION));  // a simulation moves nothing
  programSends(COMMAND_LOWER, 255, 400, 185, 300);
  TEST_ASSERT_EQUAL(0, reg(REG_POSITION));  // on the way
  ticks(885);
  TEST_ASSERT_EQUAL(4, reg(REG_POSITION));
  programSends(COMMAND_RAISE, 255, 400, 155, 300);
  ticks(100);
  programCommands(COMMAND_STOP);
  TEST_ASSERT_EQUAL(0, reg(REG_POSITION));  // stopped somewhere on the way
}

void test_a_stroke_ended_by_the_fall_shows_the_position() {
  programSetsSensing(1, 15, 600, 20, 150);
  currentIs(100);
  programSends(COMMAND_RAISE, 255, 400, 155, 300);
  ticks(600);
  currentIs(70);
  ticks(60);
  TEST_ASSERT_EQUAL(2, reg(REG_ENDED_BY));
  TEST_ASSERT_EQUAL(1, reg(REG_POSITION));  // up
  currentIs(100);
  programSends(COMMAND_LOWER, 255, 400, 185, 300);
  ticks(700);
  currentIs(70);
  ticks(60);
  TEST_ASSERT_EQUAL(2, reg(REG_POSITION));  // down
  currentIs(100);
  programSends(COMMAND_RAISE, 255, 400, 155, 300);
  ticks(300);
  currentIs(900);  // blocked
  ticks(100);
  TEST_ASSERT_EQUAL(STATE_FAULT, reg(REG_STATE));
  TEST_ASSERT_EQUAL(0, reg(REG_POSITION));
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
  RUN_TEST(test_a_ramp_time_of_any_length_goes_down_evenly);
  RUN_TEST(test_a_ramp_shorter_than_20_ms_is_refused);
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
  RUN_TEST(test_setup_starts_the_converter_with_the_sensing_off);
  RUN_TEST(test_both_readings_are_shown_at_rest_with_the_sensing_off);
  RUN_TEST(test_with_the_sensing_off_no_current_changes_a_stroke);
  RUN_TEST(test_a_fall_of_the_current_in_the_end_time_ends_the_stroke_as_completed);
  RUN_TEST(test_a_fall_of_the_current_in_the_ramp_ends_the_stroke);
  RUN_TEST(test_a_fall_at_full_power_is_not_checked_and_the_stroke_ends_by_its_time);
  RUN_TEST(test_a_dip_smaller_than_the_fall_value_does_not_end_the_stroke);
  RUN_TEST(test_a_fall_shorter_than_the_hold_time_does_not_end_the_stroke);
  RUN_TEST(test_a_fall_value_of_0_turns_the_check_off);
  RUN_TEST(test_a_current_at_the_jam_level_stops_the_stroke_with_a_fault);
  RUN_TEST(test_a_peak_shorter_than_the_hold_time_does_not_stop_the_stroke);
  RUN_TEST(test_only_the_driven_side_is_checked);
  RUN_TEST(test_a_simulation_is_not_ended_by_the_current);
  RUN_TEST(test_a_stop_is_reported_in_the_ended_by_register);
  RUN_TEST(test_sensing_values_out_of_range_are_refused_and_put_back);
  RUN_TEST(test_a_sensing_change_during_a_stroke_is_refused_and_put_back);
  RUN_TEST(test_command_8_saves_the_sensing_values_for_the_next_start);
  RUN_TEST(test_damaged_saved_sensing_values_give_the_defaults);
  RUN_TEST(test_saved_values_of_the_older_layout_are_not_read);
  RUN_TEST(test_the_position_register_follows_the_strokes);
  RUN_TEST(test_a_stroke_ended_by_the_fall_shows_the_position);
  RUN_TEST(test_a_bus_that_did_not_start_leaves_the_motor_off_and_blinks);
  return UNITY_END();
}
