from __future__ import annotations

import weakref
from pathlib import Path

import numpy as np
import pytest
from funestra_fakes import HeldThreads

import funestra.frame_scaling as module
from funestra.flick_overlay import (
    BACKDROP_OVERLAY_ID,
    FIRST_TILE_OVERLAY_ID,
    FlickFrame,
    FlickOverlay,
)
from funestra.funestra import Funestra
from funestra.hud_corners import CORNER_PLUS_OVERLAY_ID
from funestra.hud_overlay import HUD_OVERLAY_ID
from funestra.testing import FakeEngine


def _frame(width: int, height: int, rgb=(10, 20, 30)) -> np.ndarray:
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:, :] = rgb
    return frame


def _put_up(overlay: FlickOverlay, up: FlickFrame, viewport: tuple[int, int], *,
            then: FlickFrame | None = None, fills_height: bool = False) -> None:
    overlay.get_ready([up] if then is None else [up, then], viewport, fills_height=fills_height)
    overlay.show(up, viewport, fills_height=fills_height)


def test_a_frame_is_put_up_over_a_black_backdrop_scaled_to_the_window():
    engine = FakeEngine()

    _put_up(FlickOverlay(engine), FlickFrame(frame=_frame(16, 8)), viewport=(64, 32))

    assert set(engine.overlays) == {BACKDROP_OVERLAY_ID, FIRST_TILE_OVERLAY_ID}
    x, y, backdrop = engine.overlays[BACKDROP_OVERLAY_ID]
    assert (x, y, backdrop.shape) == (0, 0, (32, 64, 4))
    assert backdrop[0, 0].tolist() == [0, 0, 0, 255]
    x, y, tile = engine.overlays[FIRST_TILE_OVERLAY_ID]
    assert (x, y, tile.shape) == (0, 0, (32, 64, 4))
    assert tile[0, 0].tolist() == [30, 20, 10, 255]


def test_filling_the_height_of_a_tall_window_cuts_equal_sides_off_a_landscape_frame():
    engine = FakeEngine()
    frame = _frame(40, 10)
    frame[:, :17] = (255, 0, 0)
    frame[:, 22:] = (0, 0, 255)

    _put_up(FlickOverlay(engine), FlickFrame(frame=frame), viewport=(20, 40), fills_height=True)

    x, y, tile = engine.overlays[FIRST_TILE_OVERLAY_ID]
    assert (x, y, tile.shape) == (0, 0, (40, 20, 4))
    assert {tuple(pixel) for pixel in tile[20].tolist()} == {(30, 20, 10, 255)}


def test_filling_the_height_of_a_wide_window_fits_the_frame_as_before():
    filled, fitted = FakeEngine(), FakeEngine()

    _put_up(FlickOverlay(filled), FlickFrame(frame=_frame(16, 8)), viewport=(64, 32), fills_height=True)
    _put_up(FlickOverlay(fitted), FlickFrame(frame=_frame(16, 8)), viewport=(64, 32))

    assert filled.overlays[FIRST_TILE_OVERLAY_ID][:2] == fitted.overlays[FIRST_TILE_OVERLAY_ID][:2]


def test_a_portrait_frame_is_tiled_across_the_window_as_a_portrait_video_is():
    engine = FakeEngine()

    _put_up(FlickOverlay(engine), FlickFrame(frame=_frame(8, 16)), viewport=(64, 32))

    tiles = [engine.overlays[FIRST_TILE_OVERLAY_ID + i] for i in range(4)]
    assert [(x, y, bgra.shape) for x, y, bgra in tiles] == [
        (0, 0, (32, 16, 4)), (16, 0, (32, 16, 4)), (32, 0, (32, 16, 4)), (48, 0, (32, 16, 4))]
    assert FIRST_TILE_OVERLAY_ID + 4 not in engine.overlays


def test_a_window_taller_than_it_is_wide_shows_one_portrait_frame_as_it_does_one_portrait_video():
    engine = FakeEngine()

    _put_up(FlickOverlay(engine), FlickFrame(frame=_frame(4, 16)), viewport=(24, 32))

    assert engine.overlays[FIRST_TILE_OVERLAY_ID][:2] == (8, 0)
    assert FIRST_TILE_OVERLAY_ID + 1 not in engine.overlays


