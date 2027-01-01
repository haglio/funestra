from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest
from funestra_fakes import ScalesOnHeldThreads
from program_fakes import VIEWPORT, Standalone

from funestra import flick_overlay
from funestra.flick_list import RELOAD_FLICKS
from funestra.flick_overlay import FIRST_TILE_OVERLAY_ID
from funestra.funestra_verbs import (
    LOCK_OFF,
    LOCK_ON,
    NEXT,
    PREV,
    play_file,
    show,
    show_genau,
)
from funestra.genau_controls import PLAY_WITHOUT_THE_OSR2, RESUME
from funestra.modes import MainMode
from funestra.playlist import Playlist, PlaylistItem, write_playlist
from funestra.status import ON_SCREEN, SHOWN_BY
from funestra.zoom_to_fit import ZoomsNothing

IMAGE = Path("C:/made/up/image one.png")
VIDEO = Path("C:/made/up/video one.mp4")
FLICK = Path("C:/made/up/flick one.mp4")
SECOND_FLICK = Path("C:/made/up/flick two.mp4")
FLICK_OF_ANOTHER_COLUMN = Path("C:/made/up/flick of another column.mp4")
ELSEWHERE = Path("C:/made/up/video of another column.mp4")

IMAGE_UP, VIDEO_UP, FLICK_UP = (
    (MainMode.KINO, IMAGE), (MainMode.KINO, VIDEO), (MainMode.GENAU, FLICK))

AN_IMAGE_ITS_VIDEO_AND_ITS_FLICK = (
    PlaylistItem(IMAGE), PlaylistItem(VIDEO), PlaylistItem(FLICK, in_genau=True))

A_FLICKS_SECONDS = 10

OSR2_OFF, OSR2_ON = f"{PLAY_WITHOUT_THE_OSR2} 1", RESUME


class LoopedColumn:
    def __init__(self, tmp_path: Path, osr2: str = OSR2_OFF, *,
                 items: Sequence[PlaylistItem] = AN_IMAGE_ITS_VIDEO_AND_ITS_FLICK,
                 cannot_decode: Sequence[Path] = (),
                 genaus_own: Sequence[Path] = (FLICK_OF_ANOTHER_COLUMN,),
                 **program) -> None:
        self.now = 100.0
        self.shown: list[tuple[MainMode, Path]] = []
        self.standalone = Standalone(
            tmp_path, clock=lambda: self.now,
            playlist=Playlist(items, loop="action"), cannot_decode=cannot_decode, **program)
        self.genau_is_left_to(genaus_own)
        self.standalone.tell_genau(osr2, LOCK_OFF)
        self.pass_by()

    def genau_is_left_to(self, flicks: Sequence[Path]) -> None:
        self.standalone.write_flicks(*(flick.stem for flick in flicks))
        self.standalone.send(RELOAD_FLICKS)

    @property
    def engine(self):
        return self.standalone.engine

    @property
    def decoded(self) -> list[Path]:
        return [flick for flick, _shown_part in self.standalone.decoded]

    @property
    def up(self) -> tuple[MainMode, Path]:
        return self.shown[-1]

    def pass_by(self, seconds: float = 0.2) -> None:
        for _ in range(round(seconds / 0.05)):
            self.now += 0.05
            self.standalone.funestra.tick(viewport=VIEWPORT)
            shown = self._shown_now()
            if self.shown[-1:] != [shown]:
                self.shown.append(shown)

    def _shown_now(self) -> tuple[MainMode, Path]:
        funestra = self.standalone.funestra
        if funestra.showing == MainMode.GENAU:
            return MainMode.GENAU, funestra.runs_here.front.own_frame().flick
        return MainMode.KINO, self.engine.on_screen

    def status_says(self) -> tuple[str, str]:
        said = dict(line.split("=", 1) for line in
                    self.standalone.status.read_text(encoding="utf-8").splitlines())
        return said[SHOWN_BY], said[ON_SCREEN]

    def kinos_item_ends(self) -> None:
        self.engine.run_out()
        self.pass_by()

    def press(self, *items: PlaylistItem) -> None:
        self.standalone.send(*(play_file(item) for item in items))
        self.pass_by()

    def reach_the_flick(self) -> None:
        self.kinos_item_ends()
        self.kinos_item_ends()
        assert self.up == FLICK_UP


