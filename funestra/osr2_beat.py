from __future__ import annotations

import contextlib
import json
import os
import select
import socket
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass

from app_support.ports import GENAU_UDP

from .flick_flip import HALF_A_LOOP
from .flick_renderer import display_index_for_phase, phase_showing

BEAT_TOLD_AGAIN_WITHIN_S = 1.0
SHOWING_TOLD_AGAIN_EVERY_S = 1.0
SHOWING_HEARD_FOR_S = 3.0
BEAT_PORTS_ENV = "HAGLIO_OSR2_BEAT_PORTS"
ORIGENERATOR_HEARS_THE_BEAT = 50559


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
class FlickShowing:
    flick: str
    frame_count: int
    frames_per_second: float
    flipped: bool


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


_OFF_BY_MORE_THAN = 0.02


def _apart(one: float, other: float) -> float:
    gap = abs(one - other) % 1.0
    return min(gap, 1.0 - gap)


_LOOPBACK = "127.0.0.1"
_LARGEST_BEAT_BYTES = 4096
_STOPPED = "stopped"
_SHOWING = "showing"


def beat_ports() -> dict[str, int]:
    named = os.environ.get(BEAT_PORTS_ENV)
    if named:
        return json.loads(named)
    return {"genau": GENAU_UDP, "origenerator": ORIGENERATOR_HEARS_THE_BEAT}


def _bound(port: int) -> socket.socket:
    end = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        end.bind((_LOOPBACK, port))
    except OSError:
        end.close()
        return _bound(0)
    end.setblocking(False)
    return end


class BeatsHeard:
    def __init__(self, own: str) -> None:
        self._own = own
        self._latest: dict[str, Osr2Beat] = {}
        self._showing: tuple[FlickShowing | None, float] = (None, 0.0)

    def told(self, beat: Osr2Beat) -> None:
        if beat.by != self._own:
            self._latest[beat.by] = beat

    def stopped(self, by: str) -> None:
        self._latest.pop(by, None)

    def said(self, said: bytes) -> None:
        try:
            told = json.loads(said)
            if _SHOWING in told:
                shown = told[_SHOWING]
                self._showing = (None if shown is None else FlickShowing(**shown), told["at"])
            elif told.keys() == {"by", _STOPPED}:
                self.stopped(told["by"])
            else:
                self.told(Osr2Beat(**told))
        except (ValueError, TypeError, AttributeError):
            return

    def showing(self, now: float) -> FlickShowing | None:
        showing, at = self._showing
        return showing if now - at <= SHOWING_HEARD_FOR_S else None

    def freshest(self, now: float) -> Osr2Beat | None:
        fresh = [beat for beat in self._latest.values()
                 if now - beat.at <= BEAT_TOLD_AGAIN_WITHIN_S]
        return max(fresh, key=lambda beat: beat.at, default=None)


class BeatEnd:
    def __init__(self, own: str, *, ports: dict[str, int] | None = None,
                 clock: Callable[[], float] = time.time) -> None:
        ports = beat_ports() if ports is None else ports
        self._own, self._clock = own, clock
        self._others = [port for name, port in ports.items() if name != own and port]
        wanted = ports.get(own, 0)
        self._socket = _bound(wanted)
        self._hears = not wanted or self.port == wanted
        self._told: Osr2Beat | None = None
        self._shown: tuple[FlickShowing | None, float] | None = None
        self._heard = BeatsHeard(own)

    @property
    def port(self) -> int:
        return self._socket.getsockname()[1]

    def fileno(self) -> int:
        return self._socket.fileno()

    def tell(self, phase: float, *, loop_seconds: float) -> None:
        now = self._clock()
        told = self._told
        if (told is None or told.loop_seconds != loop_seconds
                or now - told.at >= BEAT_TOLD_AGAIN_WITHIN_S / 2
                or _apart(told.phase_at(now), phase) > _OFF_BY_MORE_THAN):
            self._told = Osr2Beat(self._own, phase, now, loop_seconds)
            self._say(asdict(self._told))

    def stop(self) -> None:
        if self._told is None:
            return
        self._told = None
        self._say({"by": self._own, _STOPPED: True})

    def show(self, showing: FlickShowing | None) -> None:
        now = self._clock()
        shown = self._shown
        if shown is not None and shown[0] == showing and now - shown[1] < SHOWING_TOLD_AGAIN_EVERY_S:
            return
        self._shown = (showing, now)
        self._say({"by": self._own, "at": now,
                   _SHOWING: None if showing is None else asdict(showing)})

    def _say(self, what: dict) -> None:
        said = json.dumps(what).encode("utf-8")
        for port in self._others:
            with contextlib.suppress(OSError):
                self._socket.sendto(said, (_LOOPBACK, port))

    def heard(self, *, now: float, waiting_up_to: float = 0.0) -> Osr2Beat | None:
        self._take_what_arrived(waiting_up_to)
        return self._heard.freshest(now)

    def flick_showing(self, *, now: float, waiting_up_to: float = 0.0) -> FlickShowing | None:
        self._take_what_arrived(waiting_up_to)
        return self._heard.showing(now)

    def _take_what_arrived(self, waiting_up_to: float) -> None:
        if waiting_up_to:
            select.select([self._socket], [], [], waiting_up_to)
        while True:
            try:
                said, _sender = self._socket.recvfrom(_LARGEST_BEAT_BYTES)
            except (BlockingIOError, ConnectionResetError):
                break
            if self._hears:
                self._heard.said(said)

    def the_beat_driving(self, *, now: float) -> Osr2Beat | None:
        return self._told or self.heard(now=now)

    def close(self) -> None:
        self._socket.close()
