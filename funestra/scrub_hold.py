from __future__ import annotations

from collections.abc import Callable


class ScrubHold:
    def __init__(self, playback) -> None:
        self._playback = playback
        self._paused_before: bool | None = None
        self._sought_this_pass = False
        self._owed: Callable[[], None] | None = None

    @property
    def held(self) -> bool:
        return self._paused_before is not None

    def hold(self) -> None:
        if not self.held:
            self._paused_before = self._playback.is_paused
            self._playback.set_paused(True)

    def let_go(self) -> None:
        if not self.held:
            return
        owed, self._owed = self._owed, None
        if owed is not None:
            owed()
        paused, self._paused_before = self._paused_before, None
        self._playback.set_paused(bool(paused))

    def told_to_pause(self, paused: bool) -> None:
        if self.held:
            self._paused_before = paused
        else:
            self._playback.set_paused(paused)

    def to(self, ms: float) -> None:
        self.hold()
        self.seek(lambda: self._playback.seek_to(ms))

    def seek(self, seek: Callable[[], None]) -> None:
        if self._sought_this_pass:
            self._owed = seek
            return
        self._sought_this_pass = True
        seek()

    def next_pass(self) -> None:
        self._sought_this_pass = False
        owed, self._owed = self._owed, None
        if owed is not None:
            self.seek(owed)
