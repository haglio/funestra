from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

from app_support.black_margins import Picture, picture_of
from app_support.measured_margins import RECORD_NAME, MeasuredMargins
from app_support.threading_utils import start_daemon_thread
from app_support.video_ids import VIDEO_SUFFIXES
from app_support.vr_videos import is_vr_video

Heard = Callable[[Path, Picture | None], None]


def _leaves_nothing_alone(_video: Path) -> bool:
    return False


class ZoomsNothing:
    def picture(self, _video: Path) -> Picture | None:
        return None

    def picture_now(self, _video: Path) -> Picture | None:
        return None

    def measure_later(self, video: Path, then: Heard | None = None) -> None:
        pass


ZOOMS_NOTHING = ZoomsNothing()


class ZoomToFit:
    def __init__(self, record: Path, *, measure: Callable[[Path], Picture | None] = picture_of,
                 leaves_alone: Callable[[Path], bool] = _leaves_nothing_alone,
                 start_thread: Callable = start_daemon_thread) -> None:
        self._margins = MeasuredMargins(record, measure=measure)
        self._leaves_alone = leaves_alone
        self._start_thread = start_thread
        self._lock = threading.Lock()
        self._waiting: dict[Path, list[Heard]] = {}
        self._measuring = False

    def picture(self, video: Path) -> Picture | None:
        return self._recorded(video)[1]

    def picture_now(self, video: Path) -> Picture | None:
        known, picture = self._recorded(video)
        if known or not self._worth_measuring(video):
            return picture
        return self._margins.measure(video)

    def measure_later(self, video: Path, then: Heard | None = None) -> None:
        if not self._worth_measuring(video) or self._recorded(video)[0]:
            return
        with self._lock:
            if video in self._waiting:
                self._waiting[video].append(then)
                return
            self._waiting[video] = [then]
            start, self._measuring = not self._measuring, True
        if start:
            self._start_thread(target=self._measure_what_waits, name="zoom-to-fit")

    def _worth_measuring(self, video: Path) -> bool:
        return (Path(video).suffix.lower() in VIDEO_SUFFIXES and not self._leaves_alone(Path(video))
                and self._margins.on_disk(Path(video)))

    def _recorded(self, video: Path) -> tuple[bool, Picture | None]:
        if self._leaves_alone(Path(video)):
            return False, None
        return self._margins.known(video)

    def _measure_what_waits(self) -> None:
        while True:
            with self._lock:
                if not self._waiting:
                    self._measuring = False
                    return
                video = next(iter(self._waiting))
            picture = self._margins.measure(video)
            with self._lock:
                heard = self._waiting.pop(video)
            for then in heard:
                if then is not None:
                    then(video, picture)


def zoom_for_the_library(library: Path | None, **how) -> ZoomToFit | ZoomsNothing:
    if library is None:
        return ZOOMS_NOTHING
    return ZoomToFit(library / "app_data" / "funestra" / RECORD_NAME, **how)


def zoom_leaving_vr_alone(library: Path | None, vr_folders: Sequence[Path | str]) -> ZoomToFit | ZoomsNothing:
    return zoom_for_the_library(library, leaves_alone=partial(is_vr_video, vr_dirs=vr_folders))
