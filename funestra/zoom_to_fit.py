from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

from app_support.black_margins import ShownPart, shown_part_of
from app_support.measured_margins import MeasuredMargins, record_in
from app_support.threading_utils import start_daemon_thread
from app_support.video_ids import VIDEO_SUFFIXES
from app_support.video_probe import BEHIND_HIM, WHILE_HE_WAITS
from app_support.vr_videos import is_vr_video


def _leaves_nothing_alone(_video: Path) -> bool:
    return False


class ZoomsNothing:
    def shown_part(self, _video: Path) -> ShownPart | None:
        return None

    def shown_part_now(self, _video: Path) -> ShownPart | None:
        return None

    def measure_later(self, video: Path) -> None:
        pass


ZOOMS_NOTHING = ZoomsNothing()


class ZoomToFit:
    def __init__(self, record: Path, *, measure: Callable[[Path], ShownPart | None] | None = None,
                 leaves_alone: Callable[[Path], bool] = _leaves_nothing_alone,
                 start_thread: Callable = start_daemon_thread) -> None:
        self._margins, self._margins_waited_on = (
            MeasuredMargins(record, measure=measure or partial(shown_part_of, prober=prober))
            for prober in (BEHIND_HIM, WHILE_HE_WAITS))
        self._leaves_alone = leaves_alone
        self._start_thread = start_thread
        self._lock = threading.Lock()
        self._waiting: dict[Path, None] = {}
        self._measuring = False

    def shown_part(self, video: Path) -> ShownPart | None:
        return self._recorded(video)[1]

    def shown_part_now(self, video: Path) -> ShownPart | None:
        known, shown_part = self._recorded(video)
        if known or not self._worth_measuring(video):
            return shown_part
        return self._margins_waited_on.measure(video)

    def measure_later(self, video: Path) -> None:
        if not self._worth_measuring(video) or self._recorded(video)[0]:
            return
        with self._lock:
            if video in self._waiting:
                return
            self._waiting[video] = None
            start, self._measuring = not self._measuring, True
        if start:
            self._start_thread(target=self._measure_what_waits, name="zoom-to-fit")

    def _worth_measuring(self, video: Path) -> bool:
        return (Path(video).suffix.lower() in VIDEO_SUFFIXES and not self._leaves_alone(Path(video))
                and self._margins.on_disk(Path(video)))

    def _recorded(self, video: Path) -> tuple[bool, ShownPart | None]:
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
            if not self._recorded(video)[0]:
                self._margins.measure(video)
            with self._lock:
                del self._waiting[video]


def zoom_for_the_library(library: Path | None, **how) -> ZoomToFit | ZoomsNothing:
    if library is None:
        return ZOOMS_NOTHING
    return ZoomToFit(record_in(library), **how)


def zoom_leaving_vr_alone(library: Path | None, vr_folders: Sequence[Path | str]) -> ZoomToFit | ZoomsNothing:
    return zoom_for_the_library(library, leaves_alone=partial(is_vr_video, vr_dirs=vr_folders))
