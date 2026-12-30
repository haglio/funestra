from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .control_registry import Control, Verb, bind, look_up, pressed_at
from .funestra_verbs import (
    CLEAR_FRAME,
    FORGET_VERSIONS,
    HOLD_IMAGE,
    HOLD_OFF,
    HOLD_ON,
    JUMP_TO_FUNSCRIPT,
    LET_GO,
    LOCK_OFF,
    LOCK_ON,
    NEXT,
    NEXT_FIX,
    NEXT_FUNSCRIPTED,
    NEXT_VERSION,
    PLAY_FILE,
    PLAY_NEXT,
    PREV,
    PREV_FIX,
    PREV_VERSION,
    QUIT,
    RELOAD_PLAYLIST,
    SCRUB_DONE,
    SCRUB_TO,
    SEEK_BACK,
    SEEK_FWD,
    SET_FILL_HEIGHT,
    SET_MAX_INTENSITY,
    SET_PACE,
    SET_SPEED,
    SET_TCODE_ENABLED,
    SET_VOLUME,
    SHOW,
    SHOW_FRAME,
    SPEED_DOWN,
    SPEED_UP,
    TOGGLE_LOCK,
    TRASH,
    scrub_aimed,
    seconds_of,
    version_items,
)
from .funscripts_verb import SET_FUNSCRIPTS_ON
from .playback import Playback
from .playback_rate import RATE_STEP, parse_rate
from .playlist import PlaylistItem, item_from_line

logger = logging.getLogger(__name__)

SEEK_STEP_MS = 10_000


@dataclass
class FunestraControls:
    playback: Playback
    stop_event: threading.Event | None = None
    reload_playlist: Callable[[], None] | None = None
    volume: Any = None
    show: Callable[[str], bool] | None = None
    funscript_jumps: Any = None
    fill_height: Callable[[bool], None] | None = None
    scrub: Any = None
    follow_the_list: Callable[[], None] = lambda: None


Act = Callable[[FunestraControls, str], bool]


def _stepper(step: int) -> Act:
    def act(controls: FunestraControls, value: str) -> bool:
        controls.playback.step(step, pressed_at=pressed_at(value))
        return True
    return act


def _seeker(delta_ms: int) -> Act:
    def act(controls: FunestraControls, _value: str) -> bool:
        controls.playback.seek_by(delta_ms)
        return True
    return act


def _scrub_to(controls: FunestraControls, value: str) -> bool:
    aimed = scrub_aimed(value)
    if aimed is None:
        return False
    ms, video = aimed
    if video == controls.playback.showing:
        controls.scrub.to(ms)
    return True


def _scrub_done(controls: FunestraControls, _value: str) -> bool:
    controls.scrub.let_go()
    return True


def _aimed_at(value: str) -> PlaylistItem | None:
    return item_from_line(value) if value.strip() else None


def _lock_set(locked: bool) -> Act:
    def act(controls: FunestraControls, value: str) -> bool:
        controls.playback.set_locked(locked, aimed_at=_aimed_at(value))
        return True
    return act


def _hold_set(held: bool) -> Act:
    def act(controls: FunestraControls, _value: str) -> bool:
        controls.playback.set_held(held)
        return True
    return act


def _toggle_lock(controls: FunestraControls, value: str) -> bool:
    controls.playback.toggle_lock(aimed_at=_aimed_at(value))
    return True


def _set_volume(controls: FunestraControls, value: str) -> bool:
    level, _, muted_arg = value.partition(" ")
    try:
        volume = int(level)
    except ValueError:
        return False
    controls.volume.set(volume, muted_arg.strip() not in ("", "0"))
    return True


def _show(controls: FunestraControls, value: str) -> bool:
    name, _, item = value.strip().partition(" ")
    if not item:
        return controls.show(name.lower())
    return controls.show(name.lower(), Path(item.strip()))


