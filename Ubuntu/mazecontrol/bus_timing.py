"""Measure how the maze's Modbus devices answer read requests sent at a chosen pace.

    python -m mazecontrol.bus_timing <output folder> [--low-latency]

Run it on the rig, from the Ubuntu folder, while the control program is closed: only one
program can use the serial port. It sends nothing but "read holding register 0" requests
(Modbus function 3), so no barrier moves, no pump runs and no light changes.

Every device on the bus hears every request. On 2026-12-22 a first version of this script
read without a rest for about a minute (a request every 20 to 40 ms), and after roughly a
thousand requests all 21 devices stopped answering together, until the bus had been left
alone. So this version never keeps the bus busy:

- requests go out in bursts of at most BURST (one for each barrier of the largest barrier
  change), with REST seconds of silence after each burst;
- the silence between the requests of a burst starts at the control program's 250 ms and
  is shortened step by step (GAPS_MS);
- before every step each device is read once, slowly, and the run goes on only if all
  answer;
- the first request that is not answered ends the run. The script then reads one device
  every RECOVERY_PERIOD seconds and records when the devices answer again.

With --continuous the script looks for the traffic the bus cannot take: it reads without
a rest, a request every CONTINUOUS_GAP_MS after the previous answer, for a longer time at
each step (CONTINUOUS_SECONDS), with a rest and a slow read of every device between the
steps. It ends at the first request that is not answered, and then records the recovery.

With --resync the script measures how long the devices need after a damaged frame. It
sends the first half of a read request (a frame cut short, which no device can act on),
waits a chosen time, and then sends a complete read to another device. A device that is
still waiting for the rest of the cut frame does not answer. The waits go from long to
short (RESYNC_WAITS_MS), each tried RESYNC_TRIES times with RESYNC_REST seconds of rest.

The results go to <output folder>/bus_timing_<time>.json. With --low-latency the serial
adapter's latency timer is set to 1 ms for the run and set back afterwards.
"""

import argparse
import json
import logging
import os
import statistics
import sys
import time
from typing import Any

import serial

log = logging.getLogger('maze.bus_timing')

PORT = '/dev/ttyUSB0'
BAUD = 9600
ACTUATORS = [1, 2, 3, 5, 6, 7, 9, 10, 11, 13, 14, 15, 18, 19, 20, 17]
PUMPS = [4, 16, 12, 8]
LIGHTS = [21]
READ_HOLDING = 3
REGISTER = 0
ANSWER_BYTES = 7  # device, function, byte count, two data bytes, two CRC bytes
TIMEOUT = 0.30
BURST = 16
REST = 1.5
BURSTS_PER_STEP = 3
GAPS_MS = [250.0, 150.0, 100.0, 75.0, 50.0, 35.0, 25.0, 15.0, 10.0, 5.0]
HEALTH_GAP = 0.30
RECOVERY_PERIOD = 10.0
CONTINUOUS_GAP_MS = 20.0
CONTINUOUS_SECONDS = [2.0, 4.0, 8.0, 16.0, 32.0, 64.0, 128.0]
CONTINUOUS_REST = 5.0
RESYNC_WAITS_MS = [1500.0, 1000.0, 750.0, 600.0, 500.0, 400.0, 300.0, 200.0, 100.0, 50.0, 20.0]
RESYNC_TRIES = 5
RESYNC_REST = 3.0
CUT_FRAME_BYTES = 4
RECOVERY_LIMIT = 900.0
RECOVER_AFTER_FAILURE = 0.10
LATENCY_FILE = '/sys/bus/usb-serial/devices/ttyUSB0/latency_timer'
CRC_START = 0xFFFF
CRC_POLYNOMIAL = 0xA001


def crc16(frame: bytes) -> bytes:
    """Compute the Modbus RTU checksum of a frame.

    Args:
        frame: The frame without its checksum.

    Returns:
        The two checksum bytes, low byte first, as they follow the frame on the wire.
    """
    crc = CRC_START
    for byte in frame:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ CRC_POLYNOMIAL if crc & 1 else crc >> 1
    return bytes([crc & 0xFF, crc >> 8])


