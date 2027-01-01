from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass

ZOOMED_IN = 1.10

Place = tuple[float, float, float, float]


@dataclass(frozen=True)
class View:
    zoom: float = 1.0
    align_x: float = 0.0
    align_y: float = 0.0

    def placement(self) -> tuple[float, float, float]:
        return math.log2(self.zoom), self.align_x, self.align_y


@dataclass(frozen=True)
class Move:
    start: View
    end: View

    def at(self, progress: float) -> View:
        return View(self.start.zoom * (self.end.zoom / self.start.zoom) ** progress,
                    _between(self.start.align_x, self.end.align_x, progress),
                    _between(self.start.align_y, self.end.align_y, progress))


STANDSTILL = Move(View(), View())
AS_FRAMED = View()


def _between(start: float, end: float, progress: float) -> float:
    return start + (end - start) * progress


def zoom_in(align_x: float, align_y: float) -> Move:
    return Move(View(1.0, align_x, align_y), View(ZOOMED_IN, align_x, align_y))


def zoom_out(align_x: float, align_y: float) -> Move:
    return Move(View(ZOOMED_IN, align_x, align_y), View(1.0, align_x, align_y))


def pan(align_x: float, align_y: float) -> Move:
    return Move(View(ZOOMED_IN, align_x, align_y), View(ZOOMED_IN, -align_x, -align_y))


class Moves:
    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()
        self._last = None

    def deal(self) -> Move:
        kind = self._kind()
        return pan(*self._corner()) if kind is pan else kind(*self._spot())

    def close_up(self, frame: Callable[[Place, View], View], place: Place) -> Move:
        move = self.deal()
        return Move(frame(place, move.start), frame(place, move.end))

    def from_rest(self) -> Move:
        self._last = zoom_in
        return zoom_in(*self._spot())

    def stop_among(self, places: tuple[Place, ...]) -> Place | None:
        pick = self._rng.randrange(2 * len(places)) if places else 0
        return places[pick] if pick < len(places) else None

    def _kind(self):
        kind = self._rng.choice([kind for kind in (zoom_in, zoom_out, pan) if kind is not self._last])
        self._last = kind
        return kind

    def _spot(self) -> tuple[float, float]:
        return self._rng.uniform(-1.0, 1.0), self._rng.uniform(-1.0, 1.0)

    def _corner(self) -> tuple[float, float]:
        return self._rng.choice((-1.0, 1.0)), self._rng.choice((-1.0, 1.0))


CLOSEST = 8.0


@dataclass(frozen=True)
class Fit:
    viewport: tuple[int, int]
    shown: tuple[int, int]
    tiles: int = 1
    fills: bool = False

    def framing(self, place: Place, view: View = AS_FRAMED) -> View:
        x0, y0, x1, y1 = (min(max(edge, 0.0), 1.0) for edge in place)
        middle_tile = self.tiles // 2
        x0, x1 = (middle_tile + x0) / self.tiles, (middle_tile + x1) / self.tiles
        room_x, room_y = self._room()
        close = min(CLOSEST, _fitting(room_x, x1 - x0), _fitting(room_y, y1 - y0))
        return View(close * view.zoom,
                    _align_within((x0 + x1) / 2, room_x, close, view.zoom, view.align_x),
                    _align_within((y0 + y1) / 2, room_y, close, view.zoom, view.align_y))

    def _room(self) -> tuple[float, float]:
        fitted = self.fitted()
        if fitted is None:
            return 1.0, 1.0
        return self.viewport[0] / fitted[0], self.viewport[1] / fitted[1]

    def fitted(self) -> tuple[float, float] | None:
        (viewport_w, viewport_h), (shown_w, shown_h) = self.viewport, self.shown
        if not (viewport_w and viewport_h and shown_w and shown_h):
            return None
        scale = (max if self.fills else min)(viewport_w / shown_w, viewport_h / shown_h)
        return shown_w * scale, shown_h * scale


def _fitting(room: float, part: float) -> float:
    return room / part if part > 0 else math.inf


def _align_centering(middle: float, room: float, zoom: float) -> float:
    if zoom <= room:
        return 0.0
    return max(-1.0, min(1.0, 2.0 * (room / 2.0 - middle * zoom) / (room - zoom) - 1.0))


def _align_within(middle: float, room: float, close: float, zoom: float, align: float) -> float:
    close_left = (_align_centering(middle, room, close) + 1.0) / 2.0 * (1.0 - close / room)
    left = zoom * close_left + (align + 1.0) / 2.0 * (1.0 - zoom)
    whole = close * zoom
    if whole <= room:
        return 0.0
    return max(-1.0, min(1.0, 2.0 * left / (1.0 - whole / room) - 1.0))


