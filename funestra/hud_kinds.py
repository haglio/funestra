from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, fields, replace
from enum import Enum, IntEnum, StrEnum
from itertools import product

from shared_ui.spacing import BUTTON_WORD_W

from .genau_buttons import (
    FLICK_SECONDS_LESS,
    FLICK_SECONDS_MORE,
    FLIP_THE_FLICK,
    NEXT_FLICK,
    PREV_FLICK,
    TRASH_FLICK,
)
from .hud_button import FIT_THE_WORD, Button
from .hud_controls import (
    RESET_PUTS_BACK_THE_SPEED,
    RESET_TOOLTIP,
    browse_order_buttons,
    enhanced_button,
    favorites_button,
    funscript_jump_button,
    lock_button,
    lock_tooltip,
    playback_speed_buttons,
    reset_button,
    transport,
    trash_button,
    versions_button,
)
from .hud_icons import MINIMIZE_FUNESTRA_ICON, UNFAVORITE_ICON, shared_icon
from .hud_title import (
    FAVORITES_LABEL,
    IN_ORDER_LABELS,
    LATEST_LABEL,
    SEPARATOR,
    SHUFFLE_LABEL,
    HudTitleFacts,
    compilation_label,
    hud_title,
    looping_label,
)
from .inclusion_pair import (
    BOTH,
    LENGTH,
    ORIENTATION,
    PROJECTION,
    Included,
    InclusionPair,
    lengths_included,
    media_pair,
    orientation_pair,
    projection_pair,
)
from .loop_cycle import ACTION, OFF, SEED
from .main_hud import VALUE_W, ModeHud
from .modes import LengthMode, MainMode


class HudKind(StrEnum):
    MAIN = "main"
    SATELLITE = "satellite"
    SLIDESHOW = "slideshow"


class Shows(StrEnum):
    KINO = "kino"
    GENAU = "genau"
    SLIDES = "slides"


EVERY_SHOW = frozenset(Shows)

SNIPPET_RECORDING = "recording"
SNIPPET_REPEATING = "repeating"


@dataclass(frozen=True, kw_only=True)
class HudFacts:
    funestra: str = "main"
    main_mode: MainMode = MainMode.KINO
    locked: bool = False
    favorites: bool = False
    enhanced: bool = False
    latest: bool | None = None
    in_order: str = LATEST_LABEL
    longer_than_a_step: bool = False
    image: bool = False
    has_other_versions: bool = False
    other_versions: int = 0
    has_osr2: bool = False
    has_funscript: bool = False
    nothing_to_reset: bool = False
    in_vr: bool = False
    crowned: bool = False
    fills_height: bool = False
    fill_height_name: str | None = None
    on_a_portrait_video: bool = False
    snippet: str = ""
    plays_vr: bool | None = None
    plays_flat: bool | None = None
    plays_portrait: bool = True
    plays_landscape: bool = True
    pace_s: int = 0
    length_mode: LengthMode = LengthMode.MIXED
    compilation: str = ""
    has_compilation: bool = False
    jump_to: str = ""
    kino_nav_map: bool = False
    flipped: bool = False
    favorite: bool = False
    flick_one: str = ""
    flick_many: str = ""
    media: Included = BOTH
    hosted: bool = False
    clip_seconds: int | None = None

    def __post_init__(self) -> None:
        other_versions = max(self.other_versions, int(self.has_other_versions))
        object.__setattr__(self, "other_versions", other_versions)
        object.__setattr__(self, "has_other_versions", other_versions > 0)


def facts_raw(facts: HudFacts) -> dict:
    return {field.name: _raw_value(getattr(facts, field.name)) for field in fields(HudFacts)}


def facts_from_raw(raw: object) -> HudFacts | None:
    if not isinstance(raw, dict):
        return None
    defaults = HudFacts()
    return HudFacts(**{field.name: _read_value(getattr(defaults, field.name), raw[field.name])
                       for field in fields(HudFacts) if field.name in raw})


def _raw_value(value):
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, tuple):
        return list(value)
    return value


def _read_value(default, raw):
    if isinstance(default, Enum):
        try:
            return type(default)(raw)
        except ValueError:
            return default
    if isinstance(default, tuple):
        return tuple(bool(part) for part in raw) if isinstance(raw, list) else default
    return raw


@dataclass(frozen=True)
class HudControl:
    name: str
    on: frozenset[Shows]
    buttons: Callable[[HudFacts, Shows], tuple[Button, ...]]
    row: int = 1


