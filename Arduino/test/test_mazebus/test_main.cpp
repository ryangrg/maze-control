// Unit tests of lib/MazeBus/MazeBus.h, run on a computer against test/stubs.
//   pio test -d Arduino -e native
// They test the logic only. Timing and the real library need a board (Arduino/bench).

#include <MazeBus.h>
#include <unity.h>

uint32_t stubMillis = 0;
StubRS485 RS485;
StubEEPROM EEPROM;
bool stubBeginFails = false;
int stubDePinAtBegin = 0;

constexpr uint8_t NODE = 30;
constexpr uint16_t VERSION = 7;

static mazebus::Server& server() { return mazebus::bus.server; }
static uint16_t reg(uint8_t address) { return busRead(address); }
// A write as the control program makes it, to any register.
static void programWrites(uint8_t address, uint16_t value) {
  server().holdingRegisterWrite(address, value);
}

// A board fresh from power-up, with an EEPROM that keeps its content.
static void powerUp() {
  stubMillis = 0;
  RS485 = StubRS485();
  stubBeginFails = false;
  mazebus::bus = mazebus::State();
}

void setUp() {
  EEPROM.erase();
  powerUp();
}
void tearDown() {}

void test_begin_releases_d2_before_the_bus_starts() {
  TEST_ASSERT_TRUE(busBegin(NODE, BOARD_PUMP, VERSION));
  TEST_ASSERT_EQUAL(-1, stubDePinAtBegin);
  TEST_ASSERT_EQUAL(-1, RS485.rePin);
  TEST_ASSERT_EQUAL(1, RS485.txPin);
  TEST_ASSERT_EQUAL(NODE, server().nodeId);
  TEST_ASSERT_EQUAL(9600, server().baud);
  TEST_ASSERT_EQUAL(32, server().registerCount);
}

void test_begin_sets_the_short_timeouts() {
  TEST_ASSERT_TRUE(busBegin(NODE, BOARD_PUMP, VERSION));
  TEST_ASSERT_EQUAL(50000, server().stubConnection.responseUs);
  TEST_ASSERT_EQUAL(10000, server().stubConnection.byteUs);
  TEST_ASSERT_EQUAL(10, RS485.timeoutMs);
  TEST_ASSERT_EQUAL(50, reg(REG_RESPONSE_TIMEOUT_MS));
  TEST_ASSERT_EQUAL(10, reg(REG_BYTE_TIMEOUT_MS));
  TEST_ASSERT_EQUAL(10, reg(REG_STREAM_TIMEOUT_MS));
}