@pytest.fixture(params=[OSR2_OFF, OSR2_ON], ids=["osr2 off", "osr2 on"])
def column(tmp_path, request) -> LoopedColumn:
    return LoopedColumn(tmp_path, request.param)


def _as_shown(shown: list[tuple[MainMode, Path]]) -> list[Path]:
    return [path for at, (_who, path) in enumerate(shown) if at == 0 or shown[at - 1][1] != path]


def test_when_the_video_ends_genau_shows_the_flick_listed_after_it(column):
    column.kinos_item_ends()

    column.kinos_item_ends()

    assert column.up == FLICK_UP


def test_the_flick_plays_genaus_own_seconds_and_gives_way_to_the_image(column):
    column.reach_the_flick()

    column.pass_by(A_FLICKS_SECONDS - 1)
    before_its_time = column.up
    column.pass_by(1.5)

    assert (before_its_time, column.up) == (FLICK_UP, IMAGE_UP)


def test_the_column_goes_round_and_round_and_shows_nothing_else(column):
    for _ in range(3):
        column.reach_the_flick()
        column.pass_by(A_FLICKS_SECONDS + 0.5)

    assert _as_shown(column.shown) == [IMAGE, VIDEO, FLICK] * 3 + [IMAGE]


def test_the_flick_giving_way_by_itself_is_no_step_that_he_asked_for(column):
    column.reach_the_flick()
    asked_before = column.standalone.funestra.playback.asked_load

    column.pass_by(A_FLICKS_SECONDS + 0.5)
    gave_way = column.up, column.standalone.funestra.playback.asked_load
    column.standalone.send(NEXT)
    column.pass_by()

    assert gave_way == (IMAGE_UP, asked_before)
    assert column.standalone.funestra.playback.asked_load != asked_before


def test_an_item_he_pressed_that_the_list_lacks_is_no_step_that_he_asked_for(column):
    asked_before = column.standalone.funestra.playback.asked_load

    column.press(PlaylistItem(ELSEWHERE))

    assert (column.up, column.standalone.funestra.playback.asked_load) == (
        (MainMode.KINO, ELSEWHERE), asked_before)


def test_each_time_round_the_flick_plays_its_whole_seconds(column):
    column.reach_the_flick()
    column.pass_by(A_FLICKS_SECONDS + 0.5)

    column.reach_the_flick()
    column.pass_by(A_FLICKS_SECONDS - 1)

    assert column.up == FLICK_UP


def test_kino_keeps_the_screen_until_the_flick_is_scaled_for_the_window_and_no_pass_scales_it(
        tmp_path, monkeypatch):
    scaled: list[tuple[int, int]] = []
    real = flick_overlay.scaled_bgra
    monkeypatch.setattr(flick_overlay, "scaled_bgra",
                        lambda frame, size: scaled.append(size) or real(frame, size))
    off_the_loop = ScalesOnHeldThreads()
    column = LoopedColumn(tmp_path, off_the_loop=off_the_loop)
    column.kinos_item_ends()
    column.kinos_item_ends()
    unscaled = (column.up[0], column.standalone.genaus_frame_is_up, list(scaled))

    off_the_loop.threads.do()
    column.pass_by()

    assert unscaled == (MainMode.KINO, False, [])
    assert (column.up, column.standalone.genaus_frame_is_up) == (FLICK_UP, True)
    assert len(scaled) == 1


