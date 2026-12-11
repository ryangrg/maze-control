"""The walking rat: moves the virtual subject along the track the way a trained rat runs a session.

It is an oracle. It reads the action vector the session is on and goes where that vector needs
it, by the shortest way the doors allow, at a steady speed. It never passes a raised door: when
its target is shut off it walks to the reachable stretch of track nearest the target and waits
(which is how a rat returning to a far start arm meets the doors the program raises behind it).

What it does for each kind of vector (action vector column 0, trigger zone in column 1, both
named with the kinds in sim/vectors.py):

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
from collections.abc import Collection, Mapping, Sequence
from typing import Any

from sim import maze, vectors
from sim.tracker import subject

ARM_OF_JUNCTION = {13: 12, 19: 15, 9: 10, 3: 7}
WELL_ZONES = (1, 5, 17, 21)
# (north, east) out from the centre
ARM_DIRECTION = {
    12: (1, 0),
    15: (0, 1),
    10: (-1, 0),
    7: (0, -1),
}
JUNCTION_OF_ARM = {arm: junction for junction, arm in ARM_OF_JUNCTION.items()}

_CENTRE = 11  # the region where the four arms meet
_SAME_PLACE = 1e-6  # metres: two positions or coordinates closer than this count as the same
_MOVED = 1e-9  # metres: a step shorter than this does not count as a move
# Two directions whose cross product is within this of zero count as parallel (no turn). The
# directions are unit vectors or differences of positions in metres.
_NO_TURN = 1e-9
_TWO_WRONG_WELLS_SHARE = 0.25  # share of the trials with a mistake that have two wrong wells
# metres: a step that passes a raised door's position closer than this went through the door
_DOOR_REACH = 0.03

_Point = tuple[float, float]  # (north, east) in metres from the maze centre
# The session's action vectors as the control program holds them (layout in sim/vectors.py)
_Vectors = Sequence[Sequence[float]]

_NEIGHBOURS: dict[int, set[int]] = {}
for _edge in maze._EDGES + maze._DOOR_PAIRS:
    _a, _b = tuple(_edge)
    _NEIGHBOURS.setdefault(_a, set()).add(_b)
    _NEIGHBOURS.setdefault(_b, set()).add(_a)


def _hops(start: int, closed: Collection[frozenset[int]] = ()) -> dict[int, int]:
    """Number of region-to-region steps from `start` to every region it can reach."""
    distance, todo = {start: 0}, [start]
    while todo:
        here = todo.pop(0)
        for other in sorted(_NEIGHBOURS[here]):
            if other not in distance and frozenset((here, other)) not in closed:
                distance[other] = distance[here] + 1
                todo.append(other)
    return distance


def _closed(doors_up: Sequence[int]) -> set[frozenset[int]]:
    return {pair for pair, up in zip(maze._DOOR_PAIRS, doors_up, strict=False) if up}


def route(start: int, target: int, doors_up: Sequence[int]) -> list[int]:
    """List the regions to walk through from `start` toward `target`.

    The route is the one with the fewest region-to-region steps that passes no raised door. If
    the doors shut the target off, the route ends at the reachable region with the fewest steps
    left to the target.

    Args:
        start: The region the rat is in.
        target: The region to go to.
        doors_up: The 16 doors in rig order B1..B16, 1 for raised and 0 for lowered.

    Returns:
        The regions in walking order, `start` first.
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


def _corner_of(point: _Point) -> _Point:
    return (math.copysign(maze.RING, point[0]), math.copysign(maze.RING, point[1]))


def _off_centre_line(point: _Point) -> float:
    """Distance from a point to the nearest centre line of the cross or the ring."""
    north, east = abs(point[0]), abs(point[1])
    return min(north, east, abs(north - maze.RING), abs(east - maze.RING))


