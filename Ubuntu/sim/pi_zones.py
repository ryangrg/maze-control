"""The Pi tracker's zone rule, copied line for line.

`zone_at` is `return_zone` from Raspberry-Pi/MotionTrack_ZeroMQ_picam2_mwb.py: the boxes and
triangles, in tracking units on the bent camera picture, by which the Pi turns a position into
a zone number. It is kept in the Pi script's own layout so the two can be compared by eye and by
diff, and for that reason it is exempt from the formatter and from the rules on bare numbers
and complexity (pyproject.toml). sim/maze_check.py checks it against the zone registry at
every position.
"""


def zone_at(x: int, y: int) -> int:
    """Return the zone the Pi tracker reports for a position.

    Args:
        x: Tracking units from the south edge, 0 to 239.
        y: Tracking units from the west edge, 0 to 239.

    Returns:
        The zone number, 1 to 21, or 0 where no zone covers the position.
    """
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
