from __future__ import annotations

import json
from pathlib import Path

import pytest
from app_support.drive_testing import files_flushed_to_the_disk
from app_support.gallery_testing import a_gallery_keeping

from funestra.play_points import (
    REMEMBERED,
    WRITE_EVERY_S,
    PlayPoints,
    play_points_filename,
)

VIDEO = Path("C:/library/feature.mp4")
OTHER = Path("C:/library/another.mp4")
HOUR_MS = 3_600_000


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _points(file) -> PlayPoints:
    return PlayPoints(file, clock=_Clock())


def _watch(points, video, position_ms, duration_ms=HOUR_MS):
    points.observe(video, position_ms, duration_ms)
    points.observe(video, position_ms, duration_ms)


def test_each_funestra_keeps_its_points_in_a_file_named_for_it():
    assert play_points_filename("portrait") == "portrait_play_points.json"


def test_a_video_left_in_the_middle_comes_back_where_it_was(tmp_path):
    file = tmp_path / "points.json"
    _watch(_points(file), VIDEO, 300_000)
    assert PlayPoints(file).point_for(VIDEO) == 300_000


def test_a_video_left_seconds_in_comes_back_there_too(tmp_path):
    file = tmp_path / "points.json"
    _watch(_points(file), VIDEO, 3_000)
    assert PlayPoints(file).point_for(VIDEO) == 3_000


def test_a_short_clip_remembers_its_own_seconds(tmp_path):
    file = tmp_path / "points.json"
    _watch(_points(file), VIDEO, 4_200, duration_ms=8_000)
    assert PlayPoints(file).point_for(VIDEO) == 4_200


def test_a_video_played_to_its_end_comes_back_at_its_end(tmp_path):
    file = tmp_path / "points.json"
    _watch(_points(file), VIDEO, HOUR_MS - 40)
    assert PlayPoints(file).point_for(VIDEO) == HOUR_MS - 40


def test_a_spot_is_on_the_disk_before_it_takes_the_old_spots_place(tmp_path):
    file = tmp_path / "points.json"

    with files_flushed_to_the_disk() as flushed:
        _watch(_points(file), VIDEO, 300_000)

    assert flushed == [file.stat().st_ino]


def test_leaving_a_video_writes_down_the_very_spot(tmp_path):
    file = tmp_path / "points.json"
    points = _points(file)
    _watch(points, VIDEO, 300_000)
    for ms in (300_016, 300_032, 300_048):
        points.observe(VIDEO, ms, HOUR_MS)

    points.leave()

    assert PlayPoints(file).point_for(VIDEO) == 300_048


def test_a_video_back_at_its_top_is_remembered_no_more(tmp_path):
    file = tmp_path / "points.json"
    points = _points(file)
    _watch(points, VIDEO, 300_000)
    points.observe(VIDEO, 0, HOUR_MS)

    points.leave()

    assert PlayPoints(file).point_for(VIDEO) == 0


def test_a_funestra_that_has_not_said_how_long_the_video_is_forgets_nothing(tmp_path):
    file = tmp_path / "points.json"
    points = _points(file)
    _watch(points, VIDEO, 300_000)
    _watch(points, VIDEO, 0, duration_ms=0)

    points.leave()

    assert PlayPoints(file).point_for(VIDEO) == 300_000


def test_a_clock_that_did_not_play_its_way_there_is_not_written_down(tmp_path):
    file = tmp_path / "points.json"
    points = _points(file)
    points.observe(VIDEO, 0, HOUR_MS)
    points.observe(VIDEO, 300_000, HOUR_MS)
    assert PlayPoints(file).point_for(VIDEO) == 0


def test_the_video_just_left_is_not_written_down_against_the_one_just_opened(tmp_path):
    file = tmp_path / "points.json"
    points = _points(file)
    _watch(points, OTHER, 300_000)

    points.observe(VIDEO, 300_000, HOUR_MS)

    assert PlayPoints(file).point_for(VIDEO) == 0


def test_the_file_is_not_rewritten_every_tick(tmp_path):
    file = tmp_path / "points.json"
    points = _points(file)
    _watch(points, VIDEO, 300_000)
    file.unlink()

    for ms in (300_016, 300_032, 300_048):
        points.observe(VIDEO, ms, HOUR_MS)

    assert not file.exists()


