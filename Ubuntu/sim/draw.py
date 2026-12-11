"""Pictures of the simulated maze: the flat plan for the room window and the bent camera picture
that the mock tracker sends to the control program.

Colours (all images are BGR, as OpenCV and the program's video writer expect): track a rat can
reach is light grey, track shut off by raised doors dark grey, everything else near black. A
raised door is an orange bar; a lowered door is a bar in the colour of the track around it.
"""

import threading

import cv2
import numpy as np

from sim import maze

LIGHT, DARK, OFF = (200, 200, 200), (72, 72, 72), (12, 12, 12)
ORANGE = (30, 150, 235)
WELL = (132, 132, 132)
BODY, EDGE, TAIL, EAR, NOSE = (
    (74, 108, 150),
    (20, 30, 45),
    (160, 160, 222),
    (120, 140, 190),
    (30, 30, 60),
)

RAT_LENGTH, RAT_WIDTH, RAT_SCALE = 0.20, 0.085, 0.85  # metres; the drawing is scaled as a whole

SIZE = maze.TRACK.shape[0]
PX_PER_M = SIZE / maze.EXTENT
VIEW = 480

_regions = maze.region_map()
_bases = {}  # (doors, rat region) -> (flat plan, bent camera picture)
_sprites = {}
_lock = threading.Lock()  # the mock tracker's thread and the room window both draw


def _pixel(north, east):
    return (east / maze.EXTENT + 0.5) * SIZE, (0.5 - north / maze.EXTENT) * SIZE


def _bend_maps():
    rows, columns = np.mgrid[0:VIEW, 0:VIEW].astype(np.float32)
    north, east = maze.view_to_world(columns + 0.5, rows + 0.5)
    return (
        ((east / maze.EXTENT + 0.5) * SIZE).astype(np.float32),
        ((0.5 - north / maze.EXTENT) * SIZE).astype(np.float32),
    )


_map_x, _map_y = _bend_maps()


def _base(doors_up, region):
    """The plan without the rat, flat and bent, for a door state and the rat's region."""
    key = (tuple(doors_up), region)
    if key not in _bases:
        if len(_bases) > 64:
            _bases.clear()
        reach = maze.reachable(region, doors_up) if region else set(range(1, 22))
        plan = np.empty((SIZE, SIZE, 3), np.uint8)
        plan[:] = OFF
        open_track = np.isin(_regions, list(reach))
        plan[maze.TRACK & open_track] = LIGHT
        plan[maze.TRACK & ~open_track] = DARK
        half_length = maze.PLAN['door_bar_m']['half_length']
        half_thickness = maze.PLAN['door_bar_m']['half_thickness']
        for door, up in zip(maze.DOORS, doors_up):
            dn, de = (
                (half_thickness, half_length)
                if door['bar_runs'] == 'east-west'
                else (half_length, half_thickness)
            )
            x0, y0 = _pixel(door['north_m'] + dn, door['east_m'] - de)
            x1, y1 = _pixel(door['north_m'] - dn, door['east_m'] + de)
            if up:
                colour = ORANGE
            else:  # a lowered door inside a shut-off stretch takes that stretch's dark grey
                colour = LIGHT if set(door['closes_zones']) & reach else DARK
            cv2.rectangle(
                plan, (int(round(x0)), int(round(y0))), (int(round(x1)), int(round(y1))), colour, -1
            )
        radius = int(round(maze.PLAN['well_width_m'] / 2 * PX_PER_M))
        for well in maze.WELLS.values():
            x, y = _pixel(well['north_m'], well['east_m'])
            cv2.circle(plan, (int(round(x)), int(round(y))), radius, WELL, -1, cv2.LINE_AA)
        bent = cv2.remap(
            plan, _map_x, _map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=OFF
        )
        _bases[key] = (plan, bent)
    return _bases[key]


