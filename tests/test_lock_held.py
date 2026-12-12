from __future__ import annotations

from pathlib import Path

from funestra.lock_held import WhereALockLeads, a_lock_holds
from funestra.video_groups import normalize_path_key
from funestra.watch_stats import load_watch_stats


def _leads(tmp_path: Path, done: list[tuple[str, str]]) -> WhereALockLeads:
    return WhereALockLeads(favorite=lambda video: done.append(("favorite", video)),
                           show=lambda video: done.append(("show", video)),
                           stats_file=tmp_path / "state" / "watch_stats.json")


def test_a_lock_makes_the_video_a_favorite_counts_it_and_shows_it(tmp_path: Path):
    video = tmp_path / "video one.mp4"
    video.write_text("x", encoding="utf-8")
    done: list[tuple[str, str]] = []
    leads = _leads(tmp_path, done)

    a_lock_holds(str(video), leads)

    assert done == [("favorite", str(video)), ("show", str(video))]
    assert load_watch_stats(leads.stats_file)[normalize_path_key(str(video))]["locks"] == 1


def test_a_lock_on_nothing_does_nothing(tmp_path: Path):
    done: list[tuple[str, str]] = []
    leads = _leads(tmp_path, done)

    a_lock_holds("", leads)

    assert done == []
    assert not leads.stats_file.exists()


def test_a_lock_on_an_image_only_shows_it(tmp_path: Path):
    done: list[tuple[str, str]] = []
    leads = _leads(tmp_path, done)

    a_lock_holds("image one.png", leads)

    assert done == [("show", "image one.png")]
    assert not leads.stats_file.exists()
