from __future__ import annotations

import json
import math
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from app_support.copied import CHECK_MARK_SHOWN_MS
from PIL import Image
from shared_ui.spacing import BUTTON_SIZE_HUD

from funestra import satellite_hud
from funestra.hud_button import Button
from funestra.hud_corners import HudAnchor
from funestra.hud_kinds import HudFacts, HudKind, slideshow_title
from funestra.hud_minimize import collapsed_hud
from funestra.hud_overlay import (
    LOCK_LIGHT_WAITS_S,
    DrawnOn,
    DriveFeed,
    HudOverlay,
    PlayingFacts,
    PublishedHud,
    WindowsOwnHud,
)
from funestra.hud_placement import HudCorner, HudEdge
from funestra.hud_row import UNDER_THE_HUD_GAP, RowHud, RowPress, ScrubberRowDraw
from funestra.name_copy import COPY_NAME, COPY_TOOLTIP
from funestra.osr2_visualizer import (
    PUBLISH_INTERVAL_S,
    DriveHud,
    DrivePublisher,
    drive_text,
    publish_drive,
    read_drive,
)
from funestra.overlay_hand_over import Handed
from funestra.satellite_hud import MARGIN, MINUS_INSET, PAD, HudModel, hud_text, parse_hud
from funestra.satellite_hud_paint import DrawnWith, HudRenderer
from funestra.scrubber_bar import SCRUBBER_HEIGHT
from funestra.testing import FakeEngine
from funestra.volume import (
    SPEAKER_W,
    VOLUME_CONTROL_H,
    VOLUME_CONTROL_W,
    VolumeHud,
    volume_control_xy,
)


@pytest.fixture
def hud(tmp_path: Path) -> Path:
    thumb = tmp_path / "t.jpg"
    Image.new("RGB", (40, 60), (90, 90, 90)).save(thumb)
    path = tmp_path / "portrait_hud.json"
    path.write_text(json.dumps({
        "funestra": "portrait", "locked": False, "title": "Unlocked",
        "current_action": "alpha",
        "corner": {"path": "C:/v/cur.mp4", "thumb": str(thumb)},
        "seeds": [{"path": "C:/v/s1.mp4", "thumb": str(thumb)}],
        "actions": [{"path": "C:/v/a1.mp4", "thumb": str(thumb), "label": "gamma"}],
    }), encoding="utf-8")
    return path


def _overlay(tmp_path: Path, hud_path: Path, engine, clock=None, **parts) -> HudOverlay:
    drawn_on = parts.pop("drawn_on", None) or DrawnOn(engine)
    return HudOverlay(
        source=PublishedHud(hud_path, tmp_path / "dashboard_cmd.txt"),
        drawn_on=drawn_on, clock=clock or (lambda: 0.0), **parts,
    )


def _commands(tmp_path: Path) -> list[str]:
    path = tmp_path / "dashboard_cmd.txt"
    if not path.exists():
        return []
    return [line for line in path.read_text(encoding="utf-8").splitlines() if line]




def _colors_across(row) -> list[tuple[int, int, int]]:
    x0, x1 = row.track
    return [(200, 40, 40)] * (x1 - x0)


