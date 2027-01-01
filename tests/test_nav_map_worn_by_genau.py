from __future__ import annotations

from dataclasses import replace

from funestra.satellite_hud import HudCell, HudModel, wearing_the_map_of

IMAGE, VIDEO, FLICK = "C:/made/up/image one.png", "C:/made/up/video one.mp4", "C:/made/up/flick one.mp4"
THE_COLUMN = HudModel(funestra="main", item_name="kinos own", corner=HudCell(path=IMAGE),
                      actions=(HudCell(path=VIDEO), HudCell(path=FLICK)), action_count=3,
                      active_loop="action")
GENAUS = HudModel(funestra="main", item_name="genaus own")


def test_genaus_hud_wears_the_column_with_the_flick_on_screen_lit():
    worn = wearing_the_map_of(THE_COLUMN, GENAUS, FLICK, coming=IMAGE)

    assert (worn.corner, worn.actions, worn.playing, worn.active_loop, worn.item_name) == (
        THE_COLUMN.corner, THE_COLUMN.actions, ("action", 1), "action", "genaus own")


def test_the_source_image_on_screen_lights_the_corner():
    assert wearing_the_map_of(THE_COLUMN, GENAUS, IMAGE, coming=VIDEO).playing == ("corner", 0)


def test_genaus_hud_wears_no_map_that_does_not_hold_what_is_on_screen():
    assert wearing_the_map_of(THE_COLUMN, GENAUS, "C:/made/up/another.mp4", coming=IMAGE) == GENAUS
    assert wearing_the_map_of(None, GENAUS, FLICK, coming=IMAGE) == GENAUS


def test_the_item_a_looped_column_comes_to_next_is_marked_next_up():
    worn = wearing_the_map_of(THE_COLUMN, GENAUS, FLICK, coming=IMAGE.upper())

    assert (worn.next_up, worn.next_up_waits) == (HudCell(path=IMAGE), False)


def test_a_column_that_loops_nothing_leaves_next_up_as_genau_says_it():
    genaus = replace(GENAUS, next_up=HudCell(path=VIDEO))

    worn = wearing_the_map_of(replace(THE_COLUMN, active_loop=""), genaus, FLICK, coming=IMAGE)

    assert worn.next_up == HudCell(path=VIDEO)
