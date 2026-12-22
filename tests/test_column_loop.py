from __future__ import annotations

from funestra.column_loop import ColumnLoop, MainScreen, main_screen, nav_map_around
from funestra.genau_status import GenauStatus
from funestra.satellite_hud import HudCell, HudModel
from funestra.status import FunestraStatus

IMAGE, VIDEO, FLICK = "C:/made/up/image one.png", "C:/made/up/video one.mp4", "C:/made/up/flick one.mp4"
_MAP = HudModel(funestra="main", corner=HudCell(path=IMAGE),
                actions=(HudCell(path=VIDEO), HudCell(path=FLICK)), action_count=2)


def _asked() -> tuple[list[str], callable]:
    asked: list[str] = []
    return asked, asked.append


def test_the_loop_pressed_on_an_item_of_the_column_starts_from_it():
    assert ColumnLoop().pressed(_MAP, VIDEO) == ColumnLoop(at=VIDEO)


def test_the_loop_pressed_again_stops_it():
    assert ColumnLoop().pressed(_MAP, VIDEO).pressed(_MAP, VIDEO) == ColumnLoop()


def test_the_loop_pressed_on_anything_off_the_column_is_none_of_the_columns():
    assert ColumnLoop().pressed(_MAP, "C:/made/up/kinos own.mp4") is None


def test_the_loop_knows_a_file_by_its_windows_name_whatever_its_capitals():
    assert ColumnLoop().pressed(_MAP, VIDEO.upper()) == ColumnLoop(at=VIDEO.upper())


def test_once_the_item_moves_on_by_itself_the_loop_plays_the_next_one_down():
    asked, ask = _asked()

    loop = ColumnLoop(at=VIDEO, arrived=True).moves_on(_MAP, MainScreen("C:/made/up/kinos own.mp4"), ask)

    assert (asked, loop) == ([FLICK], ColumnLoop(at=FLICK, arrived=False))


def test_the_loop_goes_round_from_the_last_item_to_the_source_image():
    asked, ask = _asked()

    ColumnLoop(at=FLICK, arrived=True).moves_on(_MAP, MainScreen("C:/made/up/another flick.mp4"), ask)

    assert asked == [IMAGE]


def test_the_loop_waits_for_the_item_it_played_to_come_up_before_moving_on_again():
    asked, ask = _asked()

    waiting = ColumnLoop(at=FLICK).moves_on(_MAP, MainScreen(VIDEO), ask)
    arrived = waiting.moves_on(_MAP, MainScreen(FLICK), ask)

    assert (asked, waiting.arrived, arrived.arrived) == ([], False, True)


def test_a_loop_that_is_off_plays_nothing():
    asked, ask = _asked()

    assert (ColumnLoop().moves_on(_MAP, MainScreen(VIDEO), ask), asked) == (ColumnLoop(), [])


def test_the_nav_map_around_a_stroke_of_the_column_marks_the_stroke_playing():
    around = nav_map_around(_MAP, FLICK, looping=True)

    assert (around["corner"], around["actions"], around["playing"], around["active_loop"]) == (
        _MAP.corner, _MAP.actions, ("action", 1), "action")


def test_the_nav_map_around_the_source_image_marks_the_corner_playing():
    assert nav_map_around(_MAP, IMAGE, looping=False)["playing"] == ("corner", 0)


def test_there_is_no_nav_map_around_something_off_the_column():
    assert nav_map_around(_MAP, "C:/made/up/kinos own.mp4", looping=False) == {}
    assert nav_map_around(None, FLICK, looping=False) == {}


def test_the_loop_names_the_item_that_follows_the_one_in_hand_so_a_host_can_ready_it():
    assert ColumnLoop(at=VIDEO, arrived=True).following(_MAP) == FLICK
    assert ColumnLoop(at=FLICK, arrived=True).following(_MAP) == IMAGE
    assert ColumnLoop().following(_MAP) == ""


def test_the_loop_plays_the_next_item_just_before_the_one_in_hand_ends_so_nothing_else_shows():
    asked, ask = _asked()
    loop = ColumnLoop(at=VIDEO).moves_on(_MAP, MainScreen(VIDEO, left_s=5.0), ask)

    still = loop.moves_on(_MAP, MainScreen(VIDEO, left_s=1.0), ask)
    over = still.moves_on(_MAP, MainScreen(VIDEO, left_s=0.3), ask)

    assert (asked, still is loop, over) == ([FLICK], True, ColumnLoop(at=FLICK))


