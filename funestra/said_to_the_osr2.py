from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from funestra.spoken_tens import SPOKEN_TENS

OSR2_SAID = ("osr two", "o s r two", "oh es are two")
SPEED_UP, SPEED_DOWN = "speed_up", "speed_down"
_AT = "speed_"


def speed_at(percent: int) -> str:
    return f"{_AT}{percent}"


def speed_percent(verb: str) -> int | None:
    number = verb.removeprefix(_AT)
    return int(number) if number.isdigit() else None


_SPEEDS = {
    "speed up": SPEED_UP,
    "speed down": SPEED_DOWN,
    "slow down": SPEED_DOWN,
    "min speed": speed_at(0),
    "max speed": speed_at(100),
    **{f"speed {word}": speed_at(percent) for word, percent in SPOKEN_TENS.items()},
}

SAID_TO_THE_OSR2: Mapping[str, str] = MappingProxyType({
    f"{name} {said}": verb
    for name in (*OSR2_SAID, "robot hand") for said, verb in _SPEEDS.items()
})
