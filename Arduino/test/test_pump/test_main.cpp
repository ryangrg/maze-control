// Unit tests of the pump sketch (src/pump/main.cpp), run on a computer against test/stubs
// and a model of Timer1 in this file.
//   pio test -d Arduino -e native
// They test the logic: step counts, direction, the ramp, refusals, stop and fault. The real
// timer, the time of the interrupt and the motor need a board (Arduino/bench).

#include <MazeBus.h>
#include <unity.h>

#include <vector>

void stubTimer1CompareA();
#include "../../src/pump/main.cpp"

uint32_t stubMillis = 0;
StubRS485 RS485;
StubEEPROM EEPROM;
StubBoard stubBoard;
StubPortB PORTB;
bool stubBeginFails = false;
int stubDePinAtBegin = 0;

constexpr uint16_t MODEL_TICKS_PER_MS = 250;
constexpr uint8_t CLOCK_BITS = _BV(CS12) | _BV(CS11) | _BV(CS10);

struct Step {
  uint32_t tick;
  bool forward;
  bool byTimer;
};

// The model of Timer1 in fast PWM with ICR1 as the top and OC1A (D9) cleared at OCR1A.
static uint32_t nowTicks = 0;
static bool timerPin = false;        // what the timer drives on D9
static uint16_t interruptDelay = 0;  // counts between a match and the start of its interrupt
static uint16_t interruptWait = 0;
static bool interruptWaits = false;
static std::vector<Step> steps;

static void recordStep(bool byTimer) {
  steps.push_back({nowTicks, stubBoard.level[DIRECTION_PIN] == HIGH, byTimer});
}

// One count of Timer1's clock, 4 us.
static void timerTick() {
  nowTicks++;
  StubBoard& board = stubBoard;
  if ((board.tccr1b & CLOCK_BITS) == 0) {
    return;
  }
  if (interruptWaits && interruptWait-- == 0) {
    interruptWaits = false;
    board.tifr1.bits &= static_cast<uint8_t>(~_BV(OCF1A));
    stubTimer1CompareA();
    if ((board.tccr1b & CLOCK_BITS) == 0) {
      return;
    }
  }
  const bool drivesPin = (board.tccr1a & _BV(COM1A1)) != 0;
  if (board.tcnt1 == board.icr1 || board.tcnt1 == 0xFFFF) {
    board.tcnt1 = 0;
    if (drivesPin && !timerPin) {
      timerPin = true;
      recordStep(true);
    }
  } else {
    board.tcnt1++;
  }
  if (board.tcnt1 == board.ocr1a) {
    timerPin = false;
    board.tifr1.bits |= _BV(OCF1A);
    if ((board.timsk1 & _BV(OCIE1A)) != 0) {
      interruptWaits = true;
      interruptWait = interruptDelay;
    }
  }
}

void stubPinWritten(uint8_t pin, uint8_t value) {
  if (pin == STEP_PIN && value == HIGH && stubBoard.level[pin] == LOW) {
    stubBoard.level[pin] = value;
    recordStep(false);
  }
  stubBoard.level[pin] = value;
}

// A read of port B lets the timer run on by one count, so that a wait for D9 ends.
uint8_t stubReadPinB() {
  timerTick();
  const bool step = timerPin || stubBoard.level[STEP_PIN] == HIGH;
  return static_cast<uint8_t>((step ? STEP_BIT : 0) |
                              (stubBoard.level[DIRECTION_PIN] == HIGH ? DIRECTION_BIT : 0));
}

void stubDelayMicroseconds(unsigned int) {}

static mazebus::Server& server() { return mazebus::bus.server; }
static uint16_t reg(uint8_t address) { return busRead(address); }
static void programWrites(uint8_t address, uint16_t value) {
  server().holdingRegisterWrite(address, value);
}

// Let the board run for some ms: Timer1 counts, and loop() runs once every ms.
static void run(uint32_t ms) {
  for (uint32_t i = 0; i < ms; i++) {
    for (uint16_t tick = 0; tick < MODEL_TICKS_PER_MS; tick++) {
      timerTick();
    }
    stubMillis++;
    loop();
  }
}

// The delivery command as the control program writes it, in one request.
static void command(uint16_t forward, uint16_t back, uint16_t speed, uint16_t acceleration,
                    uint16_t pulseUs = 25) {
  programWrites(REG_STEPS_BACK, back);
  programWrites(REG_SPEED, speed);
  programWrites(REG_ACCELERATION, acceleration);
  programWrites(REG_PULSE_WIDTH_US, pulseUs);
  programWrites(REG_STEPS_FORWARD, forward);
}

// The move back as the control program writes it: registers 2 to 4, then register 13.
static void backward(uint16_t stepsBack, uint16_t speed, uint16_t acceleration,
                     uint16_t pulseUs = 25) {
  programWrites(REG_SPEED, speed);
  programWrites(REG_ACCELERATION, acceleration);
  programWrites(REG_PULSE_WIDTH_US, pulseUs);
  programWrites(REG_BACKWARD_STEPS, stepsBack);
}

static uint32_t count(bool forward, bool byTimer) {
  uint32_t found = 0;
  for (const Step& step : steps) {
    found += step.forward == forward && step.byTimer == byTimer ? 1 : 0;
  }
  return found;
}

