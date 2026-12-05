from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from host_controls_fakes import a_hud
from PIL import Image, ImageDraw
from satellite_rows import funestra_rows, short_name
from shared_ui import colors
from shared_ui.palette import (
    BG_BUTTON,
    BLUE,
    BORDER_PANEL,
    GREEN,
    RED,
    TEXT_MUTED,
    TEXT_PRIMARY,
    WHITE,
    hovered,
)
from shared_ui.spacing import BUTTON_GAP, MARGIN_STANDARD
from shared_ui.type_scale import SIZE_BODY, SIZE_TINY

from funestra import satellite_hud_nav_map, satellite_hud_paint
from funestra.geometry import Rect
from funestra.host_controls import HostControlsSection
from funestra.hud import ACTIVE_DOT, load_font, tooltip_for
from funestra.hud_button import FIT_THE_WORD, Button
from funestra.hud_controls import PLAYBACK_SPEED, playback_speed_buttons
from funestra.hud_kinds import HudFacts, HudKind, title_choices
from funestra.hud_minimize import RESTORE_TOOLTIP, minimize_command
from funestra.hud_minimize import ROOM as MINUS_ROOM
from funestra.hud_placement import HudCorner
from funestra.hud_row import SCRUBBER, RowHud, row_part
from funestra.hud_sections import DIVIDER_H, SECTION_GAP
from funestra.hud_title import PLAYBACK_SPEED_LABEL
from funestra.modes import MainMode, Osr2State
from funestra.name_copy import COPY_NAME
from funestra.osr2_visualizer import (
    DRIVEN_BY_ROBOT_HAND,
    DriveHud,
)
from funestra.playhead import time_text_font
from funestra.satellite_hud import (
    COL_LABEL_GAP,
    COL_LABEL_H,
    CONTROL_ROW_H,
    CTRL_BTN,
    ELLIPSIS_ROOM,
    FILTER_BTN,
    MAP_THUMB_LONG_SIDE,
    NAV_MAP_CELLS,
    NAV_MAP_GAP,
    NAV_MAP_RIGHT_RESERVE,
    PAD,
    ROW_LABEL_GUTTER,
    THUMBNAIL_GAP,
    TITLE_ROW_H,
    TITLE_X,
    HudCell,
    HudModel,
    NavMapRects,
    PaintedFoot,
    ellipsis_rects,
    looped_group_rect,
    nav_map_row_width,
    place_size,
    place_width,
)
from funestra.satellite_hud_clicks import FILTER_TOOLTIP, HudClicks, button_tooltip
from funestra.satellite_hud_nav_map import narrowed_to_window
from funestra.satellite_hud_paint import DrawnWith, HudRenderer
from funestra.volume import VolumeHud


def _declared(rendered) -> list:
    return [(rect, button) for rect, button in rendered.targets.buttons
            if button.command != minimize_command(button.command.split("_")[0])]


def _names(rendered) -> list[str]:
    return [short_name(button) for _rect, button in _declared(rendered)]


def _rects(rendered) -> dict:
    return {short_name(button): rect for rect, button in rendered.targets.buttons}


@pytest.fixture
def thumb(tmp_path: Path) -> str:
    path = tmp_path / "thumb.jpg"
    Image.new("RGB", (40, 60), (30, 30, 30)).save(path)
    return str(path)


VIDEO_SHAPES = {
    "portrait": [(90, 160), (132, 160), (160, 90)],
    "landscape": [(160, 90), (160, 125), (160, 69)],
}


@pytest.fixture
def video_thumb(tmp_path: Path):
    def make(funestra: str, shape: tuple[int, int]) -> str:
        path = tmp_path / f"{funestra}-{shape[0]}x{shape[1]}.jpg"
        if not path.exists():
            Image.new("RGB", shape, (30, 30, 30)).save(path)
        return str(path)
    return make


def _sides_and_shapes() -> list[tuple[str, tuple[int, int]]]:
    return [(funestra, shape) for funestra, shapes in VIDEO_SHAPES.items() for shape in shapes]


def _model(**overrides) -> HudModel:
    base = {"funestra": "portrait", "locked": True, "title": "Locked"}
    base.update(overrides)
    base.setdefault("rows", funestra_rows(base["funestra"]))
    return HudModel(**base)


def _rgb(bgra: np.ndarray) -> np.ndarray:
    return bgra[:, :, [2, 1, 0]]


def _dividers(rendered) -> list[int]:
    rgba = rendered.bgra[:, :, [2, 1, 0, 3]]
    return [y for y in range(rgba.shape[0]) if (rgba[y] == (*BORDER_PANEL, 255)).all()]


def _lines_between(rendered, above_ends: int, below_starts: int) -> int:
    return sum(above_ends <= line < below_starts for line in _dividers(rendered))


def _nav_map_top(rendered) -> int:
    corner_y = rendered.targets.click[0][0][1]
    return corner_y - ELLIPSIS_ROOM - COL_LABEL_GAP - COL_LABEL_H


def test_render_fills_the_hud_and_draws_the_nav_map(thumb):
    rendered = HudRenderer("portrait").render(
        _model(corner=HudCell(path="c.mp4", thumb=thumb),
               seeds=(HudCell(path="s1.mp4", thumb=thumb),),
               actions=(HudCell(path="a1.mp4", thumb=thumb, label="alpha"),))
    )

    assert (rendered.bgra[:, :, 3] > 0).mean() > 0.5


def _crowded(funestra: str, thumb: str) -> HudModel:
    return _model(
        funestra=funestra, locked=False, title="Unlocked · Shuffle", current_action="Alpha",
        corner=HudCell(path="c.mp4", thumb=thumb),
        seeds=tuple(HudCell(path=f"s{i}.mp4", thumb=thumb) for i in range(6)),
        actions=tuple(HudCell(path=f"a{i}.mp4", thumb=thumb, label="Alpha") for i in range(4)),
        seed_count=7, action_count=5,
    )


@pytest.mark.parametrize(("funestra", "shape"), _sides_and_shapes())
def test_the_nav_map_is_three_cells_a_side_whatever_shape_its_clips_are(funestra, shape, video_thumb):
    rendered = HudRenderer(funestra).render(_crowded(funestra, video_thumb(funestra, shape)))

    rects = [rect for rect, _path in rendered.targets.click]
    columns = {x for x, _y, _w, _h in rects}
    rows = {y for _x, y, _w, _h in rects}
    assert (len(columns), len(rows)) == (NAV_MAP_CELLS, NAV_MAP_CELLS)


@pytest.mark.parametrize(("funestra", "shape"), _sides_and_shapes())
def test_the_hud_stops_where_its_last_controls_do(funestra, shape, video_thumb):
    thumb = video_thumb(funestra, shape)
    rendered = HudRenderer(funestra).render(
        replace(_crowded(funestra, thumb), next_up=HudCell(path="next.mp4", thumb=thumb)))
    height, width = rendered.bgra.shape[:2]

    ex, _ey, ew, _eh = rendered.targets.expand
    nx, _ny, nw, _nh = _rects_by_path(rendered)["next.mp4"]
    loop = {kind: rect for rect, kind in rendered.targets.loop}
    _lx, ly, _lw, lh = loop["action"]
    assert max(ex + ew, nx + nw) == width - PAD
    assert ly + lh == height - PAD


@pytest.mark.parametrize("funestra", VIDEO_SHAPES)
def test_the_nav_map_holds_its_cells_and_buttons_in_place_whatever_shape_its_clips_are(
        funestra, video_thumb):
    renderer = HudRenderer(funestra)
    lone = renderer.render(_model(funestra=funestra, corner=HudCell(
        path="c.mp4", thumb=video_thumb(funestra, VIDEO_SHAPES[funestra][0]))))
    crowded = [renderer.render(_crowded(funestra, video_thumb(funestra, shape)))
               for shape in VIDEO_SHAPES[funestra]]

    assert len({rendered.bgra.shape for rendered in [lone, *crowded]}) == 1
    assert len({tuple(rect for rect, _path in rendered.targets.click)
                for rendered in crowded}) == 1
    assert len({(rendered.targets.expand, tuple(rendered.targets.loop))
                for rendered in [lone, *crowded]}) == 1


def test_the_hud_is_as_tall_with_one_act_on_its_nav_map_as_with_three(thumb):
    renderer = HudRenderer("portrait")
    corner = HudCell(path="c.mp4", thumb=thumb)
    one = renderer.render(_model(corner=corner))
    three = renderer.render(_model(corner=corner, actions=(
        HudCell(path="a1.mp4", thumb=thumb, label="beta"),
        HudCell(path="a2.mp4", thumb=thumb, label="gamma"))))

    assert one.bgra.shape[0] == three.bgra.shape[0]


def test_the_column_loop_button_stays_at_the_foot_of_the_nav_map_however_long_the_column(thumb):
    renderer = HudRenderer("portrait")
    corner = HudCell(path="c.mp4", thumb=thumb)
    one = renderer.render(_model(corner=corner))
    three = renderer.render(_model(corner=corner, actions=(
        HudCell(path="a1.mp4", thumb=thumb, label="beta"),
        HudCell(path="a2.mp4", thumb=thumb, label="gamma"))))

    def column_loop(rendered):
        return {kind: rect for rect, kind in rendered.targets.loop}["action"]

    assert column_loop(one) == column_loop(three)
    assert column_loop(one)[1] + column_loop(one)[3] == one.bgra.shape[0] - PAD


def test_a_satellite_with_no_clip_yet_keeps_the_room_its_nav_map_will_take(thumb):
    renderer = HudRenderer("portrait")
    shell = renderer.render(_model(title="Unlocked"))
    mapped = renderer.render(_model(title="Unlocked",
                                    corner=HudCell(path="c.mp4", thumb=thumb)))

    assert shell.bgra.shape == mapped.bgra.shape


def test_render_rings_the_locked_clip_in_white(thumb):
    def ring_ink(locked: bool) -> int:
        rendered = HudRenderer("portrait").render(
            _model(locked=locked, title="Locked" if locked else "Unlocked",
                   corner=HudCell(path="c.mp4", thumb=thumb))
        )
        below_the_lock_bar = _rgb(
            rendered.bgra)[PAD + TITLE_ROW_H:, :]
        return int((below_the_lock_bar > 248).all(
            axis=2).sum())

    assert ring_ink(True) > 0
    assert ring_ink(False) == 0


def test_the_lock_ring_follows_the_clip_being_held(thumb):
    def ring_ink(playing) -> tuple[int, int]:
        rendered = HudRenderer("portrait").render(
            _model(playing=playing, active_loop="seed",
                   title="Looping seeds · Locked · Shuffle",
                   corner=HudCell(path="c.mp4", thumb=thumb),
                   seeds=(HudCell(path="s1.mp4", thumb=thumb),)))
        rgb = _rgb(rendered.bgra)

        def white_in(rect) -> int:
            x, y, w, h = rect
            return int((rgb[y:y + h, x:x + w] > 248).all(axis=2).sum())

        corner_rect, seed_rect = rendered.targets.click[0][0], rendered.targets.click[1][0]
        return white_in(corner_rect), white_in(seed_rect)

    corner_ringed, seed_bare = ring_ink(("corner", 0))
    corner_bare, seed_ringed = ring_ink(("seed", 0))
    assert corner_ringed > corner_bare
    assert seed_ringed > seed_bare


def test_render_without_a_corner_still_draws_the_shell():
    rendered = HudRenderer("landscape").render(
        HudModel(funestra="landscape", locked=False, title="Unlocked"))

    assert (rendered.bgra[:, :, 3] > 0).any()
    assert rendered.targets.click == []
    assert rendered.targets.expand is None


def test_the_dot_lights_up_only_on_the_active_side(thumb):
    def dot(active: bool) -> np.ndarray:
        rendered = HudRenderer("portrait").render(
            _model(active=active, title="Unlocked · Shuffle",
                   corner=HudCell(path="c.mp4", thumb=thumb)))
        left = PAD + MINUS_ROOM
        return _rgb(rendered.bgra)[PAD + 2:PAD + 8, left + 3:left + 9]

    assert np.allclose(dot(True).reshape(-1, 3).mean(axis=0), WHITE, atol=40)
    assert np.allclose(dot(False).reshape(-1, 3).mean(axis=0), TEXT_MUTED, atol=40)


