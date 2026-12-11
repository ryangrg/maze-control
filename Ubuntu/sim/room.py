"""The simulated room: a window that shows the maze from above.

The window shows the maze as a person standing over it would see it (north at the top, no lens
bend), the four cue monitors around it and what the session is doing. The control program's
own video panel shows the tracker camera's picture.
"""

from typing import Any

import cv2
from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QImage, QPainter, QPaintEvent, QPolygonF
from PyQt5.QtWidgets import QWidget

from sim import clock, draw, maze, pi, record, vectors

SIDE, PLAN, EDGE = 860, 600, 130  # window, plan and margin, in pixels
MONITORS = {
    'N': (370, 34, 120, 66),
    'S': (370, 760, 120, 66),
    'W': (34, 370, 66, 120),
    'E': (760, 370, 66, 120),
}
# The vector the session is waiting on or running (action vector column 0). The key type
# admits None because the lookup is made with whatever type the session reports.
PHASES: dict[int | None, str] = {
    vectors.PRESESSION: 'PRESESSION',
    vectors.ITI: 'ITI',
    vectors.PRETRIAL: 'PRETRIAL',
    vectors.TRIAL_START: 'TRIAL START',
    vectors.TRIAL: 'TRIAL',
}
PUMP_WELLS = ['NE', 'SE', 'SW', 'NW']  # pump order in the action vector, columns 23 to 26
ORANGE = QColor(235, 150, 30)
REWARD_SHOWN_S = 1.5  # how long a delivered reward stays marked at its well, in session seconds