// The shortest time between two steps in the same direction, in counts.
static uint32_t shortestStepTicks() {
  uint32_t shortest = 0xFFFFFFFF;
  for (size_t i = 1; i < steps.size(); i++) {
    if (steps[i].forward == steps[i - 1].forward) {
      const uint32_t gap = steps[i].tick - steps[i - 1].tick;
      shortest = gap < shortest ? gap : shortest;
    }
  }
  return shortest;
}

static uint32_t reportedMs() {
  return reg(REG_TIME_10_S) * 10000UL + reg(REG_TIME_100_MS) * 100UL + reg(REG_TIME_MS);
}

void setUp() {
  EEPROM.erase();
  stubMillis = 1000;
  RS485 = StubRS485();
  stubBoard = StubBoard();
  stubBeginFails = false;
  mazebus::bus = mazebus::State();
  nowTicks = 0;
  timerPin = false;
  interruptDelay = 0;
  interruptWaits = false;
  steps.clear();
  memset(const_cast<Delivery*>(&delivery), 0, sizeof(Delivery));
  pumpState = PumpState::IDLE;
  faulted = false;
  deliveryLimitDs = DELIVERY_LIMIT_DEFAULT_DS;
  movingBack = false;
  position = 0;
  limitWas = false;
  emptyWas = false;
  referenced = false;
  travel = 0;
  retreatSpeed = RETREAT_SPEED_SAME;
  turnPauseMs = TURN_PAUSE_AUTO;
  forwardWasDown = false;
  forwardPressMs = 0;
  forwardPressGapMs = 0;
  setup();
  run(5);
}
void tearDown() {}

void test_setup_leaves_the_motor_still_and_the_board_idle() {
  TEST_ASSERT_TRUE(busStarted);
  TEST_ASSERT_EQUAL(BOARD_PUMP, reg(REG_BOARD_TYPE));
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(OUTPUT, stubBoard.mode[STEP_PIN]);
  TEST_ASSERT_EQUAL(LOW, stubBoard.level[STEP_PIN]);
  TEST_ASSERT_EQUAL(0, stubBoard.tccr1b);
  TEST_ASSERT_EQUAL(2, server().coilCount);
  run(2000);
  TEST_ASSERT_EQUAL(0, steps.size());
}