class RoomClock:
    def __init__(self) -> None:
        self._lost_s = 0.0
        self._frozen_at_s: float | None = None

    def read(self, now_s: float) -> float:
        return (now_s if self._frozen_at_s is None else self._frozen_at_s) - self._lost_s

    def freeze(self, now_s: float) -> None:
        if self._frozen_at_s is None:
            self._frozen_at_s = now_s

    def thaw(self, now_s: float) -> None:
        if self._frozen_at_s is not None:
            self._lost_s += now_s - self._frozen_at_s
            self._frozen_at_s = None


def _unknown_window() -> Fit:
    return Fit((0, 0), (0, 0))


class KenBurns:
    def __init__(self, moves: Moves | None = None, *, looping: bool = False,
                 fit: Callable[[], Fit] = _unknown_window) -> None:
        self._moves = moves or Moves()
        self._fit = fit
        self._clock = RoomClock()
        self._move = STANDSTILL
        self._clip_seconds = 0.0
        self._started_s = 0.0
        self._held_progress = 0.0
        self._looping = looping
        self._hold_s: float | None = None
        self._places: tuple[Place, ...] = ()
        self._fix = 0
        self._fix_kept = False

    @property
    def clip_seconds(self) -> float:
        return self._clip_seconds

    @property
    def holds_for_s(self) -> float:
        return self._clip_seconds if self._hold_s is None else min(self._hold_s, self._clip_seconds)

    def hold_for(self, seconds: float | None) -> None:
        self._hold_s = seconds or None

    def set_looping(self, looping: bool, now_s: float) -> None:
        self.progress(now_s)
        self._looping = looping

    def set_clip_seconds(self, seconds: float, now_s: float) -> None:
        reached = self.progress(now_s)
        if seconds and self._move is STANDSTILL:
            self._move = self._moves.from_rest()
        self._clip_seconds = seconds
        if seconds:
            self._started_s = self._clock.read(now_s) - reached * seconds
        else:
            self._held_progress = reached

    def new_image(self, now_s: float) -> None:
        self._move = self._moves.deal() if self._clip_seconds else STANDSTILL
        self._started_s = self._clock.read(now_s)
        self._held_progress = 0.0
        self._hold_s = None
        self._fix = 0
        self._fix_kept = False

    def set_points_of_interest(self, places: tuple[Place, ...], now_s: float) -> None:
        self.progress(now_s)
        self._places = tuple(places)
        if self._fix > len(self._places):
            self._fix, self._fix_kept = 0, False

    def step_fix(self, steps: int, now_s: float) -> None:
        self.progress(now_s)
        if not self._places:
            return
        self._fix = (self._fix + steps) % (len(self._places) + 1)
        self._fix_kept = True
        self._move = self._move_to(self._fix)

    def set_paused(self, paused: bool, now_s: float) -> None:
        if paused:
            self._clock.freeze(now_s)
        else:
            self._clock.thaw(now_s)

    def view(self, now_s: float) -> View:
        reached = self.progress(now_s)
        return self._move.at(reached)

    def ran_out(self, now_s: float) -> bool:
        return (bool(self._clip_seconds) and not self._looping
                and self.progress(now_s) * self._clip_seconds >= self.holds_for_s)

    def seek(self, progress: float, now_s: float) -> None:
        self.progress(now_s)
        self._started_s = self._clock.read(now_s) - progress * self._clip_seconds

    def progress(self, now_s: float) -> float:
        if not self._clip_seconds:
            return self._held_progress
        progress = (self._clock.read(now_s) - self._started_s) / self._clip_seconds
        if self._looping and progress >= 1.0:
            progress = self._come_round(progress)
        return min(progress, 1.0)

    def _come_round(self, progress: float) -> float:
        rounds = math.floor(progress)
        self._started_s += rounds * self._clip_seconds
        self._move = self._next_stop()
        return progress - rounds

    def _next_stop(self) -> Move:
        if self._fix_kept:
            return self._move_to(self._fix)
        place = self._moves.stop_among(self._places)
        self._fix = 0 if place is None else self._places.index(place) + 1
        return self._move_to(self._fix)

    def _move_to(self, fix: int) -> Move:
        if not fix:
            return self._moves.deal()
        return self._moves.close_up(self._fit().framing, self._places[fix - 1])
