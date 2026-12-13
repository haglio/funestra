from __future__ import annotations

import json
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

from .genau_refresh import SEND_THREAD
from .osr2_beat import BEAT_PORTS_ENV, BeatsHeard, DeviceMoving, FlickShowing, Osr2Beat, beat_ports


def the_beat_reaches_no_one(setenv: Callable[[str, str], None]) -> None:
    setenv(BEAT_PORTS_ENV, json.dumps(dict.fromkeys(beat_ports(), 0)))
from .osr2_beat import BeatsHeard, DeviceMoving, FlickShowing, Osr2Beat
from .osr2_beat import BeatsHeard, FlickShowing, Osr2Beat
from .osr2_beat import BeatsHeard, Osr2Beat
from .tcode import POSITION_MAX


def the_library_is(library: Any):
    return patch("funestra.cloud_playback.the_library", return_value=library)


def software_outputs_are(names: frozenset[str]):
    return patch("funestra.audio_outputs.software_outputs", return_value=names)


def broker_pressed(**how: Any):
    return patch("funestra.broker.press", **how)


def engine_will_not_open(refusal: Exception):
    return patch("funestra.mpv_engine.MpvEngine", side_effect=refusal)


def station_opened(**how: Any):
    return patch("funestra.mpv_engine.MpvStation.opened", **how)


def render_engine_radio_station(**how: Any):
    return patch("funestra.render_engine.MpvRenderEngine.radio_station", **how)


@contextmanager
def render_engine_without_mpv(*, sound_routed_to: str | None) -> Iterator[tuple]:
    with patch("funestra.render_engine.MpvRenderEngine.__init__", return_value=None) as built,             patch("funestra.render_engine.MpvRenderEngine.set_muted") as set_muted,             patch("funestra.render_engine.MpvRenderEngine.set_audio_device_matching",
                  return_value=sound_routed_to) as routed:
        yield built, set_muted, routed


class RefusesSeeks:
    _refusals_left = 0
    refused = 0

    def refuse_seeks(self, count: int) -> None:
        self._refusals_left = count

    def refuse_if_asked(self) -> None:
        if self._refusals_left > 0:
            self._refusals_left -= 1
            self.refused += 1
            raise SystemError("Error running mpv command", -12)


class FakeStation:
    def __init__(self, videos: Sequence[Path]) -> None:
        self.videos = list(videos)
        self.heard_at: int | None = None
        self.paused = False
        self.closed = False

    def tune(self, level: int | None) -> None:
        self.heard_at = level

    def set_paused(self, paused: bool) -> None:
        self.paused = paused

    def close(self) -> None:
        self.closed = True


