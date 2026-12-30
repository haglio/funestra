from __future__ import annotations

import time
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from pathlib import Path

from .cloud_playback import LOOKS_AHEAD_FOR_NOTHING, LooksAhead
from .off_the_loop import at_once
from .play_points import PlayPoints

Lap = Callable[[str], None]


def unlapped(_step: str) -> None:
    pass


@dataclass(frozen=True)
class PlaybackSetup:
    start_paused: bool = False
    locked: bool = False
    play_points: PlayPoints | None = None
    funscripts: Mapping[Path, Path] | None = None
    points_of_interest: Mapping[Path, tuple] | None = None
    in_genau: Collection[Path] = ()
    loop: str | None = None
    tcode: object = None
    clock: Callable[[], float] = time.monotonic
    behind: Callable = at_once
    lap: Lap = unlapped
    look_ahead: LooksAhead = LOOKS_AHEAD_FOR_NOTHING


PLAIN_PLAYBACK = PlaybackSetup()
