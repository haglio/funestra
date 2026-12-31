from __future__ import annotations

from pathlib import Path

from app_support.bell import ring
from app_support.threading_utils import wait_until

from funestra.radio import Radio, RadioFile, radio_file_for, read_radio, write_radio
from funestra.testing import FakeStation


def test_a_radio_file_reads_back_the_stations_written_to_it(tmp_path):
    stations = [[tmp_path / "alpha one.mp4", tmp_path / "alpha two.mp4"], [tmp_path / "beta.mp4"]]

    write_radio(tmp_path / "portrait_playlist.radio.tsv", stations)

    assert read_radio(tmp_path / "portrait_playlist.radio.tsv") == stations


def test_a_funestras_radio_file_sits_beside_its_playlist():
    playlist = Path("state") / "portrait_playlist.tsv"

    assert radio_file_for(playlist) == Path("state") / "portrait_playlist.radio.tsv"


def test_a_radio_file_that_is_not_there_is_no_stations(tmp_path):
    assert read_radio(tmp_path / "landscape_playlist.radio.tsv") == []


def test_a_line_that_names_no_station_and_clip_is_passed_over(tmp_path):
    radio = tmp_path / "portrait_playlist.radio.tsv"
    radio.write_text("0\tone.mp4\n\nnot a station\n1\t\n1\ttwo.mp4\n", encoding="utf-8")

    assert read_radio(radio) == [[Path("one.mp4")], [Path("two.mp4")]]


def a_radio(stations=(["a.mp4"], ["b.mp4"], ["c.mp4"]), *, together=False):
    opened: list[FakeStation] = []

    def open_station(videos):
        opened.append(FakeStation(videos))
        return opened[-1]

    radio = Radio(open_station, together=together)
    radio.take([[Path(video) for video in videos] for videos in stations])
    radio.tick(silent=None, level=None, paused=False)
    return radio, opened


SILENT, SOUNDING, BETWEEN = True, False, None


def heard(opened: list[FakeStation]) -> list[int | None]:
    return [station.heard_at for station in opened]


def test_something_silent_coming_up_tunes_the_first_station_in_at_the_funestras_level():
    radio, opened = a_radio()

    radio.tick(silent=SILENT, level=70, paused=False)

    assert heard(opened) == [70, None, None]


def test_a_radio_playing_its_stations_together_tunes_every_one_in_under_something_silent():
    radio, opened = a_radio(together=True)

    radio.tick(silent=SILENT, level=70, paused=False)

    assert heard(opened) == [70, 70, 70]


def ticked(radio: Radio, *showing: bool | None, level: int | None = 70) -> None:
    for kind in showing:
        radio.tick(silent=kind, level=level, paused=False)


def test_the_radio_is_out_of_earshot_while_a_video_with_sound_plays():
    radio, opened = a_radio()

    ticked(radio, SILENT, SOUNDING)

    assert heard(opened) == [None, None, None]


def test_something_silent_after_a_video_with_sound_tunes_the_next_station_in_and_the_last_comes_round_to_the_first():
    radio, opened = a_radio()

    tuned = []
    for _ in range(4):
        ticked(radio, SILENT)
        tuned.append(heard(opened))
        ticked(radio, SOUNDING)

    assert tuned == [[70, None, None], [None, 70, None], [None, None, 70], [70, None, None]]


def test_silent_items_one_after_another_stay_on_the_one_station_through_the_gap_between_them():
    radio, opened = a_radio()
    ticked(radio, SILENT, SOUNDING)

    for kind in (SILENT, BETWEEN, SILENT, BETWEEN, SILENT):
        ticked(radio, kind)
        assert heard(opened) == [None, 70, None]


def test_an_app_that_still_tells_of_an_image_is_heard():
    radio, opened = a_radio()

    radio.tick(image=True, level=70, paused=False)

    assert heard(opened) == [70, None, None]


def test_a_muted_funestra_hears_no_station():
    radio, opened = a_radio()

    ticked(radio, SILENT, level=None)

    assert heard(opened) == [None, None, None]


def test_every_station_holds_still_with_the_room_and_goes_on_after():
    radio, opened = a_radio()

    radio.tick(silent=SOUNDING, level=70, paused=True)
    assert [station.paused for station in opened] == [True, True, True]
    radio.tick(silent=SOUNDING, level=70, paused=False)
    assert [station.paused for station in opened] == [False, False, False]


def test_stations_dealt_anew_take_the_old_ones_place():
    radio, opened = a_radio()

    radio.take([[Path("d.mp4")], [Path("e.mp4")], [Path("f.mp4")]])
    ticked(radio, SOUNDING)

    assert [station.closed for station in opened] == [True, True, True, False, False, False]
    assert [station.videos for station in opened[3:]] == [[Path("d.mp4")], [Path("e.mp4")],
                                                        [Path("f.mp4")]]


def test_a_radio_closed_lets_every_station_go():
    radio, opened = a_radio()

    radio.close()

    assert [station.closed for station in opened] == [True, True, True]


