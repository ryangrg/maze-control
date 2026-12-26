"""The rig's serial port for the rig checker's tests (mazecontrol/rig_tests.py).

Sends the same Modbus RTU frames as the control program (minimalmodbus writes every
register with function 16 and reads with function 3) and times each exchange with
time.perf_counter(). Only one program can use the port: port_users() lists the others.
"""

import os
import time
from collections.abc import Sequence
from typing import Any

from mazecontrol.rig_tests import Exchange

PORT = '/dev/ttyUSB0'
BAUD = 9600
READ_HOLDING = 3
WRITE_MULTIPLE = 16
ERROR_FLAG = 0x80  # set in the function code of a device's refusal
READ_ANSWER_BYTES = 7  # device, function, byte count, two data bytes, two CRC bytes
WRITE_ANSWER_BYTES = 8  # device, function, first register, register count, two CRC bytes
REFUSAL_BYTES = 5
CRC_BYTES = 2
CRC_START = 0xFFFF
CRC_POLYNOMIAL = 0xA001
BYTE = 0xFF
LATE_BYTES = 0.10  # seconds given to a device that is still sending after a failure
SLEEP_SLACK = 0.002  # seconds before a moment at which sleeping gives way to waiting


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
    return bytes([crc & BYTE, crc >> 8])


def read_request(device: int, register: int) -> bytes:
    """Build the request that reads one holding register.

    Args:
        device: The device's Modbus ID.
        register: The register's number.

    Returns:
        The eight bytes of the request.
    """
    frame = bytes([device, READ_HOLDING, register >> 8, register & BYTE, 0, 1])
    return frame + crc16(frame)


def write_request(device: int, register: int, values: Sequence[int]) -> bytes:
    """Build the request that writes consecutive holding registers (function 16).

    Args:
        device: The device's Modbus ID.
        register: The first register's number.
        values: The values, one for each register, each from 0 to 65535.

    Returns:
        The request: nine bytes and two more for each value.
    """
    count = len(values)
    frame = bytes([device, WRITE_MULTIPLE, register >> 8, register & BYTE, 0, count, 2 * count])
    for value in values:
        frame += bytes([value >> 8, value & BYTE])
    return frame + crc16(frame)


def answer_kind(answer: bytes, device: int, function: int, length: int) -> str:
    """Say what is wrong with an answer.

    Args:
        answer: The bytes that arrived.
        device: The device that was asked.
        function: The function code that was sent.
        length: The number of bytes a correct answer has.

    Returns:
        '' for a correct answer, else 'none', 'refused', 'short', 'crc' or 'other device'.
    """
    if not answer:
        return 'none'
    refusal = answer[:REFUSAL_BYTES]
    if len(refusal) == REFUSAL_BYTES and refusal[1] == function | ERROR_FLAG:
        return 'refused'
    if len(answer) < length:
        return 'short'
    if crc16(answer[:-CRC_BYTES]) != answer[-CRC_BYTES:]:
        return 'crc'
    if answer[0] != device or answer[1] != function:
        return 'other device'
    return ''


def port_users(port: str = PORT) -> list[str]:
    """List the other programs that have the serial port open.

    Args:
        port: The port's device file.

    Returns:
        One line for each process, with its ID and the start of its command line. Empty
        when the port is free, and on a system without /proc.
    """
    users = []
    for pid in os.listdir('/proc') if os.path.isdir('/proc') else []:
        if not pid.isdigit() or int(pid) == os.getpid():
            continue
        try:
            links = [os.readlink(f'/proc/{pid}/fd/{fd}') for fd in os.listdir(f'/proc/{pid}/fd')]
            if port in links:
                with open(f'/proc/{pid}/cmdline', 'rb') as file:
                    command = file.read().replace(b'\0', b' ').decode(errors='replace')
                users.append(f'process {pid}: {command.strip()[:80]}')
        except OSError:
            continue  # the process ended, or it belongs to another user
    return users


class SerialBus:
    """The rig's serial port, as the Bus that mazecontrol/rig_tests.py asks for."""

    def __init__(self, port: Any = None) -> None:
        """Open the port.

        Args:
            port: An open port to use in place of the rig's (a check passes a stand-in).
        """
        if port is None:
            import serial

            port = serial.Serial(PORT, BAUD, timeout=1.0)
        self._port = port

    def now(self) -> float:
        """Return time.perf_counter(), the clock every exchange is timed with."""
        return time.perf_counter()

    def wait_until(self, moment: float) -> None:
        """Wait for a moment of time.perf_counter(), without the slack of time.sleep().

        Args:
            moment: The value of time.perf_counter() to wait for.
        """
        while True:
            left = moment - time.perf_counter()
            if left <= 0:
                return
            if left > SLEEP_SLACK:
                time.sleep(left - SLEEP_SLACK)

    def _exchange(self, request: bytes, length: int, timeout: float) -> Exchange:
        """Send a request and take its answer.

        Args:
            request: The complete request.
            length: The number of bytes a correct answer has.
            timeout: Seconds to wait for the complete answer.

        Returns:
            The exchange, without the value of a read.
        """
        self._port.timeout = timeout
        self._port.reset_input_buffer()
        self._port.write(request)
        self._port.flush()
        sent = time.perf_counter()
        answer = self._port.read(length)
        done = time.perf_counter()
        kind = answer_kind(answer, request[0], request[1], length)
        if kind not in ('', 'none', 'refused'):
            time.sleep(LATE_BYTES)  # let a device that is still sending finish
            done = time.perf_counter()
        exchange = Exchange(not kind, sent, done, kind=kind)
        if exchange.ok and request[1] == READ_HOLDING:
            exchange.value = (answer[3] << 8) | answer[4]
        return exchange

    def read(self, device: int, register: int, timeout: float) -> Exchange:
        """Read one holding register.

        Args:
            device: The device's Modbus ID.
            register: The register's number.
            timeout: Seconds to wait for the complete answer.

        Returns:
            The exchange, with the register's value when it was answered.
        """
        return self._exchange(read_request(device, register), READ_ANSWER_BYTES, timeout)

    def write(self, device: int, register: int, values: Sequence[int], timeout: float) -> Exchange:
        """Write consecutive holding registers.

        Args:
            device: The device's Modbus ID.
            register: The first register's number.
            values: The values, one for each register.
            timeout: Seconds to wait for the complete answer.

        Returns:
            The exchange.
        """
        return self._exchange(write_request(device, register, values), WRITE_ANSWER_BYTES, timeout)

    def close(self) -> None:
        """Close the port."""
        self._port.close()