def test_a_frame_as_wide_as_the_window_reaches_both_its_sides():
    engine = FakeEngine()

    for width in range(40, 200, 7):
        _put_up(FlickOverlay(engine), FlickFrame(frame=_frame(width, 10)), viewport=(1283, 1000))

        x, _y, tile = engine.overlays[FIRST_TILE_OVERLAY_ID]
        assert (x, tile.shape[1]) == (0, 1283)


def test_a_frame_wider_than_the_window_fits_its_width_and_sits_in_the_middle():
    engine = FakeEngine()

    _put_up(FlickOverlay(engine), FlickFrame(frame=_frame(32, 8)), viewport=(32, 32))

    x, y, tile = engine.overlays[FIRST_TILE_OVERLAY_ID]
    assert (x, y, tile.shape) == (0, 12, (8, 32, 4))


def test_hidden_it_takes_down_everything_it_put_up():
    engine = FakeEngine()
    overlay = FlickOverlay(engine)
    _put_up(overlay, FlickFrame(frame=_frame(8, 16)), viewport=(64, 32))

    overlay.hide()

    assert engine.overlays == {}


def test_fewer_tiles_than_before_take_the_stale_ones_down():
    engine = FakeEngine()
    overlay = FlickOverlay(engine)
    _put_up(overlay, FlickFrame(frame=_frame(8, 16)), viewport=(64, 32))

    _put_up(overlay, FlickFrame(frame=_frame(8, 16)), viewport=(40, 32))

    assert sorted(engine.overlays) == [BACKDROP_OVERLAY_ID, FIRST_TILE_OVERLAY_ID, FIRST_TILE_OVERLAY_ID + 1]


class SpyEngine(FakeEngine):
    def __init__(self) -> None:
        super().__init__()
        self.put_up: list[int] = []

    def overlay(self, ident: int, x: int, y: int, bgra) -> None:
        super().overlay(ident, x, y, bgra)
        self.put_up.append(ident)


def test_a_flick_coming_up_is_up_before_its_backdrop_so_mpv_never_draws_the_backdrop_alone():
    engine = SpyEngine()

    _put_up(FlickOverlay(engine), FlickFrame(frame=_frame(8, 16)), viewport=(40, 32))

    assert engine.put_up == [FIRST_TILE_OVERLAY_ID, FIRST_TILE_OVERLAY_ID + 1, BACKDROP_OVERLAY_ID]


def test_the_same_frame_in_the_same_window_is_not_put_up_twice():
    engine = SpyEngine()
    overlay = FlickOverlay(engine)
    frame = _frame(16, 8)

    _put_up(overlay, FlickFrame(frame=frame), viewport=(64, 32))
    _put_up(overlay, FlickFrame(frame=frame), viewport=(64, 32))

    assert engine.put_up == [FIRST_TILE_OVERLAY_ID, BACKDROP_OVERLAY_ID]


@pytest.fixture
def scaled(monkeypatch) -> list[int]:
    made: list[int] = []
    real = module.scaled_bgra
    monkeypatch.setattr(module, "scaled_bgra",
                        lambda frame, size: made.append(int(frame[0, 0, 0])) or real(frame, size))
    return made


_ALPHA = Path("alpha.mp4")
_BETA = Path("beta.mp4")
_WINDOW = (64, 32)
_ONE_SCALED_FRAME = 64 * 32 * 4


def _frames(length: int, *, starting_at: int = 0) -> list[np.ndarray]:
    return [_frame(16, 8, rgb=(starting_at + index, 0, 0)) for index in range(length)]


def _up(frames: list[np.ndarray], index: int = 0, *, flick: Path = _ALPHA) -> FlickFrame:
    return FlickFrame(frame=frames[index], count=len(frames), flick=flick, frames=frames)


def _red_of_the_tile_up(engine: FakeEngine) -> int:
    return int(engine.overlays[FIRST_TILE_OVERLAY_ID][2][0, 0, 2])


def test_the_window_s_thread_scales_no_frame_of_a_flick_coming_up_playing_or_played_again(scaled):
    threads = HeldThreads()
    overlay = FlickOverlay(FakeEngine(), side_by_side=threads)
    coming, playing = _up(_frames(3)), _frames(3)

    for _pass in range(3):
        overlay.hide()
        overlay.get_ready([coming], _WINDOW)
    for index in (0, 1, 2, 1, 0):
        _put_up(overlay, _up(playing, index), _WINDOW, then=coming)

    assert scaled == []