VIDEO = "video"
SLIDE = "slide"

RECORD_ICON = shared_icon("disc")
SAVE_ICON = shared_icon("save")
LESS_ICON = shared_icon("minus")
MORE_ICON = shared_icon("plus")
COMPILATION_ICON = shared_icon("compilation")
CLIP_TO_SCENE_ICON = shared_icon("clip_to_scene")
SCENE_TO_CLIP_ICON = shared_icon("scene_to_clip")
FLIP_ENDS_ICON = shared_icon("flip_ends")
CROWN_ICON = shared_icon("crown")

SLIDESHOW_RESET_TOOLTIP = ("Reset — this orientation's whole library back, with both filters off, "
                           f"{RESET_PUTS_BACK_THE_SPEED}")

ADVANCE_INTERVAL = "advance_interval"

GENAU_RESET_TOOLTIP = f"Reset — everything back to how Genau starts: no filter, no {FAVORITES_LABEL}, locked, shuffled"

MODE_BUTTONS = (
    ("main_kino_activate", "Kino", MainMode.KINO),
    ("genau_activate", "Genau", MainMode.GENAU),
)


def _on_its_own(kind: HudKind, facts: HudFacts) -> bool:
    return kind is HudKind.SLIDESHOW and not facts.hosted


def shows_on(kind: HudKind, facts: HudFacts) -> Shows:
    if kind is HudKind.MAIN:
        return Shows.KINO if facts.main_mode is MainMode.KINO else Shows.GENAU
    if _on_its_own(kind, facts) and facts.main_mode is MainMode.GENAU:
        return Shows.GENAU
    return Shows.SLIDES


def _prefix(facts: HudFacts, _shows: Shows) -> str:
    return facts.funestra


def _noun(facts: HudFacts, shows: Shows) -> str:
    return {Shows.KINO: VIDEO, Shows.GENAU: facts.flick_one, Shows.SLIDES: SLIDE}[shows]


def _transport(facts: HudFacts, shows: Shows) -> tuple[Button, ...]:
    if shows is Shows.GENAU:
        previous, back, forward, following = transport(
            "genau", noun=facts.flick_one, longer_than_a_step=False, cannot_step=NOT_IN_GENAU)
        return (replace(previous, command=PREV_FLICK), back, forward,
                replace(following, command=NEXT_FLICK))
    return transport(facts.funestra, noun=_noun(facts, shows),
                     longer_than_a_step=facts.longer_than_a_step, image=facts.image)


NOT_IN_GENAU = "not in Genau"


def _funscript_jump(facts: HudFacts, shows: Shows) -> tuple[Button, ...]:
    return (replace(_funscript_jump_for(facts, shows), group_break=True),)


def _funscript_jump_for(facts: HudFacts, shows: Shows) -> Button:
    if shows is Shows.GENAU:
        jump = funscript_jump_button("genau_funscript_jump", noun=facts.flick_one,
                                     has_osr2=True, has_funscript=True)
        return replace(jump, dim=True, tooltip=f"{jump.tooltip} ({NOT_IN_GENAU})")
    command = ("main_funestra_funscript_jump" if shows is Shows.KINO
               else f"{facts.funestra}_funscript_jump")
    return funscript_jump_button(command, noun=_noun(facts, shows), has_osr2=facts.has_osr2,
                                 has_funscript=facts.has_funscript)


def _lock(facts: HudFacts, shows: Shows) -> tuple[Button, ...]:
    if shows is Shows.GENAU:
        one, seconds = facts.flick_one, facts.pace_s
        tooltip = (f"Locked — this {one} repeats; press to move on every {seconds}s" if facts.locked
                   else f"Unlocked — moving on every {seconds}s; press to hold this {one}")
    else:
        tooltip = lock_tooltip(facts.locked, _noun(facts, shows))
    return (lock_button(facts.funestra, locked=facts.locked, tooltip=tooltip,
                        group_break=False),)


def _slide_trash(facts: HudFacts, shows: Shows) -> tuple[Button, ...]:
    return (_opening_the_lock_s_group(f"{facts.funestra}_trash", facts, shows),)


def _video_trash(facts: HudFacts, shows: Shows) -> tuple[Button, ...]:
    return (_opening_the_lock_s_group("main_trash", facts, shows),)