def read_request(device: int) -> bytes:
    """Build the request that reads holding register 0 of a device.

    Args:
        device: The device's Modbus ID.

    Returns:
        The eight bytes of the request.
    """
    frame = bytes([device, READ_HOLDING, 0, REGISTER, 0, 1])
    return frame + crc16(frame)


def wait_until(moment: float) -> None:
    """Wait for a moment of time.perf_counter(), without the slack of time.sleep().

    Args:
        moment: The value of time.perf_counter() to wait for.
    """
    while True:
        left = moment - time.perf_counter()
        if left <= 0:
            return
        if left > 0.003:  # noqa: PLR2004 (sleep only while well clear of the moment)
            time.sleep(left - 0.002)


class Bus:
    """The serial port, with the time at which the last answer ended."""

    def __init__(self) -> None:
        self.port = serial.Serial(PORT, BAUD, timeout=TIMEOUT)
        self.sent = 0
        self.last_end = time.perf_counter()

    def exchange(self, device: int, silence: float, timeout: float) -> dict[str, Any]:
        """Send one read request and take the answer.

        Args:
            device: The device's Modbus ID.
            silence: Seconds to leave between the end of the previous answer and the
                start of this request.
            timeout: Seconds to wait for the complete answer.

        Returns:
            'ok', the answer time in ms (from the last request byte leaving the computer
            to the complete answer), the register's 'value', and for a failure its 'kind':
            'none' (no byte), 'short', 'crc' or 'other device'.
        """
        self.port.timeout = timeout
        wait_until(self.last_end + silence)
        self.port.reset_input_buffer()
        self.port.write(read_request(device))
        self.sent += 1
        self.port.flush()
        sent = time.perf_counter()
        answer = self.port.read(ANSWER_BYTES)
        self.last_end = time.perf_counter()
        result: dict[str, Any] = {'ok': False, 'ms': (self.last_end - sent) * 1000}
        if len(answer) < ANSWER_BYTES:
            result['kind'] = 'short' if answer else 'none'
        elif crc16(answer[:-2]) != answer[-2:]:
            result['kind'] = 'crc'
        elif answer[0] != device or answer[1] != READ_HOLDING:
            result['kind'] = 'other device'
        else:
            result.update(ok=True, value=(answer[3] << 8) | answer[4])
        if not result['ok']:
            # let a device that is still sending finish before the next request
            time.sleep(RECOVER_AFTER_FAILURE)
            self.last_end = time.perf_counter()
        return result


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Reduce a list of exchanges to counts and the spread of the answer times.

    Args:
        results: Exchanges as Bus.exchange() returned them.

    Returns:
        The number sent and answered, the failures by kind, and for the answered ones the
        minimum, median, 99th percentile and maximum time in ms.
    """
    times = sorted(result['ms'] for result in results if result['ok'])
    kinds: dict[str, int] = {}
    for result in results:
        if not result['ok']:
            kinds[result['kind']] = kinds.get(result['kind'], 0) + 1
    summary: dict[str, Any] = {'sent': len(results), 'answered': len(times), 'failures': kinds}
    if times:
        summary.update(
            min_ms=round(times[0], 2),
            median_ms=round(statistics.median(times), 2),
            p99_ms=round(times[min(len(times) - 1, int(len(times) * 0.99))], 2),
            max_ms=round(times[-1], 2),
        )
    return summary


def health(bus: Bus, devices: list[int]) -> list[int]:
    """Read every device once, slowly.

    Args:
        bus: The open bus.
        devices: The Modbus IDs to read.

    Returns:
        The IDs that did not answer.
    """
    return [device for device in devices if not bus.exchange(device, HEALTH_GAP, TIMEOUT)['ok']]


def step(bus: Bus, devices: list[int], gap_ms: float) -> dict[str, Any]:
    """Send a few bursts with one silence between their requests; stop at the first failure.

    Args:
        bus: The open bus.
        devices: The Modbus IDs, read in turn.
        gap_ms: The silence between the end of an answer and the next request, in ms.

    Returns:
        The summary of the exchanges, with 'failed' (the first failed exchange and the
        device it was sent to) when one was not answered.
    """
    results: list[dict[str, Any]] = []
    failed = None
    for burst in range(BURSTS_PER_STEP):
        wait_until(bus.last_end + REST)
        for index in range(BURST):
            device = devices[(burst * BURST + index) % len(devices)]
            result = bus.exchange(device, gap_ms / 1000 if index else 0, TIMEOUT)
            results.append(result)
            if not result['ok']:
                failed = {'device': device, 'kind': result['kind'], 'request_number': bus.sent}
                break
        if failed:
            break
    summary = summarize(results)
    summary['failed'] = failed
    return summary


def recovery(bus: Bus, device: int) -> dict[str, Any]:
    """After a failure, read one device at long intervals until it answers again.

    Args:
        bus: The open bus.
        device: The Modbus ID to read.

    Returns:
        Whether the device answered again, after how many seconds and how many reads.
    """
    started = time.perf_counter()
    reads = 0
    while time.perf_counter() - started < RECOVERY_LIMIT:
        time.sleep(RECOVERY_PERIOD)
        reads += 1
        if bus.exchange(device, 0, TIMEOUT)['ok']:
            return {
                'recovered': True,
                'seconds': round(time.perf_counter() - started),
                'reads': reads,
            }
        log.info('recovery: device %s silent after %d s', device, time.perf_counter() - started)
    return {'recovered': False, 'seconds': round(time.perf_counter() - started), 'reads': reads}


def latency_timer() -> int | None:
    """Read the serial adapter's latency timer.

    Returns:
        The timer in ms, or None when the adapter does not report one.
    """
    if not os.path.exists(LATENCY_FILE):
        return None
    with open(LATENCY_FILE) as file:
        return int(file.read())


def ladder(bus: Bus, devices: list[int]) -> dict[str, Any]:
    """Shorten the silence between requests step by step, with a health check before each.

    Args:
        bus: The open bus.
        devices: The Modbus IDs.

    Returns:
        The steps by their silence in ms, and how the run ended.
    """
    steps: dict[str, Any] = {}
    for gap_ms in GAPS_MS:
        silent = health(bus, devices)
        if silent:
            log.info('health check before %s ms: no answer from %s', gap_ms, silent)
            return {
                'steps': steps,
                'ended': f'health check failed before {gap_ms} ms',
                'silent': silent,
            }
        steps[str(gap_ms)] = step(bus, devices, gap_ms)
        log.info('gap %5.1f ms: %s (requests so far: %d)', gap_ms, steps[str(gap_ms)], bus.sent)
        if steps[str(gap_ms)]['failed']:
            return {'steps': steps, 'ended': f'a request was not answered at {gap_ms} ms'}
    silent = health(bus, devices)
    return {'steps': steps, 'ended': 'all steps answered', 'silent_at_end': silent}


def continuous(bus: Bus, devices: list[int], gap_ms: float) -> dict[str, Any]:
    """Read without a rest for a longer time at each step, until a request is not answered.

    Args:
        bus: The open bus.
        devices: The Modbus IDs, read in turn.
        gap_ms: The silence between the end of an answer and the next request, in ms.

    Returns:
        The steps by their length in seconds, and how the run ended.
    """
    steps: dict[str, Any] = {}
    for seconds in CONTINUOUS_SECONDS:
        silent = health(bus, devices)
        if silent:
            return {
                'steps': steps,
                'ended': f'health check failed before {seconds} s',
                'silent': silent,
            }
        wait_until(bus.last_end + CONTINUOUS_REST)
        results: list[dict[str, Any]] = []
        started = time.perf_counter()
        failed = None
        while time.perf_counter() - started < seconds:
            device = devices[len(results) % len(devices)]
            result = bus.exchange(device, gap_ms / 1000, TIMEOUT)
            results.append(result)
            if not result['ok']:
                failed = {
                    'device': device,
                    'kind': result['kind'],
                    'request_number': bus.sent,
                    'request_of_step': len(results),
                    'seconds_into_step': round(time.perf_counter() - started, 2),
                }
                break
        steps[str(seconds)] = summarize(results)
        steps[str(seconds)]['failed'] = failed
        log.info(
            '%5.0f s without rest: %s (requests so far: %d)', seconds, steps[str(seconds)], bus.sent
        )
        if failed:
            return {'steps': steps, 'ended': f'a request was not answered in the {seconds} s step'}
    return {'steps': steps, 'ended': 'all steps answered', 'silent_at_end': health(bus, devices)}


def resync(bus: Bus, devices: list[int]) -> dict[str, Any]:
    """Measure the silence a device needs after a frame that was cut short.

    Args:
        bus: The open bus.
        devices: The Modbus IDs. The cut frame is addressed to the first one, and the
            complete read that follows goes to each of the others in turn.

    Returns:
        For each wait in ms: how many of the reads after a cut frame were answered.
    """
    waits: dict[str, Any] = {}
    target = 0
    for wait_ms in RESYNC_WAITS_MS:
        answered = 0
        for _ in range(RESYNC_TRIES):
            wait_until(bus.last_end + RESYNC_REST)
            bus.port.reset_input_buffer()
            bus.port.write(read_request(devices[0])[:CUT_FRAME_BYTES])
            bus.port.flush()
            bus.last_end = time.perf_counter()
            target = target % (len(devices) - 1) + 1
            answered += bus.exchange(devices[target], wait_ms / 1000, TIMEOUT)['ok']
        waits[str(wait_ms)] = {'tries': RESYNC_TRIES, 'answered': answered}
        log.info(
            'read %6.0f ms after a cut frame: %d of %d answered', wait_ms, answered, RESYNC_TRIES
        )
    time.sleep(RESYNC_REST)
    return {'waits': waits, 'ended': 'resync measured', 'silent_at_end': health(bus, devices)}


def main() -> None:
    """Run the paced measurement and write its results."""
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('output', help='folder for the results file')
    parser.add_argument('--low-latency', action='store_true', help='adapter timer at 1 ms')
    parser.add_argument('--continuous', action='store_true', help='look for the traffic limit')
    parser.add_argument('--gap-ms', type=float, default=CONTINUOUS_GAP_MS)
    parser.add_argument('--resync', action='store_true', help='silence needed after a cut frame')
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s', stream=sys.stdout)
    if os.environ.get('MAZE_CONTROL_SIM'):
        sys.exit('This measurement needs the real bus; unset MAZE_CONTROL_SIM.')
    os.makedirs(arguments.output, exist_ok=True)
    devices = ACTUATORS + PUMPS + LIGHTS
    bus = Bus()
    timer_before = latency_timer()
    if arguments.low_latency:
        bus.port.set_low_latency_mode(True)
    report: dict[str, Any] = {
        'started': time.strftime('%Y-%m-%d %H:%M:%S'),
        'port': PORT,
        'baud': BAUD,
        'adapter_latency_timer_ms': latency_timer(),
        'burst': BURST,
        'rest_s': REST,
    }
    log.info('adapter latency timer: %s ms', report['adapter_latency_timer_ms'])
    try:
        if arguments.resync:
            report.update(resync(bus, devices))
        elif arguments.continuous:
            report['gap_ms'] = arguments.gap_ms
            report.update(continuous(bus, devices, arguments.gap_ms))
        else:
            report.update(ladder(bus, devices))
        if report['ended'] not in ('all steps answered', 'resync measured'):
            report['recovery'] = recovery(bus, devices[0])
            log.info('recovery: %s', report['recovery'])
    finally:
        if arguments.low_latency:
            bus.port.set_low_latency_mode(False)
        report['adapter_latency_timer_after_ms'] = latency_timer()
        report['requests_sent'] = bus.sent
        bus.port.close()
        path = os.path.join(arguments.output, time.strftime('bus_timing_%Y%m%d_%H%M%S.json'))
        with open(path, 'w') as file:
            json.dump(report, file, indent=1)
        log.info(
            'ended: %s; timer %s -> %s ms; results: %s',
            report.get('ended'),
            timer_before,
            report['adapter_latency_timer_after_ms'],
            path,
        )


if __name__ == '__main__':
    main()
