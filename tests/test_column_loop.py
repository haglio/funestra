from __future__ import annotations

from funestra.column_loop import ColumnLoop, nav_map_around
from funestra.satellite_hud import HudCell, HudModel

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

    loop = ColumnLoop(at=VIDEO, arrived=True).moves_on(_MAP, "C:/made/up/kinos own.mp4", ask)

    assert (asked, loop) == ([FLICK], ColumnLoop(at=FLICK, arrived=False))


def test_the_loop_goes_round_from_the_last_item_to_the_source_image():
    asked, ask = _asked()

    ColumnLoop(at=FLICK, arrived=True).moves_on(_MAP, "C:/made/up/another flick.mp4", ask)

    assert asked == [IMAGE]


def test_the_loop_waits_for_the_item_it_played_to_come_up_before_moving_on_again():
    asked, ask = _asked()

    waiting = ColumnLoop(at=FLICK).moves_on(_MAP, VIDEO, ask)
    arrived = waiting.moves_on(_MAP, FLICK, ask)

    assert (asked, waiting.arrived, arrived.arrived) == ([], False, True)


def test_a_loop_that_is_off_plays_nothing():
    asked, ask = _asked()

    assert (ColumnLoop().moves_on(_MAP, VIDEO, ask), asked) == (ColumnLoop(), [])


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
    loop = ColumnLoop(at=VIDEO).moves_on(_MAP, VIDEO, ask, left_s=5.0)

    still = loop.moves_on(_MAP, VIDEO, ask, left_s=1.0)
    over = still.moves_on(_MAP, VIDEO, ask, left_s=0.3)

    assert (asked, still is loop, over) == ([FLICK], True, ColumnLoop(at=FLICK))


def test_the_look_that_finds_the_pressed_item_on_screen_only_marks_it_arrived():
    asked, ask = _asked()
    loop = ColumnLoop().pressed(_MAP, VIDEO).moves_on(_MAP, VIDEO, ask, left_s=0.1)

    assert (asked, loop) == ([], ColumnLoop(at=VIDEO, arrived=True))

    assert asked == []
