from __future__ import annotations

import math
from collections.abc import Callable

from .funscript import HANDOFF_RAMP_MS
from .robot_hand import travel_cap
from .tcode import POSITION_MAX

_SLOWEST_TRAVEL_PER_SECOND = 100_000 / HANDOFF_RAMP_MS


class Osr2Moves:
    def __init__(self, deliver: Callable[[float, int], bool | None], *,
                 full_travel: float = POSITION_MAX) -> None:
        self._deliver = deliver
        self._full_travel = full_travel
        self._on_the_way = True
        self._could_be_anywhere()

    def _could_be_anywhere(self) -> None:
        self._lowest, self._highest = 0.0, float(self._full_travel)
        self._target = 0.0
        self._sent_at: float | None = None
        self._lasts_s = 0.0

    def send(self, position: float, interval_ms: int, now: float) -> None:
        lowest, highest = self._reach_at(now)
        if self._deliver(position, interval_ms) is False:
            self._could_be_anywhere()
            return
        self._lowest, self._highest = lowest, highest
        self._target, self._sent_at, self._lasts_s = position, now, interval_ms / 1000

    def ms_to_reach(self, position: float, now: float, max_intensity: int) -> int:
        cap = travel_cap(max_intensity)
        if cap is None:
            return 0
        lowest, highest = self._reach_at(now)
        farthest = max(abs(position - lowest), abs(highest - position)) * 100 / self._full_travel
        return math.ceil(farthest * 1000 / max(cap, _SLOWEST_TRAVEL_PER_SECOND))

    def set_off_for_a_motion(self) -> None:
        self._on_the_way = True

    def ms_to_catch_up(self, position: float, now: float, max_intensity: int, *,
                       tick_ms: float) -> int:
        if not self._on_the_way:
            return 0
        needed = self.ms_to_reach(position, now, max_intensity)
        self._on_the_way = needed > tick_ms
        return needed

    def _reach_at(self, now: float) -> tuple[float, float]:
        if self._sent_at is None:
            return self._lowest, self._highest
        done = min(1.0, (now - self._sent_at) / self._lasts_s) if self._lasts_s > 0 else 1.0
        return (self._lowest + (self._target - self._lowest) * done,
                self._highest + (self._target - self._highest) * done)