void test_begin_fills_the_status_registers() {
  TEST_ASSERT_TRUE(busBegin(NODE, BOARD_PUMP, VERSION));
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(0, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(1, reg(REG_RESTARTS));
  TEST_ASSERT_EQUAL(VERSION, reg(REG_VERSION));
  TEST_ASSERT_EQUAL(BOARD_PUMP, reg(REG_BOARD_TYPE));
}

void test_begin_reports_a_bus_that_did_not_start() {
  stubBeginFails = true;
  TEST_ASSERT_FALSE(busBegin(NODE, BOARD_PUMP, VERSION));
}

void test_restart_count_rises_and_keeps_to_its_two_cells() {
  const int32_t cycles = 123456;  // the barrier's cycle count at address 0
  EEPROM.put(0, cycles);
  TEST_ASSERT_EQUAL(1, restartCount());
  TEST_ASSERT_EQUAL(2, restartCount());
  powerUp();
  TEST_ASSERT_TRUE(busBegin(NODE, BOARD_BARRIER, VERSION));
  TEST_ASSERT_EQUAL(3, reg(REG_RESTARTS));
  int32_t stored = 0;
  TEST_ASSERT_EQUAL(cycles, EEPROM.get(0, stored));
  TEST_ASSERT_EQUAL_UINT8(0xFF, EEPROM.cells[6]);
}

void test_restart_count_stops_below_the_unwritten_value() {
  const uint16_t nearFull = 65533;
  EEPROM.put(EEPROM_RESTARTS_ADDRESS, nearFull);
  TEST_ASSERT_EQUAL(65534, restartCount());
  const int writes = EEPROM.writes;
  TEST_ASSERT_EQUAL(65534, restartCount());
  TEST_ASSERT_EQUAL(writes, EEPROM.writes);
}

void test_refuse_counts_and_accept_clears_the_error() {
  busBegin(NODE, BOARD_PUMP, VERSION);
  busRefuse(ERROR_BUSY);
  busRefuse(ERROR_RANGE);
  TEST_ASSERT_EQUAL(2, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  busAccept();
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(2, reg(REG_REFUSED));
}

void test_state_and_completed_show_at_once() {
  busBegin(NODE, BOARD_PUMP, VERSION);
  busSetState(5);
  TEST_ASSERT_EQUAL(5, reg(REG_STATE));
  busCompleted();
  busSetState(STATE_IDLE);
  TEST_ASSERT_EQUAL(1, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
}

void test_fault_is_not_counted_and_the_next_command_clears_it() {
  busBegin(NODE, BOARD_BARRIER, VERSION);
  busSetState(1);
  busFault(ERROR_MAX_TIME);
  TEST_ASSERT_EQUAL(STATE_FAULT, reg(REG_STATE));
  TEST_ASSERT_EQUAL(ERROR_MAX_TIME, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(0, reg(REG_COMPLETED));
  busRefuse(ERROR_UNKNOWN);  // a refused command is not a valid one
  TEST_ASSERT_EQUAL(STATE_FAULT, reg(REG_STATE));
  busAccept();
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
}

void test_counters_stop_at_65535() {
  busBegin(NODE, BOARD_PUMP, VERSION);
  mazebus::bus.completed = 65534;
  mazebus::bus.refused = 65534;
  for (int i = 0; i < 3; i++) {
    busCompleted();
    busRefuse(ERROR_BUSY);
  }
  TEST_ASSERT_EQUAL(65535, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(65535, reg(REG_REFUSED));
}

void test_a_timeout_inside_its_range_is_applied() {
  busBegin(NODE, BOARD_PUMP, VERSION);
  programWrites(REG_RESPONSE_TIMEOUT_MS, 500);
  programWrites(REG_BYTE_TIMEOUT_MS, 5);
  programWrites(REG_STREAM_TIMEOUT_MS, 1000);
  busUpdate();
  TEST_ASSERT_EQUAL(500000, server().stubConnection.responseUs);
  TEST_ASSERT_EQUAL(5000, server().stubConnection.byteUs);
  TEST_ASSERT_EQUAL(1000, RS485.timeoutMs);
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(1, server().polls);
}

void test_a_timeout_outside_its_range_is_refused_and_put_back() {
  busBegin(NODE, BOARD_PUMP, VERSION);
  programWrites(REG_RESPONSE_TIMEOUT_MS, 39);
  programWrites(REG_BYTE_TIMEOUT_MS, 501);
  programWrites(REG_STREAM_TIMEOUT_MS, 0);
  busUpdate();
  TEST_ASSERT_EQUAL(50, reg(REG_RESPONSE_TIMEOUT_MS));
  TEST_ASSERT_EQUAL(10, reg(REG_BYTE_TIMEOUT_MS));
  TEST_ASSERT_EQUAL(10, reg(REG_STREAM_TIMEOUT_MS));
  TEST_ASSERT_EQUAL(50000, server().stubConnection.responseUs);
  TEST_ASSERT_EQUAL(10000, server().stubConnection.byteUs);
  TEST_ASSERT_EQUAL(10, RS485.timeoutMs);
  TEST_ASSERT_EQUAL(3, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  busUpdate();  // nothing is refused twice
  TEST_ASSERT_EQUAL(3, reg(REG_REFUSED));
}

void test_an_accepted_timeout_clears_an_error_but_not_a_fault() {
  busBegin(NODE, BOARD_BARRIER, VERSION);
  programWrites(REG_BYTE_TIMEOUT_MS, 4);
  busUpdate();
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  programWrites(REG_BYTE_TIMEOUT_MS, 20);
  busUpdate();
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
  busFault(ERROR_BLOCKED);
  programWrites(REG_BYTE_TIMEOUT_MS, 30);
  busUpdate();
  TEST_ASSERT_EQUAL(ERROR_BLOCKED, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(STATE_FAULT, reg(REG_STATE));
}

void test_a_status_register_the_program_wrote_is_restored() {
  busBegin(NODE, BOARD_PUMP, VERSION);
  busCompleted();
  for (uint8_t address = REG_STATE; address <= REG_BOARD_TYPE; address++) {
    programWrites(address, 9999);
  }
  busUpdate();
  TEST_ASSERT_EQUAL(STATE_IDLE, reg(REG_STATE));
  TEST_ASSERT_EQUAL(1, reg(REG_COMPLETED));
  TEST_ASSERT_EQUAL(1, reg(REG_RESTARTS));
  TEST_ASSERT_EQUAL(VERSION, reg(REG_VERSION));
  TEST_ASSERT_EQUAL(0, reg(REG_UPTIME_LOW_S));
  TEST_ASSERT_EQUAL(BOARD_PUMP, reg(REG_BOARD_TYPE));
}

void test_uptime_counts_seconds_in_two_halves() {
  busBegin(NODE, BOARD_PUMP, VERSION);
  stubMillis = 999;
  busUpdate();
  TEST_ASSERT_EQUAL(0, reg(REG_UPTIME_LOW_S));
  stubMillis = 70000999;  // 70000 s, more than one register holds
  busUpdate();
  TEST_ASSERT_EQUAL(70000 & 0xFFFF, reg(REG_UPTIME_LOW_S));
  TEST_ASSERT_EQUAL(70000 >> 16, reg(REG_UPTIME_HIGH_S));
}

void test_uptime_goes_on_when_millis_wraps() {
  busBegin(NODE, BOARD_PUMP, VERSION);
  stubMillis = 4294967000UL;  // 296 ms before the counter wraps
  busUpdate();
  TEST_ASSERT_EQUAL(4294967, mazebus::bus.uptimeS);
  stubMillis = 1704;  // 2000 ms later, after the wrap
  busUpdate();
  TEST_ASSERT_EQUAL(4294969, mazebus::bus.uptimeS);
}

void test_the_sketch_cannot_write_a_status_register() {
  busBegin(NODE, BOARD_PUMP, VERSION);
  busWrite(19, 77);
  busWrite(REG_VERSION, 77);
  busWrite(REG_RESPONSE_TIMEOUT_MS, 77);
  TEST_ASSERT_EQUAL(77, reg(19));
  TEST_ASSERT_EQUAL(VERSION, reg(REG_VERSION));
  TEST_ASSERT_EQUAL(50, reg(REG_RESPONSE_TIMEOUT_MS));
  TEST_ASSERT_EQUAL(0, reg(32));  // a register that does not exist
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_begin_releases_d2_before_the_bus_starts);
  RUN_TEST(test_begin_sets_the_short_timeouts);
  RUN_TEST(test_begin_fills_the_status_registers);
  RUN_TEST(test_begin_reports_a_bus_that_did_not_start);
  RUN_TEST(test_restart_count_rises_and_keeps_to_its_two_cells);
  RUN_TEST(test_restart_count_stops_below_the_unwritten_value);
  RUN_TEST(test_refuse_counts_and_accept_clears_the_error);
  RUN_TEST(test_state_and_completed_show_at_once);
  RUN_TEST(test_fault_is_not_counted_and_the_next_command_clears_it);
  RUN_TEST(test_counters_stop_at_65535);
  RUN_TEST(test_a_timeout_inside_its_range_is_applied);
  RUN_TEST(test_a_timeout_outside_its_range_is_refused_and_put_back);
  RUN_TEST(test_an_accepted_timeout_clears_an_error_but_not_a_fault);
  RUN_TEST(test_a_status_register_the_program_wrote_is_restored);
  RUN_TEST(test_uptime_counts_seconds_in_two_halves);
  RUN_TEST(test_uptime_goes_on_when_millis_wraps);
  RUN_TEST(test_the_sketch_cannot_write_a_status_register);
  return UNITY_END();
}
