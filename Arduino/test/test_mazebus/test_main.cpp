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
  TEST_ASSERT_EQUAL(38, server().registerCount);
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
  TEST_ASSERT_EQUAL(0, reg(38));  // a register that does not exist
}

// The time-outs in force, in the library and in the registers.
static void assertTimeouts(uint16_t response, uint16_t byte, uint16_t stream) {
  TEST_ASSERT_EQUAL(response * 1000UL, server().stubConnection.responseUs);
  TEST_ASSERT_EQUAL(byte * 1000UL, server().stubConnection.byteUs);
  TEST_ASSERT_EQUAL(stream, RS485.timeoutMs);
  TEST_ASSERT_EQUAL(response, reg(REG_RESPONSE_TIMEOUT_MS));
  TEST_ASSERT_EQUAL(byte, reg(REG_BYTE_TIMEOUT_MS));
  TEST_ASSERT_EQUAL(stream, reg(REG_STREAM_TIMEOUT_MS));
}

static void programSends(uint16_t response, uint16_t byte, uint16_t stream, uint16_t command) {
  programWrites(REG_RESPONSE_TIMEOUT_MS, response);
  programWrites(REG_BYTE_TIMEOUT_MS, byte);
  programWrites(REG_STREAM_TIMEOUT_MS, stream);
  programWrites(REG_SETTINGS_COMMAND, command);
  busUpdate();
}

static void restart() {
  powerUp();
  TEST_ASSERT_TRUE(busBegin(NODE, BOARD_PUMP, VERSION));
}

void test_a_timeout_that_was_not_saved_is_lost_at_a_restart() {
  restart();
  const int writes = EEPROM.writes;
  programSends(300, 20, 600, SETTINGS_NONE);
  assertTimeouts(300, 20, 600);
  TEST_ASSERT_EQUAL(writes, EEPROM.writes);
  restart();
  assertTimeouts(50, 10, 10);
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
}

void test_saved_timeouts_are_used_after_a_restart() {
  const int32_t cycles = 123456;
  EEPROM.put(0, cycles);
  restart();
  programSends(300, 20, 600, SETTINGS_SAVE);
  TEST_ASSERT_EQUAL(SETTINGS_NONE, reg(REG_SETTINGS_COMMAND));
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
  const int writes = EEPROM.writes;
  programWrites(REG_SETTINGS_COMMAND, SETTINGS_SAVE);
  busUpdate();
  TEST_ASSERT_EQUAL(writes, EEPROM.writes);  // unchanged values are not written again
  restart();
  assertTimeouts(300, 20, 600);
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(2, reg(REG_RESTARTS));
  int32_t stored = 0;
  TEST_ASSERT_EQUAL(cycles, EEPROM.get(0, stored));
  TEST_ASSERT_EQUAL_UINT8(0xFF, EEPROM.cells[15]);  // the cell after the settings
}

void test_defaults_command_erases_the_saved_timeouts() {
  restart();
  programSends(300, 20, 600, SETTINGS_SAVE);
  programWrites(REG_SETTINGS_COMMAND, SETTINGS_DEFAULTS);
  busUpdate();
  assertTimeouts(50, 10, 10);
  restart();
  assertTimeouts(50, 10, 10);
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
}

void test_a_board_with_no_saved_id_answers_at_the_sketchs_id() {
  restart();
  TEST_ASSERT_EQUAL(NODE, server().nodeId);
  TEST_ASSERT_EQUAL(NODE, reg(REG_BOARD_ID));
  TEST_ASSERT_EQUAL(0, reg(REG_NEW_BOARD_ID));
  programWrites(REG_BOARD_ID, 99);  // the board writes this register
  busUpdate();
  TEST_ASSERT_EQUAL(NODE, reg(REG_BOARD_ID));
}

