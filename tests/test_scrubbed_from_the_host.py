from __future__ import annotations

import pytest
from funestra_fakes import make_playback

from funestra.funestra_controls import FunestraControls, apply_command
from funestra.funestra_verbs import SCRUB_DONE, scrub_to
from funestra.scrub_hold import ScrubHold


def _scrubbed(tmp_path):
    playback, engine = make_playback(tmp_path, duration_ms=60_000.0)
    hold = ScrubHold(playback)
    return FunestraControls(playback, scrub=hold), engine, hold


def test_a_scrub_holds_the_video_still_at_the_moment_it_names(tmp_path):
    controls, engine, hold = _scrubbed(tmp_path)

    assert apply_command(scrub_to(20_000, controls.playback.showing), controls) is True

    assert (engine.position_ms, engine.paused, hold.held) == (20_000.0, True, True)


def test_a_scrub_let_go_plays_on_from_where_it_was_left(tmp_path):
    controls, engine, hold = _scrubbed(tmp_path)
    apply_command(scrub_to(20_000, controls.playback.showing), controls)

    apply_command(scrub_to(25_000, controls.playback.showing), controls)
    apply_command(SCRUB_DONE, controls)

    assert (engine.position_ms, engine.paused, hold.held) == (25_000.0, False, False)


def test_a_paused_video_stays_paused_after_a_scrub(tmp_path):
    controls, engine, _hold = _scrubbed(tmp_path)
    controls.playback.set_paused(True)

    apply_command(scrub_to(20_000, controls.playback.showing), controls)
    apply_command(scrub_to(25_000, controls.playback.showing), controls)
    apply_command(SCRUB_DONE, controls)

    assert (engine.position_ms, engine.paused) == (25_000.0, True)


def test_letting_go_of_no_scrub_leaves_a_paused_video_paused(tmp_path):
    controls, engine, _hold = _scrubbed(tmp_path)
    controls.playback.set_paused(True)

    apply_command(SCRUB_DONE, controls)

    assert engine.paused is True


def test_a_scrub_of_a_video_no_longer_on_screen_moves_nothing(tmp_path):
    controls, engine, hold = _scrubbed(tmp_path)

    assert apply_command(scrub_to(20_000, tmp_path / "gone.mp4"), controls) is True

    assert (engine.position_ms, hold.held) == (0.0, False)


@pytest.mark.parametrize("value", ["", "soon C:/a.mp4", "nan C:/a.mp4", "5"])
def test_a_scrub_that_names_no_moment_or_no_video_is_refused(tmp_path, value):
    controls, engine, hold = _scrubbed(tmp_path)

    assert apply_command(f"SCRUB_TO {value}", controls) is False

    assert (engine.position_ms, hold.held) == (0.0, False)


def test_told_to_pause_while_held_it_stays_paused_once_let_go(tmp_path):
    controls, engine, hold = _scrubbed(tmp_path)
    apply_command(scrub_to(20_000, controls.playback.showing), controls)

    hold.told_to_pause(True)
    apply_command(SCRUB_DONE, controls)

    assert engine.paused is True


def test_dragged_faster_than_the_loop_turns_it_seeks_once_a_pass_and_ends_on_the_last(tmp_path):
    controls, engine, hold = _scrubbed(tmp_path)

    for moment in (1_000, 2_000, 3_000):
        apply_command(scrub_to(moment, controls.playback.showing), controls)
    before_the_pass = list(engine.seeks)
    hold.next_pass()

    assert (before_the_pass, engine.seeks) == ([1_000.0], [1_000.0, 3_000.0])
