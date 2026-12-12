from __future__ import annotations

from funestra.hud_place import HudPlace
from funestra.hud_placement import HudCorner, HudEdge


def test_a_hud_starts_open_in_the_upper_left_corner_and_hangs_from_the_lower_edge():
    assert HudPlace() == HudPlace(corner=HudCorner.UPPER_LEFT, edge=HudEdge.LOWER, minimized=False)


def test_a_move_takes_the_hud_to_the_corner_that_way_and_leaves_it_as_minimized_as_it_was():
    place = HudPlace(corner=HudCorner.UPPER_LEFT, minimized=True)

    assert place.moved("down") == HudPlace(corner=HudCorner.LOWER_LEFT, minimized=True)


def test_in_the_headset_a_move_hangs_the_hud_from_the_edge_that_way_and_keeps_its_corner():
    place = HudPlace(corner=HudCorner.UPPER_RIGHT, edge=HudEdge.LOWER)

    assert place.moved("left", in_vr=True) == HudPlace(corner=HudCorner.UPPER_RIGHT, edge=HudEdge.LEFT)


def test_a_hud_put_in_a_corner_goes_there_as_minimized_as_it_was():
    place = HudPlace(minimized=True)

    assert place.put_in(HudCorner.LOWER_RIGHT) == HudPlace(
        corner=HudCorner.LOWER_RIGHT, minimized=True)


def test_in_the_headset_a_hud_put_in_a_lower_corner_hangs_from_the_lower_edge():
    place = HudPlace(edge=HudEdge.LEFT)

    assert place.put_in(HudCorner.LOWER_LEFT, in_vr=True) == HudPlace(edge=HudEdge.LOWER)
    assert place.put_in(HudCorner.UPPER_RIGHT, in_vr=True) == HudPlace(edge=HudEdge.UPPER)


def test_a_minimized_hud_opened_at_a_corner_is_open_there():
    place = HudPlace(minimized=True)

    assert place.opened_at("lower_right") == HudPlace(corner=HudCorner.LOWER_RIGHT)


def test_in_the_headset_a_minimized_hud_opened_at_an_edge_hangs_open_from_it():
    place = HudPlace(minimized=True)

    assert place.opened_at("left", in_vr=True) == HudPlace(edge=HudEdge.LEFT)


def test_opening_a_hud_at_a_word_that_names_no_place_there_leaves_it_minimized_where_it_was():
    place = HudPlace(corner=HudCorner.LOWER_LEFT, minimized=True)

    assert place.opened_at("sideways") == place
    assert place.opened_at("lower_right", in_vr=True) == place


def test_a_place_saved_reads_back_as_the_same_place():
    place = HudPlace(corner=HudCorner.LOWER_RIGHT, edge=HudEdge.RIGHT, minimized=True)

    assert HudPlace.restored(place.saved()) == place


def test_a_place_saved_without_a_part_or_with_one_nobody_knows_opens_where_a_hud_starts():
    assert HudPlace.restored({"corner": "lower_left"}) == HudPlace(corner=HudCorner.LOWER_LEFT)
    assert HudPlace.restored({"corner": "middle", "edge": None, "minimized": "perhaps"}) == HudPlace()


def test_a_place_saved_as_text_reads_back_minimized_where_it_was_written_one():
    assert HudPlace.restored({"corner": "upper_right", "edge": "left", "minimized": "1"}) == HudPlace(
        corner=HudCorner.UPPER_RIGHT, edge=HudEdge.LEFT, minimized=True)
    assert HudPlace.restored({"minimized": "0"}) == HudPlace()


def test_a_copy_of_the_place_told_each_fact_in_turn_matches_it_but_for_the_edge():
    place = HudPlace(corner=HudCorner.LOWER_RIGHT, edge=HudEdge.RIGHT, minimized=True)

    copy = HudPlace()
    for fact in place.facts():
        copy = copy.told(*fact.split("|"))

    assert place.facts() == ["hud_corner|lower_right", "hud_minimized|1"]
    assert copy == HudPlace(corner=HudCorner.LOWER_RIGHT, minimized=True)


def test_a_copy_told_a_corner_nobody_knows_or_a_fact_about_something_else_stays_where_it_was():
    copy = HudPlace(corner=HudCorner.LOWER_LEFT, minimized=True)

    assert copy.told("hud_corner", "middle") == copy
    assert copy.told("osr2", "0") == copy


def test_a_place_saved_under_names_of_its_own_reads_back_from_among_other_things():
    place = HudPlace(corner=HudCorner.LOWER_RIGHT, edge=HudEdge.RIGHT, minimized=True)

    saved = {"active": False, "minimized": False} | place.saved("hud_")

    assert saved["hud_minimized"] is True
    assert HudPlace.restored(saved, "hud_") == place
