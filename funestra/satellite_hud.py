from __future__ import annotations

import contextlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from types import MappingProxyType
from typing import TYPE_CHECKING, NamedTuple, Protocol

from PIL import Image
from shared_ui.lettering import fit_text
from shared_ui.spacing import (
    BUTTON_GAP,
    BUTTON_GROUP_GAP,
    BUTTON_SIZE_HUD,
    GAP_DIALOG,
    GAP_MEDIUM,
    GAP_SMALL,
    MARGIN_STANDARD,
)
from shared_ui.type_scale import SIZES

from .geometry import Rect, contains
from .host_controls import HostControlsLayout
from .hud import ACTIVE_DOT
from .hud_button import (
    Button,
    buttons_from_raw,
    buttons_raw,
    reading_its_host_value,
    rows_from_raw,
    rows_raw,
)
from .hud_controls import PLAYBACK_SPEED, playback_speed_buttons
from .hud_kinds import (
    ADVANCE_INTERVAL,
    HudFacts,
    HudKind,
    Shows,
    facts_from_raw,
    facts_raw,
    hud_rows,
    shows_on,
    slideshow_title,
)
from .hud_place import WORN, HudPlace
from .hud_placement import HudCorner, HudEdge
from .hud_sections import blocks_height, stack
from .hud_title import SEPARATOR
from .loop_cycle import SEED
from .main_hud import max_intensity_from_raw
from .modes import read_mode
from .osr2_visualizer import DriveHud, DriveTrack
from .playback_rate import format_rate
from .video_families import actions_line, filter_keeps, normalized_text
from .video_groups import same_file

if TYPE_CHECKING:
    from .hud_row import RowLayout


MARGIN = MARGIN_STANDARD

PAD = MARGIN_STANDARD
BLOCK_GAP = GAP_MEDIUM
MAP_THUMB_LONG_SIDE = 80
NAV_MAP_GAP = GAP_SMALL
THUMBNAIL_GAP = GAP_MEDIUM
ROW_GAP = GAP_DIALOG
ACT_GAP = GAP_MEDIUM
COL_LABEL_H = 13
COL_LABEL_GAP = GAP_SMALL
ROW_LABEL_GUTTER = 100
LOOP_BTN = 18
FILTER_BTN = 18

NAV_MAP_RIGHT_RESERVE = 2 * (LOOP_BTN + NAV_MAP_GAP)
NAV_MAP_LOWER_RESERVE = LOOP_BTN + NAV_MAP_GAP

NAV_MAP_CELLS = 3
SATELLITE_THUMBNAIL_PROPORTIONS = {"portrait": (9, 16), "landscape": (16, 9)}
PLACE_PROPORTIONS = {**SATELLITE_THUMBNAIL_PROPORTIONS, "main": SATELLITE_THUMBNAIL_PROPORTIONS["landscape"]}

TITLE_ROW_H = 24
TITLE_X = PAD + ACTIVE_DOT + 8
SUBTITLE_GAP = GAP_SMALL

Cell = tuple[str, int]


@dataclass(frozen=True)
class HudCell:
    path: str
    thumb: str = ""
    label: str = ""
    name: str = ""


class HudSection(Protocol):
    def size(self) -> tuple[int, int]: ...

    def paint(self, image: Image.Image, x: int, y: int, width: int,
              pointer: tuple[int, int] | None) -> list[tuple[Rect, Button]]: ...


@dataclass(frozen=True)
class PaintedFoot:
    file: str
    width: int
    height: int
    stamp: str = ""
    targets: tuple[tuple[Rect, Button], ...] = ()

    def size(self) -> tuple[int, int]:
        return self.width, self.height

    def paint(self, image: Image.Image, x: int, y: int, width: int,
              pointer: tuple[int, int] | None) -> list[tuple[Rect, Button]]:
        with contextlib.suppress(OSError):
            image.alpha_composite(self.image(), (x, y))
        return [((x + left, y + top, w, h), button)
                for (left, top, w, h), button in self.targets]

    def image(self) -> Image.Image:
        return _painted_at(self.file, self.stamp)

    def shows_the_image_of(self, other: object) -> bool:
        return (isinstance(other, PaintedFoot)
                and (other.file, other.stamp) == (self.file, self.stamp))

    def raw(self) -> dict:
        return {"file": self.file, "width": self.width, "height": self.height,
                "stamp": self.stamp, "rects": [list(rect) for rect, _button in self.targets],
                "buttons": buttons_raw(tuple(button for _rect, button in self.targets))}

    @classmethod
    def from_raw(cls, raw: object) -> PaintedFoot | None:
        if not isinstance(raw, dict):
            return None
        rects = [tuple(int(side) for side in rect) for rect in raw.get("rects") or ()]
        return cls(file=str(raw.get("file", "") or ""), width=int(raw.get("width", 0) or 0),
                   height=int(raw.get("height", 0) or 0), stamp=str(raw.get("stamp", "") or ""),
                   targets=tuple(zip(rects, buttons_from_raw(raw.get("buttons")), strict=False)))