class FakeEngine(RefusesSeeks):
    def __init__(self, duration_ms: float = 5_000.0) -> None:
        self.opened: list[Path] = []
        self.opened_at_clip_seconds: list[float | None] = []
        self.playlist: list[Path] = []
        self.playlist_pos = 0
        self.duration_ms = duration_ms
        self.position_ms = 0.0
        self.frame_rate = 25.0
        self.paused = False
        self.loop_file = False
        self.closed = False
        self.overlays: dict[int, tuple[int, int, object]] = {}
        self.overlays_sent: list[int] = []
        self.overlays_removed: list[int] = []
        self.volume = 100
        self.muted = True
        self.seeks: list[float] = []
        self.speed = 1.0
        self.clip_seconds: float | None = None
        self.showing_image = False
        self.showing_video = True
        self.stations: list[FakeStation] = []
        self.image_time: tuple[float, float] | None = None
        self.image_seeks: list[float] = []
        self.held_for: float | None = None
        self.fix_steps: list[int] = []
        self.source_dims = (0, 0)
        self.ab_loop: tuple[float, float] | None = None
        self.pushes = 0
        self.tiled_to: list[tuple[int, int]] = []
        self.filled: list[tuple[tuple[int, int], bool]] = []
        self.swapped: list[Path] = []
        self.screenshot = None
        self.screenshots = 0
        self.idle = False
        self.stopped = False
        self.settled = 0
        self.points_told: list[tuple] = []
        self.zooms: list[tuple[int, int, int]] = []
        self.pans: list[tuple[int, int]] = []
        self.staged_at: float | None = None
        self.what_mpv_says = ""

    def frame_counts(self) -> tuple[int, int, int]:
        return (0, 0, 0)

    def tile_to_fill(self, window_width: int, window_height: int) -> None:
        self.tiled_to.append((window_width, window_height))

    def fill_height(self, window_width: int, window_height: int, *, on: bool) -> None:
        self.filled.append(((window_width, window_height), on))

    def set_points_of_interest(self, points: tuple) -> None:
        self.points_told.append(points)

    def load(self, path: Path, start_ms: float | None = None) -> None:
        self.opened.append(path)
        self.opened_at_clip_seconds.append(self.clip_seconds)
        self.playlist = [path]
        self.playlist_pos = 0
        self.position_ms = start_ms or 0.0
        self.staged_at = None
        self.idle = False
        self.stopped = False

    def stop(self) -> None:
        self.stopped = True
        self.idle = True
        self.position_ms = 0.0

    def swap_image(self, path: Path) -> None:
        self.swapped.append(path)
        self.playlist[self.playlist_pos] = path

    def stage_next(self, path: Path, start_ms: float | None = None) -> None:
        self._keep_only_what_is_on_screen()
        self.playlist.append(path)
        self.staged_at = start_ms

    def clear_next(self) -> None:
        self._keep_only_what_is_on_screen()

    @property
    def advanced_to_next(self) -> bool:
        return self.playlist_pos >= 1

    def settle_on_the_next(self) -> None:
        self.settled += 1
        self._keep_only_what_is_on_screen()

    def _keep_only_what_is_on_screen(self) -> None:
        self.playlist = self.playlist[self.playlist_pos:self.playlist_pos + 1]
        self.playlist_pos = 0

    @property
    def on_screen(self) -> Path | None:
        return self.playlist[self.playlist_pos] if self.playlist else None

    def set_paused(self, paused: bool) -> None:
        self.paused = paused

    def set_loop_file(self, loop: bool) -> None:
        self.loop_file = loop

    def set_clip_seconds(self, seconds: float) -> None:
        self.clip_seconds = seconds

    def push_still(self) -> None:
        self.pushes += 1

    def seek_image(self, ms: float) -> None:
        self.image_seeks.append(ms)

    def hold_image_for(self, seconds: float | None) -> None:
        self.held_for = seconds or None

    def step_fix(self, steps: int) -> None:
        self.fix_steps.append(steps)

    def zoom_at(self, x: int, y: int, *, steps: int) -> None:
        self.zooms.append((x, y, steps))

    def pan_by(self, dx: int, dy: int) -> None:
        self.pans.append((dx, dy))

    def radio_station(self, videos: Sequence[Path]) -> FakeStation:
        self.stations.append(FakeStation(videos))
        return self.stations[-1]

    def seek_ms(self, ms: float) -> None:
        self.refuse_if_asked()
        self.seeks.append(ms)
        self.position_ms = max(0.0, min(self.duration_ms, ms))

    def set_ab_loop(self, in_ms: float, out_ms: float) -> None:
        self.ab_loop = (in_ms, out_ms)

    def clear_ab_loop(self) -> None:
        self.ab_loop = None

    def set_volume(self, volume: int) -> None:
        self.volume = volume

    def set_muted(self, muted: bool) -> None:
        self.muted = muted

    def set_speed(self, speed: float) -> None:
        self.speed = speed

    def close(self) -> None:
        self.closed = True

    def screenshot_bgra(self):
        self.screenshots += 1
        return self.screenshot

    def overlay(self, ident: int, x: int, y: int, bgra) -> None:
        self.overlays_sent.append(ident)
        self.overlays[ident] = (x, y, bgra)

    def remove_overlay(self, ident: int) -> None:
        self.overlays_removed.append(ident)
        self.overlays.pop(ident, None)

    def run_out(self) -> None:
        if len(self.playlist) > self.playlist_pos + 1:
            self.playlist_pos += 1
            self.position_ms, self.staged_at = self.staged_at or 0.0, None

    @property
    def staged_next(self) -> Path | None:
        tail = self.playlist[self.playlist_pos + 1:]
        return tail[0] if tail else None