def test_a_session_that_is_killed_still_knows_roughly_where_it_was(tmp_path):
    file = tmp_path / "points.json"
    clock = _Clock()
    points = PlayPoints(file, clock=clock)
    _watch(points, VIDEO, 300_000)
    clock.now += WRITE_EVERY_S

    points.observe(VIDEO, 300_016, HOUR_MS)

    assert PlayPoints(file).point_for(VIDEO) == 300_016


def _seed(file, count):
    file.write_text(json.dumps(
        {str(Path(f"C:/library/{n}.mp4")).lower(): 300_000 for n in range(count)}))


def test_only_the_videos_watched_most_recently_are_remembered(tmp_path):
    file = tmp_path / "points.json"
    _seed(file, REMEMBERED)
    _watch(_points(file), Path("C:/library/new.mp4"), 300_000)

    reread = PlayPoints(file)
    assert reread.point_for(Path("C:/library/0.mp4")) == 0
    assert reread.point_for(Path("C:/library/new.mp4")) == 300_000


def test_a_video_still_being_watched_is_not_the_one_forgotten(tmp_path):
    file = tmp_path / "points.json"
    _seed(file, REMEMBERED)
    points = _points(file)
    _watch(points, Path("C:/library/0.mp4"), 600_000)
    _watch(points, Path("C:/library/new.mp4"), 300_000)

    assert PlayPoints(file).point_for(Path("C:/library/0.mp4")) == 600_000


def test_a_video_spelled_another_way_is_the_same_video(tmp_path):
    file = tmp_path / "points.json"
    _watch(_points(file), Path("C:/Library/Feature.mp4"), 300_000)
    assert PlayPoints(file).point_for("c:/library/feature.mp4") == 300_000


def test_the_points_are_read_though_another_program_holds_the_file_for_a_moment(tmp_path, monkeypatch):
    file = tmp_path / "points.json"
    _watch(_points(file), VIDEO, 300_000)
    read, refusals = Path.read_text, [PermissionError("held")]

    def held_at_first(self, *args, **kwargs):
        if self == file and refusals:
            raise refusals.pop()
        return read(self, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", held_at_first)

    assert PlayPoints(file).point_for(VIDEO) == 300_000


@pytest.mark.parametrize("written", ["[1, 2, 3]", '{"alpha": "not a spot"}', '{"alpha": null}'])
def test_a_file_holding_something_else_starts_the_videos_over(tmp_path, written):
    file = tmp_path / "points.json"
    file.write_text(written)
    assert PlayPoints(file).point_for(VIDEO) == 0


def test_a_video_that_ran_out_has_no_point_to_come_back_to(tmp_path):
    file = tmp_path / "points.json"
    points = _points(file)
    _watch(points, VIDEO, HOUR_MS - 40)

    points.ended()

    assert PlayPoints(file).point_for(VIDEO) == 0


def test_without_a_file_the_points_last_the_session_and_no_longer(tmp_path):
    points = PlayPoints(None, clock=_Clock())
    _watch(points, VIDEO, 300_000)
    points.leave()

    assert points.point_for(VIDEO) == 300_000
    assert list(tmp_path.iterdir()) == []


def test_the_file_is_written_by_whoever_the_points_are_handed_since_five_thousand_take_a_while(
        tmp_path):
    file = tmp_path / play_points_filename("portrait")
    handed: list = []
    points = PlayPoints(file, clock=_Clock(), behind=handed.append)

    _watch(points, VIDEO, 300_000)
    points.leave()
    written_by_the_points = file.exists()
    _watch(points, OTHER, 9_000)
    for write in handed:
        write()

    assert written_by_the_points is False
    assert json.loads(file.read_text(encoding="utf-8")) == {str(VIDEO).lower(): 300_000}


def test_a_video_the_gallery_has_comes_back_where_it_was_wherever_its_item_moves_it(tmp_path, monkeypatch):
    file = tmp_path / "points.json"
    was, moved = tmp_path / "items" / "video one.mp4", tmp_path / "elsewhere" / "video one.mp4"
    a_gallery_keeping(tmp_path, monkeypatch, {"item-1": was})
    _watch(_points(file), was, 300_000)
    (tmp_path / "later").mkdir()
    a_gallery_keeping(tmp_path / "later", monkeypatch, {"item-1": moved})

    assert PlayPoints(file).point_for(moved) == 300_000
    assert list(json.loads(file.read_text(encoding="utf-8"))) == ["item-1"]


def test_a_funestra_that_keeps_its_points_starts_reading_the_gallery_before_its_first_video(tmp_path):
    asked = []

    PlayPoints(tmp_path / "points.json", library=lambda: asked.append(True))

    assert asked == [True]
