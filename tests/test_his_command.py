from __future__ import annotations

from shared_ui.message_shape import answering_his_command, is_answering_his_command

from funestra.his_command import (
    answered_as_told,
    marked_if_heard,
    tell_a_funestra,
    tell_funscripts_on,
    tell_the_max_intensity,
)


def test_a_verb_sent_while_his_spoken_command_is_answered_says_it_was_heard():
    with answering_his_command():
        assert marked_if_heard("PLAY_COMPILATION") == "PLAY_COMPILATION heard"


def test_a_verb_sent_for_a_press_goes_as_it_is():
    assert marked_if_heard("PLAY_COMPILATION") == "PLAY_COMPILATION"


def test_a_funestra_told_a_verb_for_his_spoken_command_reads_it_as_heard(tmp_path):
    channel = tmp_path / "cmd.txt"

    with answering_his_command():
        tell_a_funestra(channel, "PLAY_COMPILATION")
    tell_a_funestra(channel, "NEXT")

    assert channel.read_text(encoding="utf-8").splitlines() == ["PLAY_COMPILATION heard", "NEXT"]


def test_a_heard_verb_is_answered_as_his_command_without_the_word_that_marks_it():
    with answered_as_told("NEXT 12.5 heard") as command:
        assert (command, is_answering_his_command()) == ("NEXT 12.5", True)
    assert not is_answering_his_command()


def test_a_verb_with_no_mark_is_answered_as_a_press():
    with answered_as_told("NEXT 12.5") as command:
        assert (command, is_answering_his_command()) == ("NEXT 12.5", False)


def test_the_max_intensity_reaches_every_funestra_that_can_drive_the_osr2(tmp_path):
    channels = [tmp_path / "genau.txt", tmp_path / "satellite.txt"]

    with answering_his_command():
        tell_the_max_intensity(channels, 35)

    assert [c.read_text(encoding="utf-8").splitlines() for c in channels] == [
        ["SET_MAX_INTENSITY 35 heard"], ["SET_MAX_INTENSITY 35 heard"]]


def test_funscripts_on_or_off_reaches_every_funestra_that_plays_them(tmp_path):
    channels = [tmp_path / "main.txt", tmp_path / "satellite.txt"]

    tell_funscripts_on(channels, on=False)
    with answering_his_command():
        tell_funscripts_on(channels, on=True)

    assert [c.read_text(encoding="utf-8").splitlines() for c in channels] == [
        ["SET_FUNSCRIPTS_ON 0", "SET_FUNSCRIPTS_ON 1 heard"]] * 2
