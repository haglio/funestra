from __future__ import annotations

from pathlib import Path

import pytest

from funestra import audio_outputs, broker, cloud_playback, mpv_engine, render_engine
from funestra.testing import (
    FakeEngine,
    FakeStation,
    broker_pressed,
    engine_will_not_open,
    render_engine_radio_station,
    render_engine_without_mpv,
    software_outputs_are,
    station_opened,
    the_library_is,
)

ONE, TWO, THREE = Path("one.mp4"), Path("two.mp4"), Path("three.mp4")


def test_a_new_engine_holds_nothing_and_opens_muted_at_full_volume():
    engine = FakeEngine()

    assert (engine.opened, engine.opened_at_clip_seconds, engine.playlist, engine.playlist_pos) == ([], [], [], 0)
    assert (engine.duration_ms, engine.position_ms, engine.frame_rate) == (5_000.0, 0.0, 25.0)
    assert (engine.volume, engine.muted, engine.speed) == (100, True, 1.0)
    assert (engine.paused, engine.loop_file, engine.closed, engine.idle) == (False,) * 4
    assert (engine.showing_image, engine.showing_video) == (False, True)


def test_its_length_is_its_first_argument_or_a_keyword():
    assert FakeEngine(1_000.0).duration_ms == FakeEngine(duration_ms=1_000.0).duration_ms == 1_000.0


def test_a_load_goes_back_to_the_start_and_notes_the_pace():
    engine = FakeEngine()
    engine.set_clip_seconds(3.0)
    engine.seek_ms(1_000.0)

    engine.load(ONE)

    assert (engine.opened, engine.opened_at_clip_seconds) == ([ONE], [3.0])
    assert (engine.playlist, engine.position_ms) == ([ONE], 0.0)


def test_a_stop_lets_go_and_goes_back_to_the_start():
    engine = FakeEngine()
    engine.load(ONE)
    engine.seek_ms(1_000.0)

    engine.stop()

    assert (engine.stopped, engine.idle, engine.position_ms) == (True, True, 0.0)


def test_a_load_after_a_stop_is_no_longer_idle():
    engine = FakeEngine()
    engine.stop()

    engine.load(ONE)

    assert (engine.stopped, engine.idle) == (False, False)


def test_staging_replaces_what_was_staged():
    engine = FakeEngine()
    engine.load(ONE)
    engine.stage_next(TWO)

    engine.stage_next(THREE)

    assert (engine.playlist, engine.staged_next) == ([ONE, THREE], THREE)


def test_clearing_drops_what_was_staged():
    engine = FakeEngine()
    engine.load(ONE)
    engine.stage_next(TWO)

    engine.clear_next()

    assert (engine.playlist, engine.staged_next) == ([ONE], None)


def test_running_out_rolls_onto_what_was_staged():
    engine = FakeEngine()
    engine.load(ONE)
    engine.stage_next(TWO)
    assert engine.advanced_to_next is False

    engine.run_out()

    assert (engine.advanced_to_next, engine.on_screen, engine.staged_next) == (True, TWO, None)


def test_running_out_with_nothing_staged_stays_put():
    engine = FakeEngine()
    engine.load(ONE)

    engine.run_out()

    assert (engine.advanced_to_next, engine.on_screen) == (False, ONE)


def test_nothing_is_on_screen_before_anything_is_open():
    assert FakeEngine().on_screen is None


def test_settling_forgets_the_item_it_rolled_off_and_counts():
    engine = FakeEngine()
    engine.load(ONE)
    engine.stage_next(TWO)
    engine.run_out()

    engine.settle_on_the_next()

    assert (engine.playlist, engine.playlist_pos, engine.settled) == ([TWO], 0, 1)


def test_staging_after_a_roll_also_forgets_the_item_it_rolled_off():
    engine = FakeEngine()
    engine.load(ONE)
    engine.stage_next(TWO)
    engine.run_out()

    engine.stage_next(THREE)

    assert (engine.playlist, engine.playlist_pos) == ([TWO, THREE], 0)


def test_staging_before_anything_is_open_is_the_first_entry():
    engine = FakeEngine()

    engine.stage_next(ONE)

    assert engine.playlist == [ONE]


def test_a_swap_replaces_the_item_on_screen():
    engine = FakeEngine()
    engine.load(ONE)

    engine.swap_image(TWO)

    assert (engine.swapped, engine.playlist) == ([TWO], [TWO])


