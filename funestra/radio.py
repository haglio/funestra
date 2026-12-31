from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from typing import NamedTuple, Protocol

from app_support.bell import PublishedFile
from app_support.file_channel import write_whole

from .off_the_loop import at_once

logger = logging.getLogger(__name__)


class Station(Protocol):
    def tune(self, level: int | None) -> None: ...

    def set_paused(self, paused: bool) -> None: ...

    def close(self) -> None: ...


class Tuner(Protocol):
    def tick(self, *, silent: bool | None, level: int | None, paused: bool) -> None: ...

    def close(self) -> None: ...


READER_HOLD_BUDGET_S = 1.0
_RETRY_SPACING_S = 0.005


def radio_file_for(playlist: Path) -> Path:
    return playlist.with_name(f"{playlist.stem}.radio{playlist.suffix}")


def write_radio(path: Path, stations: Sequence[Sequence[Path]]) -> None:
    write_whole(path, "".join(f"{number}\t{video}\n" for number, videos in enumerate(stations)
                              for video in videos),
                attempts=round(READER_HOLD_BUDGET_S / _RETRY_SPACING_S), delay_s=_RETRY_SPACING_S)


def read_radio(path: Path) -> list[list[Path]]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    stations: dict[int, list[Path]] = {}
    for line in text.splitlines():
        number, _, video = line.partition("\t")
        if number.strip().isdigit() and video.strip():
            stations.setdefault(int(number), []).append(Path(video.strip()))
    return [stations[number] for number in sorted(stations)]


class RadioFile:
    def __init__(self, path: Path) -> None:
        self._file = PublishedFile(path, _stations_if_there)
        self._seen: object = _NOTHING_SEEN
        self._handed_on: list[list[Path]] | None = None

    def changed(self) -> list[list[Path]] | None:
        latest = self._file.latest
        if latest is self._seen:
            return None
        self._seen = latest
        stations = latest or []
        if stations == (self._handed_on or []) and (latest is not None or self._handed_on is None):
            return None
        self._handed_on = stations
        return stations

    def close(self) -> None:
        self._file.close()


_NOTHING_SEEN = object()


def _stations_if_there(path: Path) -> list[list[Path]] | None:
    return read_radio(path) if path.exists() else None


class _Opened(NamedTuple):
    stations: list[Station] | None
    will_never_open: bool = False


def _open_every_station(open_station: Callable[[list[Path]], Station | None],
                        dealt: list[list[Path]]) -> _Opened:
    opened: list[Station | None] = []
    will_never_open = False
    try:
        opened.extend(open_station(videos) for videos in dealt)
    except Exception:
        logger.exception("A radio station would not open, so this radio stays off")
        will_never_open = True
        opened.append(None)
    if None not in opened:
        return _Opened(opened)
    for station in opened:
        if station is not None:
            station.close()
    return _Opened(None, will_never_open)


class Radio:
    def __init__(self, open_station: Callable[[list[Path]], Station | None], *,
                 dealt_in: RadioFile | None = None, together: bool = False,
                 behind: Callable = at_once) -> None:
        self._open_station = open_station
        self._dealt_in = dealt_in
        self._together = together
        self._behind = behind
        self._dealt: list[list[Path]] = []
        self._opening: list[list[Path]] | None = None
        self._stations: list[Station] = []
        self._tuned = -1
        self._under_silence = False

    def take(self, stations: list[list[Path]]) -> None:
        self._close_the_stations()
        self._dealt = stations
        self._tuned = -1

    def close(self) -> None:
        self._close_the_stations()
        if self._dealt_in is not None:
            self._dealt_in.close()

    def _close_the_stations(self) -> None:
        for station in self._stations:
            self._behind(station.close)
        self._stations, self._dealt = [], []

    def tick(self, *, silent: bool | None = None, level: int | None, paused: bool,
             image: bool | None = None) -> None:
        silent = image if silent is None else silent
        dealt = None if self._dealt_in is None else self._dealt_in.changed()
        if dealt is not None:
            self.take(dealt)
        self._open_what_was_dealt()
        if silent is not None:
            arriving = silent and not self._under_silence
            self._under_silence = silent
            if self._stations and (arriving or (silent and self._tuned < 0)):
                self._tuned = (self._tuned + 1) % len(self._stations)
        for index, station in enumerate(self._stations):
            station.set_paused(paused)
            heard = self._together or index == self._tuned
            station.tune(level if self._under_silence and heard else None)

    def _open_what_was_dealt(self) -> None:
        if self._stations or not self._dealt or self._opening is self._dealt:
            return
        dealt = self._opening = self._dealt
        self._behind(partial(_open_every_station, self._open_station, dealt),
                     partial(self._tune_in, dealt))

    def _tune_in(self, dealt: list[list[Path]], opened: _Opened) -> None:
        if self._opening is dealt:
            self._opening = None
        if dealt is not self._dealt:
            for station in opened.stations or []:
                self._behind(station.close)
            return
        if opened.will_never_open:
            self._dealt = []
        if opened.stations is not None:
            self._stations = opened.stations