void test_a_delivery_makes_its_exact_steps_forward_then_back() {
  command(544, 320, 1600, 800);
  run(1);
  TEST_ASSERT_EQUAL(1, reg(REG_STATE));
  TEST_ASSERT_EQUAL(0, reg(REG_STEPS_FORWARD));
  TEST_ASSERT_EQUAL(0, reg(REG_PULSE_WIDTH_US));
  run(4000);
  TEST_ASSERT_EQUAL(544, count(true, true));
  TEST_ASSERT_EQUAL(320, count(false, true));
  TEST_ASSERT_TRUE(steps[543].forward);
  TEST_ASSERT_FALSE(steps[544].forward);
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(1, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(544, reg(REG_FORWARD_MADE));
  TEST_ASSERT_EQUAL(320, reg(REG_BACK_MADE));
  TEST_ASSERT_EQUAL(1, server().coilRead(COIL_DELIVERED));
  TEST_ASSERT_EQUAL(0, stubBoard.tccr1b);
  TEST_ASSERT_EQUAL(LOW, stubBoard.level[STEP_PIN]);
}

void test_a_delivery_takes_the_time_the_old_sketch_took() {
  // Measured on the maze with the old sketch: 2.75 s (Docs/rig_facts.md, section 1.7).
  command(544, 320, 1600, 800);
  run(4000);
  TEST_ASSERT_UINT32_WITHIN(30, 2750, reportedMs());
}

void test_the_state_shows_the_move_back() {
  command(544, 320, 1600, 800);
  run(2000);
  TEST_ASSERT_EQUAL(2, reg(REG_STATE));
}

void test_the_top_speed_is_reached_and_not_passed() {
  command(4000, 0, 2000, 4000);
  run(4000);
  TEST_ASSERT_EQUAL(4000, count(true, true));
  TEST_ASSERT_EQUAL(0, count(false, true));
  TEST_ASSERT_EQUAL(125, shortestStepTicks());  // 250000 / 2000
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
}

void test_the_ramp_starts_and_ends_slowly() {
  command(544, 0, 1600, 800);
  run(3000);
  const uint32_t first = steps[1].tick - steps[0].tick;
  const uint32_t middle = steps[272].tick - steps[271].tick;
  const uint32_t last = steps[543].tick - steps[542].tick;
  TEST_ASSERT_TRUE(first > 10 * middle);
  TEST_ASSERT_TRUE(last > 5 * middle);
}

void test_the_step_pulse_is_as_long_as_asked_rounded_up() {
  command(10, 0, 1600, 800, 25);
  run(1);
  TEST_ASSERT_EQUAL(6, stubBoard.ocr1a);  // 7 counts of 4 us
}

void test_short_deliveries_make_their_exact_steps() {
  const uint16_t cases[][2] = {{1, 0}, {1, 1}, {2, 1}, {3, 2}, {7, 5}};
  for (const auto& row : cases) {
    steps.clear();
    command(row[0], row[1], 1600, 800);
    run(3000);
    TEST_ASSERT_EQUAL(row[0], count(true, true));
    TEST_ASSERT_EQUAL(row[1], count(false, true));
    TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  }
  TEST_ASSERT_EQUAL(5, reg(REG_COMPLETED));
}

void test_every_row_of_the_parameter_file_is_delivered() {
  const uint16_t rows[][3] = {{544, 1600, 800}, {736, 1600, 800}, {960, 3200, 3200}};
  for (const auto& row : rows) {
    steps.clear();
    command(row[0], 320, row[1], row[2]);
    run(5000);
    TEST_ASSERT_EQUAL(row[0], count(true, true));
    TEST_ASSERT_EQUAL(320, count(false, true));
    TEST_ASSERT_TRUE(shortestStepTicks() >= TICKS_PER_S / row[1]);
  }
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
}

void test_an_acceleration_of_0_is_refused() {
  command(416, 320, 1250, 0);
  run(2000);
  TEST_ASSERT_EQUAL(0, steps.size());
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(1, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(0, reg(REG_STEPS_FORWARD));
  TEST_ASSERT_EQUAL(0, reg(REG_SPEED));
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
}

void test_values_outside_their_limits_are_refused() {
  command(100, 0, SPEED_MAX + 1, 800);
  run(1);
  command(100, 0, SPEED_MIN - 1, 800);
  run(1);
  command(100, 0, 1600, ACCELERATION_MIN - 1);
  run(1);
  command(100, 0, 1600, 800, 0);
  run(1);
  command(100, 0, 1600, 800, PULSE_WIDTH_MAX_US + 1);
  run(500);
  TEST_ASSERT_EQUAL(5, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(0, steps.size());
}

void test_the_limits_themselves_are_accepted() {
  command(3, 0, SPEED_MAX, 65535, PULSE_WIDTH_MAX_US);
  run(100);
  command(3, 0, SPEED_MIN, ACCELERATION_MIN, PULSE_WIDTH_MIN_US);
  run(2000);
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(6, count(true, true));
}

void test_a_command_during_a_delivery_is_refused_and_not_kept() {
  command(544, 320, 1600, 800);
  run(500);
  command(100, 0, 1600, 800);
  run(1);
  TEST_ASSERT_EQUAL(ERROR_BUSY, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(0, reg(REG_STEPS_FORWARD));
  run(5000);
  TEST_ASSERT_EQUAL(544, count(true, true));
  TEST_ASSERT_EQUAL(320, count(false, true));
  TEST_ASSERT_EQUAL(1, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(1, reg(REG_REFUSED));
}

void test_a_delivery_moves_the_slide_off_the_motor_side_sensor() {
  stubBoard.level[MOTOR_SENSOR_PIN] = LOW;
  command(544, 320, 1600, 800);
  run(1);
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(1, reg(REG_STATE));
  run(5000);
  TEST_ASSERT_EQUAL(544, count(true, true));
  TEST_ASSERT_EQUAL(320, count(false, true));
  TEST_ASSERT_EQUAL(1, reg(REG_COMPLETED));

  command(100, 100, 1600, 800);
  run(5000);
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(2, reg(REG_COMPLETED));
}

static int32_t shownPosition() {
  return static_cast<int32_t>(static_cast<uint32_t>(reg(REG_POSITION_HIGH)) << 16 |
                              reg(REG_POSITION_LOW));
}

void test_the_position_follows_deliveries_moves_back_and_buttons() {
  TEST_ASSERT_EQUAL(0, shownPosition());
  command(544, 320, 1600, 800);
  run(1000);
  TEST_ASSERT_EQUAL(0, shownPosition());  // a move counts when it ends
  run(4000);
  TEST_ASSERT_EQUAL(224, shownPosition());
  backward(500, 1600, 800);
  run(3000);
  TEST_ASSERT_EQUAL(-276, shownPosition());
  TEST_ASSERT_EQUAL(0xFFFF, reg(REG_POSITION_HIGH));
  TEST_ASSERT_EQUAL(0, reg(REG_SPEED));  // the move back's values are cleared

  steps.clear();
  stubBoard.level[FORWARD_BUTTON_PIN] = LOW;
  run(20);
  stubBoard.level[FORWARD_BUTTON_PIN] = HIGH;
  run(2);
  const int32_t byButton = static_cast<int32_t>(count(true, false));
  TEST_ASSERT_TRUE(byButton > 0);
  TEST_ASSERT_EQUAL(-276 + byButton, shownPosition());
  steps.clear();
  stubBoard.level[BACKWARD_BUTTON_PIN] = LOW;
  run(5);
  stubBoard.level[BACKWARD_BUTTON_PIN] = HIGH;
  run(2);
  TEST_ASSERT_EQUAL(-276 + byButton - static_cast<int32_t>(count(false, false)), shownPosition());
}

void test_a_stopped_move_counts_the_steps_it_made() {
  command(60000, 0, 800, 800);
  run(1000);
  programWrites(REG_STOP, 1);
  run(2);
  TEST_ASSERT_TRUE(steps.size() > 100);
  TEST_ASSERT_EQUAL(steps.size(), shownPosition());
  command(65535, 0, 4000, 8000);  // past 16 bits
  run(DELIVERY_LIMIT_DEFAULT_DS * MS_PER_DS + 5);
  TEST_ASSERT_EQUAL(STATE_FAULT, reg(REG_STATE));
  TEST_ASSERT_EQUAL(steps.size(), shownPosition());
  TEST_ASSERT_TRUE(reg(REG_POSITION_HIGH) == 0);
}

void test_a_move_back_to_the_motor_side_sensor_sets_the_position_to_0() {
  command(3000, 0, 1600, 1600);
  run(4000);
  TEST_ASSERT_EQUAL(3000, shownPosition());
  backward(60000, 1600, 800);
  run(1000);
  stubBoard.level[MOTOR_SENSOR_PIN] = LOW;
  run(3);
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(0, shownPosition());
  command(544, 320, 1600, 800);  // a delivery from the sensor
  run(5000);
  TEST_ASSERT_EQUAL(224, shownPosition());
}

void test_a_button_move_to_the_motor_side_sensor_sets_the_position_to_0() {
  command(3000, 0, 1600, 1600);
  run(4000);
  stubBoard.level[BACKWARD_BUTTON_PIN] = LOW;
  run(5);
  TEST_ASSERT_TRUE(shownPosition() < 3000);
  stubBoard.level[MOTOR_SENSOR_PIN] = LOW;  // the slide arrives
  run(2);
  const size_t made = steps.size();
  TEST_ASSERT_EQUAL(0, shownPosition());
  run(5);
  TEST_ASSERT_EQUAL(made, steps.size());  // the button moves it no further
  stubBoard.level[BACKWARD_BUTTON_PIN] = HIGH;
  command(544, 320, 1600, 800);  // the sensor stays active during this delivery
  run(5000);
  TEST_ASSERT_EQUAL(224, shownPosition());  // and the position is not set to 0 again
}

void test_the_travel_is_measured_saved_and_shown_after_a_restart() {
  TEST_ASSERT_EQUAL(0, reg(REG_TRAVEL));    // never measured
  stubBoard.level[MOTOR_SENSOR_PIN] = LOW;  // the slide is at its reference
  run(2);
  stubBoard.level[MOTOR_SENSOR_PIN] = HIGH;
  command(1610, 0, 1600, 1600);
  run(3000);
  const int writesBefore = EEPROM.writes;
  stubBoard.level[SYRINGE_SENSOR_PIN] = LOW;  // the slide arrives at the other sensor
  run(2);
  TEST_ASSERT_EQUAL(100, reg(REG_TRAVEL));  // 1610 steps in units of 16
  // three cells change: the complement's high byte is 0xFF, as in an unwritten cell
  TEST_ASSERT_EQUAL(3, EEPROM.writes - writesBefore);
  programWrites(REG_TRAVEL, 7);  // the board writes this register
  run(2);
  stubBoard.level[SYRINGE_SENSOR_PIN] = HIGH;
  run(2);
  stubBoard.level[SYRINGE_SENSOR_PIN] = LOW;  // the same travel again: nothing is written
  run(2);
  TEST_ASSERT_EQUAL(3, EEPROM.writes - writesBefore);
  TEST_ASSERT_EQUAL(100, reg(REG_TRAVEL));

  stubBoard.level[SYRINGE_SENSOR_PIN] = HIGH;
  travel = 0;
  setup();  // a restart
  run(2);
  TEST_ASSERT_EQUAL(100, reg(REG_TRAVEL));
}

void test_the_travel_needs_the_reference_and_a_slide_at_rest() {
  command(1600, 0, 1600, 1600);  // no reference since power-up
  run(3000);
  stubBoard.level[SYRINGE_SENSOR_PIN] = LOW;
  run(2);
  TEST_ASSERT_EQUAL(0, reg(REG_TRAVEL));
  stubBoard.level[SYRINGE_SENSOR_PIN] = HIGH;
  stubBoard.level[MOTOR_SENSOR_PIN] = LOW;
  run(2);
  stubBoard.level[MOTOR_SENSOR_PIN] = HIGH;
  command(3000, 0, 1600, 1600);
  run(500);
  stubBoard.level[SYRINGE_SENSOR_PIN] = LOW;  // reached during a delivery: not measured
  run(4000);
  TEST_ASSERT_EQUAL(0, reg(REG_TRAVEL));

  const uint16_t damaged[2] = {100, 100};  // the second cell is not the complement
  EEPROM.put(EEPROM_TRAVEL_ADDRESS, damaged);
  setup();
  run(2);
  TEST_ASSERT_EQUAL(0, reg(REG_TRAVEL));
}

void test_the_inputs_register_shows_the_sensors_and_the_buttons() {
  TEST_ASSERT_EQUAL(0, reg(REG_INPUTS));
  stubBoard.level[MOTOR_SENSOR_PIN] = LOW;
  run(1);
  TEST_ASSERT_EQUAL(INPUT_MOTOR_SENSOR, reg(REG_INPUTS));
  stubBoard.level[SYRINGE_SENSOR_PIN] = LOW;
  stubBoard.level[BACKWARD_BUTTON_PIN] = LOW;
  run(1);
  TEST_ASSERT_EQUAL(INPUT_MOTOR_SENSOR | INPUT_SYRINGE_SENSOR | INPUT_BACKWARD_BUTTON,
                    reg(REG_INPUTS));
  stubBoard.level[MOTOR_SENSOR_PIN] = HIGH;
  stubBoard.level[SYRINGE_SENSOR_PIN] = HIGH;
  stubBoard.level[BACKWARD_BUTTON_PIN] = HIGH;
  stubBoard.level[FORWARD_BUTTON_PIN] = LOW;
  run(1);
  TEST_ASSERT_EQUAL(INPUT_FORWARD_BUTTON, reg(REG_INPUTS));
  stubBoard.level[FORWARD_BUTTON_PIN] = HIGH;
  run(2);
  programWrites(REG_INPUTS, 15);  // the board writes this register
  command(544, 320, 1600, 800);
  run(500);
  stubBoard.level[MOTOR_SENSOR_PIN] = LOW;  // shown during a delivery too
  run(1);
  TEST_ASSERT_EQUAL(INPUT_MOTOR_SENSOR, reg(REG_INPUTS));
  TEST_ASSERT_EQUAL(1, reg(REG_STATE));
}

void test_more_steps_back_than_forward_are_refused() {
  command(100, 101, 1600, 800);
  run(1);
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(1, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(0, reg(REG_STEPS_FORWARD));
  TEST_ASSERT_EQUAL(0, reg(REG_STEPS_BACK));
  run(2000);
  TEST_ASSERT_EQUAL(0, steps.size());
  command(100, 100, 1600, 800);  // as many back as forward is allowed
  run(2000);
  TEST_ASSERT_EQUAL(100, count(true, true));
  TEST_ASSERT_EQUAL(100, count(false, true));
  TEST_ASSERT_EQUAL(1, reg(REG_REFUSED));
}

void test_a_sensor_or_a_button_refuses_a_delivery() {
  stubBoard.level[MOTOR_SENSOR_PIN] = LOW;
  backward(100, 1600, 800);
  run(1);
  TEST_ASSERT_EQUAL(ERROR_PUMP_LIMIT, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(HIGH, stubBoard.level[RED_LIGHT_PIN]);
  stubBoard.level[MOTOR_SENSOR_PIN] = HIGH;

  stubBoard.level[SYRINGE_SENSOR_PIN] = LOW;
  command(100, 0, 1600, 800);
  run(1);
  TEST_ASSERT_EQUAL(ERROR_PUMP_EMPTY, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(1, server().coilRead(COIL_EMPTY));
  stubBoard.level[SYRINGE_SENSOR_PIN] = HIGH;
  run(1);
  TEST_ASSERT_EQUAL(0, server().coilRead(COIL_EMPTY));
  TEST_ASSERT_EQUAL(LOW, stubBoard.level[RED_LIGHT_PIN]);

  stubBoard.level[BACKWARD_BUTTON_PIN] = LOW;
  command(100, 0, 1600, 800);
  run(1);
  TEST_ASSERT_EQUAL(ERROR_PUMP_BUTTON, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(3, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(0, count(true, true));
}

void test_stop_ends_a_delivery_at_once() {
  command(544, 320, 1600, 800);
  run(600);
  programWrites(REG_STOP, STOP_NOW);
  run(1);
  const size_t made = steps.size();
  TEST_ASSERT_TRUE(made > 0 && made < 544);
  TEST_ASSERT_EQUAL(made, reg(REG_FORWARD_MADE));
  TEST_ASSERT_EQUAL(0, reg(REG_BACK_MADE));
  TEST_ASSERT_EQUAL(0, reg(REG_STOP));
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  run(3000);
  TEST_ASSERT_EQUAL(made, steps.size());
  TEST_ASSERT_EQUAL(0, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(0, server().coilRead(COIL_DELIVERED));
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
}

void test_stop_is_accepted_when_nothing_runs_and_another_value_is_refused() {
  programWrites(REG_STOP, STOP_NOW);
  run(1);
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
  programWrites(REG_STOP, 2);
  run(1);
  TEST_ASSERT_EQUAL(1, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(0, reg(REG_STOP));
}

void test_a_delivery_that_is_too_long_is_stopped_with_a_fault() {
  command(65535, 0, 100, 100);
  run(DELIVERY_LIMIT_DEFAULT_DS * MS_PER_DS + 5);
  const size_t made = steps.size();
  TEST_ASSERT_EQUAL(STATE_FAULT, reg(REG_STATE));
  TEST_ASSERT_EQUAL(ERROR_MAX_TIME, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(made, reg(REG_FORWARD_MADE));
  run(2000);
  TEST_ASSERT_EQUAL(made, steps.size());
  TEST_ASSERT_EQUAL(0, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(0, stubBoard.tccr1b);
}

void test_the_longest_delivery_time_is_set_by_register_12() {
  TEST_ASSERT_EQUAL(DELIVERY_LIMIT_DEFAULT_DS, reg(REG_DELIVERY_LIMIT_DS));
  server().holdingRegisterWrite(REG_DELIVERY_LIMIT_DS, 20);
  command(65535, 0, 100, 100);
  run(1995);
  TEST_ASSERT_EQUAL(1, reg(REG_STATE));
  run(10);
  TEST_ASSERT_EQUAL(STATE_FAULT, reg(REG_STATE));
  TEST_ASSERT_EQUAL(ERROR_MAX_TIME, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(20, reg(REG_DELIVERY_LIMIT_DS));

  server().holdingRegisterWrite(REG_DELIVERY_LIMIT_DS, 150);
  command(65535, 0, 100, 100);
  run(14990);
  TEST_ASSERT_EQUAL(1, reg(REG_STATE));
  run(20);
  TEST_ASSERT_EQUAL(STATE_FAULT, reg(REG_STATE));
}

void test_a_longest_delivery_time_outside_its_range_is_refused() {
  server().holdingRegisterWrite(REG_DELIVERY_LIMIT_DS, 0);
  run(1);
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(DELIVERY_LIMIT_DEFAULT_DS, reg(REG_DELIVERY_LIMIT_DS));
  server().holdingRegisterWrite(REG_DELIVERY_LIMIT_DS, DELIVERY_LIMIT_MAX_DS + 1);
  run(1);
  TEST_ASSERT_EQUAL(2, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(DELIVERY_LIMIT_DEFAULT_DS, reg(REG_DELIVERY_LIMIT_DS));
  server().holdingRegisterWrite(REG_DELIVERY_LIMIT_DS, DELIVERY_LIMIT_MAX_DS);
  run(1);
  TEST_ASSERT_EQUAL(2, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(DELIVERY_LIMIT_MAX_DS, reg(REG_DELIVERY_LIMIT_DS));
}

void test_a_move_back_makes_its_exact_steps_backward_only() {
  stubBoard.level[SYRINGE_SENSOR_PIN] = LOW;  // taken at the syringe-side sensor
  backward(500, 1600, 800);
  run(1);
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(2, reg(REG_STATE));
  TEST_ASSERT_EQUAL(0, reg(REG_BACKWARD_STEPS));
  run(5000);
  TEST_ASSERT_EQUAL(0, count(true, true));
  TEST_ASSERT_EQUAL(500, count(false, true));
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(0, reg(REG_FORWARD_MADE));
  TEST_ASSERT_EQUAL(500, reg(REG_BACK_MADE));
  TEST_ASSERT_EQUAL(1, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(0, server().coilRead(COIL_DELIVERED));
  TEST_ASSERT_TRUE(reg(REG_TIME_10_S) * 10000 + reg(REG_TIME_100_MS) * 100 + reg(REG_TIME_MS) > 0);
  TEST_ASSERT_EQUAL(0, stubBoard.tccr1b);
}

void test_a_move_back_ends_at_the_motor_side_sensor() {
  backward(60000, 1600, 800);
  run(1000);
  TEST_ASSERT_EQUAL(2, reg(REG_STATE));
  stubBoard.level[MOTOR_SENSOR_PIN] = LOW;
  run(3);
  const size_t made = steps.size();
  TEST_ASSERT_TRUE(made > 100 && made < 60000);
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(made, reg(REG_BACK_MADE));
  TEST_ASSERT_EQUAL(1, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
  run(2000);
  TEST_ASSERT_EQUAL(made, steps.size());
  TEST_ASSERT_EQUAL(0, stubBoard.tccr1b);

  backward(100, 1600, 800);  // refused at the sensor
  run(1);
  TEST_ASSERT_EQUAL(ERROR_PUMP_LIMIT, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(0, reg(REG_BACKWARD_STEPS));
  command(544, 320, 1600, 800);  // and a delivery moves the slide off it
  run(5000);
  TEST_ASSERT_EQUAL(2, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(1, server().coilRead(COIL_DELIVERED));
}

void test_a_delivery_does_not_stop_at_the_motor_side_sensor() {
  command(544, 320, 1600, 800);
  run(2000);
  TEST_ASSERT_EQUAL(2, reg(REG_STATE));
  stubBoard.level[MOTOR_SENSOR_PIN] = LOW;
  run(3000);
  TEST_ASSERT_EQUAL(320, count(false, true));
}

void test_a_move_back_is_refused_like_a_delivery() {
  backward(100, 1600, 0);
  run(1);
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  stubBoard.level[BACKWARD_BUTTON_PIN] = LOW;
  backward(100, 1600, 800);
  run(1);
  TEST_ASSERT_EQUAL(ERROR_PUMP_BUTTON, reg(REG_LAST_ERROR));
  stubBoard.level[BACKWARD_BUTTON_PIN] = HIGH;
  run(2);
  steps.clear();
  command(544, 320, 1600, 800);
  run(10);
  backward(100, 1600, 800);
  run(1);
  TEST_ASSERT_EQUAL(ERROR_BUSY, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(3, reg(REG_REFUSED));
  run(5000);
  TEST_ASSERT_EQUAL(544, count(true, true));
  TEST_ASSERT_EQUAL(320, count(false, true));
}

void test_a_move_back_is_stopped_by_stop_and_by_the_longest_time() {
  backward(60000, 800, 800);
  run(1000);
  programWrites(REG_STOP, 1);
  run(2);
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(steps.size(), reg(REG_BACK_MADE));
  TEST_ASSERT_EQUAL(0, reg(REG_COMPLETED));
  steps.clear();
  backward(60000, 100, 100);
  run(DELIVERY_LIMIT_DEFAULT_DS * MS_PER_DS + 5);
  TEST_ASSERT_EQUAL(STATE_FAULT, reg(REG_STATE));
  TEST_ASSERT_EQUAL(ERROR_MAX_TIME, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(steps.size(), reg(REG_BACK_MADE));
}

// Ticks from the last step forward to the first step back.
static uint32_t turnTicks() {
  for (size_t i = 1; i < steps.size(); i++) {
    if (steps[i - 1].forward && !steps[i].forward) {
      return steps[i].tick - steps[i - 1].tick;
    }
  }
  return 0;
}

// The shortest time between two steps back, in ticks.
static uint32_t shortestBackTicks() {
  uint32_t shortest = UINT32_MAX;
  for (size_t i = 1; i < steps.size(); i++) {
    if (!steps[i - 1].forward && !steps[i].forward) {
      const uint32_t gap = steps[i].tick - steps[i - 1].tick;
      shortest = gap < shortest ? gap : shortest;
    }
  }
  return shortest;
}

void test_the_retreat_speed_and_the_turn_pause_are_set_by_registers_17_and_18() {
  command(2000, 2000, 2000, 4000);
  run(6000);
  TEST_ASSERT_EQUAL(125, shortestBackTicks());  // as the advance: 250000 / 2000
  const uint32_t usualTurn = turnTicks();
  TEST_ASSERT_EQUAL(3778, usualTurn);  // 239002 / sqrt(4000) is 3778.98, the first step from rest

  steps.clear();
  programWrites(REG_RETREAT_SPEED, 500);
  programWrites(REG_TURN_PAUSE_MS, 200);
  command(2000, 2000, 2000, 4000);
  run(9000);
  TEST_ASSERT_EQUAL(2000, count(true, true));
  TEST_ASSERT_EQUAL(2000, count(false, true));
  TEST_ASSERT_EQUAL(125, shortestStepTicks());
  TEST_ASSERT_EQUAL(500, shortestBackTicks());  // 250000 / 500
  TEST_ASSERT_EQUAL(50000, turnTicks());        // 200 ms
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(500, reg(REG_RETREAT_SPEED));
  TEST_ASSERT_EQUAL(200, reg(REG_TURN_PAUSE_MS));

  steps.clear();
  programWrites(REG_RETREAT_SPEED, 0);
  programWrites(REG_TURN_PAUSE_MS, 0);
  command(2000, 2000, 2000, 4000);
  run(6000);
  TEST_ASSERT_EQUAL(125, shortestBackTicks());
  TEST_ASSERT_EQUAL(usualTurn, turnTicks());
}

void test_a_retreat_faster_than_the_advance_is_made() {
  programWrites(REG_RETREAT_SPEED, 4000);
  command(3000, 3000, 1000, 8000);
  run(8000);
  TEST_ASSERT_EQUAL(3000, count(true, true));
  TEST_ASSERT_EQUAL(3000, count(false, true));
  TEST_ASSERT_EQUAL(62, shortestBackTicks());  // 250000 / 4000 is 62.5
}

void test_the_move_back_command_does_not_use_the_retreat_speed() {
  programWrites(REG_RETREAT_SPEED, 500);
  programWrites(REG_TURN_PAUSE_MS, 200);
  backward(2000, 2000, 4000);
  run(4000);
  TEST_ASSERT_EQUAL(2000, count(false, true));
  TEST_ASSERT_EQUAL(125, shortestBackTicks());
}

void test_a_retreat_speed_or_turn_pause_outside_its_range_is_refused() {
  programWrites(REG_RETREAT_SPEED, 15);
  run(1);
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(0, reg(REG_RETREAT_SPEED));
  programWrites(REG_RETREAT_SPEED, 4001);
  run(1);
  TEST_ASSERT_EQUAL(0, reg(REG_RETREAT_SPEED));
  programWrites(REG_TURN_PAUSE_MS, 251);
  run(1);
  TEST_ASSERT_EQUAL(0, reg(REG_TURN_PAUSE_MS));
  TEST_ASSERT_EQUAL(3, reg(REG_REFUSED));
  programWrites(REG_TURN_PAUSE_MS, 250);
  programWrites(REG_RETREAT_SPEED, 16);
  run(1);
  TEST_ASSERT_EQUAL(3, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(250, reg(REG_TURN_PAUSE_MS));
  TEST_ASSERT_EQUAL(16, reg(REG_RETREAT_SPEED));
}

void test_a_fault_stays_through_a_button_move_until_the_next_command() {
  command(65535, 0, 100, 100);
  run(DELIVERY_LIMIT_DEFAULT_DS * MS_PER_DS + 5);
  stubBoard.level[BACKWARD_BUTTON_PIN] = LOW;
  run(2);
  TEST_ASSERT_EQUAL(3, reg(REG_STATE));
  stubBoard.level[BACKWARD_BUTTON_PIN] = HIGH;
  run(2);
  TEST_ASSERT_EQUAL(STATE_FAULT, reg(REG_STATE));
  steps.clear();
  command(10, 0, 1600, 800);
  run(500);
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(10, count(true, true));
}

void test_the_forward_button_steps_slowly_and_fast_after_a_double_press() {
  stubMillis = 5000;
  stubBoard.level[FORWARD_BUTTON_PIN] = LOW;
  run(3);
  TEST_ASSERT_EQUAL(3 * BUTTON_SLOW_STEPS, count(true, false));
  TEST_ASSERT_EQUAL(3, reg(REG_STATE));
  stubBoard.level[FORWARD_BUTTON_PIN] = HIGH;
  run(150);
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  steps.clear();
  stubBoard.level[FORWARD_BUTTON_PIN] = LOW;
  run(3);
  TEST_ASSERT_EQUAL(3 * BUTTON_FAST_STEPS, count(true, false));
}

void test_the_buttons_stop_at_the_sensors() {
  stubBoard.level[SYRINGE_SENSOR_PIN] = LOW;
  stubBoard.level[FORWARD_BUTTON_PIN] = LOW;
  run(3);
  TEST_ASSERT_EQUAL(0, steps.size());
  stubBoard.level[FORWARD_BUTTON_PIN] = HIGH;
  stubBoard.level[BACKWARD_BUTTON_PIN] = LOW;
  run(3);
  TEST_ASSERT_EQUAL(3 * BUTTON_FAST_STEPS, count(false, false));
  steps.clear();
  stubBoard.level[SYRINGE_SENSOR_PIN] = HIGH;
  stubBoard.level[MOTOR_SENSOR_PIN] = LOW;
  run(3);
  TEST_ASSERT_EQUAL(0, steps.size());
}

void test_the_buttons_do_nothing_during_a_delivery() {
  command(544, 320, 1600, 800);
  run(100);
  stubBoard.level[FORWARD_BUTTON_PIN] = LOW;
  run(4000);
  TEST_ASSERT_EQUAL(544, count(true, true));
  TEST_ASSERT_EQUAL(320, count(false, true));
}

void test_a_late_interrupt_loses_no_step_and_is_reported() {
  interruptDelay = 40;  // 160 us, at a step time of 250 us
  command(2000, 500, SPEED_MAX, 20000);
  run(3000);
  TEST_ASSERT_EQUAL(2000, count(true, true));
  TEST_ASSERT_EQUAL(500, count(false, true));
  TEST_ASSERT_EQUAL(160, reg(REG_LONGEST_STEP_US));
  programWrites(REG_LONGEST_STEP_US, 0);
  run(2);
  TEST_ASSERT_EQUAL(0, reg(REG_LONGEST_STEP_US));
}

void test_settings_are_refused_during_a_delivery() {
  command(544, 320, 1600, 800);
  run(100);
  programWrites(REG_SETTINGS_COMMAND, SETTINGS_SAVE);
  run(1);
  TEST_ASSERT_EQUAL(ERROR_BUSY, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(0, EEPROM.writes - 2);  // only the restart count's two cells
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_setup_leaves_the_motor_still_and_the_board_idle);
  RUN_TEST(test_a_delivery_makes_its_exact_steps_forward_then_back);
  RUN_TEST(test_a_delivery_takes_the_time_the_old_sketch_took);
  RUN_TEST(test_the_state_shows_the_move_back);
  RUN_TEST(test_the_top_speed_is_reached_and_not_passed);
  RUN_TEST(test_the_ramp_starts_and_ends_slowly);
  RUN_TEST(test_the_step_pulse_is_as_long_as_asked_rounded_up);
  RUN_TEST(test_short_deliveries_make_their_exact_steps);
  RUN_TEST(test_every_row_of_the_parameter_file_is_delivered);
  RUN_TEST(test_an_acceleration_of_0_is_refused);
  RUN_TEST(test_values_outside_their_limits_are_refused);
  RUN_TEST(test_the_limits_themselves_are_accepted);
  RUN_TEST(test_a_command_during_a_delivery_is_refused_and_not_kept);
  RUN_TEST(test_a_delivery_moves_the_slide_off_the_motor_side_sensor);
  RUN_TEST(test_the_position_follows_deliveries_moves_back_and_buttons);
  RUN_TEST(test_a_stopped_move_counts_the_steps_it_made);
  RUN_TEST(test_a_move_back_to_the_motor_side_sensor_sets_the_position_to_0);
  RUN_TEST(test_a_button_move_to_the_motor_side_sensor_sets_the_position_to_0);
  RUN_TEST(test_the_travel_is_measured_saved_and_shown_after_a_restart);
  RUN_TEST(test_the_travel_needs_the_reference_and_a_slide_at_rest);
  RUN_TEST(test_the_inputs_register_shows_the_sensors_and_the_buttons);
  RUN_TEST(test_more_steps_back_than_forward_are_refused);
  RUN_TEST(test_a_sensor_or_a_button_refuses_a_delivery);
  RUN_TEST(test_stop_ends_a_delivery_at_once);
  RUN_TEST(test_stop_is_accepted_when_nothing_runs_and_another_value_is_refused);
  RUN_TEST(test_a_delivery_that_is_too_long_is_stopped_with_a_fault);
  RUN_TEST(test_the_longest_delivery_time_is_set_by_register_12);
  RUN_TEST(test_a_longest_delivery_time_outside_its_range_is_refused);
  RUN_TEST(test_a_move_back_makes_its_exact_steps_backward_only);
  RUN_TEST(test_a_move_back_ends_at_the_motor_side_sensor);
  RUN_TEST(test_a_delivery_does_not_stop_at_the_motor_side_sensor);
  RUN_TEST(test_a_move_back_is_refused_like_a_delivery);
  RUN_TEST(test_a_move_back_is_stopped_by_stop_and_by_the_longest_time);
  RUN_TEST(test_the_retreat_speed_and_the_turn_pause_are_set_by_registers_17_and_18);
  RUN_TEST(test_a_retreat_faster_than_the_advance_is_made);
  RUN_TEST(test_the_move_back_command_does_not_use_the_retreat_speed);
  RUN_TEST(test_a_retreat_speed_or_turn_pause_outside_its_range_is_refused);
  RUN_TEST(test_a_fault_stays_through_a_button_move_until_the_next_command);
  RUN_TEST(test_the_forward_button_steps_slowly_and_fast_after_a_double_press);
  RUN_TEST(test_the_buttons_stop_at_the_sensors);
  RUN_TEST(test_the_buttons_do_nothing_during_a_delivery);
  RUN_TEST(test_a_late_interrupt_loses_no_step_and_is_reported);
  RUN_TEST(test_settings_are_refused_during_a_delivery);
  return UNITY_END();
}
