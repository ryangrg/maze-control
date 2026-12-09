"""The virtual subject: where the simulated rat is. sim/pi.py reports it in its frames."""

from sim import record


class Subject:
    """Tracker zone number and pixel position in the 480 x 480 frame."""

    def __init__(self):
        self.zone = 0
        self.x = 0
        self.y = 0

    def move_to(self, zone, x=0, y=0):
        self.zone, self.x, self.y = int(zone), int(x), int(y)
        record.log('subject', 'move', zone=self.zone, x=self.x, y=self.y)


subject = Subject()
