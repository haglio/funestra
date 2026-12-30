from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any, NamedTuple, Protocol

from .flick_advance import ListsLock

logger = logging.getLogger(__name__)


class FlickSelectionParts(NamedTuple):
    sequence: Any
    flick_store: Any
    loader: Any
    renderer: Any
    notifier: Any
    condemn_flick: Any = lambda _path: None
    clock: Any = time.monotonic


class ListItPlaysIn(Protocol):
    @property
    def lock(self) -> ListsLock: ...

    @property
    def genaus_next(self) -> Path | None: ...

    def go_on(self) -> None: ...

    def step(self, delta: int, *, pressed_at: float | None = None) -> None: ...

    def discard(self, flick: Path) -> None: ...


class FlickSelectionController:
    def __init__(self, parts: FlickSelectionParts):
        (self.sequence, self.flick_store, self.loader, self.renderer, self.notifier,
         self.condemn_flick, self._clock) = parts
        self._pending_path: Path | None = None
        self._advanced_at: float | None = None
        self._list: ListItPlaysIn | None = None

    @property
    def count(self) -> int:
        return self.sequence.count

    @property
    def current_number(self) -> int:
        return self.sequence.current_number

    @property
    def current_path(self) -> Path:
        return self.sequence.current_path

    @property
    def coming_path(self) -> Path | None:
        return self._pending_path if self._pending_path is not None else self.sequence.following

    def set_current_flick(self, path: Path) -> None:
        self._pending_path = None
        self._show(path)

        if self.loader.frames_ready(path):
            self._prepare_active_flick()
        else:
            self.loader.request_flick_load(path)

    def play(self, flick: Path) -> None:
        self.set_current_flick(self.sequence.play(flick))

    def play_in_a_list(self, flick: Path, its_list: ListItPlaysIn) -> None:
        self._list = its_list
        self.put_up(flick)

    def put_up(self, flick: Path) -> None:
        if self.renderer.current_flick_path != flick:
            self.play(flick)

    def play_by_itself(self) -> None:
        self._list = None

    def play_next(self, flick: Path) -> None:
        self.sequence.play_next(flick)

    def reorder(self, flicks: list[Path]) -> None:
        if self._list is not None:
            self._line_up_around_the_lists_flick(flicks)
            return
        self.set_current_flick(self.sequence.take_up(flicks))

    def _line_up_around_the_lists_flick(self, flicks: list[Path]) -> None:
        self.sequence.take_up(flicks)
        self.sequence.play(self.renderer.current_flick_path)

    def narrow(self, flicks: list[Path]) -> None:
        if self._list is not None:
            self._line_up_around_the_lists_flick(flicks)
            return
        on_screen = self.renderer.current_flick_path
        up = self.sequence.take_up(flicks, holding=on_screen)
        if up == on_screen:
            self._pending_path = None
        else:
            self.set_current_flick(up)

    def advance(self) -> None:
        if self._list is not None:
            self._list.go_on()
            return
        self._advanced_at = self._clock()
        self.step(1)

    def step(self, delta: int, *, pressed_at: float | None = None) -> None:
        if self._list is not None:
            self._list.step(delta, pressed_at=pressed_at)
            return
        if None not in (pressed_at, self._advanced_at) and self._advanced_at > pressed_at:
            logger.info("A step pressed at %.3f was already done: the flick moved on by itself",
                        pressed_at)
            return
        path = self.sequence.step(delta)

        if self.loader.frames_ready(path):
            self._switch_to(path)
            return

        self._pending_path = path
        self.loader.request_flick_load(path)

    def condemn(self, flick: Path | None = None) -> bool:
        if flick is None or flick == self.sequence.current_path:
            return self.condemn_current()
        if not self.sequence.remove(flick):
            return False
        self.condemn_flick(flick)
        self.flick_store.flick_cache.pop(flick, None)
        return True

    def condemn_current(self) -> bool:
        condemned = self.sequence.current_path
        successor = self.sequence.remove_current()
        if successor is None:
            return False

        self.condemn_flick(condemned)
        self.flick_store.flick_cache.pop(condemned, None)
        if self._list is None:
            self.set_current_flick(successor)
        else:
            self._list.discard(condemned)
        return True

    def adopt_pending_flick(self) -> bool:
        if self._pending_path is None:
            return False
        if not self.loader.frames_ready(self._pending_path):
            return False

        self._switch_to(self._pending_path)
        return True

    def request_nearby_prefetch(self) -> None:
        if self.loader.is_busy:
            return

        for candidate in self._coming_up():
            if self.loader.wants_reading_ahead(candidate):
                self.loader.request_prefetch(candidate)
                return

    def _coming_up(self) -> list[Path]:
        if self._list is None:
            return self.sequence.nearby_candidates()
        return [] if self._list.genaus_next is None else [self._list.genaus_next]

    def _show(self, path: Path) -> None:
        self.renderer.set_current_flick_path(path)
        self.notifier.notify_flick(path)

    def _switch_to(self, path: Path) -> None:
        self._pending_path = None
        self._show(path)
        self._prepare_active_flick()

    def _prepare_active_flick(self) -> None:
        self.renderer.prepare_active_flick_for_current_size()
