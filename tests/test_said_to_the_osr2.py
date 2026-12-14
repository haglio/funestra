from __future__ import annotations

import pytest

from funestra.omnipause import ignored
from funestra.said_to_a_funestra import SAID_TO_A_FUNESTRA
from funestra.said_to_the_osr2 import (
    SAID_TO_THE_OSR2,
    WHILE_THE_ROBOT_HAND_IS_NOT_DRIVING,
    speed_steps_shown,
    speeds_shown,
)
from funestra.speeds_said import ASKED_FASTER, ASKED_SLOWER, SPEEDS_SAID, speed_percent


@pytest.mark.parametrize(("said", "verb"), [
    ("osr two speed up", ASKED_FASTER),
    ("o s r two slow down", ASKED_SLOWER),
    ("oh es are two speed down", ASKED_SLOWER),
    ("robot hand speed up", ASKED_FASTER),
    ("robot hand min speed", "speed_0"),
    ("osr two max speed", "speed_100"),
    ("robot hand speed seventy", "speed_70"),
])
def test_a_speed_said_with_the_osr2s_name_is_the_osr2s_speed(said, verb):
    assert SAID_TO_THE_OSR2[said] == verb


@pytest.mark.parametrize(("verb", "percent"), [
    ("speed_0", 0), ("speed_70", 70), (ASKED_FASTER, None), (ASKED_SLOWER, None)])
def test_a_speed_verb_says_the_percent_it_sets_if_it_sets_one(verb, percent):
    assert speed_percent(verb) == percent


def test_no_phrase_is_both_the_osr2s_speed_and_a_funestras():
    assert not set(SAID_TO_THE_OSR2) & set(SAID_TO_A_FUNESTRA)


def test_every_speed_a_funestra_hears_plainly_the_osr2_hears_after_its_name():
    for said, verb in SPEEDS_SAID.items():
        assert SAID_TO_A_FUNESTRA[said] == verb
        assert SAID_TO_THE_OSR2[f"robot hand {said}"] == verb


def test_a_speed_word_refused_says_why_and_what_was_said():
    assert ignored(WHILE_THE_ROBOT_HAND_IS_NOT_DRIVING, "faster") == (
        "ignored while the Robot Hand isn't driving the OSR2: faster")


def test_a_reference_shows_each_speed_the_osr2_can_be_set_to_under_both_its_names():
    assert speeds_shown() == ("OSR2 min speed", "OSR2 max speed", "OSR2 speed 0\u2013100",
                              "Robot Hand min speed", "Robot Hand max speed",
                              "Robot Hand speed 0\u2013100")


def test_a_reference_shows_each_speed_step_the_osr2_hears_under_both_its_names():
    assert speed_steps_shown() == ("OSR2 speed up", "OSR2 speed down", "OSR2 slow down",
                                   "Robot Hand speed up", "Robot Hand speed down",
                                   "Robot Hand slow down")
