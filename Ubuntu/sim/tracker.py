"""The virtual subject: where the simulated rat is.

sim/pi.py reports it in its frames.
"""

import math

from sim import maze, pi_zones, record

_MOVED_M = 1e-3  # a move shorter than this, in metres, leaves the heading as it was


class Subject:
    """The rat's position and heading, and what the tracker reports for that position.

    Attributes:
        present: False while the rat is off the maze. The tracker then reports x = y = 0 and
            zone 0.
        north: Distance north of the maze centre, in metres.
        east: Distance east of the maze centre, in metres.
        heading: The way the rat faces, in degrees: 0 is facing north and 90 is east.
        x: What the tracker reports, in tracking units (240 grid) from the south edge.
        y: What the tracker reports, in tracking units (240 grid) from the west edge.
        zone: The zone the Pi's rule gives x and y, 0 for none.
    """

    def __init__(self) -> None:
        self.present = False
        self.north = self.east = 0.0
        self.heading = 0.0
        self.x = self.y = self.zone = 0

    def place(self, north: float, east: float, heading: float | None = None) -> None:
        """Put the rat at a position.

        With no heading given it faces the way it moved. A change of zone is written to the
        record (sim/record.py).

        Args:
            north: Distance north of the maze centre, in metres.
            east: Distance east of the maze centre, in metres.
            heading: The way the rat faces, in degrees: 0 is north and 90 is east. Any value
                is brought into the range 0 to 360.
        """
        if heading is None:
            d_north, d_east = north - self.north, east - self.east
            if self.present and math.hypot(d_north, d_east) > _MOVED_M:
                self.heading = math.degrees(math.atan2(d_east, d_north)) % 360
        else:
            self.heading = heading % 360
        self.north, self.east, self.present = float(north), float(east), True
        self.x, self.y = maze.world_to_tracking(north, east)
        zone = pi_zones.zone_at(self.x, self.y)
        if zone != self.zone:
            self.zone = zone
            record.log('subject', 'move', zone=self.zone, x=self.x, y=self.y)

    def remove(self) -> None:
        """Take the rat off the maze."""
        self.present = False
        self.x = self.y = self.zone = 0
        record.log('subject', 'move', zone=0, x=0, y=0)

    def move_to(self, zone: int, x: int | None = None, y: int | None = None) -> None:
        """Put the rat in the middle of the stretch of track that a zone covers.

        Args:
            zone: The zone number, 1 to 21, or 0 to take the rat off the maze.
            x: Not used.
            y: Not used.
        """
        zone = int(zone)
        if zone == 0:
            self.remove()
        else:
            self.place(*maze.REGION_CENTRE[zone])


subject = Subject()
