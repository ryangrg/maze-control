"""Checks of the simulated maze that need no window: run `python -m sim.maze_check [folder]`
from the Ubuntu folder with MAZE_CONTROL_SIM=1. With a folder given, example pictures are saved there."""

import hashlib
import json
import os
import sys

import cv2

from sim import draw, maze
from sim.tracker import Subject


def main():
    # the vendored files are the ones the manifest names
    with open(os.path.join(maze.ASSETS, 'MANIFEST.sha256')) as f:
        for line in f:
            digest, name = line.split()
            with open(os.path.join(maze.ASSETS, name), 'rb') as asset:
                assert hashlib.sha256(asset.read()).hexdigest() == digest, f'{name} does not match the manifest'

    # the zone rule copied from the Pi agrees with the zone registry at every tracking position
    with open(os.path.join(maze.ASSETS, 'zones.json')) as f:
        zones = json.load(f)['zones']

    def registry_zone(x, y):
        for zone in zones:
            if zone['x'][0] <= x <= zone['x'][1] and zone['y'][0] <= y <= zone['y'][1]:
                if zone['constraint'] is None or eval(zone['constraint'], {'__builtins__': {}}, {'x': x, 'y': y}):
                    return zone['id']
        return 0

    assert all(maze.zone_at(x, y) == registry_zone(x, y) for x in range(240) for y in range(240))

    # a rat put in the middle of each stretch of track is on the track, and the camera and the
    # Pi's rule report the zone of the same number
    subject = Subject()
    for zone, (north, east) in sorted(maze.REGION_CENTRE.items()):
        assert maze.region_at(north, east) == zone, f'centre of region {zone} is in region {maze.region_at(north, east)}'
        subject.move_to(zone)
        assert subject.zone == zone, f'region {zone} centre is tracked at ({subject.x}, {subject.y}) = zone {subject.zone}'
        back = maze.tracking_to_world(subject.x, subject.y)
        assert abs(back[0] - north) < 0.01 and abs(back[1] - east) < 0.01

    # doors: a trial from the north arm shuts off the south arm and its junction
    trial_north = [0, 0, 0, 1, 0, 1, 0, 0, 0, 1, 0, 1, 0, 0, 0, 1]
    assert maze.reachable(12, trial_north) == set(range(1, 22)) - {9, 10}
    assert maze.reachable(12, [0] * 16) == set(range(1, 22))
    assert maze.reachable(12, [1] * 16) == {12}

    subject.place(0.5, 0.0, heading=180)
    frame = draw.camera_frame(subject, trial_north)
    plan = draw.plan_picture(subject, trial_north)
    assert frame.shape == (480, 480, 3) and plan.shape == (draw.SIZE, draw.SIZE, 3)
    if len(sys.argv) > 1:
        cv2.imwrite(os.path.join(sys.argv[1], 'camera_frame.png'), cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE))
        cv2.imwrite(os.path.join(sys.argv[1], 'plan_picture.png'), plan)
    print('maze checks passed')


if __name__ == '__main__':
    main()
