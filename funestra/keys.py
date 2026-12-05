from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

SHIFT, CTRL, ALT = "shift", "ctrl", "alt"


@dataclass(frozen=True)
class Key:
    name: str
    command: str
    held: frozenset[str] = frozenset()
    released: bool = False

    @property
    def hotkey(self) -> str:
        modifiers = "".join(_AHK_MODIFIERS[held] for held in (CTRL, ALT, SHIFT) if held in self.held)
        return modifiers + _AHK_NAMES.get(self.name, self.name) + (" up" if self.released else "")


_AHK_MODIFIERS = {CTRL: "^", ALT: "!", SHIFT: "+"}
_AHK_NAMES = {"left": "Left", "right": "Right", "up": "Up", "down": "Down", "home": "Home",
              "escape": "Esc", "space": "Space", "return": "Enter", "enter": "NumpadEnter",
              ";": "SC027", ",": "SC033", ".": "SC034"}

_STEPS = ("prev", "next", "trash", "lock")
_SHIFTED_STEPS = ("prev_fix", "next_fix", "cycle_version", "cycle_version_back")
_DIRECTIONS = ("left", "right", "up", "down")


def _one_funestras(side: str, step_keys: Iterable[str], loop_key: str) -> list[Key]:
    step_keys = tuple(step_keys)
    keys = [Key(loop_key, f"{side}_loop")]
    for name, step, shifted, direction in zip(step_keys, _STEPS, _SHIFTED_STEPS, _DIRECTIONS,
                                              strict=True):
        keys += [Key(name, f"{side}_{step}"),
                 Key(name, f"{side}_{shifted}", frozenset({SHIFT})),
                 Key(name, f"{side}_nav_{direction}", frozenset({ALT})),
                 Key(name, f"{side}_hud_{direction}", frozenset({CTRL}))]
    return keys


_MAIN_STEP_KEYS = {"m": ("main_prev", "main_hud_left"), ".": ("main_next", "main_hud_right"),
                   "k": ("genau_trash_flick", "main_hud_up"), ",": ("main_lock", "main_hud_down")}

KEYS: tuple[Key, ...] = (
    *_one_funestras("portrait", ("left", "right", "up", "down"), "home"),
    *_one_funestras("landscape", ("a", "d", "w", "s"), "e"),
    *(Key(name, step) for name, (step, _hud) in _MAIN_STEP_KEYS.items()),
    *(Key(name, hud, frozenset({CTRL})) for name, (_step, hud) in _MAIN_STEP_KEYS.items()),
    Key("k", "main_funestra_cycle_version", frozenset({SHIFT})),
    Key(",", "main_funestra_cycle_version_back", frozenset({SHIFT})),
    Key("-", "main_nudge_prev"),
    Key("=", "main_nudge_next"),
    Key("=", "main_nudge_next", frozenset({SHIFT})),
    Key("r", "main_funestra_record_down"),
    Key("r", "main_funestra_record_up", released=True),
    Key("escape", "pause_or_cancel_startup"),
    Key("escape", "relief_omnipause", frozenset({SHIFT})),
    Key("q", "end_session", frozenset({CTRL, ALT})),
    Key("space", "enter_omnipause"),
    Key("return", "voice_accept"),
    Key("enter", "voice_accept"),
    Key("f", "favorites_toggle"),
    Key("b", "broker_panel"),
    Key(";", "genaumacher_save"),
    Key("7", "robot_hand_amplitude_down"),
    Key("9", "robot_hand_amplitude_up"),
    Key("u", "robot_hand_center_down"),
    Key("i", "robot_hand_cycle_shape"),
    Key("o", "robot_hand_center_up"),
    Key("j", "speed_down"),
    Key("l", "speed_up"),
)

FUN_TIME_HOTKEYS: dict[str, str] = {key.hotkey: key.command for key in KEYS}

_WHICH_FUNESTRA = ("portrait_", "landscape_", "main_funestra_", "main_")
_ON_THE_ONE_FUNESTRA = {"genau_trash_flick": "trash"}


def _on_the_one_funestra(command: str) -> str:
    if command in _ON_THE_ONE_FUNESTRA:
        return _ON_THE_ONE_FUNESTRA[command]
    for prefix in _WHICH_FUNESTRA:
        if command.startswith(prefix):
            return command.removeprefix(prefix)
    return command


_MEANINGS = {(key.name, key.held): _on_the_one_funestra(key.command)
             for key in KEYS if not key.released}


def meaning(name: str, held: Iterable[str]) -> str | None:
    return _MEANINGS.get((name, frozenset(held) & {SHIFT, CTRL, ALT}))
