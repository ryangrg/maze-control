"""A small window of zone buttons that moves the virtual subject by hand."""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QGridLayout, QLabel, QPushButton, QWidget

from sim.tracker import subject

# Tracker zone numbers laid out as they appear in the video frame (None: no zone there)
ZONE_GRID = [[1, 2, 3, 4, 5],
             [6, None, 7, None, 8],
             [9, 10, 11, 12, 13],
             [14, None, 15, None, 16],
             [17, 18, 19, 20, 21]]


class SubjectPanel(QWidget):
    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        self.setWindowTitle('Simulated subject')
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        layout = QGridLayout(self)
        self.label = QLabel()
        layout.addWidget(self.label, 0, 0, 1, 5)
        self.buttons = {}
        for row, zones in enumerate(ZONE_GRID):
            for column, zone in enumerate(zones):
                if zone is not None:
                    self.add_button(layout, str(zone), zone, row + 1, column)
        self.add_button(layout, 'Off maze (zone 0)', 0, 6, 0, 5)
        self.move_subject(subject.zone)

    def add_button(self, layout, text, zone, row, column, column_span=1):
        button = QPushButton(text)
        button.setMinimumSize(48, 48)
        button.clicked.connect(lambda checked=False, z=zone: self.move_subject(z))
        layout.addWidget(button, row, column, 1, column_span)
        self.buttons[zone] = button

    def zone_centre(self, zone):
        """Centre of the zone in the 480 x 480 frame, from the main window's zone outlines (240 scale)."""
        points = self.main_window.zone_cordinates(zone)
        if points[0][0] < 0:
            return 0, 0
        x = 2 * sum(point[0] for point in points) / len(points)
        y = 2 * sum(point[1] for point in points) / len(points)
        return int(x), int(y)

    def move_subject(self, zone):
        subject.move_to(zone, *self.zone_centre(zone))
        self.label.setText(f'Click a zone to move the subject. Current zone: {zone}')
        for button_zone, button in self.buttons.items():
            button.setStyleSheet('background-color: Gold' if button_zone == zone else '')
