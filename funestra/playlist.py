from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple

from app_support.file_channel import write_whole


class _Pair(NamedTuple):
    path: Path
    funscript: Path | None = None


class PlaylistItem(_Pair):
    points_of_interest: tuple = ()
    in_genau: bool = False

    def __new__(cls, path: Path, funscript: Path | None = None, points_of_interest=(), *,
                in_genau: bool = False):
        item = super().__new__(cls, path, funscript)
        item.points_of_interest = tuple(tuple(box) for box in points_of_interest)
        item.in_genau = in_genau
        return item

    @property
    def _beside_the_pair(self) -> tuple:
        return self.points_of_interest, self.in_genau

    def __eq__(self, other: object) -> bool:
        same_pair = tuple.__eq__(self, other)
        if isinstance(other, PlaylistItem) and same_pair is True:
            return self._beside_the_pair == other._beside_the_pair
        return same_pair

    def __ne__(self, other: object) -> bool:
        same = self.__eq__(other)
        return same if same is NotImplemented else not same

    __hash__ = _Pair.__hash__

    def __repr__(self) -> str:
        said = super().__repr__()
        if self.points_of_interest:
            said = f"{said[:-1]}, points_of_interest={self.points_of_interest!r})"
        return f"{said[:-1]}, in_genau=True)" if self.in_genau else said


class Playlist(list[PlaylistItem]):
    def __init__(self, items: Iterable[PlaylistItem] = (), *, loop: str | None = None) -> None:
        super().__init__(items)
        self.loop = loop

    def is_the_same_list_as(self, other: Playlist) -> bool:
        return self == other and self.loop == other.loop


def loop_of(items: Iterable[PlaylistItem]) -> str | None:
    return items.loop if isinstance(items, Playlist) else None


_IN_GENAU = "genau"


def item_from_line(line: str) -> PlaylistItem | None:
    path, funscript, points, played_by, *_ = [*map(str.strip, line.split("\t")), "", "", ""]
    if not path:
        return None
    return PlaylistItem(Path(path), Path(funscript) if funscript else None, _points_in(points),
                        in_genau=played_by == _IN_GENAU)


def item_line(item: PlaylistItem) -> str:
    points = ";".join(",".join(f"{round(edge, 4):g}" for edge in box)
                      for box in item.points_of_interest)
    return "\t".join([str(item.path), str(item.funscript or ""), points,
                      _IN_GENAU if item.in_genau else ""]).rstrip("\t")


def _points_in(column: str) -> tuple:
    boxes = []
    for box in column.split(";"):
        try:
            edges = tuple(float(edge) for edge in box.split(","))
        except ValueError:
            continue
        match edges:
            case (_, _, _, _):
                boxes.append(edges)
    return tuple(boxes)


def read_playlist(path: Path) -> Playlist:
    return parse_playlist(playlist_text(path))


def playlist_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


_LOOP_LINE = "#loop="


def parse_playlist(text: str) -> Playlist:
    items = Playlist()
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith(_LOOP_LINE):
            items.loop = line.removeprefix(_LOOP_LINE)
        if not line or line.startswith("#"):
            continue
        item = item_from_line(line)
        if item is not None:
            items.append(item)
    return items


READER_HOLD_BUDGET_S = 1.0
_RETRY_SPACING_S = 0.005


def write_playlist(path: Path, items: Iterable[PlaylistItem]) -> None:
    loop = loop_of(items)
    lines = [] if loop is None else [f"{_LOOP_LINE}{loop}"]
    lines.extend(item_line(item) for item in items)
    write_whole(path, "".join(f"{line}\n" for line in lines),
                attempts=round(READER_HOLD_BUDGET_S / _RETRY_SPACING_S),
                delay_s=_RETRY_SPACING_S)