def test_the_dot_sits_in_the_same_corner_at_the_same_size_on_a_satellites_hud_as_on_the_main_funestras_for_a_reader_glancing_across_screens(thumb):
    def white_box(rgb: np.ndarray) -> tuple[int, int, int, int]:
        frame = rgb[:TITLE_ROW_H, PAD + MINUS_ROOM:PAD + MINUS_ROOM + ACTIVE_DOT + 2]
        rows, cols = np.where((frame == np.array(WHITE)).all(axis=-1))
        return int(cols.min()), int(rows.min()), int(cols.max() - cols.min()), int(rows.max() - rows.min())

    satellite = white_box(_rgb(HudRenderer("portrait").render(
        _model(active=True, title="Unlocked", corner=HudCell(path="c.mp4", thumb=thumb))).bgra))
    main = white_box(_rgb(HudRenderer("main").render(_model(
        funestra="main", kind=HudKind.MAIN, active=True, title="Unlocked",
        facts=HudFacts(main_mode=MainMode.KINO))).bgra))

    assert satellite[0] == main[0]
    assert satellite[2:] == main[2:]
    assert satellite[1] == main[1]


def test_the_title_sits_as_far_from_the_top_on_the_main_funestras_hud_as_on_a_satellites(thumb):
    def ink_rows(rgb: np.ndarray) -> tuple[int, int]:
        text = rgb[:TITLE_ROW_H + PAD, TITLE_X + MINUS_ROOM:TITLE_X + MINUS_ROOM + 40]
        rows = np.nonzero((text > 200).all(axis=2).any(axis=1))[0]
        return int(rows.min()), int(rows.max())

    satellite = ink_rows(_rgb(HudRenderer("portrait").render(
        _model(active=True, title="Unlocked", corner=HudCell(path="c.mp4", thumb=thumb))).bgra))
    main = ink_rows(_rgb(HudRenderer("main").render(_model(
        funestra="main", kind=HudKind.MAIN, active=True, title="Unlocked",
        facts=HudFacts(main_mode=MainMode.KINO))).bgra))

    assert satellite == main


def test_the_title_starts_clear_of_the_dot(thumb):
    rendered = HudRenderer("portrait").render(
        _model(active=True, title="Unlocked", corner=HudCell(path="c.mp4", thumb=thumb)))
    rgb = _rgb(rendered.bgra)

    past_the_dots_edge = MINUS_ROOM + PAD + ACTIVE_DOT + 2
    gap = rgb[PAD:PAD + 14, past_the_dots_edge:MINUS_ROOM + TITLE_X]
    assert (gap > 200).all(axis=2).sum() == 0, "text ink in the gap before the text starts"


def test_a_status_too_wide_for_the_nav_map_is_drawn_smaller_or_cut_short_rather_than_widening_the_hud(thumb):
    def rendered(label: str):
        return HudRenderer("portrait").render(
            _model(title=label, corner=HudCell(path="c.mp4", thumb=thumb)))

    short = rendered("Locked")
    long = rendered("Looping actions · Locked · Latest · Favorites · Enhanceds · beta gamma")
    bar = _rgb(long.bgra)[PAD:PAD + TITLE_ROW_H, TITLE_X:]
    inked_columns = np.nonzero((bar > 200).all(axis=2).any(axis=0))[0]

    assert long.bgra.shape == short.bgra.shape
    assert TITLE_X + inked_columns.max() < long.bgra.shape[1] - PAD


def _control_band_top(rendered) -> int:
    return min(y for (_x, y, _w, _h), button in _declared(rendered) if button.command != COPY_NAME)


def test_the_file_on_screen_is_named_in_muted_gray_under_the_title(thumb):
    renderer = HudRenderer("portrait")
    model = _model(title="Unlocked", corner=HudCell(path="c.mp4", thumb=thumb))
    named = renderer.render(model, drawn_with=DrawnWith(video="example clip one"))

    strip = _rgb(named.bgra)[PAD + TITLE_ROW_H:_dividers(named)[0], TITLE_X:-PAD]
    assert (strip > 80).any(axis=2).sum() > 0
    assert (strip > 200).all(axis=2).sum() == 0


def _brightest_in(rendered, rect) -> int:
    x, y, w, h = rect
    return int(_rgb(rendered.bgra)[y:y + h, x:x + w].max())


