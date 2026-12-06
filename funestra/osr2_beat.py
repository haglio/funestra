from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from app_support.file_channel import publish_whole, read_whole
from app_support.haglio_settings import the_computers_haglio_folder

from .flick_flip import HALF_A_LOOP
from .flick_renderer import display_index_for_phase, phase_showing

BEAT_TOLD_AGAIN_WITHIN_S = 1.0
BEAT_FILE_ENV = "HAGLIO_OSR2_BEAT_FILE"


def the_beat_file() -> Path:
    named = os.environ.get(BEAT_FILE_ENV)
    return Path(named) if named else the_computers_haglio_folder() / "osr2_beat.json"


@dataclass(frozen=True)
class Osr2Beat:
    by: str
    phase: float
    at: float
    loop_seconds: float

    def phase_at(self, now: float) -> float:
        if not self.loop_seconds:
            return self.phase
        return (self.phase + (now - self.at) / self.loop_seconds) % 1.0


@dataclass(frozen=True)
class FlickMoment:
    position_ms: int
    speed: float


def moment_the_beat_shows(beat: Osr2Beat, now: float, *, frame_count: int,
                          frames_per_second: float, flipped: bool) -> FlickMoment:
    phase = beat.phase_at(now)
    if flipped:
        phase = (phase + HALF_A_LOOP) % 1.0
    index = display_index_for_phase(phase, frame_count)
    speed = (-frame_count / (frames_per_second * beat.loop_seconds)
             if beat.loop_seconds else 0.0)
    return FlickMoment(position_ms=round(index * 1000 / frames_per_second), speed=speed)


def the_phase_showing(position_ms: int, *, frame_count: int, frames_per_second: float,
                      flipped: bool) -> float:
    frame = round(position_ms * frames_per_second / 1000) % frame_count
    phase = phase_showing(frame, frame_count)
    return (phase + HALF_A_LOOP) % 1.0 if flipped else phase


def publish_beat(beat: Osr2Beat, path: Path) -> bool:
    return publish_whole(path, json.dumps(asdict(beat)))


def heard_beat(path: Path, *, now: float) -> Osr2Beat | None:
    try:
        said = read_whole(path)
    except FileNotFoundError:
        return None
    beat = Osr2Beat(**json.loads(said))
    return beat if now - beat.at <= BEAT_TOLD_AGAIN_WITHIN_S else None


_OFF_BY_MORE_THAN = 0.02


def _apart(one: float, other: float) -> float:
    gap = abs(one - other) % 1.0
    return min(gap, 1.0 - gap)


class BeatTeller:
    def __init__(self, by: str, path: Path, *, clock: Callable[[], float] = time.time) -> None:
        self._by, self._path, self._clock = by, path, clock
        self._told: Osr2Beat | None = None

    def tell(self, phase: float, *, loop_seconds: float) -> None:
        now = self._clock()
        told = self._told
        if (told is None or told.loop_seconds != loop_seconds
                or now - told.at >= BEAT_TOLD_AGAIN_WITHIN_S / 2
                or _apart(told.phase_at(now), phase) > _OFF_BY_MORE_THAN):
            self._told = Osr2Beat(self._by, phase, now, loop_seconds)
            publish_beat(self._told, self._path)

    def stop(self) -> None:
        if self._told is None:
            return
        self._told = None
        heard = heard_beat(self._path, now=self._clock())
        if heard is not None and heard.by == self._by:
            self._path.unlink(missing_ok=True)
