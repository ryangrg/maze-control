"""The simulated maze: its track, doors and wells in metres, the virtual tracker camera and the
state of the simulated hardware.

Positions are metres north and east of the maze centre. The track outline and the door and well
positions come from the MuJoCo twin of the rig (sim/assets/maze_plan.json says how). The camera
bends that plan the way the tracker's lens does, so the tracking coordinates the simulated
tracker reports, and the zones worked out from them with the Pi's own zone rule, look like the
rig's.

Two different divisions of the track are used and must not be confused:

- a *zone* is what the tracker reports: the Pi's boxes and triangles on the bent camera picture
  (`zone_at`). The control program acts on zones.
- a *region* is a stretch of track between doors, numbered like the zone that covers most of it
  (`region_at`). Regions decide which track a rat can reach with the doors as they are; they
  are only used for drawing and for moving the simulated rat.
"""

import json
import os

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

# Regions joined by track with no door between them come first, then the pairs a door separates
_DOOR_PAIRS = [frozenset(door['closes_zones']) for door in DOORS]
_EDGES = ([frozenset(edge) for edge in _ZONES['walkable_edges']]
          + [frozenset(pair) for pair in _ZONES['corner_pairs']['pairs']]
          + [frozenset(pair) for pair in ((2, 6), (4, 8), (14, 18), (16, 20))])  # ring halves meet at the corners

# A point in the middle of each region, for placing the simulated rat by zone number
REGION_CENTRE = {
    11: (0.0, 0.0), 12: (0.5, 0.0), 10: (-0.5, 0.0), 15: (0.0, 0.5), 7: (0.0, -0.5),
    13: (RING, 0.0), 9: (-RING, 0.0), 19: (0.0, RING), 3: (0.0, -RING),
    8: (RING, -0.55), 16: (RING, 0.55), 6: (-RING, -0.55), 14: (-RING, 0.55),
    4: (0.55, -RING), 2: (-0.55, -RING), 20: (0.55, RING), 18: (-0.55, RING),
    **{well['zone']: (well['north_m'], well['east_m']) for well in WELLS.values()},
}


def zone_at(x, y):
    """The Pi tracker's zone rule (MotionTrack_ZeroMQ_picam2_mwb.py, return_zone), unchanged.
    x and y are tracking units: x from the south edge, y from the west edge, 0 to 239."""
    if 0 <= x <= 47 and 0 <= y <= 47 and x <= (47 - y):
        return 1
    elif 43 <= x <= 97 and 0 <= y <= 35:
        return 2
    elif 98 <= x <= 138 and 0 <= y <= 35:
        return 3
    elif 139 <= x <= 194 and 0 <= y <= 35:
        return 4
    elif 193 <= x <= 239 and 0 <= y <= 47 and (x - 193) >= y:
        return 5
    elif 0 <= x <= 34 and 45 <= y <= 100:
        return 6
    elif 96 <= x <= 138 and 36 <= y <= 96:
        return 7
    elif 205 <= x <= 239 and 41 <= y <= 97:
        return 8
    elif 0 <= x <= 34 and 101 <= y <= 139:
        return 9
    elif 35 <= x <= 95 and 103 <= y <= 137:
        return 10
    elif 96 <= x <= 143 and 97 <= y <= 142:
        return 11
    elif 144 <= x <= 204 and 98 <= y <= 139:
        return 12
    elif 205 <= x <= 239 and 98 <= y <= 139:
        return 13
    elif 0 <= x <= 34 and 140 <= y <= 196:
        return 14
    elif 102 <= x <= 137 and 143 <= y <= 204:
        return 15
    elif 205 <= x <= 239 and 140 <= y <= 195:
        return 16
    elif 0 <= x <= 46 and 194 <= y <= 239 and x <= (y - 194):
        return 17
    elif 43 <= x <= 97 and 205 <= y <= 239:
        return 18
    elif 98 <= x <= 139 and 205 <= y <= 239:
        return 19
    elif 140 <= x <= 195 and 205 <= y <= 239:
        return 20
    elif 192 <= x <= 239 and 192 <= y <= 239 and (x - 192) >= (239 - y):
        return 21
    else:
        return 0


# ---------------------------------------------------------------- the virtual tracker camera

