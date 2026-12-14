from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from . import drive_layout
from .funestra_verbs import SPEED_DOWN, SPEED_UP
from .genau_controls import (
    AMP,
    AMPLITUDE_DOWN,
    AMPLITUDE_UP,
    CENTER,
    CENTER_DOWN,
    CENTER_UP,
    CYCLE_SHAPE,
    CYCLE_SHAPE_PREV,
    LEARNED_OFF,
    LEARNED_ON,
    ROBOT_HAND_OFF,
    SPEED,
    TOGGLE_LEARNED,
)

_ROBOT_HAND = "robot_hand_"

ROBOT_HAND_PRESSES: Mapping[str, str] = MappingProxyType({
    f"{_ROBOT_HAND}speed_down": SPEED_DOWN,
    f"{_ROBOT_HAND}speed_up": SPEED_UP,
    f"{_ROBOT_HAND}amplitude_down": AMPLITUDE_DOWN,
    f"{_ROBOT_HAND}amplitude_up": AMPLITUDE_UP,
    f"{_ROBOT_HAND}center_down": CENTER_DOWN,
    f"{_ROBOT_HAND}center_up": CENTER_UP,
    f"{_ROBOT_HAND}cycle_shape": CYCLE_SHAPE,
    f"{_ROBOT_HAND}cycle_shape_prev": CYCLE_SHAPE_PREV,
    f"{_ROBOT_HAND}toggle_learned": TOGGLE_LEARNED,
    f"{_ROBOT_HAND}learned_on": LEARNED_ON,
    f"{_ROBOT_HAND}learned_off": LEARNED_OFF,
    f"{_ROBOT_HAND}off": ROBOT_HAND_OFF,
})

ROBOT_HAND_LEVELS: Mapping[str, str] = MappingProxyType({
    f"{_ROBOT_HAND}{drive_layout.AMPLITUDE}": AMP,
    f"{_ROBOT_HAND}{drive_layout.CENTER}": CENTER,
    f"{_ROBOT_HAND}{drive_layout.SPEED}": SPEED,
})


def genau_line(press: str) -> str | None:
    verb = ROBOT_HAND_PRESSES.get(press)
    if verb is not None:
        return verb
    bar, _, value = press.rpartition("_")
    keyword = ROBOT_HAND_LEVELS.get(bar)
    if keyword is None or not value.isdigit():
        return None
    return f"{keyword} {value}"
