from __future__ import annotations

import pytest

from funestra.said_to_a_funestra import SAID_TO_A_FUNESTRA
from funestra.said_to_the_osr2 import SAID_TO_THE_OSR2, SPEED_DOWN, SPEED_UP, speed_percent


@pytest.mark.parametrize(("said", "verb"), [
    ("osr two speed up", SPEED_UP),
    ("o s r two slow down", SPEED_DOWN),
    ("oh es are two speed down", SPEED_DOWN),
    ("robot hand speed up", SPEED_UP),
    ("robot hand min speed", "speed_0"),
    ("osr two max speed", "speed_100"),
    ("robot hand speed seventy", "speed_70"),
])
def test_a_speed_said_with_the_osr2s_name_is_the_osr2s_speed(said, verb):
    assert SAID_TO_THE_OSR2[said] == verb


@pytest.mark.parametrize(("verb", "percent"), [
    ("speed_0", 0), ("speed_70", 70), (SPEED_UP, None), (SPEED_DOWN, None)])
def test_a_speed_verb_says_the_percent_it_sets_if_it_sets_one(verb, percent):
    assert speed_percent(verb) == percent


def test_no_phrase_is_both_the_osr2s_speed_and_a_funestras():
    assert not set(SAID_TO_THE_OSR2) & set(SAID_TO_A_FUNESTRA)
