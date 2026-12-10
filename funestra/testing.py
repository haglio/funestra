from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

from .genau_engine import UDP_READER_THREAD
from .genau_refresh import SEND_THREAD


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

    @property
    def pace_s(self) -> float | None:
        return self.clip_seconds

    @property
    def opened_at_pace(self) -> list[float | None]:
        return self.opened_at_clip_seconds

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


RUN_FOR_GOOD = (UDP_READER_THREAD, SEND_THREAD)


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
