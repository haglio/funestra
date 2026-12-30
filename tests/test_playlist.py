from __future__ import annotations

import threading
from contextlib import contextmanager
from pathlib import Path

import pytest

import funestra.playlist
from funestra.playlist import (
    Playlist,
    PlaylistItem,
    item_from_line,
    item_line,
    read_playlist,
    write_playlist,
)
from funestra.up_next import put_up_next


class TestReadPlaylist:
    def test_parses_video_and_funscript_pairs(self, tmp_path):
        playlist = tmp_path / "main_player_playlist.tsv"
        playlist.write_text(
            "C:/vids/a.mp4\tC:/scripts/a.funscript\n"
            "C:/vids/b.mp4\t\n"
            "C:/vids/c.mp4\n",
            encoding="utf-8",
        )

        result = read_playlist(playlist)

        assert [item.path for item in result] == [
            Path("C:/vids/a.mp4"), Path("C:/vids/b.mp4"), Path("C:/vids/c.mp4"),
        ]
        assert result[0].funscript == Path("C:/scripts/a.funscript")
        assert result[1].funscript is None
        assert result[2].funscript is None

    def test_a_playlist_a_crash_damaged_reads_as_empty(self, tmp_path):
        playlist = tmp_path / "main_player_playlist.tsv"
        playlist.write_bytes(b"\xff\xfeC:/vids/a.mp4")

        assert list(read_playlist(playlist)) == []

    def test_skips_blank_and_comment_lines(self, tmp_path):
        playlist = tmp_path / "main_player_playlist.tsv"
        playlist.write_text(
            "# header comment\n"
            "\n"
            "C:/vids/a.mp4\tC:/scripts/a.funscript\n",
            encoding="utf-8",
        )

        result = read_playlist(playlist)

        assert len(result) == 1

    def test_a_playlist_that_is_not_there_plays_nothing(self, tmp_path):
        assert read_playlist(tmp_path / "nope.tsv") == []


class TestAnItemIsAlsoThePairItWas:
    def test_unpacks_and_indexes_as_the_pair(self):
        item = PlaylistItem(Path("C:/vids/a.mp4"), Path("C:/scripts/a.funscript"))

        video, funscript = item

        assert (video, funscript) == (item.path, item.funscript)
        assert item[0] == item.path
        assert item == (Path("C:/vids/a.mp4"), Path("C:/scripts/a.funscript"))

    def test_the_funscript_is_optional(self):
        assert PlaylistItem(Path("C:/vids/a.mp4")).funscript is None

    def test_an_image_with_places_still_unpacks_as_its_pair(self):
        item = PlaylistItem(Path("C:/out/a.png"), points_of_interest=((0.1, 0.2, 0.3, 0.4),))

        video, funscript = item

        assert (video, funscript) == (Path("C:/out/a.png"), None)
        assert item == (Path("C:/out/a.png"), None)

    def test_two_images_whose_only_difference_is_their_places_are_two_items(self):
        bare = PlaylistItem(Path("C:/out/a.png"))
        placed = PlaylistItem(Path("C:/out/a.png"), points_of_interest=((0.1, 0.2, 0.3, 0.4),))

        assert bare != placed
        assert placed == PlaylistItem(Path("C:/out/a.png"), points_of_interest=[[0.1, 0.2, 0.3, 0.4]])


class TestOneLineOneItem:
    def test_a_scripted_item_carries_its_script_after_a_tab(self):
        item = PlaylistItem(Path("C:/vids/a.mp4"), Path("C:/scripts/a.funscript"))

        assert item_line(item) == f"{Path('C:/vids/a.mp4')}\t{Path('C:/scripts/a.funscript')}"
        assert item_from_line(item_line(item)) == item

    def test_an_unscripted_item_is_the_path_alone(self):
        item = PlaylistItem(Path("C:/vids/My Clip.mp4"))

        assert item_line(item) == str(Path("C:/vids/My Clip.mp4"))
        assert item_from_line(item_line(item)) == item

    def test_a_trailing_tab_is_no_script(self):
        assert item_from_line("C:/vids/a.mp4\t  ") == PlaylistItem(Path("C:/vids/a.mp4"))

    def test_a_line_naming_nothing_is_no_item(self):
        assert item_from_line("") is None
        assert item_from_line("\tC:/scripts/a.funscript") is None

    def test_an_image_carries_the_places_it_punches_in_on_after_a_second_tab(self):
        item = PlaylistItem(Path("C:/out/a.png"),
                            points_of_interest=((0.1, 0.2, 0.3, 0.4), (0.5, 0.25, 0.75, 1.0)))

        assert item_line(item) == f"{Path('C:/out/a.png')}\t\t0.1,0.2,0.3,0.4;0.5,0.25,0.75,1"
        assert item_from_line(item_line(item)).points_of_interest == item.points_of_interest