def test_a_flick_coming_up_is_ready_once_all_its_frames_are_scaled_and_then_shows_each_at_once(scaled):
    engine, threads = FakeEngine(), HeldThreads()
    overlay = FlickOverlay(engine, side_by_side=threads)
    frames = _frames(4)
    was_ready = [overlay.has_ready(_up(frames))]

    overlay.get_ready([_up(frames)], _WINDOW)
    threads.do(3)
    was_ready.append(overlay.has_ready(_up(frames)))
    threads.do()
    was_ready.append(overlay.has_ready(_up(frames)))
    shown = []
    for index in range(4):
        _put_up(overlay, _up(frames, index), _WINDOW)
        shown.append(_red_of_the_tile_up(engine))

    assert (was_ready, shown, scaled) == ([False, False, True], [0, 1, 2, 3], [0, 1, 2, 3])


def test_a_flick_played_round_and_back_has_each_frame_scaled_once(scaled):
    overlay = FlickOverlay(FakeEngine())
    frames = _frames(4)

    for index in (0, 1, 2, 3, 2, 1, 0, 1, 2, 3):
        _put_up(overlay, _up(frames, index), _WINDOW)

    assert scaled == [0, 1, 2, 3]


def test_a_frame_not_scaled_yet_leaves_the_last_one_up():
    engine, threads = FakeEngine(), HeldThreads()
    overlay = FlickOverlay(engine, side_by_side=threads)
    frames = _frames(3)
    _put_up(overlay, _up(frames), _WINDOW)
    threads.do(1)
    _put_up(overlay, _up(frames), _WINDOW)

    _put_up(overlay, _up(frames, 2), _WINDOW)
    while_it_is_not_scaled = _red_of_the_tile_up(engine)
    threads.do()
    _put_up(overlay, _up(frames, 2), _WINDOW)

    assert (while_it_is_not_scaled, _red_of_the_tile_up(engine)) == (0, 2)


def test_until_a_flick_s_first_frame_is_scaled_what_was_on_screen_stays_uncovered():
    engine = FakeEngine()

    _put_up(FlickOverlay(engine, side_by_side=HeldThreads()), _up(_frames(3)), _WINDOW)

    assert engine.overlays == {}


def test_a_flick_is_scaled_nearest_the_frame_on_screen_first_since_it_is_scrubbed_from_there(scaled):
    _put_up(FlickOverlay(FakeEngine()), _up(_frames(5), 2), _WINDOW)

    assert scaled == [2, 1, 3, 0, 4]


def test_the_flick_on_screen_is_scaled_before_the_one_coming_up(scaled):
    threads = HeldThreads()
    overlay = FlickOverlay(FakeEngine(), side_by_side=threads)

    _put_up(overlay, _up(_frames(2)), _WINDOW, then=_up(_frames(2, starting_at=10), flick=_BETA))
    threads.do()

    assert scaled == [0, 1, 10, 11]


def test_a_flick_is_asked_to_be_scaled_once_and_not_on_every_pass():
    threads = HeldThreads()
    overlay = FlickOverlay(FakeEngine(), side_by_side=threads)
    frames = _frames(3)

    for _pass in range(4):
        _put_up(overlay, _up(frames), _WINDOW)

    assert len(threads.jobs) == 3


def test_a_flick_that_has_left_the_screen_is_not_scaled(scaled):
    threads = HeldThreads()
    overlay = FlickOverlay(FakeEngine(), side_by_side=threads)
    _put_up(overlay, _up(_frames(3)), _WINDOW)

    _put_up(overlay, _up(_frames(1, starting_at=9), flick=_BETA), _WINDOW)
    threads.do()

    assert scaled == [9]


def test_a_frame_whose_flick_left_while_it_was_being_scaled_is_not_kept(monkeypatch):
    overlay = FlickOverlay(FakeEngine())
    real, beta = module.scaled_bgra, _up(_frames(1), flick=_BETA)

    def scale(frame, size):
        monkeypatch.setattr(module, "scaled_bgra", real)
        _put_up(overlay, beta, _WINDOW)
        return real(frame, size)

    monkeypatch.setattr(module, "scaled_bgra", scale)
    _put_up(overlay, _up(_frames(1)), _WINDOW)

    assert overlay.scaled_frames_kept == 1


