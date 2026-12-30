from __future__ import annotations

from funestra.satellite_hud import HudCell, HudModel, wearing_the_map_of

IMAGE, VIDEO, FLICK = "C:/made/up/image one.png", "C:/made/up/video one.mp4", "C:/made/up/flick one.mp4"
THE_COLUMN = HudModel(funestra="main", item_name="kinos own", corner=HudCell(path=IMAGE),
                      actions=(HudCell(path=VIDEO), HudCell(path=FLICK)), action_count=3,
                      active_loop="action")
GENAUS = HudModel(funestra="main", item_name="genaus own")


def test_genaus_hud_wears_the_column_with_the_flick_on_screen_lit():
    worn = wearing_the_map_of(THE_COLUMN, GENAUS, FLICK)

    assert (worn.corner, worn.actions, worn.playing, worn.active_loop, worn.item_name) == (
        THE_COLUMN.corner, THE_COLUMN.actions, ("action", 1), "action", "genaus own")


def test_the_source_image_on_screen_lights_the_corner():
    assert wearing_the_map_of(THE_COLUMN, GENAUS, IMAGE).playing == ("corner", 0)


def test_genaus_hud_wears_no_map_that_does_not_hold_what_is_on_screen():
    assert wearing_the_map_of(THE_COLUMN, GENAUS, "C:/made/up/another.mp4") == GENAUS
    assert wearing_the_map_of(None, GENAUS, FLICK) == GENAUS
