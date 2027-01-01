from __future__ import annotations

from funestra.genau_controls import AMP, CENTER, CYCLE_SHAPE, LEARNED_ON, ROBOT_HAND_OFF, SPEED
from funestra.genau_status import GenauStatus
from funestra.osr2_visualizer import DriveHud
from funestra.robot_hand import WaveformShape
from funestra.robot_hand_settings import RobotHandSettings, lines_putting_back


def test_settings_a_genau_opens_on_need_no_line():
    assert lines_putting_back(RobotHandSettings()) == []


def test_each_bar_left_elsewhere_is_set_back():
    left = RobotHandSettings(speed=72, amplitude=40, center=35)

    assert lines_putting_back(left) == [f"{SPEED} 72", f"{AMP} 40", f"{CENTER} 35"]


def test_a_shape_is_cycled_to_from_the_one_genau_opens_on():
    shapes = list(WaveformShape)

    assert lines_putting_back(RobotHandSettings(waveform=shapes[3].value)) == [CYCLE_SHAPE] * 3


def test_a_shape_genau_does_not_know_is_left_alone():
    assert lines_putting_back(RobotHandSettings(waveform="made_up")) == []


def test_the_waveform_is_set_to_a_shape_the_robot_hand_has():
    assert RobotHandSettings().with_waveform(WaveformShape.TRIANGLE.value) == (
        RobotHandSettings(waveform=WaveformShape.TRIANGLE.value))


def test_a_waveform_the_robot_hand_does_not_have_leaves_the_settings_as_they_were():
    left = RobotHandSettings(waveform=WaveformShape.TRIANGLE.value)

    assert left.with_waveform("made_up") == left
    assert left.with_waveform(None) == left


def test_human_inspired_is_turned_back_on():
    assert lines_putting_back(RobotHandSettings(learned=True)) == [LEARNED_ON]


def test_a_robot_hand_left_off_stays_off_whether_or_not_it_was_human_inspired():
    assert lines_putting_back(RobotHandSettings(learned=True, off=True)) == [ROBOT_HAND_OFF]


def test_the_settings_are_heard_from_what_genau_draws_and_says():
    drive = DriveHud(speed=61, amplitude=30, center=44, shape=WaveformShape.SAWTOOTH.value)

    heard = RobotHandSettings(off=True).having_heard(
        drive, GenauStatus(learned_active=True, robot_hand_off=False))

    assert heard == RobotHandSettings(speed=61, amplitude=30, center=44,
                                      waveform=WaveformShape.SAWTOOTH.value, learned=True, off=False)


def test_what_genau_has_yet_to_draw_or_say_leaves_the_settings_as_they_were():
    left = RobotHandSettings(speed=72, learned=True, off=True)

    assert left.having_heard(None, None) == left
    assert left.having_heard(DriveHud(speed=61, amplitude=30, center=44, shape="sine"), None) == (
        RobotHandSettings(speed=61, amplitude=30, center=44, learned=True, off=True))
    assert left.having_heard(None, GenauStatus()) == RobotHandSettings(speed=72)
