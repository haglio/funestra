from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from mpv_library_fake import FILE_LOADED, PLAYBACK_RESTART, FakeMpvLibrary

from funestra import render_engine

FRAME_PRESENT = 1
FRAME_REDRAW = 2


class FakeHandle:
    def __init__(self, **_options) -> None:
        self.observers: dict[str, list] = {}
        self.event_callbacks: list = []
        self.duration = self.path = None

    def observe_property(self, name, handler) -> None:
        self.observers.setdefault(name, []).append(handler)

    def register_event_callback(self, callback) -> None:
        self.event_callbacks.append(callback)

    def report(self, name, value) -> None:
        for handler in self.observers.get(name, []):
            handler(name, value)

    def send(self, event_id: int) -> None:
        event = SimpleNamespace(event_id=SimpleNamespace(value=event_id))
        for callback in self.event_callbacks:
            callback(event)

    def command_async(self, *_command, callback=None, **_named) -> None:
        pass


class FakeRenderContext:
    def __init__(self, handle, _api, **_params) -> None:
        self.handle = handle
        handle.render_context = self
        self.frame_waiting = False
        self.next_frame_flags = 0

    def update(self) -> bool:
        waiting, self.frame_waiting = self.frame_waiting, False
        return waiting

    def render(self, **_params) -> None:
        pass

    def announce(self, flags: int) -> None:
        self.frame_waiting = True
        self.next_frame_flags = flags
        if getattr(self, "update_cb", None) is not None:
            self.update_cb()


class FakeRenderParam:
    def __init__(self, name, value) -> None:
        assert name == "next_frame_info"
        self.value = SimpleNamespace(**value)


def _next_frame_info(handle, param) -> None:
    param.value.flags = handle.render_context.next_frame_flags


@pytest.fixture
def engine(monkeypatch):
    fake = FakeMpvLibrary(
        FakeHandle,
        MpvGlGetProcAddressFn=lambda function: function,
        MpvRenderContext=FakeRenderContext,
        MpvRenderParam=FakeRenderParam,
        _mpv_render_context_get_info=_next_frame_info,
    )
    monkeypatch.setattr(render_engine, "_import_mpv", lambda: fake)
    return fake


def test_a_file_asked_for_is_shown_as_itself_only_once_mpv_has_started_it(engine):
    engine = render_engine.MpvRenderEngine(lambda _name: 0)
    handle = engine._mpv
    context = engine._render_context
    flat = Path("C:/videos/flat.mp4")

    engine.load(flat)
    handle.report("path", str(flat))
    handle.send(FILE_LOADED)
    context.announce(FRAME_PRESENT)
    assert engine.has_frame_to_draw
    assert engine.render(0, 16, 9) is None

    handle.send(PLAYBACK_RESTART)
    context.next_frame_flags = FRAME_PRESENT | FRAME_REDRAW

    assert engine.has_frame_to_draw
    assert engine.render(0, 16, 9) == str(flat)


def _from_the_loopback(video: Path) -> str:
    return f"http://127.0.0.1:1/{video.name}"


def _start(engine, video: Path) -> None:
    engine._mpv.report("path", _from_the_loopback(video))
    engine._mpv.send(FILE_LOADED)
    engine._mpv.send(PLAYBACK_RESTART)


def test_a_video_played_from_another_address_is_shown_as_the_video_asked_for_since_the_headset_finds_its_projection_by_it(engine):
    engine = render_engine.MpvRenderEngine(lambda _name: 0, playable=_from_the_loopback)
    wide, staged = Path("C:/videos/wide.mp4"), Path("C:/videos/staged.mp4")

    engine.load(wide)
    _start(engine, wide)
    assert engine.render(0, 16, 9) == str(wide)

    engine.stage_next(staged)
    _start(engine, staged)
    assert engine.render(0, 16, 9) == str(staged)


def _options_mpv_opened_with(monkeypatch, engine, **engine_args) -> dict:
    opened: dict = {}

    def open_mpv(**options):
        opened.update(options)
        return FakeHandle()

    monkeypatch.setattr(engine, "_open_mpv", open_mpv)
    render_engine.MpvRenderEngine(lambda _name: 0, **engine_args)
    return opened


def test_an_offscreen_engine_never_heard_opens_mpv_with_no_sound_track(monkeypatch, engine):
    assert _options_mpv_opened_with(monkeypatch, engine, audio=False)["aid"] == "no"


def test_an_offscreen_engine_that_can_be_heard_leaves_mpv_its_sound_track(monkeypatch, engine):
    assert "aid" not in _options_mpv_opened_with(monkeypatch, engine)


def test_an_offscreen_engine_frames_its_close_ups_for_the_target_it_last_drew_into_as_a_host_with_no_window_per_video_such_as_a_headset_needs(engine):
    engine = render_engine.MpvRenderEngine(lambda _name: 0)

    engine.render(0, 1600, 900)

    assert engine._fit().viewport == (1600, 900)


def test_a_host_told_of_mpvs_updates_is_woken_each_time_mpv_has_a_frame_to_draw(engine):
    engine = render_engine.MpvRenderEngine(lambda _name: 0)
    woken: list[bool] = []

    engine.wake_on_updates(lambda: woken.append(True))
    engine._render_context.announce(FRAME_PRESENT)
    engine._render_context.announce(FRAME_PRESENT)

    assert woken == [True, True]
