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

from .device_walk import Walk
from .flick_flip import phase_flipped
from .flick_renderer import phase_showing
from .flick_scrub_by_the_host import frame_at

BEAT_TOLD_AGAIN_WITHIN_S = 1.0
SHOWING_TOLD_AGAIN_EVERY_S = 1.0
SHOWING_HEARD_FOR_S = 3.0
BEAT_PORTS_ENV = "HAGLIO_OSR2_BEAT_PORTS"
ORIGENERATOR_HEARS_THE_BEAT = 50559


@dataclass(frozen=True)
class DeviceMoving:
    height: float
    toward: float
    over_s: float
    turns_at: float | None = None

    def height_after(self, seconds: float) -> float:
        if not self.over_s:
            return self.toward
        return Walk(self.height, 0.0, self.over_s).height_at(seconds, self.toward)


@dataclass(frozen=True)
class Osr2Beat:
    by: str
    phase: float
    at: float
    loop_seconds: float
    moving: DeviceMoving | None = None

    def phase_at(self, now: float) -> float:
        if not self.loop_seconds:
            return self.phase
        return (self.phase + (now - self.at) / self.loop_seconds) % 1.0

    def height_at(self, now: float) -> float | None:
        return None if self.moving is None else self.moving.height_after(now - self.at)

    def travel_at(self, now: float) -> tuple[float, float] | None:
        if self.moving is None or self.moving.turns_at is None:
            return None
        return self.moving.height_after(now - self.at), self.moving.turns_at


@dataclass(frozen=True)
class FlickShowing:
    flick: str
    frame: int
    frame_count: int
    frames_per_second: float
    flipped: bool


def the_phase_showing(position_ms: int, *, frame_count: int, frames_per_second: float,
                      flipped: bool) -> float:
    frame = frame_at(position_ms, frames_per_second=frames_per_second, frame_count=frame_count)
    return phase_flipped(phase_showing(frame, frame_count), flipped)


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
                moving = told.pop("moving")
                self.told(Osr2Beat(**told, moving=moving and DeviceMoving(**moving)))
        except (ValueError, TypeError, AttributeError, KeyError):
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

    def tell(self, phase: float, *, loop_seconds: float,
             moving: DeviceMoving | None = None) -> None:
        now = self._clock()
        told = self._told
        if (told is None or (told.loop_seconds, told.moving) != (loop_seconds, moving)
                or now - told.at >= BEAT_TOLD_AGAIN_WITHIN_S / 2
                or _apart(told.phase_at(now), phase) > _OFF_BY_MORE_THAN):
            self._told = Osr2Beat(self._own, phase, now, loop_seconds, moving)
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

    def close(self) -> None:
        self._socket.close()