def _discard(controls: FunestraControls, value: str) -> bool:
    aimed_at = _aimed_at(value)
    controls.playback.discard(None if aimed_at is None else aimed_at.path)
    return True


def _let_go(controls: FunestraControls, _value: str) -> bool:
    controls.playback.let_go()
    return True


def _speed_step(delta: float) -> Act:
    def act(controls: FunestraControls, _value: str) -> bool:
        controls.playback.set_speed(controls.playback.speed + delta)
        return True
    return act


def _set_speed(controls: FunestraControls, value: str) -> bool:
    rate = parse_rate(value)
    if rate is None:
        return False
    controls.playback.set_speed(rate)
    return True


def _play_file(controls: FunestraControls, item: PlaylistItem) -> None:
    controls.playback.play_item(item)
    controls.follow_the_list()


def _play_next(controls: FunestraControls, item: PlaylistItem) -> None:
    controls.playback.play_item_next(item)


def _naming_an_item(play: Callable[[FunestraControls, PlaylistItem], None]) -> Act:
    def act(controls: FunestraControls, value: str) -> bool:
        item = item_from_line(value)
        if item is None:
            return False
        play(controls, item)
        return True
    return act


def _step_version(delta: int) -> Act:
    def act(controls: FunestraControls, value: str) -> bool:
        versions = version_items(value)
        if not versions:
            return False
        controls.playback.step_version(versions, delta)
        return True
    return act


def _forget_versions(controls: FunestraControls, _value: str) -> bool:
    controls.playback.forget_versions()
    return True


def _reload_playlist(controls: FunestraControls, _value: str) -> bool:
    controls.reload_playlist()
    return True


def _quit(controls: FunestraControls, _value: str) -> bool:
    controls.stop_event.set()
    return True


def _set_tcode_enabled(controls: FunestraControls, value: str) -> bool:
    controls.playback.set_tcode_enabled(value.strip() != "0")
    return True


def _set_funscripts_on(controls: FunestraControls, value: str) -> bool:
    controls.playback.set_funscripts_on(value.strip() != "0")
    return True


def _set_fill_height(controls: FunestraControls, value: str) -> bool:
    controls.fill_height(value.strip() != "0")
    return True


def _set_max_intensity(controls: FunestraControls, value: str) -> bool:
    try:
        controls.playback.set_max_intensity(int(value))
    except ValueError:
        return False
    return True


def _set_clip_seconds(controls: FunestraControls, value: str) -> bool:
    seconds = seconds_of(value)
    if seconds is None:
        return False
    controls.playback.set_clip_seconds(seconds)
    return True


def _hold_image(controls: FunestraControls, value: str) -> bool:
    seconds = seconds_of(value)
    if seconds is None:
        return False
    controls.playback.hold_image_for(seconds)
    return True


def _fix_stepper(steps: int):
    def step(controls: FunestraControls, _value: str) -> bool:
        controls.playback.step_fix(steps)
        return True
    return step


def _show_frame(controls: FunestraControls, value: str) -> bool:
    if not value.strip():
        return False
    frame = Path(value.strip())
    if frame.is_file():
        controls.playback.show_frame(frame)
    return True


def _clear_frame(controls: FunestraControls, _value: str) -> bool:
    controls.playback.clear_frame()
    return True


def _jump_to_funscript(controls: FunestraControls, _value: str) -> bool:
    controls.funscript_jumps.jump_to_funscript()
    return True


def _next_funscripted(controls: FunestraControls, _value: str) -> bool:
    controls.funscript_jumps.next_funscripted()
    return True


