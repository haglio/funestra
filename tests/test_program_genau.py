from __future__ import annotations

from pathlib import Path

from app_support.black_margins import ShownPart
from program_fakes import Standalone

from funestra.flick_list import RELOAD_FLICKS
from funestra.flick_overlay import BACKDROP_OVERLAY_ID
from funestra.funestra_verbs import RELOAD_PLAYLIST
from funestra.modes import MainMode
from funestra.playlist import PlaylistItem, write_playlist

PILLARBOXED = ShownPart(1440, 1080, 240, 0)


class _KnownMargins:
    def __init__(self, shown_parts: dict[Path, ShownPart]) -> None:
        self.shown_parts = shown_parts

    def shown_part_now(self, video: Path) -> ShownPart | None:
        return self.shown_parts.get(video)


def test_it_opens_on_kino_playing_its_list(tmp_path):
    standalone = Standalone(tmp_path)

    standalone.send("NEXT")

    assert standalone.funestra.showing == MainMode.KINO
    assert standalone.funestra.playback.current_video == standalone.slides[1]
    assert not standalone.genaus_frame_is_up


def test_show_genau_puts_genaus_frame_over_the_window(tmp_path):
    standalone = Standalone(tmp_path)
    standalone.write_flicks("alpha", "beta")

    standalone.send(RELOAD_FLICKS, "SHOW genau")

    assert standalone.funestra.showing == MainMode.GENAU
    assert standalone.genaus_frame_is_up


def test_genau_decodes_each_flick_as_the_image_inside_the_black_margins_drawn_into_it(tmp_path):
    alpha = Path("C:/example/flicks/alpha.mp4")
    standalone = Standalone(tmp_path, zoom=_KnownMargins({alpha: PILLARBOXED}))
    standalone.write_flicks("alpha")

    standalone.send(RELOAD_FLICKS, "SHOW genau")

    assert (alpha, PILLARBOXED) in standalone.decoded


def test_show_kino_takes_genaus_frame_down_and_finds_the_list_where_it_was_left(tmp_path):
    standalone = Standalone(tmp_path)
    standalone.write_flicks("alpha", "beta")
    standalone.send("NEXT", RELOAD_FLICKS, "SHOW genau")

    standalone.send("NEXT", "SHOW kino")

    assert standalone.funestra.playback.current_video == standalone.slides[1]
    assert not standalone.genaus_frame_is_up
    assert BACKDROP_OVERLAY_ID not in standalone.engine.overlays


def test_genau_shown_before_the_app_wrote_any_flicks_covers_the_window_in_black(tmp_path):
    standalone = Standalone(tmp_path)

    standalone.send("SHOW genau")

    assert BACKDROP_OVERLAY_ID in standalone.engine.overlays
    assert not standalone.genaus_frame_is_up


def test_a_step_while_genau_shows_and_has_no_flicks_leaves_the_list_where_it_was(tmp_path):
    standalone = Standalone(tmp_path)
    standalone.send("SHOW genau")

    standalone.send("NEXT", "SHOW kino")

    assert standalone.funestra.playback.current_video == standalone.slides[0]


def test_genau_shown_with_no_flicks_puts_up_its_first_once_the_app_writes_them(tmp_path):
    standalone = Standalone(tmp_path)
    standalone.send("SHOW genau")

    standalone.write_flicks("alpha")
    standalone.send(RELOAD_FLICKS)

    assert standalone.genaus_frame_is_up


def test_with_genau_shown_the_huds_row_runs_through_genaus_flick(tmp_path):
    standalone = Standalone(tmp_path, hud=True)
    standalone.write_flicks("alpha")

    standalone.send(RELOAD_FLICKS, "SHOW genau")

    assert standalone.funestra.hud.scrubber_row.loop[1] == 4


def test_back_in_kino_the_huds_row_runs_through_the_item_again(tmp_path):
    standalone = Standalone(tmp_path, hud=True)
    standalone.write_flicks("alpha")
    standalone.send(RELOAD_FLICKS, "SHOW genau")

    standalone.send("SHOW kino")

    assert standalone.funestra.hud.scrubber_row == standalone.funestra.scrubber_row()


class TestStartedOnNoPlaylist:
    def test_kino_plays_nothing_and_covers_the_window_in_black(self, tmp_path):
        standalone = Standalone(tmp_path, hud=True, playing=0)

        standalone.send("NEXT", "PREV")

        assert standalone.engine.opened == []
        assert BACKDROP_OVERLAY_ID in standalone.engine.overlays

    def test_its_lock_and_hold_let_go_of_nothing_without_a_fault(self, tmp_path):
        standalone = Standalone(tmp_path, playing=0)

        standalone.send("LOCK_ON", "LOCK_OFF", "HOLD_ON", "HOLD_OFF")

        assert standalone.engine.opened == []

    def test_it_says_nothing_of_an_item_while_it_has_none(self, tmp_path):
        standalone = Standalone(tmp_path, playing=0)

        standalone.send("NEXT")

        assert "video=" not in standalone.status.read_text(encoding="utf-8")

    def test_kino_plays_the_list_once_the_app_writes_it_and_reloads(self, tmp_path):
        standalone = Standalone(tmp_path, hud=True, playing=0)
        standalone.send("NEXT")

        write_playlist(standalone.playlist, [PlaylistItem(slide) for slide in standalone.slides])
        standalone.send(RELOAD_PLAYLIST)

        assert standalone.engine.opened == [standalone.slides[0]]
        assert BACKDROP_OVERLAY_ID not in standalone.engine.overlays
        assert standalone.status.exists()

    def test_genau_plays_its_flicks_over_it(self, tmp_path):
        standalone = Standalone(tmp_path, hud=True, playing=0)
        standalone.write_flicks("alpha")

        standalone.send(RELOAD_FLICKS, "SHOW genau")

        assert standalone.genaus_frame_is_up