def _opening_the_lock_s_group(command: str, facts: HudFacts, shows: Shows) -> Button:
    noun = _noun(facts, shows)
    trash = replace(trash_button(command, noun), group_break=True)
    if not facts.favorite:
        return trash
    return replace(trash, icon=UNFAVORITE_ICON, danger=False,
                   tooltip=f"Unfavorite this {noun} and move on to the next")


def _things(facts: HudFacts, shows: Shows) -> str:
    return {Shows.KINO: "videos", Shows.GENAU: facts.flick_many, Shows.SLIDES: "items"}[shows]


def _special_collections(facts: HudFacts, shows: Shows) -> tuple[Button, ...]:
    things = _things(facts, shows)
    return (enhanced_button(facts.funestra, things=things, lit=facts.enhanced),
            favorites_button(facts.funestra, things=things, lit=facts.favorites))


def _flip(facts: HudFacts, _shows: Shows) -> tuple[Button, ...]:
    one = facts.flick_one
    return (Button(FLIP_THE_FLICK, FLIP_ENDS_ICON,
                   f"Flipped — this {one} stays that way; press to put it back" if facts.flipped
                   else f"Flip this {one}, for one running opposite the OSR2 — it stays flipped",
                   lit=facts.flipped, group_break=True),)


def _flick_trash(facts: HudFacts, shows: Shows) -> tuple[Button, ...]:
    return (_opening_the_lock_s_group(TRASH_FLICK, facts, shows),)


def _orientation_on_its_own(facts: HudFacts, _shows: Shows) -> tuple[Button, ...]:
    if facts.hosted:
        return ()
    return orientation_pair(facts.funestra).buttons(
        (facts.plays_portrait, facts.plays_landscape), remembered=False, things="items")


def _media(facts: HudFacts, _shows: Shows) -> tuple[Button, ...]:
    return media_pair(facts.funestra).buttons(facts.media, remembered=False, things="items")



def _reset(facts: HudFacts, shows: Shows) -> tuple[Button, ...]:
    if shows is Shows.SLIDES:
        return (reset_button(facts.funestra, nothing_to_reset=facts.nothing_to_reset,
                             tooltip=SLIDESHOW_RESET_TOOLTIP),)
    if shows is Shows.GENAU:
        return (reset_button("genau", nothing_to_reset=facts.nothing_to_reset,
                             tooltip=GENAU_RESET_TOOLTIP),)
    return (reset_button(facts.funestra, nothing_to_reset=facts.nothing_to_reset,
                         tooltip=RESET_TOOLTIP),)


def _remembered(facts: HudFacts, shows: Shows) -> bool:
    return shows is Shows.KINO and bool(facts.compilation)


def _browse_order(facts: HudFacts, shows: Shows) -> tuple[Button, ...]:
    return browse_order_buttons(facts.funestra, latest=facts.latest, in_order=facts.in_order,
                                remembered=_remembered(facts, shows))


def _inclusions(facts: HudFacts, shows: Shows) -> tuple[tuple[InclusionPair, Included], ...]:
    shown = []
    if facts.plays_vr is not None and facts.plays_flat is not None:
        shown.append((PROJECTION, (bool(facts.plays_flat), bool(facts.plays_vr))))
    if shows is Shows.KINO:
        shown.append((LENGTH, lengths_included(facts.length_mode)))
    shown.append((ORIENTATION, (facts.plays_portrait, facts.plays_landscape)))
    return tuple(shown)


def _inclusion_buttons(facts: HudFacts, shows: Shows) -> tuple[Button, ...]:
    things = "videos" if shows is Shows.KINO else facts.flick_many
    offered = facts.plays_vr is not None and facts.plays_flat is not None
    shown = [(orientation_pair(facts.funestra), (facts.plays_portrait, facts.plays_landscape), True),
             (projection_pair(facts.funestra),
              (bool(facts.plays_flat), bool(facts.plays_vr)) if offered else BOTH, offered)]
    if shows is Shows.KINO:
        shown.append((LENGTH, lengths_included(facts.length_mode), True))
    return tuple(
        button if can else replace(button, dim=True,
                                   tooltip=f"{button.tooltip} (all these {things} are one kind)")
        for pair, included, can in shown
        for button in pair.buttons(included, remembered=_remembered(facts, shows), things=things))