@lru_cache(maxsize=4)
def _painted_at(path: str, _stamp: str) -> Image.Image:
    with Image.open(path) as opened:
        return opened.convert("RGBA")


@dataclass(frozen=True)
class HudModel:
    funestra: str
    hud_corner: HudCorner = HudCorner.UPPER_LEFT
    hud_edge: HudEdge = HudEdge.LOWER
    hud_minimized: bool = False
    locked: bool = False
    title: str = ""
    active: bool = False

    is_favorite: bool = False
    item_name: str = ""
    item_note: str = ""
    corner: HudCell | None = None
    seeds: tuple[HudCell, ...] = ()
    actions: tuple[HudCell, ...] = ()
    current_action: str = ""
    filter_query: str = ""
    action_filter: str | None = None
    active_loop: str = ""
    seed_count: int = 0
    action_count: int = 0
    playing: Cell = ("corner", 0)
    next_up: HudCell | None = None
    next_up_waits: bool = False
    playback_speed: float | None = None
    rows: tuple[tuple[Button, ...], ...] = ()

    osr2: str = ""
    osr2_rows: tuple[tuple[Button, ...], ...] = ()
    osr2_control: str = ""
    osr2_controls: tuple[Button, ...] = ()
    max_intensity: int | None = None
    paused: bool = False
    drive: DriveHud | None = None

    foot: HudSection | None = None
    kind: HudKind | None = None
    facts: HudFacts | None = None

    def __post_init__(self) -> None:
        if self.facts is not None and self.kind is not None:
            object.__setattr__(self, "rows", hud_rows(self.kind, self.facts))


_THE_MAPS_OWN = ("corner", "seeds", "actions", "seed_count", "action_count", "current_action",
                 "active_loop")


def wearing_the_map_of(around: HudModel | None, model: HudModel, on_screen: str, *,
                       coming: str) -> HudModel:
    cells = () if around is None or around.corner is None else (around.corner, *around.actions)
    at = next((at for at, cell in enumerate(cells) if same_file(cell.path, on_screen)), None)
    if at is None:
        return model
    worn = replace(model, playing=("action", at - 1) if at else ("corner", 0),
                   **{name: getattr(around, name) for name in _THE_MAPS_OWN})
    next_up = next((cell for cell in cells if same_file(cell.path, coming)), None)
    if not worn.active_loop or next_up is None:
        return worn
    return replace(worn, next_up=next_up, next_up_waits=False)


ELLIPSIS = 12
ELLIPSIS_ROOM = ELLIPSIS + 2 * NAV_MAP_GAP


def place_size(funestra: str) -> tuple[int, int]:
    across, down = PLACE_PROPORTIONS.get(funestra, PLACE_PROPORTIONS["portrait"])
    short = round(MAP_THUMB_LONG_SIDE * min(across, down) / max(across, down))
    return (short, MAP_THUMB_LONG_SIDE) if across < down else (MAP_THUMB_LONG_SIDE, short)


def place_width(funestra: str) -> int:
    return place_size(funestra)[0]


def place_height(funestra: str) -> int:
    return place_size(funestra)[1]


def nav_map_column_height(funestra: str) -> int:
    return NAV_MAP_CELLS * place_height(funestra) + (NAV_MAP_CELLS - 1) * ROW_GAP


def whole_nav_map_height(funestra: str) -> int:
    return (COL_LABEL_H + COL_LABEL_GAP + ELLIPSIS_ROOM + nav_map_column_height(funestra)
            + ELLIPSIS_ROOM + NAV_MAP_LOWER_RESERVE)


