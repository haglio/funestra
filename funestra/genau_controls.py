from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .control_registry import Control, Verb, bind, look_up, pressed_at
from .device_walk import RoomHold
from .flag import Flag
from .flick_advance import (
    FlickAdvanceState,
    adjust_interval,
    set_interval,
)
from .flick_flip import FlickFlip
from .flick_frame_rates import FlickFrameRates
from .flick_scrub_by_the_host import FlickScrubByTheHost
from .funestra_verbs import (
    LOCK_OFF,
    LOCK_ON,
    NEXT,
    PLAY_FILE,
    PREV,
    QUIT,
    SCRUB_DONE,
    SCRUB_TO,
    SET_MAX_INTENSITY,
    SET_TCODE_ENABLED,
    SET_VOLUME,
    SPEED_DOWN,
    SPEED_UP,
    TOGGLE_LOCK,
    TRASH,
    scrub_aimed,
)
from .hand_motion import (
    HandMotion,
    choose_human_inspired,
    choose_the_waveform,
    turn_the_robot_hand_off,
    ways_the_hand_moves,
)
from .learned_motion import LearnedMotionState
from .main_hud import OSR2_PARKED, OSR2_RETRACTED
from .playlist import item_from_line
from .robot_hand import (
    AMPLITUDE_STEP,
    CENTER_STEP,
    SPEED_STEP,
    RobotHandState,
    adjust_amplitude,
    adjust_center,
    adjust_speed,
    cycle_shape,
    set_amplitude,
    set_center,
    set_max_intensity,
    set_speed,
)
from .robot_hand_beat import BeatEngine

logger = logging.getLogger(__name__)


@dataclass
class GenauControls:
    engine: BeatEngine
    paused: Flag
    step_flick: Callable[..., None]
    condemn_flick: Callable[..., object] | None = None
    robot_hand: RobotHandState | None = None
    learned_motion_state: LearnedMotionState | None = None
    flick_advance_state: FlickAdvanceState | None = None
    stop_event: threading.Event | None = None
    hud: Flag | None = None
    tcode_enabled: Flag = field(default_factory=lambda: Flag(on=True))
    set_volume: Callable[[int, bool], None] | None = None
    reorder_flicks: Callable[[bool], None] | None = None
    keep_shapes: Callable[[bool, bool], None] | None = None
    play_file: Callable[[Path], None] | None = None
    flick_flip: FlickFlip = field(default_factory=FlickFlip)
    flick_frame_rates: FlickFrameRates = field(default_factory=FlickFrameRates)
    plays_without_the_osr2: Flag = field(default_factory=Flag)
    app_hold: RoomHold = field(default_factory=RoomHold)
    scrubbed_by_the_host: FlickScrubByTheHost = field(default_factory=FlickScrubByTheHost)

    @property
    def hand_motion(self) -> HandMotion:
        return HandMotion(self.robot_hand, ways_the_hand_moves(self.learned_motion_state))


Act = Callable[[GenauControls, str], bool]

FLICK_SECONDS = "FLICK_SECONDS"
FLICK_SECONDS_DOWN = "FLICK_SECONDS_DOWN"
FLICK_SECONDS_UP = "FLICK_SECONDS_UP"
FLIP_ENDS = "FLIP_ENDS"
PAUSE = "PAUSE"
RESUME = "RESUME"
PLAY_WITHOUT_THE_OSR2 = "PLAY_WITHOUT_THE_OSR2"
SPEED = "SPEED"
AMPLITUDE_DOWN = "AMPLITUDE_DOWN"
AMPLITUDE_UP = "AMPLITUDE_UP"
AMP = "AMP"
CENTER_DOWN = "CENTER_DOWN"
CENTER_UP = "CENTER_UP"
CENTER = "CENTER"
CYCLE_SHAPE = "CYCLE_SHAPE"
CYCLE_SHAPE_PREV = "CYCLE_SHAPE_PREV"
TOGGLE_LEARNED = "TOGGLE_LEARNED"
LEARNED_ON = "LEARNED_ON"
LEARNED_OFF = "LEARNED_OFF"
ROBOT_HAND_OFF = "ROBOT_HAND_OFF"


def _stepper(step: int) -> Act:
    def act(controls: GenauControls, _value: str) -> bool:
        adjust_speed(controls.robot_hand, step)
        return True
    return act


def _amplitude_step(step: int) -> Act:
    def act(controls: GenauControls, _value: str) -> bool:
        adjust_amplitude(controls.robot_hand, step)
        return True
    return act


def _center_step(step: int) -> Act:
    def act(controls: GenauControls, _value: str) -> bool:
        adjust_center(controls.robot_hand, step)
        return True
    return act


