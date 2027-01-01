"""The frame of the window's button plot, which draws the maze's track behind the buttons.

The barrier, cue and reward buttons are laid out like the maze seen from above. This frame
paints a gray track under them: the outer ring and the centre cross, with the four blocks
between the arms and a thin band outside the ring left off-white.
"""

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPaintEvent, QPen
from PyQt5.QtWidgets import QFrame, QWidget

OFF_WHITE = QColor(248, 248, 246)  # inside the four blocks and outside the track
TRACK = QColor(236, 236, 236)  # Ryan's choice, 2027-01-01 (draft 6)
LINE = QColor(90, 90, 90)  # the track's edges
MARGIN = 6  # pixels of off-white between the frame's edge and the track
GAP = 6  # pixels between a centre-cross button and the block beside it

# Places in the window's list of barrier buttons (barrier number minus one)
WEST_INNER, EAST_INNER, NORTH_INNER, SOUTH_INNER = 7, 1, 4, 10  # A8, A2, A5, A11


class TrackFrame(QFrame):
    """A frame that paints the maze's track behind the buttons laid out in it."""

    def __init__(self, barrier_buttons: list[QWidget]) -> None:
        """Keep the barrier buttons whose positions give the track its shape.

        Args:
            barrier_buttons: The window's barrier buttons, in barrier order (A1 first).
        """
        super().__init__()
        self._buttons = barrier_buttons

    def blocks(self) -> list[QRectF]:
        """Return the four blocks between the maze's arms, in the frame's pixels.

        Each block runs from the inner button of an outer arm (A8, A2, A5, A11) to the
        buttons of the centre cross, with a small gap beside the cross.

        Returns:
            The rectangles of the north-west, south-west, north-east and south-east blocks.
        """
        west, east = self._buttons[WEST_INNER], self._buttons[EAST_INNER]
        north, south = self._buttons[NORTH_INNER], self._buttons[SOUTH_INNER]
        left, right = west.x(), east.x() + east.width()
        top, bottom = north.y(), south.y() + south.height()
        cross_low, cross_high = north.x() - GAP, north.x() + north.width() + GAP
        columns = ((left, cross_low), (cross_high, right))
        rows = ((top, cross_low), (cross_high, bottom))
        return [QRectF(x0, y0, x1 - x0, y1 - y0) for x0, x1 in columns for y0, y1 in rows]

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt's name)
        """Paint the off-white ground, then the gray track with its edges.

        Args:
            event: Qt's paint request, passed on to the frame for its own border.
        """
        super().paintEvent(event)
        painter = QPainter(self)
        inside = self.rect().adjusted(1, 1, -1, -1)  # the frame's own border stays
        painter.fillRect(inside, OFF_WHITE)
        track = QPainterPath()
        track.addRect(QRectF(inside.adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)))
        for block in self.blocks():
            hole = QPainterPath()
            hole.addRect(block)
            track = track.subtracted(hole)
        pen = QPen(LINE, 1)
        pen.setJoinStyle(Qt.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(TRACK)
        painter.drawPath(track)
        painter.end()
