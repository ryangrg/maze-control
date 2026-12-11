"""The simulated maze: track, doors, wells, the virtual tracker camera and the hardware state.

Positions are metres north and east of the maze centre. The track outline and the door and well
positions come from the MuJoCo twin of the rig (sim/assets/maze_plan.json says how). The camera
bends that plan the way the tracker's lens does, so the tracking coordinates the simulated
tracker reports, and the zones worked out from them with the Pi's own zone rule, look like the
rig's.

Two different divisions of the track are used and must not be confused:

- a *zone* is what the tracker reports: the Pi's boxes and triangles on the bent camera picture
  (`sim.pi_zones.zone_at`). The control program acts on zones.
- a *region* is a stretch of track between doors, numbered like the zone that covers most of it
  (`region_at`). Regions decide which track a rat can reach with the doors as they are. They
  are only used for drawing and for moving the simulated rat.
"""

import json
import os
from collections.abc import Sequence
from typing import overload

import cv2
import numpy as np

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets')

with open(os.path.join(ASSETS, 'maze_plan.json')) as _f:
    PLAN = json.load(_f)
with open(os.path.join(ASSETS, 'zones.json')) as _f:
    _ZONES = json.load(_f)

DOORS = PLAN['doors']  # rig order B1..B16, the action vector's columns 3..18
WELLS = PLAN['wells']  # 'NW', 'NE', 'SW', 'SE' -> zone, north_m, east_m
EXTENT = PLAN['plan_extent_m']
_CAM = PLAN['camera']
_A = PLAN['region_limits_m']['centre_door']
_B = PLAN['region_limits_m']['arm_door']
RING = 1.0  # distance of the ring's centreline from the maze centre

# A point closer than this to the camera's optical axis is not bent (radius in units of f pixels)
_ON_AXIS = 1e-9
# The diagonal spur that holds a well starts where both |north| and |east| pass _SPUR_EDGE_M
# and their sum passes _SPUR_SUM_M (metres)
_SPUR_EDGE_M = 0.95
_SPUR_SUM_M = 2.12
# Grey level (0 to 255) above which a pixel of the plan image is running surface
_TRACK_GREY = 127

# Regions joined by track with no door between them come first, then the pairs a door separates
_DOOR_PAIRS = [frozenset(door['closes_zones']) for door in DOORS]
_EDGES = (
    [frozenset(edge) for edge in _ZONES['walkable_edges']]
    + [frozenset(pair) for pair in _ZONES['corner_pairs']['pairs']]
    + [frozenset(pair) for pair in ((2, 6), (4, 8), (14, 18), (16, 20))]
)  # ring halves meet at the corners

# A point in the middle of each region, for placing the simulated rat by zone number
REGION_CENTRE = {
    11: (0.0, 0.0),
    12: (0.5, 0.0),
    10: (-0.5, 0.0),
    15: (0.0, 0.5),
    7: (0.0, -0.5),
    13: (RING, 0.0),
    9: (-RING, 0.0),
    19: (0.0, RING),
    3: (0.0, -RING),
    8: (RING, -0.55),
    16: (RING, 0.55),
    6: (-RING, -0.55),
    14: (-RING, 0.55),
    4: (0.55, -RING),
    2: (-0.55, -RING),
    20: (0.55, RING),
    18: (-0.55, RING),
    **{well['zone']: (well['north_m'], well['east_m']) for well in WELLS.values()},
}


# ---------------------------------------------------------------- the virtual tracker camera


def world_to_view(north: float, east: float) -> tuple[float, float]:
    """Convert a position on the maze floor to a pixel of the camera picture.

    The picture is the 480 x 480 camera picture with north at the top, bent the way the
    tracker's lens bends it (the division lens model of sim/assets/maze_plan.json).

    Args:
        north: Distance north of the maze centre, in metres.
        east: Distance east of the maze centre, in metres.

    Returns:
        The position as (column, row) in pixels of the camera picture. Columns run west to
        east and rows run north to south. The values are not rounded.
    """
    f, lam = _CAM['f'], _CAM['lam1']
    ux, uy = east * _CAM['px_per_m'] / f, -north * _CAM['px_per_m'] / f
    ru = (ux * ux + uy * uy) ** 0.5
    if ru < _ON_AXIS:
        k = 1.0
    else:  # invert r_u = r_d / (1 + lam r_d^2)
        k = (1 - max(1 - 4 * lam * ru * ru, 0.0) ** 0.5) / (2 * lam * ru) / ru
    return _CAM['cx'] + ux * k * f, _CAM['cy'] + uy * k * f