def test_the_flick_after_the_one_on_screen_is_scaled_while_that_one_plays(tmp_path):
    off_the_loop = ScalesOnHeldThreads()
    column = LoopedColumn(tmp_path, off_the_loop=off_the_loop, items=[
        PlaylistItem(FLICK, in_genau=True), PlaylistItem(SECOND_FLICK, in_genau=True)])
    column.pass_by()
    off_the_loop.threads.do()
    column.pass_by()
    off_the_loop.threads.do()

    column.pass_by(A_FLICKS_SECONDS + 0.5)

    assert column.up == (MainMode.GENAU, SECOND_FLICK)
    assert off_the_loop.threads.jobs == []


def test_genaus_frame_stays_up_until_kinos_next_item_shows(column):
    column.reach_the_flick()
    column.engine.opening_takes_a_while = True

    column.pass_by(A_FLICKS_SECONDS + 0.5)
    while_it_opens = column.up
    column.engine.opening = False
    column.pass_by()

    assert (while_it_opens, column.up) == (FLICK_UP, IMAGE_UP)


def test_the_video_pressed_while_the_flick_plays_shows_and_the_loop_goes_on_from_there(column):
    column.reach_the_flick()

    column.press(PlaylistItem(VIDEO))
    pressed = column.up
    column.kinos_item_ends()

    assert (pressed, column.up) == (VIDEO_UP, FLICK_UP)


@pytest.mark.parametrize(("pressed", "lands_on"), [
    ((PlaylistItem(FLICK, in_genau=True), PlaylistItem(VIDEO)), VIDEO_UP),
    ((PlaylistItem(VIDEO), PlaylistItem(FLICK, in_genau=True)), FLICK_UP)])
def test_the_last_of_two_items_pressed_at_once_is_the_one_that_shows(column, pressed, lands_on):
    column.press(*pressed)

    assert column.up == lands_on


def test_a_pause_as_kinos_next_item_opens_holds_that_item_until_it_is_let_go(column):
    column.reach_the_flick()
    column.engine.opening_takes_a_while = True
    column.pass_by(A_FLICKS_SECONDS + 0.5)

    column.standalone.funestra.playback.set_paused(True)
    column.engine.opening = False
    column.pass_by()
    paused = column.up, column.engine.paused
    column.standalone.funestra.playback.set_paused(False)

    assert (paused, column.engine.paused) == ((IMAGE_UP, True), False)


def test_the_list_rewritten_without_the_flick_on_screen_goes_on_in_kino(column):
    column.reach_the_flick()

    write_playlist(column.standalone.playlist, [PlaylistItem(IMAGE), PlaylistItem(VIDEO)])
    column.pass_by()

    assert column.up[0] == MainMode.KINO


def test_the_flicks_time_running_out_as_a_pressed_item_opens_moves_nothing_on(column):
    column.reach_the_flick()
    column.pass_by(A_FLICKS_SECONDS - 1)
    column.engine.opening_takes_a_while = True

    column.press(PlaylistItem(VIDEO))
    column.pass_by(2)
    column.engine.opening = False
    column.pass_by()

    assert column.up == VIDEO_UP


def test_the_flick_opened_while_the_loop_is_on_the_image_plays_and_the_loop_goes_on_from_it(column):
    column.press(PlaylistItem(FLICK, in_genau=True))
    opened = column.up

    column.pass_by(A_FLICKS_SECONDS + 0.5)

    assert (opened, column.up, _as_shown(column.shown)) == (FLICK_UP, IMAGE_UP, [IMAGE, FLICK, IMAGE])


def test_a_lock_on_the_flick_holds_it_until_it_is_let_go(column):
    column.reach_the_flick()
    column.standalone.tell_genau(LOCK_ON)

    column.pass_by(3 * A_FLICKS_SECONDS)
    locked = column.up
    column.standalone.tell_genau(LOCK_OFF)
    column.pass_by(A_FLICKS_SECONDS + 0.5)

    assert (locked, column.up) == (FLICK_UP, IMAGE_UP)