def world_to_view(north, east):
    """Metres -> pixel (column, row) in the 480 x 480 camera picture with north at the top."""
    f, lam = _CAM['f'], _CAM['lam1']
    ux, uy = east * _CAM['px_per_m'] / f, -north * _CAM['px_per_m'] / f
    ru = (ux * ux + uy * uy) ** 0.5
    if ru < 1e-9:
        k = 1.0
    else:  # invert r_u = r_d / (1 + lam r_d^2)
        k = (1 - max(1 - 4 * lam * ru * ru, 0.0) ** 0.5) / (2 * lam * ru) / ru
    return _CAM['cx'] + ux * k * f, _CAM['cy'] + uy * k * f


def view_to_world(column, row):
    """Camera picture pixel (north up) -> metres. Works on numbers or numpy arrays."""
    f, lam = _CAM['f'], _CAM['lam1']
    vx, vy = (column - _CAM['cx']) / f, (row - _CAM['cy']) / f
    k = 1.0 / (1.0 + lam * (vx * vx + vy * vy))
    return -(vy * k * f) / _CAM['px_per_m'], (vx * k * f) / _CAM['px_per_m']


def world_to_tracking(north, east):
    """Metres -> the tracker's integer (x, y), 240 units, as the Pi writes them into a frame."""
    column, row = world_to_view(north, east)
    x, y = (479 - row) / 2.0, column / 2.0
    return int(min(max(round(x), 0), 239)), int(min(max(round(y), 0), 239))


def tracking_to_world(x, y):
    return view_to_world(2.0 * y, 479 - 2.0 * x)


# ---------------------------------------------------------------- regions and reachability

def region_at(north, east):
    """The stretch of track (numbered like its zone) that a point lies in, 0 if off the track."""
    an, ae = abs(north), abs(east)
    column = int((east / EXTENT + 0.5) * TRACK.shape[1])
    row = int((0.5 - north / EXTENT) * TRACK.shape[0])
    if not (0 <= row < TRACK.shape[0] and 0 <= column < TRACK.shape[1]) or not TRACK[row, column]:
        return 0
    return _region(north, east, an, ae)


def _region(north, east, an, ae):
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
    if an > 0.95 and ae > 0.95 and an + ae > 2.12:  # the diagonal spur that holds the well
        return {(True, False): 5, (True, True): 21, (False, False): 1, (False, True): 17}[(north > 0, east > 0)]
    if an >= ae:  # north or south ring
        if north > 0:
            return 8 if east < 0 else 16
        return 6 if east < 0 else 14
    if east < 0:
        return 4 if north > 0 else 2
    return 20 if north > 0 else 18


def reachable(region, doors_up):
    """Regions a rat in `region` can walk to with the doors as given (16 values, 1 = raised)."""
    closed = {pair for pair, up in zip(_DOOR_PAIRS, doors_up) if up}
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


def _load_track():
    image = cv2.imread(os.path.join(ASSETS, PLAN['plan_image']), cv2.IMREAD_GRAYSCALE)
    return image > 127


TRACK = _load_track()  # True where the plan is running surface; row 0 north, column 0 west


def region_map():
    """Region number of every pixel of the plan (0 off the track)."""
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
    spur = (an > 0.95) & (ae > 0.95) & (an + ae > 2.12)
    regions[spur & (north > 0) & (east < 0)] = 5
    regions[spur & (north > 0) & (east > 0)] = 21
    regions[spur & (north < 0) & (east < 0)] = 1
    regions[spur & (north < 0) & (east > 0)] = 17
    regions[~TRACK] = 0
    return regions


# ---------------------------------------------------------------- simulated hardware state

class RigState:
    """What the simulated hardware is doing now, as set by the stand-in devices (sim/devices.py):
    which doors are raised, what the cue displays were last sent and the rewards delivered."""

    # StimulusDisplay commands (MazeControl_ZMQ.py): which monitor shows the cue, if any
    CUE_MONITOR = {'2': 'N', '3': 'E', '4': 'S', '5': 'W'}

    def __init__(self):
        self.doors_up = [0] * 16
        self.display = '1'  # blank
        self.rewards = [0, 0, 0, 0]  # count per pump, rig order NE, SE, SW, NW
        self.last_reward = None  # (pump index, record time)
        self.version = 0  # goes up with every change, so drawings know when to refresh

    def actuator(self, index, command):
        if command in (1, 2):  # 1 raises the door, 2 lowers it
            self.doors_up[index] = 1 if command == 1 else 0
            self.version += 1

    def display_sent(self, value):
        self.display = str(value)
        self.version += 1

    def reward(self, index, when):
        self.rewards[index] += 1
        self.last_reward = (index, when)
        self.version += 1

    def cue_monitor(self):
        return self.CUE_MONITOR.get(self.display)


rig = RigState()