RUN_FOR_GOOD = (SEND_THREAD,)


def every_thread_now_but_the_ones_that_run_for_good(*, target, args=(), name=""):
    if name not in RUN_FOR_GOOD:
        target(*args)


class ThreadsAsked:
    def __init__(self) -> None:
        self.named: list[str] = []

    def __call__(self, *, target, args=(), name=""):
        self.named.append(name)
        every_thread_now_but_the_ones_that_run_for_good(target=target, args=args, name=name)


class HeldDecodes:
    def __init__(self) -> None:
        self.holding = False
        self._held = []

    def __call__(self, *, target, args=(), name=""):
        if name in RUN_FOR_GOOD:
            return
        if self.holding:
            self._held.append((target, args))
            return
        target(*args)

    def release(self) -> None:
        self.holding = False
        for target, args in self._held:
            target(*args)
        self._held.clear()


class FakeSink:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.closed = False

    def want(self, wanted: bool) -> None:
        pass

    def send(self, command: str) -> None:
        self.sent.append(command)

    def close(self) -> None:
        self.closed = True


class FakeOsr2:
    def __init__(self, *, standing_at: float = 0.0, hears: bool = True) -> None:
        self.hears = hears
        self.fastest = 0.0
        self._from = self._to = standing_at
        self._started = 0.0
        self._lasts_s = 0.0
        self._clock = 0.0

    def at(self, now: float) -> FakeOsr2:
        self._clock = now
        return self

    @property
    def height(self) -> float:
        if self._clock >= self._started + self._lasts_s:
            return self._to
        done = (self._clock - self._started) / self._lasts_s
        return self._from + (self._to - self._from) * done

    def want(self, wanted: bool) -> None:
        pass

    def send(self, command: str) -> bool:
        if not self.hears:
            return False
        position, interval_ms = command.removeprefix("L0").split("I")
        self._from, self._started = self.height, self._clock
        self._to = int(position) * 100 / POSITION_MAX
        self._lasts_s = max(1, int(interval_ms)) / 1000
        self.fastest = max(self.fastest, abs(self._to - self._from) / self._lasts_s)
        return True

    def close(self) -> None:
        pass


class FakeNotifier:
    def __init__(self) -> None:
        self.flicks: list[Path] = []
        self.visible: list[bool] = []
        self.closed = False

    def notify_flick(self, path: Path) -> None:
        self.flicks.append(path)

    def notify_visible(self, is_visible: bool) -> None:
        self.visible.append(is_visible)

    def close(self) -> None:
        self.closed = True


class BeatInProcess:
    def __init__(self, own: str, clock=lambda: 1000.0) -> None:
        self._own, self._clock = own, clock
        self._heard = BeatsHeard(own)
        self.told: list[Osr2Beat | None] = []
        self.shown: list[FlickShowing | None] = []
        self._showing_heard: FlickShowing | None = None
        self.closed = False

    def other_tells(self, beat: Osr2Beat) -> None:
        self._heard.told(beat)

    def other_shows(self, showing: FlickShowing | None) -> None:
        self._showing_heard = showing

    def heard(self, *, now: float, waiting_up_to: float = 0.0) -> Osr2Beat | None:
        return self._heard.freshest(now)

    def flick_showing(self, *, now: float, waiting_up_to: float = 0.0) -> FlickShowing | None:
        return self._showing_heard

    def show(self, showing: FlickShowing | None) -> None:
        self.shown.append(showing)

    @property
    def last_shown(self) -> FlickShowing | None:
        return self.shown[-1] if self.shown else None

    def tell(self, phase: float, *, loop_seconds: float,
             moving: DeviceMoving | None = None) -> None:
        self.told.append(Osr2Beat(self._own, phase, self._clock(), loop_seconds, moving))

    def stop(self) -> None:
        if self.told and self.told[-1] is not None:
            self.told.append(None)

    @property
    def last_told(self) -> Osr2Beat | None:
        return self.told[-1] if self.told else None

    def close(self) -> None:
        self.closed = True
