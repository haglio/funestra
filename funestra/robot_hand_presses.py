from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from . import drive_layout, funestra_verbs, genau_controls, main_hud
from . import said_to_either_app as said

ROBOT_HAND_PRESSES: Mapping[str, str] = MappingProxyType({
    said.SPEED_DOWN: funestra_verbs.SPEED_DOWN,
    said.SPEED_UP: funestra_verbs.SPEED_UP,
    said.AMP_DOWN: genau_controls.AMPLITUDE_DOWN,
    said.AMP_UP: genau_controls.AMPLITUDE_UP,
    said.CENTER_DOWN: genau_controls.CENTER_DOWN,
    said.CENTER_UP: genau_controls.CENTER_UP,
    said.NEXT_SHAPE: genau_controls.CYCLE_SHAPE,
    said.PREVIOUS_SHAPE: genau_controls.CYCLE_SHAPE_PREV,
    said.HUMAN_INSPIRED: genau_controls.TOGGLE_LEARNED,
    said.HUMAN_INSPIRED_ON: genau_controls.LEARNED_ON,
    said.HUMAN_INSPIRED_OFF: genau_controls.LEARNED_OFF,
    main_hud.ROBOT_HAND_OFF: genau_controls.ROBOT_HAND_OFF,
})

_KEYWORD_OF_BAR = {
    drive_layout.AMPLITUDE: genau_controls.AMP,
    drive_layout.CENTER: genau_controls.CENTER,
    drive_layout.SPEED: genau_controls.SPEED,
}

ROBOT_HAND_LEVELS: Mapping[str, str] = MappingProxyType({
    said.level_command(bar): keyword for bar, keyword in _KEYWORD_OF_BAR.items()})


def genau_line(press: str) -> str | None:
    verb = ROBOT_HAND_PRESSES.get(press)
    if verb is not None:
        return verb
    level = said.level_said(press, bars=tuple(_KEYWORD_OF_BAR))
    if level is None:
        return None
    bar, value = level
    return f"{_KEYWORD_OF_BAR[bar]} {value}"