def test_a_frame_that_could_not_be_scaled_is_scaled_at_the_next_pass(monkeypatch):
    engine, threads = FakeEngine(), HeldThreads()
    overlay = FlickOverlay(engine, side_by_side=threads)
    flick, real = _up(_frames(1)), module.scaled_bgra
    _put_up(overlay, flick, _WINDOW)

    def out_of_memory(_frame, _size):
        raise MemoryError

    monkeypatch.setattr(module, "scaled_bgra", out_of_memory)
    threads.do()
    monkeypatch.setattr(module, "scaled_bgra", real)
    _put_up(overlay, flick, _WINDOW)
    threads.do()
    _put_up(overlay, flick, _WINDOW)

    assert FIRST_TILE_OVERLAY_ID in engine.overlays


def test_running_out_of_memory_is_said_once_until_there_is_memory_again(monkeypatch, caplog):
    overlay = FlickOverlay(FakeEngine())
    flick = _up(_frames(2))

    def out_of_memory(_frame, _size):
        raise MemoryError

    monkeypatch.setattr(module, "scaled_bgra", out_of_memory)
    for _pass in range(3):
        _put_up(overlay, flick, _WINDOW)

    assert len(caplog.records) == 1


def test_a_flick_too_long_for_the_room_keeps_only_the_frames_nearest_the_one_on_screen(scaled):
    overlay = FlickOverlay(FakeEngine(), cache_bytes=3 * _ONE_SCALED_FRAME)
    frames = _frames(6)
    kept = []

    for index in range(6):
        _put_up(overlay, _up(frames, index), _WINDOW)
        kept.append(overlay.scaled_frames_kept)

    assert (max(kept), scaled) == (3, [0, 1, 2, 3, 4, 5])


def test_a_flick_too_long_for_the_room_is_ready_once_the_room_is_full():
    overlay = FlickOverlay(FakeEngine(), cache_bytes=2 * _ONE_SCALED_FRAME)
    coming = _up(_frames(5))

    overlay.get_ready([coming], _WINDOW)

    assert (overlay.has_ready(coming), overlay.scaled_frames_kept) == (True, 2)


def test_the_flick_on_screen_and_the_one_coming_up_share_the_room(scaled):
    overlay = FlickOverlay(FakeEngine(), cache_bytes=3 * _ONE_SCALED_FRAME)

    _put_up(overlay, _up(_frames(2)), _WINDOW, then=_up(_frames(2, starting_at=10), flick=_BETA))

    assert (scaled, overlay.scaled_frames_kept) == ([0, 1, 10], 3)


def test_the_next_flick_coming_up_lets_go_of_the_last_one_s_frames():
    overlay = FlickOverlay(FakeEngine())
    frames = _frames(2)
    _put_up(overlay, _up(frames), _WINDOW)
    last_flick_s_frame = weakref.ref(frames[0])
    del frames

    _put_up(overlay, _up(_frames(1), flick=_BETA), _WINDOW)

    assert last_flick_s_frame() is None
    assert overlay.scaled_frames_kept == 1


def test_a_flick_whose_turn_is_over_stays_scaled_for_the_next_time_round_until_another_is_coming_up():
    overlay = FlickOverlay(FakeEngine())
    flick = _up(_frames(3))
    _put_up(overlay, flick, _WINDOW)

    overlay.hide()
    overlay.get_ready([], _WINDOW)
    between_turns = overlay.has_ready(flick)
    overlay.get_ready([_up(_frames(1), flick=_BETA)], _WINDOW)

    assert (between_turns, overlay.has_ready(flick), overlay.scaled_frames_kept) == (True, False, 1)


@pytest.mark.parametrize("changed", [
    {"viewport": (32, 16)}, {"viewport": (16, 32), "fills_height": True}])