@overload
def view_to_world(column: float, row: float) -> tuple[float, float]: ...
@overload
def view_to_world(column: np.ndarray, row: np.ndarray) -> tuple[np.ndarray, np.ndarray]: ...
def view_to_world(
    column: float | np.ndarray, row: float | np.ndarray
) -> tuple[float | np.ndarray, float | np.ndarray]:
    """Convert a pixel of the camera picture to a position on the maze floor.

    The inverse of `world_to_view`. Works on numbers or numpy arrays.

    Args:
        column: Pixel column in the 480 x 480 camera picture with north at the top, counted
            west to east.
        row: Pixel row in the same picture, counted north to south.

    Returns:
        The position as (north, east) in metres from the maze centre. Arrays in give arrays
        of the same shape out.
    """
    f, lam = _CAM['f'], _CAM['lam1']
    vx, vy = (column - _CAM['cx']) / f, (row - _CAM['cy']) / f
    k = 1.0 / (1.0 + lam * (vx * vx + vy * vy))
    return -(vy * k * f) / _CAM['px_per_m'], (vx * k * f) / _CAM['px_per_m']


def world_to_tracking(north: float, east: float) -> tuple[int, int]:
    """Convert a position on the maze floor to the tracker's coordinates.

    The tracker's grid is 240 units on a side with x running south to north and y running
    west to east. The result is rounded to whole units and held inside the grid, as the Pi
    writes the values into a frame.

    Args:
        north: Distance north of the maze centre, in metres.
        east: Distance east of the maze centre, in metres.

    Returns:
        The position as (x, y) in tracking units, each from 0 to 239.
    """
    column, row = world_to_view(north, east)
    x, y = (479 - row) / 2.0, column / 2.0
    return int(min(max(round(x), 0), 239)), int(min(max(round(y), 0), 239))


def tracking_to_world(x: float, y: float) -> tuple[float, float]:
    """Convert the tracker's coordinates to a position on the maze floor.

    Args:
        x: Tracking units from the south edge, 0 to 239 (x runs south to north).
        y: Tracking units from the west edge, 0 to 239 (y runs west to east).

    Returns:
        The position as (north, east) in metres from the maze centre.
    """
    return view_to_world(2.0 * y, 479 - 2.0 * x)


# ---------------------------------------------------------------- regions and reachability


def region_at(north: float, east: float) -> int:
    """Return the stretch of track that a point lies in.

    Args:
        north: Distance north of the maze centre, in metres.
        east: Distance east of the maze centre, in metres.

    Returns:
        The region number (numbered like the zone that covers most of it, 1 to 21), or 0 if
        the point is off the track.
    """
    an, ae = abs(north), abs(east)
    column = int((east / EXTENT + 0.5) * TRACK.shape[1])
    row = int((0.5 - north / EXTENT) * TRACK.shape[0])
    if not (0 <= row < TRACK.shape[0] and 0 <= column < TRACK.shape[1]) or not TRACK[row, column]:
        return 0
    return _region(north, east, an, ae)


def _region(north: float, east: float, an: float, ae: float) -> int:
    if an < _A and ae < _A:
        return 11
    if ae < _A:
        if an <= _B:
            return 12 if north > 0 else 10
        return 13 if north > 0 else 9
    if an < _A:
        if ae <= _B:
            return 15 if east > 0 else 7
        return 19 if east > 0 else 3
    # the diagonal spur that holds the well
    if an > _SPUR_EDGE_M and ae > _SPUR_EDGE_M and an + ae > _SPUR_SUM_M:
        return {(True, False): 5, (True, True): 21, (False, False): 1, (False, True): 17}[
            (north > 0, east > 0)
        ]
    if an >= ae:  # north or south ring
        if north > 0:
            return 8 if east < 0 else 16
        return 6 if east < 0 else 14
    if east < 0:
        return 4 if north > 0 else 2
    return 20 if north > 0 else 18


def reachable(region: int, doors_up: Sequence[int]) -> set[int]:
    """Return the regions a rat can walk to with the doors as given.

    Args:
        region: The region the rat is in, 1 to 21.
        doors_up: The 16 doors in rig order B1..B16: 1 raised, 0 lowered.

    Returns:
        The numbers of the regions that can be reached, `region` included.
    """
    closed = {pair for pair, up in zip(_DOOR_PAIRS, doors_up, strict=False) if up}
    found, todo = {region}, [region]
    while todo:
        here = todo.pop()
        for edge in _EDGES + _DOOR_PAIRS:
            if here in edge and edge not in closed:
                (other,) = edge - {here}
                if other not in found:
                    found.add(other)
                    todo.append(other)
    return found


def _load_track() -> np.ndarray:
    image = cv2.imread(os.path.join(ASSETS, PLAN['plan_image']), cv2.IMREAD_GRAYSCALE)
    return image > _TRACK_GREY


TRACK = _load_track()  # True where the plan is running surface (row 0 north, column 0 west)