void test_a_new_id_is_used_at_once_and_after_a_restart() {
  restart();
  programWrites(REG_NEW_BOARD_ID, 104);
  busUpdate();
  TEST_ASSERT_EQUAL(-1, server().stubConnection.slave);  // not without the command
  TEST_ASSERT_EQUAL(NODE, reg(REG_BOARD_ID));
  programWrites(REG_SETTINGS_COMMAND, SETTINGS_SAVE_ID);
  busUpdate();
  TEST_ASSERT_EQUAL(104, server().stubConnection.slave);
  TEST_ASSERT_EQUAL(104, reg(REG_BOARD_ID));
  TEST_ASSERT_EQUAL(0, reg(REG_NEW_BOARD_ID));
  TEST_ASSERT_EQUAL(SETTINGS_NONE, reg(REG_SETTINGS_COMMAND));
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
  restart();
  TEST_ASSERT_EQUAL(104, server().nodeId);
  TEST_ASSERT_EQUAL(104, reg(REG_BOARD_ID));
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
}

void test_save_and_defaults_leave_the_id_alone() {
  restart();
  programWrites(REG_NEW_BOARD_ID, 104);
  programWrites(REG_SETTINGS_COMMAND, SETTINGS_SAVE_ID);
  busUpdate();
  programWrites(REG_NEW_BOARD_ID, 55);  // a stray write, cleared by the next command
  programSends(300, 20, 600, SETTINGS_SAVE);
  TEST_ASSERT_EQUAL(0, reg(REG_NEW_BOARD_ID));
  programWrites(REG_SETTINGS_COMMAND, SETTINGS_DEFAULTS);
  busUpdate();
  TEST_ASSERT_EQUAL(104, reg(REG_BOARD_ID));
  restart();
  TEST_ASSERT_EQUAL(104, server().nodeId);
  assertTimeouts(50, 10, 10);
}

void test_an_id_outside_1_to_247_is_refused() {
  restart();
  const uint16_t wrong[] = {0, 248, 1000};
  uint16_t refused = 0;
  for (const uint16_t id : wrong) {
    programWrites(REG_NEW_BOARD_ID, id);
    programWrites(REG_SETTINGS_COMMAND, SETTINGS_SAVE_ID);
    busUpdate();
    refused++;
    TEST_ASSERT_EQUAL(refused, reg(REG_REFUSED));
    TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
    TEST_ASSERT_EQUAL(NODE, reg(REG_BOARD_ID));
  }
  TEST_ASSERT_EQUAL_UINT8(0xFF, EEPROM.cells[15]);
  programWrites(REG_NEW_BOARD_ID, 247);
  programWrites(REG_SETTINGS_COMMAND, SETTINGS_SAVE_ID);
  busUpdate();
  TEST_ASSERT_EQUAL(247, reg(REG_BOARD_ID));
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
}

