from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from funestra.speeds_said import SPEEDS_SAID, speed_at, speed_percent

OSR2_SAID = ("osr two", "o s r two", "oh es are two")
_SHOWN_AND_SAID = {"OSR2": OSR2_SAID, "Robot Hand": ("robot hand",)}

_STEPS = {said: verb for said, verb in SPEEDS_SAID.items() if speed_percent(verb) is None}
_SET = {"min speed": speed_at(0), "max speed": speed_at(100)}
_SPEEDS = {**SPEEDS_SAID, **_SET}

SAID_TO_THE_OSR2: Mapping[str, str] = MappingProxyType({
    f"{name} {said}": verb
    for names in _SHOWN_AND_SAID.values() for name in names for said, verb in _SPEEDS.items()
})


def speeds_shown() -> tuple[str, ...]:
    return tuple(f"{name} {said}" for name in _SHOWN_AND_SAID for said in (*_SET, "speed 0\u2013100"))


def speed_steps_shown() -> tuple[str, ...]:
    return tuple(f"{name} {said}" for name in _SHOWN_AND_SAID for said in _STEPS)

WHILE_THE_ROBOT_HAND_IS_NOT_DRIVING = "while the Robot Hand isn't driving the OSR2"
