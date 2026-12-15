from __future__ import annotations

import json

import pytest
from app_support.osr2_device import Osr2Mode, Osr2Trouble

from funestra.modes import (
    LengthMode,
    MainMode,
    MessageLevel,
    Osr2State,
    SatellitesMode,
    device_is_on,
    read_mode,
)

_WIRE_WORDS = {
    MainMode: {"kino", "genau"},
    SatellitesMode: {"kino", "origenerator"},
    Osr2State: {"off", "auto", "funscript", "robot_hand", "unplugged", "no_answer"},
    LengthMode: {"mixed", "clips", "full", "none"},
    MessageLevel: {"warning", "notice", "favorite", "error"},
}


@pytest.mark.parametrize("enum", list(_WIRE_WORDS))
def test_each_entry_is_spelled_as_its_word_on_the_wire(enum):
    assert {entry.value for entry in enum} == _WIRE_WORDS[enum]


@pytest.mark.parametrize("enum", list(_WIRE_WORDS))
def test_an_entry_is_its_wire_word_wherever_a_string_is_wanted(enum):
    for entry in enum:
        assert entry == entry.value
        assert json.dumps(entry) == json.dumps(entry.value)


def test_read_mode_gives_the_entry_a_known_word_names():
    assert read_mode(MainMode, "genau", MainMode.KINO) is MainMode.GENAU


@pytest.mark.parametrize("raw", ["", "hybrid", None, 3, "KINO", "video"])
def test_read_mode_answers_the_default_for_a_word_it_does_not_know_since_the_two_sides_of_the_file_are_not_always_the_same_age(raw):
    assert read_mode(MainMode, raw, MainMode.KINO) is MainMode.KINO


def test_read_mode_answers_none_for_a_reader_whose_default_is_no_mode_at_all_as_a_length_modes_is():
    assert read_mode(LengthMode, "", None) is None
    assert read_mode(LengthMode, "every", None) is None
    assert read_mode(LengthMode, "clips", None) is LengthMode.CLIPS


def test_read_mode_hands_an_entry_straight_back():
    assert read_mode(SatellitesMode, SatellitesMode.ORIGENERATOR, SatellitesMode.KINO) is (
        SatellitesMode.ORIGENERATOR)


class TestWhatHasTheOsr2:
    @pytest.mark.parametrize("funscript_driving", [False, True])
    def test_a_switched_off_device_is_off_whatever_would_drive_it(self, funscript_driving):
        assert Osr2State.of(Osr2Mode.OFF, funscript_driving=funscript_driving) is Osr2State.OFF

    @pytest.mark.parametrize("funscript_driving", [False, True])
    def test_one_running_its_own_auto_mode_is_auto_whatever_would_drive_it(self, funscript_driving):
        assert Osr2State.of(Osr2Mode.AUTO, funscript_driving=funscript_driving) is Osr2State.AUTO

    def test_one_taking_commands_is_the_funscripts_while_one_drives(self):
        assert Osr2State.of(Osr2Mode.CONTROLLED, funscript_driving=True) is Osr2State.FUNSCRIPT

    def test_and_the_robot_hands_otherwise(self):
        assert Osr2State.of(Osr2Mode.CONTROLLED, funscript_driving=False) is Osr2State.ROBOT_HAND

    def test_an_osr2_the_broker_cannot_find_is_unplugged(self):
        assert Osr2State.of(Osr2Mode.OFF, funscript_driving=True,
                            trouble=Osr2Trouble.NOT_FOUND) is Osr2State.UNPLUGGED

    def test_one_driven_for_minutes_without_a_word_back_has_no_answer(self):
        assert Osr2State.of(Osr2Mode.OFF, funscript_driving=True,
                            trouble=Osr2Trouble.NOT_ANSWERING) is Osr2State.NO_ANSWER


@pytest.mark.parametrize(("device", "on"), [
    (Osr2Mode.OFF, False), (Osr2Mode.AUTO, True), (Osr2Mode.CONTROLLED, True)])
def test_the_device_is_on_in_every_mode_but_off(device, on):
    assert device_is_on(device) is on
