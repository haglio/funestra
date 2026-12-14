from __future__ import annotations

from dataclasses import dataclass

from .genau_controls import AMP, CENTER, CYCLE_SHAPE, LEARNED_ON, ROBOT_HAND_OFF, SPEED
from .osr2_visualizer import DriveHud
from .robot_hand import RobotHandState, WaveformShape

_OPENS = RobotHandState()
_SHAPES = [shape.value for shape in WaveformShape]


@dataclass(frozen=True)
class RobotHandSettings:
    speed: int = _OPENS.speed
    amplitude: int = _OPENS.amplitude
    center: int = _OPENS.center
    waveform: str = _OPENS.shape.value
    learned: bool = False
    off: bool = False

    @classmethod
    def heard(cls, drive: DriveHud, *, learned: bool, off: bool) -> RobotHandSettings:
        return cls(speed=drive.speed, amplitude=drive.amplitude, center=drive.center,
                   waveform=drive.shape, learned=learned, off=off)


def lines_putting_back(settings: RobotHandSettings) -> list[str]:
    lines = [f"{keyword} {value}" for keyword, value, opens_at in (
        (SPEED, settings.speed, _OPENS.speed),
        (AMP, settings.amplitude, _OPENS.amplitude),
        (CENTER, settings.center, _OPENS.center),
    ) if value != opens_at]
    lines += _cycles_to(settings.waveform)
    if settings.off:
        lines.append(ROBOT_HAND_OFF)
    elif settings.learned:
        lines.append(LEARNED_ON)
    return lines


def _cycles_to(waveform: str) -> list[str]:
    if waveform not in _SHAPES:
        return []
    return [CYCLE_SHAPE] * ((_SHAPES.index(waveform) - _SHAPES.index(_OPENS.shape.value)) % len(_SHAPES))
