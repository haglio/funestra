from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


def frame_at(ms: float, *, frames_per_second: float, frame_count: int) -> int:
    return min(frame_count - 1, max(0, round(ms * frames_per_second / 1000)))


@dataclass(frozen=True)
class HostsMoment:
    ms: float
    flick: Path

    def frame(self, frames_per_second: float, frame_count: int) -> int:
        return frame_at(self.ms, frames_per_second=frames_per_second, frame_count=frame_count)


class FlickScrubByTheHost:
    def __init__(self) -> None:
        self.held: HostsMoment | None = None
        self._let_go: HostsMoment | None = None

    def to(self, ms: float, flick: Path) -> None:
        self.held, self._let_go = HostsMoment(ms, flick), None

    def let_go(self) -> None:
        if self.held is not None:
            self._let_go, self.held = self.held, None

    def let_go_of(self) -> HostsMoment | None:
        let_go, self._let_go = self._let_go, None
        return let_go
