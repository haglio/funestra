from __future__ import annotations

from types import SimpleNamespace

from funestra_fakes import make_playback

from funestra.funestra_status import status_fields
from funestra.status import FunestraStatus, parse_status


def _a_stand_in(tmp_path) -> SimpleNamespace:
    playback, _engine = make_playback(tmp_path)
    return SimpleNamespace(**{name: getattr(playback, name) for name in (
        "current_video", "position_ms", "duration_ms", "is_paused", "is_locked", "speed",
        "showing_image", "showing", "playlist_length", "has_funscript", "funscript_resting",
        "portrait", "loads", "asked_load", "asked_step", "idle")})


class TestStatusFields:
    def test_publishes_every_key_the_dispatch_loop_reads(self, tmp_path):
        playback, engine = make_playback(tmp_path)
        engine.position_ms = 1_500.0
        playback.set_locked(True)

        fields = status_fields(playback, None)

        assert fields["video"] == str(tmp_path / "v0.mp4")
        assert fields["position_ms"] == "1500"
        assert fields["duration_ms"] == "5000"
        assert fields["paused"] == "0"
        assert fields["locked"] == "1"

    def test_says_how_long_until_the_video_ends_by_itself_at_the_speed_it_plays(self, tmp_path):
        playback, engine = make_playback(tmp_path)
        engine.position_ms = 1_000.0
        playback.set_speed(2.0)

        assert status_fields(playback, None)["left_ms"] == "2000"

    def test_says_how_long_until_an_image_is_held_no_longer(self, tmp_path):
        playback, engine = make_playback(tmp_path)
        engine.showing_image = True
        engine.image_time = (3_000.0, 8_000.0)

        assert status_fields(playback, None)["left_ms"] == "5000"

    def test_says_nothing_of_an_end_while_paused_or_locked_since_none_is_coming(self, tmp_path):
        playback, _engine = make_playback(tmp_path)
        playback.set_paused(True)
        paused = status_fields(playback, None)["left_ms"]
        playback.set_paused(False)
        playback.set_locked(True)

        assert (paused, status_fields(playback, None)["left_ms"]) == ("", "")

    def test_a_reader_gets_the_time_left_back_or_none(self):
        assert parse_status({"left_ms": "1200"}).left_ms == 1200
        assert parse_status({"left_ms": ""}).left_ms is None

    def test_a_funestra_showing_an_image_says_so(self, tmp_path):
        playback, engine = make_playback(tmp_path)
        engine.showing_image = True

        assert status_fields(playback, None)["image"] == "1"

    def test_a_funestra_says_whether_what_is_on_screen_is_silent_and_nothing_while_it_cannot_tell(
            self, tmp_path):
        playback, engine = make_playback(tmp_path)

        said = []
        for engine.has_sound in (False, True, None):
            said.append(status_fields(playback, None)["silent"])

        assert said == ["1", "0", ""]

    def test_publishes_how_many_clips_a_discard_left_in_the_playlist(self, tmp_path):
        playback, _engine = make_playback(tmp_path, entries=2)

        playback.discard()

        assert status_fields(playback, None)["playlist_length"] == "1"

    def test_a_version_stepped_to_is_published_as_the_clip_it_stands_in_for_since_the_nav_map_the_star_and_the_trash_all_go_by_the_original(self, tmp_path):
        playback, _engine = make_playback(tmp_path)
        other = tmp_path / "v0_sorted.mp4"
        other.write_text("fake")
        playback.step_version([playback.current_video, other], 1)

        assert status_fields(playback, None)["video"] == str(tmp_path / "v0.mp4")

    def test_publishes_how_many_files_it_has_opened_and_whether_the_last_would_not_open(
            self, tmp_path):
        playback, engine = make_playback(tmp_path, entries=2)
        before = status_fields(playback, None)
        playback.step(1)
        engine.idle = True

        after = status_fields(playback, None)

        assert (before["idle"], after["idle"]) == ("0", "1")
        assert int(after["loads"]) == int(before["loads"]) + 1

    def test_publishes_which_load_a_step_asked_for_so_a_reader_tells_it_from_a_roll(self, tmp_path):
        playback, engine = make_playback(tmp_path, entries=3)
        playback.step(-1)
        asked = status_fields(playback, None)
        engine.run_out()
        playback.advance()
        rolled = status_fields(playback, None)

        assert (asked["asked_load"], asked["asked_step"]) == (asked["loads"], "-1")
        assert rolled["asked_load"] == asked["loads"] != rolled["loads"]

    def test_a_stand_in_that_says_nothing_of_a_funscript_driving_is_read_as_not_driving(
            self, tmp_path):
        assert status_fields(_a_stand_in(tmp_path), None)["funscript_driving"] == "0"

    def test_a_stand_in_that_says_nothing_of_the_time_left_is_read_as_no_end_coming(self, tmp_path):
        assert status_fields(_a_stand_in(tmp_path), None)["left_ms"] == ""

    def test_key_order_is_the_published_file_order(self):
        class Stub:
            current_video = "v0.mp4"
            showing = "v0.mp4"
            position_ms = 0.0
            duration_ms = 0.0
            is_paused = False
            is_locked = False
            showing_image = False
            playlist_length = 1
            speed = 1.0
            has_funscript = False
            funscript_resting = False
            funscript_driving = False
            portrait = None
            loads = 0
            asked_load = 0
            asked_step = 0
            idle = False
            left_ms = None
            silent = None

        assert list(status_fields(Stub(), None)) == [
            "video", "position_ms", "duration_ms", "paused", "locked",
            "speed", "image", "read_at", "left_ms", "silent", "showing", "playlist_length",
            "has_funscript", "funscript_resting", "funscript_driving", "handoff_touch_ms", "portrait",
            "loads", "asked_load", "asked_step", "idle",
        ]

    def test_the_geometry_of_the_item_is_published_once_the_funestra_has_measured_it(self, tmp_path):
        playback, engine = make_playback(tmp_path)

        assert status_fields(playback, None)["portrait"] == ""
        engine.source_dims = (1080, 1920)
        assert status_fields(playback, None)["portrait"] == "1"
        engine.source_dims = (1920, 1080)
        assert status_fields(playback, None)["portrait"] == "0"

    def test_publishes_its_clips_script_and_where_its_trace_hands_the_device_over(self, tmp_path):
        script = tmp_path / "v0.funscript"
        script.write_text('{"actions": [{"at": 0, "pos": 0}, {"at": 500, "pos": 90}]}',
                          encoding="utf-8")
        playback, _engine = make_playback(tmp_path, funscripts={0: script})

        fields = status_fields(playback, 1_234)

        assert fields["has_funscript"] == "1"
        assert (fields["funscript_driving"], fields["funscript_resting"]) == ("1", "0")
        assert fields["handoff_touch_ms"] == "1234"
        playback.set_funscripts_on(False)
        assert status_fields(playback, None)["funscript_driving"] == "0"
        assert status_fields(playback, None)["handoff_touch_ms"] == ""

    def test_the_rate_it_plays_at_is_published(self, tmp_path):
        playback, _engine = make_playback(tmp_path)
        playback.set_speed(1.5)

        assert status_fields(playback, None)["speed"] == "1.5"

    def test_the_seven_every_funestra_leads_with_read_back_as_the_familys_record(self, tmp_path):
        playback, engine = make_playback(tmp_path)
        engine.position_ms = 1_500.0

        assert parse_status(status_fields(playback, None)) == FunestraStatus(
            video=str(tmp_path / "v0.mp4"), position_ms=1500, duration_ms=5000, left_ms=3500,
            silent=False)

    def test_flags_follow_the_playback(self, tmp_path):
        playback, _engine = make_playback(tmp_path)
        playback.set_paused(True)

        fields = status_fields(playback, None)

        assert fields["paused"] == "1"
        assert fields["locked"] == "0"


    def test_publishes_the_file_on_screen_beside_the_clip_it_stands_in_for(self, tmp_path):
        playback, _engine = make_playback(tmp_path)
        other = tmp_path / "v0_sorted.mp4"
        other.write_text("fake")

        before = status_fields(playback, None)["showing"]
        playback.step_version([playback.current_video, other], 1)

        assert (before, status_fields(playback, None)["showing"]) == (
            str(tmp_path / "v0.mp4"), str(other))
