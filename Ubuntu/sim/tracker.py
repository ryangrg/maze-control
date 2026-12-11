"""The virtual subject: where the simulated rat is. sim/pi.py reports it in its frames."""

import math

from sim import maze, pi_zones, record


class Subject:
    """The rat's position in metres north and east of the maze centre, its heading in degrees
    (0 = facing north, 90 = east), and what the tracker reports for that position: x and y in
    tracking units (240 grid) and the zone the Pi's rule gives them. `present` is False while
    the rat is off the maze; the tracker then reports x = y = 0 and zone 0.
    """

    def __init__(self):
        self.present = False
        self.north = self.east = 0.0
        self.heading = 0.0
        self.x = self.y = self.zone = 0

    def place(self, north, east, heading=None):
        """Put the rat at a position. With no heading given it faces the way it moved."""
        if heading is None:
            d_north, d_east = north - self.north, east - self.east
            if self.present and math.hypot(d_north, d_east) > 1e-3:
                self.heading = math.degrees(math.atan2(d_east, d_north)) % 360
        else:
            self.heading = heading % 360
        self.north, self.east, self.present = float(north), float(east), True
        self.x, self.y = maze.world_to_tracking(north, east)
        zone = pi_zones.zone_at(self.x, self.y)
        if zone != self.zone:
            self.zone = zone
            record.log('subject', 'move', zone=self.zone, x=self.x, y=self.y)

    def remove(self):
        """Take the rat off the maze."""
        self.present = False
        self.x = self.y = self.zone = 0
        record.log('subject', 'move', zone=0, x=0, y=0)

    def move_to(self, zone, x=None, y=None):
        """Put the rat in the middle of the stretch of track that a zone covers (0: off the maze)."""
        zone = int(zone)
        if zone == 0:
            self.remove()
        else:
            self.place(*maze.REGION_CENTRE[zone])


subject = Subject()
