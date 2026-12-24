"""Limits for the values an operator types into the control window.

Each limit names a value, gives the range it must be in and reads it from the text of a
field or a table cell. A text that is not a whole number in the range reads as None, and
the window then shows a message and sends nothing (main_2s2c_v2.py, flag_value).

Where a limit comes from:

- Brightness: the light controller takes one byte for each channel.
- Pump steps, speed and acceleration: one 16-bit holding register each. The acceleration
  may be 0, which the 50 ul row uses.
- Barrier stroke time: one 16-bit register would take 65535 ms. The upper limit here is
  far below that, so a mistyped digit cannot hold a motor against its stop for long. The
  longest stroke in use is 2500 ms.
- Video settings: no upper limits are known for the camera, so only whole numbers above 0
  are required.
- Sound type: the player knows 0 (silence) and 1 (white noise).
"""

from typing import NamedTuple

REGISTER_MAX = 65535
REWARD_VOLUMES = ('50', '100', '150', '200', '250', '300')  # ul, in the order of the file's rows


class Limit(NamedTuple):
    """The range one typed value must be in.

    Attributes:
        name: What the value is, as shown to the operator.
        low: The smallest value allowed.
        high: The largest value allowed, or None for no upper limit.
    """

    name: str
    low: int
    high: int | None

    def read(self, value: object) -> int | None:
        """Read a typed value.

        Args:
            value: The text of a field, or the value an editor of a table cell hands over.

        Returns:
            The whole number, or None when the value is not a whole number in the range.
        """
        try:
            number = int(str(value).strip())
        except ValueError:
            return None
        if number < self.low or (self.high is not None and number > self.high):
            return None
        return number

    def rule(self) -> str:
        """Say what the value must be, for a message to the operator.

        Returns:
            A phrase such as 'a whole number from 0 to 255'.
        """
        if self.high is None:
            return f'a whole number of {self.low} or more'
        return f'a whole number from {self.low} to {self.high}'

    def message(self, value: object) -> str:
        """Write the message for a value that was refused.

        Args:
            value: The value as typed.

        Returns:
            One sentence that names the value, what was typed and what is allowed.
        """
        return f"{self.name}: '{value}' is not valid. It must be {self.rule()}."


ROOM_BRIGHTNESS = Limit('Room light brightness', 0, 255)
INFRARED_BRIGHTNESS = Limit('Infrared light brightness', 0, 255)
SOUND_SECONDS = Limit('White noise time (s)', 1, 3600)
VIDEO_FPS = Limit('Video frames per second', 1, None)
VIDEO_SHUTTER_SPEED = Limit('Video shutter speed', 1, None)
VIDEO_ISO = Limit('Video ISO', 1, None)
VIDEO_THRESHOLD = Limit('Video motion threshold', 1, None)

STROKE_MAX_MS = 5000
# the columns of the two parameter tables; column 0 is the device's name
ACTUATOR_COLUMNS = (
    None,
    Limit('Barrier up time (ms)', 1, STROKE_MAX_MS),
    Limit('Barrier down time (ms)', 1, STROKE_MAX_MS),
)
PUMP_COLUMNS = (
    None,
    Limit('Pump forward steps', 1, REGISTER_MAX),
    Limit('Pump backward steps', 0, REGISTER_MAX),
    Limit('Pump speed', 1, REGISTER_MAX),
    Limit('Pump acceleration', 0, REGISTER_MAX),
)


def reward_volume_message(text: str) -> str:
    """Write the message for a reward volume that is not one of the file's rows.

    Args:
        text: The volume as typed.

    Returns:
        One sentence that names what was typed and the volumes allowed.
    """
    return f"Reward volume: '{text}' is not valid. It must be one of {', '.join(REWARD_VOLUMES)}."
