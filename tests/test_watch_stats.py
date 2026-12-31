from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from app_support.drive_testing import files_flushed_to_the_disk
from app_support.gallery_testing import a_gallery_keeping

from funestra.drive_testing import DiskLooks
from funestra.video_groups import normalize_path_key
from funestra.watch_stats import (
    WatchTracker,
    load_watch_stats,
    record_watch_event,
)


def _touch(tmp_path: Path, name: str) -> str:
    p = tmp_path / name
    p.write_text("x", encoding="utf-8")
    return str(p)


def test_record_watch_event_accumulates_counts_per_video(tmp_path: Path):
    stats_file = tmp_path / "state" / "watch_stats.json"
    video = _touch(tmp_path, "clip.mp4")

    record_watch_event(stats_file, video, "completion")
    record_watch_event(stats_file, video, "completion")
    record_watch_event(stats_file, video, "skip")
    record_watch_event(stats_file, video, "lock")

    stats = load_watch_stats(stats_file)
    entry = stats[normalize_path_key(video)]
    assert entry == {"completions": 2, "skips": 1, "locks": 1}


def test_watch_stats_that_are_missing_or_unreadable_count_as_none(tmp_path: Path):
    assert load_watch_stats(tmp_path / "absent.json") == {}
    bad = tmp_path / "bad.json"
    bad.write_text("{oops", encoding="utf-8")
    assert load_watch_stats(bad) == {}


@pytest.mark.parametrize("damaged", [bytes(40), b"\xff\xfe{}", b"[]", b""],
                         ids=["zeroed", "not utf-8", "a list", "emptied"])
def test_counts_a_crash_damaged_read_as_none_and_are_never_written_over(tmp_path: Path, damaged: bytes):
    stats_file = tmp_path / "watch_stats.json"
    stats_file.write_bytes(damaged)

    record_watch_event(stats_file, _touch(tmp_path, "clip.mp4"), "completion")

    assert load_watch_stats(stats_file) == {}
    assert stats_file.read_bytes() == damaged


def test_a_count_is_on_the_disk_before_it_takes_the_old_counts_place(tmp_path: Path):
    stats_file = tmp_path / "watch_stats.json"

    with files_flushed_to_the_disk() as flushed:
        record_watch_event(stats_file, _touch(tmp_path, "clip.mp4"), "completion")

    assert flushed == [stats_file.stat().st_ino]


def test_a_video_gone_from_a_folder_still_there_keeps_its_counts_to_follow_it_wherever_it_went(tmp_path: Path):
    stats_file = tmp_path / "watch_stats.json"
    keeper = _touch(tmp_path, "keeper.mp4")
    gone = _touch(tmp_path, "gone.mp4")
    record_watch_event(stats_file, gone, "skip")

    Path(gone).unlink()
    record_watch_event(stats_file, keeper, "completion")

    assert load_watch_stats(stats_file)[normalize_path_key(gone)] == {"completions": 0, "skips": 1, "locks": 0}


def test_a_drive_not_mounted_loses_none_of_its_rows(tmp_path: Path):
    stats_file = tmp_path / "watch_stats.json"
    volume = tmp_path / "volume"
    volume.mkdir()
    unmounted = _touch(volume, "clip.mp4")
    keeper = _touch(tmp_path, "keeper.mp4")
    record_watch_event(stats_file, unmounted, "completion")

    shutil.rmtree(volume)
    record_watch_event(stats_file, keeper, "completion")

    stats = load_watch_stats(stats_file)
    assert normalize_path_key(unmounted) in stats


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_tracker_counts_a_completion_when_a_watched_video_departs():
    clock = _Clock()
    tracker = WatchTracker(clock=clock)

    assert tracker.observe("a.mp4", 0.1) == []
    clock.now = 4.0
    assert tracker.observe("a.mp4", 0.9) == []
    clock.now = 8.0
    events = tracker.observe("b.mp4", 0.0)

    assert events == [("completion", "a.mp4")]


def test_tracker_counts_a_skip_when_user_navigates_away_early():
    clock = _Clock()
    tracker = WatchTracker(clock=clock)
    tracker.observe("a.mp4", 0.2)

    clock.now = 5.0
    tracker.note_user_nav()
    clock.now = 5.5
    events = tracker.observe("b.mp4", 0.0)

    assert events == [("skip", "a.mp4")]


def test_a_video_that_left_early_by_no_press_of_his_is_no_skip():
    clock = _Clock()
    tracker = WatchTracker(clock=clock)
    tracker.observe("a.mp4", 0.2)

    clock.now = 60.0
    assert tracker.observe("b.mp4", 0.0) == []


