from __future__ import annotations

import math
from typing import NamedTuple

import cv2
import numpy as np

from .wheel_zoom import Placed


def black_bgra(width: int, height: int) -> np.ndarray:
    frame = np.zeros((max(1, height), max(1, width), 4), dtype=np.uint8)
    frame[:, :, 3] = 255
    return frame


def scaled_bgra(frame: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    shrinks = size[0] < frame.shape[1] or size[1] < frame.shape[0]
    scaled = cv2.resize(frame, size, interpolation=cv2.INTER_AREA if shrinks else cv2.INTER_LINEAR)
    return cv2.cvtColor(scaled, cv2.COLOR_RGB2BGRA)


def _nbytes(size: tuple[int, int]) -> int:
    return size[0] * size[1] * 4


class Fitted(NamedTuple):
    size: tuple[int, int]
    cut: tuple[int, int] | None = None

    @property
    def nbytes(self) -> int:
        return _nbytes(self.size)

    def drawn(self, frame: np.ndarray) -> np.ndarray:
        if self.cut is not None:
            left, kept = self.cut
            frame = np.ascontiguousarray(frame[:, left:left + kept])
        return scaled_bgra(frame, self.size)


class Zoomed(NamedTuple):
    placed: Placed
    tiles: int
    viewport: tuple[int, int]

    @property
    def rect(self) -> tuple[int, int, int, int]:
        (x, y, width, height), (viewport_w, viewport_h) = self.placed, self.viewport
        left, top = max(0, round(x)), max(0, round(y))
        return (left, top, min(viewport_w, round(x + width)) - left,
                min(viewport_h, round(y + height)) - top)

    @property
    def nbytes(self) -> int:
        return _nbytes(self.rect[2:])

    def drawn(self, frame: np.ndarray) -> np.ndarray:
        x, y, width, height = self.placed
        left, top, shown_w, shown_h = self.rect
        shown = black_bgra(shown_w, shown_h)
        tile_w = width / self.tiles
        down = _in_view(frame.shape[0], y - top, height, shown_h)
        for tile in range(self.tiles):
            across = _in_view(frame.shape[1], x - left + tile * tile_w, tile_w, shown_w)
            if across is not None and down is not None:
                part = np.ascontiguousarray(frame[down.source, across.source])
                shown[down.lands, across.lands] = scaled_bgra(
                    part, (across.scaled_to, down.scaled_to))[down.kept, across.kept]
        return shown


class _InView(NamedTuple):
    source: slice
    scaled_to: int
    kept: slice
    lands: slice


def _in_view(pixels: int, start: float, length: float, room: int) -> _InView | None:
    scale = length / pixels
    first = max(0, math.floor(-start / scale))
    last = min(pixels, math.ceil((room - start) / scale))
    begins, ends = round(start + first * scale), round(start + last * scale)
    shown_from, shown_to = max(0, begins), min(room, ends)
    if shown_from >= shown_to:
        return None
    return _InView(slice(first, last), ends - begins,
                   slice(shown_from - begins, shown_to - begins), slice(shown_from, shown_to))
