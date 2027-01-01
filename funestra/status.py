from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from .file_channel import publish_whole
from .playback_rate import NORMAL_RATE
from .video_groups import same_file


@dataclass(frozen=True)
class FunestraStatus:
    video: str = ""
    position_ms: int = 0
    duration_ms: int = 0
    paused: bool = False
    locked: bool = False
    speed: float = NORMAL_RATE
    image: bool = False
    read_at: float = 0.0
    silent: bool | None = None
    shown_by: str = ""
    on_screen: str = ""

    @property
    def shows_its_lists_item(self) -> bool:
        return bool(self.on_screen) and same_file(self.video, self.on_screen)


SHOWN_BY = "shown_by"
ON_SCREEN = "on_screen"


def _flag(on: bool) -> str:
    return "1" if on else "0"


def flag_or_unknown(on: bool | None) -> str:
    return "" if on is None else _flag(on)


def status_fields(status: FunestraStatus) -> dict[str, str]:
    return {
        "video": status.video,
        "position_ms": str(int(status.position_ms)),
        "duration_ms": str(int(status.duration_ms)),
        "paused": _flag(status.paused),
        "locked": _flag(status.locked),
        "speed": f"{status.speed:g}",
        "image": _flag(status.image),
        "read_at": f"{status.read_at:.3f}",
        "silent": flag_or_unknown(status.silent),
    }


def _int(text: str | None, default: int | None) -> int | None:
    if text is None:
        return default
    try:
        return int(text.strip())
    except ValueError:
        return default


def _rate(text: str | None, default: float) -> float:
    if text is None:
        return default
    try:
        return float(text.strip())
    except ValueError:
        return default


def _bool(text: str | None, default: bool) -> bool:
    return default if text is None else text.strip() == "1"


def on_or_unknown(text: str) -> bool | None:
    return {"1": True, "0": False}.get(text.strip())


def parse_status(fields: Mapping[str, str], *, default: FunestraStatus | None = None) -> FunestraStatus:
    if default is None:
        default = FunestraStatus()
    return FunestraStatus(
        video=fields.get("video", default.video).strip(),
        position_ms=_int(fields.get("position_ms"), default.position_ms),
        duration_ms=_int(fields.get("duration_ms"), default.duration_ms),
        paused=_bool(fields.get("paused"), default.paused),
        locked=_bool(fields.get("locked"), default.locked),
        speed=_rate(fields.get("speed"), default.speed),
        image=_bool(fields.get("image"), default.image),
        read_at=_rate(fields.get("read_at"), default.read_at),
        silent=on_or_unknown(fields["silent"]) if "silent" in fields else default.silent,
        shown_by=fields.get(SHOWN_BY, default.shown_by).strip(),
        on_screen=fields.get(ON_SCREEN, default.on_screen).strip(),
    )


STATUS_INTERVAL_S = 0.2


class StatusWriter:
    def __init__(
        self,
        path: Path,
        fields: Callable[[object], Mapping[str, str]],
        *,
        min_interval: float = STATUS_INTERVAL_S,
        now_source=time.monotonic,
        publish: Callable[[Path, str], bool] = publish_whole,
    ) -> None:
        self._path = path
        self._fields = fields
        self._min_interval = min_interval
        self._now = now_source
        self._publish = publish
        self._last_write: float | None = None
        self._published: str | None = None

    def write(self, session, *, at_once: bool = False) -> bool:
        now = self._now()
        if (not at_once and self._last_write is not None
                and now - self._last_write < self._min_interval):
            return False
        text = "".join(f"{key}={value}\n" for key, value in self._fields(session).items())
        if text != self._published:
            if not self._publish(self._path, text):
                return False
            self._published = text
        self._last_write = now
        return True