def test_a_window_that_changes_keeps_the_old_frame_up_until_one_is_scaled_for_it(changed, scaled):
    engine, threads = FakeEngine(), HeldThreads()
    overlay = FlickOverlay(engine, side_by_side=threads)
    flick = _up(_frames(2))
    _put_up(overlay, flick, _WINDOW)
    threads.do()
    _put_up(overlay, flick, _WINDOW)
    before = engine.overlays[FIRST_TILE_OVERLAY_ID]
    scaled.clear()

    _put_up(overlay, flick, **changed)
    on_the_window_s_thread = (list(scaled), overlay.scaled_frames_kept)
    meanwhile = engine.overlays[FIRST_TILE_OVERLAY_ID]
    threads.do()
    _put_up(overlay, flick, **changed)

    assert on_the_window_s_thread == ([], 0)
    assert meanwhile is before
    assert engine.overlays[FIRST_TILE_OVERLAY_ID][2].shape[1::-1] == changed["viewport"]
    assert scaled == [0, 1]


def test_a_window_with_no_size_while_it_is_minimized_still_takes_a_frame():
    engine = FakeEngine()

    _put_up(FlickOverlay(engine), _up(_frames(1)), viewport=(0, 0))

    assert engine.overlays[FIRST_TILE_OVERLAY_ID][2].shape == (1, 1, 4)


def test_nothing_decoded_yet_shows_the_backdrop_alone_and_no_words_over_it():
    engine = FakeEngine()

    _put_up(FlickOverlay(engine), FlickFrame(frame=None), viewport=(640, 480))

    assert sorted(engine.overlays) == [BACKDROP_OVERLAY_ID]


def test_every_id_it_draws_with_is_under_the_huds():
    huds = (Funestra.IN_FRAME_OVERLAY_ID, Funestra.OUT_FRAME_OVERLAY_ID,
            HUD_OVERLAY_ID, CORNER_PLUS_OVERLAY_ID)

    assert max(BACKDROP_OVERLAY_ID, FIRST_TILE_OVERLAY_ID + 3) < min(huds)


def test_hidden_with_nothing_up_it_asks_mpv_to_take_nothing_down_since_each_removal_repacks_the_hud():
    engine = FakeEngine()
    overlay = FlickOverlay(engine)

    for _ in range(5):
        overlay.hide()

    assert engine.overlays_removed == []


RED, BLUE = [0, 0, 255, 255], [255, 0, 0, 255]


def _red_then_blue(width: int, height: int, *, red: int) -> np.ndarray:
    frame = _frame(width, height, rgb=(0, 0, 255))
    frame[:, :red] = (255, 0, 0)
    return frame


