from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from funestra.spoken_tens import SPOKEN_TENS

_ASKED_SPEED = "speed_"
ASKED_FASTER, ASKED_SLOWER = f"{_ASKED_SPEED}up", f"{_ASKED_SPEED}down"
ASKED_SLOWEST, ASKED_FASTEST = f"{_ASKED_SPEED}min", f"{_ASKED_SPEED}max"


def speed_at(percent: int) -> str:
    return f"{_ASKED_SPEED}{percent}"


def speed_percent(asked: str) -> int | None:
    if not asked.startswith(_ASKED_SPEED):
        return None
    number = asked.removeprefix(_ASKED_SPEED)
    return int(number) if number.isdigit() else None


SPEEDS_SAID: Mapping[str, str] = MappingProxyType({
    "speed up": ASKED_FASTER,
    "speed down": ASKED_SLOWER,
    "slow down": ASKED_SLOWER,
    **{f"speed {word}": speed_at(percent) for word, percent in SPOKEN_TENS.items()},
})
