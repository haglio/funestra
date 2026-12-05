from __future__ import annotations

import pytest

from funestra.said_to_a_funestra import SAID_TO_A_FUNESTRA
from funestra.said_to_the_osr2 import SAID_TO_THE_OSR2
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