def region_map() -> np.ndarray:
    """Return the region number of every pixel of the plan.

    Returns:
        A uint8 array the size of `TRACK` (row 0 north, column 0 west) that holds the region
        number of each pixel, 0 off the track.
    """
    size = TRACK.shape[0]
    rows, columns = np.mgrid[0:size, 0:size]
    north = (0.5 - (rows + 0.5) / size) * EXTENT
    east = ((columns + 0.5) / size - 0.5) * EXTENT
    an, ae = np.abs(north), np.abs(east)
    regions = np.zeros((size, size), np.uint8)
    middle_ns, middle_ew = ae < _A, an < _A
    regions[middle_ns & middle_ew] = 11
    regions[middle_ns & (north >= _A) & (north <= _B)] = 12
    regions[middle_ns & (north <= -_A) & (north >= -_B)] = 10
    regions[middle_ew & (east >= _A) & (east <= _B)] = 15
    regions[middle_ew & (east <= -_A) & (east >= -_B)] = 7
    regions[middle_ns & (north > _B)] = 13
    regions[middle_ns & (north < -_B)] = 9
    regions[middle_ew & (east > _B)] = 19
    regions[middle_ew & (east < -_B)] = 3
    rest = regions == 0
    ns_ring, ew_ring = rest & (an >= ae), rest & (ae > an)
    regions[ns_ring & (north > 0) & (east < 0)] = 8
    regions[ns_ring & (north > 0) & (east > 0)] = 16
    regions[ns_ring & (north < 0) & (east < 0)] = 6
    regions[ns_ring & (north < 0) & (east > 0)] = 14
    regions[ew_ring & (east < 0) & (north > 0)] = 4
    regions[ew_ring & (east < 0) & (north < 0)] = 2
    regions[ew_ring & (east > 0) & (north > 0)] = 20
    regions[ew_ring & (east > 0) & (north < 0)] = 18
    spur = (an > _SPUR_EDGE_M) & (ae > _SPUR_EDGE_M) & (an + ae > _SPUR_SUM_M)
    regions[spur & (north > 0) & (east < 0)] = 5
    regions[spur & (north > 0) & (east > 0)] = 21
    regions[spur & (north < 0) & (east < 0)] = 1
    regions[spur & (north < 0) & (east > 0)] = 17
    regions[~TRACK] = 0
    return regions


# ---------------------------------------------------------------- simulated hardware state


class RigState:
    """What the simulated hardware is doing now.

    The state is set by the stand-in devices (sim/devices.py): which doors are raised, what the
    cue displays were last sent and the rewards delivered.

    Attributes:
        doors_up: The 16 doors in rig order B1..B16: 1 raised, 0 lowered.
        display: The last command sent to the cue displays, as a string ('1' is blank).
        rewards: Count of rewards per pump, in rig order NE, SE, SW, NW.
        last_reward: The last reward as (pump index, record time in session seconds), or None
            before the first one.
        version: A count that goes up with every change, so drawings know when to refresh.
    """

    # StimulusDisplay commands (MazeControl_ZMQ.py): which monitor shows the cue, if any
    CUE_MONITOR = {'2': 'N', '3': 'E', '4': 'S', '5': 'W'}

    def __init__(self) -> None:
        self.doors_up = [0] * 16
        self.display = '1'  # blank
        self.rewards = [0, 0, 0, 0]  # count per pump, rig order NE, SE, SW, NW
        self.last_reward: tuple[int, float] | None = None  # (pump index, record time)
        self.version = 0  # goes up with every change, so drawings know when to refresh

    def actuator(self, index: int, command: int) -> None:
        """Record a command sent to a door actuator.

        Args:
            index: The door's position in rig order, 0 for B1 to 15 for B16.
            command: 1 raises the door and 2 lowers it. Any other command changes nothing.
        """
        if command in (1, 2):  # 1 raises the door, 2 lowers it
            self.doors_up[index] = 1 if command == 1 else 0
            self.version += 1

    def display_sent(self, value: object) -> None:
        """Record a command sent to the cue displays.

        Args:
            value: The StimulusDisplay command. It is kept as a string.
        """
        self.display = str(value)
        self.version += 1

    def reward(self, index: int, when: float) -> None:
        """Record a reward delivered by a pump.

        Args:
            index: The pump's position in rig order: 0 NE, 1 SE, 2 SW, 3 NW.
            when: The record time of the reward, in session seconds (sim.record.now).
        """
        self.rewards[index] += 1
        self.last_reward = (index, when)
        self.version += 1

    def cue_monitor(self) -> str | None:
        """Return which monitor shows the cue.

        Returns:
            'N', 'E', 'S' or 'W', or None when the last display command shows no cue.
        """
        return self.CUE_MONITOR.get(self.display)


rig = RigState()
