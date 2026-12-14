from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from funestra.main_hud import OSR2_CONTROL_BUTTONS, OSR2_DRIVING, OSR2_PARKED
from funestra.said_to_the_osr2 import OSR2_SAID
from funestra.spoken_tens import SPOKEN_ONES, SPOKEN_TEN_TO_NINETEEN, SPOKEN_TENS

QUIT = "quit"
PAUSE = "pause"
PLAY = "play"
RELIEF = "relief_omnipause"
REFERENCE = "help_reference"
REFERENCE_CLOSE = "help_reference_close"
MIC_OFF = "voice_off"
PARK = OSR2_CONTROL_BUTTONS[OSR2_PARKED]
UNPARK = OSR2_CONTROL_BUTTONS[OSR2_DRIVING]

_ROBOT_HAND = "robot_hand_"
SPEED_UP = f"{_ROBOT_HAND}speed_up"
SPEED_DOWN = f"{_ROBOT_HAND}speed_down"
AMP_UP = f"{_ROBOT_HAND}amplitude_up"
AMP_DOWN = f"{_ROBOT_HAND}amplitude_down"
CENTER_UP = f"{_ROBOT_HAND}center_up"
CENTER_DOWN = f"{_ROBOT_HAND}center_down"
NEXT_SHAPE = f"{_ROBOT_HAND}cycle_shape"
PREVIOUS_SHAPE = f"{_ROBOT_HAND}cycle_shape_prev"
HUMAN_INSPIRED = f"{_ROBOT_HAND}toggle_learned"
HUMAN_INSPIRED_ON = f"{_ROBOT_HAND}learned_on"
HUMAN_INSPIRED_OFF = f"{_ROBOT_HAND}learned_off"
FUNSCRIPTS_ON = "funscripts_on"
FUNSCRIPTS_OFF = "funscripts_off"

GENAU_SAID_WHEN_NOT_HEARD = "go now"
GENAU_SAID = ("genau", GENAU_SAID_WHEN_NOT_HEARD)
GERMAN = "de"
GENAU = "genau_activate"
KINO = "kino_activate"
PREVIOUS_FLICK = "genau_prev_flick"
NEXT_FLICK = "genau_next_flick"
LOCK_FLICK = "main_lock_on"
UNLOCK_FLICK = "main_lock_off"
SAVE_FLICK = "genaumacher_save"
_FLICK_SECONDS = "genau_flick_seconds_"
_MOST_FLICK_SECONDS = 60

AMP, CENTER = "amp", "center"
_EXTREMES = {"min": 0, "max": 100}

_SAID: dict[str, str] = {}


def _say(verb: str, *phrases: str) -> None:
    for phrase in phrases:
        taken = _SAID.setdefault(phrase, verb)
        if taken != verb:
            raise RuntimeError(f"“{phrase}” already means {taken}, cannot also mean {verb}")


def level_command(bar: str) -> str:
    return f"{_ROBOT_HAND}{bar}"


def said_in(phrase: str) -> str | None:
    return GERMAN if any(said in phrase for said in GENAU_SAID) else None


def level_verb(bar: str, value: int) -> str:
    return f"{level_command(bar)}_{value}"


def level_words_shown(bar: str) -> tuple[str, ...]:
    return (*(f"{extreme} {bar}" for extreme in _EXTREMES), f"{bar} 0–100")


def level_said(verb: str, *, bars: tuple[str, ...] = (AMP, CENTER)) -> tuple[str, int] | None:
    bar, _, value = verb.removeprefix(_ROBOT_HAND).rpartition("_")
    if verb.startswith(_ROBOT_HAND) and bar in bars and value.isdigit():
        return bar, int(value)
    return None


_say(QUIT, "quit")
_say(PAUSE, "pause", "omni pause")
_say(PLAY, "play", "resume", "un pause", "omni play")
_say(RELIEF, "stop", "relief omni pause")
for _word in ("help", "reference", "hot keys", "voice commands"):
    _say(REFERENCE, _word)
    _say(REFERENCE_CLOSE, f"close {_word}")
_say(MIC_OFF, "mic off", "voice off")

_say(PARK, "park", "park it")
_say(UNPARK, "un park")
for _osr2 in OSR2_SAID:
    _say(PARK, f"{_osr2} control off")
    _say(UNPARK, f"{_osr2} control on")

_say(AMP_UP, "amp up")
_say(AMP_DOWN, "amp down")
_say(CENTER_UP, "center up")
_say(CENTER_DOWN, "center down")
_say(NEXT_SHAPE, "next shape")
_say(PREVIOUS_SHAPE, "previous shape")
_say(HUMAN_INSPIRED, "human inspired")
_say(HUMAN_INSPIRED_ON, "human inspired on", "h i on")
_say(HUMAN_INSPIRED_OFF, "human inspired off", "h i off")
for _bar in (AMP, CENTER):
    for _word, _value in SPOKEN_TENS.items():
        _say(level_verb(_bar, _value), f"{_bar} {_word}")
    for _extreme, _value in _EXTREMES.items():
        _say(level_verb(_bar, _value), f"{_extreme} {_bar}")

_say(GENAU, *(phrase for said in GENAU_SAID for phrase in (said, f"{said} mode")))
_say(KINO, "kino", "kino mode")

SAID_TO_EITHER_APP: Mapping[str, str] = MappingProxyType(_SAID)

FUNSCRIPTS_SAID: Mapping[str, str] = MappingProxyType({
    "fun scripts on": FUNSCRIPTS_ON,
    "fun script on": FUNSCRIPTS_ON,
    "fun scripts off": FUNSCRIPTS_OFF,
    "fun script off": FUNSCRIPTS_OFF,
})


def _spoken_seconds() -> dict[str, int]:
    seconds = {**SPOKEN_ONES, **SPOKEN_TEN_TO_NINETEEN}
    for tens_word, tens in SPOKEN_TENS.items():
        if not 20 <= tens <= _MOST_FLICK_SECONDS:
            continue
        seconds[tens_word] = tens
        if tens < _MOST_FLICK_SECONDS:
            seconds.update({f"{tens_word} {ones_word}": tens + ones
                            for ones_word, ones in SPOKEN_ONES.items()})
    return seconds


def flick_seconds_verb(seconds: int) -> str:
    return f"{_FLICK_SECONDS}{seconds}"


def flick_seconds_said(verb: str) -> int | None:
    seconds = verb.removeprefix(_FLICK_SECONDS)
    return int(seconds) if seconds != verb and seconds.isdigit() else None


def said_to_genau(flick: str) -> Mapping[str, str]:
    return MappingProxyType({
        f"previous {flick}": PREVIOUS_FLICK,
        f"next {flick}": NEXT_FLICK,
        f"lock {flick}": LOCK_FLICK,
        f"unlock {flick}": UNLOCK_FLICK,
        f"save {flick}": SAVE_FLICK,
        **{f"{flick} seconds {word}": flick_seconds_verb(seconds)
           for word, seconds in _spoken_seconds().items()},
    })