void test_an_id_is_not_saved_during_an_action() {
  restart();
  busSetState(1);
  programWrites(REG_NEW_BOARD_ID, 104);
  programWrites(REG_SETTINGS_COMMAND, SETTINGS_SAVE_ID);
  busUpdate();
  TEST_ASSERT_EQUAL(ERROR_BUSY, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(NODE, reg(REG_BOARD_ID));
  TEST_ASSERT_EQUAL(0, reg(REG_NEW_BOARD_ID));
}

void test_a_damaged_saved_id_brings_the_sketchs_id_and_an_error() {
  for (int cell = 15; cell < 17; cell++) {
    EEPROM.erase();
    restart();
    programWrites(REG_NEW_BOARD_ID, 104);
    programWrites(REG_SETTINGS_COMMAND, SETTINGS_SAVE_ID);
    busUpdate();
    EEPROM.cells[cell] ^= 0x01;
    restart();
    TEST_ASSERT_EQUAL(NODE, server().nodeId);
    TEST_ASSERT_EQUAL(ERROR_SETTINGS, reg(REG_LAST_ERROR));
  }
}

void test_a_damaged_cell_brings_the_defaults_and_an_error() {
  for (int cell = 6; cell < 15; cell++) {
    EEPROM.erase();
    restart();
    programSends(300, 20, 600, SETTINGS_SAVE);
    EEPROM.cells[cell] ^= 0x01;
    restart();
    assertTimeouts(50, 10, 10);
    TEST_ASSERT_EQUAL(ERROR_SETTINGS, reg(REG_LAST_ERROR));
    TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
  }
}

void test_a_saved_value_outside_its_range_is_not_used() {
  restart();
  mazebus::bus.timeoutMs[mazebus::TIMEOUT_RESPONSE] = 39;
  mazebus::saveSettings();  // a right CRC over a wrong value
  restart();
  assertTimeouts(50, 10, 10);
  TEST_ASSERT_EQUAL(ERROR_SETTINGS, reg(REG_LAST_ERROR));
}

void test_settings_command_is_refused_during_an_action() {
  restart();
  busSetState(1);
  const int writes = EEPROM.writes;
  programSends(300, 20, 600, SETTINGS_SAVE);
  TEST_ASSERT_EQUAL(ERROR_BUSY, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(1, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(SETTINGS_NONE, reg(REG_SETTINGS_COMMAND));
  TEST_ASSERT_EQUAL(writes, EEPROM.writes);
}

void test_an_unknown_settings_command_is_refused() {
  restart();
  const int writes = EEPROM.writes;
  programWrites(REG_SETTINGS_COMMAND, 4);
  busUpdate();
  TEST_ASSERT_EQUAL(ERROR_UNKNOWN, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(SETTINGS_NONE, reg(REG_SETTINGS_COMMAND));
  TEST_ASSERT_EQUAL(writes, EEPROM.writes);
}

void test_nothing_is_saved_with_a_refused_timeout() {
  restart();
  const int writes = EEPROM.writes;
  programSends(39, 20, 600, SETTINGS_SAVE);
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(writes, EEPROM.writes);
}

void test_saving_keeps_the_code_of_a_fault() {
  restart();
  busFault(ERROR_MAX_TIME);
  programSends(300, 20, 600, SETTINGS_SAVE);
  TEST_ASSERT_EQUAL(STATE_FAULT, reg(REG_STATE));
  TEST_ASSERT_EQUAL(ERROR_MAX_TIME, reg(REG_LAST_ERROR));
  restart();
  assertTimeouts(300, 20, 600);
}

void test_begin_uses_9600_baud_with_nothing_saved() {
  restart();
  TEST_ASSERT_EQUAL(9600, server().baud);
  TEST_ASSERT_EQUAL(BAUD_9600, reg(REG_BAUD));
  TEST_ASSERT_EQUAL(BAUD_NONE, reg(REG_BAUD_TRIAL));
  TEST_ASSERT_EQUAL(60, reg(REG_BAUD_TRIAL_S));
  TEST_ASSERT_EQUAL(0, RS485.begins);  // only the library started the port
}

void test_a_baud_trial_that_is_not_saved_ends_by_itself() {
  restart();
  const int writes = EEPROM.writes;
  programWrites(REG_BAUD_TRIAL, BAUD_57600);
  busUpdate();
  TEST_ASSERT_EQUAL(57600, RS485.baud);
  TEST_ASSERT_EQUAL(BAUD_57600, reg(REG_BAUD));
  TEST_ASSERT_EQUAL(BAUD_57600, reg(REG_BAUD_TRIAL));
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
  stubMillis = 59999;
  busUpdate();
  TEST_ASSERT_EQUAL(57600, RS485.baud);
  stubMillis = 60000;
  busUpdate();
  TEST_ASSERT_EQUAL(9600, RS485.baud);
  TEST_ASSERT_EQUAL(BAUD_9600, reg(REG_BAUD));
  TEST_ASSERT_EQUAL(BAUD_NONE, reg(REG_BAUD_TRIAL));
  TEST_ASSERT_EQUAL(ERROR_TRIAL_ENDED, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(writes, EEPROM.writes);
  restart();
  TEST_ASSERT_EQUAL(9600, server().baud);
}

void test_saving_during_a_trial_keeps_the_rate_after_a_restart() {
  restart();
  programWrites(REG_BAUD_TRIAL, BAUD_38400);
  busUpdate();
  programWrites(REG_SETTINGS_COMMAND, SETTINGS_SAVE);
  busUpdate();
  TEST_ASSERT_EQUAL(BAUD_NONE, reg(REG_BAUD_TRIAL));
  TEST_ASSERT_EQUAL(BAUD_38400, reg(REG_BAUD));
  stubMillis = 400000;
  busUpdate();
  TEST_ASSERT_EQUAL(38400, RS485.baud);  // no return once saved
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
  restart();
  TEST_ASSERT_EQUAL(38400, server().baud);
  TEST_ASSERT_EQUAL(BAUD_38400, reg(REG_BAUD));
  assertTimeouts(50, 10, 10);
}

void test_a_trial_returns_to_the_saved_rate_not_to_9600() {
  restart();
  programWrites(REG_BAUD_TRIAL, BAUD_19200);
  busUpdate();
  programWrites(REG_SETTINGS_COMMAND, SETTINGS_SAVE);
  busUpdate();
  programWrites(REG_BAUD_TRIAL, BAUD_115200);
  busUpdate();
  TEST_ASSERT_EQUAL(115200, RS485.baud);
  programWrites(REG_BAUD_TRIAL, BAUD_NONE);  // the program ends the trial
  busUpdate();
  TEST_ASSERT_EQUAL(19200, RS485.baud);
  TEST_ASSERT_EQUAL(BAUD_19200, reg(REG_BAUD));
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
}

void test_defaults_command_returns_the_board_to_9600() {
  restart();
  programWrites(REG_BAUD_TRIAL, BAUD_19200);
  busUpdate();
  programWrites(REG_SETTINGS_COMMAND, SETTINGS_SAVE);
  busUpdate();
  programWrites(REG_SETTINGS_COMMAND, SETTINGS_DEFAULTS);
  busUpdate();
  TEST_ASSERT_EQUAL(9600, RS485.baud);
  TEST_ASSERT_EQUAL(BAUD_9600, reg(REG_BAUD));
  restart();
  TEST_ASSERT_EQUAL(9600, server().baud);
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
}

void test_the_two_exact_rates_can_be_tried_and_saved() {
  restart();
  programWrites(REG_BAUD_TRIAL, BAUD_250000);
  busUpdate();
  TEST_ASSERT_EQUAL(250000, RS485.baud);
  TEST_ASSERT_EQUAL(BAUD_250000, reg(REG_BAUD));
  programWrites(REG_BAUD_TRIAL, BAUD_500000);
  busUpdate();
  TEST_ASSERT_EQUAL(500000, RS485.baud);
  TEST_ASSERT_EQUAL(BAUD_500000, reg(REG_BAUD));
  TEST_ASSERT_EQUAL(0, reg(REG_REFUSED));
  programWrites(REG_SETTINGS_COMMAND, SETTINGS_SAVE);
  busUpdate();
  TEST_ASSERT_EQUAL(BAUD_NONE, reg(REG_BAUD_TRIAL));
  restart();  // the saved rate is used at the next start
  TEST_ASSERT_EQUAL(500000, server().baud);
  TEST_ASSERT_EQUAL(BAUD_500000, reg(REG_BAUD));
}

void test_a_baud_code_that_is_no_rate_is_refused() {
  restart();
  programWrites(REG_BAUD_TRIAL, BAUD_500000 + 1);
  busUpdate();
  TEST_ASSERT_EQUAL(BAUD_NONE, reg(REG_BAUD_TRIAL));
  TEST_ASSERT_EQUAL(BAUD_9600, reg(REG_BAUD));
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(1, reg(REG_REFUSED));
  TEST_ASSERT_EQUAL(0, RS485.begins);
}

void test_a_baud_trial_is_refused_during_an_action() {
  restart();
  busSetState(1);
  programWrites(REG_BAUD_TRIAL, BAUD_19200);
  busUpdate();
  TEST_ASSERT_EQUAL(BAUD_NONE, reg(REG_BAUD_TRIAL));
  TEST_ASSERT_EQUAL(ERROR_BUSY, reg(REG_LAST_ERROR));
  TEST_ASSERT_EQUAL(0, RS485.begins);
}

void test_the_trial_time_is_kept_to_its_range() {
  restart();
  programWrites(REG_BAUD_TRIAL_S, 9);
  busUpdate();
  TEST_ASSERT_EQUAL(60, reg(REG_BAUD_TRIAL_S));
  TEST_ASSERT_EQUAL(ERROR_RANGE, reg(REG_LAST_ERROR));
  programWrites(REG_BAUD_TRIAL_S, 301);
  busUpdate();
  TEST_ASSERT_EQUAL(60, reg(REG_BAUD_TRIAL_S));
  TEST_ASSERT_EQUAL(2, reg(REG_REFUSED));
  programWrites(REG_BAUD_TRIAL_S, 10);
  programWrites(REG_BAUD_TRIAL, BAUD_19200);
  busUpdate();
  TEST_ASSERT_EQUAL(ERROR_NONE, reg(REG_LAST_ERROR));
  stubMillis = 10000;
  busUpdate();
  TEST_ASSERT_EQUAL(9600, RS485.baud);
}

void test_a_trial_that_ends_keeps_the_code_of_a_fault() {
  restart();
  busFault(ERROR_MAX_TIME);
  programWrites(REG_BAUD_TRIAL, BAUD_19200);
  busUpdate();
  stubMillis = 60000;
  busUpdate();
  TEST_ASSERT_EQUAL(9600, RS485.baud);
  TEST_ASSERT_EQUAL(ERROR_MAX_TIME, reg(REG_LAST_ERROR));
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
  RUN_TEST(test_a_timeout_that_was_not_saved_is_lost_at_a_restart);
  RUN_TEST(test_saved_timeouts_are_used_after_a_restart);
  RUN_TEST(test_defaults_command_erases_the_saved_timeouts);
  RUN_TEST(test_a_board_with_no_saved_id_answers_at_the_sketchs_id);
  RUN_TEST(test_a_new_id_is_used_at_once_and_after_a_restart);
  RUN_TEST(test_save_and_defaults_leave_the_id_alone);
  RUN_TEST(test_an_id_outside_1_to_247_is_refused);
  RUN_TEST(test_an_id_is_not_saved_during_an_action);
  RUN_TEST(test_a_damaged_saved_id_brings_the_sketchs_id_and_an_error);
  RUN_TEST(test_a_damaged_cell_brings_the_defaults_and_an_error);
  RUN_TEST(test_a_saved_value_outside_its_range_is_not_used);
  RUN_TEST(test_settings_command_is_refused_during_an_action);
  RUN_TEST(test_an_unknown_settings_command_is_refused);
  RUN_TEST(test_nothing_is_saved_with_a_refused_timeout);
  RUN_TEST(test_saving_keeps_the_code_of_a_fault);
  RUN_TEST(test_begin_uses_9600_baud_with_nothing_saved);
  RUN_TEST(test_a_baud_trial_that_is_not_saved_ends_by_itself);
  RUN_TEST(test_saving_during_a_trial_keeps_the_rate_after_a_restart);
  RUN_TEST(test_a_trial_returns_to_the_saved_rate_not_to_9600);
  RUN_TEST(test_defaults_command_returns_the_board_to_9600);
  RUN_TEST(test_the_two_exact_rates_can_be_tried_and_saved);
  RUN_TEST(test_a_baud_code_that_is_no_rate_is_refused);
  RUN_TEST(test_a_baud_trial_is_refused_during_an_action);
  RUN_TEST(test_the_trial_time_is_kept_to_its_range);
  RUN_TEST(test_a_trial_that_ends_keeps_the_code_of_a_fault);
  return UNITY_END();
}