def nav_map_row_width(funestra: str) -> int:
    return NAV_MAP_CELLS * place_width(funestra) + (NAV_MAP_CELLS - 1) * THUMBNAIL_GAP


def map_block_width(funestra: str) -> int:
    return (ROW_LABEL_GUTTER + ELLIPSIS_ROOM + nav_map_row_width(funestra) + ELLIPSIS_ROOM
            + max(NAV_MAP_RIGHT_RESERVE, next_up_box_size(funestra)[0] - ELLIPSIS_ROOM))


def has_a_whole_nav_map(model: HudModel) -> bool:
    return model.funestra in SATELLITE_THUMBNAIL_PROPORTIONS or model.corner is not None


def nav_map_height(model: HudModel) -> int:
    if has_a_whole_nav_map(model):
        return whole_nav_map_height(model.funestra)
    return next_up_box_size(model.funestra)[1] if model.next_up is not None else 0


def next_up_alone_rect(funestra: str, *, x: int, nav_map_top: int) -> Rect:
    return (x, nav_map_top, *next_up_box_size(funestra))


def next_up_waits_for(*, locked: bool, loop: str = "") -> bool:
    return locked or bool(loop)


def showing_the_loop(model: HudModel, loop: str | None) -> HudModel:
    facts = model.facts
    if loop is None or facts is None or shows_on(model.kind, facts) is not Shows.SLIDES:
        return model
    action_filter = model.filter_query if model.action_filter is None else model.action_filter
    return replace(
        model, active_loop=loop, action_filter=action_filter,
        title=slideshow_title(facts, loop=loop, action_filter=action_filter),
        filter_query=action_filter or (model.current_action if loop == SEED else ""),
        next_up_waits=next_up_waits_for(locked=facts.locked, loop=loop))


NEXT_UP_PAD = GAP_SMALL
NEXT_UP_LABEL_H = COL_LABEL_H


def next_up_box_size(funestra: str) -> tuple[int, int]:
    return (place_width(funestra) + 2 * NEXT_UP_PAD,
            place_height(funestra) + NEXT_UP_LABEL_H + 3 * NEXT_UP_PAD)