def test_the_copy_icon_lights_up_under_the_pointer_like_the_huds_buttons(thumb):
    renderer = HudRenderer("portrait")
    model = _model(title="Unlocked", corner=HudCell(path="c.mp4", thumb=thumb))
    resting = renderer.render(model, drawn_with=DrawnWith(video="example clip one"))
    (rect, _copy), = [(r, b) for r, b in resting.targets.buttons if b.command == COPY_NAME]
    x, y, w, h = rect

    pointed_at = renderer.render(model, drawn_with=DrawnWith(
        video="example clip one", hover_pos=(x + w // 2, y + h // 2)))

    assert (_brightest_in(resting, rect), _brightest_in(pointed_at, rect)) == (
        max(TEXT_MUTED), max(hovered(TEXT_MUTED)))


def test_the_line_the_file_name_takes_is_kept_while_there_is_no_name(thumb):
    renderer = HudRenderer("portrait")
    model = _model(title="Unlocked", corner=HudCell(path="c.mp4", thumb=thumb))
    bare = renderer.render(model)
    named = renderer.render(model, drawn_with=DrawnWith(video="example clip one"))

    assert bare.bgra.shape == named.bgra.shape
    assert _control_band_top(bare) == _control_band_top(named)


def test_a_note_after_a_name_shortens_the_name_rather_than_widening_the_hud(thumb):
    renderer = HudRenderer("portrait")
    corner = HudCell(path="c.mp4", thumb=thumb)
    name = "Example Folder / seed 123456789012345"

    named = renderer.render(_model(title="Unlocked", corner=corner), drawn_with=DrawnWith(video=name))
    noted = renderer.render(
        _model(title="Unlocked", corner=corner,
               item_note="Enhance 1 — 1 of 2 · Enhancing…"), drawn_with=DrawnWith(video=name))

    assert noted.bgra.shape == named.bgra.shape


def test_a_note_about_a_clip_with_no_name_is_drawn_on_the_kept_name_line(thumb):
    renderer = HudRenderer("portrait")
    corner = HudCell(path="c.mp4", thumb=thumb)

    bare = renderer.render(_model(title="Unlocked", corner=corner))
    noted = renderer.render(_model(title="Unlocked", corner=corner, item_note="Enhancing…"))

    def name_line_ink(rendered) -> int:
        line = _rgb(rendered.bgra)[PAD + TITLE_ROW_H:_dividers(rendered)[0], PAD:-PAD]
        return int((line > 80).any(axis=2).sum())

    assert name_line_ink(noted) > name_line_ink(bare) == 0
    assert noted.bgra.shape == bare.bgra.shape


def test_the_nav_map_sits_where_it_sits_however_long_the_status_is(thumb):
    def corner(label: str):
        rendered = HudRenderer("portrait").render(
            _model(title=label, corner=HudCell(path="c.mp4", thumb=thumb)))
        (x, y, _w, _h), _path = rendered.targets.click[0]
        return x, y

    assert (corner("Looping actions · Latest · Favorites · beta gamma")
            == corner("Locked · Shuffle") == corner(""))


def test_render_exposes_the_controls_it_drew(thumb):
    rendered = HudRenderer("portrait").render(
        _model(corner=HudCell(path="c.mp4", thumb=thumb),
               seeds=(HudCell(path="s1.mp4", thumb=thumb),),
               actions=(HudCell(path="a1.mp4", thumb=thumb, label="gamma"),),
               current_action="alpha")
    )

    assert [path for _rect, path in rendered.targets.click] == ["c.mp4", "s1.mp4", "a1.mp4"]
    assert sorted(kind for _rect, kind in rendered.targets.loop) == ["action", "seed"]
    assert [name for _rect, name in rendered.targets.filter] == ["alpha", "gamma"]
    assert rendered.targets.expand is not None


def test_a_hud_that_declares_no_buttons_holds_no_band_open_for_them():
    renderer = HudRenderer("landscape")
    bare = renderer.render(HudModel(funestra="landscape", title="Unlocked"))
    one_row = renderer.render(HudModel(funestra="landscape", title="Unlocked",
                                       rows=(funestra_rows("landscape")[-1],)))

    assert _declared(bare) == []
    assert one_row.bgra.shape[0] - bare.bgra.shape[0] == CTRL_BTN + 2 * SECTION_GAP + DIVIDER_H


def test_render_draws_the_sides_own_controls_even_with_no_clip():
    rendered = HudRenderer("landscape").render(
        _model(funestra="landscape", locked=False, title="Unlocked"))

    assert _names(rendered) == [
        "prev", "next", "lock", "trash", "favorites", "reset", "minimize",
    ]


def test_the_minimize_button_wears_a_bar_rather_than_a_font_icon_counting_only_ink_inside_the_border_and_brighter_than_the_ground():
    rendered = HudRenderer("landscape").render(
        _model(funestra="landscape", title="Unlocked"))
    x, y, w, h = _rects(rendered)["minimize"]
    inside = _rgb(rendered.bgra)[y + 2:y + h - 2, x + 2:x + w - 2]
    ys, xs = np.nonzero((inside > 150).all(axis=2))

    assert len(ys), "the minimize button drew no mark at all"
    assert xs.max() - xs.min() > ys.max() - ys.min()


def _lit_ink(rect, rendered) -> int:
    x, y, w, h = rect
    rgb = _rgb(rendered.bgra)[y:y + h, x:x + w].astype(int)
    green = (rgb[:, :, 1] > 100) & (rgb[:, :, 0] < 100) & (rgb[:, :, 2] < 100)
    return int(green.sum())


def test_the_state_controls_and_favorite_mark_light_up_when_they_apply():
    def rendered_with(*, locked=False, favorites=False, is_favorite=False):
        return HudRenderer("landscape").render(
            _model(funestra="landscape", locked=locked, title="Unlocked",
                   is_favorite=is_favorite,
                   rows=funestra_rows("landscape", locked=locked, favorites=favorites)), drawn_with=DrawnWith(video="example - scene one"))

    off = rendered_with()
    on = rendered_with(locked=True, is_favorite=True, favorites=True)
    rects = _rects(on)

    assert _lit_ink(rects["lock"], on) > _lit_ink(rects["lock"], off)
    assert _lit_ink(rects["favorites"], on) > _lit_ink(rects["favorites"], off)
    assert _lit_ink(on.targets.favorite, on) > _lit_ink(off.targets.favorite, off)


def test_the_star_is_centered_under_the_dot():
    rendered = HudRenderer("landscape").render(
        HudModel(funestra="landscape", title="Unlocked", active=True, is_favorite=True), drawn_with=DrawnWith(video="example - scene one"))
    rgb = _rgb(rendered.bgra).astype(int)
    _x, star_top, _w, star_h = rendered.targets.favorite
    left_column = slice(PAD + MINUS_ROOM - 2, MINUS_ROOM + TITLE_X - 2)
    dot = (rgb[PAD:PAD + 14, left_column] > 200).all(axis=2)
    star_row = rgb[star_top:star_top + star_h, left_column]
    star = star_row[:, :, 1] - np.maximum(star_row[:, :, 0], star_row[:, :, 2]) > 40

    def middle(ink) -> float:
        columns = np.nonzero(ink.any(axis=0))[0]
        return (columns.min() + columns.max()) / 2

    assert abs(middle(dot) - middle(star)) <= 0.5


def test_the_bin_draws_red_because_it_takes_something_away():
    rendered = HudRenderer("landscape").render(
        _model(funestra="landscape", title="Unlocked"))
    rects = _rects(rendered)

    def red_ink(name: str) -> int:
        x, y, w, h = rects[name]
        pixels = _rgb(rendered.bgra)[y:y + h, x:x + w].astype(int)
        return int((pixels[:, :, 0] - pixels[:, :, 1]).max())

    assert red_ink("trash") > 60
    assert red_ink("prev") == 0


def test_a_running_loops_button_fills_white_and_not_the_locks_green(thumb):
    rendered = HudRenderer("portrait").render(_loop_model(thumb, ("corner", 0)))
    x, y, w, h = {kind: rect for rect, kind in rendered.targets.loop}["seed"]
    rgb = _rgb(rendered.bgra)[y:y + h, x:x + w].astype(int)

    assert (rgb > 240).all(axis=2).any()
    green = (rgb[:, :, 1] > 100) & (rgb[:, :, 0] < 100) & (rgb[:, :, 2] < 100)
    assert not green.any()


def test_the_playing_cell_is_brighter_than_the_others(tmp_path: Path):
    bright_thumb = tmp_path / "bright.jpg"
    Image.new("RGB", (40, 60), (240, 240, 240)).save(bright_thumb)
    cells = {
        "corner": HudCell(path="c.mp4", thumb=str(bright_thumb)),
        "seeds": (HudCell(path="s1.mp4", thumb=str(bright_thumb)),),
    }

    def corner_and_seed(playing) -> tuple[float, float]:
        rendered = HudRenderer("portrait").render(_model(playing=playing, **cells))
        corner_rect, seed_rect = rendered.targets.click[0][0], rendered.targets.click[1][0]

        def mean(rect):
            x, y, w, h = rect
            return float(_rgb(rendered.bgra)[y + 5:y + h - 5, x + 5:x + w - 5].mean())

        return mean(corner_rect), mean(seed_rect)

    corner_lit, seed_dim = corner_and_seed(("corner", 0))
    corner_dim, seed_lit = corner_and_seed(("seed", 0))
    assert corner_lit > corner_dim
    assert seed_lit > seed_dim


def _loop_model(thumb: str, playing, *, count: int = 12, loop: str = "seed") -> HudModel:
    return _model(
        locked=False, title=f"Looping {count + 1} seeds" if loop else "Unlocked",
        corner=HudCell(path="c.mp4", thumb=thumb),
        seeds=tuple(HudCell(path=f"s{i}.mp4", thumb=thumb) for i in range(count)),
        active_loop=loop, playing=playing,
    )


def _tail_ink(rendered) -> int:
    corner_rect = rendered.targets.click[0][0]
    seed_rects = [rect for rect, _p in rendered.targets.click[1:]]
    _before, after = ellipsis_rects(NavMapRects(corner_rect, seed_rects, []), "seed")
    x, y, w, h = after
    inset = 2
    inside = slice(y + inset, y + h - inset), slice(x + inset, x + w - inset)
    return int((_rgb(rendered.bgra)[inside] > 100).sum())


def test_a_nav_map_with_more_clips_than_fit_says_so_even_off_a_loop(thumb):
    long_row = HudRenderer("portrait").render(_loop_model(thumb, ("corner", 0), loop=""))
    short_row = HudRenderer("portrait").render(_loop_model(thumb, ("corner", 0), count=1, loop=""))

    assert _tail_ink(long_row) > 0
    assert _tail_ink(short_row) == 0


def test_switching_a_loop_off_leaves_the_nav_map_exactly_where_it_was(thumb):
    renderer = HudRenderer("portrait")
    looping = renderer.render(_loop_model(thumb, ("seed", 5)))
    ended = renderer.render(_loop_model(thumb, ("seed", 5), loop=""))

    assert looping.targets.click == ended.targets.click
    assert looping.targets.expand == ended.targets.expand
    assert [rect for rect, _kind in looping.targets.loop] == [rect for rect, _kind in ended.targets.loop]


def test_the_more_mark_reads_as_three_dots(thumb):
    rendered = HudRenderer("portrait").render(_loop_model(thumb, ("corner", 0)))
    corner_rect = rendered.targets.click[0][0]
    seed_rects = [rect for rect, _p in rendered.targets.click[1:]]
    _before, after = ellipsis_rects(NavMapRects(corner_rect, seed_rects, []), "seed")
    x, y, w, h = after
    row = (_rgb(rendered.bgra)[y + h // 2, x:x + w] > 100).any(axis=1)

    runs = sum(1 for i, on in enumerate(row) if on and not (i and row[i - 1]))
    assert runs == 3


def _marks_drawn(monkeypatch, module, painter: str) -> list[str]:
    drawn: list[str] = []
    real = getattr(module, painter)

    def spy(image, name, frame, color):
        drawn.append(name)
        real(image, name, frame, color)

    monkeypatch.setattr(module, painter, spy)
    return drawn


def test_the_more_marks_are_the_familys_dots_along_the_row_and_down_the_column(
        thumb, monkeypatch):
    drawn = _marks_drawn(monkeypatch, satellite_hud_nav_map, "paste_icon")

    HudRenderer("portrait").render(_crowded("portrait", thumb))

    assert {"more", "more_vertical"} <= set(drawn)


def test_the_filter_button_wears_the_familys_filter(thumb, monkeypatch):
    drawn = _marks_drawn(monkeypatch, satellite_hud_paint, "draw_icon")

    HudRenderer("portrait").render(
        _model(corner=HudCell(path="c.mp4", thumb=thumb), current_action="alpha"))

    assert "filter" in drawn


def test_the_more_mark_does_not_touch_the_loop_rectangle(thumb):
    rendered = HudRenderer("portrait").render(_loop_model(thumb, ("seed", 5)))
    corner_rect = rendered.targets.click[0][0]
    seed_rects = [rect for rect, _p in rendered.targets.click[1:]]
    rect = looped_group_rect(NavMapRects(corner_rect, seed_rects, []), "seed", reserve=ELLIPSIS_ROOM)
    before, _after = ellipsis_rects(NavMapRects(corner_rect, seed_rects, []), "seed")

    assert before[0] - rect[0] >= NAV_MAP_GAP
    bx, by, _bw, bh = rect
    assert int((_rgb(rendered.bgra)[by + 2:by + bh - 2, bx + 2:bx + NAV_MAP_GAP] > 100).sum()) == 0


def test_a_long_loop_draws_a_window_that_holds_the_clip_on_screen(thumb):
    rendered = HudRenderer("portrait").render(_loop_model(thumb, ("seed", 8)))

    drawn = [path for _rect, path in rendered.targets.click]
    assert "s8.mp4" in drawn


def test_a_loop_just_started_draws_the_clip_on_screen_in_the_corner(thumb):
    rendered = HudRenderer("portrait").render(_loop_model(thumb, ("corner", 0)))

    drawn = [path for _rect, path in rendered.targets.click]
    assert drawn[0] == "c.mp4"


def test_a_long_loop_lights_the_clip_on_screen_wherever_it_has_got_to(tmp_path: Path):
    bright = tmp_path / "bright.jpg"
    Image.new("RGB", (40, 60), (240, 240, 240)).save(bright)
    rendered = HudRenderer("portrait").render(_loop_model(str(bright), ("seed", 8)))

    by_path = {path: rect for rect, path in rendered.targets.click}

    def mean(rect):
        x, y, w, h = rect
        return float(_rgb(rendered.bgra)[y + 5:y + h - 5, x + 5:x + w - 5].mean())

    lit = mean(by_path["s8.mp4"])
    others = [mean(rect) for path, rect in by_path.items() if path != "s8.mp4"]
    assert others
    assert lit > max(others)


def test_a_long_loop_marks_that_it_runs_on_past_the_nav_map(thumb):
    renderer = HudRenderer("portrait")
    long_loop = renderer.render(_loop_model(thumb, ("corner", 0)))
    short_loop = renderer.render(_loop_model(thumb, ("corner", 0), count=1))

    assert _tail_ink(long_loop) > 0
    assert _tail_ink(short_loop) == 0


def test_a_sliding_loop_window_never_shifts_the_nav_map_between_two_mid_loop_frames_since_its_one_move_comes_as_the_loop_leaves_its_head(thumb):
    renderer = HudRenderer("portrait")
    at_start = renderer.render(_loop_model(thumb, ("corner", 0)))
    midway = renderer.render(_loop_model(thumb, ("seed", 5)))
    later = renderer.render(_loop_model(thumb, ("seed", 6)))

    assert [rect for rect, _p in midway.targets.click] == [rect for rect, _p in later.targets.click]
    assert midway.targets.loop == later.targets.loop
    assert midway.targets.expand == later.targets.expand
    assert at_start.targets.click[0][0] == midway.targets.click[0][0]
    assert at_start.targets.expand == midway.targets.expand
    def seed_buttons(t):
        return [rect for rect, kind in t.loop if kind == "seed"]
    assert seed_buttons(at_start.targets) == seed_buttons(midway.targets)


def test_the_action_column_stands_under_the_lit_cell_mid_loop(thumb):
    rendered = HudRenderer("portrait").render(_model(
        locked=False, title="Looping 13 seeds",
        corner=HudCell(path="c.mp4", thumb=thumb),
        seeds=tuple(HudCell(path=f"s{i}.mp4", thumb=thumb) for i in range(12)),
        actions=(HudCell(path="a0.mp4", thumb=thumb, label="Zeta"),),
        active_loop="seed", playing=("seed", 5),
    ))

    rects = {path: rect for rect, path in rendered.targets.click}
    corner_rect = rendered.targets.click[0][0]
    assert rects["a0.mp4"][0] == rects["s5.mp4"][0]
    assert rects["a0.mp4"][0] != corner_rect[0]


def test_the_nav_map_prints_how_big_each_axis_is(thumb):
    renderer = HudRenderer("portrait")

    def corner_ink(**counts) -> int:
        rendered = renderer.render(_model(corner=HudCell(path="c.mp4", thumb=thumb), **counts))
        (cx, cy, _cw, _ch), _path = rendered.targets.click[0]
        block = _rgb(rendered.bgra)[_nav_map_top(rendered):cy, PAD:cx - NAV_MAP_GAP]
        return int((block > 80).sum())

    assert corner_ink(seed_count=12, action_count=4) > 0
    assert corner_ink() == 0


def test_the_filtered_actions_label_is_lit(thumb):
    renderer = HudRenderer("portrait")

    def gutter_ink(filter_query: str) -> int:
        rendered = renderer.render(_model(
            corner=HudCell(path="c.mp4", thumb=thumb),
            actions=(HudCell(path="a1.mp4", thumb=thumb, label="gamma"),),
            current_action="alpha", filter_query=filter_query,
        ))
        bar = _lit_label_ink(rendered)
        return int(bar.sum())

    assert gutter_ink("alpha") > 0
    assert gutter_ink("") == 0
    assert gutter_ink("gamma") == 0


def _filter_button_fill(rendered, action: str) -> int:
    want = (colors.BLUE.red(), colors.BLUE.green(), colors.BLUE.blue())
    x, y, w, h = {name: rect for rect, name in rendered.targets.filter}[action]
    rgb = _rgb(rendered.bgra)[y:y + h, x:x + w].astype(int)
    return int((abs(rgb - want).max(axis=2) <= 2).sum())


def test_the_filter_button_lights_on_the_act_the_side_is_filtered_to(thumb):
    renderer = HudRenderer("portrait")

    def lit_ink(filter_query: str) -> int:
        return _filter_button_fill(renderer.render(_model(
            corner=HudCell(path="c.mp4", thumb=thumb),
            actions=(HudCell(path="a1.mp4", thumb=thumb, label="gamma"),),
            current_action="alpha", filter_query=filter_query,
        )), "alpha")

    assert lit_ink("alpha") > 0
    assert lit_ink("") == 0
    assert lit_ink("gamma") == 0


def test_a_row_the_filter_only_partly_matches_still_lights(thumb):
    renderer = HudRenderer("portrait")

    def lit_ink(current_action: str) -> int:
        return _filter_button_fill(renderer.render(_model(
            corner=HudCell(path="c.mp4", thumb=thumb),
            current_action=current_action, filter_query="gamma",
        )), current_action)

    assert lit_ink("gamma") > 0
    assert lit_ink("side gamma") > 0
    assert lit_ink("gamma, theta") > 0
    assert lit_ink("alpha") == 0


def _lit_label_ink(rendered):
    (cx, cy, _cw, ch), _path = rendered.targets.click[0]
    lower = rendered.targets.wrong_action[1] if rendered.targets.wrong_action else cy + ch
    return (_rgb(rendered.bgra)[cy:lower, PAD + FILTER_BTN + NAV_MAP_GAP:cx - NAV_MAP_GAP] > 200).all(axis=2)


def _white_halves(rendered) -> tuple[int, int]:
    bar = _lit_label_ink(rendered)
    half = bar.shape[0] // 2
    return int(bar[:half].sum()), int(bar[half:].sum())


def test_an_act_that_is_on_in_the_filter_lights_even_on_a_row_the_filter_leaves_out(thumb):
    rendered = HudRenderer("portrait").render(_model(
        corner=HudCell(path="c.mp4", thumb=thumb), current_action="gamma", filter_query="gamma, theta"))

    assert _lit_label_ink(rendered).any()


def test_a_two_act_label_and_its_strike_stay_inside_the_corner_row_since_they_are_centered_together(thumb):
    rendered = HudRenderer("portrait").render(_model(
        corner=HudCell(path="c.mp4", thumb=thumb), current_action="side, gamma"))
    (_cx, cy, _cw, ch), _path = rendered.targets.click[0]
    _x, strike_y, _w, strike_h = rendered.targets.wrong_action

    assert strike_y + strike_h <= cy + ch


def test_the_strike_is_smaller_than_a_control_and_sits_in_the_gutter_under_the_acts_name_since_it_is_about_that_name_and_not_the_funestra(thumb):
    rendered = HudRenderer("portrait").render(_model(corner=HudCell(path="c.mp4", thumb=thumb), current_action="gamma"))
    (cx, cy, _cw, ch), _path = rendered.targets.click[0]
    x, y, w, h = rendered.targets.wrong_action

    assert w < CTRL_BTN
    assert x + w <= cx - NAV_MAP_GAP
    assert cy <= y
    assert y + h <= cy + ch


def test_the_strike_is_red_and_never_lit_since_it_takes_an_act_away_and_a_strike_is_done_not_a_state(thumb):
    rendered = HudRenderer("portrait").render(_model(
        locked=True, corner=HudCell(path="c.mp4", thumb=thumb), current_action="gamma", filter_query="gamma"))
    x, y, w, h = rendered.targets.wrong_action
    pixels = _rgb(rendered.bgra)[y:y + h, x:x + w].astype(int)
    shades, counts = np.unique(pixels.reshape(-1, 3), axis=0, return_counts=True)

    assert (pixels == np.array(RED)).all(axis=-1).any()
    assert tuple(shades[counts.argmax()]) == BG_BUTTON


def test_a_window_opened_partway_along_the_seeds_heads_its_columns_with_their_real_numbers(thumb):
    def first_header(playing) -> np.ndarray:
        rendered = HudRenderer("portrait").render(_loop_model(thumb, playing, loop=""))
        cx, cy, cw, _ch = rendered.targets.click[0][0]
        top = cy - ELLIPSIS_ROOM - COL_LABEL_GAP - COL_LABEL_H
        return _rgb(rendered.bgra)[top:top + COL_LABEL_H, cx:cx + cw]

    assert not np.array_equal(first_header(("seed", 0)), first_header(("seed", 9)))


def test_the_hover_preview_of_a_loop_is_dashed_so_it_reads_as_provisional_beside_a_running_loops_solid_border(thumb):
    def top_border(loop: str, hover_loop: str) -> np.ndarray:
        rendered = HudRenderer("portrait").render(
            _loop_model(thumb, ("corner", 0), loop=loop), drawn_with=DrawnWith(hover_loop=hover_loop))
        corner_rect = rendered.targets.click[0][0]
        seed_rects = [rect for rect, _p in rendered.targets.click[1:]]
        x, y, w, _h = looped_group_rect(NavMapRects(corner_rect, seed_rects, []), "seed", reserve=ELLIPSIS_ROOM)
        return (_rgb(rendered.bgra)[y, x:x + w] == np.array(WHITE)).all(axis=-1)

    running = top_border("seed", "")
    previewed = top_border("", "seed")

    assert running.all()
    assert previewed.any()
    assert not previewed.all()


def test_the_star_is_as_tall_as_the_name_line_beside_it_since_a_smaller_mark_reads_as_a_speck_and_not_a_state(thumb):
    rendered = HudRenderer("portrait").render(
        HudModel(funestra="landscape", title="Unlocked", active=True, is_favorite=True),
        drawn_with=DrawnWith(video="example - scene one"))
    _x, _y, w, h = rendered.targets.favorite
    name_line_h = sum(load_font(SIZE_TINY).getmetrics())

    assert (w, h) == (name_line_h, name_line_h)


def test_only_the_act_the_filter_matched_is_lit_on_a_two_act_row(thumb):
    renderer = HudRenderer("portrait")

    def halves(filter_query: str) -> tuple[int, int]:
        return _white_halves(renderer.render(_model(
            corner=HudCell(path="c.mp4", thumb=thumb),
            current_action="gamma, theta", filter_query=filter_query,
        )))

    gamma_upper, gamma_lower = halves("gamma")
    theta_upper, theta_lower = halves("theta")

    assert gamma_upper > 0
    assert gamma_lower == 0
    assert theta_lower > 0
    assert theta_upper == 0
    assert halves("alpha") == (0, 0)


def test_a_filter_set_from_a_two_act_clip_lights_both_of_its_acts(thumb):
    rendered = HudRenderer("portrait").render(_model(
        corner=HudCell(path="c.mp4", thumb=thumb),
        current_action="gamma, theta motion", filter_query="gamma, theta motion",
    ))

    upper, lower = _white_halves(rendered)

    assert upper > 0
    assert lower > 0


def test_the_filter_button_carries_a_funnel_and_not_an_empty_square_drawn_since_no_installed_face_has_a_funnel_so_only_some_mark_inside_the_border_is_asked(thumb):
    rendered = HudRenderer("portrait").render(
        _model(corner=HudCell(path="c.mp4", thumb=thumb), current_action="alpha"))

    x, y, w, h = {name: rect for rect, name in rendered.targets.filter}["alpha"]
    inside = _rgb(rendered.bgra)[y + 3:y + h - 3, x + 3:x + w - 3]
    assert (inside > 80).all(axis=2).sum() > 0


def test_a_long_action_name_is_never_drawn_over_its_filter_button(thumb):
    renderer = HudRenderer("portrait")

    def button_pixels(action: str) -> np.ndarray:
        rendered = renderer.render(
            _model(corner=HudCell(path="c.mp4", thumb=thumb), current_action=action))
        x, y, w, h = {name: rect for rect, name in rendered.targets.filter}[action]
        return _rgb(rendered.bgra)[y:y + h, x:x + w]

    assert np.array_equal(button_pixels("motion"), button_pixels("iota"))


def test_the_nav_map_stands_in_the_same_place_whatever_its_acts_are_called(thumb):
    renderer = HudRenderer("portrait")

    def rendered(act: str):
        return renderer.render(_model(
            corner=HudCell(path="c.mp4", thumb=thumb), current_action=act,
            actions=(HudCell(path="a1.mp4", thumb=thumb, label=act),)))

    short, long = rendered("iota"), rendered("wmw longestword")

    assert short.bgra.shape == long.bgra.shape
    assert short.targets.click == long.targets.click


def test_a_missing_thumbnail_still_draws_the_nav_map():
    rendered = HudRenderer("portrait").render(_model(corner=HudCell(path="c.mp4")))

    assert rendered.targets.click == [(rendered.targets.click[0][0], "c.mp4")]
    _x, _y, w, h = rendered.targets.click[0][0]
    assert (w, h) == (place_width("portrait"), MAP_THUMB_LONG_SIDE)


def test_a_thumbnail_that_would_not_open_is_not_tried_again_at_every_draw(tmp_path, monkeypatch):
    opened = []
    real = satellite_hud_paint.Image.open
    monkeypatch.setattr(satellite_hud_paint.Image, "open",
                        lambda path, *a, **kw: opened.append(path) or real(path, *a, **kw))
    gone = [str(tmp_path / f"gone {n}.png") for n in range(3)]
    model = _model(corner=HudCell(path="c.mp4", thumb=gone[0]),
                   seeds=(HudCell(path="s1.mp4", thumb=gone[1]),),
                   actions=(HudCell(path="a1.mp4", thumb=gone[2], label="alpha"),))
    renderer = HudRenderer("portrait")

    for _ in range(10):
        renderer.render(model)

    assert sorted(opened) == sorted(gone)


def test_hovering_a_button_draws_its_tooltip(thumb):
    renderer = HudRenderer("portrait")
    model = _model(corner=HudCell(path="c.mp4", thumb=thumb))

    plain = renderer.render(model)
    tipped = renderer.render(model, drawn_with=DrawnWith(hover_loop="seed", hover_tip="Loop this seed row", hover_pos=(40, 40)))

    assert not np.array_equal(plain.bgra, tipped.bgra)


def test_a_hud_with_no_clip_yet_still_names_the_button_under_the_pointer():
    renderer = HudRenderer("landscape")
    model = _model(funestra="landscape", title="Unlocked")
    x, y, _w, _h = _rects(renderer.render(model))["lock"]

    short_tip = renderer.render(model, drawn_with=DrawnWith(hover_tip="Lock", hover_pos=(x + 2, y + 2)))
    long_tip = renderer.render(model, drawn_with=DrawnWith(hover_tip="Lock this clip", hover_pos=(x + 2, y + 2)))

    assert not np.array_equal(short_tip.bgra, long_tip.bgra)


def test_a_tooltip_longer_than_the_hud_is_wide_stays_on_the_hud(thumb):
    renderer = HudRenderer("portrait")
    model = _model(corner=HudCell(path="c.mp4", thumb=thumb))
    plain = _rgb(renderer.render(model).bgra)

    def tooltip_bounds(text: str) -> tuple[int, int, int]:
        tipped = _rgb(renderer.render(model, drawn_with=DrawnWith(hover_tip=text, hover_pos=(33, 44))).bgra)
        rows, cols = np.nonzero((tipped != plain).any(axis=2))
        assert len(rows), f"hovering with {text!r} drew nothing"
        return rows.min(), rows.max(), cols.max()

    upper, lower, right = tooltip_bounds(
        "Unfavorite it — or send to Trash when it is not a favorite, and it is asked"
        " about again the next time it comes round")
    short_upper, short_lower, _ = tooltip_bounds("Bin")

    assert right < plain.shape[1] - 1
    assert lower - upper > short_lower - short_upper


def test_the_reset_button_is_never_lit_since_only_a_state_lights_and_a_reset_is_a_moment():
    def rendered_with(**state):
        return HudRenderer("landscape").render(_model(
            funestra="landscape", title="Locked", rows=funestra_rows("landscape", **state)))

    resting = rendered_with()
    lit = rendered_with(locked=True, favorites=True)
    rects = _rects(lit)

    assert _lit_ink(rects["lock"], lit)
    assert _lit_ink(rects["reset"], lit) == 0
    assert _lit_ink(rects["reset"], resting) == 0


def test_column_labels_are_clipped_to_their_column(thumb):
    renderer = HudRenderer("portrait")
    rendered = renderer.render(
        _model(corner=HudCell(path="c.mp4", thumb=thumb),
               seeds=(HudCell(path="s1.mp4", thumb=thumb),))
    )

    (cx, _cy, cw, _ch), _path = rendered.targets.click[0]
    (sx, _sy, _sw, _sh), _seed = rendered.targets.click[1]
    strip_y = _nav_map_top(rendered)
    header = _rgb(rendered.bgra)[strip_y:strip_y + COL_LABEL_H, cx + cw:sx]
    assert (header > 60).sum() == 0


def test_the_mode_pair_renders_and_is_pressable(thumb):
    rendered = HudRenderer("portrait").render(
        _model(corner=HudCell(path="c.mp4", thumb=thumb),
               rows=funestra_rows("portrait", mode="kino"))
    )

    assert _names(rendered)[:2] == ["satellites_kino_activate", "origenerator_activate"]
    clicks = HudClicks("portrait")
    rect = _rects(rendered)["origenerator_activate"]
    assert clicks.press(rendered.targets, rect[0] + 2, rect[1] + 2,
                        now=0.0) == "origenerator_activate"


def test_the_mode_row_leads_and_minimize_rides_it_since_minimize_acts_on_the_side_s_window_and_not_on_the_video(thumb):
    rendered = HudRenderer("portrait").render(
        _model(corner=HudCell(path="c.mp4", thumb=thumb),
               rows=funestra_rows("portrait", mode="kino"))
    )

    by_name = _rects(rendered)
    mode_y = by_name["satellites_kino_activate"][1]
    assert by_name["minimize"][1] == mode_y
    assert by_name["minimize"][0] > by_name["origenerator_activate"][0]
    for name in ("prev", "next", "lock", "trash", "favorites"):
        assert by_name[name][1] == mode_y + CONTROL_ROW_H
    clicks = HudClicks("portrait")
    rect = by_name["minimize"]
    assert clicks.press(rendered.targets, rect[0] + 2, rect[1] + 2,
                        now=0.0) == "portrait_minimize"


def test_a_mode_label_stays_white_on_its_blue(thumb):
    renderer = HudRenderer("portrait")
    rendered = renderer.render(_model(
        corner=HudCell(path="c.mp4", thumb=thumb),
        rows=funestra_rows("portrait", mode="origenerator"),
    ))
    rect = _rects(rendered)["origenerator_activate"]
    x, y, w, h = rect
    rgb = _rgb(rendered.bgra)[y:y + h, x:x + w].astype(int)

    assert (abs(rgb - np.array(BLUE)).max(axis=2) <= 2).any()
    assert (abs(rgb - np.array(WHITE)).max(axis=2) <= 2).any()


def test_the_unlit_mode_keeps_its_ordinary_ink(thumb):

    renderer = HudRenderer("portrait")
    rendered = renderer.render(_model(
        corner=HudCell(path="c.mp4", thumb=thumb),
        rows=funestra_rows("portrait", mode="origenerator"),
    ))
    rect = _rects(rendered)["satellites_kino_activate"]
    x, y, w, h = rect
    rgb = _rgb(rendered.bgra)[y:y + h, x:x + w].astype(int)

    assert (abs(rgb - np.array(TEXT_PRIMARY)).max(axis=2) <= 2).any()


def _blue_ink(rect, rendered) -> int:
    x, y, w, h = rect
    rgb = _rgb(rendered.bgra)[y:y + h, x:x + w].astype(int)
    blue = (rgb[:, :, 2] > 140) & (rgb[:, :, 2] > rgb[:, :, 0] + 40) & (
        rgb[:, :, 2] > rgb[:, :, 1] + 30)
    return int(blue.sum())


def _order_row(*, newest: bool | None = None, **overrides):
    return HudRenderer("landscape").render(_model(
        funestra="landscape", title="Unlocked",
        rows=funestra_rows("landscape", newest=newest), **overrides))


def test_exactly_one_of_the_browse_order_pair_is_lit_and_it_lights_blue_as_a_mode_does_since_one_order_is_always_in_force():
    shuffled, newest = _order_row(newest=False), _order_row(newest=True)
    rects = _rects(newest)

    assert _blue_ink(rects["shuffle"], shuffled) > _blue_ink(rects["shuffle"], newest)
    assert _blue_ink(rects["latest"], newest) > _blue_ink(rects["latest"], shuffled)
    assert _lit_ink(rects["shuffle"], shuffled) == 0
    assert _lit_ink(rects["latest"], newest) == 0


def test_the_hud_is_wide_enough_for_the_band_it_grew():
    rendered = _order_row(newest=False)
    width = rendered.bgra.shape[1]
    last = max(x + w for (x, _y, w, _h), _button in rendered.targets.buttons)

    assert last + PAD <= width


def test_a_funestra_that_says_its_rate_carries_a_playback_speed_row():
    def names(**overrides):
        return [name for name in _names(_order_row(**overrides)) if name]

    assert "speed_down" not in names()
    assert names(playback_speed=1.0)[-2:] == ["speed_down", "speed_up"]


def test_the_speed_row_is_a_band_of_its_own_between_the_controls_and_the_nav_map(thumb):
    corner = HudCell(path="c.mp4", thumb=thumb)
    without = HudRenderer("portrait").render(_model(corner=corner))
    with_row = HudRenderer("portrait").render(_model(corner=corner, playback_speed=1.0))
    rows = {short_name(button): rect[1] for rect, button in with_row.targets.buttons}

    assert with_row.bgra.shape[0] == without.bgra.shape[0] + CONTROL_ROW_H
    assert rows["speed_down"] == rows["prev"] + CONTROL_ROW_H
    assert with_row.targets.click[0][0][1] == without.targets.click[0][0][1] + CONTROL_ROW_H


def test_the_speed_row_draws_its_buttons_and_reads_out_the_rate():
    normal, faster = _order_row(playback_speed=1.0), _order_row(playback_speed=1.5)
    buttons = {short_name(button): rect for rect, button in normal.targets.buttons}
    _x, row_y, _w, row_h = buttons["speed_down"]

    assert not np.array_equal(normal.bgra[row_y:row_y + row_h], faster.bgra[row_y:row_y + row_h])
    for name in ("speed_down", "speed_up"):
        x, y, w, h = buttons[name]
        assert (_rgb(normal.bgra)[y:y + h, x:x + w].min(axis=2) > 200).any(), name


def _rates_read(rendered) -> list[str]:
    return [button.icon for _rect, button in rendered.targets.buttons
            if button.host_value == PLAYBACK_SPEED]


def test_the_speeds_cell_reads_the_funestras_rate():
    assert _rates_read(_order_row(playback_speed=1.5)) == ["1.5×"]


def test_the_speed_rows_name_sits_the_ordinary_gap_from_its_minus():
    rects = {short_name(button) or button.icon: rect
             for rect, button in _order_row(playback_speed=1.0).targets.buttons}
    name_x, _y, name_w, _h = rects[PLAYBACK_SPEED_LABEL]

    assert rects["speed_down"][0] == name_x + name_w + BUTTON_GAP


def _ink_span(rendered, rect) -> tuple[int, int]:
    x, y, w, h = rect
    rgb = _rgb(rendered.bgra).astype(int)
    ground = rgb[y, x - 1]
    inked = np.nonzero((np.abs(rgb[y:y + h, x:x + w] - ground).sum(axis=2) > 60).any(axis=0))[0]
    return x + int(inked.min()), x + int(inked.max())


def test_the_word_that_leads_a_row_sits_as_close_to_its_minus_as_a_word_further_along_does():
    row = (Button("", "Clip seconds", "", width=FIT_THE_WORD),
           Button("portrait_clip_seconds_down", "−", "Move on sooner"),
           Button("portrait_clip_seconds_up", "+", "Leave each clip longer"),
           *playback_speed_buttons("portrait"))
    rendered = HudRenderer("portrait").render(_model(rows=(row,), playback_speed=1.0))
    placed = {button.command or button.icon: rect for rect, button in rendered.targets.buttons}

    def clear_space(word: str, minus: str) -> int:
        return _ink_span(rendered, placed[minus])[0] - _ink_span(rendered, placed[word])[1]

    leading = clear_space("Clip seconds", "portrait_clip_seconds_down")
    further_along = clear_space(PLAYBACK_SPEED_LABEL, "portrait_speed_down")
    assert abs(leading - further_along) <= 1, (leading, further_along)


def test_a_row_that_places_the_speed_keeps_it_on_its_own_line_and_no_row_is_added_under_it(thumb):
    corner = HudCell(path="c.mp4", thumb=thumb)
    shared = (Button("portrait_clip_seconds_up", "+", "longer tip"),
              *playback_speed_buttons("portrait"))
    rows = (*funestra_rows("portrait"), shared)
    without = HudRenderer("portrait").render(_model(corner=corner, rows=rows))
    with_rate = HudRenderer("portrait").render(_model(corner=corner, rows=rows, playback_speed=2.0))
    tops = {short_name(button): rect[1] for rect, button in with_rate.targets.buttons}

    assert with_rate.bgra.shape[0] == without.bgra.shape[0]
    assert tops["speed_down"] == tops["speed_up"] == tops["clip_seconds_up"]
    assert _rates_read(with_rate) == ["2×"]


def _yellow_ink(rect, rendered) -> int:
    x, y, w, h = rect
    rgb = _rgb(rendered.bgra)[y:y + h, x:x + w].astype(int)
    yellow = (rgb[:, :, 0] > 200) & (rgb[:, :, 1] > 150) & (rgb[:, :, 2] < 160) & (rgb[:, :, 1] < rgb[:, :, 0])
    return int(yellow.sum())


def test_the_enhanced_switch_wears_yellow_and_fills_with_it_when_on():
    def rendered_with(on: bool):
        return HudRenderer("landscape").render(_model(
            funestra="landscape", title="Unlocked",
            rows=funestra_rows("landscape", enhanced=on)))

    off, on = rendered_with(False), rendered_with(True)
    rect = _rects(on)["enhanced"]

    assert _yellow_ink(rect, off) > 0
    assert _yellow_ink(rect, on) > _yellow_ink(rect, off)
    assert _lit_ink(rect, on) == 0


def test_the_enhanced_switch_keeps_its_place_under_a_mode_row(thumb):
    rendered = HudRenderer("portrait").render(
        _model(corner=HudCell(path="c.mp4", thumb=thumb),
               rows=funestra_rows("portrait", mode="origenerator", enhanced=False)))
    by_name = _rects(rendered)
    width = rendered.bgra.shape[1]

    assert by_name["enhanced"][1] == by_name["favorites"][1] == by_name["reset"][1]
    assert by_name["favorites"][0] < by_name["enhanced"][0] < by_name["reset"][0]
    assert by_name["reset"][0] + by_name["reset"][2] + PAD <= width


def test_a_hud_draws_none_of_the_osr2_part_whatever_its_source_hands_it():
    plain = HudRenderer("portrait").render(_model(title="Unlocked"))
    handed = HudRenderer("portrait").render(_model(
        title="Unlocked", osr2=Osr2State.ROBOT_HAND, max_intensity=35,
        osr2_controls=(Button("robot_hand_park", "P", "Parked"),),
        osr2_rows=((Button("osr2_aim", "A", "Aim"),),),
        drive=DriveHud(driven=DRIVEN_BY_ROBOT_HAND)))

    assert np.array_equal(handed.bgra, plain.bgra)
    assert handed.targets.tracks == []


class _Block:
    MARK = (3, 250, 7)

    def __init__(self, size: tuple[int, int] = (120, 30)) -> None:
        self._size = size
        self.button = Button("cancel|j1", "Cancel", "Cancel this run")
        self.painted_at: tuple[int, int, int] | None = None
        self.pointer: tuple[int, int] | None = None

    def size(self) -> tuple[int, int]:
        return self._size

    def paint(self, image, x, y, width, pointer):
        self.painted_at, self.pointer = (x, y, width), pointer
        ImageDraw.Draw(image).rectangle(
            [x, y, x + self._size[0] - 1, y + self._size[1] - 1], fill=(*self.MARK, 255))
        return [((x, y, 40, 18), self.button)]


class TestTheBlockASourcePaintsAtTheFootSoAHostWithWorkToReportShowsOneHudNotTwo:
    @staticmethod
    def _rendered(block=None, **extra):
        return HudRenderer("portrait").render(
            _model(title="Unlocked", foot=block, **extra))

    def test_a_source_with_no_block_of_its_own_grows_none(self):
        block = _Block()
        assert (self._rendered(block).bgra.shape[0]
                > self._rendered().bgra.shape[0])

    def test_it_is_painted_under_the_nav_map(self, thumb):
        block = _Block()
        rendered = self._rendered(
            block, corner=HudCell(path="c.mp4", thumb=thumb),
            seeds=(HudCell(path="s.mp4", thumb=thumb),), seed_count=2)
        painted = np.argwhere((_rgb(rendered.bgra) == np.array(_Block.MARK)).all(axis=-1))

        assert painted.size
        assert painted[:, 0].min() > rendered.targets.click[0][0][1]

    def test_the_nav_map_is_set_off_from_it_by_a_line(self, thumb):
        block = _Block()
        rendered = self._rendered(
            block, corner=HudCell(path="c.mp4", thumb=thumb),
            seeds=(HudCell(path="s.mp4", thumb=thumb),), seed_count=2)
        painted = np.argwhere((_rgb(rendered.bgra) == np.array(_Block.MARK)).all(axis=-1))

        nav_map_end = max(y + h for (_x, y, _w, h), _path in rendered.targets.click)

        assert _lines_between(rendered, nav_map_end, painted[:, 0].min()) == 1

    def test_the_hud_widens_to_hold_it(self):
        wide = _Block(size=(600, 30))
        assert self._rendered(wide).bgra.shape[1] >= 600 + 2 * PAD

    def test_it_is_painted_across_the_huds_own_width(self):
        block = _Block()
        width = self._rendered(block).bgra.shape[1]

        assert block.painted_at == (PAD, block.painted_at[1], width - 2 * PAD)

    def test_its_controls_are_pressed_and_named_like_the_huds_own(self):
        block = _Block()
        rendered = self._rendered(block)
        x, y, w, h = next(rect for rect, button in rendered.targets.buttons
                          if button is block.button)

        posted = HudClicks("portrait").press(rendered.targets, x + w // 2, y + h // 2,
                                             now=0.0)

        assert posted == "cancel|j1"
        assert button_tooltip(rendered.targets, x + w // 2, y + h // 2) == block.button.tooltip

    def test_a_hovered_control_of_its_own_is_told_where_the_pointer_is(self):
        block = _Block()
        self._rendered(block)
        assert block.pointer is None

        HudRenderer("portrait").render(_model(title="Unlocked", foot=block), drawn_with=DrawnWith(hover_tip="Cancel this run", hover_pos=(40, 300)))
        assert block.pointer == (40, 300)

    def test_a_hud_with_no_nav_map_at_all_still_paints_it(self):
        block = _Block()
        rendered = self._rendered(block, corner=None)

        assert block.painted_at is not None
        assert block.button in [button for _rect, button in rendered.targets.buttons]


class TestABlockASourceInAnotherProgramPainted:
    @staticmethod
    def _painted(tmp_path, color=_Block.MARK, size=(120, 30)):
        path = tmp_path / "portrait_foot.png"
        Image.new("RGBA", size, (*color, 255)).save(path)
        return path

    def test_the_file_is_painted_where_the_block_goes(self, tmp_path):
        foot = PaintedFoot(file=str(self._painted(tmp_path)), width=120, height=30)

        rendered = HudRenderer("portrait").render(_model(title="Unlocked", foot=foot))
        painted = np.argwhere((_rgb(rendered.bgra) == np.array(_Block.MARK)).all(axis=-1))

        assert len(painted) == 120 * 30
        x, y, _w, _h = rendered.targets.foot
        assert (painted[:, 1].min(), painted[:, 0].min()) == (x, y)

    def test_its_controls_are_named_where_the_source_painted_them(self, tmp_path):
        cancel = Button("cancel|j1", "Cancel", "Cancel this run")
        foot = PaintedFoot(file=str(self._painted(tmp_path)), width=120, height=30,
                           targets=(((4, 6, 40, 18), cancel),))

        rendered = HudRenderer("portrait").render(_model(title="Unlocked", foot=foot))
        x, y, _w, _h = rendered.targets.foot

        assert button_tooltip(rendered.targets, x + 10, y + 10) == "Cancel this run"

    def test_a_file_that_cannot_be_read_leaves_its_room_empty(self, tmp_path):
        foot = PaintedFoot(file=str(tmp_path / "gone.png"), width=120, height=30)

        rendered = HudRenderer("portrait").render(_model(title="Unlocked", foot=foot))

        assert rendered.targets.foot is not None


class TestTheRowTheHudCarriesForItsClip:
    @staticmethod
    def _rendered(row=None, **extra):
        return HudRenderer("portrait").render(
            _model(title="Unlocked", **extra), scrubber_row=row)

    def test_a_funestra_that_hands_over_no_row_grows_none(self):
        row = RowHud(position_ms=1_000, duration_ms=60_000, volume=VolumeHud(volume=40))
        assert (self._rendered(row).bgra.shape[0]
                > self._rendered().bgra.shape[0])

    def test_it_sits_over_the_device_with_the_nav_map_hanging_under_both(self, thumb):
        row = RowHud(position_ms=1_000, duration_ms=60_000, volume=VolumeHud(volume=40))
        rendered = self._rendered(
            row, corner=HudCell(path="c.mp4", thumb=thumb),
            seeds=(HudCell(path="s.mp4", thumb=thumb),), seed_count=2,
            osr2=Osr2State.ROBOT_HAND, drive=DriveHud(driven=DRIVEN_BY_ROBOT_HAND))
        placed = rendered.targets.row.rect

        assert placed is not None
        assert all(bar.rect[1] >= placed[1] + placed[3] for bar in rendered.targets.tracks)
        assert all(bar.rect[1] + bar.rect[3] < _nav_map_top(rendered)
                   for bar in rendered.targets.tracks)

    def test_a_press_on_it_is_placed_in_the_rows_own_coordinates(self):
        row = RowHud(position_ms=0, duration_ms=60_000, volume=VolumeHud(volume=40))
        rendered = self._rendered(row)
        row = rendered.targets.row
        _x, _y, width, height = row.rect

        assert row_part(width // 2, height - 2, row) == SCRUBBER


def _bars(rendered) -> dict[int, tuple[int, int]]:
    bars: dict[int, tuple[int, int]] = {}
    for (x, y, w, _h), _button in _declared(rendered):
        left, right = bars.get(y, (x, x + w))
        bars[y] = (min(left, x), max(right, x + w))
    return bars


def test_a_band_starts_at_the_left_pad_in_a_left_hand_corner(thumb):
    rendered = HudRenderer("portrait").render(
        _model(corner=HudCell(path="c.mp4", thumb=thumb)))

    assert {left for left, _right in _bars(rendered).values()} == {PAD}


def test_a_band_ends_at_the_right_pad_in_a_right_hand_corner(thumb):
    rendered = HudRenderer("portrait").render(
        _model(hud_corner=HudCorner.UPPER_RIGHT, corner=HudCell(path="c.mp4", thumb=thumb)))
    width = rendered.bgra.shape[1]

    assert {right for _left, right in _bars(rendered).values()} == {width - PAD}


def test_the_status_block_moves_to_the_corner_the_hud_sits_in(thumb):
    def rendered(corner):
        return HudRenderer("portrait").render(
            _model(hud_corner=corner, active=True, is_favorite=True, title="Locked",
                   corner=HudCell(path="c.mp4", thumb=thumb)), drawn_with=DrawnWith(video="one.mp4"))

    left = rendered(HudCorner.UPPER_LEFT)
    right = rendered(HudCorner.UPPER_RIGHT)

    assert left.targets.favorite is not None
    assert right.targets.favorite is not None
    assert left.targets.favorite[0] < PAD + MINUS_ROOM + ACTIVE_DOT
    assert right.targets.favorite[0] > left.bgra.shape[1] // 2


def _nav_map_corner_x(rendered) -> int:
    return rendered.targets.click[0][0][0]


def test_the_nav_map_moves_to_the_corner_the_hud_sits_in(thumb):
    def rendered(corner):
        return HudRenderer("portrait").render(
            _model(hud_corner=corner, corner=HudCell(path="c.mp4", thumb=thumb),
                   seeds=(HudCell(path="s.mp4", thumb=thumb),), seed_count=2), drawn_with=DrawnWith(video="a name far longer than the map is wide, by a good margin.mp4"))

    left, right = rendered(HudCorner.UPPER_LEFT), rendered(HudCorner.UPPER_RIGHT)
    width = right.bgra.shape[1]

    assert _nav_map_corner_x(left) == PAD + ROW_LABEL_GUTTER + ELLIPSIS_ROOM
    assert _nav_map_corner_x(right) == (width - PAD - NAV_MAP_RIGHT_RESERVE - ELLIPSIS_ROOM
                                   - nav_map_row_width("portrait"))


def test_the_speed_row_moves_to_the_corner_the_hud_sits_in(thumb):
    def rendered(corner):
        return HudRenderer("portrait").render(
            _model(hud_corner=corner, playback_speed=1.0,
                   corner=HudCell(path="c.mp4", thumb=thumb)), drawn_with=DrawnWith(video="a name far longer than the map is wide, by a good margin.mp4"))

    right = rendered(HudCorner.UPPER_RIGHT)
    width = right.bgra.shape[1]
    speed_y = min(y for (_x, y, _w, _h), button in right.targets.buttons
                  if button.command.endswith("_speed_up"))
    speeds = [(x, w) for (x, y, w, _h), _b in right.targets.buttons if y == speed_y]

    assert max(x + w for x, w in speeds) == width - PAD
    left = rendered(HudCorner.UPPER_LEFT)
    assert min(rect[0] for rect, _b in left.targets.buttons) == PAD


def _button_rect(rendered, command: str) -> Rect:
    rects = [rect for rect, button in rendered.targets.buttons if button.command == command]
    assert len(rects) == 1, f"{command} drew {len(rects)} buttons"
    return rects[0]


def _drawn_columns(rendered, rows: range, *, leaving_out: Rect) -> list[int]:
    rgba = rendered.bgra[:, :, [2, 1, 0, 3]].astype(int)
    width = rgba.shape[1]
    fill = rgba[rows.start + len(rows) // 2, 2]
    lx, ly, lw, lh = leaving_out
    lines = set(_dividers(rendered))
    return sorted({x for y in rows if y not in lines for x in range(2, width - 2)
                   if not (lx <= x < lx + lw and ly <= y < ly + lh)
                   and abs(rgba[y, x] - fill).sum() > 12})


@pytest.mark.parametrize("corner", [HudCorner.UPPER_LEFT, HudCorner.UPPER_RIGHT])
def test_the_title_moves_over_for_the_minus_in_the_huds_corner(thumb, corner):
    rendered = HudRenderer("portrait").render(
        _model(hud_corner=corner, corner=HudCell(path="c.mp4", thumb=thumb)), drawn_with=DrawnWith(video="one.mp4"))
    minus = _button_rect(rendered, "portrait_hud_minimize")
    first_band = min(rect[1] for rect, _button in _declared(rendered))

    drawn = _drawn_columns(rendered, range(PAD, first_band), leaving_out=minus)

    x, _y, w, _h = minus
    assert drawn, "the title drew nothing"
    assert ((max(drawn) < x - BUTTON_GAP) if corner.right
            else (min(drawn) >= x + w + BUTTON_GAP))


@pytest.mark.parametrize("corner", [HudCorner.LOWER_LEFT, HudCorner.LOWER_RIGHT])
@pytest.mark.parametrize("cells", [0, 1, NAV_MAP_CELLS])
def test_in_a_lower_corner_the_minus_sits_in_room_the_nav_map_leaves_free(thumb, corner, cells):
    model = _model(
        hud_corner=corner, current_action="alpha",
        corner=HudCell(path="c.mp4", thumb=thumb) if cells else None,
        seeds=tuple(HudCell(path=f"s{i}.mp4", thumb=thumb) for i in range(cells)),
        actions=tuple(HudCell(path=f"a{i}.mp4", thumb=thumb, label=label)
                      for i, label in zip(range(cells), ("alpha", "beta", "gamma"), strict=False)))
    with_it = HudRenderer("portrait").render(model, drawn_with=DrawnWith(video="one.mp4"))
    without_it = HudRenderer("portrait").render(model, drawn_with=DrawnWith(video="one.mp4", minus_on_the_hud=False))
    x, y, w, h = _button_rect(with_it, "portrait_hud_minimize")

    rgba = without_it.bgra[:, :, [2, 1, 0, 3]].astype(int)
    fill = rgba[rgba.shape[0] // 2, 2]
    spot = rgba[y:y + h, x:x + w]
    assert (np.abs(spot - fill).sum(axis=2) <= 12).all(), "something is drawn where the minus sits"


def test_the_pointer_on_a_minimized_hud_names_what_the_plus_does(thumb):
    rendered = HudRenderer("portrait").render(
        _model(hud_minimized=True, corner=HudCell(path="c.mp4", thumb=thumb)), drawn_with=DrawnWith(video="one.mp4", hover_tip=RESTORE_TOOLTIP, hover_pos=(CTRL_BTN // 2, CTRL_BTN // 2)))
    height, width = rendered.bgra.shape[:2]
    (rect, button), = rendered.targets.buttons

    assert (width, height) > (CTRL_BTN, CTRL_BTN)
    assert rect == (0, 0, CTRL_BTN, CTRL_BTN)
    assert button.command == "portrait_hud_restore"


def test_a_minimized_hud_is_the_restore_button_and_nothing_else(thumb):
    rendered = HudRenderer("portrait").render(
        _model(hud_minimized=True, corner=HudCell(path="c.mp4", thumb=thumb)), drawn_with=DrawnWith(video="one.mp4"))
    height, width = rendered.bgra.shape[:2]

    assert (width, height) == (CTRL_BTN, CTRL_BTN)
    assert [button.command for _rect, button in rendered.targets.buttons] == [
        "portrait_hud_restore"]
    assert rendered.targets.click == []




def _span(rects) -> tuple[int, int]:
    rects = list(rects)
    return min(y for _x, y, _w, _h in rects), max(y + h for _x, y, _w, h in rects)


class TestEverySectionIsSetOffFromTheNextByALine:
    @staticmethod
    def _status(rendered) -> tuple[int, int]:
        return _span([_button_rect(rendered, "portrait_hud_minimize"),
                      rendered.targets.favorite])

    @staticmethod
    def _controls(rendered) -> tuple[int, int]:
        return _span(rect for rect, button in rendered.targets.buttons
                     if button.command.startswith("portrait_")
                     and button.command != "portrait_hud_minimize")

    @staticmethod
    def _nav_map(rendered) -> tuple[int, int]:
        return _nav_map_top(rendered), max(y + h for (_x, y, _w, h), _path in rendered.targets.click)

    def test_a_hud_carrying_every_section_has_a_line_between_each_and_the_next(self, thumb):
        block = _Block()
        rendered = HudRenderer("portrait").render(
            _model(title="Unlocked", corner=HudCell(path="c.mp4", thumb=thumb),
                   playback_speed=1.0, foot=block),
            scrubber_row=RowHud(duration_ms=60_000), drawn_with=DrawnWith(video="example clip one"))
        painted = np.argwhere((_rgb(rendered.bgra) == np.array(_Block.MARK)).all(axis=-1))
        _x, row_y, _w, row_h = rendered.targets.row.rect
        sections = [self._status(rendered), self._controls(rendered), (row_y, row_y + row_h),
                    self._nav_map(rendered), (painted[:, 0].min(), painted[:, 0].max() + 1)]

        lines = _dividers(rendered)

        assert len(lines) == len(sections) - 1
        for (_top, above_ends), line, (below_starts, _end) in zip(sections[:-1], lines, sections[1:], strict=True):
            assert above_ends <= line < below_starts



def test_a_hud_whose_row_alone_has_moved_is_the_whole_hud_drawn_again_without_its_buttons(
        thumb, monkeypatch):
    model = _model(corner=HudCell(path="c.mp4", thumb=thumb),
                   seeds=(HudCell(path="s1.mp4", thumb=thumb),))
    renderer = HudRenderer("portrait")
    renderer.render(model, scrubber_row=RowHud(position_ms=1_000, duration_ms=10_000), drawn_with=DrawnWith(video="scene one"))
    pressed = []
    draw = satellite_hud_paint.draw_button
    monkeypatch.setattr(satellite_hud_paint, "draw_button",
                        lambda *args, **kwargs: pressed.append(1) or draw(*args, **kwargs))

    moved = renderer.render(model,
                            scrubber_row=RowHud(position_ms=4_000, duration_ms=10_000), drawn_with=DrawnWith(video="scene one"))

    drawn_while_moving = len(pressed)
    whole = HudRenderer("portrait").render(model,
                                           scrubber_row=RowHud(position_ms=4_000, duration_ms=10_000), drawn_with=DrawnWith(video="scene one"))
    assert np.array_equal(moved.bgra, whole.bgra)
    assert (moved.targets, drawn_while_moving) == (whole.targets, 0)


def test_playing_an_action_names_the_action_at_the_head_of_its_window():
    model = HudModel(
        funestra="portrait", locked=False, title="Unlocked",
        corner=HudCell(path="c.mp4", label="corner"),
        actions=(HudCell(path="a.mp4", label="alpha"), HudCell(path="b.mp4", label="beta")),
        playing=("action", 1),
        current_action="beta",
    )

    narrowed, _seeds, _actions = narrowed_to_window(model)

    assert narrowed.current_action == "corner"


def test_a_column_under_a_clip_far_along_the_row_hangs_under_that_clip_with_the_row_around_it():
    row = [HudCell(path=f"clip {n}.mp4") for n in range(31)]
    model = HudModel(
        funestra="main", locked=False, title="Unlocked",
        corner=row[0], seeds=tuple(row[1:]),
        actions=(HudCell(path="full.mp4", label="Full video"),),
        playing=("action", 0), column_under=("seed", 8),
        current_action="Example Collection - Vol. 8",
    )

    narrowed, _seeds, _actions = narrowed_to_window(model)

    shown_row = [narrowed.corner, *narrowed.seeds]
    bucket, index = narrowed.column_under
    assert shown_row[0 if bucket == "corner" else index + 1].path == "clip 9.mp4"
    assert narrowed.playing == ("action", 0)
    assert narrowed.current_action == "Example Collection - Vol. 8"


def test_a_click_on_a_word_turns_that_action_on_or_off_leaving_the_others_as_they_are(thumb):
    rendered = HudRenderer("portrait").render(
        _model(corner=HudCell(path="c.mp4", thumb=thumb),
               actions=(HudCell(path="a1.mp4", thumb=thumb, label="gamma, XYZ 2"),),
               current_action="alpha, XYZ"))
    words = rendered.targets.words
    clicks = HudClicks("portrait")

    def press(name: str, nth: int = 0) -> str:
        x, y, w, h = [rect for rect, word in words if word == name][nth]
        return clicks.press(rendered.targets, x + w // 2, y + h // 2, now=0.0)

    assert [word for _rect, word in words] == ["alpha", "XYZ", "gamma", "XYZ"]
    assert [press("alpha"), press("XYZ", 1), press("gamma"),
            press("alpha"), press("XYZ"), press("gamma")] == [
        "filter_portrait_alpha", "filter_portrait_alpha,_xyz", "filter_portrait_alpha,_xyz,_gamma",
        "filter_portrait_xyz,_gamma", "filter_portrait_gamma", "portrait_no_filter"]


def test_the_pointer_on_one_of_a_rows_words_says_what_its_click_does(thumb):
    rendered = HudRenderer("portrait").render(
        _model(corner=HudCell(path="c.mp4", thumb=thumb), current_action="alpha, XYZ"))
    x, y, w, h = {word: rect for rect, word in rendered.targets.words}["XYZ"]

    assert button_tooltip(rendered.targets, x + w // 2, y + h // 2) == FILTER_TOOLTIP


def test_the_huds_own_minus_sits_eight_pixels_in_from_its_corner():
    rendered = HudRenderer("portrait").render(_model(hud_corner=HudCorner.UPPER_RIGHT))
    x, y, w, _h = _button_rect(rendered, "portrait_hud_minimize")

    assert (rendered.bgra.shape[1] - (x + w), y) == (MARGIN_STANDARD, MARGIN_STANDARD)


def test_a_word_on_a_button_has_two_pixels_either_side():
    word = Button("portrait_word", "Example", "", width=FIT_THE_WORD)
    rendered = HudRenderer("portrait").render(_model(rows=((Button("portrait_prev", "<", ""), word),)))

    assert _button_rect(rendered, "portrait_word")[2] == int(
        load_font(SIZE_TINY).getlength("Example")) + 2 * 2


def test_a_long_video_name_is_cut_with_an_ellipsis_rather_than_widening_the_hud():
    short = HudRenderer("portrait").render(_model(), drawn_with=DrawnWith(video="video one"))
    long = HudRenderer("portrait").render(_model(), drawn_with=DrawnWith(video="video one " * 40))

    assert long.bgra.shape[1] == short.bgra.shape[1]


class TestTheHostsControls:
    @staticmethod
    def _render(renderer=None, *, host_controls=None, **extra):
        renderer = renderer or HudRenderer("main")
        return renderer.render(_model(funestra="main", **extra),
                               drawn_with=DrawnWith(video="scene one"),
                               host_controls=host_controls)

    def test_the_hud_grows_by_the_room_they_take(self):
        without = self._render().bgra.shape[0]

        with_them = self._render(host_controls=a_hud()).bgra.shape[0]

        assert with_them >= without + HostControlsSection.height

    def test_they_land_under_the_row_and_the_buttons(self):
        rendered = HudRenderer("main").render(
            _model(funestra="main"), scrubber_row=RowHud(position_ms=30_000, duration_ms=60_000),
            host_controls=a_hud())
        _x, y, _field_width, field_height = rendered.targets.host_controls.field

        assert field_height == HostControlsSection.height
        assert rendered.targets.row.rect[1] + rendered.targets.row.rect[3] <= y
        assert all(rect[1] + rect[3] <= y for rect, _button in rendered.targets.buttons)

    def test_controls_wider_than_the_hud_widen_it_rather_than_being_cut(self):
        wide = replace(a_hud(), choices=("A name far too long for a console held to its width " * 3,))

        width = self._render(host_controls=wide).bgra.shape[1]

        assert width >= HostControlsSection().least_width(wide) + 2 * PAD

    def test_a_change_in_what_the_host_shows_is_on_the_next_paint(self):
        renderer = HudRenderer("main")

        curved = self._render(renderer, host_controls=a_hud("Curved")).bgra
        round_ = self._render(renderer, host_controls=a_hud("Round")).bgra

        assert not np.array_equal(curved, round_)

    def test_a_minimized_hud_has_none_to_press(self):
        rendered = self._render(host_controls=a_hud(), hud_minimized=True)

        assert rendered.targets.host_controls is None


def test_a_hud_held_to_a_width_is_that_wide_whatever_it_carries():
    renderer = HudRenderer("main")

    widths = {renderer.render(_model(funestra="main", rows=rows),
                              drawn_with=DrawnWith(video="scene one", width=900)).bgra.shape[1]
              for rows in ((), funestra_rows("portrait"))}

    assert widths == {900}


@pytest.mark.parametrize(("funestra", "kind"), [("main", HudKind.MAIN), ("portrait", HudKind.SATELLITE)])
def test_a_hud_is_wide_enough_for_the_widest_title_its_kind_can_show(funestra, kind):
    font = load_font(SIZE_BODY)
    widest = max(title_choices(kind), key=font.getlength)

    def drawn(title: str):
        return HudRenderer(funestra).render(_model(funestra=funestra, kind=kind, title=title,
                                                   facts=HudFacts(funestra=funestra)))

    short, long = drawn("Locked"), drawn(widest)

    assert long.bgra.shape[1] == short.bgra.shape[1]
    assert long.bgra.shape[1] >= TITLE_X + font.getlength(widest) + PAD + MINUS_ROOM


def test_a_favorites_trash_is_drawn_as_a_green_star_under_a_red_slashed_ring():
    rendered = HudRenderer("portrait").render(_model(
        kind=HudKind.SATELLITE, facts=HudFacts(funestra="portrait", favorite=True)))
    x, y, w, h = _button_rect(rendered, "portrait_trash")
    inside = _rgb(rendered.bgra)[y:y + h, x:x + w]

    assert (inside == np.array(GREEN)).all(axis=-1).any()
    assert (inside == np.array(RED)).all(axis=-1).any()


def test_genaus_seconds_show_their_number():
    rendered = HudRenderer("main").render(_model(
        funestra="main", kind=HudKind.MAIN, playback_speed=1.0,
        facts=HudFacts(main_mode=MainMode.GENAU, pace_s=7, flick_one="pip", flick_many="pips")))

    assert "7s" in [button.icon for _rect, button in rendered.targets.buttons]


def test_a_slideshow_of_both_orientations_has_room_for_its_whole_nav_map(thumb):
    rendered = HudRenderer("both").render(_crowded("both", thumb))
    height, width = rendered.bgra.shape[:2]

    loop = {kind: rect for rect, kind in rendered.targets.loop}
    _lx, ly, _lw, lh = loop["action"]
    assert ly + lh == height - PAD
    assert all(x + w <= width - PAD and y + h <= height - PAD
               for (x, y, w, h), _path in rendered.targets.click)


def _moving(frames: int) -> list[RowHud]:
    return [RowHud(position_ms=40.0 * frame, duration_ms=60_000,
                   volume=VolumeHud(volume=40, muted=False)) for frame in range(frames)]


def test_the_time_under_the_pointer_is_lettered_as_the_time_text_beside_the_scrubber(thumb):
    renderer = HudRenderer("portrait")
    model = _model(corner=HudCell(path="c.mp4", thumb=thumb))
    plain = _rgb(renderer.render(model).bgra)
    tipped = _rgb(renderer.render(model, drawn_with=DrawnWith(
        hover_tip="0:05", hover_tip_is_a_time=True, hover_pos=(33, 44))).bgra)
    rows, cols = np.nonzero((tipped != plain).any(axis=2))

    _x, _y, w, h = tooltip_for("0:05", (33, 44), plain.shape[1::-1], font=time_text_font()).rect

    assert (rows.max() - rows.min() + 1, cols.max() - cols.min() + 1) == (h, w)


def _drawn_from_nothing(model: HudModel, row: RowHud, drawn_with: DrawnWith) -> np.ndarray:
    return HudRenderer(model.funestra).render(model, scrubber_row=row, drawn_with=drawn_with).bgra


class TestAHudWhoseScrubberAloneMoves:
    TIP = DrawnWith(video="scene one", hover_tip="A made-up tooltip", hover_pos=(40, 40))
    PLAIN = DrawnWith(video="scene one")

    def test_draws_its_buttons_once_however_many_frames_follow(self, monkeypatch):
        drawn: list[Button] = []
        real = satellite_hud_paint.draw_button
        monkeypatch.setattr(satellite_hud_paint, "draw_button",
                            lambda image, draw, rect, button, look: (
                                drawn.append(button), real(image, draw, rect, button, look)))
        renderer = HudRenderer("portrait")
        renderer.render(_model(), scrubber_row=_moving(1)[0], drawn_with=self.PLAIN)
        once = len(drawn)

        for row in _moving(6):
            renderer.render(_model(), scrubber_row=row, drawn_with=self.PLAIN)

        assert once > 0
        assert len(drawn) == once

    def test_draws_its_buttons_once_under_a_tooltip_too(self, monkeypatch):
        drawn: list[Button] = []
        real = satellite_hud_paint.draw_button
        monkeypatch.setattr(satellite_hud_paint, "draw_button",
                            lambda image, draw, rect, button, look: (
                                drawn.append(button), real(image, draw, rect, button, look)))
        renderer = HudRenderer("portrait")
        renderer.render(_model(), scrubber_row=_moving(1)[0], drawn_with=self.TIP)
        once = len(drawn)

        for row in _moving(6):
            renderer.render(_model(), scrubber_row=row, drawn_with=self.TIP)

        assert len(drawn) == once

    @pytest.mark.parametrize("hover_pos", [(40, 40), (20, 10_000), (10_000, 10_000)])
    def test_shows_under_a_tooltip_what_a_hud_drawn_from_nothing_shows(self, hover_pos):
        tip = replace(self.TIP, hover_pos=hover_pos)
        renderer = HudRenderer("portrait")

        for row in _moving(4):
            kept = renderer.render(_model(), scrubber_row=row, drawn_with=tip).bgra

            assert np.array_equal(kept, _drawn_from_nothing(_model(), row, tip))

    def test_shows_no_trace_of_a_tooltip_once_the_pointer_has_left(self):
        renderer = HudRenderer("portrait")
        rows = _moving(8)
        for row in rows[:4]:
            renderer.render(_model(), scrubber_row=row, drawn_with=self.TIP)

        for row in rows[4:]:
            kept = renderer.render(_model(), scrubber_row=row, drawn_with=self.PLAIN).bgra

            assert np.array_equal(kept, _drawn_from_nothing(_model(), row, self.PLAIN))

    def test_hands_back_a_bitmap_no_later_draw_changes_since_mpv_may_still_be_copying_it(self):
        renderer = HudRenderer("portrait")
        first_row, *later_rows = [RowHud(position_ms=15_000.0 * quarter, duration_ms=60_000,
                                         volume=VolumeHud(volume=40)) for quarter in range(4)]
        first = renderer.render(_model(), scrubber_row=first_row, drawn_with=self.PLAIN).bgra
        as_handed_back = first.copy()

        for row in later_rows:
            renderer.render(_model(), scrubber_row=row, drawn_with=self.PLAIN)

        assert np.array_equal(first, as_handed_back)


def _rects_by_path(rendered) -> dict[str, Rect]:
    return {path: rect for rect, path in rendered.targets.click}


@pytest.mark.parametrize(("funestra", "shape"), _sides_and_shapes())
def test_the_next_item_sits_right_of_the_map_centered_between_its_second_and_third_rows(
        funestra, shape, video_thumb):
    thumb = video_thumb(funestra, shape)
    rendered = HudRenderer(funestra).render(
        replace(_crowded(funestra, thumb), next_up=HudCell(path="next.mp4", thumb=thumb)))

    rects = _rects_by_path(rendered)
    x, y, w, h = rects.pop("next.mp4")
    rows = sorted({top for _left, top, _width, _height in rects.values()})
    assert x >= max(left + width for left, _top, width, _height in rects.values())
    assert abs((y + h / 2) - (rows[1] + place_size(funestra)[1] + rows[2]) / 2) <= 1
    assert w - 2 * satellite_hud_paint.NEXT_UP_PAD == place_width(funestra)


def _next_up_rgb(tmp_path: Path, *, waits: bool) -> np.ndarray:
    red = tmp_path / "red.jpg"
    Image.new("RGB", (40, 60), (220, 40, 40)).save(red)
    cell = HudCell(path="next.mp4", thumb=str(red))
    rendered = HudRenderer("portrait").render(
        _model(corner=HudCell(path="c.mp4", thumb=str(red)), next_up=cell, next_up_waits=waits))
    x, y, w, h = _rects_by_path(rendered)["next.mp4"]
    return _rgb(rendered.bgra)[y + h // 3:y + 2 * h // 3, x + w // 3:x + 2 * w // 3].astype(int)


def test_the_next_item_is_grayed_out_while_it_waits_for_a_loop_or_a_lock_to_end(tmp_path: Path):
    waiting = _next_up_rgb(tmp_path, waits=True)
    coming = _next_up_rgb(tmp_path, waits=False)

    assert (coming[:, :, 0] - coming[:, :, 1]).min() > 40
    assert (abs(waiting[:, :, 0] - waiting[:, :, 1]) <= 2).all()


def test_pressing_the_next_item_plays_it_as_pressing_any_item_on_the_nav_map_does(thumb):
    rendered = HudRenderer("portrait").render(
        _model(corner=HudCell(path="c.mp4", thumb=thumb),
               next_up=HudCell(path="next.mp4", thumb=thumb), next_up_waits=True))
    x, y, w, h = _rects_by_path(rendered)["next.mp4"]

    posted = HudClicks("portrait").press(rendered.targets, x + w // 2, y + h // 2, now=0.0)

    assert posted == "portrait_play_video|next.mp4"


def test_the_words_next_up_are_written_under_the_next_item_in_a_box(thumb, monkeypatch):
    written: list[str] = []
    real_text = ImageDraw.ImageDraw.text

    def spy(self, xy, text, *args, **kwargs):
        written.append(text)
        return real_text(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", spy)
    HudRenderer("portrait").render(
        _model(corner=HudCell(path="c.mp4", thumb=thumb), next_up=HudCell(path="n.mp4", thumb=thumb)))

    assert "Next up" in written


def test_a_hud_whose_nav_map_is_only_its_next_item_grows_by_that_item_alone(thumb):
    bare = _model(funestra="main", rows=funestra_rows("portrait"))
    without = HudRenderer("main").render(bare)
    with_next = HudRenderer("main").render(
        replace(bare, next_up=HudCell(path="next.mp4", thumb=thumb)))

    _x, y, w, h = _rects_by_path(with_next)["next.mp4"]
    grew_by = with_next.bgra.shape[0] - without.bgra.shape[0]
    assert w == place_width("main") + 2 * satellite_hud_paint.NEXT_UP_PAD
    assert h <= grew_by < h + 3 * (COL_LABEL_GAP + COL_LABEL_H)
    assert with_next.bgra.shape[1] == without.bgra.shape[1]
    assert y + h <= with_next.bgra.shape[0] - PAD


def test_the_main_funestras_nav_map_items_are_the_shape_of_its_landscape_videos():
    width, height = place_size("main")
    assert round(width * 9 / 16) == height


def _shadow_ink(tmp_path: Path, other_versions: int) -> list[int]:
    dark = tmp_path / "dark.jpg"
    Image.new("RGB", (place_width("portrait"), MAP_THUMB_LONG_SIDE), (0, 0, 0)).save(dark)
    renderer = HudRenderer("portrait")
    rendered = renderer.render(_model(
        corner=HudCell(path="c.mp4", thumb=str(dark)),
        facts=HudFacts(funestra="portrait", other_versions=other_versions),
        kind=HudKind.SATELLITE))
    x, y, w, h = _rects_by_path(rendered)["c.mp4"]
    rgb = _rgb(rendered.bgra).astype(int).sum(axis=2)
    bare = int(rgb[y + h + 10:y + h + 12, x + w // 2].mean())
    return [int(rgb[y + h + row, x + w // 2]) > bare for row in range(8)]


def test_each_shadow_is_a_three_pixel_gap_then_a_one_pixel_line_one_for_one_other_version_two_for_more(
        tmp_path: Path):
    none, one, two, many = (_shadow_ink(tmp_path, count) for count in (0, 1, 2, 5))

    assert none == [False] * 8
    assert one == [False, False, False, True, False, False, False, False]
    assert two == [False, False, False, True, False, False, False, True]
    assert many == two


def test_two_shadows_fit_in_the_gap_between_thumbnails():
    assert satellite_hud_paint.MOST_SHADOWS * satellite_hud_paint.SHADOW_STEP == THUMBNAIL_GAP


def test_other_versions_light_the_versions_button_as_the_old_flag_did():
    facts = HudFacts(funestra="portrait", other_versions=1)

    assert facts.has_other_versions


def _kinos_map(thumb: str) -> HudModel:
    return _model(
        funestra="main", kind=HudKind.MAIN,
        facts=HudFacts(funestra="main", main_mode=MainMode.KINO),
        corner=HudCell(path="clip one.mp4", thumb=thumb),
        seeds=(HudCell(path="clip two.mp4", thumb=thumb),),
        actions=(HudCell(path="full video.mp4", thumb=thumb),))


def test_kinos_nav_map_writes_no_seed_or_action_words_beside_its_videos(thumb, monkeypatch):
    written: list[str] = []
    real_text = ImageDraw.ImageDraw.text

    def spy(self, xy, text, *args, **kwargs):
        written.append(text)
        return real_text(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", spy)
    HudRenderer("main").render(_kinos_map(thumb))

    assert not [text for text in written if text.startswith("Seed") or text == "(unknown)"]


def test_kinos_nav_map_offers_no_more_seeds(thumb):
    assert HudRenderer("main").render(_kinos_map(thumb)).targets.expand is None


def test_kinos_loops_say_what_they_play(thumb):
    rendered = HudRenderer("main").render(_kinos_map(thumb))
    loops = {kind: rect for rect, kind in rendered.targets.loop}

    def tip(kind):
        x, y, w, h = loops[kind]
        return button_tooltip(rendered.targets, x + w // 2, y + h // 2)

    assert "compilation" in tip("seed")
    assert "full video" in tip("action")


def test_the_next_item_wears_a_thin_gray_box(thumb):
    rendered = HudRenderer("portrait").render(
        _model(corner=HudCell(path="c.mp4", thumb=thumb), next_up=HudCell(path="n.mp4", thumb=thumb)))
    x, y, w, _h = _rects_by_path(rendered)["n.mp4"]

    assert tuple(_rgb(rendered.bgra)[y, x + w // 2]) == BORDER_PANEL


def test_kinos_row_is_labeled_with_its_compilation_and_nothing_else(thumb, monkeypatch):
    written: list[str] = []
    real_text = ImageDraw.ImageDraw.text

    def spy(self, xy, text, *args, **kwargs):
        written.append(text)
        return real_text(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", spy)
    HudRenderer("main").render(replace(_kinos_map(thumb), current_action="Volume 6"))

    assert "Volume 6" in written
    assert not [text for text in written if text.startswith("Seed") or text == "(unknown)"]


def test_kinos_row_label_wraps_a_long_compilation_name_over_lines_rather_than_cutting_it(
        thumb, monkeypatch):
    written: list[str] = []
    real_text = ImageDraw.ImageDraw.text

    def spy(self, xy, text, *args, **kwargs):
        written.append(text)
        return real_text(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", spy)
    name = "Example Studio Alpha Collection - Volume 6"
    HudRenderer("main").render(replace(_kinos_map(thumb), current_action=name))

    lines = [text for text in written if text and text in name]
    assert len(lines) > 1
    assert " ".join(lines) == name
