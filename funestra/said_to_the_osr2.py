from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from funestra.spoken_tens import SPOKEN_TENS

OSR2_SAID = ("osr two", "o s r two", "oh es are two")


@dataclass(frozen=True)
class Osr2Speed:
    step: int = 0
    percent: int | None = None


FASTER = Osr2Speed(step=1)
SLOWER = Osr2Speed(step=-1)

_SPEEDS = {
    "speed up": FASTER,
    "speed down": SLOWER,
    "slow down": SLOWER,
    "min speed": Osr2Speed(percent=0),
    "max speed": Osr2Speed(percent=100),
    **{f"speed {word}": Osr2Speed(percent=percent) for word, percent in SPOKEN_TENS.items()},
}

SAID_TO_THE_OSR2: Mapping[str, Osr2Speed] = MappingProxyType({
    f"{name} {said}": speed
    for name in (*OSR2_SAID, "robot hand") for said, speed in _SPEEDS.items()
})
