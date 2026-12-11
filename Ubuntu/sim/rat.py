"""The walking rat: moves the virtual subject along the track the way a trained rat runs a session.

It is an oracle. It reads the action vector the session is on and goes where that vector needs
it, by the shortest way the doors allow, at a steady speed. It never passes a raised door: when
its target is shut off it walks to the reachable stretch of track nearest the target and waits
(which is how a rat returning to a far start arm meets the doors the program raises behind it).

What it does for each kind of vector (action vector column 0, trigger zone in column 1):

- 2, pretrial: go to the trigger zone, the inner half of the start arm.
- 3, trial start: go to the trigger zone, the junction at the arm's outer end, stay 0.4 s, then
  come back into the arm.
- 4, trial: go to the goal well. On a trial chosen for mistakes it first visits one or two wrong
  wells, so the program's error count, turns and wells visited can be checked against what the
  rat did (`ledger`).
- 5, Exposure reward: go to the nearest well other than the one last rewarded.
- trigger zone 0 (presession, ITI): go where the next vector with a trigger zone will want it.

The rat steps once per tracker frame (sim/pi.py, SubjectSource), so it keeps session time.
"""

import math
import random

from sim import maze
from sim.tracker import subject

ARM_OF_JUNCTION = {13: 12, 19: 15, 9: 10, 3: 7}
WELL_ZONES = (1, 5, 17, 21)
ARM_DIRECTION = {
    12: (1, 0),
    15: (0, 1),
    10: (-1, 0),
    7: (0, -1),
}  # (north, east) out from the centre
JUNCTION_OF_ARM = {arm: junction for junction, arm in ARM_OF_JUNCTION.items()}

_NEIGHBOURS = {}
for _edge in maze._EDGES + maze._DOOR_PAIRS:
    _a, _b = tuple(_edge)
    _NEIGHBOURS.setdefault(_a, set()).add(_b)
    _NEIGHBOURS.setdefault(_b, set()).add(_a)


def _hops(start, closed=()):
    """Number of region-to-region steps from `start` to every region it can reach."""
    distance, todo = {start: 0}, [start]
    while todo:
        here = todo.pop(0)
        for other in sorted(_NEIGHBOURS[here]):
            if other not in distance and frozenset((here, other)) not in closed:
                distance[other] = distance[here] + 1
                todo.append(other)
    return distance


def _closed(doors_up):
    return {pair for pair, up in zip(maze._DOOR_PAIRS, doors_up) if up}


def route(start, target, doors_up):
    """Regions to walk through from `start` toward `target`, `start` first. If the doors shut the
    target off, the route ends at the reachable region with the fewest steps left to the target.
    """
    closed = _closed(doors_up)
    reach = _hops(start, closed)
    if target not in reach:
        open_maze = _hops(target)
        target = min(reach, key=lambda region: (open_maze[region], reach[region], region))
    back = _hops(target, closed)
    path = [start]
    while path[-1] != target:
        path.append(
            min(
                (
                    region
                    for region in _NEIGHBOURS[path[-1]]
                    if frozenset((path[-1], region)) not in closed and region in back
                ),
                key=lambda region: (back[region], region),
            )
        )
    return path


def _corner_of(point):
    return (math.copysign(maze.RING, point[0]), math.copysign(maze.RING, point[1]))


def _off_centre_line(point):
    """Distance from a point to the nearest centre line of the cross or the ring."""
    north, east = abs(point[0]), abs(point[1])
    return min(north, east, abs(north - maze.RING), abs(east - maze.RING))


def _leg(a, b):
    """Points to walk through from a to b (both on the track's centre lines, in one region or
    in neighbouring ones), b last: straight where they line up, otherwise round the ring corner.
    """
    if abs(a[0] - b[0]) < 1e-6 or abs(a[1] - b[1]) < 1e-6:
        return [b]
    a_on_spur = abs(a[0]) > maze.RING + 1e-6 and abs(a[1]) > maze.RING + 1e-6
    b_on_spur = abs(b[0]) > maze.RING + 1e-6 and abs(b[1]) > maze.RING + 1e-6
    if a_on_spur and b_on_spur:
        return [b]
    if a_on_spur:
        return [_corner_of(a), b]
    if b_on_spur:
        return [_corner_of(b), b]
    # a turn: walk to where the two centre lines cross (of the two candidate points, the one
    # that is on a centre line), so the rat turns at the middle of the intersection and never
    # cuts the corner
    return [min(((a[0], b[1]), (b[0], a[1])), key=_off_centre_line), b]


