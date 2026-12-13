from __future__ import annotations

from funestra.tcode import POSITION_MAX


class FakeOsr2:
    def __init__(self, *, standing_at: float = 0.0, hears: bool = True) -> None:
        self.hears = hears
        self.fastest = 0.0
        self._from = self._to = standing_at
        self._started = 0.0
        self._lasts_s = 0.0
        self._clock = 0.0

    def at(self, now: float) -> FakeOsr2:
        self._clock = now
        return self

    @property
    def height(self) -> float:
        if self._clock >= self._started + self._lasts_s:
            return self._to
        done = (self._clock - self._started) / self._lasts_s
        return self._from + (self._to - self._from) * done

    def want(self, wanted: bool) -> None:
        pass

    def send(self, command: str) -> bool:
        if not self.hears:
            return False
        position, interval_ms = command.removeprefix("L0").split("I")
        self._from, self._started = self.height, self._clock
        self._to = int(position) * 100 / POSITION_MAX
        self._lasts_s = max(1, int(interval_ms)) / 1000
        self.fastest = max(self.fastest, abs(self._to - self._from) / self._lasts_s)
        return True

    def close(self) -> None:
        pass
