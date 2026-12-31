from __future__ import annotations

from itertools import pairwise

import pytest
from app_support.osr2_hold import PARK, RESUME, RETRACT

from funestra.main_hud import OSR2_DRIVING, OSR2_PARKED, OSR2_RETRACTED
from funestra.osr2_hold_asked import (
    Osr2Hold,
    ask_as_it_changes,
    ask_as_the_app_quits,
    ask_as_the_app_starts,
)

PLAYING = Osr2Hold(paused=False, control=OSR2_DRIVING)
PAUSED = Osr2Hold(paused=True, control=OSR2_DRIVING)
SWITCHED_OFF = Osr2Hold(paused=False, control=OSR2_PARKED)
SWITCHED_OFF_AND_PAUSED = Osr2Hold(paused=True, control=OSR2_PARKED)
RETRACTED = Osr2Hold(paused=False, control=OSR2_RETRACTED)
RETRACTED_AND_PAUSED = Osr2Hold(paused=True, control=OSR2_RETRACTED)


def _asked_through(*holds: Osr2Hold | None) -> list[str]:
    asked: list[str] = []
    for was, now in pairwise(holds):
        ask_as_it_changes(asked.append, was, now)
    return asked


def test_a_pause_parks_the_osr2_and_playing_again_hands_it_back():
    assert _asked_through(PLAYING, PAUSED, PLAYING) == [PARK, RESUME]


def test_switching_control_off_parks_the_osr2_and_on_again_hands_it_back():
    assert _asked_through(PLAYING, SWITCHED_OFF, PLAYING) == [PARK, RESUME]


def test_playing_again_with_control_off_keeps_the_osr2_parked():
    assert _asked_through(SWITCHED_OFF, SWITCHED_OFF_AND_PAUSED, SWITCHED_OFF) == [PARK, PARK]


def test_control_switched_on_under_a_pause_leaves_the_osr2_parked_until_play():
    assert _asked_through(SWITCHED_OFF_AND_PAUSED, PAUSED, PLAYING) == [PARK, RESUME]


def test_retracting_under_a_pause_retracts_it_and_playing_again_keeps_it_there():
    assert _asked_through(PLAYING, PAUSED, RETRACTED_AND_PAUSED, RETRACTED) == [PARK, RETRACT, RETRACT]


def test_nothing_is_asked_while_nothing_changes():
    assert _asked_through(PLAYING, PLAYING, PAUSED, PAUSED) == [PARK]


@pytest.mark.parametrize(("first", "asks"), [
    (PLAYING, RESUME), (PAUSED, PARK), (SWITCHED_OFF, PARK), (RETRACTED, RETRACT)])
def test_an_app_that_has_asked_nothing_yet_asks_for_the_hold_it_has(first, asks):
    assert _asked_through(None, first) == [asks]


@pytest.mark.parametrize(("control", "asks"), [
    (OSR2_DRIVING, PARK), (OSR2_PARKED, PARK), (OSR2_RETRACTED, RETRACT)])
def test_quitting_parks_the_osr2_unless_it_is_retracted(control, asks):
    asked: list[str] = []

    ask_as_the_app_quits(asked.append, control)

    assert asked == [asks]


def test_starting_parks_the_osr2():
    asked: list[str] = []

    ask_as_the_app_starts(asked.append)

    assert asked == [PARK]
