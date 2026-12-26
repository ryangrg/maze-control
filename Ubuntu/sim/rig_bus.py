"""A stand-in for the rig's serial port, for the rig checker (mazecontrol/rig_checker.py).

Answers through the device models of sim/bus.py, so a barrier is silent while its stroke
runs and loses what is sent to it meanwhile. The models do not make the other boards deaf
after an unanswered request (Docs/rig_facts.md, section 1.5): that is what the tests are
there to measure on the real maze.
"""

import time
from collections.abc import Sequence
from typing import Any

from mazecontrol.rig_tests import Exchange

from sim import bus


class RealClock:
    """Real time, with the two calls the device models use."""

    def time(self) -> float:
        """Return time.perf_counter()."""
        return time.perf_counter()

    def sleep(self, seconds: float) -> None:
        """Wait for a time in seconds."""
        time.sleep(seconds)


class FastClock:
    """A clock that jumps ahead in place of waiting, so a check runs in no time."""

    def __init__(self) -> None:
        self.now = 0.0

    def time(self) -> float:
        """Return the clock's time in seconds."""
        return self.now

    def sleep(self, seconds: float) -> None:
        """Move the clock ahead by a time in seconds."""
        self.now += seconds


class SimBus:
    """The device models of sim/bus.py, as the Bus that mazecontrol/rig_tests.py asks for.

    Attributes:
        clock: The clock the models and the tests share.
        nodes: The model behind each Modbus ID that has been addressed.
    """

    def __init__(self, clock: Any = None) -> None:
        """Take over the models' clock.

        Args:
            clock: A FastClock for a check. The default is real time.
        """
        self.clock = clock or RealClock()
        bus.clock = self.clock
        self.nodes: dict[int, bus.Node] = {}

    def _node(self, device: int) -> bus.Node:
        """Return the model at a Modbus ID, made when it is first addressed."""
        if device not in self.nodes:
            self.nodes[device] = bus.Node(device)
        return self.nodes[device]

    def now(self) -> float:
        """Return the clock's time in seconds."""
        return self.clock.time()

    def wait_until(self, moment: float) -> None:
        """Wait for a moment of the clock's time."""
        left = moment - self.clock.time()
        if left > 0:
            self.clock.sleep(left)

    def _exchange(self, call: Any) -> Exchange:
        """Run one command against a model and time it."""
        sent = self.clock.time()
        value, kind = None, ''
        try:
            value = call()
        except bus.NoResponseError:
            kind = 'none'
        except bus.IllegalRequestError:
            kind = 'refused'
        except bus.InvalidResponseError:
            kind = 'crc'
        return Exchange(not kind, sent, self.clock.time(), value=value, kind=kind)

    def read(self, device: int, register: int, timeout: float) -> Exchange:
        """Read one holding register of a model."""
        return self._exchange(lambda: self._node(device).read(register, timeout))

    def write(self, device: int, register: int, values: Sequence[int], timeout: float) -> Exchange:
        """Write consecutive holding registers of a model."""
        return self._exchange(lambda: self._node(device).write(register, values, timeout))

    def close(self) -> None:
        """Do nothing: there is no port to close."""