def test_the_look_that_finds_the_pressed_item_on_screen_only_marks_it_arrived():
    asked, ask = _asked()
    loop = ColumnLoop().pressed(_MAP, VIDEO).moves_on(_MAP, MainScreen(VIDEO, left_s=0.1), ask)

    assert (asked, loop) == ([], ColumnLoop(at=VIDEO, arrived=True))

    assert asked == []


def test_the_main_screen_is_read_off_kino_while_kino_shows_and_off_genau_otherwise():
    kino = FunestraStatus(video=VIDEO, left_ms=2500)
    genau = GenauStatus(flick=FLICK, left_ms=4000, locked=False)

    assert main_screen(kino_shows=True, kino=kino, genau=genau) == MainScreen(VIDEO, left_s=2.5)
    assert main_screen(kino_shows=False, kino=kino, genau=genau) == MainScreen(
        FLICK, left_s=4.0, in_genau=True)
    assert main_screen(kino_shows=True, kino=FunestraStatus(video=VIDEO), genau=genau).left_s is None
    assert main_screen(kino_shows=True, kino=FunestraStatus(video=VIDEO, locked=True), genau=genau).locked
    assert main_screen(kino_shows=False, kino=kino, genau=GenauStatus(flick=FLICK, locked=True)).locked


def test_a_flick_the_loop_has_up_is_held_so_genau_cannot_move_on_to_another_flick_by_itself():
    held: list[str] = []
    asked, ask = _asked()

    ColumnLoop(at=FLICK, arrived=True).moves_on(
        _MAP, MainScreen(FLICK, left_s=5.0, in_genau=True), ask, hold=lambda: held.append("held"))
    ColumnLoop(at=FLICK, arrived=True).moves_on(
        _MAP, MainScreen(FLICK, left_s=5.0), ask, hold=lambda: held.append("again"))
    ColumnLoop(at=FLICK, arrived=True).moves_on(
        _MAP, MainScreen(FLICK, left_s=5.0, locked=True, in_genau=True), ask,
        hold=lambda: held.append("already held"))

    assert (held, asked) == (["held"], [])


def _held_on_the_flick(log: list[str]) -> ColumnLoop:
    return ColumnLoop(at=FLICK, arrived=True).moves_on(
        _MAP, MainScreen(FLICK, left_s=5.0, in_genau=True), _asked()[1], hold=lambda: log.append("held"))


def test_genau_is_let_go_once_the_loop_has_left_the_flick_for_kino():
    log: list[str] = []
    _asked_now, ask = _asked()
    moved_on = _held_on_the_flick(log).moves_on(
        _MAP, MainScreen(FLICK, left_s=0.2, locked=True, in_genau=True), ask,
        let_go=lambda: log.append("let go"))
    still_in_genau = moved_on.moves_on(
        _MAP, MainScreen(FLICK, locked=True, in_genau=True), ask, let_go=lambda: log.append("let go"))

    in_kino = still_in_genau.moves_on(_MAP, MainScreen(IMAGE), ask, let_go=lambda: log.append("let go"))
    in_kino.moves_on(_MAP, MainScreen(IMAGE), ask, let_go=lambda: log.append("let go again"))

    assert log == ["held", "let go"]


def test_genau_is_let_go_when_the_loop_is_turned_off_while_it_holds_the_flick():
    log: list[str] = []

    stopped = _held_on_the_flick(log).pressed(_MAP, FLICK, let_go=lambda: log.append("let go"))

    assert (stopped, log) == (ColumnLoop(), ["held", "let go"])


def test_genau_is_let_go_when_the_loop_ends_while_it_holds_the_flick():
    log: list[str] = []

    ended = _held_on_the_flick(log).ended(let_go=lambda: log.append("let go"))
    ColumnLoop(at=VIDEO).ended(let_go=lambda: log.append("never held"))

    assert (ended, log) == (ColumnLoop(), ["held", "let go"])
