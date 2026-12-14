from __future__ import annotations

import pytest

from funestra.said_to_a_funestra import SAID_TO_A_FUNESTRA
from funestra.said_to_either_app import (
    AMP,
    AMP_UP,
    CENTER,
    CENTER_DOWN,
    FUNSCRIPTS_OFF,
    FUNSCRIPTS_ON,
    FUNSCRIPTS_SAID,
    GENAU,
    HUMAN_INSPIRED_OFF,
    LOCK_FLICK,
    MIC_OFF,
    NEXT_FLICK,
    PARK,
    PAUSE,
    PLAY,
    PREVIOUS_FLICK,
    QUIT,
    REFERENCE,
    REFERENCE_CLOSE,
    RELIEF,
    SAID_TO_EITHER_APP,
    SAVE_FLICK,
    UNLOCK_FLICK,
    UNPARK,
    flick_seconds_said,
    flick_seconds_verb,
    level_said,
    level_verb,
    level_words_shown,
    said_in,
    said_to_genau,
)
from funestra.said_to_the_osr2 import SAID_TO_THE_OSR2


@pytest.mark.parametrize(("said", "verb"), [
    ("pause", PAUSE), ("omni pause", PAUSE),
    ("play", PLAY), ("resume", PLAY), ("un pause", PLAY), ("omni play", PLAY),
    ("stop", RELIEF), ("relief omni pause", RELIEF),
    ("quit", QUIT),
    ("help", REFERENCE), ("hot keys", REFERENCE), ("close voice commands", REFERENCE_CLOSE),
    ("mic off", MIC_OFF), ("voice off", MIC_OFF),
    ("park", PARK), ("park it", PARK), ("un park", UNPARK),
    ("osr two control off", PARK), ("o s r two control on", UNPARK),
    ("oh es are two control off", PARK),
    ("amp up", AMP_UP), ("center down", CENTER_DOWN),
    ("h i off", HUMAN_INSPIRED_OFF),
])
def test_a_phrase_either_app_hears_means_one_verb_in_both(said, verb):
    assert SAID_TO_EITHER_APP[said] == verb


@pytest.mark.parametrize(("said", "level"), [
    ("amp fifty", ("amp", 50)), ("center twenty", ("center", 20)),
    ("min amp", ("amp", 0)), ("max center", ("center", 100)),
])
def test_a_number_said_after_amp_or_center_sets_that_bar(said, level):
    assert level_said(SAID_TO_EITHER_APP[said]) == level


def test_a_verb_that_sets_no_bar_says_so():
    assert level_said(AMP_UP) is None


def test_the_words_for_the_funscript_button_are_kept_apart_for_an_app_that_answers_them():
    assert FUNSCRIPTS_SAID == {
        "fun scripts on": FUNSCRIPTS_ON, "fun script on": FUNSCRIPTS_ON,
        "fun scripts off": FUNSCRIPTS_OFF, "fun script off": FUNSCRIPTS_OFF,
    }
    assert not set(FUNSCRIPTS_SAID.values()) & set(SAID_TO_EITHER_APP.values())


@pytest.mark.parametrize("said", [SAID_TO_EITHER_APP, FUNSCRIPTS_SAID])
def test_no_phrase_is_also_said_to_a_funestra_or_the_osr2(said):
    assert not set(said) & (set(SAID_TO_A_FUNESTRA) | set(SAID_TO_THE_OSR2))


@pytest.mark.parametrize("said", ["genau", "go now", "genau mode", "go now mode"])
def test_every_way_genau_is_heard_goes_to_genau(said):
    assert SAID_TO_EITHER_APP[said] == GENAU


@pytest.mark.parametrize(("said", "verb"), [
    ("next twirl", NEXT_FLICK), ("previous twirl", PREVIOUS_FLICK),
    ("lock twirl", LOCK_FLICK), ("unlock twirl", UNLOCK_FLICK), ("save twirl", SAVE_FLICK),
    ("twirl seconds twenty five", flick_seconds_verb(25)),
    ("twirl seconds sixty", flick_seconds_verb(60)),
])
def test_genau_hears_its_words_with_the_word_a_flick_is_given(said, verb):
    assert said_to_genau("twirl")[said] == verb


def test_a_flick_seconds_verb_says_its_seconds():
    assert flick_seconds_said(flick_seconds_verb(12)) == 12
    assert flick_seconds_said(NEXT_FLICK) is None


@pytest.mark.parametrize("bar", [AMP, CENTER])
def test_the_words_a_reference_shows_for_a_level_are_ones_either_app_hears(bar):
    shown = level_words_shown(bar)

    assert shown == (f"min {bar}", f"max {bar}", f"{bar} 0–100")
    assert all(SAID_TO_EITHER_APP[words] == level_verb(bar, value)
               for words, value in ((shown[0], 0), (shown[1], 100)))


@pytest.mark.parametrize("said", ["genau mode", "animate as go now", "next genau"])
def test_a_phrase_with_genau_in_it_is_heard_as_german(said):
    assert said_in(said) == "de"


def test_a_phrase_without_genau_in_it_is_heard_in_no_language_of_its_own():
    assert said_in("kino mode") is None