def test_a_lock_on_the_flick_is_let_go_on_the_video_and_the_loop_goes_round_again(column):
    column.reach_the_flick()
    column.standalone.tell_genau(LOCK_ON)
    column.press(PlaylistItem(VIDEO))

    column.standalone.send(LOCK_OFF)
    column.kinos_item_ends()
    column.pass_by(A_FLICKS_SECONDS + 0.5)

    assert column.up == IMAGE_UP


def test_a_lock_on_the_video_holds_the_flick_stepped_to_until_it_is_let_go(column):
    column.kinos_item_ends()
    column.standalone.send(LOCK_ON, NEXT)

    column.pass_by(3 * A_FLICKS_SECONDS)
    locked = column.up
    column.standalone.tell_genau(LOCK_OFF)
    column.pass_by(A_FLICKS_SECONDS + 0.5)

    assert (locked, column.up) == (FLICK_UP, IMAGE_UP)


def test_a_video_pressed_during_a_locked_flick_shows_at_once(column):
    column.reach_the_flick()
    column.standalone.tell_genau(LOCK_ON)

    column.press(PlaylistItem(VIDEO))

    assert column.up == VIDEO_UP


@pytest.mark.parametrize(("step", "lands_on"), [(NEXT, IMAGE_UP), (PREV, VIDEO_UP)])
def test_a_step_from_the_flick_goes_along_the_list_whoever_is_asked(column, step, lands_on):
    column.reach_the_flick()
    column.standalone.send(step)
    column.pass_by()
    asked_of_the_funestra = column.up

    column.press(PlaylistItem(FLICK, in_genau=True))
    column.standalone.tell_genau(step)
    column.pass_by()

    assert (asked_of_the_funestra, column.up) == (lands_on, lands_on)


def test_a_step_from_the_video_reaches_the_flick(column):
    column.kinos_item_ends()

    column.standalone.send(NEXT)
    column.pass_by()

    assert column.up == FLICK_UP


def test_the_flick_is_decoded_from_the_moment_the_list_holds_it_and_not_first_when_its_turn_is_near(column):
    assert column.up == IMAGE_UP
    assert FLICK in column.decoded


class _Margins(ZoomsNothing):
    def __init__(self) -> None:
        self.waited_on: list[Path] = []
        self.behind_him: list[Path] = []

    def shown_part_now(self, video: Path) -> None:
        self.waited_on.append(video)

    def measure_later(self, video: Path) -> None:
        self.behind_him.append(video)


def test_the_list_s_flicks_further_on_have_their_margins_measured_behind_him(tmp_path):
    margins = _Margins()
    column = LoopedColumn(tmp_path, zoom=margins, items=[
        *AN_IMAGE_ITS_VIDEO_AND_ITS_FLICK, PlaylistItem(SECOND_FLICK, in_genau=True)])
    of_the_first_list = list(margins.behind_him)

    write_playlist(column.standalone.playlist, Playlist([
        *AN_IMAGE_ITS_VIDEO_AND_ITS_FLICK, PlaylistItem(FLICK_OF_ANOTHER_COLUMN, in_genau=True)],
        loop="action"))
    column.pass_by()

    assert FLICK in margins.waited_on
    assert of_the_first_list == [SECOND_FLICK]
    assert margins.behind_him == [SECOND_FLICK, FLICK_OF_ANOTHER_COLUMN]


def test_a_second_flick_is_decoded_while_the_first_still_plays(tmp_path):
    column = LoopedColumn(tmp_path, items=[PlaylistItem(FLICK, in_genau=True),
                                           PlaylistItem(SECOND_FLICK, in_genau=True)])

    column.pass_by()
    decoded_during_the_first = SECOND_FLICK in column.decoded
    column.pass_by(A_FLICKS_SECONDS + 0.5)

    assert decoded_during_the_first
    assert column.up == (MainMode.GENAU, SECOND_FLICK)