def _compilation(facts: HudFacts, _shows: Shows) -> tuple[Button, ...]:
    if facts.kino_nav_map:
        return ()
    inside = bool(facts.compilation)
    return (Button(
        "main_funestra_end_compilation" if inside else "main_funestra_compilation",
        COMPILATION_ICON,
        "Playing this compilation in order — press to leave it" if inside
        else "Play this video's compilation, in order"
        + ("" if facts.has_compilation else " (this one belongs to none)"),
        lit=inside, dim=not (inside or facts.has_compilation), group_break=True,
    ),)


def _clip_scene(facts: HudFacts, _shows: Shows) -> tuple[Button, ...]:
    if facts.kino_nav_map:
        return ()
    to_scene = facts.jump_to == "scene"
    return (Button(
        "main_funestra_full_vid" if to_scene else "main_funestra_clip_jump",
        CLIP_TO_SCENE_ICON if to_scene else SCENE_TO_CLIP_ICON,
        "Play the full scene this clip came from" if to_scene
        else "Back to the clip taken from this scene" if facts.jump_to == "clip"
        else "Play the full scene this clip came from"
             " (no full scene in the library for this one)",
        dim=not facts.jump_to,
    ),)


def _versions(facts: HudFacts, shows: Shows) -> tuple[Button, ...]:
    command = ("main_funestra_cycle_version" if shows is Shows.KINO
               else f"{facts.funestra}_cycle_version")
    return (replace(versions_button(command, noun=_noun(facts, shows),
                                    has_other_versions=facts.has_other_versions),
                    group_break=shows is not Shows.KINO or facts.kino_nav_map),)


_KINO, _GENAU, _SLIDES = (frozenset({shows}) for shows in Shows)


class Row(IntEnum):
    TOP = 0
    SECOND = 1


TRANSPORT_CONTROLS: tuple[HudControl, ...] = (
    HudControl("transport", EVERY_SHOW, _transport, Row.TOP),
    HudControl("trash", _SLIDES, _slide_trash, Row.TOP),
    HudControl("video_trash", _KINO, _video_trash, Row.TOP),
    HudControl("trash_flick", _GENAU, _flick_trash, Row.TOP),
    HudControl("lock", EVERY_SHOW, _lock, Row.TOP),
    HudControl("funscript_jump", EVERY_SHOW, _funscript_jump, Row.TOP),
    HudControl("reset", EVERY_SHOW, _reset),
    HudControl("browse_order", EVERY_SHOW, _browse_order),
    HudControl("inclusions", _KINO | _GENAU, _inclusion_buttons),
    HudControl("orientation_on_its_own", _SLIDES, _orientation_on_its_own),
    HudControl("media", _SLIDES, _media),
    HudControl("special_collections", EVERY_SHOW, _special_collections),
    HudControl("compilation", _KINO, _compilation),
    HudControl("clip_scene", _KINO, _clip_scene),
    HudControl("versions", _KINO | _SLIDES, _versions),
    HudControl("flip", _GENAU, _flip),
)


def _controls_on(row: Row, facts: HudFacts, shows: Shows,
                 controls: tuple[HudControl, ...]) -> tuple[Button, ...]:
    return tuple(button for control in controls if shows in control.on and control.row == row
                 for button in control.buttons(facts, shows))


def _one_group_each(*groups: tuple[Button, ...]) -> tuple[Button, ...]:
    return tuple(replace(button, group_break=True) if index == 0 else button
                 for group in groups if group for index, button in enumerate(group))


def minimize_funestra_button(funestra: str) -> Button:
    return Button(f"{funestra}_minimize", MINIMIZE_FUNESTRA_ICON,
                  "Minimize this Funestra — Alt+Tab back to the app to bring it back", group_break=True)


_CROWN_TOOLTIPS = {
    "main": ("Crowned — a portrait video here takes most of the secondary monitor",
             "Give this Funestra the crown — its portrait videos take most of the secondary "
             "monitor"),
    "portrait": ("Crowned — this Funestra keeps most of the secondary monitor",
                 "Give this Funestra the crown — it keeps most of the secondary monitor, "
                 "whatever the Main Funestra shows"),
}


def crown_command(funestra: str) -> str:
    return f"{funestra}_crown"


FILL_HEIGHT_COMMAND = "main_fill_height"
_FILL_HEIGHT_ICON = shared_icon("portrait_cut_from_landscape")
_WHAT_FILLING_THE_HEIGHT_DOES = ("a landscape video here takes most of the secondary monitor in "
                                 "portrait orientation, its sides cut off equally")
_A_PORTRAIT_FILLS_IT = "(a portrait video already fills it)"


