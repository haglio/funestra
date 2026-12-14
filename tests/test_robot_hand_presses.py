from __future__ import annotations

import pytest

from funestra.genau_controls import CONTROLS
from funestra.robot_hand_presses import ROBOT_HAND_LEVELS, ROBOT_HAND_PRESSES, genau_line


@pytest.mark.parametrize(("press", "line"), [
    ("robot_hand_speed_up", "SPEED_UP"),
    ("robot_hand_amplitude_down", "AMPLITUDE_DOWN"),
    ("robot_hand_center_up", "CENTER_UP"),
    ("robot_hand_cycle_shape_prev", "CYCLE_SHAPE_PREV"),
    ("robot_hand_learned_on", "LEARNED_ON"),
    ("robot_hand_off", "ROBOT_HAND_OFF"),
])
def test_a_robot_hand_press_is_the_genau_verb_that_does_it(press, line):
    assert genau_line(press) == line


@pytest.mark.parametrize(("press", "line"), [
    ("robot_hand_amp_40", "AMP 40"),
    ("robot_hand_center_0", "CENTER 0"),
    ("robot_hand_speed_75", "SPEED 75"),
])
def test_a_press_naming_a_level_sets_the_bar_to_it(press, line):
    assert genau_line(press) == line


@pytest.mark.parametrize("press", ["", "genau_next_flick", "robot_hand_amp_", "robot_hand_tilt_40",
                                   "robot_hand_amp_loud"])
def test_any_other_press_is_no_robot_hand_press(press):
    assert genau_line(press) is None


def test_every_verb_a_press_sends_is_one_genau_answers():
    answered = {verb.spelling for control in CONTROLS for verb in control.verbs}

    assert set(ROBOT_HAND_PRESSES.values()) | set(ROBOT_HAND_LEVELS.values()) <= answered