def test_stations_that_cannot_be_opened_yet_open_once_they_can():
    sound = {"live": False}
    opened: list[FakeStation] = []

    def open_station(videos):
        if not sound["live"]:
            return None
        opened.append(FakeStation(videos))
        return opened[-1]

    radio = Radio(open_station)
    radio.take([[Path("a.mp4")], [Path("b.mp4")]])
    ticked(radio, SILENT)
    assert opened == []

    sound["live"] = True
    ticked(radio, SILENT)

    assert heard(opened) == [70, None]


def test_a_station_that_will_not_open_leaves_the_radio_quiet_and_is_asked_for_once(caplog):
    asked: list[list[Path]] = []

    def open_station(videos):
        asked.append(videos)
        raise OSError("The engine (libmpv) could not be loaded.")

    radio = Radio(open_station)
    radio.take([[Path("a.mp4")], [Path("b.mp4")]])

    ticked(radio, SILENT, SOUNDING, SILENT)

    assert asked == [[Path("a.mp4")]]
    assert "could not be loaded" in caplog.text


def test_a_radio_file_hands_on_its_stations_when_it_appears_changes_and_goes(tmp_path):
    path = tmp_path / "portrait_playlist.radio.tsv"
    radio_file = RadioFile(path)
    assert radio_file.changed() is None

    write_radio(path, [[tmp_path / "a.mp4"]])
    assert _the_next_change(radio_file) == [[tmp_path / "a.mp4"]]
    assert radio_file.changed() is None

    write_radio(path, [[tmp_path / "a.mp4"], [tmp_path / "bb.mp4"]])
    assert _the_next_change(radio_file) == [[tmp_path / "a.mp4"], [tmp_path / "bb.mp4"]]

    path.unlink()
    ring(path)
    assert _the_next_change(radio_file) == []
    radio_file.close()


def _the_next_change(radio_file: RadioFile) -> list[list[Path]]:
    seen: list[list[list[Path]] | None] = []
    wait_until(lambda: seen.append(radio_file.changed()) or seen[-1] is not None)
    return seen[-1]


def test_a_radio_file_is_read_only_when_its_bell_rings(tmp_path):
    path = tmp_path / "portrait_playlist.radio.tsv"
    radio_file = RadioFile(path)
    radio_file.changed()

    path.write_text(f"0\t{tmp_path / 'a.mp4'}\n", encoding="utf-8")
    write_radio(tmp_path / "landscape_playlist.radio.tsv", [[tmp_path / "b.mp4"]])

    assert radio_file.changed() is None
    ring(path)
    assert _the_next_change(radio_file) == [[tmp_path / "a.mp4"]]
    radio_file.close()


def test_the_stations_that_did_open_beside_one_that_would_not_are_let_go():
    opened: list[FakeStation] = []

    def open_station(videos):
        if videos == [Path("b.mp4")]:
            raise OSError("The engine (libmpv) could not be loaded.")
        opened.append(FakeStation(videos))
        return opened[-1]

    radio = Radio(open_station)
    radio.take([[Path("a.mp4")], [Path("b.mp4")]])

    ticked(radio, SILENT)

    assert [station.closed for station in opened] == [True]


class _Later:
    def __init__(self) -> None:
        self.jobs: list[tuple] = []

    def __call__(self, work, then=None) -> None:
        self.jobs.append((work, then))

    def run(self) -> None:
        jobs, self.jobs = self.jobs, []
        for work, then in jobs:
            done = work()
            if then is not None:
                then(done)


def _a_radio_opened_later(*deal: str):
    opened: list[FakeStation] = []

    def open_station(videos):
        opened.append(FakeStation(videos))
        return opened[-1]

    later = _Later()
    radio = Radio(open_station, behind=later)
    radio.take([[Path(name)] for name in deal])
    return radio, later, opened


def test_stations_are_opened_off_the_loop_and_tuned_in_once_they_are_handed_back():
    radio, later, opened = _a_radio_opened_later("a.mp4", "b.mp4")

    ticked(radio, SILENT, SILENT, SILENT)
    opened_on_the_loop, asked = len(opened), len(later.jobs)
    later.run()
    ticked(radio, SILENT)

    assert (opened_on_the_loop, asked) == (0, 1)
    assert heard(opened) == [70, None]


def test_stations_handed_back_after_others_were_dealt_are_let_go():
    radio, later, opened = _a_radio_opened_later("a.mp4")
    ticked(radio, SILENT)

    radio.take([[Path("b.mp4")]])
    later.run()
    ticked(radio, SILENT)
    later.run()
    ticked(radio, SILENT)

    assert [(station.videos, station.closed) for station in opened] == [
        ([Path("a.mp4")], True), ([Path("b.mp4")], False)]
    assert heard(opened) == [None, 70]


def test_a_radio_closed_lets_its_stations_go_off_the_loop():
    radio, later, opened = _a_radio_opened_later("a.mp4")
    ticked(radio, SILENT)
    later.run()

    radio.close()
    closed_on_the_loop = opened[0].closed
    later.run()

    assert (closed_on_the_loop, opened[0].closed) == (False, True)
