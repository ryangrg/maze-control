"""The frame of the window's button plot, which draws the maze's track behind the buttons.

The barrier, cue and reward buttons are laid out like the maze seen from above. This frame
paints a white track under them: the outer ring and the centre cross, with the four blocks
between the arms and a thin band outside the ring left off-white.
"""

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPaintEvent, QPen
from PyQt5.QtWidgets import QFrame, QWidget

OFF_WHITE = QColor(248, 248, 246)  # inside the four blocks and outside the track
TRACK = QColor(255, 255, 255)  # Ryan's choices, 2027-01-01: draft 6, then one step lighter
LINE = QColor(141, 141, 141)  # the track's edges, two steps lighter than the first version
BUTTON_SIZE = 48  # pixels, the width and height of every button on the plot (54 until 2027-01-01)
GAP = 6  # pixels between a button and each edge of the track it sits on
LAYOUT_MARGIN = 14  # pixels the buttons' layout keeps clear, so off-white shows outside the track
# Pixels between neighbouring buttons. Equal to GAP, so the edge of a button beside a junction
# lies on the square that the track's edges would form across the junction (Ryan, 2027-01-01).
SPACING = GAP
# Pixels of each empty row and column. The layout puts one SPACING beside an empty row or column,
# so the open stretch along an arm is BLOCK_GAP + SPACING. With 7 buttons, 6 spacings and the
# margins, the sizes add up to the plot's 498 pixels inside its border, so no pixel is left over.
BLOCK_GAP = 49

# Places in the window's list of barrier buttons (barrier number minus one)
WEST, EAST, NORTH, SOUTH = 6, 2, 5, 9  # A7, A3, A6, A10: on the ring's four sides
CROSS_COLUMN, CROSS_ROW = 4, 7  # A5 on the cross's upright arm, A8 on its level arm


class TrackFrame(QFrame):
    """A frame that paints the maze's track behind the buttons laid out in it."""

    def __init__(self, barrier_buttons: list[QWidget]) -> None:
        """Keep the barrier buttons whose positions give the track its shape.

        Args:
            barrier_buttons: The window's barrier buttons, in barrier order (A1 first).
        """
        super().__init__()
        self._buttons = barrier_buttons

    def outer(self) -> QRectF:
        """Return the track's outer edge, GAP outside the buttons on the ring.

        Returns:
            The rectangle of the whole track, in the frame's pixels.
        """
        b = self._buttons
        left, top = b[WEST].x() - GAP, b[NORTH].y() - GAP
        right = b[EAST].x() + b[EAST].width() + GAP
        bottom = b[SOUTH].y() + b[SOUTH].height() + GAP
        return QRectF(left, top, right - left, bottom - top)

    def blocks(self) -> list[QRectF]:
        """Return the four blocks between the maze's arms, in the frame's pixels.

        Every edge of a block is GAP from the buttons of the ring or the cross beside it,
        so each button sits midway between the two edges of its track.

        Returns:
            The rectangles of the north-west, south-west, north-east and south-east blocks.
        """
        b = self._buttons
        left, right = b[WEST].x() + b[WEST].width() + GAP, b[EAST].x() - GAP
        top, bottom = b[NORTH].y() + b[NORTH].height() + GAP, b[SOUTH].y() - GAP
        upright, level = b[CROSS_COLUMN], b[CROSS_ROW]
        columns = ((left, upright.x() - GAP), (upright.x() + upright.width() + GAP, right))
        rows = ((top, level.y() - GAP), (level.y() + level.height() + GAP, bottom))
        return [QRectF(x0, y0, x1 - x0, y1 - y0) for x0, x1 in columns for y0, y1 in rows]

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt's name)
        """Paint the off-white ground, then the white track with its edges.

        Args:
            event: Qt's paint request, passed on to the frame for its own border.
        """
        super().paintEvent(event)
        painter = QPainter(self)
        inside = self.rect().adjusted(1, 1, -1, -1)  # the frame's own border stays
        painter.fillRect(inside, OFF_WHITE)
        track = QPainterPath()
        track.addRect(self.outer())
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
