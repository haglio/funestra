from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import NamedTuple

import numpy as np

from .fill_height import cut_to_fill_height
from .frame_scaling import Fitted, Zoomed, black_bgra
from .ken_burns import AS_FRAMED, Fit
from .off_the_loop import at_once
from .wheel_zoom import KeptZoom

logger = logging.getLogger(__name__)

BACKDROP_OVERLAY_ID = 1
FIRST_TILE_OVERLAY_ID = 2

SCALED_FRAMES_BYTES = 3 * 1024 * 1024 * 1024


def _nothing(_value: float) -> None:
    pass


@dataclass(frozen=True)
class FlickFrame:
    frame: np.ndarray | None
    played: int = 0
    count: int = 0
    elapsed_ms: float = 0.0
    interval_ms: float = 0.0
    seek_time: Callable[[float], None] = _nothing
    seek_loop: Callable[[float], None] = _nothing
    flick: Path | None = None
    frames: Sequence[np.ndarray] = ()


NOTHING_UP = FlickFrame(frame=None)


def tile_rects(frame_size: tuple[int, int], viewport: tuple[int, int]) -> list[tuple[int, int, int, int]]:
    frame_w, frame_h = frame_size
    viewport_w, viewport_h = viewport
    tile_h = viewport_h
    tile_w = int(frame_w * (viewport_h / frame_h))
    if tile_w > viewport_w:
        tile_w = viewport_w
        tile_h = int(frame_h * (viewport_w / frame_w))
    tiles = max(1, viewport_w // max(1, tile_w)) if frame_h > frame_w else 1
    margin = (viewport_w - tile_w * tiles) // 2
    y = (viewport_h - tile_h) // 2
    return [(margin + i * tile_w, y, tile_w, tile_h) for i in range(tiles)]


def _size_of(frame: np.ndarray) -> tuple[int, int]:
    return frame.shape[1], frame.shape[0]


class _Window(NamedTuple):
    viewport: tuple[int, int]
    fills_height: bool

    def fitted(self, size: tuple[int, int]) -> tuple[Fitted, list[tuple[int, int, int, int]]]:
        cut = cut_to_fill_height(size, self.viewport) if self.fills_height else None
        rects = tile_rects(size, self.viewport) if cut is None else [(0, 0, *self.viewport)]
        _x, _y, width, height = rects[0]
        return Fitted((max(1, width), max(1, height)), cut), rects

    def fit(self, size: tuple[int, int]) -> Fit:
        fitted, rects = self.fitted(size)
        return Fit(self.viewport, (size[0] * len(rects), size[1]), len(rects),
                   fills=fitted.cut is not None)


class _Wanted(NamedTuple):
    frame: np.ndarray
    look: Fitted | Zoomed


def _nearest_the_one_up_first(up: FlickFrame) -> Sequence[np.ndarray]:
    at = next((at for at, frame in enumerate(up.frames) if frame is up.frame), None)
    if at is None:
        return (up.frame,)
    return [up.frames[index] for index in sorted(range(len(up.frames)), key=lambda index: abs(index - at))]


class _ScaledFrames:
    def __init__(self, limit_bytes: int, side_by_side: Callable[[Callable[[], None]], None]) -> None:
        self._limit = limit_bytes
        self._side_by_side = side_by_side
        self._lock = threading.Lock()
        self._asked_for: tuple = ()
        self._wanted: dict[int, _Wanted] = {}
        self._begun: set[int] = set()
        self._kept: dict[int, np.ndarray] = {}
        self._jobs_waiting = 0
        self._short_of_memory = False

    def __len__(self) -> int:
        return len(self._kept)

    def want(self, *flicks: tuple[FlickFrame, Fitted | Zoomed]) -> None:
        asked_for = tuple((id(up.frame), id(up.frames), look) for up, look in flicks)
        if asked_for != self._asked_for:
            wanted = self._as_many_as_fit(flicks)
            stays = {key for key, was in self._wanted.items() if wanted.get(key) is was}
            with self._lock:
                self._asked_for, self._wanted = asked_for, wanted
                self._kept = {key: scaled for key, scaled in self._kept.items() if key in stays}
                self._begun &= stays
        self._have_the_missing_ones_scaled()

    def get(self, frame: np.ndarray, look: Fitted | Zoomed) -> np.ndarray | None:
        return self._kept.get(id(frame)) if self._is_wanted(frame, look) else None

    def has_all_there_is_room_for(self, up: FlickFrame, look: Fitted | Zoomed) -> bool:
        keys = [id(frame) for frame in _nearest_the_one_up_first(up) if self._is_wanted(frame, look)]
        return bool(keys) and all(key in self._kept for key in keys)

    def _is_wanted(self, frame: np.ndarray, look: Fitted | Zoomed) -> bool:
        wanted = self._wanted.get(id(frame))
        return wanted is not None and wanted.look == look

    def _as_many_as_fit(self, flicks: Sequence[tuple[FlickFrame, Fitted | Zoomed]]) -> dict[int, _Wanted]:
        wanted: dict[int, _Wanted] = {}
        room = self._limit
        for up, look in flicks:
            for frame in _nearest_the_one_up_first(up):
                if id(frame) in wanted:
                    continue
                room -= look.nbytes
                if room < 0:
                    return wanted
                wanted[id(frame)] = (self._wanted[id(frame)] if self._is_wanted(frame, look)
                                     else _Wanted(frame, look))
        return wanted

    def _have_the_missing_ones_scaled(self) -> None:
        with self._lock:
            missing = len(self._wanted) - len(self._kept) - len(self._begun) - self._jobs_waiting
            self._jobs_waiting += max(0, missing)
        for _ in range(missing):
            self._side_by_side(self._scale_the_one_needed_soonest)

    def _scale_the_one_needed_soonest(self) -> None:
        with self._lock:
            self._jobs_waiting -= 1
            soonest = next((key for key in self._wanted
                            if key not in self._kept and key not in self._begun), None)
            if soonest is None:
                return
            wanted = self._wanted[soonest]
            self._begun.add(soonest)
        scaled = None
        try:
            scaled = self._scaled_if_there_is_memory(wanted)
        finally:
            with self._lock:
                if self._wanted.get(soonest) is wanted:
                    self._begun.discard(soonest)
                    if scaled is not None:
                        self._kept[soonest] = scaled

    def _scaled_if_there_is_memory(self, wanted: _Wanted) -> np.ndarray | None:
        try:
            scaled = wanted.look.drawn(wanted.frame)
        except MemoryError:
            if not self._short_of_memory:
                logger.warning("Out of memory scaling Genau's frames; scaling them again as memory comes free")
            self._short_of_memory = True
            return None
        self._short_of_memory = False
        return scaled


# mpv owns the window, so a flick's frames go up as mpv overlays.
class FlickOverlay:
    def __init__(self, engine, *, cache_bytes: int = SCALED_FRAMES_BYTES,
                 side_by_side: Callable[[Callable[[], None]], None] = at_once) -> None:
        self._engine = engine
        self._scaled = _ScaledFrames(cache_bytes, side_by_side)
        self._window: _Window | None = None
        self._backdrop_at: tuple[int, int] | None = None
        self._zoom = KeptZoom()
        self._turns_of_the_wheel: list[Callable[[], None]] = []
        self._zoom_is_up = True
        self._up: tuple[Path | None, Fit] | None = None
        self._tiled: np.ndarray | None = None
        self._tiled_as: tuple[_Window, Fitted | Zoomed] | None = None
        self._tiles_up = 0

    def show(self, frame: FlickFrame, viewport: tuple[int, int], *, fills_height: bool = False) -> None:
        if self._put_up(frame, _Window(viewport, fills_height)) and self._backdrop_at != viewport:
            self._engine.overlay(BACKDROP_OVERLAY_ID, 0, 0, black_bgra(*viewport))
            self._backdrop_at = viewport

    def get_ready(self, soonest_first: Sequence[FlickFrame], viewport: tuple[int, int], *,
                  fills_height: bool = False) -> None:
        self._window = window = _Window(viewport, fills_height)
        self._zoom_as_the_wheel_turned()
        flicks = [(flick, self._look(flick, window)[0]) for flick in soonest_first if flick.frame is not None]
        if flicks:
            self._scaled.want(*flicks)

    def has_ready(self, coming: FlickFrame) -> bool:
        return (self._window is not None and coming.frame is not None
                and self._scaled.has_all_there_is_room_for(coming, self._look(coming, self._window)[0]))

    def zoom_at(self, x: int, y: int, *, steps: int) -> None:
        if self._up is not None:
            flick, fit = self._up
            self._turns_of_the_wheel.append(
                partial(self._zoom.zoom_at, flick, AS_FRAMED, fit, (x, y), steps))

    def pan_by(self, dx: int, dy: int) -> None:
        if self._up is not None:
            self._turns_of_the_wheel.append(
                partial(self._zoom.pan_by, AS_FRAMED, self._up[1], (dx, dy)))

    def _zoom_as_the_wheel_turned(self) -> None:
        if not self._turns_of_the_wheel or not self._zoom_is_up:
            return
        for turn in self._turns_of_the_wheel:
            turn()
        self._turns_of_the_wheel, self._zoom_is_up = [], False

    @property
    def scaled_frames_kept(self) -> int:
        return len(self._scaled)

    def _look(self, flick_frame: FlickFrame,
              window: _Window) -> tuple[Fitted | Zoomed, list[tuple[int, int, int, int]]]:
        size = _size_of(flick_frame.frame)
        fitted, rects = window.fitted(size)
        if self._up is None or self._up[0] != flick_frame.flick:
            return fitted, rects
        placed = self._zoom.placed(AS_FRAMED, window.fit(size))
        if placed is None:
            return fitted, rects
        zoomed = Zoomed(placed, len(rects), window.viewport)
        return zoomed, [zoomed.rect]

    def _put_up(self, flick_frame: FlickFrame, window: _Window) -> bool:
        frame = flick_frame.frame
        if frame is None:
            self._take_down_the_tiles_from(0)
            self._now_up(None, None)
            return True
        look, rects = self._look(flick_frame, window)
        if frame is self._tiled and (window, look) == self._tiled_as:
            self._zoom_is_up = True
            return True
        scaled = self._scaled.get(frame, look)
        if scaled is None:
            return False
        for index, (x, y, _w, _h) in enumerate(rects):
            self._engine.overlay(FIRST_TILE_OVERLAY_ID + index, x, y, scaled)
        self._take_down_the_tiles_from(len(rects))
        self._tiled, self._tiled_as, self._tiles_up = frame, (window, look), len(rects)
        self._now_up(flick_frame.flick, window.fit(_size_of(frame)))
        return True

    def _now_up(self, flick: Path | None, fit: Fit | None) -> None:
        if self._up is not None and self._up[0] != flick:
            self._turns_of_the_wheel = []
        self._zoom.now_showing(flick)
        self._up = None if fit is None else (flick, fit)
        self._zoom_is_up = True

    def _take_down_the_tiles_from(self, first: int) -> None:
        for index in range(first, self._tiles_up):
            self._engine.remove_overlay(FIRST_TILE_OVERLAY_ID + index)
        self._tiles_up = min(self._tiles_up, first)
        self._tiled = None

    def hide(self) -> None:
        if self._backdrop_at is None and not self._tiles_up:
            return
        self._engine.remove_overlay(BACKDROP_OVERLAY_ID)
        self._backdrop_at = None
        self._take_down_the_tiles_from(0)