class TestTheClipsRowAtItsFootSinceAlongAWrappedVideosEdgeItSmearsOutOfTheControllersReach:
    _ROW = RowHud(position_ms=0.0, duration_ms=10_000.0,
                  volume=VolumeHud(volume=80, muted=False))

    def test_a_window_handed_a_row_draws_it_on_the_hud(self, tmp_path, hud):
        engine = FakeEngine()
        overlay = _overlay(tmp_path, hud, engine)

        overlay.tick(scrubber_row=ScrubberRowDraw(self._ROW))

        assert overlay.targets.row is not None

    def test_an_image_puts_no_row_on_the_hud(self, tmp_path, hud):
        engine = FakeEngine()
        overlay = _overlay(tmp_path, hud, engine)

        overlay.tick(scrubber_row=None)

        assert overlay.targets.row is None

    def _on_the_row(self, overlay, px, py):
        x, y, _width, _height = overlay.targets.row.rect
        return MARGIN + x + px, MARGIN + y + py

    def test_hovering_the_track_shows_the_time_under_the_pointer_and_moving_off_clears_it(
            self, tmp_path, hud):
        engine = FakeEngine()
        overlay = _overlay(tmp_path, hud, engine)
        overlay.tick(scrubber_row=ScrubberRowDraw(self._ROW))
        plain = engine.overlays[overlay.overlay_id][2]
        _x, _y, _width, height = overlay.targets.row.rect
        x0, x1 = overlay.targets.row.track
        along = height - SCRUBBER_HEIGHT // 2

        overlay.motion(*self._on_the_row(overlay, x0, along))
        at_the_start = engine.overlays[overlay.overlay_id][2]
        overlay.motion(*self._on_the_row(overlay, x1, along))
        at_the_end = engine.overlays[overlay.overlay_id][2]
        overlay.motion(MARGIN + 2, MARGIN + 2)
        cleared = engine.overlays[overlay.overlay_id][2]

        assert bytes(at_the_start) != bytes(plain)
        assert bytes(at_the_end) != bytes(at_the_start)
        assert bytes(cleared) == bytes(plain)

    def test_the_time_under_the_pointer_is_drawn_as_a_time_and_a_buttons_name_is_not(
            self, tmp_path, hud, monkeypatch):
        drawn_with: list[DrawnWith] = []
        real = HudRenderer.render
        monkeypatch.setattr(HudRenderer, "render", lambda renderer, model, **parts: (
            drawn_with.append(parts["drawn_with"]), real(renderer, model, **parts))[1])
        overlay = _overlay(tmp_path, hud, FakeEngine())
        overlay.tick(scrubber_row=ScrubberRowDraw(self._ROW))
        _x, _y, _width, height = overlay.targets.row.rect
        x0, _x1 = overlay.targets.row.track

        overlay.motion(*self._on_the_row(overlay, x0, height - SCRUBBER_HEIGHT // 2))

        assert (drawn_with[-1].hover_tip, drawn_with[-1].hover_tip_is_a_time) == ("0:00", True)

    def test_a_press_along_the_track_runs_the_clip_there(self, tmp_path, hud):
        seeks: list[float] = []
        overlay = _overlay(tmp_path, hud, FakeEngine(), row=RowPress(seek=seeks.append))
        overlay.tick(scrubber_row=ScrubberRowDraw(self._ROW))
        _x, _y, _width, height = overlay.targets.row.rect
        x0, x1 = overlay.targets.row.track

        overlay.press(*self._on_the_row(overlay, (x0 + x1) // 2,
                                        height - SCRUBBER_HEIGHT // 2))

        assert seeks == [pytest.approx(5_000.0, abs=200)]

    def test_a_drag_along_the_track_keeps_running_the_clip(self, tmp_path, hud):
        seeks: list[float] = []
        overlay = _overlay(tmp_path, hud, FakeEngine(), row=RowPress(seek=seeks.append))
        overlay.tick(scrubber_row=ScrubberRowDraw(self._ROW))
        _x, _y, _width, height = overlay.targets.row.rect
        x0, x1 = overlay.targets.row.track
        along = height - SCRUBBER_HEIGHT // 2

        overlay.press(*self._on_the_row(overlay, x0, along))
        overlay.drag_to(*self._on_the_row(overlay, (x0 + x1) // 2, along))

        assert seeks[-1] == pytest.approx(5_000.0, abs=200)

    def test_a_press_on_the_speaker_mutes_and_a_drag_across_it_does_not(self, tmp_path, hud):
        mutes: list[int] = []
        levels: list[int] = []
        overlay = _overlay(tmp_path, hud, FakeEngine(), row=RowPress(
            set_volume=levels.append, toggle_mute=lambda: mutes.append(1)))
        overlay.tick(scrubber_row=ScrubberRowDraw(self._ROW))
        _x, _y, width, height = overlay.targets.row.rect
        cx, cy = volume_control_xy(viewport_w=width, viewport_h=height, timeline_h=SCRUBBER_HEIGHT)

        overlay.press(*self._on_the_row(overlay, cx + SPEAKER_W // 2, cy + VOLUME_CONTROL_H // 2))
        overlay.drag_to(*self._on_the_row(overlay, cx + VOLUME_CONTROL_W - 2, cy + VOLUME_CONTROL_H // 2))

        assert mutes == [1]
        assert levels == []

    def test_a_scripted_clip_colors_its_track(self, tmp_path, hud):
        plain, scripted = FakeEngine(), FakeEngine()
        _overlay(tmp_path, hud, plain).tick(scrubber_row=ScrubberRowDraw(self._ROW))
        colored = _overlay(tmp_path, hud, scripted)
        colored.tick(scrubber_row=ScrubberRowDraw(self._ROW))
        colored.tick(scrubber_row=ScrubberRowDraw(self._ROW, _colors_across(colored.row)))

        (_x, _y, bare), = plain.overlays.values()
        (_x, _y, filled), = scripted.overlays.values()
        assert bare.shape == filled.shape
        assert not (bare == filled).all()

    def test_a_fill_is_known_by_being_the_same_list_so_a_host_rebuilds_it_rather_than_writing_into_it(
            self, tmp_path, hud):
        engine = FakeEngine()
        overlay = _overlay(tmp_path, hud, engine)
        overlay.tick(scrubber_row=ScrubberRowDraw(self._ROW))
        fill = _colors_across(overlay.row)
        overlay.tick(scrubber_row=ScrubberRowDraw(self._ROW, fill))
        engine.overlays[overlay.overlay_id] = "drawn before"

        fill[:] = [(40, 200, 40)] * len(fill)
        overlay.tick(scrubber_row=ScrubberRowDraw(self._ROW, fill))
        kept = engine.overlays[overlay.overlay_id]
        overlay.tick(scrubber_row=ScrubberRowDraw(self._ROW, list(fill)))

        assert kept == "drawn before"
        assert engine.overlays[overlay.overlay_id] != "drawn before"

    def test_a_fill_measured_across_some_other_track_is_dropped(self, tmp_path, hud):
        plain, mismatched = FakeEngine(), FakeEngine()
        _overlay(tmp_path, hud, plain).tick(scrubber_row=ScrubberRowDraw(self._ROW))
        overlay = _overlay(tmp_path, hud, mismatched)
        overlay.tick(scrubber_row=ScrubberRowDraw(self._ROW))
        overlay.tick(scrubber_row=ScrubberRowDraw(self._ROW, [(255, 0, 0)] * 7))

        (_x, _y, bare), = plain.overlays.values()
        (_x, _y, drawn), = mismatched.overlays.values()
        assert (bare == drawn).all()

    def test_the_host_is_told_where_the_row_landed(self, tmp_path, hud):
        engine = FakeEngine()
        overlay = _overlay(tmp_path, hud, engine)

        overlay.tick(scrubber_row=ScrubberRowDraw(self._ROW))

        x, _y, _width, _height = overlay.row.rect
        x0, x1 = overlay.row.track
        left, top, _w, _h = (MARGIN, MARGIN, 0, 0)
        hud_h = engine.overlays[overlay.overlay_id][2].shape[0]
        assert overlay.row_track == (left + x + x0, left + x + x1,
                                     top + hud_h + UNDER_THE_HUD_GAP)

    def test_an_image_leaves_nothing_for_the_frames_to_hang_under(self, tmp_path, hud):
        overlay = _overlay(tmp_path, hud, FakeEngine())

        overlay.tick(scrubber_row=None)

        assert overlay.row is None
        assert overlay.row_track is None


def test_tick_composites_the_hud_at_the_hud_inset(tmp_path: Path, hud: Path):
    engine = FakeEngine()
    _overlay(tmp_path, hud, engine).tick()

    assert len(engine.overlays) == 1
    (x, y, bgra), = engine.overlays.values()
    assert (x, y) == (MARGIN, MARGIN)
    assert bgra.shape[2] == 4


def test_tick_redraws_only_when_the_published_hud_changes(tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)

    overlay.tick()
    first = engine.overlays[overlay.overlay_id][2]
    overlay.tick()
    assert engine.overlays[overlay.overlay_id][2] is first

    hud.write_text(hud.read_text(encoding="utf-8").replace(
        '"locked": false', '"locked": true'), encoding="utf-8")
    overlay.tick()
    assert engine.overlays[overlay.overlay_id][2] is not first


def test_tick_redraws_when_the_clip_on_screen_changes_since_fun_time_republishes_only_when_the_nav_map_moves(tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)

    overlay.tick(video="one")
    first = engine.overlays[overlay.overlay_id][2]
    overlay.tick(video="one")
    assert engine.overlays[overlay.overlay_id][2] is first

    overlay.tick(video="two")
    assert engine.overlays[overlay.overlay_id][2] is not first


def test_the_funestras_own_rate_brings_a_speed_row_whose_buttons_post_this_sides_speed(
        tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick(playback_speed=1.0)
    rect = {b.command: r for r, b in overlay.targets.buttons}["portrait_speed_up"]

    overlay.press(rect[0] + MARGIN + 2, rect[1] + MARGIN + 2)

    assert _commands(tmp_path) == ["portrait_speed_up"]


def test_tick_redraws_when_the_funestras_rate_changes(tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)

    overlay.tick(playback_speed=1.0)
    first = engine.overlays[overlay.overlay_id][2]
    overlay.tick(playback_speed=1.0)
    assert engine.overlays[overlay.overlay_id][2] is first

    overlay.tick(playback_speed=1.5)
    assert engine.overlays[overlay.overlay_id][2] is not first


def test_no_hud_file_means_no_overlay(tmp_path: Path):
    engine = FakeEngine()
    _overlay(tmp_path, tmp_path / "absent.json", engine).tick()

    assert engine.overlays == {}


def test_the_overlay_is_removed_when_the_hud_goes_away(tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick()

    hud.unlink()
    overlay.tick()

    assert engine.overlays == {}


def test_closing_takes_the_hud_down(tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick()

    overlay.close()

    assert engine.overlays == {}


def test_a_hud_that_cannot_be_read_this_frame_keeps_the_nav_map_up(
    tmp_path: Path, hud: Path, monkeypatch: pytest.MonkeyPatch
):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick()
    drawn = engine.overlays[overlay.overlay_id][2]

    real_read_text = Path.read_text

    def refuse(self, *args, **kwargs):
        if self == hud:
            raise PermissionError(32, "The process cannot access the file")
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", refuse)
    overlay.tick()

    assert engine.overlays[overlay.overlay_id][2] is drawn


class _EngineOutOfMemory(FakeEngine):
    def __init__(self) -> None:
        super().__init__()
        self.out_of_memory = False

    def overlay(self, ident: int, x: int, y: int, bgra) -> None:
        if self.out_of_memory:
            raise MemoryError
        super().overlay(ident, x, y, bgra)


def _locked(hud: Path) -> None:
    hud.write_text(hud.read_text(encoding="utf-8").replace(
        '"locked": false', '"locked": true'), encoding="utf-8")


def test_a_hud_the_engine_has_no_memory_to_put_up_keeps_the_last_one_until_it_has(
        tmp_path: Path, hud: Path):
    engine = _EngineOutOfMemory()
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick()
    drawn = engine.overlays[overlay.overlay_id][2]

    _locked(hud)
    engine.out_of_memory = True
    with pytest.raises(MemoryError):
        overlay.tick()
    kept = engine.overlays[overlay.overlay_id][2]
    engine.out_of_memory = False
    overlay.tick()

    assert kept is drawn
    assert engine.overlays[overlay.overlay_id][2] is not drawn


class _EngineMpvTakesItsTime(FakeEngine):
    def __init__(self) -> None:
        super().__init__()
        self.handed: list[Handed] = []

    def overlay(self, ident: int, x: int, y: int, bgra) -> Handed:
        super().overlay(ident, x, y, bgra)
        self.handed.append(Handed())
        return self.handed[-1]


def test_presses_land_on_the_hud_on_screen_until_mpv_has_taken_the_next(
        tmp_path: Path, hud: Path):
    engine = _EngineMpvTakesItsTime()
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick()
    engine.handed[-1].taken = True
    overlay.tick()
    on_screen = overlay.targets
    _locked(hud)
    overlay.tick()
    while_mpv_copies = overlay.targets

    engine.handed[-1].taken = True
    overlay.tick()

    assert (while_mpv_copies is on_screen, overlay.targets is on_screen) == (True, False)


def test_a_scrubber_that_moved_by_less_than_a_pixel_is_not_handed_to_mpv_again(
        tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)
    for still_shown_ms in (0.0, 1.0, 2.0):
        overlay.tick(scrubber_row=ScrubberRowDraw(RowHud(
            position_ms=still_shown_ms, duration_ms=60_000.0, volume=VolumeHud(volume=40))))

    assert engine.overlays_sent == [overlay.overlay_id]


def test_an_unchanged_hud_drawn_while_mpv_copies_the_last_waits_for_mpv_to_take_that_one(
        tmp_path: Path, hud: Path):
    engine = _EngineMpvTakesItsTime()
    overlay = _overlay(tmp_path, hud, engine)

    def drawn_at(still_shown_ms: float) -> None:
        overlay.tick(scrubber_row=ScrubberRowDraw(RowHud(
            position_ms=still_shown_ms, duration_ms=60_000.0, volume=VolumeHud(volume=40))))

    drawn_at(0.0)
    drawn_at(1.0)
    pressable_while_mpv_copies = overlay.covers(MARGIN + 1, MARGIN + 1)
    engine.handed[0].taken = True
    drawn_at(2.0)

    assert (len(engine.handed), pressable_while_mpv_copies,
            overlay.covers(MARGIN + 1, MARGIN + 1)) == (1, False, True)


def test_a_hud_taken_down_before_mpv_took_its_image_takes_no_presses(
        tmp_path: Path, hud: Path):
    engine = _EngineMpvTakesItsTime()
    overlay = _overlay(tmp_path, hud, engine, drawn_on=DrawnOn(
        engine, over_the_video=False, minus_on_the_hud=False))
    overlay.tick()
    _publish(hud, hud_minimized=True)
    overlay.tick()

    engine.handed[0].taken = True
    overlay.tick()

    assert (overlay.targets.buttons, overlay.covers(MARGIN + 1, MARGIN + 1)) == ([], False)


def test_presses_land_on_the_hud_on_screen_while_the_next_cannot_be_put_up(
        tmp_path: Path, hud: Path):
    engine = _EngineOutOfMemory()
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick()
    targets = overlay.targets

    _locked(hud)
    engine.out_of_memory = True
    with pytest.raises(MemoryError):
        overlay.tick()

    assert overlay.targets is targets


def test_a_hud_there_is_no_memory_to_paint_keeps_the_last_one_until_there_is(
        tmp_path: Path, hud: Path, monkeypatch: pytest.MonkeyPatch):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick()
    drawn = engine.overlays[overlay.overlay_id][2]
    paint = HudRenderer.render
    out_of_memory = [True]

    def render(self, *args, **kwargs):
        if out_of_memory[0]:
            raise MemoryError
        return paint(self, *args, **kwargs)

    monkeypatch.setattr(HudRenderer, "render", render)
    _locked(hud)
    with pytest.raises(MemoryError):
        overlay.tick()
    kept = engine.overlays[overlay.overlay_id][2]
    out_of_memory[0] = False
    overlay.tick()

    assert kept is drawn
    assert engine.overlays[overlay.overlay_id][2] is not drawn


def test_a_single_click_posts_the_switch_at_once(tmp_path: Path, hud: Path):
    overlay = _overlay(tmp_path, hud, FakeEngine())
    overlay.tick()
    corner_rect = overlay.targets.click[0][0]

    overlay.press(corner_rect[0] + MARGIN + 2, corner_rect[1] + MARGIN + 2)

    assert _commands(tmp_path) == ["portrait_play_video|C:/v/cur.mp4"]


def test_the_second_click_of_a_double_click_adds_the_lock(tmp_path: Path, hud: Path):
    now = [0.0]
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine, clock=lambda: now[0])
    overlay.tick()
    x, y, _w, _h = overlay.targets.click[1][0]

    overlay.press(x + MARGIN + 2, y + MARGIN + 2)
    now[0] = 0.2
    overlay.press(x + MARGIN + 2, y + MARGIN + 2)
    now[0] = 2.0
    overlay.tick()

    assert _commands(tmp_path) == [
        "portrait_play_video|C:/v/s1.mp4", "portrait_lock_video|C:/v/s1.mp4"]


def test_a_loop_button_click_posts_at_once(tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick()
    rect = {kind: r for r, kind in overlay.targets.loop}["seed"]

    overlay.press(rect[0] + MARGIN + 2, rect[1] + MARGIN + 2)

    assert _commands(tmp_path) == ["portrait_seed_loop"]


def test_a_press_outside_the_hud_posts_nothing_and_is_refused(
        tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick()

    taken = [
        overlay.press(2, 2),
        overlay.press(2000, 2000),
    ]

    assert taken == [False, False]
    assert _commands(tmp_path) == []


def test_a_press_between_the_huds_controls_is_still_the_huds(tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick()
    _x, _y, bgra = engine.overlays[overlay.overlay_id]
    height, width = bgra.shape[:2]

    taken = overlay.press(MARGIN + width - 1, MARGIN + height - 1)

    assert taken is True
    assert _commands(tmp_path) == []


def test_no_hud_on_screen_takes_no_press(tmp_path: Path):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, tmp_path / "absent.json", engine)
    overlay.tick()

    assert overlay.press(MARGIN + 2, MARGIN + 2) is False


def test_a_button_with_no_tooltip_lights_under_the_pointer_and_draws_no_tooltip(
        tmp_path: Path, hud: Path):
    published = json.loads(hud.read_text(encoding="utf-8"))
    published["rows"] = [[{"command": "go_kino", "glyph": "Kino", "tooltip": ""},
                          {"command": "go_genau", "glyph": "Genau", "tooltip": ""}]]
    hud.write_text(json.dumps(published), encoding="utf-8")
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick()
    plain = engine.overlays[overlay.overlay_id][2]
    rects = {button.command: rect for rect, button in overlay.targets.buttons}
    kino_rect, genau_rect = rects["go_kino"], rects["go_genau"]

    overlay.motion(kino_rect[0] + MARGIN + 2, kino_rect[1] + MARGIN + 2)
    on_kino = engine.overlays[overlay.overlay_id][2]
    overlay.motion(genau_rect[0] + MARGIN + 2, genau_rect[1] + MARGIN + 2)
    on_genau = engine.overlays[overlay.overlay_id][2]

    assert plain.shape == on_kino.shape
    assert bytes(on_kino) != bytes(plain)
    assert bytes(on_genau) != bytes(on_kino)


def test_hovering_a_button_redraws_with_its_tooltip_and_clears_it_to_the_very_pixels_from_before(tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick()
    plain = engine.overlays[overlay.overlay_id][2]
    rect = {kind: r for r, kind in overlay.targets.loop}["action"]

    overlay.motion(rect[0] + MARGIN + 2, rect[1] + MARGIN + 2)

    hovered = engine.overlays[overlay.overlay_id][2]
    assert bytes(hovered) != bytes(plain)

    overlay.motion(MARGIN + 2, MARGIN + 2)
    cleared = engine.overlays[overlay.overlay_id][2]
    assert bytes(cleared) == bytes(plain)


def _copy_icon(targets) -> tuple[int, int, int, int]:
    return next(rect for rect, button in targets.buttons if button.command == COPY_NAME)


def test_a_press_on_the_copy_icon_puts_the_whole_name_on_the_clipboard_and_posts_nothing(
        tmp_path: Path, hud: Path):
    copied = []
    overlay = _overlay(tmp_path, hud, FakeEngine(), clipboard=copied.append)
    overlay.tick(video="a name long enough that the line runs out of room for it " * 3)

    x, y, w, h = _copy_icon(overlay.targets)
    overlay.press(x + w // 2 + MARGIN, y + h // 2 + MARGIN)

    assert copied == ["a name long enough that the line runs out of room for it " * 3]
    assert _commands(tmp_path) == []


def _drawn_at(engine: FakeEngine, overlay: HudOverlay, rect) -> bytes:
    x, y, w, h = rect
    return bytes(engine.overlays[overlay.overlay_id][2][y:y + h, x:x + w])


def test_a_press_on_the_copy_icon_shows_the_check_mark_for_about_a_second_and_then_the_copy_icon_again(
        tmp_path: Path, hud: Path):
    now = [0.0]
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine, clock=lambda: now[0], clipboard=lambda _name: None)
    overlay.tick(video="video one")
    rect = _copy_icon(overlay.targets)
    before = _drawn_at(engine, overlay, rect)

    overlay.press(rect[0] + rect[2] // 2 + MARGIN, rect[1] + rect[3] // 2 + MARGIN)
    overlay.tick(video="video one")
    shown = _drawn_at(engine, overlay, rect)
    now[0] = CHECK_MARK_SHOWN_MS / 1000 - 0.05
    overlay.tick(video="video one")
    still = _drawn_at(engine, overlay, rect)
    now[0] = CHECK_MARK_SHOWN_MS / 1000 + 0.05
    overlay.tick(video="video one")

    assert shown != before
    assert still == shown
    assert _drawn_at(engine, overlay, rect) == before


def test_a_host_that_names_the_item_has_its_name_shown_and_copied_in_place_of_the_files(
        tmp_path: Path, hud: Path):
    hud.write_text(hud.read_text(encoding="utf-8").replace(
        '"funestra": "portrait"', '"funestra": "portrait", "item_name": "3FA9C0D2 004"'),
        encoding="utf-8")
    copied = []
    overlay = _overlay(tmp_path, hud, FakeEngine(), clipboard=copied.append)
    overlay.tick(video="wan_loop_00042_")

    x, y, w, h = _copy_icon(overlay.targets)
    overlay.press(x + w // 2 + MARGIN, y + h // 2 + MARGIN)

    assert copied == ["3FA9C0D2 004"]


def test_the_copy_icon_names_what_it_does(tmp_path: Path, hud: Path):
    overlay = _overlay(tmp_path, hud, FakeEngine())
    overlay.tick(video="video one")

    copy = next(button for _rect, button in overlay.targets.buttons if button.command == COPY_NAME)

    assert copy.tooltip_on_hover == COPY_TOOLTIP


def test_with_no_name_on_the_hud_there_is_nothing_to_copy(tmp_path: Path, hud: Path):
    overlay = _overlay(tmp_path, hud, FakeEngine())
    overlay.tick(video="")

    assert not [button for _rect, button in overlay.targets.buttons if button.command == COPY_NAME]


def test_pressing_the_lit_filter_button_lifts_the_filter(tmp_path: Path, hud: Path):
    engine = FakeEngine()
    hud.write_text(hud.read_text(encoding="utf-8").replace(
        '"funestra": "portrait"', '"funestra": "portrait", "filter_query": "alpha"'), encoding="utf-8")
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick()

    rect = {name: r for r, name in overlay.targets.filter}["alpha"]
    overlay.press(rect[0] + MARGIN + 2, rect[1] + MARGIN + 2)

    assert _commands(tmp_path) == ["portrait_no_filter"]


def test_pressing_an_unlit_filter_button_filters_to_its_act(tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick()

    rect = {name: r for r, name in overlay.targets.filter}["gamma"]
    overlay.press(rect[0] + MARGIN + 2, rect[1] + MARGIN + 2)

    assert _commands(tmp_path) == ["filter_portrait_gamma"]


def test_the_loop_of_the_list_being_played_is_drawn_over_the_one_published(tmp_path: Path, hud: Path):
    facts = HudFacts(funestra="portrait", latest=False)
    hud.write_text(hud_text(replace(
        parse_hud(hud.read_text(encoding="utf-8")), kind=HudKind.SATELLITE, facts=facts,
        active_loop="action", title=slideshow_title(facts, loop="action"))), encoding="utf-8")
    overlay = _overlay(tmp_path, hud, FakeEngine())
    with patch.object(HudRenderer, "render", autospec=True, side_effect=HudRenderer.render) as drawn:
        overlay.tick(loop="")
        overlay.tick(loop="seed")

    models = [call.args[1] for call in drawn.call_args_list]
    assert [(model.active_loop, model.title) for model in models] == [
        ("", "Unlocked · Shuffle"), ("seed", "Looping seeds · Shuffle")]


def test_pressing_the_loop_lit_for_the_list_being_played_ends_it(tmp_path: Path, hud: Path):
    hud.write_text(hud_text(replace(
        parse_hud(hud.read_text(encoding="utf-8")), kind=HudKind.SATELLITE,
        facts=HudFacts(funestra="portrait"))), encoding="utf-8")
    overlay = _overlay(tmp_path, hud, FakeEngine())
    overlay.tick(loop="")
    overlay.tick(loop="seed")

    rect = {kind: r for r, kind in overlay.targets.loop}["seed"]
    overlay.press(rect[0] + MARGIN + 2, rect[1] + MARGIN + 2)

    assert _commands(tmp_path) == ["portrait_no_loop"]


def test_the_published_loop_state_wins_over_the_optimistic_one(tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _overlay(tmp_path, hud, engine)
    overlay.tick()
    rect = {kind: r for r, kind in overlay.targets.loop}["seed"]
    overlay.press(rect[0] + MARGIN + 2, rect[1] + MARGIN + 2)
    assert overlay.active_loop == "seed"

    hud.write_text(hud.read_text(encoding="utf-8").replace(
        '"funestra": "portrait"', '"funestra": "portrait", "active_loop": ""'), encoding="utf-8")
    overlay.tick()

    assert overlay.active_loop == ""




def _give_it_the_osr2(hud: Path) -> None:
    published = json.loads(hud.read_text(encoding="utf-8"))
    published.update(osr2="robot_hand", osr2_control="driving")
    hud.write_text(json.dumps(published), encoding="utf-8")


def _publish_motion(path: Path, offset: float) -> None:
    publish_drive(path, DriveHud(
        speed=50, amplitude=80, center=50,
        waveform=tuple(0.5 + 0.4 * math.sin(i / 6 + offset) for i in range(80))))


def _overlay_handing_on_the_motion(tmp_path: Path, hud: Path, engine) -> HudOverlay:
    return _overlay(tmp_path, hud, engine, drive=DriveFeed(
        tmp_path / "drive.txt", visualizer=DrivePublisher(tmp_path / "visualizer.txt")))


class TestAHudWhoseHostDrawsTheOsr2:
    def test_hands_its_host_the_motion_it_would_have_drawn(self, tmp_path: Path, hud: Path):
        _give_it_the_osr2(hud)
        _publish_motion(tmp_path / "drive.txt", 0.0)
        overlay = _overlay_handing_on_the_motion(tmp_path, hud, FakeEngine())

        overlay.tick()

        assert read_drive(tmp_path / "visualizer.txt") == read_drive(tmp_path / "drive.txt")

    def test_a_hud_without_the_osr2_hands_on_nothing(self, tmp_path: Path, hud: Path):
        _publish_motion(tmp_path / "drive.txt", 0.0)
        overlay = _overlay_handing_on_the_motion(tmp_path, hud, FakeEngine())

        overlay.tick()

        assert not (tmp_path / "visualizer.txt").exists()

    def test_draws_its_own_hud_as_one_without_the_osr2(self, tmp_path: Path, hud: Path):
        plain_engine, handing_engine = FakeEngine(), FakeEngine()
        plain = _overlay(tmp_path, hud, plain_engine)
        plain.tick()
        _give_it_the_osr2(hud)
        _publish_motion(tmp_path / "drive.txt", 0.0)
        handing = _overlay_handing_on_the_motion(tmp_path, hud, handing_engine)

        handing.tick()

        assert np.array_equal(handing_engine.overlays[handing.overlay_id][2],
                              plain_engine.overlays[plain.overlay_id][2])

    def test_does_not_redraw_its_hud_as_the_motion_moves(self, tmp_path: Path, hud: Path):
        _give_it_the_osr2(hud)
        _publish_motion(tmp_path / "drive.txt", 0.0)
        engine = FakeEngine()
        overlay = _overlay_handing_on_the_motion(tmp_path, hud, engine)
        overlay.tick()
        engine.overlays[overlay.overlay_id] = "drawn before"

        _publish_motion(tmp_path / "drive.txt", 3.0)
        overlay.tick()

        assert engine.overlays[overlay.overlay_id] == "drawn before"


class _Gate:
    def __init__(self, composed: DriveHud) -> None:
        self.asked: list[tuple[DriveHud | None, bool]] = []
        self.times_worked_out = 0
        self._composed = composed

    def follow(self, published, *, device_drives_itself: bool = False, video_shows: bool = True) -> None:
        self.asked.append((published, device_drives_itself))

    def visualizer(self, published, *, device_drives_itself: bool = False,
                   video_shows: bool = True) -> DriveHud:
        self.follow(published, device_drives_itself=device_drives_itself, video_shows=video_shows)
        self.times_worked_out += 1
        return self._composed


class TestAHudWithTheOsr2ItsOwnFunestraScripts:
    def test_hands_on_genaus_motion_with_the_funestras_own_script_folded_in(self, tmp_path, hud):
        _give_it_the_osr2(hud)
        _publish_motion(tmp_path / "drive.txt", 0.0)
        composed = DriveHud(speed=50, amplitude=80, center=50, driven="funscript",
                            waveform=tuple(0.2 for _ in range(80)))
        gate = _Gate(composed)
        overlay = _overlay(tmp_path, hud, FakeEngine(), drive=DriveFeed(
            tmp_path / "drive.txt", gate, DrivePublisher(tmp_path / "visualizer.txt")))

        overlay.tick()

        ((published, drives_itself),) = gate.asked
        assert published.amplitude == 80
        assert drives_itself is False
        assert read_drive(tmp_path / "visualizer.txt") == composed

    def test_a_torn_read_keeps_the_motion_that_was_there(self, tmp_path, hud):
        _give_it_the_osr2(hud)
        _publish_motion(tmp_path / "drive.txt", 0.0)
        gate = _Gate(DriveHud())
        overlay = _overlay(tmp_path, hud, FakeEngine(), drive=DriveFeed(
            tmp_path / "drive.txt", gate, DrivePublisher(tmp_path / "visualizer.txt")))
        overlay.tick()

        (tmp_path / "drive.txt").write_text("speed=", encoding="utf-8")
        overlay.tick()

        assert [published.amplitude for published, _drives_itself in gate.asked] == [80, 80]

    def test_the_motion_is_followed_by_its_own_bell_and_read_only_when_told(self, tmp_path, hud):
        _give_it_the_osr2(hud)
        _publish_motion(tmp_path / "drive.txt", 0.0)
        gate = _Gate(DriveHud())
        bells: list[Path] = []
        told: list[bool] = [True]

        def follow(read, *, rung_by):
            bells.extend(rung_by)
            return lambda: [read()] if told else []

        overlay = _overlay(tmp_path, hud, FakeEngine(), drive=DriveFeed(
            tmp_path / "drive.txt", gate, DrivePublisher(tmp_path / "visualizer.txt"), follow))
        overlay.tick()
        told.clear()

        (tmp_path / "drive.txt").write_text(drive_text(DriveHud(speed=50, amplitude=30, center=50)),
                                            encoding="utf-8")
        overlay.tick()
        told.append(True)
        overlay.tick()

        assert bells == [tmp_path / "drive.txt"]
        assert [published.amplitude for published, _drives_itself in gate.asked] == [80, 80, 30]

    def test_the_motion_is_worked_out_only_as_often_as_it_is_handed_on(self, tmp_path, hud):
        _give_it_the_osr2(hud)
        _publish_motion(tmp_path / "drive.txt", 0.0)
        gate = _Gate(DriveHud())
        now = [0.0]
        overlay = _overlay(tmp_path, hud, FakeEngine(), clock=lambda: now[0], drive=DriveFeed(
            tmp_path / "drive.txt", gate, DrivePublisher(tmp_path / "visualizer.txt")))

        for now[0] in (0.0, PUBLISH_INTERVAL_S / 4, PUBLISH_INTERVAL_S / 2, PUBLISH_INTERVAL_S):
            overlay.tick()

        assert (len(gate.asked), gate.times_worked_out) == (4, 2)

    def test_the_gate_is_told_when_the_device_is_running_itself(self, tmp_path, hud):
        _give_it_the_osr2(hud)
        _publish(hud, osr2="auto")
        _publish_motion(tmp_path / "drive.txt", 0.0)
        gate = _Gate(DriveHud())
        overlay = _overlay(tmp_path, hud, FakeEngine(), drive=DriveFeed(
            tmp_path / "drive.txt", gate, DrivePublisher(tmp_path / "visualizer.txt")))

        overlay.tick()

        assert [drives_itself for _published, drives_itself in gate.asked] == [True]

    def test_a_hud_with_no_visualizer_to_hand_it_to_reads_no_motion(self, tmp_path, hud):
        _give_it_the_osr2(hud)
        _publish_motion(tmp_path / "drive.txt", 0.0)
        gate = _Gate(DriveHud())
        overlay = _overlay(tmp_path, hud, FakeEngine(),
                           drive=DriveFeed(tmp_path / "drive.txt", gate))

        overlay.tick()

        assert gate.asked == []


def _publish(hud_path: Path, **hud_changes) -> None:
    published = json.loads(hud_path.read_text(encoding="utf-8"))
    published.update(hud_changes)
    hud_path.write_text(json.dumps(published), encoding="utf-8")


def _hud_at(tmp_path: Path, hud_path: Path, engine, **hud_changes):
    _publish(hud_path, **hud_changes)
    overlay = _overlay(tmp_path, hud_path, engine)
    overlay.tick(viewport=(1200, 800))
    return overlay


@pytest.mark.parametrize("corner", list(HudCorner))
def test_the_minus_sits_where_the_plus_of_the_minimized_hud_sits_so_a_second_click_in_the_same_place_opens_it_again(
        tmp_path: Path, hud: Path, corner: HudCorner):
    engine = FakeEngine()
    overlay = _hud_at(tmp_path, hud, engine, hud_corner=corner.value)
    (left, top, _bgra), = engine.overlays.values()
    (x, y, w, h), = [rect for rect, b in overlay.targets.buttons
                     if b.command == "portrait_hud_minimize"]

    _publish(hud, hud_minimized=True)
    overlay.tick(viewport=(1200, 800))

    (plus_left, plus_top, _bgra), = engine.overlays.values()
    ((px, py, pw, ph), _plus), = overlay.targets.buttons
    assert (plus_left + px, plus_top + py, pw, ph) == (left + x, top + y, w, h)


def test_the_hud_is_composited_in_the_corner_the_session_moved_it_to(
        tmp_path: Path, hud: Path):
    engine = FakeEngine()

    _hud_at(tmp_path, hud, engine, hud_corner="lower_right")

    (x, y, bgra), = engine.overlays.values()
    height, width = bgra.shape[:2]
    assert x == 1200 - MARGIN - width
    assert y == 800 - MARGIN - height


def test_a_press_in_a_lower_corner_reaches_the_button_drawn_there(
        tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _hud_at(tmp_path, hud, engine, hud_corner="lower_right",
                      rows=[[{"command": "portrait_next", "glyph": "N",
                              "tooltip": "Next", "width": 18}]])
    (left, top, _bgra), = engine.overlays.values()
    (bx, by, bw, bh), _button = next(
        (rect, b) for rect, b in overlay.targets.buttons if b.command == "portrait_next")

    assert overlay.press(left + bx + bw // 2, top + by + bh // 2) is True
    assert _commands(tmp_path) == ["portrait_next"]


@pytest.mark.parametrize(("command", "verb"), [("portrait_next", "NEXT"), ("portrait_prev", "PREV")])
def test_a_step_pressed_on_the_hud_steps_its_funestra_there_and_tells_fun_time_it_is_done(
        tmp_path: Path, hud: Path, command, verb):
    engine, stepped = FakeEngine(), []
    _publish(hud, hud_corner="lower_right",
             rows=[[{"command": command, "glyph": "N", "tooltip": "Step", "width": 18}]])
    overlay = _overlay(tmp_path, hud, engine, clock=lambda: 12.5, step_here=stepped.append)
    overlay.tick(viewport=(1200, 800))
    (left, top, _bgra), = engine.overlays.values()
    (bx, by, bw, bh), _button = next(
        (rect, b) for rect, b in overlay.targets.buttons if b.command == command)

    overlay.press(left + bx + bw // 2, top + by + bh // 2)

    assert stepped == [f"{verb} 12.500"]
    assert _commands(tmp_path) == [f"{command} !12.500"]


def test_the_plus_names_itself_where_the_hud_floats_over_an_item_taking_the_tooltip_s_room_only_while_pointed_at_so_a_press_beside_it_still_reaches_the_video(
        tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _hud_at(tmp_path, hud, engine, hud_minimized=True,
                      hud_corner="upper_left")
    (left, top, resting), = [(x, y, bgra) for x, y, bgra in engine.overlays.values()]

    overlay.motion(left + BUTTON_SIZE_HUD // 2, top + BUTTON_SIZE_HUD // 2)
    (x, y, hovered), = [(x, y, bgra) for x, y, bgra in engine.overlays.values()]

    assert resting.shape[:2] == (BUTTON_SIZE_HUD, BUTTON_SIZE_HUD)
    assert hovered.shape[1] > BUTTON_SIZE_HUD
    assert (x, y) == (left, top)


def test_a_hud_on_its_own_screen_holds_the_tooltips_room_from_the_start_since_growing_under_the_pointer_would_carry_the_plus_out_from_under_it(
        tmp_path: Path, hud: Path):
    engine = FakeEngine()
    _publish(hud, hud_minimized=True)
    overlay = _overlay(tmp_path, hud, engine, drawn_on=DrawnOn(engine, over_the_video=False))

    overlay.tick()

    (_x, _y, bgra), = engine.overlays.values()
    assert bgra.shape[1] > BUTTON_SIZE_HUD


class TestAHudWhoseMinusHangsOutsideIt:
    @staticmethod
    def _overlay(tmp_path: Path, hud: Path, engine) -> HudOverlay:
        return _overlay(tmp_path, hud, engine, drawn_on=DrawnOn(
            engine, over_the_video=False, minus_on_the_hud=False))

    def test_the_hud_draws_no_minus(self, tmp_path: Path, hud: Path):
        engine = FakeEngine()
        overlay = self._overlay(tmp_path, hud, engine)

        overlay.tick()

        assert engine.overlays
        assert not [b for _rect, b in overlay.targets.buttons
                    if b.command == "portrait_hud_minimize"]

    def test_a_minimized_hud_draws_nothing(self, tmp_path: Path, hud: Path):
        engine = FakeEngine()
        _publish(hud, hud_minimized=True)
        overlay = self._overlay(tmp_path, hud, engine)

        overlay.tick()

        assert engine.overlays == {}
        assert overlay.targets.buttons == []


def test_a_hud_collapsed_by_a_press_on_its_minus_draws_the_plus_alone(
        tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _hud_at(tmp_path, hud, engine, hud_corner="upper_left")
    (left, top, _bgra), = engine.overlays.values()
    (x, y, w, h), _minus = next((rect, b) for rect, b in overlay.targets.buttons
                                if b.command == "portrait_hud_minimize")
    overlay.motion(left + x + w // 2, top + y + h // 2)
    overlay.press(left + x + w // 2, top + y + h // 2)

    _publish(hud, hud_minimized=True)
    overlay.tick(viewport=(1200, 800))

    (_x, _y, bgra), = engine.overlays.values()
    assert bgra.shape[:2] == (BUTTON_SIZE_HUD, BUTTON_SIZE_HUD)


def test_its_place_is_the_corner_the_room_put_it_in_and_whether_it_is_minimized(
        tmp_path: Path, hud: Path):
    overlay = _hud_at(tmp_path, hud, FakeEngine(), hud_minimized=True,
                      hud_corner="upper_right")

    assert overlay.hud_anchor == HudAnchor("portrait", HudCorner.UPPER_RIGHT, MARGIN,
                                         minimized=True, inset=MINUS_INSET)


def test_a_hud_with_nothing_published_has_no_place(tmp_path: Path):
    overlay = _overlay(tmp_path, tmp_path / "unpublished.json", FakeEngine())

    overlay.tick(viewport=(1200, 800))

    assert overlay.hud_anchor is None


def test_a_minimized_hud_is_the_plus_button_in_that_corner(tmp_path: Path, hud: Path):
    engine = FakeEngine()
    overlay = _hud_at(tmp_path, hud, engine, hud_minimized=True,
                      hud_corner="upper_right")
    (x, y, bgra), = engine.overlays.values()
    height, width = bgra.shape[:2]

    assert (width, height) == (BUTTON_SIZE_HUD, BUTTON_SIZE_HUD)
    across, down = MINUS_INSET
    assert (x, y) == (1200 - MARGIN - across - width, MARGIN + down)
    assert [b.command for _rect, b in overlay.targets.buttons] == ["portrait_hud_restore"]


class TestANameFlashingWhileMinimized:
    def test_it_is_drawn_beside_the_plus(self, tmp_path: Path, hud: Path):
        engine = FakeEngine()
        _publish(hud, hud_minimized=True)
        overlay = _overlay(tmp_path, hud, engine)

        overlay.tick(viewport=(1200, 800), flash="scene one")

        (_x, _y, bgra), = engine.overlays.values()
        assert np.array_equal(bgra, collapsed_hud("portrait", flash="scene one")[0])

    def test_the_plus_is_alone_again_once_it_is_over(self, tmp_path: Path, hud: Path):
        engine = FakeEngine()
        _publish(hud, hud_minimized=True)
        overlay = _overlay(tmp_path, hud, engine)
        overlay.tick(viewport=(1200, 800), flash="scene one")

        overlay.tick(viewport=(1200, 800))

        (_x, _y, bgra), = engine.overlays.values()
        assert bgra.shape[:2] == (BUTTON_SIZE_HUD, BUTTON_SIZE_HUD)

    @pytest.mark.parametrize("corner", list(HudCorner))
    def test_the_plus_stays_where_it_was(self, tmp_path: Path, hud: Path, corner: HudCorner):
        engine = FakeEngine()
        overlay = _hud_at(tmp_path, hud, engine, hud_minimized=True, hud_corner=corner.value)
        alone = self._plus_on_the_screen(overlay, engine)

        overlay.tick(viewport=(1200, 800), flash="scene one")

        assert self._plus_on_the_screen(overlay, engine) == alone

    @staticmethod
    def _plus_on_the_screen(overlay: HudOverlay, engine) -> tuple[int, int]:
        (left, top, _bgra), = engine.overlays.values()
        ((x, y, _w, _h), _plus), = overlay.targets.buttons
        return left + x, top + y


def test_a_hud_hanging_on_its_own_screen_keeps_its_default_justification(
        tmp_path: Path, hud: Path):
    engine = FakeEngine()
    _publish(hud, hud_corner="lower_right", hud_edge="right",
             rows=[[{"command": "portrait_next", "glyph": "N",
                     "tooltip": "Next", "width": 18}]])
    overlay = _overlay(tmp_path, hud, engine, drawn_on=DrawnOn(engine, over_the_video=False))

    overlay.tick(viewport=(1200, 800))

    assert overlay.edge is HudEdge.RIGHT
    assert min(rect[0] for rect, _b in overlay.targets.buttons) == PAD
    (x, y, _bgra), = engine.overlays.values()
    assert (x, y) == (MARGIN, MARGIN)


class _Foot:
    def __init__(self, size=(120, 40)) -> None:
        self._size = size

    def size(self):
        return self._size

    def paint(self, image, x, y, width, pointer):
        return []


def _a_windows_own_hud(engine, *, foot=None, posts=None):
    model = HudModel(funestra="portrait", title="Unlocked",
                     rows=((Button("portrait_next", "N", "Next"),),), foot=foot)
    posted = [] if posts is None else posts
    overlay = HudOverlay(source=WindowsOwnHud(lambda: model, posted.append),
                         drawn_on=DrawnOn(engine), clock=lambda: 0.0)
    overlay.tick()
    return overlay, posted


class TestAWindowsOwnHud:
    def test_a_press_on_a_button_goes_back_to_the_program_that_handed_the_hud_over(self):
        engine = FakeEngine()
        overlay, posted = _a_windows_own_hud(engine)
        (x, y, w, h), _button = next((rect, b) for rect, b in overlay.targets.buttons
                                     if b.command == "portrait_next")

        overlay.press(MARGIN + x + w // 2, MARGIN + y + h // 2)

        assert posted == ["portrait_next"]


class TestTheBlockAtTheFoot:
    def _foot_at(self, overlay):
        x, y, _width, _height = overlay.targets.foot
        return MARGIN + x, MARGIN + y

    def test_a_press_on_the_block_is_the_sources_with_where_it_landed(self):
        overlay, posted = _a_windows_own_hud(FakeEngine(), foot=_Foot())
        left, top = self._foot_at(overlay)

        taken = overlay.press(left + 30, top + 7)

        assert taken is True
        assert posted == ["foot_press|30|7"]

    def test_a_held_press_drags_and_the_button_coming_up_lets_go(self):
        overlay, posted = _a_windows_own_hud(FakeEngine(), foot=_Foot())
        left, top = self._foot_at(overlay)
        overlay.press(left + 30, top + 7)

        assert overlay.holding is True
        overlay.drag_to(left + 30, top + 25)
        overlay.release()

        assert posted == ["foot_press|30|7", "foot_drag|30|25", "foot_release|30|25"]
        assert overlay.holding is False

    def test_the_wheel_over_the_block_is_the_sources_too(self):
        overlay, posted = _a_windows_own_hud(FakeEngine(), foot=_Foot())
        left, top = self._foot_at(overlay)

        taken = overlay.wheel(left + 10, top + 10, -2)

        assert taken is True
        assert posted == ["foot_wheel|-2|10|10"]

    def test_the_wheel_elsewhere_on_the_hud_turns_nothing_and_is_still_the_huds(self):
        overlay, posted = _a_windows_own_hud(FakeEngine(), foot=_Foot())

        assert overlay.wheel(MARGIN + 2, MARGIN + 2, 1) is True
        assert overlay.wheel(2000, 2000, 1) is False
        assert posted == []

    def test_a_press_on_a_published_huds_block_is_said_to_that_side(
            self, tmp_path: Path, hud: Path):
        painted = tmp_path / "portrait_foot.png"
        Image.new("RGBA", (120, 40), (10, 20, 30, 255)).save(painted)
        _publish(hud, foot={"file": str(painted), "width": 120, "height": 40})
        overlay = _overlay(tmp_path, hud, FakeEngine())
        overlay.tick(viewport=(1200, 800))
        left, top = self._foot_at(overlay)

        overlay.press(left + 30, top + 7)
        overlay.release()

        assert _commands(tmp_path) == ["portrait_foot_press|30|7", "portrait_foot_release|30|7"]

    def test_a_right_click_on_the_block_asks_the_source_for_its_menu_there(self):
        overlay, posted = _a_windows_own_hud(FakeEngine(), foot=_Foot())
        left, top = self._foot_at(overlay)

        taken = overlay.right_press(left + 30, top + 7)

        assert taken is True
        assert posted == ["foot_menu|30|7"]
        assert overlay.holding is False

    def test_a_right_click_off_the_block_asks_for_nothing(self):
        overlay, posted = _a_windows_own_hud(FakeEngine(), foot=_Foot())

        assert overlay.right_press(MARGIN + 2, MARGIN + 2) is True
        assert overlay.right_press(2000, 2000) is False
        assert posted == []

    def test_a_hud_without_a_block_has_nothing_at_its_foot_to_press(self):
        overlay, _posted = _a_windows_own_hud(FakeEngine())

        assert overlay.targets.foot is None


class TestWhatTheButtonsGrayOnIsTheFunestrasOwn:
    @staticmethod
    def _shown(playing: PlayingFacts | None) -> dict:
        model = HudModel(funestra="portrait", kind=HudKind.SATELLITE, facts=HudFacts(
            funestra="portrait", has_osr2=True, has_funscript=False, longer_than_a_step=False))
        overlay = HudOverlay(source=WindowsOwnHud(lambda: model, lambda command: None),
                             drawn_on=DrawnOn(FakeEngine()), clock=lambda: 0.0)
        overlay.tick(playing=playing)
        return {button.command: button for _rect, button in overlay.targets.buttons}

    def test_a_video_with_a_funscript_lights_the_jump_whatever_the_host_guessed(self):
        shown = self._shown(PlayingFacts(has_funscript=True, longer_than_a_step=True, image=False))

        assert not shown["portrait_funscript_jump"].dim
        assert not shown["portrait_nudge_next"].dim

    def test_with_nothing_said_of_the_playing_the_hosts_facts_stand(self):
        shown = self._shown(None)

        assert shown["portrait_funscript_jump"].dim


class TestALockPressedLightsAtOnce:
    @staticmethod
    def _hud(clock):
        host = {"locked": False}
        posted: list[str] = []

        def model() -> HudModel:
            return HudModel(funestra="portrait", kind=HudKind.SATELLITE,
                            facts=HudFacts(funestra="portrait", locked=host["locked"]))

        engine = FakeEngine()
        overlay = HudOverlay(source=WindowsOwnHud(model, posted.append),
                             drawn_on=DrawnOn(engine), clock=clock)
        overlay.tick()
        return overlay, host, posted, engine

    @staticmethod
    def _lit(overlay: HudOverlay) -> bool:
        overlay.tick()
        return next(b for _rect, b in overlay.targets.buttons if b.command == "portrait_lock").lit

    @staticmethod
    def _press_the_lock(overlay: HudOverlay, engine: FakeEngine) -> None:
        (x, y, w, h), _button = next((rect, b) for rect, b in overlay.targets.buttons
                                     if b.command == "portrait_lock")
        (left, top, _bgra), = engine.overlays.values()
        overlay.press(left + x + w // 2, top + y + h // 2)

    def test_a_click_on_the_lock_lights_it_before_the_host_has_locked_and_still_asks_the_host(self):
        overlay, _host, posted, engine = self._hud(lambda: 0.0)

        self._press_the_lock(overlay, engine)

        assert self._lit(overlay)
        assert posted == ["portrait_lock"]

    def test_the_lock_key_lights_it_the_same_way(self):
        overlay, _host, _posted, _engine = self._hud(lambda: 0.0)

        overlay.lock_pressed()

        assert self._lit(overlay)

    def test_once_the_host_has_locked_the_light_is_the_hosts_again(self):
        overlay, host, _posted, _engine = self._hud(lambda: 0.0)
        overlay.lock_pressed()
        host["locked"] = True
        self._lit(overlay)

        host["locked"] = False

        assert not self._lit(overlay)

    def test_a_lock_the_host_never_takes_goes_dark_again(self):
        now = [0.0]
        overlay, _host, _posted, _engine = self._hud(lambda: now[0])
        overlay.lock_pressed()

        now[0] = LOCK_LIGHT_WAITS_S + 0.1

        assert not self._lit(overlay)


class TestAPassThatOnlyMovesTheRow:
    _START = ScrubberRowDraw(RowHud(position_ms=0.0, duration_ms=10_000.0))
    _HALFWAY = ScrubberRowDraw(RowHud(position_ms=5_000.0, duration_ms=10_000.0))

    def _drawn_afresh(self, tmp_path, hud) -> np.ndarray:
        overlay = _overlay(tmp_path, hud, engine := FakeEngine())
        overlay.tick(scrubber_row=self._HALFWAY)
        return engine.overlays[overlay.overlay_id][2]

    def test_draws_the_row_without_working_out_the_rest_of_the_hud_again(
            self, tmp_path, hud, monkeypatch):
        engine = FakeEngine()
        overlay = _overlay(tmp_path, hud, engine)
        overlay.tick(scrubber_row=self._START)
        halfway = self._drawn_afresh(tmp_path, hud)
        worked_out = []
        monkeypatch.setattr(HudRenderer, "render", lambda *_, **__: worked_out.append("the HUD"))

        overlay.tick(scrubber_row=self._HALFWAY)

        assert worked_out == []
        assert np.array_equal(engine.overlays[overlay.overlay_id][2], halfway)

    def test_a_row_back_after_the_hud_changed_without_one_comes_with_the_hud_as_it_is_now(
            self, tmp_path, hud):
        engine = FakeEngine()
        overlay = _overlay(tmp_path, hud, engine)
        overlay.tick(scrubber_row=self._START)
        _publish(hud, title="Locked")
        overlay.tick(scrubber_row=None)

        overlay.tick(scrubber_row=self._HALFWAY)

        assert np.array_equal(engine.overlays[overlay.overlay_id][2], self._drawn_afresh(tmp_path, hud))


class TestWhatTheHudTellsTheFrameRecord:
    def test_a_first_draw_names_reading_what_it_shows_drawing_it_whole_and_handing_it_to_mpv(
            self, tmp_path, hud):
        laps: list[str] = []
        overlay = _overlay(tmp_path, hud, FakeEngine(), lap=laps.append)

        overlay.tick()

        assert laps == ["reading what the HUD shows", "the HUD's OSR2 readout",
                        "drawing the HUD whole, for a first draw", "handing the HUD to mpv"]

    def test_a_draw_while_mpv_still_copies_the_first_is_named_for_its_own_reason(
            self, tmp_path, hud):
        laps: list[str] = []
        overlay = _overlay(tmp_path, hud, _EngineMpvTakesItsTime(), lap=laps.append)
        overlay.tick(scrubber_row=ScrubberRowDraw(RowHud(position_ms=0.0, duration_ms=10_000.0)))
        laps.clear()

        overlay.tick(scrubber_row=ScrubberRowDraw(RowHud(position_ms=20.0, duration_ms=10_000.0)))

        assert "drawing the HUD's row, for the scrubber row" in laps

    def test_a_playhead_that_moved_names_drawing_only_the_row_for_it(self, tmp_path, hud):
        laps: list[str] = []
        overlay = _overlay(tmp_path, hud, FakeEngine(), lap=laps.append)
        overlay.tick(scrubber_row=ScrubberRowDraw(RowHud(position_ms=0.0, duration_ms=10_000.0)))
        laps.clear()

        overlay.tick(scrubber_row=ScrubberRowDraw(RowHud(position_ms=20.0, duration_ms=10_000.0)))

        assert laps == ["reading what the HUD shows", "the HUD's OSR2 readout",
                        "drawing the HUD's row, for the scrubber row", "handing the HUD to mpv"]

    def test_a_pass_with_nothing_new_names_no_draw(self, tmp_path, hud):
        laps: list[str] = []
        overlay = _overlay(tmp_path, hud, FakeEngine(), lap=laps.append)
        overlay.tick()
        laps.clear()

        overlay.tick()

        assert laps == ["reading what the HUD shows", "the HUD's OSR2 readout"]

    def test_a_hover_names_its_draw(self, tmp_path, hud):
        laps: list[str] = []
        overlay = _overlay(tmp_path, hud, FakeEngine(), lap=laps.append)
        overlay.tick()
        rect = {kind: r for r, kind in overlay.targets.loop}["action"]
        laps.clear()

        overlay.motion(rect[0] + MARGIN + 2, rect[1] + MARGIN + 2)

        assert laps == ["drawing the HUD whole, for a hover", "handing the HUD to mpv"]

    def test_a_hud_that_went_away_names_taking_it_down(self, tmp_path, hud):
        laps: list[str] = []
        overlay = _overlay(tmp_path, hud, FakeEngine(), lap=laps.append)
        overlay.tick()
        hud.unlink()
        laps.clear()

        overlay.tick()

        assert laps == ["reading what the HUD shows", "the HUD's OSR2 readout",
                        "taking the HUD down"]


class _HeldJobs:
    def __init__(self) -> None:
        self.jobs: list[tuple] = []

    def __call__(self, work, then=None) -> None:
        self.jobs.append((work, then))

    def run(self) -> None:
        jobs, self.jobs = self.jobs, []
        for work, then in jobs:
            done = work()
            if then is not None:
                then(done)


def _republish_with_new_thumbnails(tmp_path: Path, hud: Path, name: str) -> None:
    published = json.loads(hud.read_text(encoding="utf-8"))
    thumbnail = tmp_path / f"{name}.jpg"
    Image.new("RGB", (40, 60), (30, 60, 90)).save(thumbnail)
    published["corner"] = {"path": f"C:/v/{name}.mp4", "thumb": str(thumbnail)}
    hud.write_text(json.dumps(published), encoding="utf-8")


class TestTheNavMapsThumbnailsAreLoadedBehindTheLoop:
    def test_the_hud_waits_for_its_thumbnails_with_the_last_one_still_up(self, tmp_path, hud):
        engine, behind = FakeEngine(), _HeldJobs()
        overlay = _overlay(tmp_path, hud, engine, behind=behind)
        overlay.tick()
        behind.run()
        overlay.tick()
        first = engine.overlays[overlay.overlay_id][2]
        _republish_with_new_thumbnails(tmp_path, hud, "next")

        overlay.tick()
        waiting = engine.overlays[overlay.overlay_id][2]
        behind.run()
        overlay.tick()

        assert (waiting is first, engine.overlays[overlay.overlay_id][2] is not first) == (
            True, True)

    def test_the_thumbnails_of_a_map_it_has_moved_on_from_are_let_go(self, tmp_path, hud):
        engine, behind = FakeEngine(), _HeldJobs()
        overlay = _overlay(tmp_path, hud, engine, behind=behind)
        _republish_with_new_thumbnails(tmp_path, hud, "first")
        overlay.tick()
        behind.run()
        overlay.tick()
        first_map = hud.read_text(encoding="utf-8")
        for name in ("second", "third"):
            _republish_with_new_thumbnails(tmp_path, hud, name)
            overlay.tick()
            behind.run()
            overlay.tick()

        hud.write_text(first_map, encoding="utf-8")
        overlay.tick()

        assert len(behind.jobs) == 1

    def test_a_map_whose_thumbnails_are_all_loaded_is_drawn_at_once(self, tmp_path, hud):
        engine, behind = FakeEngine(), _HeldJobs()
        overlay = _overlay(tmp_path, hud, engine, behind=behind)
        overlay.tick()
        behind.run()
        overlay.tick()
        first = engine.overlays[overlay.overlay_id][2]

        _locked(hud)
        overlay.tick()

        assert (behind.jobs, engine.overlays[overlay.overlay_id][2] is first) == ([], False)


def _republish_with_a_job_queue(tmp_path: Path, hud: Path, stamp: str) -> Path:
    published = json.loads(hud.read_text(encoding="utf-8"))
    image = tmp_path / f"portrait_hud_foot_{stamp}.png"
    Image.new("RGBA", (120, 40), (30, 60, 90, 255)).save(image)
    published["foot"] = {"file": str(image), "width": 120, "height": 40, "stamp": stamp}
    hud.write_text(json.dumps(published), encoding="utf-8")
    return image


class TestTheJobQueuesImageIsLoadedBehindTheLoop:
    def _opened(self, monkeypatch) -> list[str]:
        opened: list[str] = []
        real = satellite_hud.Image.open

        def opening(path, *args, **kwargs):
            opened.append(Path(path).name)
            return real(path, *args, **kwargs)

        monkeypatch.setattr(satellite_hud.Image, "open", opening)
        return opened

    def test_the_hud_waits_for_a_new_image_with_the_last_one_still_up(
            self, tmp_path, hud, monkeypatch):
        engine, behind = FakeEngine(), _HeldJobs()
        overlay = _overlay(tmp_path, hud, engine, behind=behind)
        overlay.tick()
        behind.run()
        overlay.tick()
        first = engine.overlays[overlay.overlay_id][2]
        image = _republish_with_a_job_queue(tmp_path, hud, "a1")
        opened = self._opened(monkeypatch)

        overlay.tick()
        waiting, opened_on_the_loop = engine.overlays[overlay.overlay_id][2], opened[:]
        behind.run()
        overlay.tick()

        assert (waiting is first, image.name in opened_on_the_loop, image.name in opened,
                engine.overlays[overlay.overlay_id][2] is not first) == (True, False, True, True)

    def test_an_image_already_shown_is_not_loaded_again(self, tmp_path, hud):
        engine, behind = FakeEngine(), _HeldJobs()
        overlay = _overlay(tmp_path, hud, engine, behind=behind)
        _republish_with_a_job_queue(tmp_path, hud, "a1")
        overlay.tick()
        behind.run()
        overlay.tick()

        _locked(hud)
        overlay.tick()

        assert behind.jobs == []


class TestAPublishedHudReadBehindTheLoop:
    def test_of_two_huds_heard_before_one_pass_the_later_is_the_one_shown(self, tmp_path):
        hud_file = tmp_path / "portrait_hud.json"
        hud_file.write_text(json.dumps({"funestra": "portrait", "title": "first"}),
                            encoding="utf-8")

        def heard_twice(read, *, rung_by):
            def take() -> list:
                first = read()
                hud_file.write_text(json.dumps({"funestra": "portrait", "title": "second"}),
                                    encoding="utf-8")
                return [heard for heard in (first, read()) if heard is not None]
            return take

        published = PublishedHud(hud_file, tmp_path / "dashboard_cmd.txt", follow=heard_twice)

        model, changed = published.next(None)

        assert (model.title, changed) == ("second", True)

    def test_nothing_heard_leaves_the_hud_on_screen(self, tmp_path):
        shown = HudModel(funestra="portrait", title="on screen")
        published = PublishedHud(tmp_path / "portrait_hud.json", tmp_path / "dashboard_cmd.txt",
                                 follow=lambda _read, *, rung_by: list)

        assert published.next(shown) == (shown, False)
