from __future__ import annotations

import random
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from pathlib import Path

from .flick_overlay import NOTHING_UP, FlickFrame
from .flick_selection import ListItPlaysIn
from .genau import Genau, NarrowSaying, Opening, a_step_shown_genau_takes
from .main_hud import ModeHud
from .playlist import PlaylistItem, read_playlist, write_playlist
from .runs_here import AddsNothing

RELOAD_FLICKS = "RELOAD_FLICKS"


def flips_file_for(flicks: Path) -> Path:
    return flicks.with_name(f"{flicks.stem}.flipped{flicks.suffix}")


def write_flicks(file: Path, flicks: Sequence[Path], *, flipped: Collection[Path] = ()) -> None:
    write_playlist(flips_file_for(file), [PlaylistItem(flick) for flick in flicks if flick in flipped])
    write_playlist(file, [PlaylistItem(flick) for flick in flicks])


class _FlipsOnTheList:
    def __init__(self) -> None:
        self._flipped: frozenset[Path] = frozenset()

    def take(self, flipped: Iterable[Path]) -> None:
        self._flipped = frozenset(flipped)

    def keeps(self, _flick: Path) -> bool:
        return True

    def is_flipped(self, flick: Path) -> bool:
        return flick in self._flipped

    def keep(self, flick: Path, flipped: bool) -> None:
        self._flipped = self._flipped | {flick} if flipped else self._flipped - {flick}


class FlickList:
    metadata_root = None
    keep_shapes = None
    trash = None
    up_next = None

    def __init__(self, file: Path, *, shuffle: Callable[[list[Path]], None] = random.shuffle) -> None:
        self._file = Path(file)
        self._shuffle = shuffle
        self.flips = _FlipsOnTheList()

    def opening(self, *, recent: bool, shuffled: bool) -> Opening:
        return Opening(self.listed(recent=recent, shuffled=shuffled))

    def listed(self, *, recent: bool, shuffled: bool) -> list[Path]:
        self.flips.take(item.path for item in read_playlist(flips_file_for(self._file)))
        flicks = [item.path for item in read_playlist(self._file)]
        if shuffled and not recent:
            self._shuffle(flicks)
        return flicks

    def name_of(self, flick: Path) -> str:
        return flick.stem

    def apply_command(self, command: str, narrow: NarrowSaying) -> bool:
        verb, _, says = command.partition(" ")
        if verb != RELOAD_FLICKS:
            return False
        narrow(says.strip())
        return True


class _NotStarted(AddsNothing):
    on_screen: Path | None = None
    its_own_next: Path | None = None

    def end_its_turn(self) -> None:
        pass

    def has_whole(self, _flick: Path) -> bool:
        return False

    def own_frame(self) -> FlickFrame:
        return NOTHING_UP

    def decoded(self, _flick: Path) -> FlickFrame | None:
        return None


_NOT_STARTED = _NotStarted()


class GenauOnAList:
    def __init__(self, flicks: FlickList,
                 start: Callable[[FlickList, Path | None], Genau]) -> None:
        self._flicks = flicks
        self._start = start
        self._genau: Genau | _NotStarted = _NOT_STARTED
        self._showing = False
        self._start_once_listed()

    def apply_command(self, command: str) -> bool:
        if self._genau is _NOT_STARTED:
            return (a_step_shown_genau_takes(command, showing=self._showing)
                    or self._flicks.apply_command(command, lambda _says: self._start_once_listed()))
        return self._genau.apply_command(command)

    def play(self, flick: Path) -> None:
        self._started_for(flick).play(flick)

    @property
    def on_screen(self) -> Path | None:
        return self._genau.on_screen

    def could_not_decode(self, flick: Path) -> bool:
        return self._genau.could_not_decode(flick)

    def take_a_turn(self, flick: Path, its_list: ListItPlaysIn) -> None:
        self._started_for(flick).take_a_turn(flick, its_list)

    def end_its_turn(self) -> None:
        self._genau.end_its_turn()

    def has_whole(self, flick: Path) -> bool:
        return self._genau.has_whole(flick)

    def tick(self) -> None:
        self._genau.tick()

    def status_fields(self) -> Mapping[str, str]:
        return self._genau.status_fields()

    def top_block(self) -> ModeHud:
        return self._genau.top_block()

    def set_showing(self, showing: bool) -> None:
        self._showing = showing
        self._genau.set_showing(showing)

    def own_frame(self) -> FlickFrame:
        return self._genau.own_frame()

    @property
    def its_own_next(self) -> Path | None:
        return self._genau.its_own_next

    def decoded(self, flick: Path) -> FlickFrame | None:
        return self._genau.decoded(flick)

    def close(self) -> None:
        self._genau.close()

    def _start_once_listed(self) -> None:
        if self._flicks.listed(recent=True, shuffled=False):
            self._start_on(None)

    def _started_for(self, flick: Path) -> Genau:
        if self._genau is _NOT_STARTED:
            self._start_on(flick)
        return self._genau

    def _start_on(self, flick: Path | None) -> None:
        self._genau = self._start(self._flicks, flick)
        self._genau.set_showing(self._showing)