def _shape_step(step: int) -> Act:
    def act(controls: GenauControls, _value: str) -> bool:
        cycle_shape(controls.robot_hand, step)
        return True
    return act


def _number_setter(setter) -> Act:
    def act(controls: GenauControls, value: str) -> bool:
        try:
            number = int(value)
        except ValueError:
            return False
        setter(controls.robot_hand, number)
        return True
    return act


def _learned_toggled(controls: GenauControls, _value: str) -> bool:
    if controls.learned_motion_state.active:
        return _learned_off(controls, _value)
    return _learned_on(controls, _value)


def _choosing(choose) -> Act:
    def act(controls: GenauControls, _value: str) -> bool:
        choose(controls.robot_hand, controls.learned_motion_state)
        return True
    return act


_learned_on = _choosing(choose_human_inspired)
_learned_off = _choosing(choose_the_waveform)


def _lock_toggled(controls: GenauControls, _value: str) -> bool:
    controls.flick_advance_state.locked = not controls.flick_advance_state.locked
    return True


def _lock_set(locked: bool) -> Act:
    def act(controls: GenauControls, _value: str) -> bool:
        controls.flick_advance_state.locked = locked
        return True
    return act


def _interval_step(step: int) -> Act:
    def act(controls: GenauControls, _value: str) -> bool:
        adjust_interval(controls.flick_advance_state, step)
        return True
    return act


def _interval_named(controls: GenauControls, value: str) -> bool:
    try:
        seconds = int(value)
    except ValueError:
        return False
    set_interval(controls.flick_advance_state, seconds)
    return True


def _quit(controls: GenauControls, _value: str) -> bool:
    controls.stop_event.set()
    return True


def _step_flick(step: int) -> Act:
    def act(controls: GenauControls, value: str) -> bool:
        controls.step_flick(step, pressed_at=pressed_at(value))
        return True
    return act


def _condemn(controls: GenauControls, value: str) -> bool:
    aimed_at = item_from_line(value) if value.strip() else None
    if aimed_at is None:
        controls.condemn_flick()
    else:
        controls.condemn_flick(aimed_at.path)
    return True


def _play_file(controls: GenauControls, value: str) -> bool:
    item = item_from_line(value)
    if item is None or not item.path.is_file():
        return False
    controls.play_file(item.path)
    return True


def _scrub_to(controls: GenauControls, value: str) -> bool:
    aimed = scrub_aimed(value)
    if aimed is None:
        return False
    controls.scrubbed_by_the_host.to(*aimed)
    return True


def _scrub_done(controls: GenauControls, _value: str) -> bool:
    controls.scrubbed_by_the_host.let_go()
    return True


def _flip_ends(controls: GenauControls, _value: str) -> bool:
    controls.flick_flip.toggle()
    return True


def _reorder(recent: bool) -> Act:
    def act(controls: GenauControls, _value: str) -> bool:
        controls.reorder_flicks(recent)
        return True
    return act


_SHAPE_WORDS = frozenset({"vr", "flat"})


def _keep_shapes(controls: GenauControls, value: str) -> bool:
    said = set(value.lower().split())
    if not said <= _SHAPE_WORDS:
        return False
    controls.keep_shapes("vr" in said, "flat" in said)
    return True


def _playing(playing: bool) -> Act:
    def act(controls: GenauControls, _value: str) -> bool:
        controls.paused.on = not playing
        if controls.robot_hand is not None:
            controls.robot_hand.playing = playing
        return True
    return act


def _held(control: str) -> Act:
    def act(controls: GenauControls, _value: str) -> bool:
        controls.app_hold.held = control
        return True
    return act


def _tcode_enabled(controls: GenauControls, value: str) -> bool:
    controls.tcode_enabled.on = value.strip() != "0"
    return True


def _plays_without_the_osr2(controls: GenauControls, value: str) -> bool:
    controls.plays_without_the_osr2.on = value.strip() != "0"
    return True


def _flag_set(name: str, value: bool) -> Act:
    def act(controls: GenauControls, _value: str) -> bool:
        getattr(controls, name).on = value
        return True
    return act


def _volume_shown(controls: GenauControls, value: str) -> bool:
    said = value.split()
    try:
        level = int(said[0])
        muted = bool(int(said[1])) if len(said) > 1 else False
    except (IndexError, ValueError):
        return False
    controls.set_volume(level, muted)
    return True


