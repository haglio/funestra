from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from pathlib import Path

from .genau_status import FlickMoment

TOLD_EVERY_S = 0.1
SPEED_MEASURED_OVER_S = 0.5


@dataclass(frozen=True)
class _Looked:
    index: int
    at: float
    frames_on_from_the_first: int


class FlickMomentMeter:
    def __init__(self) -> None:
        self._flick: Path | None = None
        self._looks: deque[_Looked] = deque()
        self._told: FlickMoment | None = None

    def moment(self, flick: Path | None, index: int | None, count: int,
               frames_per_second: float, now: float) -> FlickMoment | None:
        if flick is None or index is None or not count:
            self._flick, self._told = None, None
            self._looks.clear()
            return None
        if flick != self._flick:
            self._flick = flick
            self._looks.clear()
        if self._looks and now - self._looks[-1].at < TOLD_EVERY_S:
            return self._told
        self._look(index, count, now)
        first, last = self._looks[0], self._looks[-1]
        speed = 0.0 if last.at <= first.at else (
            (last.frames_on_from_the_first - first.frames_on_from_the_first)
            / (last.at - first.at) / frames_per_second)
        self._told = FlickMoment(position_ms=round(index * 1000 / frames_per_second),
                                 speed=speed, read_at=now)
        return self._told

    def _look(self, index: int, count: int, now: float) -> None:
        on = 0
        if self._looks:
            before = self._looks[-1]
            on = before.frames_on_from_the_first + (index - before.index + count // 2) % count - count // 2
        self._looks.append(_Looked(index, now, on))
        while self._looks[0].at < now - SPEED_MEASURED_OVER_S:
            self._looks.popleft()