@pytest.mark.parametrize("told", ["SHUFFLE", "LATEST"])
def test_genaus_own_flicks_lined_up_anew_during_the_flick_leave_it_on_screen(column, told):
    column.reach_the_flick()

    column.standalone.tell_genau(told)
    column.standalone.send(RELOAD_FLICKS)
    column.pass_by()

    assert column.up == FLICK_UP


def test_genaus_own_flicks_filtered_down_to_none_during_the_flick_lock_nothing(column):
    column.reach_the_flick()

    column.genau_is_left_to([])
    column.pass_by(A_FLICKS_SECONDS + 0.5)

    assert column.up == IMAGE_UP


def test_genau_started_with_no_flicks_of_its_own_plays_the_lists_and_takes_its_own_later(tmp_path):
    column = LoopedColumn(tmp_path, genaus_own=[])
    column.reach_the_flick()

    column.genau_is_left_to([FLICK_OF_ANOTHER_COLUMN])
    column.pass_by(A_FLICKS_SECONDS + 0.5)
    went_on_to = column.up
    column.standalone.send(show_genau(), NEXT)
    column.pass_by()

    assert (went_on_to, column.up[0]) == (IMAGE_UP, MainMode.GENAU)


def test_a_flick_asked_for_by_name_comes_up_in_a_genau_with_no_flicks_of_its_own(tmp_path):
    column = LoopedColumn(tmp_path, genaus_own=[])

    column.standalone.send(show_genau(SECOND_FLICK))
    column.pass_by()

    assert column.up == (MainMode.GENAU, SECOND_FLICK)


def test_a_flick_genau_cannot_decode_is_played_once_by_kino(tmp_path):
    column = LoopedColumn(tmp_path, cannot_decode=[FLICK])
    column.kinos_item_ends()
    column.kinos_item_ends()
    played_by_kino = column.up

    column.kinos_item_ends()

    assert (played_by_kino, column.up) == ((MainMode.KINO, FLICK), IMAGE_UP)


def test_the_second_of_two_flicks_that_genau_cannot_decode_is_played_once_by_kino(tmp_path):
    column = LoopedColumn(tmp_path, cannot_decode=[SECOND_FLICK],
                          items=[PlaylistItem(IMAGE), PlaylistItem(FLICK, in_genau=True),
                                 PlaylistItem(SECOND_FLICK, in_genau=True)])
    column.kinos_item_ends()

    column.pass_by(A_FLICKS_SECONDS + 0.5)
    played_by_kino, stands_still = column.up, column.engine.paused
    column.kinos_item_ends()

    assert (played_by_kino, stands_still, column.up) == (
        (MainMode.KINO, SECOND_FLICK), False, IMAGE_UP)


def test_kinos_video_stands_still_under_genau_and_plays_as_it_comes_back(column):
    column.reach_the_flick()
    under_genau = column.engine.paused

    column.press(PlaylistItem(VIDEO))

    assert (under_genau, column.engine.paused) == (True, False)


