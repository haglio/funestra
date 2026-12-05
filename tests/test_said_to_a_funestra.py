from __future__ import annotations

import pytest

from funestra.said_to_a_funestra import SAID_TO_A_FUNESTRA, SPEEDS_SET, aimed_at, missed


@pytest.mark.parametrize(("said", "verb"), [
    ("lock", "lock_on"),
    ("change seed", "cycle_seed"),
    ("loop off", "no_loop"),
    ("un mute", "unmute"),
    ("half speed", "speed_50"),
    ("minimize hud", "hud_minimize"),
    ("hud restore", "hud_restore"),
    ("move hud bottom left", "hud_lower_left"),
    ("jump to fun script", "funscript_jump"),
])
def test_a_phrase_said_to_a_funestra_names_the_verb_its_hud_presses(said, verb):
    assert SAID_TO_A_FUNESTRA[said] == verb


def test_a_phrase_aimed_at_a_funestra_names_it_first_or_last():
    assert aimed_at("portrait", "next") == ("portrait next", "next portrait")


@pytest.mark.parametrize(("said", "inner"), [
    ("minimize hud", "minimize portrait hud"),
    ("move hud top left", "move portrait hud top left"),
])
def test_a_hud_phrase_can_name_the_funestra_right_before_its_hud(said, inner):
    assert inner in aimed_at("portrait", said)


def test_a_phrase_starting_with_hud_names_the_funestra_only_first_or_last():
    assert aimed_at("landscape", "hud top left") == ("landscape hud top left",
                                                      "hud top left landscape")


def test_words_no_command_answers_are_shown_after_the_line_both_apps_show_for_a_miss():
    assert missed("put the kettle on") == "unrecognized voice command: put the kettle on"


@pytest.mark.parametrize(("said", "verb"), [
    ("speed up", "speed_up"),
    ("slow down", "speed_down"),
    ("speed down", "speed_down"),
    ("min speed", "speed_min"),
    ("max speed", "speed_max"),
    ("speed zero", "speed_0"),
    ("speed fifty", "speed_50"),
    ("speed one hundred", "speed_100"),
])
def test_a_speed_said_without_naming_the_osr2_is_a_funestras_playback_speed(said, verb):
    assert SAID_TO_A_FUNESTRA[said] == verb


def test_the_speeds_a_funestra_can_be_set_to_are_min_and_max_then_every_percent_said_once():
    assert SPEEDS_SET[:3] == ("speed_min", "speed_max", "speed_0")
    assert SPEEDS_SET[-1] == "speed_200"
    assert len(SPEEDS_SET) == len(set(SPEEDS_SET))
    assert {"speed_25", "speed_125", "speed_70"} <= set(SPEEDS_SET)


@pytest.mark.parametrize("said", ["trash", "trash video", "delete", "delete it"])
def test_every_way_trash_is_said_trashes_the_item(said):
    assert SAID_TO_A_FUNESTRA[said] == "trash"