class RoomWindow(QWidget):
    """The "Simulated room" window: the plan of the maze, the cue monitors and the session.

    The window redraws itself on a timer. It reads the control program's state and changes
    none of it. Positions inside the window are in pixels from its top left corner.

    Attributes:
        main_window: The control program's main window. It is typed `Any` because the
            program module is chosen at run time.
        timer: The timer that asks for a redraw every 16 milliseconds.
    """

    def __init__(self, main_window: Any) -> None:
        super().__init__()
        self.main_window = main_window
        self.setWindowTitle('Simulated room')
        self.setFixedSize(SIDE, SIDE)
        self.setWindowFlag(Qt.WindowStaysOnTopHint)  # the control program's window fills the screen
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(16)  # a paced run sends frames faster than real time

    # ---- what the session is doing, read from the control program without changing it
    def session(self) -> dict[str, Any]:
        """Read what the session is doing from the control program.

        Returns:
            A dictionary whose 'running' is False when no session is open. While one is open
            it also holds 'index' (the action vector waited on or running), 'count' (the
            number of action vectors), 'type' and 'trigger' (that vector's type and trigger
            zone), 'errors', 'score' and 'pumps' (the vector's four pump columns, in the
            order NE, SE, SW, NW).
        """
        window = self.main_window
        info: dict[str, Any] = {'running': False}
        try:
            worker = window.worker_trsc  # exists once a session has been started
            if window.state_session[0] == 1 and worker.thread_open_session:
                index = min(worker.action_idx, len(worker.action_vector_list) - 1)
                vector = worker.action_vector_list[index]
                info.update(
                    running=True,
                    index=index,
                    count=len(worker.action_vector_list),
                    type=int(vector[vectors.TYPE]),
                    trigger=int(vector[vectors.TRIGGER_ZONE]),
                    errors=worker.total_errors,
                    score=worker.score_string,
                    pumps=[int(v) for v in vector[vectors.PUMPS]],
                )
        except (AttributeError, RuntimeError, IndexError, ValueError, TypeError):
            pass
        return info

    def label_text(self, name: str) -> str:
        """Return the text of one of the control program's labels.

        Args:
            name: The label's attribute name on the main window.

        Returns:
            The label's text, or an empty string if the main window has no such label.
        """
        label = getattr(self.main_window, name, None)
        return label.text() if label is not None else ''

    def session_time(self) -> str:
        """Return the session video's time as text.

        Returns:
            The time as hours:minutes:seconds with hundredths, or '--:--:--' when no session
            video is running.
        """
        try:
            if self.main_window.state_session_video[0] == 1:
                ms = int(self.main_window.worker_trsv.session_video_offset_time)
                return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms / 1000 % 60:05.2f}'
        except (AttributeError, RuntimeError, ValueError, TypeError):
            pass
        return '--:--:--'

    @staticmethod
    def spot(north: float, east: float) -> tuple[float, float, float]:
        """Convert a position on the maze floor to a position in the window.

        Args:
            north: Distance north of the maze centre, in metres.
            east: Distance east of the maze centre, in metres.

        Returns:
            (x, y, scale): x and y in pixels from the window's top left corner (north is up),
            and the plan's scale in pixels per metre.
        """
        scale = PLAN / maze.EXTENT
        return (
            EDGE + (east / maze.EXTENT + 0.5) * PLAN,
            EDGE + (0.5 - north / maze.EXTENT) * PLAN,
            scale,
        )

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 the name is fixed by Qt
        """Draw the window: the plan with the rat, the monitors, the wells and the text.

        Args:
            event: Qt's paint request. It is not used, because the whole window is redrawn.
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), Qt.black)
        plan = draw.plan_picture(pi.start().displayed, maze.rig.doors_up)
        plan = cv2.cvtColor(
            cv2.resize(plan, (PLAN, PLAN), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB
        )
        painter.drawImage(EDGE, EDGE, QImage(plan.data, PLAN, PLAN, 3 * PLAN, QImage.Format_RGB888))
        session = self.session()
        self.paint_monitors(painter)
        self.paint_wells(painter, session)
        self.paint_text(painter, session)
        painter.end()

    def paint_monitors(self, painter: QPainter) -> None:
        """Draw the four cue monitors around the plan and the cue on the lit one.

        Args:
            painter: The painter of the window.
        """
        display = maze.rig.display
        lit = maze.rig.cue_monitor()
        fill = {'6': QColor(235, 235, 235), '7': QColor(110, 110, 110)}.get(
            display, QColor(34, 36, 42)
        )
        for name, (x, y, w, h) in MONITORS.items():
            painter.setPen(QColor(80, 80, 86))
            painter.setBrush(fill)
            painter.drawRect(x, y, w, h)
            if name == lit:  # the cue: a white triangle, its top toward the wall behind the monitor
                r = 0.42 * min(w, h)
                painter.save()
                painter.translate(x + w / 2, y + h / 2)
                painter.rotate({'N': 0, 'E': 90, 'S': 180, 'W': 270}[name])
                painter.setPen(Qt.NoPen)
                painter.setBrush(Qt.white)
                painter.drawPolygon(
                    QPolygonF([QPointF(0, -r), QPointF(-1.2 * r, r), QPointF(1.2 * r, r)])
                )
                painter.setBrush(QColor(34, 36, 42))
                painter.drawPolygon(
                    QPolygonF(
                        [
                            QPointF(0, -0.25 * r),
                            QPointF(-0.5 * r, 0.7 * r),
                            QPointF(0.5 * r, 0.7 * r),
                        ]
                    )
                )
                painter.restore()
        painter.setPen(Qt.white)
        painter.setFont(QFont('Arial', 10, QFont.Bold))
        painter.drawText(QRectF(370, 10, 120, 20), Qt.AlignCenter, 'NORTH')

    def paint_wells(self, painter: QPainter, session: dict[str, Any]) -> None:
        """Mark the well that this trial rewards and a well where a reward was just delivered.

        Args:
            painter: The painter of the window.
            session: What the session is doing, as `session` returns it.
        """
        painter.setFont(QFont('Arial', 30, QFont.Bold))
        if (
            session['running'] and session['type'] == vectors.TRIAL
        ):  # the well this trial's vector rewards
            for name, on in zip(PUMP_WELLS, session['pumps'], strict=False):
                if on:
                    well = maze.WELLS[name]
                    x, y, _ = self.spot(
                        1.36 * (1 if well['north_m'] > 0 else -1),
                        1.36 * (1 if well['east_m'] > 0 else -1),
                    )
                    painter.setPen(Qt.white)
                    painter.drawText(QRectF(x - 20, y - 16, 40, 40), Qt.AlignCenter, '*')
        last = maze.rig.last_reward
        if last is not None and record.now() - last[1] < REWARD_SHOWN_S:  # a reward just delivered
            well = maze.WELLS[PUMP_WELLS[last[0]]]
            x, y, scale = self.spot(well['north_m'], well['east_m'])
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(70, 170, 255))
            painter.drawEllipse(QPointF(x, y), 0.05 * scale, 0.05 * scale)

    def paint_text(self, painter: QPainter, session: dict[str, Any]) -> None:
        """Write the session's state, the tracker's report, the program's labels and the legend.

        Args:
            painter: The painter of the window.
            session: What the session is doing, as `session` returns it.
        """
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(30, 160, 80) if session['running'] else QColor(90, 90, 96))
        painter.drawRoundedRect(12, 12, 238, 28, 6, 6)
        painter.setPen(Qt.white)
        painter.setFont(QFont('Arial', 13, QFont.Bold))
        painter.drawText(
            QRectF(12, 12, 238, 28),
            Qt.AlignCenter,
            PHASES.get(session.get('type'), 'SESSION') if session['running'] else 'NO SESSION',
        )
        painter.setFont(QFont('Arial', 11))
        subject = pi.start().displayed
        left = [
            f'Tracker: x {subject.x}  y {subject.y}  zone {subject.zone}'
            if subject is pi.subject
            else 'Replaying a recorded session'
        ]
        if session['running']:
            left += [
                f'Action vector: {session["index"]} of {session["count"]} '
                f'(type {session["type"]}, trigger zone {session["trigger"]})',
                f'Errors: {session["errors"]}   Score: {session["score"]}',
            ]
        for i, text in enumerate(left):
            painter.drawText(12, 62 + 19 * i, text)
        speed = 'frame-locked' if clock.frame_locked() else f'{clock.speed():g}x'
        right = [
            f'Subject: {self.label_text("label_subject_name_data")}',
            f'Session type: {self.label_text("label_session_type")}',
            f'Cue: {self.label_text("label_cue_conf_data")}',
            f'Time: {self.session_time()}   Clock: {speed}',
        ]
        for i, text in enumerate(right):
            painter.drawText(590, 24 + 19 * i, text)
        legend = [
            (QColor(200, 200, 200), 'open to the rat'),
            (QColor(72, 72, 72), 'blocked by raised doors'),
            (ORANGE, 'raised door'),
        ]
        for i, (colour, text) in enumerate(legend):
            painter.fillRect(14, 762 + 20 * i, 12, 11, colour)
            painter.drawText(34, 772 + 20 * i, text)
        painter.drawText(14, 834, '*  well rewarded on this trial')
        painter.setPen(ORANGE)
        painter.setFont(QFont('Arial', 10, QFont.Bold))
        painter.drawText(640, 846, 'SIMULATED ROOM')
