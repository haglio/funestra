from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from .flick_overlay import FlickFrame
from .modes import MainMode
from .playback import Playback
from .runs_here import RunsHere

logger = logging.getLogger(__name__)

_GENAU = "Genau"


class WhoseTurn:
    def __init__(self, playback: Playback, runs_here: RunsHere,
                 is_scaled: Callable[[FlickFrame], bool]) -> None:
        self._playback = playback
        self._runs_here = runs_here
        self._is_scaled = is_scaled
        self._genau = runs_here.get(MainMode.GENAU)
        self._turn_taken: tuple[int, Path | None] | None = None
        self._genau_plays_by_itself = False
        self._waits_for: Path | None = None

    def show(self, name: str, flick: Path | None = None) -> bool:
        if self._genau is None or name not in (MainMode.KINO, MainMode.GENAU):
            return self._runs_here.show(name)
        if name == MainMode.GENAU:
            self._show_genau(flick)
        else:
            self.follow_the_list()
            self._playback.go_on_past_genaus_items()
        return True

    def follow_the_list(self) -> None:
        self._genau_plays_by_itself = False

    def tick(self) -> None:
        if self._genau is None:
            return
        if self._genau_plays_by_itself:
            self._show_genau_once_it_has_what_it_waits_for()
        else:
            self._show_what_the_list_reached()
        self._playback.set_covered(
            self._genau_shows
            and (self._genau_plays_by_itself or self._playback.genaus_item is not None))

    def _show_what_the_list_reached(self) -> None:
        flick = self._playback.genaus_item
        if flick is not None:
            self._genau_plays(flick)
        elif self._genau_shows:
            self._show_kino_once_its_item_shows()
        else:
            self._genau_gets_ready()

    def _show_genau(self, flick: Path | None) -> None:
        if flick is not None and self._playback.go_to_genaus(flick):
            self.follow_the_list()
        else:
            self._genau_plays_by_itself_from(flick)

    def _genau_plays_by_itself_from(self, flick: Path | None) -> None:
        self._genau_plays_by_itself, self._waits_for = True, flick
        self._end_genaus_turn()
        if flick is not None:
            self._genau.play(flick)
        self._show_genau_once_it_has_what_it_waits_for()

    def _show_genau_once_it_has_what_it_waits_for(self) -> None:
        flick = self._waits_for
        if flick is None or self._has_whole(flick):
            self._waits_for = None
            self._runs_here.show(MainMode.GENAU)
        elif self._genau.could_not_decode(flick):
            logger.warning("Genau could not decode %s, so the list plays on", flick.name)
            self.follow_the_list()

    @property
    def coming_flick(self) -> FlickFrame | None:
        flick = None if self._genau is None else self._comes_up_next
        return None if flick is None else self._genau.decoded(flick)

    @property
    def _comes_up_next(self) -> Path | None:
        if self._genau_plays_by_itself:
            return self._waits_for or self._genau.its_own_next
        listed = self._playback.genaus_item
        if self._genau_shows and listed == self._genau.own_frame().flick:
            return self._playback.genaus_next
        return listed or self._playback.genaus_next

    def _has_whole(self, flick: Path) -> bool:
        return self._genau.has_whole(flick) and self._is_scaled(self._genau.decoded(flick))

    @property
    def on_screen(self) -> Path | None:
        if self._genau is not None and self._genau_shows:
            return self._genau.on_screen
        return None if self._playback.has_nothing_to_play else self._playback.current_video

    @property
    def lock(self) -> Playback:
        return self._playback

    def go_on(self) -> None:
        if self._turn_taken == self._turn_now:
            self._playback.go_on()

    def step(self, delta: int, *, pressed_at: float | None = None) -> None:
        self._playback.step(delta, pressed_at=pressed_at)

    def discard(self, flick: Path) -> None:
        self._playback.discard(flick)

    @property
    def genaus_next(self) -> Path | None:
        return self._playback.genaus_next

    @property
    def _turn_now(self) -> tuple[int, Path | None]:
        return self._playback.loads, self._playback.genaus_item

    @property
    def _genau_shows(self) -> bool:
        return self._runs_here.showing == MainMode.GENAU

    def _genau_plays(self, flick: Path) -> None:
        if self._turn_taken != self._turn_now:
            self._turn_taken = self._turn_now
            self._genau.take_a_turn(flick, self)
        if self._genau.could_not_decode(flick):
            self._show_kino_once_its_item_shows()
            return
        self._playback.set_held(True, by=_GENAU)
        if self._has_whole(flick):
            self._runs_here.show(MainMode.GENAU)

    def _show_kino_once_its_item_shows(self) -> None:
        self._playback.set_held(False, by=_GENAU)
        if not self._playback.opening:
            self._runs_here.show(MainMode.KINO)

    def _end_genaus_turn(self) -> None:
        self._turn_taken = None
        self._genau.end_its_turn()

    def _genau_gets_ready(self) -> None:
        self._end_genaus_turn()
        self._playback.set_held(False, by=_GENAU)
        coming = self._playback.genaus_next
        if coming is not None:
            self._genau.play(coming)