def _fill_height_button(facts: HudFacts) -> Button:
    name = facts.fill_height_name[:1].upper() + facts.fill_height_name[1:]
    tooltip = f"{name}{' is on' if facts.fills_height else ''} — {_WHAT_FILLING_THE_HEIGHT_DOES}"
    if facts.on_a_portrait_video:
        tooltip = f"{tooltip} {_A_PORTRAIT_FILLS_IT}"
    return Button(FILL_HEIGHT_COMMAND, _FILL_HEIGHT_ICON, tooltip, lit=facts.fills_height,
                  dim=facts.on_a_portrait_video)


def window_buttons(facts: HudFacts) -> tuple[Button, ...]:
    if facts.in_vr:
        return ()
    crown = _CROWN_TOOLTIPS.get(facts.funestra)
    return (minimize_funestra_button(facts.funestra), *(() if crown is None else (
        Button(crown_command(facts.funestra), CROWN_ICON, crown[0] if facts.crowned else crown[1],
               lit=facts.crowned),)),
            *((_fill_height_button(facts),) if facts.funestra == "main" and facts.fill_height_name else ()))


def _snippet_controls(facts: HudFacts, shows: Shows) -> tuple[Button, ...]:
    if shows is Shows.GENAU:
        return ()
    recording, repeating = facts.snippet == SNIPPET_RECORDING, facts.snippet == SNIPPET_REPEATING
    return (
        Button("main_funestra_record_tap", RECORD_ICON,
               "Stop recording — mark the snippet's out point" if recording
               else "Repeating the snippet — press to drop it" if repeating
               else "Record snippet",
               warn=recording, hold=repeating, group_break=True),
        Button("genaumacher_save", SAVE_ICON, "Save snippet"),
    )


def _modes(facts: HudFacts) -> tuple[Button, ...]:
    return tuple(Button(command, label, "", width=BUTTON_WORD_W, lit=facts.main_mode is main_mode)
                 for command, label, main_mode in MODE_BUTTONS)


def _flick_seconds_row(facts: HudFacts) -> tuple[Button, ...]:
    return (
        Button("", f"{facts.flick_one.capitalize()} seconds", "", width=FIT_THE_WORD),
        Button(FLICK_SECONDS_LESS, LESS_ICON, "Move on sooner"),
        Button("", "", "", width=VALUE_W, host_value=ADVANCE_INTERVAL),
        Button(FLICK_SECONDS_MORE, MORE_ICON, f"Leave each {facts.flick_one} longer"),
    )


def clip_seconds_row(funestra: str, seconds: int) -> tuple[Button, ...]:
    return (
        Button("", "Clip seconds", "", width=FIT_THE_WORD),
        Button(f"{funestra}_clip_seconds_down", LESS_ICON, "Move on sooner"),
        Button("", f"{seconds}s", "", width=VALUE_W),
        Button(f"{funestra}_clip_seconds_up", MORE_ICON, "Leave each clip longer"),
        *playback_speed_buttons(funestra),
    )


def _seconds_and_speed_row(kind: HudKind, facts: HudFacts, shows: Shows) -> tuple[Button, ...]:
    speed = playback_speed_buttons("main_funestra" if kind is HudKind.MAIN else facts.funestra)
    if shows is Shows.KINO:
        return speed
    if shows is Shows.GENAU:
        return _one_group_each(speed, _flick_seconds_row(facts))
    return () if facts.clip_seconds is None else clip_seconds_row(facts.funestra, facts.clip_seconds)


def _top_row(kind: HudKind, facts: HudFacts, shows: Shows,
             controls: tuple[HudControl, ...]) -> tuple[Button, ...]:
    on_top = _controls_on(Row.TOP, facts, shows, controls)
    osr2 = (osr2_button(facts.funestra, has_it=facts.has_osr2),)
    if kind is HudKind.MAIN:
        return _one_group_each(_modes(facts), osr2, on_top, window_buttons(facts),
                               _snippet_controls(facts, shows))
    return _one_group_each(osr2, on_top, window_buttons(facts))