class TestGenauShownByItself:
    def test_it_goes_among_its_own_flicks_and_leaves_the_list_where_it_was(self, column):
        column.kinos_item_ends()

        column.standalone.send(show_genau(), NEXT)
        column.pass_by(3 * A_FLICKS_SECONDS)
        by_itself = column.up
        column.standalone.send(show(MainMode.KINO))
        column.pass_by()

        assert (by_itself[0], column.up) == (MainMode.GENAU, VIDEO_UP)

    def test_it_keeps_the_flick_the_list_had_reached_and_then_moves_on_to_its_own(self, column):
        column.reach_the_flick()

        column.standalone.send(show_genau())
        column.pass_by()
        as_it_was = column.up
        column.pass_by(A_FLICKS_SECONDS + 0.5)

        assert as_it_was == FLICK_UP
        assert column.up == (MainMode.GENAU, column.standalone.listed_flick(FLICK_OF_ANOTHER_COLUMN.stem))

    def test_a_flick_asked_for_by_name_comes_up_once_it_is_whole_and_no_other_is_seen(self, column):
        column.standalone.decodes.holding = True

        column.standalone.send(show_genau(SECOND_FLICK))
        column.pass_by()
        while_it_decodes = column.up
        column.standalone.decodes.release()
        column.pass_by()

        assert (while_it_decodes, column.shown) == (
            IMAGE_UP, [IMAGE_UP, (MainMode.GENAU, SECOND_FLICK)])

    def test_a_flick_asked_for_by_name_that_genau_cannot_decode_leaves_kino_playing_the_list(
            self, tmp_path):
        column = LoopedColumn(tmp_path, cannot_decode=[SECOND_FLICK])

        column.standalone.send(show_genau(SECOND_FLICK))
        column.pass_by()
        asked = column.up
        column.kinos_item_ends()

        assert (asked, column.up) == (IMAGE_UP, VIDEO_UP)

    def test_a_flick_asked_for_by_name_that_genau_cannot_decode_leaves_the_lists_flick_playing(
            self, tmp_path):
        column = LoopedColumn(tmp_path, cannot_decode=[SECOND_FLICK])
        column.reach_the_flick()

        column.standalone.send(show_genau(SECOND_FLICK))
        column.pass_by()
        asked = column.up, column.status_says()
        column.pass_by(A_FLICKS_SECONDS + 0.5)

        assert (asked, column.up) == ((FLICK_UP, ("genau", str(FLICK))), IMAGE_UP)

    def test_a_flick_of_the_list_asked_for_by_name_is_that_item_of_the_list_and_the_list_goes_on(
            self, column):
        column.standalone.send(show_genau(FLICK))
        column.pass_by()
        asked = column.up
        column.pass_by(A_FLICKS_SECONDS + 0.5)

        assert (asked, column.up) == (FLICK_UP, IMAGE_UP)

    def test_its_own_next_flick_is_scaled_while_the_one_before_it_plays(self, tmp_path):
        off_the_loop = ScalesOnHeldThreads()
        column = LoopedColumn(tmp_path, off_the_loop=off_the_loop,
                              genaus_own=(FLICK_OF_ANOTHER_COLUMN, SECOND_FLICK))
        column.standalone.send(show_genau())
        column.pass_by()
        off_the_loop.threads.do()
        column.pass_by()
        overlays = column.engine.overlays
        first = column.up, overlays[FIRST_TILE_OVERLAY_ID]

        column.pass_by(A_FLICKS_SECONDS + 0.5)

        assert column.up != first[0]
        assert overlays[FIRST_TILE_OVERLAY_ID] is not first[1]

    def test_the_status_says_genau_shows_even_with_nothing_in_the_list(self, tmp_path):
        column = LoopedColumn(tmp_path, items=[])

        column.standalone.send(show_genau(FLICK))
        column.pass_by()

        assert column.status_says() == ("genau", str(FLICK))

    def test_the_status_says_the_flick_on_screen_and_not_the_item_the_list_waits_on(self, column):
        column.standalone.send(show_genau(SECOND_FLICK))
        column.pass_by()

        assert column.status_says() == ("genau", str(SECOND_FLICK))

    def test_an_item_played_from_the_list_ends_it(self, column):
        column.standalone.send(show_genau())

        column.press(PlaylistItem(VIDEO))
        column.kinos_item_ends()

        assert column.up == FLICK_UP


def test_kino_asked_for_during_the_flick_goes_on_to_the_next_item_kino_plays(column):
    column.reach_the_flick()

    column.standalone.send(show(MainMode.KINO))
    column.pass_by()

    assert column.up == IMAGE_UP


def test_the_status_says_at_once_what_is_on_screen_and_which_of_the_two_plays_it(column):
    column.kinos_item_ends()
    of_the_video = column.status_says()

    column.kinos_item_ends()
    of_the_flick = column.status_says()

    assert (of_the_video, of_the_flick) == (("kino", str(VIDEO)), ("genau", str(FLICK)))