def test_tracker_is_neutral_when_user_leaves_late_but_unfinished():
    clock = _Clock()
    tracker = WatchTracker(clock=clock)
    tracker.observe("a.mp4", 0.7)

    tracker.note_user_nav()
    clock.now = 1.0
    assert tracker.observe("b.mp4", 0.0) == []


def test_tracker_counts_each_repeat_wrap_as_a_completion():
    clock = _Clock()
    tracker = WatchTracker(clock=clock)
    tracker.observe("a.mp4", 0.3)
    tracker.observe("a.mp4", 0.95)

    first_wrap = tracker.observe("a.mp4", 0.05)
    tracker.observe("a.mp4", 0.9)
    second_wrap = tracker.observe("a.mp4", 0.02)
    tracker.observe("a.mp4", 0.97)
    departed = tracker.observe("b.mp4", 0.0)

    assert first_wrap == [("completion", "a.mp4")]
    assert second_wrap == [("completion", "a.mp4")]
    assert departed == [("completion", "a.mp4")]


def test_tracker_discard_suppresses_classifying_the_departed_video():
    clock = _Clock()
    tracker = WatchTracker(clock=clock)
    tracker.observe("a.mp4", 0.9)

    tracker.note_discard()
    assert tracker.observe("b.mp4", 0.0) == []

    tracker.observe("b.mp4", 0.95)
    assert tracker.observe("c.mp4", 0.0) == [("completion", "b.mp4")]


class TestARowOfAVideoOutsideTheLibrary:
    def test_a_row_is_keyed_by_the_path_as_this_app_normalizes_it(self, tmp_path: Path):
        video = tmp_path / "Portrait" / "Example Clip.mp4"
        video.parent.mkdir(parents=True)
        video.write_text("v", encoding="utf-8")
        stats_file = tmp_path / "watch_stats.json"

        record_watch_event(stats_file, str(video), "completion")

        assert list(load_watch_stats(stats_file)) == [normalize_path_key(str(video))]

    def test_a_row_holds_the_three_counts_and_nothing_else(self, tmp_path: Path):
        video = tmp_path / "clip.mp4"
        video.write_text("v", encoding="utf-8")
        stats_file = tmp_path / "watch_stats.json"

        record_watch_event(stats_file, str(video), "skip")

        row = load_watch_stats(stats_file)[normalize_path_key(str(video))]
        assert sorted(row) == ["completions", "locks", "skips"]


class TestARowOfAVideoTheGalleryHas:
    @pytest.fixture
    def video(self, tmp_path: Path, monkeypatch) -> Path:
        video = tmp_path / "library" / "items" / "video one.mp4"
        video.parent.mkdir(parents=True)
        video.write_text("v", encoding="utf-8")
        a_gallery_keeping(tmp_path, monkeypatch, {"item-1": video})
        return video

    def test_is_keyed_by_its_items_id(self, tmp_path: Path, video: Path):
        stats_file = tmp_path / "watch_stats.json"

        record_watch_event(stats_file, str(video), "lock")

        assert load_watch_stats(stats_file) == {"item-1": {"completions": 0, "skips": 0, "locks": 1}}

    def test_a_watch_looks_at_none_of_the_other_counted_videos(
        self, tmp_path: Path, video: Path, monkeypatch,
    ):
        stats_file = tmp_path / "watch_stats.json"
        others = [video.with_name(f"video {number}.mp4") for number in range(5)]
        for other in others:
            other.write_text("v", encoding="utf-8")
        stats_file.write_text(json.dumps({normalize_path_key(str(other)): {"completions": 1}
                                          for other in others}), encoding="utf-8")
        looks = DiskLooks(monkeypatch, under=video.parent.parent)

        record_watch_event(stats_file, str(video), "completion")

        assert (len(load_watch_stats(stats_file)), looks.total) == (6, 0)

    def test_counted_under_another_key_before_stays_there(self, tmp_path: Path, video: Path):
        stats_file = tmp_path / "watch_stats.json"
        stats_file.write_text(json.dumps({"made-up-id": {"completions": 3, "skips": 0, "locks": 0}}),
                              encoding="utf-8")

        record_watch_event(stats_file, str(video), "completion")

        assert load_watch_stats(stats_file) == {
            "made-up-id": {"completions": 3, "skips": 0, "locks": 0},
            "item-1": {"completions": 1, "skips": 0, "locks": 0}}
