from __future__ import annotations

import os
from pathlib import Path

from app_support.black_margins import ShownPart
from app_support.measured_margins import RECORD_ENV, RECORD_NAME
from app_support.video_probe import BEHIND_HIM, WHILE_HE_WAITS

from funestra import zoom_to_fit
from funestra.zoom_to_fit import ZOOMS_NOTHING, ZoomToFit, zoom_for_the_library

PILLARBOXED = ShownPart(1440, 1080, 240, 0)


class _Measures:
    def __init__(self, shown_part: ShownPart | None = PILLARBOXED) -> None:
        self.shown_part = shown_part
        self.measured: list[Path] = []

    def __call__(self, video: Path) -> ShownPart | None:
        self.measured.append(video)
        return self.shown_part


def _at_once(*, target, args=(), name=None):
    target(*args)


def _video(tmp_path: Path, name: str = "scene.mp4", size: int = 10) -> Path:
    video = tmp_path / name
    video.write_bytes(b"x" * size)
    return video


def _zoom(tmp_path: Path, measure=None, **kwargs) -> ZoomToFit:
    return ZoomToFit(tmp_path / "app_data" / RECORD_NAME, measure=measure or _Measures(),
                     start_thread=kwargs.pop("start_thread", _at_once), **kwargs)


class TestWhatIsKnown:
    def test_a_video_never_measured_has_no_shown_part_yet(self, tmp_path):
        assert _zoom(tmp_path).shown_part(_video(tmp_path)) is None

    def test_a_measured_video_is_known_to_every_funestra_after(self, tmp_path):
        video = _video(tmp_path)
        _zoom(tmp_path).measure_later(video)

        assert _zoom(tmp_path).shown_part(video) == PILLARBOXED, "the record is shared through the library"

    def test_a_video_changed_since_it_was_measured_is_measured_again(self, tmp_path):
        measures = _Measures()
        video = _video(tmp_path)
        zoom = _zoom(tmp_path, measures)
        zoom.measure_later(video)

        _video(tmp_path, size=20)
        assert zoom.shown_part(video) is None
        zoom.measure_later(video)
        assert measures.measured == [video, video]

    def test_a_video_with_no_margins_is_measured_once(self, tmp_path):
        measures = _Measures(None)
        video = _video(tmp_path)
        zoom = _zoom(tmp_path, measures)

        zoom.measure_later(video)
        zoom.measure_later(video)

        assert zoom.shown_part(video) is None
        assert measures.measured == [video]

    def test_a_video_gone_from_disk_is_not_measured(self, tmp_path):
        measures = _Measures()

        _zoom(tmp_path, measures).measure_later(tmp_path / "gone.mp4")

        assert measures.measured == []

    def test_an_image_is_never_measured(self, tmp_path):
        measures = _Measures()

        _zoom(tmp_path, measures).measure_later(_video(tmp_path, "still.png"))

        assert measures.measured == []

    def test_a_video_the_host_leaves_alone_is_never_measured_or_zoomed(self, tmp_path):
        measures = _Measures()
        video = _video(tmp_path, "scene_180.mp4")
        _zoom(tmp_path, measures).measure_later(video)

        left_alone = _zoom(tmp_path, measures, leaves_alone=lambda path: "_180" in path.name)
        left_alone.measure_later(video)

        assert left_alone.shown_part(video) is None
        assert left_alone.shown_part_now(video) is None
        assert measures.measured == [video]

    def test_a_record_that_cannot_be_read_counts_as_nothing_measured(self, tmp_path):
        zoom = _zoom(tmp_path)
        (tmp_path / "app_data").mkdir()
        (tmp_path / "app_data" / RECORD_NAME).write_text("not json", encoding="utf-8")

        assert zoom.shown_part(_video(tmp_path)) is None


