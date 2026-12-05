from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from funestra.speeds_said import SPEEDS_SAID, speed_at

OSR2_SAID = ("osr two", "o s r two", "oh es are two")

_SPEEDS = {**SPEEDS_SAID, "min speed": speed_at(0), "max speed": speed_at(100)}

SAID_TO_THE_OSR2: Mapping[str, str] = MappingProxyType({
    f"{name} {said}": verb
    for name in (*OSR2_SAID, "robot hand") for said, verb in _SPEEDS.items()
})

WHILE_THE_ROBOT_HAND_IS_NOT_DRIVING = "while the Robot Hand isn't driving the OSR2"