def _sprite(heading, px_per_m):
    """The rat as a BGRA picture: a teardrop whose point is the head, with ears, eyes, whiskers,
    a nose and a tail. heading in degrees, 0 = facing north, 90 = east.
    """
    heading = int(round(heading / 5.0)) * 5 % 360
    px_per_m = round(px_per_m)
    key = (heading, px_per_m)
    if key not in _sprites:
        if len(_sprites) > 400:
            _sprites.clear()
        over = 4  # drawn oversized, then reduced, for smooth edges
        scale = px_per_m * over
        box = int(0.46 * scale)
        centre = box / 2.0
        layer = np.zeros((box, box, 4), np.uint8)
        angle = np.radians(heading)
        forward = np.array([np.sin(angle), -np.cos(angle)])
        right = np.array([np.cos(angle), np.sin(angle)])

        def point(along, across):
            x, y = (
                np.array([centre, centre]) + (forward * along + right * across) * scale * RAT_SCALE
            )
            return int(round(x)), int(round(y))

        def solid(colour):
            return colour + (255,)

        tail = [
            point(-RAT_LENGTH / 2 - d, 0.022 * np.sin(d / 0.16 * 2 * np.pi) * (d / 0.16))
            for d in np.linspace(0, 0.16, 30)
        ]
        cv2.polylines(
            layer,
            [np.array(tail, np.int32)],
            False,
            solid(TAIL),
            max(1, int(0.012 * scale * RAT_SCALE)),
            cv2.LINE_AA,
        )
        t = np.linspace(0, 2 * np.pi, 200)
        across = np.sin(t) * np.sin(t / 2) ** 1.4
        across = across / np.abs(across).max()
        body = np.array(
            [point(a * RAT_LENGTH / 2, b * RAT_WIDTH / 2) for a, b in zip(np.cos(t), across)],
            np.int32,
        )
        cv2.fillPoly(layer, [body], solid(BODY), cv2.LINE_AA)
        cv2.polylines(layer, [body], True, solid(EDGE), max(2, int(0.004 * scale)), cv2.LINE_AA)
        for side in (-1, 1):
            cv2.circle(
                layer,
                point(0.030, side * 0.026),
                int(0.011 * scale * RAT_SCALE),
                solid(EAR),
                -1,
                cv2.LINE_AA,
            )
            cv2.circle(
                layer,
                point(0.030, side * 0.026),
                int(0.011 * scale * RAT_SCALE),
                solid(EDGE),
                2,
                cv2.LINE_AA,
            )
            cv2.circle(
                layer,
                point(0.058, side * 0.012),
                max(1, int(0.0055 * scale * RAT_SCALE)),
                solid((0, 0, 0)),
                -1,
                cv2.LINE_AA,
            )
            for spread in (-1, 0, 1):
                cv2.line(
                    layer,
                    point(0.086, side * 0.004),
                    point(0.084 + 0.012 * spread, side * 0.045),
                    solid((30, 30, 30)),
                    max(1, int(0.0022 * scale)),
                    cv2.LINE_AA,
                )
        cv2.circle(
            layer,
            point(RAT_LENGTH / 2 - 0.004, 0),
            max(1, int(0.0045 * scale * RAT_SCALE)),
            solid(NOSE),
            -1,
            cv2.LINE_AA,
        )
        _sprites[key] = cv2.resize(layer, (box // over, box // over), interpolation=cv2.INTER_AREA)
    return _sprites[key]


def _paste(image, sprite, x, y):
    """Blend the sprite onto the image with its centre at pixel (x, y)."""
    height, width = sprite.shape[:2]
    left, top = int(round(x - width / 2.0)), int(round(y - height / 2.0))
    x0, y0 = max(left, 0), max(top, 0)
    x1, y1 = min(left + width, image.shape[1]), min(top + height, image.shape[0])
    if x0 >= x1 or y0 >= y1:
        return
    part = sprite[y0 - top : y1 - top, x0 - left : x1 - left]
    alpha = part[:, :, 3:4].astype(np.float32) / 255.0
    target = image[y0:y1, x0:x1]
    target[:] = (part[:, :, :3] * alpha + target * (1.0 - alpha)).astype(np.uint8)


def plan_picture(subject, doors_up):
    """The flat plan with the rat on it, north up (SIZE x SIZE, BGR)."""
    with _lock:
        region = maze.region_at(subject.north, subject.east) if subject.present else 0
        plan = _base(doors_up, region)[0].copy()
        if subject.present:
            _paste(plan, _sprite(subject.heading, PX_PER_M), *_pixel(subject.north, subject.east))
    return plan


def camera_frame(subject, doors_up):
    """The picture the tracker camera would send: 480 x 480 BGR, bent by the lens and turned as
    the Pi sends it (the control program turns it back so that north is up).
    """
    with _lock:
        region = maze.region_at(subject.north, subject.east) if subject.present else 0
        view = _base(doors_up, region)[1].copy()
        if subject.present:
            x, y = maze.world_to_view(subject.north, subject.east)
            x2, y2 = maze.world_to_view(subject.north + 0.05, subject.east)
            local_px_per_m = ((x2 - x) ** 2 + (y2 - y) ** 2) ** 0.5 / 0.05
            _paste(view, _sprite(subject.heading, local_px_per_m), x, y)
    return cv2.rotate(view, cv2.ROTATE_90_CLOCKWISE)