CONTROLS: tuple[Control, ...] = (
    Control(
        name="playlist_position",
        verbs=(Verb(NEXT, _stepper(1), may_name_its_item=True),
               Verb(PREV, _stepper(-1), may_name_its_item=True)),
    ),
    Control(
        name="playhead",
        verbs=(Verb(SEEK_FWD, _seeker(SEEK_STEP_MS)), Verb(SEEK_BACK, _seeker(-SEEK_STEP_MS))),
    ),
    Control(
        name="scrub",
        needs=("scrub",),
        verbs=(Verb(SCRUB_TO, _scrub_to, takes_a_value=True), Verb(SCRUB_DONE, _scrub_done)),
    ),
    Control(
        name="lock",
        verbs=(Verb(TOGGLE_LOCK, _toggle_lock, may_name_its_item=True),
               Verb(LOCK_ON, _lock_set(True), may_name_its_item=True),
               Verb(LOCK_OFF, _lock_set(False), may_name_its_item=True)),
    ),
    Control(name="hold", verbs=(Verb(HOLD_ON, _hold_set(True)), Verb(HOLD_OFF, _hold_set(False)))),
    Control(name="clip", verbs=(Verb(TRASH, _discard, may_name_its_item=True),
                                Verb(LET_GO, _let_go))),
    Control(
        name="version",
        verbs=(
            Verb(NEXT_VERSION, _step_version(1), takes_a_value=True),
            Verb(PREV_VERSION, _step_version(-1), takes_a_value=True),
            Verb(FORGET_VERSIONS, _forget_versions),
        ),
    ),
    Control(
        name="speed",
        verbs=(
            Verb(SPEED_UP, _speed_step(RATE_STEP)),
            Verb(SPEED_DOWN, _speed_step(-RATE_STEP)),
            Verb(SET_SPEED, _set_speed, takes_a_value=True),
        ),
    ),
    Control(
        name="playing_file",
        verbs=(
            Verb(PLAY_FILE, _naming_an_item(_play_file), takes_a_value=True),
            Verb(PLAY_NEXT, _naming_an_item(_play_next), takes_a_value=True),
        ),
    ),
    Control(
        name="funscript_jump",
        needs=("funscript_jumps",),
        verbs=(Verb(JUMP_TO_FUNSCRIPT, _jump_to_funscript),
               Verb(NEXT_FUNSCRIPTED, _next_funscripted)),
    ),
    Control(name="clip_seconds", verbs=(Verb(SET_PACE, _set_clip_seconds, takes_a_value=True),
                                        Verb(HOLD_IMAGE, _hold_image, takes_a_value=True))),
    Control(name="fix", verbs=(Verb(NEXT_FIX, _fix_stepper(1)), Verb(PREV_FIX, _fix_stepper(-1)))),
    Control(
        name="frame",
        verbs=(Verb(SHOW_FRAME, _show_frame, takes_a_value=True),
               Verb(CLEAR_FRAME, _clear_frame)),
    ),
    Control(
        name="device",
        verbs=(Verb(SET_TCODE_ENABLED, _set_tcode_enabled, takes_a_value=True),
               Verb(SET_FUNSCRIPTS_ON, _set_funscripts_on, takes_a_value=True),
               Verb(SET_MAX_INTENSITY, _set_max_intensity, takes_a_value=True)),
    ),
    Control(
        name="fill",
        needs=("fill_height",),
        verbs=(Verb(SET_FILL_HEIGHT, _set_fill_height, takes_a_value=True),),
    ),
    Control(
        name="volume",
        needs=("volume",),
        verbs=(Verb(SET_VOLUME, _set_volume, takes_a_value=True),),
    ),
    Control(
        name="showing",
        needs=("show",),
        verbs=(Verb(SHOW, _show, takes_a_value=True),),
    ),
    Control(
        name="playlist",
        needs=("reload_playlist",),
        verbs=(Verb(RELOAD_PLAYLIST, _reload_playlist),),
    ),
    Control(name="quit", needs=("stop_event",), verbs=(Verb(QUIT, _quit),)),
)


VERBS = bind(CONTROLS)


def apply_command(command: str, controls: FunestraControls) -> bool:
    handled = look_up(command, VERBS, controls)
    if not handled:
        logger.warning("Unhandled command: %s", command.strip())
    return handled
