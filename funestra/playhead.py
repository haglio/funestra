from __future__ import annotations

from dataclasses import dataclass
from functools import cache, lru_cache

from PIL import Image, ImageDraw
from shared_ui.palette import TEXT_PRIMARY
from shared_ui.type_scale import SIZE_TINY

from .hud import KeptBitmap, ink_center_offset, load_font, text_width
from .hud_title import SEPARATOR
from .volume import VOLUME_CONTROL_H

_SECONDS_PER_MINUTE = 60
_MINUTES_PER_HOUR = 60
_SECONDS_PER_HOUR = _SECONDS_PER_MINUTE * _MINUTES_PER_HOUR

FIGURE_SPACE = "\u2007"


@dataclass(frozen=True)
class PlayheadHud:
    text: str
    widest: str


def clock_text(ms: float, length_ms: float) -> str:
    length_s = int(length_ms // 1000)
    minutes, seconds = divmod(int(ms // 1000), _SECONDS_PER_MINUTE)
    if length_s < _SECONDS_PER_HOUR:
        return f"{minutes:0{len(str(length_s // _SECONDS_PER_MINUTE))}d}:{seconds:02d}"
    hours, minutes = divmod(minutes, _MINUTES_PER_HOUR)
    return f"{hours:0{len(str(length_s // _SECONDS_PER_HOUR))}d}:{minutes:02d}:{seconds:02d}"


def _time(position_ms: float, duration_ms: float) -> str:
    return f"{clock_text(position_ms, duration_ms)} / {clock_text(duration_ms, duration_ms)}"


def _frame_of(frame: int, total: int) -> str:
    return f"frame {str(frame).rjust(len(str(total)), FIGURE_SPACE)} / {total}"


def _framed(frame: int, total: int, position_ms: float, duration_ms: float) -> str:
    return f"{_frame_of(frame, total)}{SEPARATOR}{_time(position_ms, duration_ms)}"


def framed_playhead(frame: int, total: int, position_ms: float,
                    duration_ms: float) -> PlayheadHud:
    return PlayheadHud(text=_framed(frame, total, position_ms, duration_ms),
                       widest=_framed(total, total, duration_ms, duration_ms))


def time_playhead(position_ms: float, duration_ms: float) -> PlayheadHud | None:
    if duration_ms <= 0:
        return None
    return PlayheadHud(text=_time(position_ms, duration_ms),
                       widest=_time(duration_ms, duration_ms))


def video_playhead(position_ms: float, duration_ms: float, frame_rate: float) -> PlayheadHud | None:
    if duration_ms <= 0 or frame_rate <= 0:
        return time_playhead(position_ms, duration_ms)
    # mpv reports the frame rate as a 32-bit float, so the count is rounded, not cut down.
    return framed_playhead(round(position_ms / 1000 * frame_rate),
                           round(duration_ms / 1000 * frame_rate), position_ms, duration_ms)


def flick_playhead(frame: int, frame_count: int) -> PlayheadHud | None:
    if frame_count <= 0:
        return None
    return PlayheadHud(text=_frame_of(frame, frame_count),
                       widest=_frame_of(frame_count, frame_count))


@cache
def time_text_font():
    return load_font(SIZE_TINY)


def time_text_width(hud: PlayheadHud) -> int:
    return _width_of(hud.widest)


@lru_cache(maxsize=256)
def _width_of(text: str) -> int:
    return text_width(time_text_font(), text)


class PlayheadHudPainter(KeptBitmap):
    def __init__(self) -> None:
        super().__init__()
        self._top = (VOLUME_CONTROL_H - 1) / 2 - ink_center_offset(time_text_font(), "0")[1]

    def _paint(self, hud: PlayheadHud) -> Image.Image:
        image = Image.new("RGBA", (time_text_width(hud), VOLUME_CONTROL_H), (0, 0, 0, 0))
        ImageDraw.Draw(image).text((0, self._top), hud.text, font=time_text_font(),
                                   fill=(*TEXT_PRIMARY, 255))
        return image