CONTROLS: tuple[Control, ...] = (
    Control(
        name="speed",
        needs=("robot_hand",),
        verbs=(
            Verb(SPEED_DOWN, _stepper(-SPEED_STEP)),
            Verb(SPEED_UP, _stepper(SPEED_STEP)),
            Verb(SPEED, _number_setter(set_speed), takes_a_value=True),
        ),
    ),
    Control(
        name="amplitude",
        needs=("robot_hand",),
        verbs=(
            Verb(AMPLITUDE_DOWN, _amplitude_step(-AMPLITUDE_STEP)),
            Verb(AMPLITUDE_UP, _amplitude_step(AMPLITUDE_STEP)),
            Verb(AMP, _number_setter(set_amplitude), takes_a_value=True),
        ),
    ),
    Control(
        name="center",
        needs=("robot_hand",),
        verbs=(
            Verb(CENTER_DOWN, _center_step(-CENTER_STEP)),
            Verb(CENTER_UP, _center_step(CENTER_STEP)),
            Verb(CENTER, _number_setter(set_center), takes_a_value=True),
        ),
    ),
    Control(
        name="max_intensity",
        needs=("robot_hand",),
        verbs=(Verb(SET_MAX_INTENSITY, _number_setter(set_max_intensity), takes_a_value=True),),
    ),
    Control(
        name="shape",
        needs=("robot_hand",),
        verbs=(
            Verb(CYCLE_SHAPE, _shape_step(1)),
            Verb(CYCLE_SHAPE_PREV, _shape_step(-1)),
        ),
    ),
    Control(
        name="learned",
        needs=("learned_motion_state", "robot_hand"),
        verbs=(
            Verb(TOGGLE_LEARNED, _learned_toggled),
            Verb(LEARNED_ON, _learned_on),
            Verb(LEARNED_OFF, _learned_off),
            Verb(ROBOT_HAND_OFF, _choosing(turn_the_robot_hand_off)),
        ),
    ),
    Control(
        name="lock",
        needs=("flick_advance_state",),
        verbs=(
            Verb(TOGGLE_LOCK, _lock_toggled),
            Verb(LOCK_ON, _lock_set(True)),
            Verb(LOCK_OFF, _lock_set(False)),
        ),
    ),
    Control(
        name="flick_seconds",
        needs=("flick_advance_state",),
        verbs=(
            Verb(FLICK_SECONDS_DOWN, _interval_step(-1)),
            Verb(FLICK_SECONDS_UP, _interval_step(1)),
            Verb(FLICK_SECONDS, _interval_named, takes_a_value=True),
        ),
    ),
    Control(
        name="quit",
        needs=("stop_event",),
        verbs=(Verb(QUIT, _quit),),
    ),
    Control(
        name="flick",
        verbs=(Verb(PREV, _step_flick(-1), may_name_its_item=True),
               Verb(NEXT, _step_flick(1), may_name_its_item=True)),
    ),
    Control(
        name="condemn",
        needs=("condemn_flick",),
        verbs=(Verb(TRASH, _condemn, may_name_its_item=True),),
    ),
    Control(
        name="play_file",
        needs=("play_file",),
        verbs=(Verb(PLAY_FILE, _play_file, takes_a_value=True),),
    ),
    Control(
        name="scrub",
        verbs=(Verb(SCRUB_TO, _scrub_to, takes_a_value=True), Verb(SCRUB_DONE, _scrub_done)),
    ),
    Control(
        name="flip_ends",
        verbs=(Verb(FLIP_ENDS, _flip_ends),),
    ),
    Control(
        name="browse_order",
        needs=("reorder_flicks",),
        verbs=(Verb("LATEST", _reorder(True)), Verb("SHUFFLE", _reorder(False))),
    ),
    Control(
        name="shapes",
        needs=("keep_shapes",),
        verbs=(Verb("SHAPES", _keep_shapes, takes_a_value=True),),
    ),
    Control(
        name="pause",
        verbs=(Verb(PAUSE, _playing(False)), Verb(RESUME, _playing(True))),
    ),
    Control(
        name="hold",
        verbs=(Verb("PARK", _held(OSR2_PARKED)),
               Verb("RETRACT", _held(OSR2_RETRACTED))),
    ),
    Control(
        name="tcode",
        verbs=(Verb(SET_TCODE_ENABLED, _tcode_enabled, takes_a_value=True),),
    ),
    Control(
        name="without_the_osr2",
        verbs=(Verb(PLAY_WITHOUT_THE_OSR2, _plays_without_the_osr2, takes_a_value=True),),
    ),
    Control(
        name="hud",
        needs=("hud",),
        verbs=(
            Verb("HUD_ON", _flag_set("hud", True)),
            Verb("HUD_OFF", _flag_set("hud", False)),
        ),
    ),
    Control(
        name="volume",
        needs=("set_volume",),
        verbs=(Verb(SET_VOLUME, _volume_shown, takes_a_value=True),),
    ),
)


VERBS = bind(CONTROLS)


def apply_runtime_command(command, controls: GenauControls) -> None:
    if not look_up(command, VERBS, controls):
        logger.warning("Unhandled command: %s", str(command).strip())