class TestWritePlaylist:
    def test_what_is_written_is_what_is_read_back(self, tmp_path):
        items = [
            PlaylistItem(tmp_path / "a.mp4", tmp_path / "a.funscript"),
            PlaylistItem(tmp_path / "b.mp4"),
        ]
        playlist = tmp_path / "state" / "portrait_playlist.tsv"

        write_playlist(playlist, items)

        assert read_playlist(playlist) == items

    def test_the_file_is_one_item_per_line_with_no_column_for_a_missing_script(self, tmp_path):
        playlist = tmp_path / "playlist.tsv"

        write_playlist(playlist, [PlaylistItem(Path("C:/vids/a.mp4")),
                                  PlaylistItem(Path("C:/vids/b.mp4"), Path("C:/s/b.funscript"))])

        assert playlist.read_text(encoding="utf-8") == (
            f"{Path('C:/vids/a.mp4')}\n{Path('C:/vids/b.mp4')}\t{Path('C:/s/b.funscript')}\n")

    def test_rewriting_replaces_the_whole_list(self, tmp_path):
        playlist = tmp_path / "playlist.tsv"
        write_playlist(playlist, [PlaylistItem(Path("C:/vids/a.mp4")), PlaylistItem(Path("C:/vids/b.mp4"))])

        write_playlist(playlist, [PlaylistItem(Path("C:/vids/c.mp4"))])

        assert [item.path for item in read_playlist(playlist)] == [Path("C:/vids/c.mp4")]
        assert not (tmp_path / "playlist.tmp").exists()

    def test_a_playlist_lands_though_a_funestra_is_partway_through_reading_it(self, tmp_path):
        playlist = tmp_path / "portrait_playlist.tsv"
        write_playlist(playlist, [PlaylistItem(Path("C:/vids/before.mp4"))])

        with _held_open_for(playlist, 0.1):
            write_playlist(playlist, [PlaylistItem(Path("C:/vids/after.mp4"))])

        assert [item.path for item in read_playlist(playlist)] == [Path("C:/vids/after.mp4")]

    def test_a_playlist_a_funestra_keeps_open_past_the_budget_is_refused_out_loud(
            self, tmp_path, monkeypatch):
        playlist = tmp_path / "portrait_playlist.tsv"
        write_playlist(playlist, [PlaylistItem(Path("C:/vids/before.mp4"))])
        monkeypatch.setattr(funestra.playlist, "READER_HOLD_BUDGET_S", 0.05)

        with playlist.open(encoding="utf-8"), pytest.raises(OSError, match="portrait_playlist"):
            write_playlist(playlist, [PlaylistItem(Path("C:/vids/after.mp4"))])


class TestTheLoopAListIs:
    @pytest.mark.parametrize("loop", ["", "seed", "action"])
    def test_rides_in_the_same_file_as_its_items(self, tmp_path, loop):
        playlist = tmp_path / "portrait_playlist.tsv"
        items = [PlaylistItem(Path("C:/vids/a.mp4"))]

        write_playlist(playlist, Playlist(items, loop=loop))

        assert read_playlist(playlist) == items
        assert read_playlist(playlist).loop == loop

    def test_is_unsaid_by_a_list_whose_writer_names_none(self, tmp_path):
        playlist = tmp_path / "portrait_playlist.tsv"

        write_playlist(playlist, [PlaylistItem(Path("C:/vids/a.mp4"))])

        assert read_playlist(playlist).loop is None

    def test_is_a_line_every_earlier_reader_passes_over(self, tmp_path):
        playlist = tmp_path / "portrait_playlist.tsv"

        write_playlist(playlist, Playlist([PlaylistItem(Path("C:/vids/a.mp4"))], loop="seed"))

        assert playlist.read_text(encoding="utf-8").splitlines()[0] == "#loop=seed"


@contextmanager
def _held_open_for(path: Path, seconds: float):
    reader = path.open(encoding="utf-8")
    release = threading.Timer(seconds, reader.close)
    release.start()
    try:
        yield
    finally:
        release.join()


class TestAnItemGenauPlays:
    FLICK = PlaylistItem(Path("C:/out/flick one.mp4"), in_genau=True)

    def test_its_line_brings_it_back_as_genaus(self):
        read = item_from_line(item_line(self.FLICK))

        assert (read, read.in_genau, read.points_of_interest) == (self.FLICK, True, ())

    def test_it_is_another_item_than_the_same_file_played_by_kino(self):
        assert self.FLICK != PlaylistItem(self.FLICK.path)

    def test_it_says_so_when_it_is_written_out(self):
        assert repr(self.FLICK).endswith("in_genau=True)")


class TestPutUpNext:
    def test_a_new_item_goes_right_after_the_one_up_and_the_one_up_stays(self):
        items = ["a", "b", "c"]

        assert put_up_next(items, 0, "x", None) == 0
        assert items == ["a", "x", "b", "c"]

    def test_an_item_listed_after_the_one_up_is_moved_there(self):
        items = ["a", "b", "c", "d"]

        assert put_up_next(items, 0, "d", 3) == 0
        assert items == ["a", "d", "b", "c"]

    def test_an_item_listed_before_the_one_up_is_moved_and_the_one_up_stays_up(self):
        items = ["a", "b", "c", "d"]

        up = put_up_next(items, 2, "a", 0)

        assert items[up] == "c"
        assert items == ["b", "c", "a", "d"]

    def test_the_item_already_up_is_left_where_it_is(self):
        items = ["a", "b", "c"]

        assert put_up_next(items, 1, "b", 1) == 1
        assert items == ["a", "b", "c"]