def test_a_seek_is_recorded_as_asked_and_lands_within_the_length():
    engine = FakeEngine(1_000.0)

    engine.seek_ms(-5.0)
    assert engine.position_ms == 0.0
    engine.seek_ms(9_000.0)

    assert (engine.seeks, engine.position_ms) == ([-5.0, 9_000.0], 1_000.0)


def test_a_refused_seek_raises_as_mpv_does_and_moves_nothing():
    engine = FakeEngine()
    engine.refuse_seeks(1)

    with pytest.raises(SystemError):
        engine.seek_ms(1_000.0)
    engine.seek_ms(2_000.0)

    assert (engine.refused, engine.seeks, engine.position_ms) == (1, [2_000.0], 2_000.0)


def test_each_setting_is_held_as_given():
    engine = FakeEngine()

    engine.set_paused(True)
    engine.set_loop_file(True)
    engine.set_clip_seconds(3.0)
    engine.set_volume(40)
    engine.set_muted(False)
    engine.set_speed(2.0)
    engine.set_ab_loop(1.0, 2.0)
    engine.tile_to_fill(640, 480)
    engine.set_points_of_interest((1, 2))

    assert (engine.paused, engine.loop_file, engine.clip_seconds) == (True, True, 3.0)
    assert (engine.volume, engine.muted, engine.speed, engine.ab_loop) == (40, False, 2.0, (1.0, 2.0))
    assert (engine.tiled_to, engine.points_told) == ([(640, 480)], [(1, 2)])
    engine.clear_ab_loop()
    assert engine.ab_loop is None


def test_a_hold_of_nothing_is_no_hold():
    engine = FakeEngine()
    engine.hold_image_for(3.0)
    assert engine.held_for == 3.0

    engine.hold_image_for(0)

    assert engine.held_for is None


def test_a_still_counts_what_it_is_asked():
    engine = FakeEngine()

    engine.push_still()
    engine.seek_image(500.0)

    assert (engine.pushes, engine.image_seeks) == (1, [500.0])


def test_a_screenshot_is_counted_and_answers_what_it_was_given():
    engine = FakeEngine()
    assert engine.screenshot_bgra() is None
    engine.screenshot = b"frame"

    assert (engine.screenshot_bgra(), engine.screenshots) == (b"frame", 2)


def test_overlays_are_held_by_their_id_and_removing_a_missing_one_is_nothing():
    engine = FakeEngine()

    engine.overlay(1, 2, 3, b"drawn")
    assert engine.overlays == {1: (2, 3, b"drawn")}
    engine.remove_overlay(1)
    engine.remove_overlay(1)

    assert engine.overlays == {}


def test_closing_is_remembered():
    engine = FakeEngine()

    engine.close()

    assert engine.closed is True


def test_a_radio_station_is_made_and_kept():
    engine = FakeEngine()

    station = engine.radio_station([ONE, TWO])

    assert isinstance(station, FakeStation)
    assert (engine.stations, station.videos) == ([station], [ONE, TWO])


def test_the_software_outputs_are_the_ones_the_test_names():
    with software_outputs_are(frozenset({"a stream"})):
        assert audio_outputs.software_outputs() == frozenset({"a stream"})


def test_no_broker_is_pressed():
    with broker_pressed() as pressed:
        broker.press(Path("state"), None)
    pressed.assert_called_once_with(Path("state"), None)


def test_an_engine_that_will_not_open_says_why():
    with engine_will_not_open(OSError("no engine")), pytest.raises(OSError, match="no engine"):
        mpv_engine.MpvEngine()


def test_no_station_opens():
    with station_opened(return_value="a station") as opened:
        assert mpv_engine.MpvStation.opened([ONE]) == "a station"
    opened.assert_called_once_with([ONE])


def test_a_render_engine_is_built_with_no_mpv_behind_it():
    with render_engine_without_mpv(sound_routed_to="Example Headset") as (built, set_muted, routed),             render_engine_radio_station(return_value="a station"):
        engine = render_engine.MpvRenderEngine(muted=True)
        engine.set_muted(False)

        assert engine.set_audio_device_matching("Example") == "Example Headset"
        assert engine.radio_station([ONE]) == "a station"
    assert built.call_args.kwargs["muted"] is True
    set_muted.assert_called_once_with(False)
    routed.assert_called_once_with("Example")


def test_the_library_is_the_one_the_test_names_and_the_computers_own_again_afterwards():
    made_up = object()

    with the_library_is(made_up):
        named = cloud_playback.the_library()

    assert (named, cloud_playback.the_library()) == (made_up, cloud_playback.PLAYS_FROM_DISK)
