"""A small window of zone buttons that moves the virtual subject by hand."""

from typing import Any

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QGridLayout, QLabel, QPushButton, QWidget

from sim.tracker import subject

# Tracker zone numbers laid out as on the maze with north at the top (None: no zone there)
ZONE_GRID: list[list[int | None]] = [
    [5, 8, 13, 16, 21],
    [4, None, 12, None, 20],
    [3, 7, 11, 15, 19],
    [2, None, 10, None, 18],
    [1, 6, 9, 14, 17],
]


class SubjectPanel(QWidget):
    """A window with one button per tracker zone and one for taking the rat off the maze.

    A click moves the virtual subject to the middle of that zone's stretch of track. The
    button of the subject's zone is shown in gold.

    Attributes:
        main_window: The control program's main window. It is typed `Any` because the
            program module is chosen at run time.
        label: The line of text above the buttons that names the current zone.
        buttons: The button of each zone number (0: off the maze).
    """

    def __init__(self, main_window: Any) -> None:
        super().__init__()
        self.main_window = main_window
        self.setWindowTitle('Simulated subject')
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        layout = QGridLayout(self)
        self.label = QLabel()
        layout.addWidget(self.label, 0, 0, 1, 5)
        self.buttons: dict[int, QPushButton] = {}
        for row, zones in enumerate(ZONE_GRID):
            for column, zone in enumerate(zones):
                if zone is not None:
                    self.add_button(layout, str(zone), zone, row + 1, column)
        self.add_button(layout, 'Off maze (zone 0)', 0, 6, 0, 5)
        self.move_subject(subject.zone)

    def add_button(
        self,
        layout: QGridLayout,
        text: str,
        zone: int,
        row: int,
        column: int,
        column_span: int = 1,
    ) -> None:
        """Add a button that moves the subject to a zone.

        Args:
            layout: The grid the button goes into.
            text: The button's label.
            zone: The zone the button moves the subject to (0: off the maze).
            row: The grid row.
            column: The grid column.
            column_span: How many grid columns the button covers.
        """
        button = QPushButton(text)
        button.setMinimumSize(48, 48)
        button.clicked.connect(lambda checked=False, z=zone: self.move_subject(z))
        layout.addWidget(button, row, column, 1, column_span)
        self.buttons[zone] = button

    def move_subject(self, zone: int) -> None:
        """Move the subject to a zone and show which zone it is now in.

        Args:
            zone: The zone number, 1 to 21, or 0 to take the rat off the maze.
        """
        subject.move_to(zone)
        self.label.setText(f'Click a zone to move the subject. Current zone: {subject.zone}')
        for button_zone, button in self.buttons.items():
            button.setStyleSheet('background-color: Gold' if button_zone == subject.zone else '')
