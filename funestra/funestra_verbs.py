from __future__ import annotations

import math
from collections.abc import Sequence
from pathlib import Path
from types import MappingProxyType

from . import speeds_said
from .modes import MainMode
from .playlist import PlaylistItem, item_from_line, item_line

NEXT = "NEXT"
PREV = "PREV"
RELOAD_PLAYLIST = "RELOAD_PLAYLIST"

TOGGLE_LOCK = "TOGGLE_LOCK"
LOCK_ON = "LOCK_ON"
LOCK_OFF = "LOCK_OFF"
LOCK_PRESSED = "LOCK_PRESSED"
HOLD_ON = "HOLD_ON"
HOLD_OFF = "HOLD_OFF"
TRASH = "TRASH"
LET_GO = "LET_GO"
PLAY_FILE = "PLAY_FILE"
PLAY_NEXT = "PLAY_NEXT"

SEEK_FWD = "SEEK_FWD"
SEEK_BACK = "SEEK_BACK"
SCRUB_TO = "SCRUB_TO"
SCRUB_DONE = "SCRUB_DONE"
SPEED_UP = "SPEED_UP"
SPEED_DOWN = "SPEED_DOWN"
SET_SPEED = "SET_SPEED"

JUMP_TO_FUNSCRIPT = "JUMP_TO_FUNSCRIPT"
NEXT_FUNSCRIPTED = "NEXT_FUNSCRIPTED"

SET_VOLUME = "SET_VOLUME"
SET_TCODE_ENABLED = "SET_TCODE_ENABLED"
SET_MAX_INTENSITY = "SET_MAX_INTENSITY"
SET_FILL_HEIGHT = "SET_FILL_HEIGHT"


SET_PACE = "SET_PACE"

HOLD_IMAGE = "HOLD_IMAGE"

NEXT_FIX = "NEXT_FIX"
PREV_FIX = "PREV_FIX"

SHOW_FRAME = "SHOW_FRAME"
CLEAR_FRAME = "CLEAR_FRAME"

SHOW = "SHOW"

NEXT_VERSION = "NEXT_VERSION"
PREV_VERSION = "PREV_VERSION"
FORGET_VERSIONS = "FORGET_VERSIONS"
_VERSIONS_SEPARATOR = "|"

QUIT = "QUIT"


def play_file(item: PlaylistItem) -> str:
    return f"{PLAY_FILE} {item_line(item)}"


def play_next(item: PlaylistItem) -> str:
    return f"{PLAY_NEXT} {item_line(item)}"


def show(mode: MainMode) -> str:
    return f"{SHOW} {mode}"


def show_genau(flick: Path | None = None) -> str:
    return " ".join([show(MainMode.GENAU), *([] if flick is None else [str(flick)])])


def set_fill_height(on: bool) -> str:
    return f"{SET_FILL_HEIGHT} {int(on)}"


def set_speed(rate: float) -> str:
    return f"{SET_SPEED} {rate:g}"


PLAYBACK_RATE_STEPS = MappingProxyType({
    speeds_said.ASKED_SLOWER: SPEED_DOWN,
    speeds_said.ASKED_FASTER: SPEED_UP,
    speeds_said.ASKED_SLOWEST: f"{SET_SPEED} min",
    speeds_said.ASKED_FASTEST: f"{SET_SPEED} max",
})


def rate_at_percent(value: str) -> str | None:
    try:
        percent = int(value)
    except ValueError:
        return None
    return set_speed(percent / 100)


def playback_rate(action: str) -> str | None:
    if action in PLAYBACK_RATE_STEPS:
        return PLAYBACK_RATE_STEPS[action]
    percent = speeds_said.speed_percent(action)
    return None if percent is None else rate_at_percent(str(percent))


def set_volume(volume: int, *, muted: bool) -> str:
    return f"{SET_VOLUME} {volume} {int(muted)}"


def scrub_to(ms: float, video: str | Path) -> str:
    return f"{SCRUB_TO} {round(ms)} {video}"


def scrub_aimed(value: str) -> tuple[float, Path] | None:
    moment, _, video = value.strip().partition(" ")
    try:
        ms = float(moment)
    except ValueError:
        return None
    return (ms, Path(video)) if math.isfinite(ms) and video else None


def seconds_of(value: str) -> float | None:
    try:
        seconds = float(value)
    except ValueError:
        return None
    return seconds if math.isfinite(seconds) and seconds >= 0 else None


def step_version(delta: int, versions: Sequence[str | Path | PlaylistItem]) -> str:
    verb = NEXT_VERSION if delta >= 0 else PREV_VERSION
    return f"{verb} {_VERSIONS_SEPARATOR.join(_version_line(version) for version in versions)}"


def _version_line(version: str | Path | PlaylistItem) -> str:
    return item_line(version) if isinstance(version, PlaylistItem) else str(version)


def version_items(value: str) -> list[PlaylistItem]:
    items = (item_from_line(part) for part in value.split(_VERSIONS_SEPARATOR))
    return [item for item in items if item is not None]