def _across_the_middle(engine: FakeEngine) -> list[list[int]]:
    _x, _y, shown = engine.overlays[FIRST_TILE_OVERLAY_ID]
    return shown[shown.shape[0] // 2].tolist()


class _OnAFlick:
    def __init__(self, frame: np.ndarray, *, window: tuple[int, int] = (64, 32),
                 fills_height: bool = False, **overlay) -> None:
        self.engine = FakeEngine()
        self.overlay = FlickOverlay(self.engine, **overlay)
        self.window, self.fills_height = window, fills_height
        self.show(frame)

    def show(self, frame: np.ndarray, flick: Path = _ALPHA, **playing) -> None:
        _put_up(self.overlay, FlickFrame(frame=frame, flick=flick, **playing), viewport=self.window,
                fills_height=self.fills_height)


def test_the_wheel_zooms_a_flick_in_keeping_the_point_under_the_pointer_where_it_was():
    frame = _red_then_blue(64, 32, red=32)
    up = _OnAFlick(frame)

    up.overlay.zoom_at(0, 0, steps=3)
    up.show(frame)

    x, y, shown = up.engine.overlays[FIRST_TILE_OVERLAY_ID]
    assert (x, y, shown.shape) == (0, 0, (32, 64, 4))
    assert _across_the_middle(up.engine)[:61] == [RED] * 61


def test_a_drag_moves_a_zoomed_flick_and_stops_at_its_edge():
    frame = _red_then_blue(64, 32, red=32)
    up = _OnAFlick(frame)
    up.overlay.zoom_at(0, 0, steps=3)

    up.overlay.pan_by(-1000, 0)
    up.show(frame)

    assert _across_the_middle(up.engine)[4:] == [BLUE] * 60


def test_the_next_frame_of_a_zoomed_flick_is_zoomed_too_and_the_next_flick_comes_on_at_normal_size():
    up = _OnAFlick(_red_then_blue(64, 32, red=32))
    up.overlay.zoom_at(0, 0, steps=3)

    up.show(_red_then_blue(64, 32, red=32))
    zoomed = _across_the_middle(up.engine)
    up.show(_red_then_blue(64, 32, red=32), flick=Path("beta.mp4"))

    assert zoomed[40] == RED
    assert _across_the_middle(up.engine)[40] == BLUE


def test_a_flick_zoomed_back_out_is_put_up_as_it_was_before():
    frame = _red_then_blue(8, 16, red=4)
    up = _OnAFlick(frame)
    before = dict(up.engine.overlays)
    up.overlay.zoom_at(10, 10, steps=2)
    up.show(frame)

    up.overlay.zoom_at(50, 20, steps=-5)
    up.show(frame)

    assert sorted(up.engine.overlays) == sorted(before)
    for ident, (x, y, bgra) in before.items():
        assert up.engine.overlays[ident][:2] == (x, y)
        assert np.array_equal(up.engine.overlays[ident][2], bgra)


def test_portrait_tiles_zoom_together_as_one_row():
    frame = _red_then_blue(8, 16, red=4)
    up = _OnAFlick(frame)

    up.overlay.zoom_at(32, 16, steps=1)
    up.show(frame)

    assert sorted(up.engine.overlays) == [BACKDROP_OVERLAY_ID, FIRST_TILE_OVERLAY_ID]
    across = _across_the_middle(up.engine)
    assert len(across) == 64
    assert [across[x] for x in (15, 28, 35, 48)] == [RED, BLUE, RED, BLUE]


def test_a_flick_filling_the_height_zooms_as_it_is_shown_and_a_drag_reaches_the_sides_cut_off():
    frame = _red_then_blue(40, 10, red=17)
    up = _OnAFlick(frame, window=(20, 40), fills_height=True)
    up.overlay.zoom_at(10, 20, steps=1)
    up.show(frame)
    zoomed = _across_the_middle(up.engine)

    up.overlay.pan_by(1000, 0)
    up.show(frame)

    assert zoomed == [BLUE] * 20
    x, y, shown = up.engine.overlays[FIRST_TILE_OVERLAY_ID]
    assert (x, y, shown.shape) == (0, 0, (40, 20, 4))
    assert _across_the_middle(up.engine) == [RED] * 20


def test_a_flick_narrower_than_the_window_stays_in_the_middle_as_it_zooms():
    frame = _red_then_blue(32, 32, red=32)
    up = _OnAFlick(frame)

    up.overlay.zoom_at(0, 16, steps=1)
    up.show(frame)

    x, y, shown = up.engine.overlays[FIRST_TILE_OVERLAY_ID]
    assert (x, y, shown.shape) == (12, 0, (32, 40, 4))


def test_the_wheel_before_a_flick_is_up_zooms_nothing():
    engine = FakeEngine()
    overlay = FlickOverlay(engine)
    frame = _red_then_blue(64, 32, red=32)

    overlay.zoom_at(0, 0, steps=3)
    overlay.pan_by(5, 5)
    _put_up(overlay, FlickFrame(frame=frame, flick=_ALPHA), viewport=(64, 32))

    assert _across_the_middle(engine)[40] == BLUE


def test_a_drag_goes_on_being_shown_though_each_pass_finds_the_last_ones_frame_only_just_scaled():
    threads = HeldThreads()
    frame = _red_then_blue(64, 32, red=32)
    up = _OnAFlick(frame, side_by_side=threads)
    threads.do()
    up.show(frame)
    up.overlay.zoom_at(0, 0, steps=3)
    edges = []

    for _ in range(6):
        up.show(frame)
        edges.append(_across_the_middle(up.engine).count(RED))
        up.overlay.pan_by(-5, 0)
        threads.do()

    assert edges[0] == 32
    assert len(set(edges)) >= 4


def test_a_wheel_turned_as_one_flick_gives_way_to_the_next_zooms_neither():
    up = _OnAFlick(_red_then_blue(64, 32, red=32))
    beta = _red_then_blue(64, 32, red=32)
    up.overlay.zoom_at(0, 0, steps=3)
    up.show(beta, flick=_BETA)

    up.show(beta, flick=_BETA)

    assert _across_the_middle(up.engine)[40] == BLUE