def _leg(a: _Point, b: _Point) -> list[_Point]:
    """Points to walk through from a to b, b last.

    Both points are on the track's centre lines, in one region or in neighbouring ones. The way
    is straight where they line up, otherwise round the ring corner.
    """
    if abs(a[0] - b[0]) < _SAME_PLACE or abs(a[1] - b[1]) < _SAME_PLACE:
        return [b]
    a_on_spur = abs(a[0]) > maze.RING + _SAME_PLACE and abs(a[1]) > maze.RING + _SAME_PLACE
    b_on_spur = abs(b[0]) > maze.RING + _SAME_PLACE and abs(b[1]) > maze.RING + _SAME_PLACE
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


def _turn(travel: Sequence[float], new: Sequence[float]) -> str:
    """'R' or 'L' for a change of direction between two (north, east) directions, '' if none."""
    cross = travel[0] * new[1] - travel[1] * new[0]
    return 'R' if cross > _NO_TURN else 'L' if cross < -_NO_TURN else ''


class Rat:
    """The walking rat: one object that runs every session started while it is active.

    `start` switches it on for a control program's main window. After that `step` is called
    once per tracker frame and moves the virtual subject (sim.tracker.subject). All times are
    session time.

    Attributes:
        window: The control program's main window, None until `start`.
        active: False until `start`. An inactive rat does nothing in `step`.
        speed: Walking speed, in metres per second.
        wrong_well_stay: Seconds spent at a wrong well.
        junction_stay: Seconds at the junction before a trial start.
        error_rate: Share of trials with a wrong-well visit, from 0 to 1.
        mistakes: Trial number -> wrong well zones to visit first. A trial listed here does
            not use error_rate.
        random: The seeded generator that picks the trials with mistakes and their wrong wells.
        ledger: One entry per trial, what the rat did: 'trial' (number from 1), 'action_idx'
            (index of the trial's action vector), 'start_arm' and 'goal' (zones), 'wrong' (the
            wrong wells planned), 'visited' (the wells reached, in order) and 'regions' (the
            regions walked through, in order).
        crossings: Raised doors walked through (should stay empty). Each entry has the door's
            'id' and 'at', the position after the step as [north, east] in metres rounded to
            millimetres.
        place_at_start: Put the rat on the maze by itself when a session starts.
    """

    def __init__(self) -> None:
        self.window: Any = None  # the program's main window (its module is chosen at run time)
        self.active = False
        self.speed = 0.6  # metres per second
        self.wrong_well_stay = 0.6  # seconds spent at a wrong well
        self.junction_stay = 0.4  # seconds at the junction before a trial start
        self.error_rate = 0.0  # share of trials with a wrong-well visit
        # trial number -> wrong well zones to visit first; overrides error_rate
        self.mistakes: dict[int, Sequence[int]] = {}
        self.random = random.Random(0)
        self.ledger: list[dict[str, Any]] = []  # one entry per trial: what the rat did
        # raised doors walked through (should stay empty)
        self.crossings: list[dict[str, Any]] = []
        self.place_at_start = False  # put the rat on the maze by itself when a session starts
        self._index: int | None = None
        self._region = 0

    def start(
        self,
        window: Any,
        error_rate: float = 0.0,
        mistakes: Mapping[int, Sequence[int]] | None = None,
        seed: int = 0,
        speed: float = 0.6,
        place_at_start: bool = False,
    ) -> None:
        """Switch the rat on for a control program, with a fresh ledger and generator.

        Everything the rat remembered from earlier sessions is cleared.

        Args:
            window: The control program's main window. It is typed as Any because the program
                module is chosen at run time.
            error_rate: Share of trials with a wrong-well visit, from 0 to 1.
            mistakes: Trial number (from 1) -> the wrong well zones to visit first on that
                trial. A trial listed here does not use error_rate.
            seed: Seed of the generator that picks the trials with mistakes and their wells.
            speed: Walking speed, in metres per second.
            place_at_start: Put the rat on the maze by itself when a session starts, as the
                experimenter places a rat in its start arm.
        """
        self.__init__()  # type: ignore[misc]  # resets every attribute, and Rat has no subclass
        self.window, self.active, self.place_at_start = window, True, place_at_start
        self.error_rate, self.mistakes, self.speed = error_rate, dict(mistakes or {}), speed
        self.random = random.Random(seed)

    # ------------------------------------------------------------------ what the session wants
    def _vector(self) -> tuple[int, _Vectors, Any] | None:
        """(index, vectors, session control worker) of the session's current action vector.

        None when no session runs.
        """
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

    def _new_vector(self, index: int, session_vectors: _Vectors, worker: Any) -> None:
        self._index, self._stay, self._phase = index, 0.0, 0
        kind = int(session_vectors[index][vectors.TYPE])
        trigger = int(session_vectors[index][vectors.TRIGGER_ZONE])
        if kind == vectors.TRIAL:
            trial = len(self.ledger) + 1
            # two vectors back is the trial's pretrial, whose trigger zone is the start arm
            start_arm = int(session_vectors[index - 2][vectors.TRIGGER_ZONE])
            if trial in self.mistakes:
                wrong = list(self.mistakes[trial])
            elif self.random.random() < self.error_rate:
                others = [
                    zone
                    for zone in WELL_ZONES
                    if zone != trigger and zone in maze.reachable(self._region, maze.rig.doors_up)
                ]
                self.random.shuffle(others)
                wrong = others[: 2 if self.random.random() < _TWO_WRONG_WELLS_SHARE else 1]
            else:
                wrong = []
            self._queue = wrong + [trigger]
            self._trial: dict[str, Any] = {
                'trial': trial,
                'action_idx': index,
                'start_arm': start_arm,
                'goal': trigger,
                'wrong': list(wrong),
                'visited': [],
                'regions': [self._region],
            }
            self.ledger.append(self._trial)
        elif kind == vectors.EXPOSURE_REWARD:
            last = worker.reward_zone
            last = None if last is None else int(last)
            closed = _closed(maze.rig.doors_up)
            reach = _hops(self._region, closed)
            wells = [zone for zone in WELL_ZONES if zone != last and zone in reach]
            self._queue = [min(wells, key=lambda zone: (reach[zone], zone))] if wells else []

    def _target(self, index: int, session_vectors: _Vectors) -> int | None:
        kind = int(session_vectors[index][vectors.TYPE])
        trigger = int(session_vectors[index][vectors.TRIGGER_ZONE])
        if kind in (vectors.TRIAL, vectors.EXPOSURE_REWARD):
            return self._queue[0] if self._queue else None
        if kind == vectors.TRIAL_START and trigger in ARM_OF_JUNCTION:
            return trigger if self._phase == 0 else ARM_OF_JUNCTION[trigger]
        if trigger != 0:
            return trigger
        # nothing to wait for now: get ready for what comes next
        for later in session_vectors[index + 1 :]:
            if int(later[vectors.TRIGGER_ZONE]) != 0:
                return (
                    int(later[vectors.TRIGGER_ZONE])
                    if int(later[vectors.TYPE]) in (vectors.PRETRIAL, vectors.TRIAL_START)
                    else None
                )
        return None

    def _arrived(self, index: int, session_vectors: _Vectors, dt: float) -> None:
        """Called each step the rat stands at its target."""
        kind = int(session_vectors[index][vectors.TYPE])
        self._stay += dt
        if kind == vectors.TRIAL_START and self._phase == 0 and self._stay >= self.junction_stay:
            self._phase, self._stay = 1, 0.0
        elif kind == vectors.TRIAL and len(self._queue) > 1 and self._stay >= self.wrong_well_stay:
            self._queue.pop(0)
            self._stay = 0.0

    # ------------------------------------------------------------------ walking
    def step(self, dt: float) -> None:
        """Move the rat by one tracker frame toward what the session's current vector needs.

        Does nothing while the rat is inactive, while no session runs, or while the rat is off
        the maze and `place_at_start` is off. Otherwise it notes the region the rat is in, works
        out the target for the current action vector, walks toward it by the shortest way the
        doors allow and counts the time it has stood at the target.

        Args:
            dt: The length of the step in seconds of session time (one frame interval). The
                rat walks at most speed * dt metres.
        """
        if not self.active:
            return
        if not subject.present:
            if not self._place_at_session_start():
                return
        self._note_region()
        current = self._vector()
        if current is None:
            return
        index, session_vectors, worker = current
        if index != self._index:
            self._new_vector(index, session_vectors, worker)
        target = self._target(index, session_vectors)
        if target is None:
            return
        self._note_well_visit(index, session_vectors)
        path = route(self._region, target, maze.rig.doors_up)
        here = self._walk(path, dt)
        moved = math.dist(here, (subject.north, subject.east)) > _MOVED
        if moved:
            self._check_doors((subject.north, subject.east), here)
            subject.place(*here)
        if path[-1] == target and math.dist(here, maze.REGION_CENTRE[target]) < _SAME_PLACE:
            self._arrived(index, session_vectors, dt)
        else:
            self._stay = 0.0

    def _place_at_session_start(self) -> bool:
        # a watched run: when the session starts, the rat is put where the first vector with a
        # trigger zone wants it, as the experimenter places a rat in its start arm. The result
        # says whether the rat is now on the maze.
        current = self._vector() if self.place_at_start else None
        if current is None:
            return False
        first = next(
            (int(v[vectors.TRIGGER_ZONE]) for v in current[1] if int(v[vectors.TRIGGER_ZONE]) != 0),
            _CENTRE,
        )
        subject.move_to(first if first not in WELL_ZONES else _CENTRE)
        return True

    def _note_region(self) -> None:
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

    def _note_well_visit(self, index: int, session_vectors: _Vectors) -> None:
        if (
            int(session_vectors[index][vectors.TYPE]) == vectors.TRIAL
            and self._region in WELL_ZONES
            and (not self._trial['visited'] or self._trial['visited'][-1] != self._region)
        ):
            if (
                math.dist((subject.north, subject.east), maze.REGION_CENTRE[self._region])
                < _SAME_PLACE
            ):
                self._trial['visited'].append(self._region)

    def _walk(self, path: list[int], dt: float) -> _Point:
        # where the rat is after walking speed * dt metres along the path's centre lines
        here = (subject.north, subject.east)
        points: list[_Point] = []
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
        return here

    def _check_doors(self, a: _Point, b: _Point) -> None:
        """Record any raised door whose bar lies on the step from a to b."""
        for door, up in zip(maze.DOORS, maze.rig.doors_up, strict=False):
            if not up:
                continue
            d = (door['north_m'], door['east_m'])
            length = math.dist(a, b)
            along = ((d[0] - a[0]) * (b[0] - a[0]) + (d[1] - a[1]) * (b[1] - a[1])) / length
            if 0 < along < length:
                off = abs((d[0] - a[0]) * (b[1] - a[1]) - (d[1] - a[1]) * (b[0] - a[0])) / length
                if off < _DOOR_REACH:
                    self.crossings.append({'door': door['id'], 'at': [round(v, 3) for v in b]})

    # -------------------------------------------------- what the program should have scored
    @staticmethod
    def expected_turns(entry: dict[str, Any]) -> list[str]:
        """Work out a trial's first and second turn from the regions the rat walked through.

        The turns are found by geometry: the turn out of the start arm at the centre, then the
        turn at the next junction.

        Args:
            entry: One trial's entry in `ledger`. Its 'regions' and 'start_arm' are read.

        Returns:
            [first, second], each 'R', 'L' or '' when the rat made no such turn.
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
                    and r != _CENTRE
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
