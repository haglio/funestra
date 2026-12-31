from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import Any, Protocol

from .flick_flip import FlipsKeptElsewhere
from .flick_folder import no_other_flicks
from .flick_overlay import FlickFrame
from .flick_selection import ListItPlaysIn
from .funestra_verbs import NEXT, PREV
from .genau_controls import apply_runtime_command
from .genau_engine import (
    EngineSeams,
    FlickLibrary,
    FlickTrash,
    GenauChannels,
    GenauHost,
    build_genau_engine,
)
from .genau_settings import GenauSettings
from .main_hud import ModeHud
from .messages import MessageWriter
from .modes import MessageLevel
from .off_the_loop import BehindTheLoop
from .zoom_to_fit import ZoomsNothing, ZoomToFit

logger = logging.getLogger(__name__)

ROBOT_HAND = "robot hand"

NarrowSaying = Callable[[str], None]


@dataclass(frozen=True)
class Opening:
    flicks: list[Path]
    none_kept: bool = False


class UpNext(Protocol):
    def __call__(self, *, recent: bool, showing: bool) -> list[Path]: ...


class FlickSource(Protocol):
    metadata_root: Path | None
    flips: FlipsKeptElsewhere | None
    keep_shapes: Callable[[bool, bool], None] | None
    trash: FlickTrash | None
    up_next: UpNext | None

    def opening(self, *, recent: bool, shuffled: bool) -> Opening: ...

    def listed(self, *, recent: bool, shuffled: bool) -> list[Path]: ...

    def name_of(self, flick: Path) -> str: ...

    def apply_command(self, command: str, narrow: NarrowSaying) -> bool: ...


@dataclass(frozen=True)
class GenauOutputs:
    notifier: Any
    tcode_sink: Any
    messages: MessageWriter | None = None


STANDARD_SEAMS = EngineSeams(log=logger, off_the_loop=BehindTheLoop)


def seams_that_zoom(zoom: ZoomToFit | ZoomsNothing, seams: EngineSeams = STANDARD_SEAMS) -> EngineSeams:
    return replace(seams, decode=partial(_inside_its_margins, seams.decode, zoom))


def _inside_its_margins(decode, zoom: ZoomToFit | ZoomsNothing, flick: Path) -> list:
    return decode(flick, zoom.shown_part_now(flick))


def a_step_shown_genau_takes(command: str, *, showing: bool) -> bool:
    return showing and bool(command.strip()) and command.split(None, 1)[0].upper() in (NEXT, PREV)


class Genau:
    def __init__(
        self,
        source: FlickSource,
        *,
        settings: GenauSettings,
        channels: GenauChannels,
        outputs: GenauOutputs,
        start_flick: Path | None = None,
        latest: bool = False,
        seams: EngineSeams = STANDARD_SEAMS,
    ) -> None:
        self._source = source
        self._shuffled = settings.shuffle_on_load
        self._recent = latest
        self._notifier = outputs.notifier
        self._messages = outputs.messages
        self._frame = None
        self._flick: Path | None = None
        self._showing = False
        opening = source.opening(recent=latest, shuffled=self._shuffled)
        self._engine = build_genau_engine(
            settings,
            channels,
            FlickLibrary(opening.flicks, start_flick, source.metadata_root, flips=source.flips),
            GenauHost(
                notifier=outputs.notifier,
                tcode_sink=outputs.tcode_sink,
                blit_frame=self._take_frame,
                rescan=self._rescan,
                narrow=None if source.keep_shapes is None else self._kept_to_shapes,
                say_no_other_flicks=self._say_no_other_flicks,
                say=self._say,
                trash=source.trash,
                set_volume=self._the_apps_level_is_the_funestras,
            ),
            seams,
        )
        if opening.none_kept:
            self._engine.narrow(list)
        self._put_up_what_arrived()

    def apply_command(self, command: str) -> bool:
        if a_step_shown_genau_takes(command, showing=self._showing):
            apply_runtime_command(command, self._engine.controls)
            return True
        return self._source.apply_command(command, self._narrow)

    def play(self, flick: Path) -> None:
        self._engine.play(flick)

    @property
    def on_screen(self) -> Path | None:
        return self._engine.current_flick

    def could_not_decode(self, flick: Path) -> bool:
        return self._engine.could_not_decode(flick)

    def take_a_turn(self, flick: Path, its_list: ListItPlaysIn) -> None:
        self._engine.play_in_a_list(flick, its_list)

    def end_its_turn(self) -> None:
        self._engine.play_by_itself()

    def has_whole(self, flick: Path) -> bool:
        return self._engine.current_flick == flick and bool(self._engine.frames_on_screen())

    def tick(self) -> None:
        self._put_up_what_arrived()
        self._engine.refresh()

    def status_fields(self) -> dict[str, str]:
        return {}

    def top_block(self) -> ModeHud:
        flick = self._engine.current_flick
        return ModeHud(video="" if flick is None else self._source.name_of(flick))

    def set_showing(self, showing: bool) -> None:
        self._showing = showing
        self._engine.controls.hud.on = not showing

    def own_frame(self) -> FlickFrame:
        played, count = self._engine.playhead()
        elapsed_s, interval_s = self._engine.time_on_screen
        return FlickFrame(frame=self._frame, played=played, count=count,
                          elapsed_ms=elapsed_s * 1000.0, interval_ms=interval_s * 1000.0,
                          seek_time=lambda ms: self._engine.seek_the_time_on_screen(ms / 1000.0),
                          seek_loop=self._engine.seek, flick=self._flick,
                          frames=self._engine.frames_of(self._flick))

    @property
    def its_own_next(self) -> Path | None:
        return self._engine.next_flick

    def decoded(self, flick: Path) -> FlickFrame | None:
        frames = self._engine.frames_of(flick)
        return FlickFrame(frame=frames[0], count=len(frames), flick=flick, frames=frames) if frames else None

    def send_between_passes(self, now: float) -> None:
        self._engine.controller.send_between_passes(now)

    def close(self) -> None:
        self._engine.close()
        self._notifier.close()

    def _put_up_what_arrived(self) -> None:
        if self._source.up_next is None:
            return
        for flick in self._source.up_next(recent=self._recent, showing=self._showing):
            self._engine.play_next(flick)

    def _listed(self) -> list[Path]:
        return self._source.listed(recent=self._recent, shuffled=self._shuffled)

    def _narrow(self, says: str) -> None:
        self._engine.narrow(self._listed, says=says)

    def _rescan(self, recent: bool) -> list[Path]:
        self._recent = recent
        return self._listed()

    def _kept_to_shapes(self, plays_vr: bool, plays_flat: bool) -> list[Path]:
        self._source.keep_shapes(plays_vr, plays_flat)
        return self._listed()

    def _take_frame(self, frame, flick: Path | None) -> None:
        self._frame, self._flick = frame, flick

    def _say_no_other_flicks(self) -> None:
        if self._messages is not None:
            self._messages.say(no_other_flicks(), level=MessageLevel.WARNING)

    def _say(self, words: str) -> None:
        if self._messages is not None:
            self._messages.say(words, level=MessageLevel.NORMAL)

    @staticmethod
    def _the_apps_level_is_the_funestras(_level: int, _muted: bool) -> None:
        pass
