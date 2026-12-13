"""Checks of the simulated maze that need no window.

Run `python -m sim.maze_check [folder]` from the Ubuntu folder with MAZE_CONTROL_SIM=1. With a
folder given, example pictures are saved there.
"""

import ast
import hashlib
import json
import operator
import os
import sys

import cv2

from sim import draw, maze, pi_zones
from sim.tracker import Subject


def _check_assets() -> None:
    # the vendored files are the ones the manifest names
    with open(os.path.join(maze.ASSETS, 'MANIFEST.sha256')) as f:
        for line in f:
            digest, name = line.split()
            with open(os.path.join(maze.ASSETS, name), 'rb') as asset:
                assert hashlib.sha256(asset.read()).hexdigest() == digest, (
                    f'{name} does not match the manifest'
                )


_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.LtE: operator.le,
    ast.GtE: operator.ge,
    ast.Lt: operator.lt,
    ast.Gt: operator.gt,
}


def _holds(constraint: str, x: int, y: int) -> bool:
    """Say whether a zone's constraint from the registry holds at a tracking position.

    A constraint is one comparison of sums and differences of x, y and whole numbers, for
    example 'x - 192 >= 239 - y'. Anything else raises ValueError; no code is run.

    Args:
        constraint: The text from the registry.
        x: Tracking x in pixels.
        y: Tracking y in pixels.

    Returns:
        Whether the comparison is true.
    """

    def value(node: ast.expr) -> int:
        if isinstance(node, ast.Name) and node.id in ('x', 'y'):
            return x if node.id == 'x' else y
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
            return int(_OPERATORS[type(node.op)](value(node.left), value(node.right)))
        raise ValueError(f'not a zone constraint: {constraint}')

    node = ast.parse(constraint, mode='eval').body
    if not (isinstance(node, ast.Compare) and len(node.ops) == 1):
        raise ValueError(f'not a zone constraint: {constraint}')
    compare = _OPERATORS.get(type(node.ops[0]))
    if compare is None or isinstance(node.ops[0], (ast.Add, ast.Sub)):
        raise ValueError(f'not a zone constraint: {constraint}')
    return bool(compare(value(node.left), value(node.comparators[0])))


def _check_zone_rule() -> None:
    # the zone rule copied from the Pi agrees with the zone registry at every tracking position
    with open(os.path.join(maze.ASSETS, 'zones.json')) as f:
        zones = json.load(f)['zones']

    def registry_zone(x: int, y: int) -> int:
        for zone in zones:
            if zone['x'][0] <= x <= zone['x'][1] and zone['y'][0] <= y <= zone['y'][1]:
                if zone['constraint'] is None or _holds(zone['constraint'], x, y):
                    return zone['id']
        return 0

    assert all(
        pi_zones.zone_at(x, y) == registry_zone(x, y) for x in range(240) for y in range(240)
    )


def _check_region_centres(subject: Subject) -> None:
    # a rat put in the middle of each stretch of track is on the track, and the camera and the
    # Pi's rule report the zone of the same number
    for zone, (north, east) in sorted(maze.REGION_CENTRE.items()):
        assert maze.region_at(north, east) == zone, (
            f'centre of region {zone} is in region {maze.region_at(north, east)}'
        )
        subject.move_to(zone)
        assert subject.zone == zone, (
            f'region {zone} centre is tracked at ({subject.x}, {subject.y}) = zone {subject.zone}'
        )
        back = maze.tracking_to_world(subject.x, subject.y)
        assert abs(back[0] - north) < 0.01 and abs(back[1] - east) < 0.01


def _check_doors(trial_north: list[int]) -> None:
    # doors: a trial from the north arm shuts off the south arm and its junction
    assert maze.reachable(12, trial_north) == set(range(1, 22)) - {9, 10}
    assert maze.reachable(12, [0] * 16) == set(range(1, 22))
    assert maze.reachable(12, [1] * 16) == {12}


def _check_walks() -> None:
    # the walking rat, sent from every stretch of track to every other with all doors down,
    # arrives and never leaves the centre lines of the track (it turns at the middle of an
    # intersection)
    import itertools
    import math

    from sim.rat import _leg, _off_centre_line, route

    for start, target in itertools.permutations(sorted(maze.REGION_CENTRE), 2):
        here, region = maze.REGION_CENTRE[start], start
        for _ in range(4000):
            path = route(region, target, [0] * 16)
            points: list[tuple[float, float]] = []
            for step in path[1:] if len(path) > 1 else path:
                points += _leg(points[-1] if points else here, maze.REGION_CENTRE[step])
            left = 0.02
            for point in points:
                distance = math.dist(here, point)
                if distance > left:
                    here = (
                        here[0] + (point[0] - here[0]) * left / distance,
                        here[1] + (point[1] - here[1]) * left / distance,
                    )
                    break
                here, left = point, left - distance
            region = maze.region_at(*here)
            on_spur = abs(here[0]) > maze.RING and abs(here[1]) > maze.RING
            off = abs(abs(here[0]) - abs(here[1])) / 2**0.5 if on_spur else _off_centre_line(here)
            assert region and off < 1e-6, (
                f'walking {start} to {target} the rat left the centre line at {here}'
            )
            if math.dist(here, maze.REGION_CENTRE[target]) < 1e-9:
                break
        else:
            raise AssertionError(f'the rat never arrived walking {start} to {target}')


def _check_pictures(subject: Subject, trial_north: list[int]) -> None:
    subject.place(0.5, 0.0, heading=180)
    frame = draw.camera_frame(subject, trial_north)
    plan = draw.plan_picture(subject, trial_north)
    assert frame.shape == (480, 480, 3) and plan.shape == (draw.SIZE, draw.SIZE, 3)
    if len(sys.argv) > 1:
        cv2.imwrite(
            os.path.join(sys.argv[1], 'camera_frame.png'),
            cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE),
        )
        cv2.imwrite(os.path.join(sys.argv[1], 'plan_picture.png'), plan)


def main() -> None:
    """Run every check of the simulated maze and print one line when all pass.

    The checks, in order: the vendored asset files match their manifest. The zone rule copied
    from the Pi agrees with the zone registry at every tracking position. The middle of each
    region is on the track and is tracked in the zone of the same number. Raised doors shut
    off the regions they should. The walking rat gets from every region to every other on the
    centre lines of the track. The two pictures have the expected sizes. A failed check raises
    AssertionError. With a folder as the first command line argument, the camera frame (turned
    so that north is up) and the plan picture are saved there as PNG files.
    """
    _check_assets()
    _check_zone_rule()
    subject = Subject()
    _check_region_centres(subject)
    trial_north = [0, 0, 0, 1, 0, 1, 0, 0, 0, 1, 0, 1, 0, 0, 0, 1]
    _check_doors(trial_north)
    _check_walks()
    _check_pictures(subject, trial_north)
    print('maze checks passed')


if __name__ == '__main__':
    main()