class TestMeasuring:
    def test_measuring_runs_off_the_callers_thread(self, tmp_path):
        started = []
        zoom = _zoom(tmp_path, start_thread=lambda **kwargs: started.append(kwargs))

        zoom.measure_later(_video(tmp_path))

        assert len(started) == 1

    def test_a_video_already_waiting_to_be_measured_is_not_asked_for_twice(self, tmp_path):
        started = []
        zoom = _zoom(tmp_path, start_thread=lambda **kwargs: started.append(kwargs))
        video = _video(tmp_path)

        zoom.measure_later(video)
        zoom.measure_later(video)

        assert len(started) == 1

    def test_shown_part_now_measures_on_the_callers_thread_and_keeps_it(self, tmp_path):
        measures = _Measures()
        video = _video(tmp_path)
        zoom = _zoom(tmp_path, measures, start_thread=lambda **kwargs: None)

        assert zoom.shown_part_now(video) == PILLARBOXED
        assert zoom.shown_part_now(video) == PILLARBOXED
        assert measures.measured == [video]


def test_the_record_lives_in_the_librarys_app_data_for_funestra(tmp_path, monkeypatch):
    monkeypatch.delenv(RECORD_ENV, raising=False)
    zoom = zoom_for_the_library(tmp_path, measure=_Measures(), start_thread=_at_once)

    zoom.shown_part_now(_video(tmp_path))

    assert (tmp_path / "app_data" / "funestra" / RECORD_NAME).is_file()


def test_a_test_run_that_names_a_record_of_its_own_leaves_the_librarys_record_alone(tmp_path, monkeypatch):
    the_runs_own = tmp_path / "the_run" / "black_margins.json"
    monkeypatch.setenv(RECORD_ENV, str(the_runs_own))
    zoom = zoom_for_the_library(tmp_path / "library", measure=_Measures(), start_thread=_at_once)

    zoom.shown_part_now(_video(tmp_path))

    assert the_runs_own.is_file()
    assert not (tmp_path / "library" / "app_data" / "funestra" / RECORD_NAME).exists()


def test_a_computer_with_no_library_zooms_nothing():
    assert zoom_for_the_library(None) is ZOOMS_NOTHING


def test_a_record_written_keeps_what_another_funestra_wrote_meanwhile(tmp_path):
    first, second = _video(tmp_path, "one.mp4"), _video(tmp_path, "two.mp4")
    one_funestra, another = _zoom(tmp_path), _zoom(tmp_path)
    one_funestra.shown_part(first)

    another.measure_later(first)
    one_funestra.measure_later(second)

    assert _zoom(tmp_path).shown_part(first) == PILLARBOXED
    assert _zoom(tmp_path).shown_part(second) == PILLARBOXED


def test_a_video_redated_since_it_was_measured_is_measured_again(tmp_path):
    video = _video(tmp_path)
    _zoom(tmp_path).measure_later(video)

    os.utime(video, ns=(1, 1))

    assert _zoom(tmp_path).shown_part(video) is None



def test_a_flick_waited_on_is_measured_at_the_priority_of_something_he_waits_for_and_the_rest_behind_him(
        tmp_path, monkeypatch):
    asked: list[tuple[Path, object]] = []
    monkeypatch.setattr(zoom_to_fit, "shown_part_of",
                        lambda video, *, prober: asked.append((video, prober)))
    zoom = ZoomToFit(tmp_path / RECORD_NAME, start_thread=_at_once)
    waited_on, for_later = _video(tmp_path, "one.mp4"), _video(tmp_path, "two.mp4")

    zoom.shown_part_now(waited_on)
    zoom.measure_later(for_later)

    assert asked == [(waited_on, WHILE_HE_WAITS), (for_later, BEHIND_HIM)]


def test_a_video_measured_since_it_was_queued_is_not_measured_again(tmp_path):
    measures, queued = _Measures(), []
    zoom = _zoom(tmp_path, measures, start_thread=lambda *, target, name: queued.append(target))
    video = _video(tmp_path)
    zoom.measure_later(video)
    zoom.shown_part_now(video)

    queued[0]()

    assert measures.measured == [video]