def hud_rows(kind: HudKind, facts: HudFacts,
             controls: tuple[HudControl, ...] = TRANSPORT_CONTROLS) -> tuple[tuple[Button, ...], ...]:
    shows = shows_on(kind, facts)
    second = _controls_on(Row.SECOND, facts, shows, controls)
    if kind is HudKind.SLIDESHOW and facts.hosted:
        rows = (_one_group_each(_controls_on(Row.TOP, facts, shows, controls), second),)
    elif kind is HudKind.SLIDESHOW:
        minimize = () if facts.in_vr else (minimize_funestra_button(facts.funestra),)
        modes = _modes(facts) if shows is Shows.GENAU else ()
        rows = (_one_group_each(modes, _controls_on(Row.TOP, facts, shows, controls), minimize),
                _one_group_each(second))
    else:
        rows = (_top_row(kind, facts, shows, controls), _one_group_each(second))
    return tuple(row for row in (*rows, _seconds_and_speed_row(kind, facts, shows)) if row)


def take_osr2_command(funestra: str) -> str:
    return f"{funestra}_take_osr2"


def osr2_button(funestra: str, *, has_it: bool) -> Button:
    if has_it:
        return Button(take_osr2_command(funestra), "OSR2",
                      "This Funestra has the OSR2 — it follows this Funestra's funscripts",
                      width=BUTTON_WORD_W, lit=True)
    return Button(take_osr2_command(funestra), "OSR2",
                  "Take over the OSR2 — it follows this Funestra's funscripts",
                  width=BUTTON_WORD_W)


def title_filters(facts: HudFacts) -> tuple[str, ...]:
    return tuple(word for pair, included in _inclusions(facts, shows_on(HudKind.MAIN, facts))
                 if (word := pair.title_word(included)))


def main_title(facts: HudFacts, block: ModeHud) -> str:
    playing_set = (f"{compilation_label(block.compilation)}{SEPARATOR}{block.position}/{block.total}"
                   if block.compilation else "")
    order = _order_word(facts)
    if facts.main_mode is MainMode.GENAU and not facts.locked and facts.pace_s:
        order = SEPARATOR.join(part for part in (order, f"{facts.pace_s}s") if part)
    return hud_title(HudTitleFacts(locked=facts.locked, playing_set=playing_set, order=order,
                                   favorites=facts.favorites, enhanced=facts.enhanced,
                                   filters=title_filters(facts)))


def _order_word(facts: HudFacts) -> str:
    if facts.latest is None:
        return ""
    return facts.in_order if facts.latest else SHUFFLE_LABEL


def slideshow_title(facts: HudFacts, *, loop: str = "", action_filter: str = "") -> str:
    return hud_title(HudTitleFacts(
        playing_set=looping_label(loop) if loop else "", locked=facts.locked,
        order=_order_word(facts),
        favorites=facts.favorites, enhanced=facts.enhanced,
        filters=(media_pair("").title_word(facts.media),
                 ORIENTATION.title_word((facts.plays_portrait, facts.plays_landscape)),
                 action_filter)))


_ONE_OR_BOTH: tuple[Included, ...] = (BOTH, (True, False), (False, True))
_LONGEST_FLICK_SECONDS = 99


def _main_titles(modes) -> set[str]:
    return {
        main_title(HudFacts(main_mode=mode, locked=locked, latest=latest, pace_s=_LONGEST_FLICK_SECONDS,
                            favorites=favorites, enhanced=enhanced,
                            plays_flat=projection[0], plays_vr=projection[1],
                            length_mode=length, plays_portrait=orientation[0],
                            plays_landscape=orientation[1]), ModeHud())
        for mode, locked, latest, favorites, enhanced, projection, length, orientation in product(
            modes, (True, False), (True, False, None), (True, False), (True, False),
            _ONE_OR_BOTH, (LengthMode.MIXED, LengthMode.FULL, LengthMode.CLIPS),
            _ONE_OR_BOTH)}


def _slideshow_titles() -> set[str]:
    return {
        slideshow_title(HudFacts(locked=locked, latest=latest, in_order=in_order,
                                 favorites=favorites, media=media, enhanced=enhanced,
                                 plays_portrait=orientation[0], plays_landscape=orientation[1]),
                        loop=loop)
        for loop, locked, latest, in_order, favorites, media, enhanced, orientation in product(
            (OFF, SEED, ACTION), (True, False), (True, False), IN_ORDER_LABELS, (True, False),
            _ONE_OR_BOTH, (True, False), _ONE_OR_BOTH)}


def title_choices(kind: HudKind) -> tuple[str, ...]:
    if kind is HudKind.MAIN:
        return tuple(sorted(_main_titles(MainMode)))
    if kind is HudKind.SLIDESHOW:
        return tuple(sorted(_slideshow_titles() | _main_titles((MainMode.GENAU,))))
    return tuple(sorted(_slideshow_titles()))