def next_up_box_rect(funestra: str, *, block_x: int, nav_map_y: int) -> Rect:
    box_w, box_h = next_up_box_size(funestra)
    strip_left = block_x + ROW_LABEL_GUTTER + ELLIPSIS_ROOM + nav_map_row_width(funestra)
    strip_right = block_x + map_block_width(funestra)
    between_rows = nav_map_y + 2 * place_height(funestra) + ROW_GAP + ROW_GAP // 2
    return ((strip_left + strip_right - box_w) // 2, between_rows - box_h // 2, box_w, box_h)


def next_up_thumbnail_rect(box: Rect) -> Rect:
    x, y, w, h = box
    return (x + NEXT_UP_PAD, y + NEXT_UP_PAD, w - 2 * NEXT_UP_PAD,
            h - NEXT_UP_LABEL_H - 3 * NEXT_UP_PAD)


def hud_width(model: HudModel, *, content_width: int = 0) -> int:
    if has_a_whole_nav_map(model):
        return max(2 * PAD + map_block_width(model.funestra), content_width)
    if model.next_up is not None:
        return max(2 * PAD + next_up_box_size(model.funestra)[0], content_width)
    return content_width


@dataclass(frozen=True)
class HudLayout:
    bars: int
    row: int
    host_controls: int
    foot: int
    nav_map: int
    height: int
    dividers: tuple[int, ...]


class SectionHeights(NamedTuple):
    title: int
    row: int = 0
    host_controls: int = 0
    foot: int = 0


def hud_layout(*, heights: SectionHeights, nav_map_h: int, bars: int = 0) -> HudLayout:
    stacked = stack(PAD, [heights.title, blocks_height([CTRL_BTN] * bars, BLOCK_GAP),
                          heights.row, heights.host_controls, nav_map_h, heights.foot])
    _title, bars_top, row_top, host_controls_top, nav_map_top, foot_top = stacked.tops
    return HudLayout(bars_top, row_top, host_controls_top,
                     foot_top, nav_map_top, stacked.end + PAD, stacked.dividers)


@dataclass(frozen=True)
class NavMapWindow:
    start: int
    count: int
    more_before: bool
    more_after: bool


def nav_map_window(total: int, playing: int, limit: int = NAV_MAP_CELLS) -> NavMapWindow:
    if total <= 0 or limit <= 0:
        return NavMapWindow(0, 0, False, False)
    playing = max(0, min(playing, total - 1))
    start, end = playing, playing + 1
    while end - start < min(limit, total):
        if end < total and (start == 0 or end - playing - 1 <= playing - start):
            end += 1
        else:
            start -= 1
    return NavMapWindow(start, end - start, start > 0, end < total)


def column_anchor_rect(playing: Cell, corner_rect: Rect, seed_rects: list[Rect]) -> Rect:
    bucket, index = playing
    if bucket == "seed" and 0 <= index < len(seed_rects):
        return seed_rects[index]
    return corner_rect


class NavMapRects(NamedTuple):
    corner: Rect | None
    seeds: list[Rect]
    actions: list[Rect]
    column: Rect | None = None

    @property
    def column_or_corner(self) -> Rect | None:
        return self.corner if self.column is None else self.column


def place_rects(
    *,
    origin: tuple[int, int],
    place: tuple[int, int],
    seeds: int,
    actions: int,
    playing: Cell = ("corner", 0),
) -> NavMapRects:
    nav_map_x, nav_map_y = origin
    place_w, place_h = place
    corner = (nav_map_x, nav_map_y, place_w, place_h)
    seed_rects = [(nav_map_x + step * (place_w + THUMBNAIL_GAP), nav_map_y, place_w, place_h)
                  for step in range(1, min(seeds + 1, NAV_MAP_CELLS))]
    column = column_anchor_rect(playing, corner, seed_rects)
    column_x = column[0]
    action_rects = [(column_x, nav_map_y + step * (place_h + ROW_GAP), place_w, place_h)
                    for step in range(1, min(actions + 1, NAV_MAP_CELLS))]
    return NavMapRects(corner, seed_rects, action_rects, column)


def thumbnail_rect(place: Rect, size: tuple[int, int]) -> Rect:
    x, y, w, h = place
    width, height = size
    return (x + (w - width) // 2, y + (h - height) // 2, width, height)


def playing_rect(
    playing: Cell, corner_rect: Rect, seed_rects: list[Rect], action_rects: list[Rect]
) -> Rect | None:
    bucket, index = playing
    if bucket == "corner":
        return corner_rect
    rects = seed_rects if bucket == "seed" else action_rects if bucket == "action" else []
    return rects[index] if 0 <= index < len(rects) else None


def _row_right(corner_rect: Rect, seed_rects: list[Rect]) -> int:
    cx, _cy, cw, _ch = corner_rect
    return max([cx + cw] + [sx + sw for sx, _sy, sw, _sh in seed_rects])


def _col_lower(corner_rect: Rect, action_rects: list[Rect]) -> int:
    _cx, cy, _cw, ch = corner_rect
    return max([cy + ch] + [ay + ah for _ax, ay, _aw, ah in action_rects])


def loop_button_rects(
    corner_rect: Rect | None,
    *,
    row_end: int,
    column_end: int,
    reserve: int = 0,
    column_rect: Rect | None = None,
) -> tuple[Rect | None, Rect | None]:
    if corner_rect is None:
        return None, None
    _cx, cy, _cw, ch = corner_rect
    col_x, _col_y, col_w, _col_h = corner_rect if column_rect is None else column_rect
    loop_action = (col_x, column_end + reserve + NAV_MAP_GAP, col_w, LOOP_BTN)
    loop_seed = (row_end + reserve + NAV_MAP_GAP, cy, LOOP_BTN, ch)
    return loop_action, loop_seed


def looped_group_rect(rects: NavMapRects, axis: str, *, reserve: int = 0) -> Rect:
    cx, cy, _cw, ch = rects.corner
    if axis == "seed":
        row_right = _row_right(rects.corner, rects.seeds)
        return (cx - reserve, cy, (row_right + reserve) - (cx - reserve), ch)
    col_x, _col_y, col_w, _col_h = rects.column_or_corner
    col_lower = _col_lower(rects.corner, rects.actions)
    return (col_x, cy - reserve, col_w, (col_lower + reserve) - (cy - reserve))


def ellipsis_rects(rects: NavMapRects, axis: str) -> tuple[Rect, Rect]:
    cx, cy, _cw, ch = rects.corner
    if axis == "seed":
        return ((cx - NAV_MAP_GAP - ELLIPSIS, cy, ELLIPSIS, ch),
                (_row_right(rects.corner, rects.seeds) + NAV_MAP_GAP, cy, ELLIPSIS, ch))
    col_x, _col_y, col_w, _col_h = rects.column_or_corner
    return ((col_x, cy - NAV_MAP_GAP - ELLIPSIS, col_w, ELLIPSIS),
            (col_x, _col_lower(rects.corner, rects.actions) + NAV_MAP_GAP, col_w, ELLIPSIS))


CTRL_BTN = BUTTON_SIZE_HUD
MINUS_INSET = (PAD, PAD)
CONTROL_ROW_H = CTRL_BTN + BLOCK_GAP
WORD_PAD = BUTTON_GAP // 2


def button_row_width(buttons: Sequence[Button], widths: Sequence[int]) -> int:
    rects = button_row_rects(0, 0, buttons, widths)
    if not rects:
        return 0
    (x, _y, w, _h), _button = rects[-1]
    return x + w


def button_row_rects(x: int, y: int, buttons: Sequence[Button],
                     widths: Sequence[int]) -> list[tuple[Rect, Button]]:
    rects: list[tuple[Rect, Button]] = []
    for button, width in zip(buttons, widths, strict=True):
        if rects:
            x += BUTTON_GROUP_GAP if button.group_break else BUTTON_GAP
        rects.append(((x, y, width, CTRL_BTN), button))
        x += width
    return rects


def rows_with_the_speed(model: HudModel) -> list[list[Button]]:
    rows = [list(row) for row in model.rows]
    if model.playback_speed is None:
        return rows
    if not any(button.host_value == PLAYBACK_SPEED for row in rows for button in row):
        rows.append(list(playback_speed_buttons(model.funestra)))
    rate = {PLAYBACK_SPEED: format_rate(model.playback_speed)}
    if model.facts is not None:
        rate[ADVANCE_INTERVAL] = f"{model.facts.pace_s}s"
    return [[reading_its_host_value(button, rate) for button in row] for row in rows]


TITLE_INDENT = TITLE_X - PAD


def favorite_icon_rect(x: int, y: int, line_h: int) -> Rect:
    return (x + (ACTIVE_DOT + 1 - line_h) // 2, y, line_h, line_h)


def name_line(name: str, note: str, room: int, font) -> str:
    whole = SEPARATOR.join(part for part in (name, note) if part)
    if font.getlength(whole) <= room:
        return whole
    if not (name and note):
        return fit_text(font, whole, room)
    after = f"{SEPARATOR}{note}"
    shortened = fit_text(font, name, room - font.getlength(after))
    return f"{shortened}{after}" if shortened else note


def largest_size_that_fits(largest: int, room: int, width_at: Callable[[int], int]) -> int:
    sizes = [size for size in SIZES if size <= largest]
    return next((size for size in sizes if width_at(size) <= room), sizes[-1])


WRONG_BTN = 14
WRONG_GAP = GAP_SMALL


def label_stack_top(row_y: int, row_h: int, label_h: int, extra: int = 0) -> int:
    return row_y + (row_h - label_h - extra) // 2


def wrong_action_rect(gutter_right: int, label_bottom: int) -> Rect:
    return (gutter_right - WRONG_BTN, label_bottom + WRONG_GAP, WRONG_BTN, WRONG_BTN)


def seed_column_label(index: int) -> str:
    return f"Seed {index + 1}"


def expand_button_rect(loop_seed_rect: Rect | None) -> Rect | None:
    if loop_seed_rect is None:
        return None
    sx, sy, sw, sh = loop_seed_rect
    return (sx + sw + NAV_MAP_GAP, sy, LOOP_BTN, sh)


LOOP_TOOLTIPS = MappingProxyType({"action": "Loop this action column",
                                  "seed": "Loop this seed row"})
KINOS_LOOP_TOOLTIPS = MappingProxyType({"action": "Play this full video and the clips from it, in turn",
                                        "seed": "Play this video's compilation, in order"})


def maps_seeds_and_actions(model: HudModel) -> bool:
    return model.kind is not HudKind.MAIN


@dataclass
class HudTargets:
    click: list[tuple[Rect, str]]
    loop: list[tuple[Rect, str]]
    filter: list[tuple[Rect, str]]
    expand: Rect | None
    buttons: list[tuple[Rect, Button]] = field(default_factory=list)
    favorite: Rect | None = None
    wrong_action: Rect | None = None
    words: list[tuple[Rect, str]] = field(default_factory=list)
    names: list[tuple[Rect, str]] = field(default_factory=list)
    tracks: list[DriveTrack] = field(default_factory=list)
    row: RowLayout | None = None
    foot: Rect | None = None
    host_controls: HostControlsLayout | None = None
    loop_tooltips: Mapping[str, str] = LOOP_TOOLTIPS


def build_click_targets(rects: NavMapRects, model: HudModel) -> list[tuple[Rect, str]]:
    return [(rect, cell.path) for rect, cell in _placed_cells(rects, model)
            if cell.path or cell is not model.corner]


def build_name_targets(rects: NavMapRects, model: HudModel) -> list[tuple[Rect, str]]:
    return [(rect, cell.name) for rect, cell in _placed_cells(rects, model) if cell.name]


def _placed_cells(rects: NavMapRects, model: HudModel) -> list[tuple[Rect, HudCell]]:
    placed: list[tuple[Rect, HudCell]] = []
    if rects.corner is not None and model.corner is not None:
        placed.append((rects.corner, model.corner))
    placed.extend(zip(rects.seeds, model.seeds, strict=False))
    placed.extend(zip(rects.actions, model.actions, strict=False))
    return placed


def hit_test_targets(targets: list[tuple[Rect, str]], px: int, py: int) -> str:
    for (x, y, w, h), value in targets:
        if x <= px < x + w and y <= py < y + h:
            return value
    return ""


def button_under(targets: HudTargets, px: int, py: int) -> Button | None:
    for rect, button in targets.buttons:
        if contains(rect, px, py):
            return button
    return None


def filter_button_rects(
    corner_rect: Rect | None,
    action_rects: list[Rect],
    gutter_x: int,
    current_action: str,
    action_labels: list[str] | tuple[str, ...],
) -> list[tuple[Rect, str]]:
    rects: list[tuple[Rect, str]] = []
    if corner_rect is not None and current_action:
        _cx, cy, _cw, ch = corner_rect
        rects.append(((gutter_x, cy, FILTER_BTN, ch), current_action))
    for (_ax, ay, _aw, ah), name in zip(action_rects, action_labels, strict=False):
        if name:
            rects.append(((gutter_x, ay, FILTER_BTN, ah), name))
    return rects


def _acts(text: str) -> list[str]:
    return [act for act in (normalized_text(part) for part in split_acts(text)) if act]


def act_is_filtered(act: str, filter_query: str) -> bool:
    return any(filter_keeps(act, query) for query in _acts(filter_query))


def actions_are_filtered(actions: str, filter_query: str) -> bool:
    acts, query = _acts(actions), _acts(filter_query)
    return bool(acts) and bool(query) and all(
        any(filter_keeps(act, part) for act in acts) for part in query)


def with_act_toggled(filter_query: str, act: str) -> str:
    query, toggled = _acts(filter_query), normalized_text(act)
    kept = [part for part in query if part != toggled]
    return actions_line(kept if kept != query else [*query, toggled])


LOOP_ICON = "loop"
EXPAND_ICON = "expand_horizontal"
FAVORITE_ICON = "star"
WRONG_ACTION_ICON = "cross"


def _titlecase_word(word: str) -> str:
    return word if word.isupper() else word[:1].upper() + word[1:].lower()


def split_acts(name: str) -> list[str]:
    return [" ".join(words) for words in (part.split() for part in str(name or "").split(",")) if words]


def act_named(act: str) -> str:
    words = act.split()
    while len(words) > 1 and words[-1].isdigit():
        words.pop()
    return " ".join(words)


def action_label_blocks(name: str) -> list[list[str]]:
    blocks = [[_titlecase_word(word) for word in act.split()] for act in split_acts(name)]
    return blocks or [["(unknown)"]]


def _cell(raw: object) -> HudCell | None:
    if not isinstance(raw, dict):
        return None
    return HudCell(
        path=str(raw.get("path", "")),
        thumb=str(raw.get("thumb", "") or ""),
        label=str(raw.get("label", "") or ""),
        name=str(raw.get("name", "") or ""),
    )


def _cell_or_none_raw(cell: HudCell | None) -> dict[str, str] | None:
    return None if cell is None else _cell_raw(cell)


def _cell_raw(cell: HudCell) -> dict[str, str]:
    raw = {"path": cell.path, "thumb": cell.thumb}
    if cell.label:
        raw["label"] = cell.label
    if cell.name:
        raw["name"] = cell.name
    return raw


def hud_text(model: HudModel) -> str:
    return json.dumps({
        "funestra": model.funestra,
        **HudPlace.worn_by(model).saved(WORN),
        "locked": model.locked,
        "title": model.title,
        "active": model.active,
        "is_favorite": model.is_favorite,
        "item_name": model.item_name,
        "item_note": model.item_note,
        "filter_query": model.filter_query,
        "action_filter": model.action_filter,
        "seed_count": model.seed_count,
        "action_count": model.action_count,
        "active_loop": model.active_loop,
        "current_action": model.current_action,
        "playing": list(model.playing),
        "corner": _cell_or_none_raw(model.corner),
        "next_up": _cell_or_none_raw(model.next_up),
        "next_up_waits": model.next_up_waits,
        "seeds": [_cell_raw(cell) for cell in model.seeds],
        "actions": [_cell_raw(cell) for cell in model.actions],
        "rows": rows_raw(model.rows),
        "osr2": model.osr2,
        "osr2_control": model.osr2_control,
        "paused": model.paused,
        "osr2_rows": rows_raw(model.osr2_rows),
        "osr2_controls": buttons_raw(model.osr2_controls),
        "max_intensity": model.max_intensity,
        "foot": model.foot.raw() if isinstance(model.foot, PaintedFoot) else None,
        "kind": model.kind,
        "facts": None if model.facts is None else facts_raw(model.facts),
    })


def _text_or_none(value) -> str | None:
    return None if value is None else str(value)


def parse_hud(text: str) -> HudModel | None:
    try:
        raw = json.loads(text)
    except (ValueError, TypeError):
        return None
    if not isinstance(raw, dict) or "funestra" not in raw:
        return None
    playing = raw.get("playing") or ["corner", 0]
    seeds = [_cell(item) for item in raw.get("seeds", []) or []]
    actions = [_cell(item) for item in raw.get("actions", []) or []]
    return HudModel(
        funestra=str(raw["funestra"]),
        **HudPlace.restored(raw, WORN).saved(WORN),
        locked=bool(raw.get("locked", False)),
        title=str(raw.get("title", "") or ""),
        active=bool(raw.get("active", False)),
        is_favorite=bool(raw.get("is_favorite", False)),
        item_name=str(raw.get("item_name", "") or ""),
        item_note=str(raw.get("item_note", "") or ""),
        corner=_cell(raw.get("corner")),
        seeds=tuple(cell for cell in seeds if cell is not None),
        actions=tuple(cell for cell in actions if cell is not None),
        current_action=str(raw.get("current_action", "") or ""),
        filter_query=str(raw.get("filter_query", "") or ""),
        action_filter=_text_or_none(raw.get("action_filter")),
        active_loop=str(raw.get("active_loop", "") or ""),
        seed_count=int(raw.get("seed_count", 0) or 0),
        action_count=int(raw.get("action_count", 0) or 0),
        playing=(str(playing[0]), int(playing[1])),
        next_up=_cell(raw.get("next_up")),
        next_up_waits=bool(raw.get("next_up_waits", False)),
        rows=rows_from_raw(raw.get("rows")),
        osr2=str(raw.get("osr2", "") or ""),
        osr2_control=str(raw.get("osr2_control", "") or ""),
        paused=bool(raw.get("paused", False)),
        osr2_rows=rows_from_raw(raw.get("osr2_rows")),
        osr2_controls=buttons_from_raw(raw.get("osr2_controls")),
        max_intensity=max_intensity_from_raw(raw.get("max_intensity")),
        foot=PaintedFoot.from_raw(raw.get("foot")),
        kind=read_mode(HudKind, raw.get("kind"), None),
        facts=facts_from_raw(raw.get("facts")),
    )

