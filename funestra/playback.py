from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from pathlib import Path

from shared_ui.geometry import PORTRAIT, geometry_of_size

from .cloud_playback import LOOKED_AHEAD, LOOKED_BACK
from .funscript import Funscript
from .lineup import Lineup
from .play_points import PlayPoints
from .playback_rate import NORMAL_RATE, clamp_rate
from .playback_setup import PLAIN_PLAYBACK, PlaybackSetup
from .playlist import PlaylistItem, loop_of
from .rides_along import RidesAlong, funscripts_of, genaus_of, points_of_interest_of
from .scripted_device import ScriptedDevice
from .seeking import OwedSeek, seek_if_taken

logger = logging.getLogger(__name__)

LOOK_AHEAD_MS = 15_000

_CLIPS_LAID_AHEAD = 4

_NO_CLIP_SECONDS = "no clip seconds"
_THE_HOST = "the host"


class Playback:
    def __init__(
        self,
        playlist: list[Path],
        *,
        engine,
        setup: PlaybackSetup = PLAIN_PLAYBACK,
    ) -> None:
        self._lineup = Lineup(playlist)
        self._rides = RidesAlong(setup.funscripts, setup.points_of_interest,
                                 in_genau=setup.in_genau)
        self._loop = setup.loop
        self._device = ScriptedDevice(setup.tcode, enabled=False)
        self._engine = engine
        self._points_told: tuple = ()
        self._paused, self._locked = setup.start_paused, setup.locked
        self._held_by: frozenset[str] = frozenset()
        self._covered = False
        self._speed = NORMAL_RATE
        self._loads = 0
        self._clock = setup.clock
        self._behind = setup.behind
        self._lap = setup.lap
        self._look_ahead = setup.look_ahead
        self._rolled_at: float | None = None
        self._asked_load = self._asked_step = 0
        self._play_points = setup.play_points or PlayPoints(None)
        self._owed_seek = OwedSeek()
        self._switching_versions = False
        self._mark: int | None = None
        self._ab_loop: tuple[int, int] | None = None
        self._funscripts_on = True
        if setup.locked:
            engine.set_loop_file(True)
        self.load(0)

    @property
    def loop(self) -> str | None:
        return self._loop

    @property
    def is_paused(self) -> bool:
        return self._paused or self._covered

    @property
    def is_locked(self) -> bool:
        return self._locked

    @property
    def current_video(self) -> Path | None:
        return None if self.has_nothing_to_play else self._lineup.current

    @property
    def index(self) -> int:
        return self._lineup.index

    @property
    def loads(self) -> int:
        return self._loads

    @property
    def asked_load(self) -> int:
        return self._asked_load

    @property
    def asked_step(self) -> int:
        return self._asked_step

    @property
    def switching_versions(self) -> bool:
        return self._switching_versions

    @property
    def portrait(self) -> bool | None:
        width, height = self._engine.source_dims
        return geometry_of_size(width, height) == PORTRAIT if width and height else None

    def funscript_of(self, video: Path) -> Path | None:
        return self._rides.funscript_path(video)

    @property
    def current_funscript(self) -> Funscript | None:
        if self.has_nothing_to_play:
            return None
        return self._rides.funscript(self.showing, self.current_video)

    def set_funscripts_on(self, on: bool) -> None:
        self._funscripts_on = on

    @property
    def funscript_as_played(self) -> Funscript | None:
        script = self.current_funscript
        if script is None or not self._funscripts_on:
            return None
        if self._ab_loop is not None:
            return script.looped(*self._ab_loop)
        if self._holds:
            return script.looped(0, round(self._engine.duration_ms))
        return self._carried_into_the_next(script)

    def _carried_into_the_next(self, script: Funscript) -> Funscript:
        duration = round(self._engine.duration_ms)
        if duration <= 0:
            return script
        laid_out, seam = script, duration
        for video in self._lineup.coming_up(_CLIPS_LAID_AHEAD):
            coming = self._rides.funscript_once_read(video, self._behind)
            if coming is None or not coming.actions:
                break
            laid_out = laid_out.followed_by(coming, seam, horizon_ms=LOOK_AHEAD_MS)
            seam += max(1, coming.actions[-1][0])
            if seam > duration + LOOK_AHEAD_MS:
                break
        return laid_out

    @property
    def has_funscript(self) -> bool:
        return self.current_funscript is not None

    @property
    def funscript_resting(self) -> bool:
        return self._rest_of_the_funscript() is True

    @property
    def funscript_driving(self) -> bool:
        return self._rest_of_the_funscript() is False

    def _rest_of_the_funscript(self) -> bool | None:
        script = self.funscript_as_played
        return None if script is None else script.is_resting_at(int(self.position_ms))

    def set_tcode_enabled(self, enabled: bool) -> None:
        self._device.set_enabled(enabled)

    def take_the_device_over(self) -> None:
        self._device.take_over()

    @property
    def max_intensity(self) -> int:
        return self._device.max_intensity

    def set_max_intensity(self, max_intensity: int) -> None:
        self._device.set_max_intensity(max_intensity)

    @property
    def showing(self) -> Path:
        return self._lineup.showing

    @property
    def idle(self) -> bool:
        return self._engine.idle

    def let_go(self) -> None:
        self._engine.stop()

    def step_version(self, versions: Sequence[Path | PlaylistItem], delta: int) -> None:
        if self._lineup.step_version([self._version_file_of(version) for version in versions],
                                     delta):
            self.load(self.index)
            self._switching_versions = True

    def _version_file_of(self, version: Path | PlaylistItem) -> Path:
        if isinstance(version, PlaylistItem):
            self._take_what_rides_along(version)
            return version.path
        return Path(version)

    def forget_versions(self) -> None:
        self._lineup.forget_versions()

    @property
    def name_on_screen(self) -> str:
        if self.has_nothing_to_play:
            return ""
        name = self.current_video.stem
        if not self._switching_versions and self.showing == self.current_video:
            return name
        return f"{name} ({self.showing.name})"

    @property
    def playlist(self) -> list[Path]:
        return self._lineup.videos

    @property
    def playlist_length(self) -> int:
        return len(self._lineup)

    @property
    def position_ms(self) -> float:
        return self._engine.position_ms

    @property
    def duration_ms(self) -> float:
        return self._engine.duration_ms

    @property
    def left_ms(self) -> float | None:
        if self._paused or self._locked:
            return None
        if self.showing_image:
            elapsed_ms, hold_ms = self._engine.image_time or (0.0, 0.0)
            return max(hold_ms - elapsed_ms, 0.0) if hold_ms else None
        duration_ms = self._engine.duration_ms
        if not duration_ms:
            return None
        return max(duration_ms - self._engine.position_ms, 0.0) / (self._speed or NORMAL_RATE)

    @property
    def showing_image(self) -> bool:
        return self._lineup.an_image_was_put_up or self._engine.showing_image

    @property
    def silent(self) -> bool | None:
        if self.showing_image:
            return True
        has_sound = self._engine.has_sound
        return None if has_sound is None else not has_sound

    @property
    def opening(self) -> bool:
        return self._engine.opening

    @property
    def genaus_item(self) -> Path | None:
        return self._if_genaus(self.current_video)

    @property
    def genaus_next(self) -> Path | None:
        return None if self.has_nothing_to_play else self._if_genaus(self.coming)

    def _if_genaus(self, video: Path | None) -> Path | None:
        return video if video is not None and self._rides.plays_in_genau(video) else None

    def go_to_genaus(self, flick: Path) -> bool:
        listed_at = self._lineup.place_of(flick)
        if listed_at is None or self._if_genaus(flick) is None:
            return False
        self.load(listed_at)
        return True

    def go_on_past_genaus_items(self) -> None:
        kinos = self._lineup.next_one_that(lambda video: not self._rides.plays_in_genau(video))
        if self.genaus_item is not None and kinos is not None:
            self.load(kinos)

    def go_on(self) -> None:
        self.step(1)
        self._rolled_at = self._clock()

    def step(self, delta: int, *, pressed_at: float | None = None) -> None:
        if self._moved_on_by_itself_since(pressed_at):
            logger.info("A step pressed at %.3f was already done: the video moved on by itself",
                        pressed_at)
            return
        self.load(self.index + delta)
        self._asked_load, self._asked_step = self._loads, delta

    def _moved_on_by_itself_since(self, pressed_at: float | None) -> bool:
        return None not in (pressed_at, self._rolled_at) and self._rolled_at > pressed_at

    def seek_by(self, delta_ms: float) -> None:
        self.seek_to(self._engine.position_ms + delta_ms)

    def seek_to(self, ms: float) -> None:
        self._owed_seek.owe(ms)
        self._owed_seek.pay(self._engine, self._seek_now)

    def _seek_now(self, ms: float) -> bool:
        floor = 0.0 if self._mark is None else float(self._mark)
        target = max(floor, min(self._engine.duration_ms, ms))
        taken = seek_if_taken(self._engine, target)
        if taken:
            self._device.take_over()
        return taken

    @property
    def mark(self) -> int | None:
        return self._mark

    def set_mark(self, in_ms: int | None) -> None:
        self._mark = in_ms

    @property
    def ab_loop(self) -> tuple[int, int] | None:
        return self._ab_loop

    def set_ab_loop(self, in_ms: int, out_ms: int) -> None:
        self._mark = None
        self._ab_loop = (in_ms, out_ms)
        self._engine.set_ab_loop(in_ms, out_ms)

    def clear_ab_loop(self) -> None:
        self._mark = None
        self._ab_loop = None
        self._engine.clear_ab_loop()

    def set_paused(self, paused: bool) -> None:
        self._pause_as_told(paused, self._covered)

    def set_covered(self, covered: bool) -> None:
        self._pause_as_told(self._paused, covered)

    def _pause_as_told(self, paused: bool, covered: bool) -> None:
        was_paused = self.is_paused
        self._paused, self._covered = paused, covered
        if self.is_paused == was_paused:
            return
        self._engine.set_paused(self.is_paused)
        if was_paused:
            self._device.resume_at(self._engine.position_ms)

    @property
    def speed(self) -> float:
        return self._speed

    def set_speed(self, speed: float) -> None:
        self._speed = clamp_rate(speed)
        self._engine.set_speed(self._speed)
        self._device.take_over()

    def set_clip_seconds(self, seconds: float) -> None:
        self._engine.set_clip_seconds(seconds)
        self.set_held(not seconds, by=_NO_CLIP_SECONDS)

    def hold_image_for(self, seconds: float) -> None:
        self._engine.hold_image_for(seconds)

    def step_fix(self, steps: int) -> None:
        self._engine.step_fix(steps)

    def show_frame(self, frame: Path) -> None:
        self._lineup.put_up(frame)
        self._engine.swap_image(frame)
        self._stage_next()
        self._tell_the_places()

    def clear_frame(self) -> None:
        if self._lineup.take_down_the_frame():
            self._engine.swap_image(self.showing)
            self._stage_next()
            self._tell_the_places()

    def _tell_the_places(self) -> None:
        points = self._rides.points(self._lineup.on_screen)
        if points != self._points_told:
            self._points_told = points
            self._engine.set_points_of_interest(points)

    def set_locked(self, locked: bool, *, aimed_at: PlaylistItem | None = None) -> None:
        if aimed_at is not None and aimed_at.path != self.current_video:
            if not locked:
                return
            self.play_item(aimed_at)
        self._locked = locked
        self._hold_or_roll()

    def set_held(self, held: bool, *, by: str = _THE_HOST) -> None:
        holders = self._held_by | {by} if held else self._held_by - {by}
        if holders != self._held_by:
            self._held_by = holders
            self._hold_or_roll()

    def toggle_lock(self, *, aimed_at: PlaylistItem | None = None) -> None:
        gone_from_the_screen = aimed_at is not None and aimed_at.path != self.current_video
        self.set_locked(gone_from_the_screen or not self._locked, aimed_at=aimed_at)

    @property
    def coming(self) -> Path | None:
        return None if self._lineup.rolls_onto_itself else self._lineup.listed_after_the_roll

    @property
    def _holds(self) -> bool:
        return self._locked or bool(self._held_by)

    def _hold_or_roll(self) -> None:
        self._engine.set_loop_file(self._holds)
        if self._holds:
            self._engine.clear_next()
        else:
            self._stage_next()

    def advance(self) -> None:
        if self.has_nothing_to_play:
            return
        lap = self._lap
        self._owed_seek.pay(self._engine, self._seek_now)
        lap("playback paying an owed seek")
        position_ms = self._engine.position_ms
        self._play_points.observe(self.current_video, position_ms, self._engine.duration_ms)
        lap("playback noting where it is")
        if self.is_paused:
            return
        rolled = self.follow_a_roll()
        script = self.funscript_as_played
        lap("playback laying out the funscript")
        self._device.follow(position_ms, script, speed=self._speed,
                            rolled=rolled, over_an_image=self._engine.showing_image)
        lap("playback driving the device")

    def follow_a_roll(self) -> bool:
        if not self._engine.advanced_to_next:
            return False
        lap = self._lap
        self._play_points.ended()
        self._lineup.roll()
        self._rolled_at = self._clock()
        self._mark = None
        self._ab_loop = None
        self._loads += 1
        self._engine.settle_on_the_next()
        lap("playback clearing the spent item")
        self._stage_next()
        lap("playback staging the next item")
        self._owed_seek.owe(None)
        self._tell_the_places()
        lap("playback telling the item's places")
        return True

    def discard(self, video: Path | None = None) -> None:
        if video is not None and video != self.current_video:
            self._lineup.drop(video)
            self._stage_next()
            return
        if self._lineup.discard():
            self.load(self.index)

    def play_item(self, item: PlaylistItem) -> None:
        self._take_what_rides_along(item)
        self.play_file(item.path)

    def play_item_next(self, item: PlaylistItem) -> None:
        self._take_what_rides_along(item)
        self.play_next(item.path)

    def _take_what_rides_along(self, item: PlaylistItem) -> None:
        self._rides.take(item.path, item.funscript, item.points_of_interest, in_genau=item.in_genau)

    def play_file(self, video: Path, funscript: Path | None = None,
                  points_of_interest: tuple = ()) -> None:
        self._rides.take(video, funscript, points_of_interest)
        listed_at = self._lineup.place_of(video)
        if listed_at is not None:
            self.load(listed_at)
            return
        self._lineup.put_next(video)
        self.load(self.index + 1)

    def play_next(self, video: Path, funscript: Path | None = None,
                  points_of_interest: tuple = ()) -> None:
        self._rides.take(video, funscript, points_of_interest)
        if video == self.current_video:
            return
        self._lineup.put_next(video)
        self._stage_next()

    def load_playlist(
        self, playlist: list[Path], funscripts: Mapping[Path, Path] | None = None,
        points_of_interest: Mapping[Path, tuple] | None = None,
    ) -> None:
        self._loop = None
        self._lineup.start_over_with(playlist)
        self._rides = RidesAlong(funscripts, points_of_interest, read_before=self._rides)
        self.load(0)

    def replace_playlist(
        self, playlist: list[Path], funscripts: Mapping[Path, Path] | None = None,
        points_of_interest: Mapping[Path, tuple] | None = None, *, loop: str | None = None,
    ) -> None:
        self._take(playlist, RidesAlong(funscripts, points_of_interest, read_before=self._rides),
                   loop)

    def take_the_list(self, items: Sequence[PlaylistItem]) -> None:
        rides = RidesAlong(funscripts_of(items), points_of_interest_of(items),
                           in_genau=genaus_of(items), read_before=self._rides)
        self._take([item.path for item in items], rides, loop_of(items))

    def _take(self, playlist: list[Path], rides: RidesAlong, loop: str | None) -> None:
        self._loop = loop
        stands_on_what_is_on_screen = self._lineup.take(playlist)
        self._rides = rides
        if stands_on_what_is_on_screen:
            self._stage_next()
        else:
            self.load(0)
        self._tell_the_places()

    @property
    def has_nothing_to_play(self) -> bool:
        return not self._lineup

    def load(self, index: int) -> None:
        if self.has_nothing_to_play:
            self._engine.stop()
            return
        self._play_points.leave()
        self._switching_versions = False
        self._lineup.stand_at(index)
        self._loads += 1
        video = self.showing
        logger.info("Loading: %s", video.name)
        self.clear_ab_loop()
        lap = self._lap
        self._engine.load(video, start_ms=self._place_to_open(self.current_video))
        lap("playback opening the item")
        self._engine.set_paused(self.is_paused)
        lap("playback telling it to play or pause")
        self._stage_next()
        lap("playback staging the next item")
        self._owed_seek.owe(None)
        self._device.start_an_item()
        self._tell_the_places()
        lap("playback telling the item's places")

    def _stage_next(self) -> None:
        if self.has_nothing_to_play:
            return
        self._look_ahead.see([(video, self._place_to_open(video))
                              for video in self._lineup.neighbors(ahead=LOOKED_AHEAD, back=LOOKED_BACK)])
        if self._holds:
            return
        listed = self._lineup.listed_after_the_roll
        self._engine.stage_next(
            self._lineup.what_the_roll_puts_up,
            start_ms=None if listed == self.current_video else self._place_to_open(listed))

    def _place_to_open(self, video: Path) -> int | None:
        return self._play_points.point_for(video) or None

    def close(self) -> None:
        self._play_points.leave()
        self._device.close()
        self._engine.close()
