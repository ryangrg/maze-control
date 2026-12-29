"""Pictures of the simulated maze: the flat plan and the bent camera picture.

The flat plan is for the room window. The bent camera picture is what the mock tracker sends
to the control program.

Colours (all images are BGR, as OpenCV and the program's video writer expect): track a rat can
reach is light grey, track shut off by raised doors dark grey, everything else near black. A
raised door is an orange bar. A lowered door is a bar in the colour of the track around it.
"""

import threading
from collections.abc import Sequence
from typing import TYPE_CHECKING

import cv2
import numpy as np

from sim import maze

if TYPE_CHECKING:
    from sim.tracker import Subject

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

RAT_LENGTH, RAT_WIDTH, RAT_SCALE = 0.20, 0.085, 0.85  # metres (the drawing is scaled as a whole)

SIZE = maze.TRACK.shape[0]
PX_PER_M = SIZE / maze.EXTENT
VIEW = 480  # side of the camera picture, in pixels

_BASES_KEPT = 64  # plans kept for reuse before the store is emptied (a count of door states)
_SPRITES_KEPT = 400  # rat pictures kept for reuse before the store is emptied (a count)

_regions = maze.region_map()
# (doors, rat region) -> (flat plan, bent camera picture)
_bases: dict[tuple[tuple[int, ...], int], tuple[np.ndarray, np.ndarray]] = {}
# (heading in degrees, pixels per metre) -> the rat as a BGRA picture
_sprites: dict[tuple[float, float], np.ndarray] = {}
_lock = threading.Lock()  # the mock tracker's thread and the room window both draw


def _pixel(north: float, east: float) -> tuple[float, float]:
    return (east / maze.EXTENT + 0.5) * SIZE, (0.5 - north / maze.EXTENT) * SIZE


def _bend_maps() -> tuple[np.ndarray, np.ndarray]:
    rows, columns = np.mgrid[0:VIEW, 0:VIEW].astype(np.float32)
    north, east = maze.view_to_world(columns + 0.5, rows + 0.5)
    return (
        ((east / maze.EXTENT + 0.5) * SIZE).astype(np.float32),
        ((0.5 - north / maze.EXTENT) * SIZE).astype(np.float32),
    )


_map_x, _map_y = _bend_maps()


def _base(doors_up: Sequence[int], region: int) -> tuple[np.ndarray, np.ndarray]:
    """The plan without the rat, flat and bent, for a door state and the rat's region."""
    key = (tuple(doors_up), region)
    if key not in _bases:
        if len(_bases) > _BASES_KEPT:
            _bases.clear()
        reach = maze.reachable(region, doors_up) if region else set(range(1, 22))
        plan = np.empty((SIZE, SIZE, 3), np.uint8)
        plan[:] = OFF
        open_track = np.isin(_regions, list(reach))
        plan[maze.TRACK & open_track] = LIGHT
        plan[maze.TRACK & ~open_track] = DARK
        half_length = maze.PLAN['door_bar_m']['half_length']
        half_thickness = maze.PLAN['door_bar_m']['half_thickness']
        for door, up in zip(maze.DOORS, doors_up, strict=False):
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


def _sprite(heading: float, px_per_m: float) -> np.ndarray:
    """Return the rat as a BGRA picture.

    The rat is a teardrop whose point is the head, with ears, eyes, whiskers, a nose and a
    tail. The heading is rounded to 5 degrees and the scale to whole pixels per metre, and
    each picture is kept for reuse.

    Args:
        heading: The way the rat faces, in degrees: 0 is north and 90 is east.
        px_per_m: Scale of the picture the rat is pasted onto, in pixels per metre.

    Returns:
        A square BGRA picture with the rat's centre in the middle.
    """
    heading = int(round(heading / 5.0)) * 5 % 360
    px_per_m = round(px_per_m)
    key = (heading, px_per_m)
    if key not in _sprites:
        if len(_sprites) > _SPRITES_KEPT:
            _sprites.clear()
        over = 4  # drawn oversized, then reduced, for smooth edges
        scale = px_per_m * over
        box = int(0.46 * scale)
        centre = box / 2.0
        layer = np.zeros((box, box, 4), np.uint8)
        angle = np.radians(heading)
        forward = np.array([np.sin(angle), -np.cos(angle)])
        right = np.array([np.cos(angle), np.sin(angle)])

        def point(along: float, across: float) -> tuple[int, int]:
            x, y = (
                np.array([centre, centre]) + (forward * along + right * across) * scale * RAT_SCALE
            )
            return int(round(x)), int(round(y))

        def solid(colour: tuple[int, int, int]) -> tuple[int, int, int, int]:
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
        across = across / np.max(np.abs(across))
        body = np.array(
            [
                point(a * RAT_LENGTH / 2, b * RAT_WIDTH / 2)
                for a, b in zip(np.cos(t), across, strict=False)
            ],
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


def _paste(image: np.ndarray, sprite: np.ndarray, x: float, y: float) -> None:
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


def plan_picture(subject: 'Subject', doors_up: Sequence[int]) -> np.ndarray:
    """Draw the flat plan with the rat on it.

    Args:
        subject: The rat: its position in metres north and east of the maze centre, its
            heading in degrees (0 north, 90 east) and whether it is on the maze.
        doors_up: The 16 doors in rig order B1..B16: 1 raised, 0 lowered.

    Returns:
        A SIZE x SIZE BGR picture with north at the top.
    """
    with _lock:
        region = maze.region_at(subject.north, subject.east) if subject.present else 0
        plan = _base(doors_up, region)[0].copy()
        if subject.present:
            _paste(plan, _sprite(subject.heading, PX_PER_M), *_pixel(subject.north, subject.east))
    return plan


def camera_frame(subject: 'Subject', doors_up: Sequence[int]) -> np.ndarray:
    """Draw the picture the tracker camera would send.

    The picture is bent by the lens and turned as the Pi sends it (the control program turns
    it back so that north is up).

    Args:
        subject: The rat: its position in metres north and east of the maze centre, its
            heading in degrees (0 north, 90 east) and whether it is on the maze.
        doors_up: The 16 doors in rig order B1..B16: 1 raised, 0 lowered.

    Returns:
        A 480 x 480 BGR picture.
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