def _turn(travel, new):
    """'R' or 'L' for a change of direction between two (north, east) directions, '' if none."""
    cross = travel[0] * new[1] - travel[1] * new[0]
    return 'R' if cross > 1e-9 else 'L' if cross < -1e-9 else ''


class Rat:
    def __init__(self):
        self.window = None
        self.active = False
        self.speed = 0.6  # metres per second
        self.wrong_well_stay = 0.6  # seconds spent at a wrong well
        self.junction_stay = 0.4  # seconds at the junction before a trial start
        self.error_rate = 0.0  # share of trials with a wrong-well visit
        self.mistakes = {}  # trial number -> wrong well zones to visit first; overrides error_rate
        self.random = random.Random(0)
        self.ledger = []  # one entry per trial: what the rat did
        self.crossings = []  # raised doors walked through (should stay empty)
        self.place_at_start = False  # put the rat on the maze by itself when a session starts
        self._index = None
        self._region = 0

    def start(self, window, error_rate=0.0, mistakes=None, seed=0, speed=0.6, place_at_start=False):
        self.__init__()
        self.window, self.active, self.place_at_start = window, True, place_at_start
        self.error_rate, self.mistakes, self.speed = error_rate, dict(mistakes or {}), speed
        self.random = random.Random(seed)

    # ------------------------------------------------------------------ what the session wants
    def _vector(self):
        """(index, vectors) of the session's current action vector, or None when no session runs."""
        try:
            window = self.window
            if window.state_session[0] != 1:
                return None
            worker = window.worker_trsc
            if not worker.thread_open_session or worker.time_start is None:
                return None
            if worker.action_idx >= len(worker.action_vector_list):
                return None
            return worker.action_idx, worker.action_vector_list, worker
        except (AttributeError, RuntimeError):
            return None

    def _new_vector(self, index, vectors, worker):
        self._index, self._stay, self._phase = index, 0.0, 0
        kind, trigger = int(vectors[index][0]), int(vectors[index][1])
        if kind == 4:
            trial = len(self.ledger) + 1
            start_arm = int(vectors[index - 2][1])
            if trial in self.mistakes:
                wrong = list(self.mistakes[trial])
            elif self.random.random() < self.error_rate:
                others = [
                    zone
                    for zone in WELL_ZONES
                    if zone != trigger and zone in maze.reachable(self._region, maze.rig.doors_up)
                ]
                self.random.shuffle(others)
                wrong = others[: 2 if self.random.random() < 0.25 else 1]
            else:
                wrong = []
            self._queue = wrong + [trigger]
            self._trial = {
                'trial': trial,
                'action_idx': index,
                'start_arm': start_arm,
                'goal': trigger,
                'wrong': list(wrong),
                'visited': [],
                'regions': [self._region],
            }
            self.ledger.append(self._trial)
        elif kind == 5:
            last = worker.reward_zone
            last = None if last is None else int(last)
            closed = _closed(maze.rig.doors_up)
            reach = _hops(self._region, closed)
            wells = [zone for zone in WELL_ZONES if zone != last and zone in reach]
            self._queue = [min(wells, key=lambda zone: (reach[zone], zone))] if wells else []

    def _target(self, index, vectors):
        kind, trigger = int(vectors[index][0]), int(vectors[index][1])
        if kind in (4, 5):
            return self._queue[0] if self._queue else None
        if kind == 3 and trigger in ARM_OF_JUNCTION:
            return trigger if self._phase == 0 else ARM_OF_JUNCTION[trigger]
        if trigger != 0:
            return trigger
        for later in vectors[index + 1 :]:  # nothing to wait for now: get ready for what comes next
            if int(later[1]) != 0:
                return int(later[1]) if int(later[0]) in (2, 3) else None
        return None

    def _arrived(self, index, vectors, dt):
        """Called each step the rat stands at its target."""
        kind = int(vectors[index][0])
        self._stay += dt
        if kind == 3 and self._phase == 0 and self._stay >= self.junction_stay:
            self._phase, self._stay = 1, 0.0
        elif kind == 4 and len(self._queue) > 1 and self._stay >= self.wrong_well_stay:
            self._queue.pop(0)
            self._stay = 0.0

    # ------------------------------------------------------------------ walking
    def step(self, dt):
        if not self.active:
            return
        if not subject.present:
            # a watched run: when the session starts, the rat is put where the first vector with a
            # trigger zone wants it, as the experimenter places a rat in its start arm
            current = self._vector() if self.place_at_start else None
            if current is None:
                return
            first = next((int(v[1]) for v in current[1] if int(v[1]) != 0), 11)
            subject.move_to(first if first not in WELL_ZONES else 11)
        region = maze.region_at(subject.north, subject.east)
        if region:
            if (
                region != self._region
                and self._index is not None
                and self.ledger
                and self._index == self.ledger[-1]['action_idx']
            ):
                self.ledger[-1]['regions'].append(region)
            self._region = region
        current = self._vector()
        if current is None:
            return
        index, vectors, worker = current
        if index != self._index:
            self._new_vector(index, vectors, worker)
        target = self._target(index, vectors)
        if target is None:
            return
        if (
            int(vectors[index][0]) == 4
            and self._region in WELL_ZONES
            and (not self._trial['visited'] or self._trial['visited'][-1] != self._region)
        ):
            if math.dist((subject.north, subject.east), maze.REGION_CENTRE[self._region]) < 1e-6:
                self._trial['visited'].append(self._region)
        path = route(self._region, target, maze.rig.doors_up)
        here = (subject.north, subject.east)
        points = []
        for region in path[1:] if len(path) > 1 else path:
            points += _leg(points[-1] if points else here, maze.REGION_CENTRE[region])
        left = self.speed * dt
        for point in points:
            distance = math.dist(here, point)
            if distance > left:
                here = (
                    here[0] + (point[0] - here[0]) * left / distance,
                    here[1] + (point[1] - here[1]) * left / distance,
                )
                left = 0.0
                break
            here, left = point, left - distance
        moved = math.dist(here, (subject.north, subject.east)) > 1e-9
        if moved:
            self._check_doors((subject.north, subject.east), here)
            subject.place(*here)
        if path[-1] == target and math.dist(here, maze.REGION_CENTRE[target]) < 1e-6:
            self._arrived(index, vectors, dt)
        else:
            self._stay = 0.0

    def _check_doors(self, a, b):
        """Record any raised door whose bar lies on the step from a to b."""
        for number, (door, up) in enumerate(zip(maze.DOORS, maze.rig.doors_up)):
            if not up:
                continue
            d = (door['north_m'], door['east_m'])
            length = math.dist(a, b)
            along = ((d[0] - a[0]) * (b[0] - a[0]) + (d[1] - a[1]) * (b[1] - a[1])) / length
            if 0 < along < length:
                off = abs((d[0] - a[0]) * (b[1] - a[1]) - (d[1] - a[1]) * (b[0] - a[0])) / length
                if off < 0.03:
                    self.crossings.append({'door': door['id'], 'at': [round(v, 3) for v in b]})

    # ------------------------------------------------------------------ what the program should have scored
    @staticmethod
    def expected_turns(entry):
        """The first and second turn of a trial from the regions the rat walked through, by
        geometry: the turn out of the start arm at the centre, then the turn at the next junction.
        """
        regions = entry['regions']
        start = entry['start_arm']
        first = second = ''
        arm = next((r for r in regions if r in ARM_DIRECTION and r != start), None)
        if arm is not None and start in ARM_DIRECTION:
            into_centre = tuple(-v for v in ARM_DIRECTION[start])
            first = _turn(into_centre, ARM_DIRECTION[arm])
            after = regions[regions.index(arm) + 1 :]
            ring = next(
                (
                    r
                    for r in after
                    if r not in ARM_DIRECTION
                    and r not in ARM_OF_JUNCTION
                    and r != 11
                    and r not in WELL_ZONES
                ),
                None,
            )
            if ring is not None:
                junction = maze.REGION_CENTRE[JUNCTION_OF_ARM[arm]]
                centre = maze.REGION_CENTRE[ring]
                second = _turn(
                    ARM_DIRECTION[arm], (centre[0] - junction[0], centre[1] - junction[1])
                )
        return [first, second]


rat = Rat()
