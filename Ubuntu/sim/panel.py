"""A small window of zone buttons that moves the virtual subject by hand."""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QGridLayout, QLabel, QPushButton, QWidget

from sim.tracker import subject

# Tracker zone numbers laid out as on the maze with north at the top (None: no zone there)
ZONE_GRID = [[5, 8, 13, 16, 21],
             [4, None, 12, None, 20],
             [3, 7, 11, 15, 19],
             [2, None, 10, None, 18],
             [1, 6, 9, 14, 17]]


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

    def move_subject(self, zone):
        subject.move_to(zone)
        self.label.setText(f'Click a zone to move the subject. Current zone: {subject.zone}')
        for button_zone, button in self.buttons.items():
            button.setStyleSheet('background-color: Gold' if button_zone == subject.zone else '')
