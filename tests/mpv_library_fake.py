from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace

SHUTDOWN, FILE_LOADED, PLAYBACK_RESTART = 1, 8, 21
ANY = (SHUTDOWN, FILE_LOADED, PLAYBACK_RESTART)


def _request_event(handle: set[int], event: int, enable: int) -> None:
    if event == SHUTDOWN:
        raise ValueError("mpv never stops sending its shutdown event")
    (handle.add if enable else handle.discard)(event)


class FakeMpvLibrary:
    MpvEventID = SimpleNamespace(
        SHUTDOWN=SHUTDOWN, FILE_LOADED=FILE_LOADED, PLAYBACK_RESTART=PLAYBACK_RESTART, ANY=ANY)

    def __init__(self, open_mpv: Callable, **more) -> None:
        self._open_mpv = open_mpv
        self.events_sent_to_the_client_nobody_reads: list[set[int]] = []
        self.backend = SimpleNamespace(mpv_request_event=_request_event)
        vars(self).update(more)

    def MPV(self, **options):
        player = self._open_mpv(**options)
        sent = set(ANY)
        vars(player)["handle"] = sent
        self.events_sent_to_the_client_nobody_reads.append(sent)
        return player
