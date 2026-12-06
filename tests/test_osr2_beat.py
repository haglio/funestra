from __future__ import annotations

from pathlib import Path

import pytest

from funestra.osr2_beat import (
    BEAT_TOLD_AGAIN_WITHIN_S,
    BeatTeller,
    FlickMoment,
    Osr2Beat,
    heard_beat,
    moment_the_beat_shows,
    publish_beat,
    the_beat_file,
    the_phase_showing,
)


def test_a_published_beat_is_heard_where_its_loop_has_got_to(tmp_path):
    beat_file = tmp_path / "osr2_beat.json"
    publish_beat(Osr2Beat(by="origenerator", phase=0.25, at=100.0, loop_seconds=2.0), beat_file)

    heard = heard_beat(beat_file, now=100.5)

    assert heard.by == "origenerator"
    assert heard.phase_at(100.5) == 0.5
    assert heard.phase_at(102.0) == 0.25


def test_a_beat_told_while_the_controls_are_paused_stands_still(tmp_path):
    beat_file = tmp_path / "osr2_beat.json"
    publish_beat(Osr2Beat(by="genau", phase=0.25, at=100.0, loop_seconds=0.0), beat_file)

    assert heard_beat(beat_file, now=100.5).phase_at(100.5) == 0.25


def test_no_beat_is_heard_where_none_was_published(tmp_path):
    assert heard_beat(tmp_path / "osr2_beat.json", now=100.0) is None


def test_a_beat_its_controls_stopped_telling_is_no_longer_heard(tmp_path):
    beat_file = tmp_path / "osr2_beat.json"
    publish_beat(Osr2Beat(by="genau", phase=0.0, at=100.0, loop_seconds=1.0), beat_file)

    assert heard_beat(beat_file, now=100.0 + BEAT_TOLD_AGAIN_WITHIN_S) is not None
    assert heard_beat(beat_file, now=100.1 + BEAT_TOLD_AGAIN_WITHIN_S) is None


class _Clock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def test_controls_tell_their_beat_only_when_the_last_told_beat_no_longer_says_where_they_are(tmp_path):
    beat_file, clock = tmp_path / "osr2_beat.json", _Clock(100.0)
    teller = BeatTeller("origenerator", beat_file, clock=clock)
    teller.tell(0.0, loop_seconds=2.0)

    clock.now = 100.2
    teller.tell(0.1, loop_seconds=2.0)
    assert heard_beat(beat_file, now=clock.now).at == 100.0

    teller.tell(0.6, loop_seconds=2.0)
    assert heard_beat(beat_file, now=clock.now) == Osr2Beat("origenerator", 0.6, 100.2, 2.0)


def test_controls_tell_their_beat_again_when_its_pace_changes(tmp_path):
    beat_file, clock = tmp_path / "osr2_beat.json", _Clock(100.0)
    teller = BeatTeller("origenerator", beat_file, clock=clock)
    teller.tell(0.0, loop_seconds=2.0)

    teller.tell(0.0, loop_seconds=1.0)

    assert heard_beat(beat_file, now=clock.now).loop_seconds == 1.0


def test_controls_tell_their_beat_again_before_it_could_be_taken_for_stopped(tmp_path):
    beat_file, clock = tmp_path / "osr2_beat.json", _Clock(100.0)
    teller = BeatTeller("origenerator", beat_file, clock=clock)
    teller.tell(0.0, loop_seconds=4.0)

    clock.now = 100.0 + BEAT_TOLD_AGAIN_WITHIN_S / 2
    teller.tell(0.125, loop_seconds=4.0)

    assert heard_beat(beat_file, now=clock.now).at == clock.now


def test_controls_that_stop_leave_no_beat_to_follow(tmp_path):
    beat_file, clock = tmp_path / "osr2_beat.json", _Clock(100.0)
    teller = BeatTeller("origenerator", beat_file, clock=clock)
    teller.tell(0.0, loop_seconds=2.0)

    teller.stop()

    assert heard_beat(beat_file, now=clock.now) is None


def test_controls_that_stop_leave_a_beat_other_controls_told_where_it_is(tmp_path):
    beat_file, clock = tmp_path / "osr2_beat.json", _Clock(100.0)
    BeatTeller("origenerator", beat_file, clock=clock).tell(0.0, loop_seconds=2.0)
    genau = BeatTeller("genau", beat_file, clock=clock)

    genau.stop()

    assert heard_beat(beat_file, now=clock.now).by == "origenerator"


def test_the_beat_is_told_in_one_file_on_the_computer(monkeypatch):
    monkeypatch.delenv("HAGLIO_OSR2_BEAT_FILE")

    assert the_beat_file() == Path.home() / ".haglio" / "osr2_beat.json"


def test_the_beat_shows_the_frame_of_the_stroke_its_loop_has_got_to_and_how_fast_the_frames_go():
    beat = Osr2Beat("genau", phase=0.25, at=100.0, loop_seconds=2.0)

    moment = moment_the_beat_shows(beat, 100.5, frame_count=8, frames_per_second=4.0,
                                   flipped=False)

    assert moment == FlickMoment(position_ms=750, speed=-1.0)


def test_the_beat_shows_a_flipped_stroke_half_a_loop_on():
    beat = Osr2Beat("genau", phase=0.5, at=100.0, loop_seconds=2.0)

    moment = moment_the_beat_shows(beat, 100.0, frame_count=8, frames_per_second=4.0,
                                   flipped=True)

    assert moment.position_ms == 1750


def test_a_beat_told_while_the_controls_are_paused_shows_its_frame_standing_still():
    beat = Osr2Beat("genau", phase=0.5, at=100.0, loop_seconds=0.0)

    moment = moment_the_beat_shows(beat, 101.0, frame_count=8, frames_per_second=4.0,
                                   flipped=False)

    assert moment == FlickMoment(position_ms=750, speed=0.0)


def test_a_stroke_playing_forward_on_its_own_is_told_as_a_beat_going_backward():
    beat = Osr2Beat("genau", phase=0.9375, at=100.0, loop_seconds=-2.0)

    moment = moment_the_beat_shows(beat, 101.0, frame_count=8, frames_per_second=4.0,
                                   flipped=False)

    assert moment == FlickMoment(position_ms=1000, speed=1.0)


@pytest.mark.parametrize("flipped", [False, True])
def test_controls_moved_to_a_moment_of_the_stroke_show_that_moment(flipped):
    phase = the_phase_showing(750, frame_count=8, frames_per_second=4.0, flipped=flipped)

    moment = moment_the_beat_shows(Osr2Beat("origenerator", phase, 100.0, 0.0), 100.0,
                                   frame_count=8, frames_per_second=4.0, flipped=flipped)

    assert moment.position_ms == 750
