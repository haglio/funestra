from __future__ import annotations

import builtins
import io
import json
import logging
import os
import queue
import threading
import time
from dataclasses import replace
from pathlib import Path
from typing import NamedTuple
from unittest.mock import patch

import numpy as np
import pytest
from app_support.bell import ring
from app_support.file_channel import append_command
from app_support.osr2_slot import Osr2Slot
from app_support.threading_utils import start_daemon_thread, wait_until
from funestra_fakes import WorkerTheTestRuns, stamped_long_ago
from host_controls_fakes import AHost, middle_of
from PIL import Image

from funestra.cloud_playback import PLAYS_FROM_DISK
from funestra.flick_overlay import (
    BACKDROP_OVERLAY_ID,
    FIRST_TILE_OVERLAY_ID,
    FlickFrame,
)
from funestra.frame_scaling import scaled_bgra
from funestra.funestra import Channels, Funestra, User, UsersFrames, osr2_line
from funestra.funestra_setup import FunestraSetup
from funestra.funestra_verbs import LOCK_PRESSED, set_fill_height
from funestra.hud_button import Button
from funestra.hud_corners import CORNER_PLUS_OVERLAY_ID
from funestra.hud_kinds import HudFacts, HudKind, slideshow_title
from funestra.hud_minimize import BUTTON, FLASH_S, collapsed_hud
from funestra.hud_overlay import HUD_OVERLAY_ID
from funestra.hud_placement import HudEdge
from funestra.hud_row import PARTS_Y
from funestra.loop_dial import DIAL_SIZE
from funestra.main_hud import ModeHud
from funestra.modes import LengthMode, MainMode, Osr2State
from funestra.osr2_visualizer import DriveHud, DrivePublisher, publish_drive, read_drive
from funestra.outside_buttons import OutsideButtons
from funestra.playhead import FIGURE_SPACE
from funestra.playlist import Playlist, PlaylistItem, read_playlist, write_playlist
from funestra.pointer import OMNIPAUSE_TOGGLE, PRESSED_AGAIN
from funestra.radio import radio_file_for, write_radio
from funestra.runs_here import AddsNothing
from funestra.satellite_hud import MARGIN, HudModel, hud_text
from funestra.scrubber_bar import SCRUBBER_HEIGHT
from funestra.session_quit import SESSION_QUIT
from funestra.testing import FakeEngine
from funestra.volume import (
    PAD,
    VOLUME_CONTROL_H,
    VOLUME_CONTROL_W,
    VolumeHud,
    volume_control_xy,
)
from funestra.zoom_to_fit import ZOOMS_NOTHING

WINDOW = (640, 480)


def _on_the_row(funestra, engine, part: str = "track", *, along: int | None = None):
    left, top, _bgra = engine.overlays[HUD_OVERLAY_ID]
    row = funestra.hud.row
    x, y, width, height = row.rect
    if part == "track":
        x0, x1 = row.track
        return left + x + (along if along is not None else (x0 + x1) // 2), top + y + height - 4
    if part == "dial":
        return left + x + row.dial + DIAL_SIZE - 3, top + y + PARTS_Y + DIAL_SIZE // 2
    cx, cy = volume_control_xy(viewport_w=width, viewport_h=height, timeline_h=SCRUBBER_HEIGHT)
    across = 4 if part == "speaker" else VOLUME_CONTROL_W - PAD
    return left + x + cx + across, top + y + cy + VOLUME_CONTROL_H // 2


def _videos(tmp_path: Path, *names: str) -> list[Path]:
    videos = []
    for name in names:
        video = tmp_path / f"{name}.mp4"
        video.write_bytes(b"")
        videos.append(video)
    return videos


class _Wanted(NamedTuple):
    hud: bool = False
    in_a_session: bool = False
    message: bool = False


def _channels(tmp_path: Path, lines: list[str], *, commands: str = "QUIT\n",
              **wanted) -> Channels:
    wants = _Wanted(**wanted)
    (tmp_path / "playlist.tsv").write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
    (tmp_path / "cmd.txt").write_text(commands, encoding="utf-8")
    return Channels(
        playlist=tmp_path / "playlist.tsv",
        command=tmp_path / "cmd.txt",
        paused=tmp_path / "paused.txt",
        status=tmp_path / "status.txt",
        notice=tmp_path / "notice.txt" if wants.message else None,
        hud=tmp_path / "portrait_hud.json" if wants.hud else None,
        dashboard_cmd=tmp_path / "dashboard_cmd.txt" if wants.hud or wants.in_a_session else None,
    )


def _funestra(tmp_path: Path, lines: list[str], *, audible: bool = True, tiles: bool = False,
              setup_choices: dict | None = None,
              **channel_choices) -> tuple[Funestra, FakeEngine]:
    channels = _channels(tmp_path, lines, **channel_choices)
    engine = FakeEngine()
    return Funestra(engine,
        FunestraSetup(
            channels=channels,
            playlist=read_playlist(channels.playlist),
            audible=audible,
            tiles=tiles,
            **(setup_choices or {}))), engine


def _status(tmp_path: Path) -> str:
    return (tmp_path / "status.txt").read_text(encoding="utf-8")


def _asked(tmp_path: Path) -> list[str]:
    path = tmp_path / "dashboard_cmd.txt"
    return path.read_text(encoding="utf-8").split() if path.exists() else []


def test_one_pass_plays_publishes_and_paints_then_quit_stops_it(tmp_path):
    videos = _videos(tmp_path, "v0", "v1")
    funestra, engine = _funestra(tmp_path, [str(video) for video in videos])

    funestra.tick(viewport=WINDOW)

    assert engine.opened[0] == videos[0]
    assert f"video={videos[0]}" in _status(tmp_path)
    assert funestra.stopped is True
    funestra.close()
    assert engine.closed is True


def test_a_funestra_with_a_sound_of_its_own_publishes_its_level_and_mute(tmp_path):
    videos = _videos(tmp_path, "v0")
    funestra, _engine = _funestra(tmp_path, [str(videos[0])])

    funestra.tick(viewport=WINDOW)

    assert [line for line in _status(tmp_path).splitlines()
            if line.startswith(("volume=", "muted="))] == ["volume=100", "muted=1"]


def test_a_level_and_mute_it_is_handed_are_its_own_from_then_on(tmp_path):
    videos = _videos(tmp_path, "v0")
    funestra, engine = _funestra(tmp_path, [str(videos[0])], commands="SET_VOLUME 60 0\nQUIT\n")

    funestra.tick(viewport=WINDOW)

    assert (engine.volume, engine.muted) == (60, False)
    assert [line for line in _status(tmp_path).splitlines()
            if line.startswith(("volume=", "muted="))] == ["volume=60", "muted=0"]


def test_a_funestra_jumps_to_its_clips_scripting_and_says_so_on_its_notice_channel(tmp_path):
    video = _videos(tmp_path, "v0")[0]
    script = tmp_path / "v0.funscript"
    script.write_text('{"actions": [{"at": 10000, "pos": 0}, {"at": 10300, "pos": 100}, '
                      '{"at": 40000, "pos": 0}, {"at": 40300, "pos": 100}]}', encoding="utf-8")
    funestra, engine = _funestra(tmp_path, [f"{video}\t{script}"],
                                 commands="JUMP_TO_FUNSCRIPT\nNEXT_FUNSCRIPTED\n", message=True)
    engine.duration_ms = 60_000.0
    engine.position_ms = 20_000.0

    funestra.tick(viewport=WINDOW)

    assert engine.position_ms == 40_000.0
    message = (tmp_path / "notice.txt").read_text(encoding="utf-8")
    assert "level=warning" in message
    assert "message=no other funscripted video" in message


def test_a_funestra_given_no_notice_channel_still_jumps(tmp_path):
    video = _videos(tmp_path, "v0")[0]
    script = tmp_path / "v0.funscript"
    script.write_text('{"actions": [{"at": 10000, "pos": 0}, {"at": 10300, "pos": 100}]}',
                      encoding="utf-8")
    funestra, engine = _funestra(tmp_path, [f"{video}\t{script}"], commands="JUMP_TO_FUNSCRIPT\n")
    engine.duration_ms = 60_000.0

    funestra.tick(viewport=WINDOW)

    assert engine.position_ms == 10_000.0
    assert not (tmp_path / "notice.txt").exists()


def test_a_window_wearing_no_hud_draws_nothing_over_its_item(tmp_path):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])

    funestra.tick(viewport=WINDOW)

    assert engine.overlays == {}


def test_the_row_says_where_the_clip_is_and_how_long_it_runs(tmp_path):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])

    funestra.tick(viewport=WINDOW)

    row = funestra.scrubber_row()
    assert (row.position_ms, row.duration_ms) == (0.0, engine.duration_ms)
    assert row.playhead is not None
    assert row.volume is funestra.volume


def test_a_scripted_clips_track_is_filled_across_the_width_the_hud_drew_it_at(tmp_path):
    video = _videos(tmp_path, "v0")[0]
    script = tmp_path / "v0.funscript"
    script.write_text('{"actions": [{"at": 0, "pos": 0}, {"at": 900, "pos": 100}, '
                      '{"at": 2400, "pos": 10}]}', encoding="utf-8")
    funestra, _engine = _funestra(tmp_path, [f"{video}\t{script}"], hud=True)
    _publish_hud(tmp_path)

    funestra.tick(viewport=WINDOW)
    funestra.tick(viewport=WINDOW)

    x0, x1 = funestra.hud.row.track
    assert len(funestra.strip.colors) == x1 - x0


def test_an_image_on_screen_keeps_the_row_saying_how_far_into_its_time_it_is(tmp_path):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                 hud=True)
    _publish_hud(tmp_path)
    engine.showing_image = True
    engine.image_time = (1_000.0, 4_000.0)

    funestra.tick(viewport=WINDOW)

    row = funestra.scrubber_row()
    assert (row.position_ms, row.duration_ms) == (1_000.0, 4_000.0)
    assert row.volume is funestra.volume
    assert funestra.hud.row is not None


def _an_image_up(engine: FakeEngine, elapsed_ms: float = 1_000.0, clip_ms: float = 4_000.0) -> None:
    engine.showing_image = True
    engine.image_time = (elapsed_ms, clip_ms)


def test_the_hud_keeps_its_size_when_an_image_comes_up_after_a_video(tmp_path):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                 hud=True)
    _publish_hud(tmp_path)
    funestra.tick(viewport=WINDOW)
    on_the_video = engine.overlays[HUD_OVERLAY_ID][2].shape

    _an_image_up(engine)
    funestra.tick(viewport=WINDOW)

    assert engine.overlays[HUD_OVERLAY_ID][2].shape == on_the_video


def test_the_hud_keeps_its_size_on_an_image_held_until_something_moves_it(tmp_path):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                 hud=True)
    _publish_hud(tmp_path)
    funestra.tick(viewport=WINDOW)
    on_the_video = engine.overlays[HUD_OVERLAY_ID][2].shape

    _an_image_up(engine, 0.0, 0.0)
    funestra.tick(viewport=WINDOW)

    assert funestra.scrubber_row().playhead is None
    assert engine.overlays[HUD_OVERLAY_ID][2].shape == on_the_video


def test_an_images_row_reads_out_the_time_it_has_had_of_its_time(tmp_path):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                 hud=True)
    _publish_hud(tmp_path)
    _an_image_up(engine, 1_000.0, 4_000.0)

    funestra.tick(viewport=WINDOW)

    assert funestra.scrubber_row().playhead.text == "0:01 / 0:04"


def test_a_press_along_an_images_track_puts_it_that_far_into_its_time(tmp_path):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                 hud=True)
    _publish_hud(tmp_path)
    _an_image_up(engine, 3_000.0, 4_000.0)
    funestra.tick(viewport=WINDOW)
    x0, x1 = funestra.hud.row.track

    funestra.press(*_on_the_row(funestra, engine, along=x0 + (x1 - x0) // 4), viewport=WINDOW)

    assert engine.image_seeks == [pytest.approx(1_000.0, abs=40.0)]
    assert engine.seeks == []


def _radio_beside_the_playlist(tmp_path: Path, *stations: list[str]) -> None:
    write_radio(radio_file_for(tmp_path / "playlist.tsv"),
                [[tmp_path / name for name in names] for names in stations])


def _heard(engine: FakeEngine) -> list[int | None]:
    return [station.heard_at for station in engine.stations]


def test_a_funestras_radio_is_tuned_in_while_an_image_is_up_at_its_own_level(tmp_path):
    _radio_beside_the_playlist(tmp_path, ["a.mp4"], ["b.mp4"], ["c.mp4"])
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                 commands="SET_VOLUME 60 0\n")
    funestra.tick(viewport=WINDOW)
    assert _heard(engine) == [None, None, None]

    _an_image_up(engine)
    funestra.tick(viewport=WINDOW)

    assert _heard(engine) == [60, None, None]


def test_a_funestras_radio_is_tuned_in_under_a_silent_video_and_gives_way_to_one_with_sound(tmp_path):
    _radio_beside_the_playlist(tmp_path, ["a.mp4"], ["b.mp4"])
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                 commands="SET_VOLUME 60 0\n")
    funestra.tick(viewport=WINDOW)

    heard = []
    for engine.has_sound in (False, None, True, False):
        funestra.tick(viewport=WINDOW)
        heard.append(_heard(engine))

    assert heard == [[60, None], [60, None], [None, None], [None, 60]]


def test_a_funestra_left_muted_hears_none_of_its_radio(tmp_path):
    _radio_beside_the_playlist(tmp_path, ["a.mp4"], ["b.mp4"])
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                 commands="")
    _an_image_up(engine)

    funestra.tick(viewport=WINDOW)

    assert _heard(engine) == [None, None]


def test_a_funestra_that_can_never_be_heard_opens_no_radio(tmp_path):
    _radio_beside_the_playlist(tmp_path, ["a.mp4"], ["b.mp4"])
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                 audible=False)
    _an_image_up(engine)

    funestra.tick(viewport=WINDOW)

    assert engine.stations == []


def test_a_funestras_radio_goes_off_when_its_file_goes(tmp_path):
    _radio_beside_the_playlist(tmp_path, ["a.mp4"], ["b.mp4"])
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])
    funestra.tick(viewport=WINDOW)

    gone = radio_file_for(tmp_path / "playlist.tsv")
    gone.unlink()
    ring(gone)

    wait_until(lambda: funestra.tick(viewport=WINDOW)
               or [station.closed for station in engine.stations] == [True, True])


def test_a_funestras_radio_holds_still_with_the_room(tmp_path):
    _radio_beside_the_playlist(tmp_path, ["a.mp4"], ["b.mp4"])
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])
    (tmp_path / "paused.txt").write_text("1", encoding="utf-8")

    funestra.tick(viewport=WINDOW)

    assert [station.paused for station in engine.stations] == [True, True]


def test_a_funestra_closed_lets_its_radio_go(tmp_path):
    _radio_beside_the_playlist(tmp_path, ["a.mp4"], ["b.mp4"])
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])
    funestra.tick(viewport=WINDOW)

    funestra.close()

    assert [station.closed for station in engine.stations] == [True, True]


def test_commands_drain_and_act_before_the_frame_is_published(tmp_path):
    videos = _videos(tmp_path, "v0", "v1")
    funestra, _engine = _funestra(tmp_path, [str(video) for video in videos], commands="NEXT\nQUIT\n")

    funestra.tick(viewport=WINDOW)

    assert f"video={videos[1]}" in _status(tmp_path)


def test_a_new_video_is_in_the_status_file_on_the_pass_it_loads_however_soon(tmp_path):
    videos = _videos(tmp_path, "v0", "v1")
    channels = _channels(tmp_path, [str(video) for video in videos], commands="")
    funestra = Funestra(FakeEngine(), FunestraSetup(
        channels=channels, playlist=read_playlist(channels.playlist), clock=lambda: 100.0))
    funestra.tick(viewport=WINDOW)
    append_command(tmp_path / "cmd.txt", "NEXT")

    funestra.tick(viewport=WINDOW)

    assert f"video={videos[1]}" in _status(tmp_path)


def test_a_status_with_no_new_video_still_waits_out_its_interval(tmp_path):
    videos = _videos(tmp_path, "v0", "v1")
    channels = _channels(tmp_path, [str(video) for video in videos], commands="")
    funestra = Funestra(FakeEngine(), FunestraSetup(
        channels=channels, playlist=read_playlist(channels.playlist), clock=lambda: 100.0))
    funestra.tick(viewport=WINDOW)
    written = (tmp_path / "status.txt").stat().st_mtime_ns
    append_command(tmp_path / "cmd.txt", "SPEED_UP")

    funestra.tick(viewport=WINDOW)

    assert (tmp_path / "status.txt").stat().st_mtime_ns == written


def test_a_change_that_waited_is_in_the_status_file_once_the_interval_is_over_by_the_funestras_clock(tmp_path):
    video, = _videos(tmp_path, "v0")
    channels = _channels(tmp_path, [str(video)], commands="")
    now = [100.0]
    funestra = Funestra(FakeEngine(), FunestraSetup(
        channels=channels, playlist=read_playlist(channels.playlist), clock=lambda: now[0]))
    funestra.tick(viewport=WINDOW)
    before = _status(tmp_path)
    append_command(tmp_path / "cmd.txt", "SPEED_UP")
    funestra.tick(viewport=WINDOW)

    now[0] += 1.0
    funestra.tick(viewport=WINDOW)

    assert _status(tmp_path) != before


def test_a_lock_taken_or_let_go_is_in_the_status_file_on_the_pass_it_changes(tmp_path):
    videos = _videos(tmp_path, "v0", "v1")
    channels = _channels(tmp_path, [str(video) for video in videos], commands="")
    funestra = Funestra(FakeEngine(), FunestraSetup(
        channels=channels, playlist=read_playlist(channels.playlist), clock=lambda: 100.0))
    funestra.tick(viewport=WINDOW)
    said = []
    for verb in ("LOCK_ON", "LOCK_OFF"):
        append_command(tmp_path / "cmd.txt", verb)
        funestra.tick(viewport=WINDOW)
        said.append("locked=1" in _status(tmp_path))

    assert said == [True, False], (
        "a host draws its padlock from the status alone, so a lock waiting out the interval "
        "would leave the padlock a fifth of a second behind the press")


def test_funscripts_turned_off_are_in_the_status_file_on_the_pass_the_press_arrives(tmp_path):
    video, = _videos(tmp_path, "v0")
    script = tmp_path / "v0.funscript"
    script.write_text('{"actions": [{"at": 0, "pos": 0}, {"at": 500, "pos": 90}]}', encoding="utf-8")
    channels = _channels(tmp_path, [f"{video}\t{script}"], commands="")
    funestra = Funestra(FakeEngine(), FunestraSetup(
        channels=channels, playlist=read_playlist(channels.playlist), clock=lambda: 100.0))
    funestra.tick(viewport=WINDOW)
    said = []
    for verb in ("SET_FUNSCRIPTS_ON 1", "SET_FUNSCRIPTS_ON 0"):
        append_command(tmp_path / "cmd.txt", verb)
        funestra.tick(viewport=WINDOW)
        said.append("funscript_driving=1" in _status(tmp_path))

    assert said == [True, False], (
        "an app hands the OSR2 to the Robot Hand from the status alone, so a press waiting out "
        "the interval would leave the funscript driving after it")


def test_a_list_written_under_the_window_is_taken_with_no_verb_sent(tmp_path):
    videos = _videos(tmp_path, "v0", "v1", "v2")
    funestra, _engine = _funestra(tmp_path, [str(videos[0])], commands="")
    (tmp_path / "playlist.tsv").write_text(f"{videos[2]}\n", encoding="utf-8")

    funestra.tick(viewport=WINDOW)

    assert f"video={videos[2]}" in _status(tmp_path)


def test_an_image_the_list_opens_on_brings_its_places_to_the_engine(tmp_path):
    videos = _videos(tmp_path, "v0", "v1")

    _opened, engine = _funestra(tmp_path, [f"{videos[0]}\t\t0.25,0.25,0.5,0.5", str(videos[1])])

    assert engine.points_told == [((0.25, 0.25, 0.5, 0.5),)]


def test_a_list_taken_while_its_image_is_on_screen_brings_that_images_places(tmp_path):
    videos = _videos(tmp_path, "v0", "v1")
    funestra, engine = _funestra(tmp_path, [str(video) for video in videos], commands="")
    (tmp_path / "playlist.tsv").write_text(f"{videos[0]}\t\t0.1,0.1,0.2,0.2\n{videos[1]}\n",
                                           encoding="utf-8")

    funestra.tick(viewport=WINDOW)

    assert engine.points_told == [((0.1, 0.1, 0.2, 0.2),)]


def test_a_reload_is_acted_on_in_the_tick_it_arrives_or_it_would_wipe_the_video_and_funscript_sent_right_after_it(tmp_path):
    videos = _videos(tmp_path, "v0", "v1", "v2")
    funestra, _engine = _funestra(tmp_path, [str(videos[0])], commands="")
    (tmp_path / "playlist.tsv").write_text(f"{videos[0]}\n{videos[2]}\n", encoding="utf-8")
    append_command(tmp_path / "cmd.txt", "RELOAD_PLAYLIST")
    append_command(tmp_path / "cmd.txt", "NEXT")

    funestra.tick(viewport=WINDOW)

    assert f"video={videos[2]}" in _status(tmp_path)


def test_a_verb_handed_over_in_process_does_what_its_line_in_the_command_file_does(tmp_path):
    videos = _videos(tmp_path, "v0", "v1")
    funestra, _engine = _funestra(tmp_path, [str(video) for video in videos], commands="")

    funestra.apply("NEXT")

    assert funestra.playback.current_video == videos[1]


def test_a_verb_marked_as_heard_does_what_the_verb_alone_does(tmp_path):
    videos = _videos(tmp_path, "v0", "v1")
    funestra, _engine = _funestra(tmp_path, [str(video) for video in videos], commands="")

    funestra.apply("NEXT heard")

    assert funestra.playback.current_video == videos[1]


def test_its_status_read_in_process_is_what_its_status_file_says(tmp_path):
    videos = _videos(tmp_path, "v0", "v1")
    funestra, _engine = _funestra(tmp_path, [str(video) for video in videos], commands="NEXT\n")

    funestra.tick(viewport=WINDOW)

    written = dict(line.split("=", 1) for line in _status(tmp_path).splitlines())
    assert {**funestra.status_fields(), "read_at": written["read_at"]} == written


def test_a_list_handed_over_in_process_is_played_as_one_read_off_the_playlist_file(tmp_path):
    videos = _videos(tmp_path, "v0", "v1", "v2")
    funestra, engine = _funestra(tmp_path, [str(videos[0])], commands="")
    places = ((0.1, 0.1, 0.2, 0.2),)

    funestra.take_the_list([PlaylistItem(videos[0]), PlaylistItem(videos[2], None, places)])
    funestra.apply("NEXT")

    assert (funestra.playback.current_video, engine.points_told[-1]) == (videos[2], places)


def _just_moved_on(tmp_path: Path) -> tuple[Funestra, FakeEngine, list[Path]]:
    videos = _videos(tmp_path, "v0", "v1", "v2", "v3")
    funestra, engine = _funestra(tmp_path, [str(video) for video in videos], commands="")
    engine.run_out()
    return funestra, engine, videos


class TestWhatLandsAsTheImageMovesOnByItself:
    def test_a_lock_holds_the_image_on_screen(self, tmp_path):
        funestra, engine, videos = _just_moved_on(tmp_path)

        funestra.apply("LOCK_ON")

        assert engine.on_screen == funestra.playback.current_video == videos[1]

    def test_a_pace_of_nought_holds_the_image_on_screen(self, tmp_path):
        funestra, engine, videos = _just_moved_on(tmp_path)

        funestra.apply("SET_PACE 0")

        assert engine.on_screen == funestra.playback.current_video == videos[1]

    def test_going_back_goes_to_the_image_before_the_one_on_screen(self, tmp_path):
        funestra, engine, videos = _just_moved_on(tmp_path)

        funestra.apply("PREV")

        assert engine.on_screen == videos[0]

    def test_a_trash_drops_the_image_on_screen(self, tmp_path):
        funestra, engine, videos = _just_moved_on(tmp_path)

        funestra.apply("TRASH")

        assert (funestra.playback.playlist, engine.on_screen) == ([videos[0], *videos[2:]], videos[2])

    def test_an_item_asked_for_next_comes_after_the_image_on_screen(self, tmp_path):
        funestra, _engine, videos = _just_moved_on(tmp_path)
        newcomer, = _videos(tmp_path, "newcomer")

        funestra.apply(f"PLAY_NEXT {newcomer}")

        assert funestra.playback.playlist == [*videos[:2], newcomer, *videos[2:]]

    def test_a_list_handed_over_keeps_the_image_on_screen(self, tmp_path):
        funestra, engine, videos = _just_moved_on(tmp_path)

        funestra.take_the_list([PlaylistItem(video) for video in videos])

        assert engine.on_screen == funestra.playback.current_video == videos[1]
        assert engine.staged_next == videos[2]


def test_the_paused_flag_reaches_the_engine_each_pass(tmp_path):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])
    (tmp_path / "paused.txt").write_text("1", encoding="utf-8")

    funestra.tick(viewport=WINDOW)

    assert engine.paused is True


def test_a_command_is_done_on_the_list_that_was_written_before_it(tmp_path):
    a0, a1, b0, b1 = _videos(tmp_path, "a0", "a1", "b0", "b1")
    funestra, _engine = _funestra(tmp_path, [str(a0), str(a1)], commands="")
    funestra.tick(viewport=WINDOW)

    write_playlist(tmp_path / "playlist.tsv", [PlaylistItem(b0), PlaylistItem(b1)])
    append_command(tmp_path / "cmd.txt", "NEXT")
    funestra.tick(viewport=WINDOW)

    assert funestra.playback.current_video == b1


def test_a_paused_flag_already_up_opens_the_engine_paused(tmp_path):
    videos = _videos(tmp_path, "v0")
    channels = _channels(tmp_path, [str(videos[0])])
    channels.paused.write_text("1", encoding="utf-8")

    funestra = Funestra(FakeEngine(),
        FunestraSetup(
            channels=channels,
            playlist=read_playlist(channels.playlist)))

    assert funestra.playback.is_paused is True


class TestTheWindowsClose:
    def test_in_a_session_it_asks_the_session_and_keeps_playing(self, tmp_path):
        funestra, _engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                      commands="", in_a_session=True)

        funestra.close_requested()

        assert funestra.stopped is False
        assert _asked(tmp_path) == [SESSION_QUIT]

    def test_with_no_session_to_ask_it_ends_this_funestra(self, tmp_path):
        funestra, _engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                      commands="")

        funestra.close_requested()

        assert funestra.stopped is True


def _wearing_a_hud(tmp_path, *, audible: bool = True):
    funestra, engine = _funestra(
        tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
        hud=True, audible=audible)
    _publish_hud(tmp_path)
    funestra.tick(viewport=WINDOW)
    return funestra, engine


class TestAPress:
    def test_on_the_track_seeks_the_clip(self, tmp_path):
        funestra, engine = _wearing_a_hud(tmp_path)
        x0, x1 = funestra.hud.row.track

        funestra.press(*_on_the_row(funestra, engine), viewport=WINDOW)

        assert len(engine.seeks) == 1
        assert abs(engine.seeks[0] - engine.duration_ms / 2) <= engine.duration_ms / (x1 - x0)

    def test_dragged_along_the_track_faster_than_the_loop_turns_seeks_once_a_pass(self, tmp_path):
        funestra, engine = _wearing_a_hud(tmp_path)
        x0, x1 = funestra.hud.row.track
        x, y = _on_the_row(funestra, engine, along=x0 + 10)
        funestra.press(x, y, viewport=WINDOW)

        for moved in range(1, 9):
            funestra.motion(x + 10 * moved, y, held=True, viewport=WINDOW)
        sought_before_the_pass = len(engine.seeks)
        funestra.tick(viewport=WINDOW)
        funestra.tick(viewport=WINDOW)

        assert (sought_before_the_pass, len(engine.seeks)) == (1, 2)
        assert engine.seeks[1] == pytest.approx(
            engine.duration_ms * (10 + 80) / (x1 - x0), abs=engine.duration_ms / (x1 - x0))

    def test_let_go_mid_pass_it_seeks_where_it_was_last_dragged_before_the_clip_plays_on(
            self, tmp_path):
        funestra, engine = _wearing_a_hud(tmp_path)
        x0, _x1 = funestra.hud.row.track
        x, y = _on_the_row(funestra, engine, along=x0 + 10)
        funestra.press(x, y, viewport=WINDOW)
        funestra.motion(x + 80, y, held=True, viewport=WINDOW)
        still_held = (len(engine.seeks), engine.paused)

        funestra.release()

        assert still_held == (1, True)
        assert (len(engine.seeks), engine.paused) == (2, False)

    def test_held_on_the_track_holds_the_clip_still_until_let_go(self, tmp_path):
        funestra, engine = _wearing_a_hud(tmp_path)

        funestra.press(*_on_the_row(funestra, engine), viewport=WINDOW)
        held = engine.paused
        funestra.tick(viewport=WINDOW)
        held_through_a_tick = engine.paused
        funestra.release()

        assert (held, held_through_a_tick, engine.paused) == (True, True, False)

    def test_a_paused_clip_stays_paused_after_a_scrub(self, tmp_path):
        funestra, engine = _wearing_a_hud(tmp_path)
        (tmp_path / "paused.txt").write_text("1", encoding="utf-8")
        funestra.tick(viewport=WINDOW)

        funestra.press(*_on_the_row(funestra, engine), viewport=WINDOW)
        funestra.release()
        funestra.tick(viewport=WINDOW)

        assert engine.paused is True

    def test_on_the_speaker_unmutes_this_engine(self, tmp_path):
        funestra, engine = _wearing_a_hud(tmp_path)

        funestra.press(*_on_the_row(funestra, engine, "speaker"), viewport=WINDOW)

        assert engine.muted is False
        assert engine.seeks == []

    def test_on_the_speaker_of_a_silent_build_sets_nothing(self, tmp_path):
        funestra, engine = _wearing_a_hud(tmp_path, audible=False)

        funestra.press(*_on_the_row(funestra, engine, "speaker"), viewport=WINDOW)

        assert engine.muted is True

    def test_held_along_the_slider_keeps_setting_the_level(self, tmp_path):
        funestra, engine = _wearing_a_hud(tmp_path)
        at = _on_the_row(funestra, engine, "slider")

        funestra.press(*at, viewport=WINDOW)
        funestra.motion(*at, held=True, viewport=WINDOW)

        assert engine.volume == 100

    def test_anywhere_off_the_hud_asks_the_session_to_pause_everything(self, tmp_path):
        funestra, engine = _wearing_a_hud(tmp_path)
        left, top, hud = engine.overlays[HUD_OVERLAY_ID]

        funestra.press(left + hud.shape[1] // 2, top + hud.shape[0] + 20, viewport=WINDOW)

        assert _asked(tmp_path) == ["omnipause_toggle"]


class TestANextPressedOnItsHud:
    def test_steps_it_at_once_and_tells_the_session_the_step_is_done(self, tmp_path):
        videos = _videos(tmp_path, "v0", "v1")
        funestra, engine = _funestra(tmp_path, [str(video) for video in videos],
                                     hud=True, commands="")
        _publish_hud(tmp_path, rows=[[{"command": "portrait_next", "glyph": "N",
                                       "tooltip": "Next", "width": 18}]])
        funestra.tick(viewport=WINDOW)
        left, top, _hud = engine.overlays[HUD_OVERLAY_ID]
        (bx, by, bw, bh), _button = next((rect, b) for rect, b in funestra.hud.targets.buttons
                                         if b.command == "portrait_next")

        funestra.press(left + bx + bw // 2, top + by + bh // 2, viewport=WINDOW)

        assert engine.opened[-1] == videos[1]
        told, pressed_at = _asked(tmp_path)
        assert (told, pressed_at[0]) == ("portrait_next", "!")


class TestALockKeyPressedForIt:
    def test_lights_its_hud_s_lock_before_the_session_has_locked(self, tmp_path):
        funestra, _engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                      hud=True, commands="")
        (tmp_path / "portrait_hud.json").write_text(hud_text(HudModel(
            funestra="portrait", kind=HudKind.SATELLITE,
            facts=HudFacts(funestra="portrait", locked=False))), encoding="utf-8")
        funestra.tick(viewport=WINDOW)

        funestra.apply(LOCK_PRESSED)
        funestra.tick(viewport=WINDOW)

        lock = next(b for _rect, b in funestra.hud.targets.buttons if b.command == "portrait_lock")
        assert lock.lit


class TestARightClick:
    def test_off_the_hud_asks_for_nothing_where_a_press_would_pause_everything(self, tmp_path):
        funestra, engine = _wearing_a_hud(tmp_path)
        left, top, hud = engine.overlays[HUD_OVERLAY_ID]

        funestra.right_press(left + hud.shape[1] // 2, top + hud.shape[0] + 20,
                             viewport=WINDOW)

        assert _asked(tmp_path) == []


class TestACornerTheHudIsNotIn:
    def test_a_press_there_asks_the_room_to_open_the_hud_there(self, tmp_path):
        funestra, _engine = _wearing_a_hud(tmp_path)

        funestra.press(WINDOW[0] - 2, WINDOW[1] - 2, viewport=WINDOW)

        assert _asked(tmp_path) == ["portrait_hud_restore_at|lower_right"]

    def test_a_press_beside_the_hud_in_its_own_corner_still_pauses_the_room(self, tmp_path):
        funestra, _engine = _wearing_a_hud(tmp_path)

        funestra.press(2, 2, viewport=WINDOW)

        assert _asked(tmp_path) == ["omnipause_toggle"]

    def test_on_the_main_funestra_the_press_opens_the_main_hud_there(self, tmp_path):
        funestra, _engine, _kino = _main(tmp_path)
        funestra.tick(viewport=WINDOW)

        funestra.press(2, WINDOW[1] - 2, viewport=WINDOW)

        assert _asked(tmp_path) == ["main_hud_restore_at|lower_left"]

    def test_the_pointer_there_puts_a_plus_where_the_minimized_hud_would_sit(self, tmp_path):
        funestra, engine = _wearing_a_hud(tmp_path)
        funestra.motion(WINDOW[0] - 2, WINDOW[1] - 2, held=False, viewport=WINDOW)
        funestra.tick(viewport=WINDOW)
        left, top, plus = engine.overlays[CORNER_PLUS_OVERLAY_ID]
        shown_at = (left + plus.shape[1] - BUTTON, top + plus.shape[0] - BUTTON)

        _publish_hud(tmp_path, hud_corner="lower_right", hud_minimized=True)
        funestra.leave()
        funestra.tick(viewport=WINDOW)

        hud_left, hud_top, _bgra = engine.overlays[HUD_OVERLAY_ID]
        ((x, y, _w, _h), _restore), = funestra.hud.targets.buttons
        assert shown_at == (hud_left + x, hud_top + y)

    def test_the_pointer_leaving_the_window_takes_the_plus_down(self, tmp_path):
        funestra, engine = _wearing_a_hud(tmp_path)
        funestra.motion(WINDOW[0] - 2, WINDOW[1] - 2, held=False, viewport=WINDOW)
        funestra.tick(viewport=WINDOW)

        funestra.leave()
        funestra.tick(viewport=WINDOW)

        assert CORNER_PLUS_OVERLAY_ID not in engine.overlays


class _Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def _minimized_satellite(tmp_path: Path, clock: _Clock) -> tuple[Funestra, FakeEngine]:
    channels = _channels(tmp_path, [str(video) for video in _videos(tmp_path, "scene one", "scene two")],
                         commands="", hud=True)
    _publish_hud(tmp_path, hud_minimized=True)
    engine = FakeEngine()
    return Funestra(engine,
        FunestraSetup(
            channels=channels,
            playlist=read_playlist(channels.playlist),
            clock=clock)), engine


def test_a_minimized_hud_is_not_sent_again_while_only_the_playhead_moves(tmp_path):
    funestra, engine = _minimized_satellite(tmp_path, _Clock())
    funestra.tick(viewport=WINDOW)
    sent = list(engine.overlays_sent)

    for frame in range(5):
        engine.position_ms = 40.0 * (frame + 1)
        funestra.tick(viewport=WINDOW)

    assert (sent, engine.overlays_sent[len(sent):]) == ([HUD_OVERLAY_ID], [])


class TestTheNameOfWhatHasJustStarted:
    def test_a_minimized_hud_names_it_beside_its_plus(self, tmp_path):
        funestra, engine = _minimized_satellite(tmp_path, _Clock())

        funestra.tick(viewport=WINDOW)

        assert np.array_equal(engine.overlays[HUD_OVERLAY_ID][2],
                              collapsed_hud("portrait", flash="scene one")[0])

    def test_a_few_seconds_in_the_plus_is_alone_again(self, tmp_path):
        clock = _Clock()
        funestra, engine = _minimized_satellite(tmp_path, clock)
        funestra.tick(viewport=WINDOW)

        clock.now += FLASH_S
        funestra.tick(viewport=WINDOW)

        assert engine.overlays[HUD_OVERLAY_ID][2].shape[:2] == (BUTTON, BUTTON)

    def test_the_next_video_is_named_as_it_starts(self, tmp_path):
        clock = _Clock()
        funestra, engine = _minimized_satellite(tmp_path, clock)
        funestra.tick(viewport=WINDOW)
        clock.now += FLASH_S
        funestra.tick(viewport=WINDOW)

        funestra.playback.step(1)
        funestra.tick(viewport=WINDOW)

        assert np.array_equal(engine.overlays[HUD_OVERLAY_ID][2],
                              collapsed_hud("portrait", flash="scene two")[0])

    def test_the_main_funestras_main_hud_names_what_runs_on_it_says_is_playing(self, tmp_path):
        funestra, engine, kino = _main(tmp_path, clock=_Clock())
        _publish_main_hud(tmp_path, hud_minimized=True)

        funestra.tick(viewport=WINDOW)

        assert np.array_equal(engine.overlays[HUD_OVERLAY_ID][2],
                              collapsed_hud("main", flash=kino.video)[0])


def test_each_pass_carries_a_still_s_move_a_little_further(tmp_path):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])

    funestra.tick(viewport=WINDOW)

    assert engine.pushes == 1


def test_a_tiling_funestra_lays_its_item_out_across_its_window(tmp_path):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")], tiles=True)

    funestra.tick(viewport=WINDOW)

    assert engine.tiled_to == [WINDOW]


def test_a_funestra_told_to_fill_its_height_asks_its_engine_to_each_frame(tmp_path):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])

    funestra.apply(set_fill_height(True))
    funestra.tick(viewport=WINDOW)
    funestra.apply(set_fill_height(False))
    funestra.tick(viewport=WINDOW)

    assert engine.filled == [(WINDOW, True), (WINDOW, False)]


def test_a_funestra_that_does_not_tile_is_never_asked_to(tmp_path):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])

    funestra.tick(viewport=WINDOW)

    assert engine.tiled_to == []


def _publish_hud(tmp_path: Path, **hud) -> None:
    (tmp_path / "portrait_hud.json").write_text(json.dumps({"funestra": "portrait", **hud}),
                                                encoding="utf-8")


def test_a_satellite_handed_a_place_for_the_osr2_visualizer_hands_on_its_motion(tmp_path):
    channels = replace(_channels(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                 commands="", hud=True),
                       drive=tmp_path / "drive.txt", osr2_readout=tmp_path / "visualizer.txt")
    _publish_hud(tmp_path, osr2=Osr2State.ROBOT_HAND)
    publish_drive(tmp_path / "drive.txt", DriveHud(speed=40))
    funestra = Funestra(FakeEngine(),
        FunestraSetup(
            channels=channels,
            playlist=read_playlist(channels.playlist)))

    funestra.tick(viewport=WINDOW)

    assert read_drive(tmp_path / "visualizer.txt").speed == 40


@pytest.mark.parametrize("osr2", [Osr2State.ROBOT_HAND, Osr2State.AUTO])
def test_a_funestra_with_nothing_to_play_yet_hands_on_the_motion_genau_publishes(tmp_path, osr2):
    channels = replace(_channels(tmp_path, [], commands="", hud=True),
                       drive=tmp_path / "drive.txt", osr2_readout=tmp_path / "visualizer.txt")
    _publish_hud(tmp_path, osr2=osr2)
    publish_drive(tmp_path / "drive.txt", DriveHud(speed=40))
    funestra = Funestra(FakeEngine(), FunestraSetup(channels=channels, playlist=[]))

    funestra.tick(viewport=WINDOW)

    assert read_drive(tmp_path / "visualizer.txt").speed == 40


def _no_memory_to_put_it_up(*_args) -> None:
    raise MemoryError


def test_a_frame_there_is_no_memory_to_draw_is_dropped_and_said_once_while_it_plays_on(
        tmp_path, caplog):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                 hud=True, commands="")
    _publish_hud(tmp_path)
    engine.overlay = _no_memory_to_put_it_up

    with caplog.at_level(logging.WARNING):
        funestra.tick(viewport=WINDOW)
        funestra.tick(viewport=WINDOW)

    assert [record.getMessage() for record in caplog.records
            if record.name == "funestra.funestra"] == [
        "Out of memory drawing over the item; drawing it again on the next frame"]


def test_overlays_mpv_had_no_memory_for_are_handed_over_each_pass_and_said_once(
        tmp_path, caplog):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                 hud=True, commands="")
    handed_over: list[str] = []

    def no_memory_for_them() -> None:
        handed_over.append("handed over")
        raise MemoryError

    engine.hand_over_the_overlays = no_memory_for_them

    with caplog.at_level(logging.WARNING):
        funestra.tick(viewport=WINDOW)
        funestra.tick(viewport=WINDOW)

    assert (handed_over, [record.getMessage() for record in caplog.records
                          if record.name == "funestra.funestra"]) == (
        ["handed over"] * 2,
        ["Out of memory drawing over the item; drawing it again on the next frame"])


def test_a_hud_there_was_no_memory_for_is_drawn_once_there_is(tmp_path):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                 hud=True, commands="")
    _publish_hud(tmp_path)
    engine.overlay = _no_memory_to_put_it_up
    funestra.tick(viewport=WINDOW)

    del engine.overlay
    funestra.tick(viewport=WINDOW)

    assert list(engine.overlays) == [HUD_OVERLAY_ID]


def test_the_hud_its_source_publishes_is_the_one_thing_over_the_item(tmp_path):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")], hud=True)
    _publish_hud(tmp_path)

    funestra.tick(viewport=WINDOW)

    assert list(engine.overlays) == [HUD_OVERLAY_ID]


def _a_list_on_a_loop(tmp_path: Path, loop: str, *videos: Path) -> None:
    write_playlist(tmp_path / "playlist.tsv", Playlist([PlaylistItem(video) for video in videos], loop=loop))


def _publish_a_slideshows_hud(tmp_path: Path, *, loop: str = "") -> None:
    facts = HudFacts(funestra="portrait", latest=True)
    (tmp_path / "portrait_hud.json").write_text(hud_text(HudModel(
        funestra="portrait", kind=HudKind.SATELLITE, facts=facts, active_loop=loop,
        title=slideshow_title(facts, loop=loop))), encoding="utf-8")


def _on_a_list(tmp_path: Path, loop: str) -> tuple[Funestra, list[Path]]:
    videos = _videos(tmp_path, "v0", "v1")
    channels = _channels(tmp_path, [], hud=True, commands="")
    _a_list_on_a_loop(tmp_path, loop, *videos)
    return Funestra(FakeEngine(), FunestraSetup(
        channels=channels, playlist=read_playlist(channels.playlist))), videos


@pytest.mark.parametrize(("playing", "published"), [("seed", ""), ("", "seed"), ("action", "seed")])
def test_a_funestra_the_next_list_never_reached_shows_the_loop_of_the_list_it_still_plays(
        tmp_path, playing, published):
    funestra, _videos_listed = _on_a_list(tmp_path, playing)

    _publish_a_slideshows_hud(tmp_path, loop=published)
    funestra.tick(viewport=WINDOW)

    assert funestra.hud.active_loop == playing


def test_the_hud_changes_its_loop_in_the_tick_the_list_on_another_loop_is_taken(tmp_path):
    funestra, videos = _on_a_list(tmp_path, "")
    _publish_a_slideshows_hud(tmp_path)
    funestra.tick(viewport=WINDOW)

    _a_list_on_a_loop(tmp_path, "seed", *videos)
    funestra.tick(viewport=WINDOW)

    assert funestra.playback.loop == funestra.hud.active_loop == "seed"


def test_a_list_that_names_no_loop_leaves_the_loop_to_the_hud_its_source_publishes(tmp_path):
    funestra, _engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")], hud=True)

    _publish_a_slideshows_hud(tmp_path, loop="seed")
    funestra.tick(viewport=WINDOW)

    assert funestra.hud.active_loop == "seed"


def test_a_hud_over_the_item_carries_its_own_minus_so_none_hangs_outside_it(tmp_path):
    funestra, _engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")], hud=True)
    _publish_hud(tmp_path)

    funestra.tick(viewport=WINDOW)

    assert funestra.outside_buttons is None


def test_on_a_window_the_way_of_playing_is_mpv_opened_on_that_window(tmp_path):
    videos = _videos(tmp_path, "v0")
    channels = _channels(tmp_path, [str(videos[0])])
    engine = FakeEngine()

    with patch("funestra.funestra.MpvEngine", return_value=engine) as mpv:
        funestra = Funestra.on_window(4242,
            FunestraSetup(
                channels=channels,
                playlist=read_playlist(channels.playlist)))

    mpv.assert_called_once_with(4242, muted=True, loop_file=False, prefetch=True, audio=True,
                                zoom=ZOOMS_NOTHING,
                                playable=PLAYS_FROM_DISK.playable)
    funestra.close()
    assert funestra.playback.current_video == videos[0]


def test_on_a_window_mpv_zooms_past_black_margins_the_way_the_app_says(tmp_path):
    channels = _channels(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])
    zoom = object()

    with patch("funestra.funestra.MpvEngine", return_value=FakeEngine()) as mpv:
        funestra = Funestra.on_window(4242, FunestraSetup(
            channels=channels, playlist=read_playlist(channels.playlist), zoom=zoom))
    funestra.close()

    assert mpv.call_args.kwargs["zoom"] is zoom


def test_on_a_window_its_status_names_that_window_so_an_app_can_stack_beside_it(tmp_path):
    channels = _channels(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])

    with patch("funestra.funestra.MpvEngine", return_value=FakeEngine()):
        funestra = Funestra.on_window(4242, FunestraSetup(
            channels=channels, playlist=read_playlist(channels.playlist)))
    funestra.close()

    assert funestra.status_fields()["window"] == "4242"


def test_a_funestra_drawn_in_its_hosts_window_names_no_window_of_its_own(tmp_path):
    funestra, _engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])

    assert "window" not in funestra.status_fields()


def _main_hud_channels(tmp_path: Path, lines: list[str], *, commands: str = "") -> Channels:
    channels = _channels(tmp_path, lines, commands=commands, in_a_session=True)
    return replace(channels, console=tmp_path / "main_hud.json", drive=tmp_path / "drive.txt")


def _publish_main_hud(tmp_path: Path, *, has_osr2: bool = True, **over) -> None:
    model = HudModel(funestra="main", kind=HudKind.MAIN, osr2=Osr2State.ROBOT_HAND,
                     facts=HudFacts(main_mode=MainMode.KINO, locked=True, has_osr2=has_osr2),
                     **over)
    (tmp_path / "main_hud.json").write_text(hud_text(model), encoding="utf-8")


class Kino:
    def __init__(self, playback) -> None:
        self.playback = playback
        self.commands: list[str] = []
        self.ticks: list[tuple[int, float]] = []
        self.video = "Jane Doe - scene one"
        self.showing: list[bool] = []
        self.closed = False

    def apply_command(self, command: str) -> bool:
        self.commands.append(command)
        return command.startswith("KINO_")

    def tick(self) -> None:
        self.ticks.append((self.playback.loads, self.playback.position_ms))

    def status_fields(self) -> dict[str, str]:
        return {"length_mode": "clips", "compilation": "Vol 3"}

    def top_block(self) -> ModeHud:
        return ModeHud(video=self.video, length_mode=LengthMode.CLIPS)

    def set_showing(self, showing: bool) -> None:
        self.showing.append(showing)

    def own_frame(self) -> FlickFrame | None:
        return None

    def close(self) -> None:
        self.closed = True


class Genau(Kino):
    on_screen: Path | None = None

    def __init__(self, playback) -> None:
        super().__init__(playback)
        self.video = "alpha"
        self.frame = np.zeros((8, 16, 3), dtype=np.uint8)
        self.flick = Path("C:/flicks/alpha.mp4")
        self.played, self.count = 6, 20
        self.elapsed_ms, self.interval_ms = 4_000.0, 10_000.0
        self.sought_times: list[float] = []
        self.sought_turns: list[float] = []

    def end_its_turn(self) -> None:
        pass

    def apply_command(self, command: str) -> bool:
        self.commands.append(command)
        return command.startswith("GENAU_")

    def status_fields(self) -> dict[str, str]:
        return {}

    def top_block(self) -> ModeHud:
        return ModeHud(video=self.video)

    def own_frame(self) -> FlickFrame | None:
        return FlickFrame(frame=self.frame, played=self.played, count=self.count,
                          elapsed_ms=self.elapsed_ms, interval_ms=self.interval_ms,
                          seek_time=self.sought_times.append, seek_loop=self.sought_turns.append,
                          flick=self.flick)

    its_own_next = None

    def decoded(self, _flick: Path) -> FlickFrame | None:
        return None


def _main(tmp_path: Path, *, commands: str = "", user=Kino, genau: bool = False,
          osr2_visualizer: Path | None = None,
          **funestra_options) -> tuple[Funestra, FakeEngine, Kino]:
    channels = replace(_main_hud_channels(tmp_path, [str(video) for video in _videos(tmp_path, "v0", "v1")],
                                         commands=commands), osr2_readout=osr2_visualizer)
    _publish_main_hud(tmp_path)
    engine = FakeEngine()
    made: list[Kino] = []

    def make(playback):
        made.append(user(playback))
        return made[-1]

    users = {"kino": make, **({"genau": Genau} if genau else {})}
    funestra = Funestra(engine,
        FunestraSetup(
            channels=channels,
            playlist=read_playlist(channels.playlist),
            locked=True,
            sound_is_the_rooms=True,
            users=users,
            **funestra_options))
    return funestra, engine, made[0]


class TestTheMainFunestra:
    def test_it_opens_holding_its_item(self, tmp_path):
        funestra, engine, _kino = _main(tmp_path)

        assert funestra.playback.is_locked is True
        assert engine.loop_file is True

    def test_handed_a_place_for_the_osr2_visualizer_it_hands_on_the_one_it_composed(self, tmp_path):
        funestra, _engine, _kino = _main(tmp_path, osr2_visualizer=tmp_path / "visualizer.txt")
        _publish_main_hud(tmp_path, has_osr2=True)
        publish_drive(tmp_path / "drive.txt", DriveHud(speed=40))

        funestra.tick(viewport=WINDOW)

        assert read_drive(tmp_path / "visualizer.txt").speed == 40

    def test_a_drive_published_in_its_own_process_is_handed_on_without_the_file_being_opened(
            self, tmp_path, monkeypatch):
        funestra, _engine, _kino = _main(tmp_path, osr2_visualizer=tmp_path / "visualizer.txt")
        _publish_main_hud(tmp_path, has_osr2=True)
        DrivePublisher(tmp_path / "drive.txt").publish(DriveHud(speed=41), 0.0)
        opened = _Opened(monkeypatch)

        funestra.tick(viewport=WINDOW)

        assert "drive.txt" not in opened.names
        assert read_drive(tmp_path / "visualizer.txt").speed == 41

    def test_it_draws_the_main_hud_the_room_published(self, tmp_path):
        funestra, engine, _kino = _main(tmp_path)

        funestra.tick(viewport=WINDOW)

        assert list(engine.overlays) == [HUD_OVERLAY_ID]

    def test_the_controls_its_host_hands_it_are_on_the_main_hud_and_pressed_there(self, tmp_path):
        host = AHost()
        funestra, engine, _kino = _main(tmp_path, host_controls=host)
        funestra.tick(viewport=WINDOW)
        left, top, _bgra = engine.overlays[HUD_OVERLAY_ID]
        x, y = middle_of(funestra.hud.targets.host_controls.bar)

        funestra.press(left + x, top + y, viewport=WINDOW)

        assert host.set_to == [pytest.approx(110.0, abs=1.0)]

    def test_the_main_hud_leads_with_what_runs_on_the_funestra_says_it_is_playing(self, tmp_path):
        funestra, engine, kino = _main(tmp_path)
        funestra.tick(viewport=WINDOW)
        before = engine.overlays[HUD_OVERLAY_ID][2]

        kino.video = "Ann Bly - scene two"
        funestra.tick(viewport=WINDOW)

        assert engine.overlays[HUD_OVERLAY_ID][2] is not before

    def test_a_press_on_a_main_hud_button_asks_the_room_and_never_pauses_it(self, tmp_path):
        funestra, engine, _kino = _main(tmp_path)
        funestra.tick(viewport=WINDOW)
        left, top, _bgra = engine.overlays[HUD_OVERLAY_ID]
        (x, y, w, h), button = next(placed for placed in funestra.hud.targets.buttons
                                     if placed[1].command == "main_kino_activate")

        funestra.press(left + x + w // 2, top + y + h // 2, viewport=WINDOW)

        assert _asked(tmp_path) == [button.command]

    def test_a_press_on_the_slab_between_buttons_asks_for_nothing(self, tmp_path):
        funestra, engine, _kino = _main(tmp_path)
        funestra.tick(viewport=WINDOW)
        left, top, bgra = engine.overlays[HUD_OVERLAY_ID]

        funestra.press(left + bgra.shape[1] - 2, top + bgra.shape[0] - 2, viewport=WINDOW)

        assert _asked(tmp_path) == []

    def test_its_sound_is_the_rooms_so_the_volume_control_asks_rather_than_sets(self, tmp_path):
        funestra, engine, _kino = _main(tmp_path)
        funestra.tick(viewport=WINDOW)

        funestra.press(*_on_the_row(funestra, engine, "slider"), viewport=WINDOW)

        assert _asked(tmp_path) == ["audio_set_volume|100"]
        assert engine.volume == 100

    def test_the_rooms_level_reaches_the_engine_through_the_command_file(self, tmp_path):
        funestra, engine, _kino = _main(tmp_path, commands="SET_VOLUME 40 0\n")

        funestra.tick(viewport=WINDOW)

        assert engine.volume == 40

    def test_it_opens_unmuted_so_the_rooms_level_is_heard(self, tmp_path):
        _funestra, engine, _kino = _main(tmp_path)

        assert engine.muted is False

    def test_a_held_bar_is_let_go_when_the_button_comes_up(self, tmp_path):
        funestra, engine, _kino = _main(tmp_path, host_controls=AHost())
        funestra.tick(viewport=WINDOW)
        left, top, _bgra = engine.overlays[HUD_OVERLAY_ID]
        x, y, _w, h = funestra.hud.targets.host_controls.bar
        funestra.press(left + x + 2, top + y + h // 2, viewport=WINDOW)
        assert funestra.hud.holding is True

        funestra.release()

        assert funestra.hud.holding is False


class TestWhatRunsOnTheFunestra:
    def test_what_runs_on_it_can_be_told_from_what_cannot(self):
        assert isinstance(AddsNothing(), User)
        assert not isinstance(object(), User)

    def test_it_is_handed_the_playback_it_runs_on(self, tmp_path):
        funestra, _engine, kino = _main(tmp_path)

        assert kino.playback is funestra.playback

    def test_its_verbs_are_asked_before_the_funestras_own(self, tmp_path):
        funestra, _engine, kino = _main(tmp_path, commands="KINO_THING\nNEXT\n")

        funestra.tick(viewport=WINDOW)

        assert kino.commands == ["KINO_THING", "NEXT"]
        assert funestra.playback.index == 1

    def test_a_verb_neither_answers_is_named_on_the_log(self, tmp_path, caplog):
        funestra, _engine, _kino = _main(tmp_path, commands="FLOOP\n")

        with caplog.at_level("WARNING", logger="funestra.funestra"):
            funestra.tick(viewport=WINDOW)

        assert "FLOOP" in caplog.text

    def test_it_takes_a_pass_of_its_own_each_frame_before_the_playback_advances(self, tmp_path):
        funestra, engine, kino = _main(tmp_path, commands="NEXT\n")
        funestra.playback.set_locked(False)
        engine.position_ms = 1_000.0

        funestra.tick(viewport=WINDOW)
        engine.run_out()
        funestra.tick(viewport=WINDOW)

        assert [loads for loads, _position in kino.ticks] == [2, 2]
        assert funestra.playback.loads == 3

    def test_its_lines_ride_in_the_status_file_after_the_funestras_own(self, tmp_path):
        funestra, _engine, _kino = _main(tmp_path)

        funestra.tick(viewport=WINDOW)

        status = _status(tmp_path)
        assert "length_mode=clips\n" in status
        assert "compilation=Vol 3\n" in status
        assert status.index("portrait=") < status.index("length_mode=")


def _scripted_main(tmp_path: Path) -> tuple[Funestra, FakeEngine]:
    video = _videos(tmp_path, "v0")[0]
    script = tmp_path / "v0.funscript"
    script.write_text('{"actions": [{"at": 0, "pos": 0}, {"at": 900, "pos": 100}, '
                      '{"at": 2400, "pos": 10}]}', encoding="utf-8")
    channels = _main_hud_channels(tmp_path, [f"{video}\t{script}"])
    _publish_main_hud(tmp_path)
    engine = FakeEngine(duration_ms=600_000.0)
    engine.screenshot = np.zeros((10, 20, 4), dtype=np.uint8)
    return Funestra(engine,
        FunestraSetup(
            channels=channels,
            playlist=read_playlist(channels.playlist),
            locked=True,
            sound_is_the_rooms=True,
            users={"kino": Kino})), engine


class TestAStretchOfTheItem:
    def test_a_mark_zooms_the_track_to_the_stretch_around_it(self, tmp_path):
        funestra, engine = _scripted_main(tmp_path)
        funestra.tick(viewport=WINDOW)
        assert funestra.scrubber_row().duration_ms == engine.duration_ms

        funestra.playback.set_mark(50_000)
        engine.position_ms = 51_000.0
        funestra.tick(viewport=WINDOW)

        row = funestra.scrubber_row()
        assert row.duration_ms < engine.duration_ms
        assert row.record_in_ms == 50_000 - funestra.strip.window[0]

    def test_a_press_on_the_zoomed_track_seeks_inside_the_stretch_it_shows(self, tmp_path):
        funestra, engine = _scripted_main(tmp_path)
        funestra.playback.set_mark(50_000)
        engine.position_ms = 51_000.0
        funestra.tick(viewport=WINDOW)

        funestra.press(*_on_the_row(funestra, engine), viewport=WINDOW)

        assert 48_000 <= engine.seeks[-1] <= 70_000

    def test_a_running_range_hangs_its_two_frames_under_the_hud(self, tmp_path):
        funestra, engine = _scripted_main(tmp_path)
        funestra.playback.set_ab_loop(2_000, 4_000)
        engine.position_ms = 2_000.0

        funestra.tick(viewport=WINDOW)
        engine.position_ms = 3_700.0
        funestra.tick(viewport=WINDOW)

        assert {Funestra.IN_FRAME_OVERLAY_ID, Funestra.OUT_FRAME_OVERLAY_ID} <= set(engine.overlays)
        assert engine.overlays[Funestra.IN_FRAME_OVERLAY_ID][2] is engine.screenshot
        hud_top, hud = engine.overlays[HUD_OVERLAY_ID][1], engine.overlays[HUD_OVERLAY_ID][2]
        assert engine.overlays[Funestra.IN_FRAME_OVERLAY_ID][1] >= hud_top + hud.shape[0]

    def test_the_end_of_the_range_takes_both_frames_down(self, tmp_path):
        funestra, engine = _scripted_main(tmp_path)
        funestra.playback.set_ab_loop(2_000, 4_000)
        funestra.tick(viewport=WINDOW)

        funestra.playback.clear_ab_loop()
        funestra.tick(viewport=WINDOW)

        assert not {Funestra.IN_FRAME_OVERLAY_ID, Funestra.OUT_FRAME_OVERLAY_ID} & set(engine.overlays)

    def test_a_frame_mpv_could_not_give_is_asked_for_again(self, tmp_path):
        funestra, engine = _scripted_main(tmp_path)
        engine.screenshot = None
        funestra.playback.set_ab_loop(2_000, 4_000)

        funestra.tick(viewport=WINDOW)

        assert Funestra.IN_FRAME_OVERLAY_ID not in engine.overlays
        assert engine.screenshots == 1

    def test_the_frames_sit_under_the_hud(self):
        assert max(Funestra.IN_FRAME_OVERLAY_ID, Funestra.OUT_FRAME_OVERLAY_ID) < HUD_OVERLAY_ID


class TestWhoHasTheWindow:
    def test_the_first_user_has_the_window_until_the_room_says_otherwise(self, tmp_path):
        funestra, _engine, kino = _main(tmp_path, genau=True)

        assert funestra.showing == "kino"
        assert kino.showing == [True]

    def test_show_hands_the_window_over_and_tells_both(self, tmp_path):
        funestra, _engine, kino = _main(tmp_path, commands="SHOW genau\n", genau=True)

        funestra.tick(viewport=WINDOW)

        assert funestra.showing == "genau"
        assert kino.showing == [True, False]
        assert funestra.runs_here["genau"].showing == [False, True]

    def test_show_naming_nobody_on_this_window_is_refused_and_named_on_the_log(self, tmp_path, caplog):
        funestra, _engine, _kino = _main(tmp_path, commands="SHOW slideshow\n", genau=True)

        with caplog.at_level("WARNING", logger="funestra.funestra"):
            funestra.tick(viewport=WINDOW)

        assert funestra.showing == "kino"
        assert "SHOW slideshow" in caplog.text

    def test_every_user_takes_its_pass_and_answers_its_own_verbs_whoever_has_the_window(self, tmp_path):
        funestra, _engine, kino = _main(tmp_path, commands="GENAU_THING\nKINO_THING\n", genau=True)

        funestra.tick(viewport=WINDOW)

        genau = funestra.runs_here["genau"]
        assert kino.commands == ["GENAU_THING", "KINO_THING"]
        assert genau.commands == ["GENAU_THING"]
        assert len(kino.ticks) == len(genau.ticks) == 1

    def test_closing_the_window_closes_everything_running_on_it(self, tmp_path):
        funestra, _engine, kino = _main(tmp_path, genau=True)

        funestra.close()

        assert (kino.closed, funestra.runs_here["genau"].closed) == (True, True)


class TestAUsersOwnFrame:
    def _genau_in_front(self, tmp_path):
        funestra, engine, _kino = _main(tmp_path, commands="SHOW genau\n", genau=True)
        funestra.tick(viewport=WINDOW)
        return funestra, engine, funestra.runs_here["genau"]

    def test_its_frame_goes_up_over_the_video_under_the_main_hud(self, tmp_path):
        _funestra, engine, _genau = self._genau_in_front(tmp_path)

        assert {BACKDROP_OVERLAY_ID, FIRST_TILE_OVERLAY_ID, HUD_OVERLAY_ID} <= set(engine.overlays)
        assert engine.overlays[FIRST_TILE_OVERLAY_ID][2].shape[1] == WINDOW[0]

    def test_a_corner_the_main_hud_is_not_in_still_shows_its_plus_over_the_frame(
            self, tmp_path):
        funestra, engine, _genau = self._genau_in_front(tmp_path)

        funestra.motion(WINDOW[0] - 2, WINDOW[1] - 2, held=False, viewport=WINDOW)
        funestra.tick(viewport=WINDOW)

        assert CORNER_PLUS_OVERLAY_ID in engine.overlays

    def test_a_press_in_a_corner_the_main_hud_is_not_in_asks_for_the_main_hud_there(
            self, tmp_path):
        funestra, _engine, _genau = self._genau_in_front(tmp_path)

        funestra.press(WINDOW[0] - 2, WINDOW[1] - 2, viewport=WINDOW)

        assert _asked(tmp_path) == ["main_hud_restore_at|lower_right"]

    def test_the_main_hud_leads_with_what_it_says_it_is_playing(self, tmp_path):
        funestra, engine, genau = self._genau_in_front(tmp_path)
        before = engine.overlays[HUD_OVERLAY_ID][2]

        genau.video = "beta"
        funestra.tick(viewport=WINDOW)

        assert engine.overlays[HUD_OVERLAY_ID][2] is not before

    def test_the_row_runs_its_frames_time_on_screen_and_turns_its_dial(self, tmp_path):
        funestra, _engine, genau = self._genau_in_front(tmp_path)

        row = funestra.hud.scrubber_row

        assert (row.position_ms, row.duration_ms) == (genau.elapsed_ms, genau.interval_ms)
        assert row.playhead.text == f"frame {FIGURE_SPACE}6 / 20 · 0:04 / 0:10"
        assert row.loop == (genau.played, genau.count)
        assert row.volume is funestra.volume

    def test_a_press_on_the_track_puts_its_frame_that_far_into_its_time_rather_than_the_video(
            self, tmp_path):
        funestra, engine, genau = self._genau_in_front(tmp_path)
        x0, x1 = funestra.hud.row.track

        funestra.press(*_on_the_row(funestra, engine), viewport=WINDOW)

        assert engine.seeks == []
        assert len(genau.sought_times) == 1
        assert abs(genau.sought_times[0] - genau.interval_ms / 2) <= genau.interval_ms / (x1 - x0)
        assert genau.sought_turns == []

    def test_a_press_on_the_dial_turns_its_frames_loop(self, tmp_path):
        funestra, engine, genau = self._genau_in_front(tmp_path)

        funestra.press(*_on_the_row(funestra, engine, "dial"), viewport=WINDOW)

        assert engine.seeks == []
        assert genau.sought_times == []
        assert genau.sought_turns == [pytest.approx(0.25, abs=0.03)]

    def test_the_videos_loop_frames_stay_down_while_it_has_the_window(self, tmp_path):
        funestra, engine, _genau = self._genau_in_front(tmp_path)
        funestra.playback.set_ab_loop(2_000, 4_000)
        engine.screenshot = np.zeros((10, 20, 4), dtype=np.uint8)

        funestra.tick(viewport=WINDOW)

        assert not {Funestra.IN_FRAME_OVERLAY_ID, Funestra.OUT_FRAME_OVERLAY_ID} & set(engine.overlays)

    def test_handing_the_window_back_takes_its_frame_down_and_the_videos_row_returns(self, tmp_path):
        funestra, engine, _genau = self._genau_in_front(tmp_path)
        append_command(tmp_path / "cmd.txt", "SHOW kino")

        funestra.tick(viewport=WINDOW)

        assert not {BACKDROP_OVERLAY_ID, FIRST_TILE_OVERLAY_ID} & set(engine.overlays)
        assert funestra.hud.scrubber_row.duration_ms == engine.duration_ms


class _ARadioOfItsHost:
    def __init__(self) -> None:
        self.ticked: tuple | None = None
        self.closed = False

    def tick(self, *, silent, level, paused) -> None:
        self.ticked = (silent, level, paused)

    def close(self) -> None:
        self.closed = True


def _measure_the_track_then_fill_it_at_that_width(funestra) -> None:
    for _ in range(2):
        funestra.tick(viewport=WINDOW)


class TestAWindowsOwnHud:
    def _own_hud(self, tmp_path, *, user=Kino, muted=True, **handed):
        videos = _videos(tmp_path, "v0", "v1")
        channels = _channels(tmp_path, [str(video) for video in videos], commands="")
        engine = FakeEngine()
        made: list[Kino] = []

        def make(playback):
            made.append(user(playback))
            return made[-1]

        hud = [HudModel(funestra="portrait", title="Unlocked",
                        rows=((Button("portrait_next", "N", "Next"),),))]
        funestra = Funestra(engine,
            FunestraSetup(
                channels=channels,
                playlist=read_playlist(channels.playlist),
                users={"slideshow": make},
                hud=lambda: hud[0],
                muted=muted,
                **handed))
        return funestra, engine, made[0], hud

    def test_it_is_drawn_over_the_item_where_no_session_published_one(self, tmp_path):
        funestra, engine, _user, _hud = self._own_hud(tmp_path)

        funestra.tick(viewport=WINDOW)

        assert list(engine.overlays) == [HUD_OVERLAY_ID]

    def test_a_press_on_one_of_its_buttons_reaches_what_runs_on_the_window(self, tmp_path):
        funestra, engine, user, _hud = self._own_hud(tmp_path)
        funestra.tick(viewport=WINDOW)
        left, top, _bgra = engine.overlays[HUD_OVERLAY_ID]
        (x, y, w, h), _button = next((rect, b) for rect, b in funestra.hud.targets.buttons
                                     if b.command == "portrait_next")

        funestra.press(left + x + w // 2, top + y + h // 2, viewport=WINDOW)

        assert user.commands == ["portrait_next"]
        assert _asked(tmp_path) == []

    def test_a_press_on_the_item_asks_what_runs_on_the_window_to_pause(self, tmp_path):
        funestra, engine, user, _hud = self._own_hud(tmp_path)
        funestra.tick(viewport=WINDOW)
        left, top, hud = engine.overlays[HUD_OVERLAY_ID]

        funestra.press(left + hud.shape[1] // 2, top + hud.shape[0] + 20, viewport=WINDOW)

        assert user.commands == [OMNIPAUSE_TOGGLE]
        assert _asked(tmp_path) == []

    def test_it_is_redrawn_when_the_hud_changes_and_only_then(self, tmp_path):
        funestra, engine, _user, hud = self._own_hud(tmp_path)
        _measure_the_track_then_fill_it_at_that_width(funestra)
        first = engine.overlays[HUD_OVERLAY_ID][2]
        funestra.tick(viewport=WINDOW)
        assert engine.overlays[HUD_OVERLAY_ID][2] is first

        hud[0] = replace(hud[0], locked=True, title="Locked")
        funestra.tick(viewport=WINDOW)

        assert engine.overlays[HUD_OVERLAY_ID][2] is not first

    def test_it_comes_down_when_what_runs_on_the_window_has_no_hud_to_show(self, tmp_path):
        funestra, engine, _user, hud = self._own_hud(tmp_path)
        funestra.tick(viewport=WINDOW)

        hud[0] = None
        funestra.tick(viewport=WINDOW)

        assert HUD_OVERLAY_ID not in engine.overlays

    def test_it_names_the_item_as_what_runs_on_the_window_names_it(self, tmp_path):
        funestra, engine, user, _hud = self._own_hud(tmp_path)
        funestra.tick(viewport=WINDOW)
        first = engine.overlays[HUD_OVERLAY_ID][2]

        user.video = "Example Studio / seed 7"
        funestra.tick(viewport=WINDOW)

        assert engine.overlays[HUD_OVERLAY_ID][2] is not first

    def test_the_rows_track_and_volume_control_are_the_windows_own(self, tmp_path):
        funestra, engine, _user, _hud = self._own_hud(tmp_path)
        funestra.tick(viewport=WINDOW)

        funestra.press(*_on_the_row(funestra, engine), viewport=WINDOW)

        assert len(engine.seeks) == 1

    def test_it_opens_heard_when_told_to(self, tmp_path):
        funestra, _engine, _user, _hud = self._own_hud(tmp_path, muted=False)

        assert funestra.volume.muted is False

    def test_it_opens_silent_unless_told_otherwise(self, tmp_path):
        funestra, _engine, _user, _hud = self._own_hud(tmp_path)

        assert funestra.volume.muted is True

    def test_a_radio_its_host_hands_it_hears_an_image_at_its_level(self, tmp_path):
        radio = _ARadioOfItsHost()
        funestra, engine, _user, _hud = self._own_hud(tmp_path, muted=False, radio=radio)
        _an_image_up(engine)

        funestra.tick(viewport=WINDOW)

        assert radio.ticked == (True, 100, False)

    def test_a_radio_its_host_hands_it_goes_with_it(self, tmp_path):
        radio = _ARadioOfItsHost()
        funestra, _engine, _user, _hud = self._own_hud(tmp_path, radio=radio)

        funestra.close()

        assert radio.closed is True

    def test_a_press_on_its_speaker_tells_its_host_the_volume_it_moved_to(self, tmp_path):
        moved = []
        funestra, engine, _user, _hud = self._own_hud(tmp_path, on_volume_moved=moved.append)
        funestra.tick(viewport=WINDOW)

        funestra.press(*_on_the_row(funestra, engine, "speaker"), viewport=WINDOW)

        assert moved == [VolumeHud(volume=100, muted=False)]

    def test_a_volume_it_is_told_to_take_is_not_told_back_to_its_host(self, tmp_path):
        moved = []
        funestra, _engine, _user, _hud = self._own_hud(tmp_path, on_volume_moved=moved.append)
        append_command(tmp_path / "cmd.txt", "SET_VOLUME 40 0")

        funestra.tick(viewport=WINDOW)

        assert moved == []

    def test_a_volume_its_host_sets_is_the_one_it_plays_at(self, tmp_path):
        funestra, engine, _user, _hud = self._own_hud(tmp_path)

        funestra.set_volume(VolumeHud(volume=40, muted=False))

        assert (engine.volume, engine.muted) == (40, False)


def test_on_a_window_the_way_of_playing_can_be_heard(tmp_path):
    videos = _videos(tmp_path, "v0")
    channels = _channels(tmp_path, [str(videos[0])])

    with patch("funestra.funestra.MpvEngine", return_value=FakeEngine()) as mpv:
        funestra = Funestra.on_window(4242,
            FunestraSetup(
                channels=channels,
                playlist=read_playlist(channels.playlist),
                muted=False))
    funestra.close()

    mpv.assert_called_once_with(4242, muted=False, loop_file=False, prefetch=True, audio=True,
                                zoom=ZOOMS_NOTHING,
                                playable=PLAYS_FROM_DISK.playable)


def test_on_a_window_that_can_never_be_heard_the_way_of_playing_takes_no_sound(tmp_path):
    videos = _videos(tmp_path, "v0")
    channels = _channels(tmp_path, [str(videos[0])])

    with patch("funestra.funestra.MpvEngine", return_value=FakeEngine()) as mpv:
        funestra = Funestra.on_window(4242,
            FunestraSetup(
                channels=channels,
                playlist=read_playlist(channels.playlist),
                audible=False))
    funestra.close()

    mpv.assert_called_once_with(4242, muted=True, loop_file=False, prefetch=True, audio=False,
                                zoom=ZOOMS_NOTHING,
                                playable=PLAYS_FROM_DISK.playable)


def test_a_window_told_to_fall_silent_mutes_its_engine_and_its_volume_control(tmp_path):
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])
    funestra.tick(viewport=WINDOW)

    funestra.set_muted(True)
    assert (engine.muted, funestra.volume.muted) == (True, True)

    funestra.set_muted(False)
    assert (engine.muted, funestra.volume.muted) == (False, False)


class _ASurface:
    def __init__(self, width: int | None = None) -> None:
        self.width = width
        self.overlays: dict[int, tuple[int, int, object]] = {}

    def overlay(self, ident: int, x: int, y: int, bgra) -> None:
        self.overlays[ident] = (x, y, bgra)

    def remove_overlay(self, ident: int) -> None:
        self.overlays.pop(ident, None)


class TestAHudBesideTheItem:
    def _wearing_a_hud_beside(self, tmp_path, surface=None):
        surface = surface or _ASurface()
        videos = _videos(tmp_path, "v0")
        channels = _channels(tmp_path, [str(videos[0])], hud=True, commands="")
        _publish_hud(tmp_path)
        engine = FakeEngine()
        funestra = Funestra(engine,
            FunestraSetup(
                channels=channels,
                playlist=read_playlist(channels.playlist),
                hud_surface=surface,
                clock=_Clock()))
        funestra.tick(viewport=WINDOW)
        return funestra, engine, surface

    def test_the_hud_is_drawn_on_the_surface_and_nothing_on_the_item(self, tmp_path):
        _funestra, engine, surface = self._wearing_a_hud_beside(tmp_path)

        assert list(surface.overlays) == [HUD_OVERLAY_ID]
        assert engine.overlays == {}

    def test_it_fills_its_surface_from_the_corner_whatever_corner_the_room_published(self, tmp_path):
        (tmp_path / "portrait_hud.json").write_text(
            json.dumps({"funestra": "portrait", "hud_corner": "lower_right"}), encoding="utf-8")
        videos = _videos(tmp_path, "v0")
        channels = _channels(tmp_path, [str(videos[0])], hud=True, commands="")
        surface = _ASurface()
        funestra = Funestra(FakeEngine(),
            FunestraSetup(
                channels=channels,
                playlist=read_playlist(channels.playlist),
                hud_surface=surface))

        funestra.tick(viewport=WINDOW)

        assert surface.overlays[HUD_OVERLAY_ID][:2] == (MARGIN, MARGIN)

    def _main_beside(self, tmp_path, surface, *, genau: bool = False, commands: str = "",
                     users_frames=None):
        channels = _main_hud_channels(
            tmp_path, [str(video) for video in _videos(tmp_path, "v0", "v1")], commands=commands)
        _publish_main_hud(tmp_path)
        engine = FakeEngine()
        users = {"kino": Kino, **({"genau": Genau} if genau else {})}
        funestra = Funestra(engine,
            FunestraSetup(
                channels=channels,
                playlist=read_playlist(channels.playlist),
                locked=True,
                sound_is_the_rooms=True,
                users=users,
                hud_surface=surface,
                users_frames=users_frames))
        funestra.tick(viewport=WINDOW)
        return funestra, engine

    def test_the_main_hud_is_held_to_the_surfaces_width(self, tmp_path):
        surface = _ASurface(width=600)

        self._main_beside(tmp_path, surface)

        assert surface.overlays[HUD_OVERLAY_ID][2].shape[1] == 600

    def test_the_window_is_told_which_edge_of_the_item_the_hud_hangs_along(self, tmp_path):
        funestra, _engine = self._main_beside(tmp_path, _ASurface())
        assert funestra.hud_edge is HudEdge.LOWER

        _publish_main_hud(tmp_path, hud_edge=HudEdge.RIGHT)
        funestra.tick(viewport=WINDOW)

        assert funestra.hud_edge is HudEdge.RIGHT

    def test_a_published_hud_says_its_edge_the_same_way(self, tmp_path):
        funestra, _engine, _surface = self._wearing_a_hud_beside(tmp_path)
        (tmp_path / "portrait_hud.json").write_text(
            json.dumps({"funestra": "portrait", "hud_edge": "upper"}), encoding="utf-8")

        funestra.tick(viewport=WINDOW)

        assert funestra.hud_edge is HudEdge.UPPER

    def test_minimized_beside_the_item_the_hud_leaves_its_plus_to_the_window(self, tmp_path):
        funestra, _engine, surface = self._wearing_a_hud_beside(tmp_path)
        _publish_hud(tmp_path, hud_minimized=True)

        funestra.tick(viewport=WINDOW)

        assert HUD_OVERLAY_ID not in surface.overlays
        assert funestra.hud_minimized

    def test_minimized_beside_the_item_the_main_hud_leaves_its_plus_to_the_window(self, tmp_path):
        surface = _ASurface(width=380)
        funestra, _engine = self._main_beside(tmp_path, surface)
        _publish_main_hud(tmp_path, hud_minimized=True)

        funestra.tick(viewport=WINDOW)

        assert HUD_OVERLAY_ID not in surface.overlays
        assert funestra.hud_minimized

    def test_an_open_hud_is_not_minimized(self, tmp_path):
        funestra, _engine, _surface = self._wearing_a_hud_beside(tmp_path)

        assert not funestra.hud_minimized

    def test_the_window_is_handed_the_minus_that_hangs_outside_an_open_hud(self, tmp_path):
        funestra, _engine, _surface = self._wearing_a_hud_beside(tmp_path)

        assert funestra.outside_buttons.toggle(pointed=False).command == "portrait_hud_minimize"

    def test_minimized_the_window_is_handed_the_plus_on_that_same_spot_to_open_it(self, tmp_path):
        funestra, _engine, _surface = self._wearing_a_hud_beside(tmp_path)
        _publish_hud(tmp_path, hud_minimized=True)

        funestra.tick(viewport=WINDOW)

        assert funestra.outside_buttons.toggle(pointed=False).command == "portrait_hud_restore"

    def test_minimized_the_window_is_handed_the_name_of_what_has_just_started(self, tmp_path):
        funestra, _engine, _surface = self._wearing_a_hud_beside(tmp_path)
        _publish_hud(tmp_path, hud_minimized=True)

        funestra.tick(viewport=WINDOW)

        assert np.array_equal(funestra.outside_buttons.name_flash(),
                              OutsideButtons("portrait", minimized=True, flash="v0").name_flash())

    def test_the_main_hud_beside_the_item_hands_the_window_its_minus_too(self, tmp_path):
        funestra, _engine = self._main_beside(tmp_path, _ASurface(width=380))

        assert funestra.outside_buttons.toggle(pointed=False).command == "main_hud_minimize"

    def test_before_its_hud_has_been_read_nothing_hangs_outside_it(self, tmp_path):
        videos = _videos(tmp_path, "v0")
        channels = _channels(tmp_path, [str(videos[0])], hud=True, commands="")
        funestra = Funestra(FakeEngine(),
            FunestraSetup(
                channels=channels,
                playlist=read_playlist(channels.playlist),
                hud_surface=_ASurface()))

        assert funestra.outside_buttons is None

    def test_a_press_is_placed_by_the_surfaces_own_pixels_and_where_the_hud_was_drawn(self, tmp_path):
        funestra, engine, surface = self._wearing_a_hud_beside(tmp_path)
        funestra.tick(viewport=WINDOW)
        left, top, _bgra = surface.overlays[HUD_OVERLAY_ID]
        x, y, _width, height = funestra.hud.row.rect
        x0, x1 = funestra.hud.row.track

        funestra.press(left + x + (x0 + x1) // 2, top + y + height - 4, viewport=WINDOW)

        assert len(engine.seeks) == 1
        assert abs(engine.seeks[0] - engine.duration_ms / 2) <= engine.duration_ms / (x1 - x0)

    def test_the_loops_frames_stay_off_an_item_the_hud_does_not_lie_on(self, tmp_path):
        funestra, engine = self._main_beside(tmp_path, _ASurface())
        funestra.playback.set_ab_loop(1_000, 3_000)
        engine.screenshot = np.zeros((10, 20, 4), dtype=np.uint8)

        funestra.tick(viewport=WINDOW)
        funestra.tick(viewport=WINDOW)

        assert engine.overlays == {}
        assert engine.screenshots == 0


class _AFramesSurface:
    def __init__(self) -> None:
        self.shown: list[tuple[FlickFrame, tuple[int, int]]] = []
        self.filled: list[bool] = []
        self.hidden = 0

    def show(self, frame: FlickFrame, viewport: tuple[int, int], *, fills_height: bool = False) -> None:
        self.shown.append((frame, viewport))
        self.filled.append(fills_height)

    def get_ready(self, soonest_first: list[FlickFrame], viewport: tuple[int, int], *,
                  fills_height: bool = False) -> None:
        pass

    def has_ready(self, _coming: FlickFrame) -> bool:
        return True

    def hide(self) -> None:
        self.hidden += 1


class _AFramesSurfaceThatSaysNothingOfReadiness:
    def __init__(self) -> None:
        self.shown: list[FlickFrame] = []

    def show(self, frame: FlickFrame, _viewport: tuple[int, int]) -> None:
        self.shown.append(frame)

    def hide(self) -> None:
        pass


class TestAUsersOwnFrameElsewhere:
    def test_a_surface_that_says_nothing_of_readiness_shows_a_flick_as_soon_as_it_is_asked_for(
            self, tmp_path):
        surface = _AFramesSurfaceThatSaysNothingOfReadiness()

        funestra, _engine = TestAHudBesideTheItem()._main_beside(
            tmp_path, _ASurface(), genau=True, commands="SHOW genau\n", users_frames=surface)
        funestra.tick(viewport=WINDOW)

        assert surface.shown
        assert isinstance(surface, UsersFrames)

    def test_the_frame_is_handed_over_and_the_video_is_left_alone(self, tmp_path):
        surface = _AFramesSurface()
        funestra, engine = TestAHudBesideTheItem()._main_beside(
            tmp_path, _ASurface(), genau=True, commands="SHOW genau\n", users_frames=surface)
        genau = funestra.runs_here["genau"]

        funestra.tick(viewport=WINDOW)

        frame, viewport = surface.shown[-1]
        assert (frame.frame, frame.played, frame.count, frame.flick, viewport) == (
            genau.frame, genau.played, genau.count, genau.flick, WINDOW)
        assert engine.overlays == {}

    def test_it_is_told_to_fill_the_height_when_the_funestra_is(self, tmp_path):
        surface = _AFramesSurface()
        funestra, _engine = TestAHudBesideTheItem()._main_beside(
            tmp_path, _ASurface(), genau=True, commands="SHOW genau\n", users_frames=surface)

        funestra.apply(set_fill_height(True))
        funestra.tick(viewport=WINDOW)

        assert surface.filled[-1] is True

    def test_it_is_told_when_no_frame_is_up(self, tmp_path):
        surface = _AFramesSurface()
        funestra, _engine = TestAHudBesideTheItem()._main_beside(
            tmp_path, _ASurface(), genau=True, commands="SHOW genau\n", users_frames=surface)
        append_command(tmp_path / "cmd.txt", "SHOW kino")

        funestra.tick(viewport=WINDOW)

        assert surface.hidden == 1


class TestTheWindowsOwnVerbs:
    def _answering(self, tmp_path, commands: str):
        heard: list[str] = []

        def window_verbs(command: str) -> bool:
            heard.append(command)
            return command.startswith("TILT_")

        channels = _main_hud_channels(
            tmp_path, [str(video) for video in _videos(tmp_path, "v0", "v1")], commands=commands)
        _publish_main_hud(tmp_path)
        engine = FakeEngine()
        funestra = Funestra(engine,
            FunestraSetup(
                channels=channels,
                playlist=read_playlist(channels.playlist),
                locked=True,
                sound_is_the_rooms=True,
                users={"kino": Kino},
                window_verbs=window_verbs))
        return funestra, engine, heard

    def test_a_verb_of_the_windows_own_is_answered_and_not_refused(self, tmp_path, caplog):
        funestra, _engine, heard = self._answering(tmp_path, "TILT_UP\n")

        with caplog.at_level("WARNING", logger="funestra.funestra"):
            funestra.tick(viewport=WINDOW)

        assert heard == ["TILT_UP"]
        assert "Unhandled" not in caplog.text

    def test_what_runs_on_the_window_is_asked_first_and_the_funestra_last(self, tmp_path):
        funestra, _engine, heard = self._answering(tmp_path, "KINO_THING\nNEXT\n")

        funestra.tick(viewport=WINDOW)

        assert heard == ["NEXT"]
        assert funestra.runs_here["kino"].commands == ["KINO_THING", "NEXT"]
        assert funestra.playback.index == 1


def test_a_funestra_named_for_the_osr2_slot_reaches_the_osr2_through_it():
    place = Osr2Slot(port=0, logger=logging.getLogger("test.funestra.osr2_slot"),
                    start_thread=start_daemon_thread)
    heard: queue.Queue[tuple[str, str]] = queue.Queue()
    place.write_through(lambda sender, line: heard.put((sender, line)))
    place.start()
    line = osr2_line(Channels(osr2_sender="portrait", osr2_port=place.address[1]))
    try:
        line.want(True)
        deadline = time.monotonic() + 5.0
        while heard.empty() and time.monotonic() < deadline:
            line.park()
            time.sleep(0.005)
    finally:
        line.close()
        place.close()

    sender, said = heard.get_nowait()
    assert sender == "portrait"
    assert said.startswith("L00000I")


class _SlowToPush(FakeEngine):
    def __init__(self, clock: _Clock, took_s: float) -> None:
        super().__init__()
        self._clock, self._took_s = clock, took_s

    def push_still(self) -> None:
        self._clock.now += self._took_s


def test_a_pass_that_runs_past_the_hosts_budget_is_written_down_with_its_slowest_step(
        tmp_path, caplog):
    caplog.set_level(logging.INFO, logger="funestra.frame_record")
    clock = _Clock()
    channels = _channels(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])
    funestra = Funestra(_SlowToPush(clock, 0.012), FunestraSetup(
        channels=channels, playlist=read_playlist(channels.playlist),
        frame_ms=11.0, frame_clock=clock))

    funestra.tick(viewport=WINDOW)

    assert [record.getMessage() for record in caplog.records
            if record.name == "funestra.frame_record"] == [
        "Late pass: 12.0 ms of a 11.0 ms budget, longest step the still's pan "
        "(12.0 ms); 1 late pass(es) since the last line"]


class _SlowAt(FakeEngine):
    def __init__(self, clock: _Clock, took_s: float, *slow: str) -> None:
        super().__init__()
        self._clock, self._took_s, self._slow = clock, took_s, slow

    def _taking_its_time(self, call: str) -> None:
        if call in self._slow:
            self._clock.now += self._took_s

    def settle_on_the_next(self) -> None:
        self._taking_its_time("settle_on_the_next")
        super().settle_on_the_next()

    def stage_next(self, path: Path, start_ms: float | None = None) -> None:
        self._taking_its_time("stage_next")
        super().stage_next(path, start_ms)

    def seek_ms(self, ms: float) -> None:
        self._taking_its_time("seek_ms")
        super().seek_ms(ms)

    def load(self, path: Path, start_ms: float | None = None) -> None:
        self._taking_its_time("load")
        super().load(path, start_ms)

    def overlay(self, ident: int, x: int, y: int, bgra) -> None:
        self._taking_its_time("overlay")
        super().overlay(ident, x, y, bgra)


def _late_lines(caplog) -> list[str]:
    return [record.getMessage() for record in caplog.records
            if record.name == "funestra.frame_record" and record.getMessage().startswith("Late")]


def _late_on(tmp_path, caplog, *slow: str, hud: bool = False
             ) -> tuple[Funestra, _SlowAt, _Clock]:
    caplog.set_level(logging.INFO, logger="funestra.frame_record")
    clock = _Clock()
    channels = _channels(tmp_path, [str(video) for video in _videos(tmp_path, "v0", "v1", "v2")],
                         commands="", hud=hud)
    if hud:
        _publish_hud(tmp_path)
    engine = _SlowAt(clock, 0.040, *slow)
    funestra = Funestra(engine, FunestraSetup(
        channels=channels, playlist=read_playlist(channels.playlist), frame_clock=clock))
    return funestra, engine, clock


class TestTheStepOfALatePass:
    @pytest.mark.parametrize(("slow", "step"), [
        ("settle_on_the_next", "playback clearing the spent item"),
        ("stage_next", "playback staging the next item"),
    ])
    def test_a_roll_onto_the_next_item_names_the_call_that_was_slow(
            self, tmp_path, caplog, slow, step):
        funestra, engine, clock = _late_on(tmp_path, caplog, slow)
        funestra.tick(viewport=WINDOW)
        clock.now += 2.0
        caplog.clear()

        engine.run_out()
        funestra.tick(viewport=WINDOW)

        assert _late_lines(caplog) == [
            f"Late pass: 40.0 ms of a 16.7 ms budget, longest step {step} (40.0 ms); "
            "1 late pass(es) since the last line"]

    @pytest.mark.parametrize(("slow", "step"), [
        ("load", "playback opening the item"),
        ("stage_next", "playback staging the next item"),
    ])
    def test_a_next_from_the_command_file_names_the_call_that_was_slow(
            self, tmp_path, caplog, slow, step):
        funestra, _engine, clock = _late_on(tmp_path, caplog, slow)
        funestra.tick(viewport=WINDOW)
        clock.now += 2.0
        caplog.clear()

        append_command(tmp_path / "cmd.txt", "NEXT")
        funestra.tick(viewport=WINDOW)

        assert _late_lines(caplog) == [
            f"Late pass: 40.0 ms of a 16.7 ms budget, longest step {step} (40.0 ms); "
            "1 late pass(es) since the last line"]

    def test_a_seek_owed_until_the_item_has_a_length_is_named_when_it_is_paid(
            self, tmp_path, caplog):
        funestra, engine, clock = _late_on(tmp_path, caplog, "seek_ms")
        engine.duration_ms = 0.0
        funestra.playback.seek_to(1_000.0)
        funestra.tick(viewport=WINDOW)
        clock.now += 2.0
        caplog.clear()

        engine.duration_ms = 5_000.0
        funestra.tick(viewport=WINDOW)

        assert _late_lines(caplog) == [
            "Late pass: 40.0 ms of a 16.7 ms budget, longest step playback paying an owed seek "
            "(40.0 ms); 1 late pass(es) since the last line"]

    def test_the_pointer_and_keys_dealt_in_the_pass_are_counted_in_it(self, tmp_path, caplog):
        funestra, _engine, clock = _late_on(tmp_path, caplog)

        def slow_input() -> None:
            clock.now += 0.040

        funestra.tick(viewport=WINDOW, take_input=slow_input)

        assert _late_lines(caplog) == [
            "Late pass: 40.0 ms of a 16.7 ms budget, longest step the pointer and keys "
            "(40.0 ms); 1 late pass(es) since the last line"]

    def test_a_hud_mpv_was_slow_to_take_names_the_handing_over(self, tmp_path, caplog):
        funestra, _engine, _clock = _late_on(tmp_path, caplog, "overlay", hud=True)

        funestra.tick(viewport=WINDOW)

        assert _late_lines(caplog) == [
            "Late pass: 40.0 ms of a 16.7 ms budget, longest step handing the HUD to mpv "
            "(40.0 ms); 1 late pass(es) since the last line"]


class TestZoomingTheItem:
    def test_the_wheel_beside_the_hud_zooms_the_item_at_the_pointer(self, tmp_path):
        funestra, engine = _wearing_a_hud(tmp_path)

        funestra.wheel(2, 2, 1, viewport=WINDOW)

        assert engine.zooms == [(2, 2, 1)]

    def test_a_drag_with_the_wheel_button_down_moves_the_zoomed_item(self, tmp_path):
        funestra, engine = _wearing_a_hud(tmp_path)

        funestra.wheel_press(2, 2, viewport=WINDOW)
        funestra.motion(12, 7, held=False, viewport=WINDOW)
        funestra.wheel_release()
        funestra.motion(40, 40, held=False, viewport=WINDOW)

        assert engine.pans == [(10, 5)]


    def test_genaus_frame_is_what_zooms_and_moves_while_it_is_up_and_the_video_under_it_stays(self, tmp_path):
        funestra, engine, _kino = _main(tmp_path, genau=True, commands="SHOW genau\n")
        genau = funestra.runs_here["genau"]
        genau.frame[:, 8:] = 255
        funestra.tick(viewport=WINDOW)
        _x, _y, before = engine.overlays[FIRST_TILE_OVERLAY_ID]

        funestra.wheel(2, 2, 2, viewport=WINDOW)
        funestra.tick(viewport=WINDOW)
        _x, _y, zoomed = engine.overlays[FIRST_TILE_OVERLAY_ID]
        funestra.wheel_press(2, 2, viewport=WINDOW)
        funestra.motion(-400, 2, held=False, viewport=WINDOW)
        funestra.tick(viewport=WINDOW)
        _x, _y, moved = engine.overlays[FIRST_TILE_OVERLAY_ID]

        def white(shown) -> int:
            return int((shown[:, :, 0] > 127).sum())

        assert white(zoomed) < white(before) < white(moved)
        assert (engine.zooms, engine.pans) == ([], [])


class _Opened:
    def __init__(self, monkeypatch) -> None:
        self.names: list[str] = []
        real = io.open

        def counting(file, *args, **kwargs):
            if isinstance(file, (str, os.PathLike)):
                self.names.append(Path(file).name)
            return real(file, *args, **kwargs)

        monkeypatch.setattr(io, "open", counting)
        monkeypatch.setattr(builtins, "open", counting)


class TestAPassWithNothingChanged:
    def test_opens_none_of_the_files_a_main_funestra_is_told_through(self, tmp_path, monkeypatch):
        _radio_beside_the_playlist(tmp_path, ["a.mp4"])
        publish_drive(tmp_path / "drive.txt", DriveHud(speed=40))
        funestra, _engine, _kino = _main(tmp_path, osr2_visualizer=tmp_path / "visualizer.txt")
        (tmp_path / "paused.txt").write_text("0", encoding="utf-8")
        stamped_long_ago(*(tmp_path / name for name in (
            "paused.txt", "playlist.tsv", "playlist.radio.tsv", "main_hud.json", "drive.txt")))
        funestra.tick(viewport=WINDOW)
        opened = _Opened(monkeypatch)

        for _ in range(5):
            funestra.tick(viewport=WINDOW)

        told_through = {"paused.txt", "playlist.tsv", "playlist.radio.tsv", "main_hud.json",
                        "drive.txt", "cmd.txt"}
        assert [name for name in opened.names if name in told_through] == []

    def test_opens_none_of_the_files_a_satellite_is_told_through(self, tmp_path, monkeypatch):
        funestra, _engine = _wearing_a_hud(tmp_path)
        stamped_long_ago(tmp_path / "playlist.tsv", tmp_path / "portrait_hud.json")
        funestra.tick(viewport=WINDOW)
        opened = _Opened(monkeypatch)

        for _ in range(5):
            funestra.tick(viewport=WINDOW)

        told_through = {"paused.txt", "playlist.tsv", "portrait_hud.json", "cmd.txt"}
        assert [name for name in opened.names if name in told_through] == []

    def test_asks_mpv_to_take_down_no_overlay_that_is_not_up(self, tmp_path):
        funestra, engine = _wearing_a_hud(tmp_path)

        for _ in range(5):
            funestra.tick(viewport=WINDOW)

        assert engine.overlays_removed == []


class TestWhatAFunestraHandsOffItsLoop:
    def _handing_off(self, tmp_path):
        worker = WorkerTheTestRuns()
        channels = _channels(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                             commands="", hud=True)
        _publish_hud(tmp_path)
        engine = FakeEngine()
        funestra = Funestra(engine, FunestraSetup(
            channels=channels, playlist=read_playlist(channels.playlist), off_the_loop=worker))
        return funestra, engine, worker

    def test_its_commands_are_the_ones_its_worker_heard_and_the_loop_never_reads_the_file(
            self, tmp_path):
        funestra, _engine, worker = self._handing_off(tmp_path)
        append_command(tmp_path / "cmd.txt", "QUIT")
        funestra.tick(viewport=WINDOW)
        assert (funestra.stopped, (tmp_path / "cmd.txt").read_text(encoding="utf-8")) == (
            False, "QUIT\n")

        worker.listen()
        funestra.tick(viewport=WINDOW)

        assert funestra.stopped is True

    def test_a_command_is_taken_on_the_read_its_worker_woke_for_with_no_second_bell_to_wait_on(
            self, tmp_path):
        funestra, _engine, worker = self._handing_off(tmp_path)
        worker.listen()
        with (tmp_path / "cmd.txt").open("a", encoding="utf-8") as sent_from_another_process:
            sent_from_another_process.write("QUIT\n")

        worker.listen()
        funestra.tick(viewport=WINDOW)

        assert funestra.stopped is True

    def test_its_worker_reads_its_commands_paused_flag_and_list_when_their_bells_ring(
            self, tmp_path):
        _funestra, _engine, worker = self._handing_off(tmp_path)

        assert worker.rung_by == [["cmd.txt", "paused.txt", "playlist.tsv"], ["portrait_hud.json"]]

    def test_its_paused_flag_and_its_list_are_the_ones_its_worker_heard(self, tmp_path):
        funestra, engine, worker = self._handing_off(tmp_path)
        newer = _videos(tmp_path, "v1")[0]
        (tmp_path / "paused.txt").write_text("1", encoding="utf-8")
        write_playlist(tmp_path / "playlist.tsv", [PlaylistItem(newer)])
        funestra.tick(viewport=WINDOW)
        assert (engine.paused, funestra.playback.current_video) == (False, tmp_path / "v0.mp4")

        worker.listen()
        funestra.tick(viewport=WINDOW)

        assert (engine.paused, funestra.playback.current_video) == (True, newer)

    def test_a_paused_flag_its_worker_heard_holds_on_every_pass_after(self, tmp_path):
        funestra, engine, worker = self._handing_off(tmp_path)
        (tmp_path / "paused.txt").write_text("1", encoding="utf-8")
        worker.listen()
        funestra.tick(viewport=WINDOW)

        funestra.playback.set_paused(False)
        funestra.tick(viewport=WINDOW)

        assert engine.paused is True

    def test_what_its_hud_shows_is_what_its_worker_read_and_the_loop_never_reads_the_file(
            self, tmp_path):
        funestra, engine, worker = self._handing_off(tmp_path)
        funestra.tick(viewport=WINDOW)
        assert HUD_OVERLAY_ID not in engine.overlays

        worker.listen()
        funestra.tick(viewport=WINDOW)

        assert HUD_OVERLAY_ID in engine.overlays

    def test_the_thumbnails_on_its_huds_nav_map_are_loaded_by_its_worker(self, tmp_path):
        funestra, engine, worker = self._handing_off(tmp_path)
        thumbnail = tmp_path / "made_up_thumbnail.png"
        Image.new("RGB", (40, 60), (30, 60, 90)).save(thumbnail)
        _publish_hud(tmp_path, corner={"path": "C:/made/up.mp4", "thumb": str(thumbnail)})
        worker.listen()
        funestra.tick(viewport=WINDOW)
        assert HUD_OVERLAY_ID not in engine.overlays

        worker.run_the_jobs()
        funestra.tick(viewport=WINDOW)

        assert HUD_OVERLAY_ID in engine.overlays

    def test_a_window_of_its_own_gets_a_worker_of_its_own_and_closes_it(self, tmp_path):
        channels = _channels(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])
        with patch("funestra.funestra.MpvEngine", return_value=FakeEngine()):
            funestra = Funestra.on_window(4242, FunestraSetup(
                channels=channels, playlist=read_playlist(channels.playlist)))

        funestra.tick(viewport=WINDOW)
        funestra.close()

        assert "loads=1" in _status(tmp_path)
        assert not [thread for thread in threading.enumerate()
                    if thread.name in ("funestra-off-the-loop", "funestra-listening")]

    def test_on_a_window_genaus_frames_are_scaled_ahead_on_threads_that_never_draw_the_window(
            self, tmp_path, monkeypatch):
        frames = [np.full((8, 16, 3), shade, dtype=np.uint8) for shade in (10, 20, 30)]
        scaled_on: dict[int, str] = {}

        def noting_its_thread(frame, size):
            scaled_on[int(frame[0, 0, 0])] = threading.current_thread().name
            return scaled_bgra(frame, size)

        class _GenauWithFrames(Genau):
            def own_frame(self) -> FlickFrame:
                return replace(super().own_frame(), frame=frames[0], frames=frames)

        monkeypatch.setattr("funestra.frame_scaling.scaled_bgra", noting_its_thread)
        channels = _channels(tmp_path, [str(video) for video in _videos(tmp_path, "v0")])
        append_command(channels.command, "SHOW genau")
        with patch("funestra.funestra.MpvEngine", return_value=FakeEngine()):
            funestra = Funestra.on_window(4242, FunestraSetup(
                channels=channels, playlist=read_playlist(channels.playlist),
                users={"kino": Kino, "genau": _GenauWithFrames}))

        wait_until(lambda: {20, 30} <= set(scaled_on), pump=lambda: funestra.tick(viewport=WINDOW))
        funestra.close()

        assert {scaled_on[20], scaled_on[30]}.isdisjoint({threading.current_thread().name})

    def test_its_status_is_written_by_the_worker(self, tmp_path):
        funestra, _engine, worker = self._handing_off(tmp_path)

        funestra.tick(viewport=WINDOW)

        assert [name for name, _text in worker.published] == ["status.txt"]
        assert not (tmp_path / "status.txt").exists()

    def test_a_press_on_its_item_is_asked_of_the_host_by_the_worker(self, tmp_path):
        funestra, engine, worker = self._handing_off(tmp_path)
        worker.listen()
        funestra.tick(viewport=WINDOW)
        left, top, hud = engine.overlays[HUD_OVERLAY_ID]

        funestra.press(left + hud.shape[1] // 2, top + hud.shape[0] + 20, viewport=WINDOW)

        assert worker.asked == [OMNIPAUSE_TOGGLE]
        assert not (tmp_path / "dashboard_cmd.txt").exists()

    def test_each_pass_takes_what_the_worker_has_done_and_closing_closes_it(self, tmp_path):
        funestra, _engine, worker = self._handing_off(tmp_path)

        funestra.tick(viewport=WINDOW)
        funestra.tick(viewport=WINDOW)
        funestra.close()

        assert (worker.delivered, worker.closed) == (2, True)


def test_a_flag_written_twice_in_place_inside_one_tick_of_the_file_clock_is_still_heard(tmp_path):
    flag = tmp_path / "paused.txt"
    now = [0]
    funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                 commands="", setup_choices={"file_clock_ns": lambda: now[0]})
    flag.write_text("0", encoding="utf-8")
    one_stamp = flag.stat()
    now[0] = one_stamp.st_mtime_ns
    funestra.tick(viewport=WINDOW)

    flag.write_text("1", encoding="utf-8")
    os.utime(flag, ns=(one_stamp.st_atime_ns, one_stamp.st_mtime_ns))
    funestra.tick(viewport=WINDOW)

    assert engine.paused is True


def test_a_press_made_again_on_the_item_asks_the_app_for_the_pause_and_tells_it_so(tmp_path):
    funestra, _engine = _funestra(tmp_path, [str(_videos(tmp_path, "v0")[0])], in_a_session=True)

    funestra.press_again(300, 200, viewport=WINDOW)

    assert _asked(tmp_path) == [OMNIPAUSE_TOGGLE, PRESSED_AGAIN]


def test_the_status_says_when_the_position_was_read_on_the_clock_every_program_shares(tmp_path):
    channels = _channels(tmp_path, [str(_videos(tmp_path, "v0")[0])])
    funestra = Funestra(FakeEngine(), FunestraSetup(
        channels=channels, playlist=read_playlist(channels.playlist), clock=lambda: 1234.5))

    assert funestra.status_fields()["read_at"] == "1234.500"


class TestAVideoThatStandsStill:
    def _playing(self, tmp_path):
        now = [0.0]
        funestra, engine = _funestra(tmp_path, [str(video) for video in _videos(tmp_path, "v0")],
                                     hud=True, commands="",
                                     setup_choices={"clock": lambda: now[0]})
        (tmp_path / "paused.txt").write_text("0", encoding="utf-8")
        _publish_hud(tmp_path)
        engine.position_ms = 1_200.0
        funestra.tick(viewport=WINDOW)
        return funestra, engine, now

    def test_held_by_a_scrubber_press_it_says_the_scrubber_holds_it(self, tmp_path, caplog):
        funestra, engine, now = self._playing(tmp_path)
        funestra.press(*_on_the_row(funestra, engine), viewport=WINDOW)
        funestra.tick(viewport=WINDOW)

        now[0] = 4.0
        with caplog.at_level(logging.WARNING):
            funestra.tick(viewport=WINDOW)

        assert [record.getMessage() for record in caplog.records] == [
            f"The video has stood still at {engine.position_ms:.0f} ms for 4 s while it should "
            "play: the scrubber is held, which keeps it paused"]

    def test_playing_it_says_what_mpv_says_of_it(self, tmp_path, caplog):
        funestra, engine, now = self._playing(tmp_path)
        engine.what_mpv_says = "pause=no core-idle=yes"

        now[0] = 4.0
        with caplog.at_level(logging.WARNING):
            funestra.tick(viewport=WINDOW)

        assert [record.getMessage() for record in caplog.records] == [
            f"The video has stood still at {engine.position_ms:.0f} ms for 4 s while it should "
            "play: mpv says pause=no core-idle=yes"]

    def test_moving_again_it_says_after_how_long(self, tmp_path, caplog):
        funestra, engine, now = self._playing(tmp_path)
        now[0] = 4.0
        funestra.tick(viewport=WINDOW)

        now[0], engine.position_ms = 9.0, 1_250.0
        caplog.clear()
        with caplog.at_level(logging.INFO):
            funestra.tick(viewport=WINDOW)

        assert [record.getMessage() for record in caplog.records] == [
            "The video moves again after standing still for 9 s"]

    def test_paused_while_it_stands_still_it_never_says_it_moves_again(self, tmp_path, caplog):
        funestra, _engine, now = self._playing(tmp_path)
        now[0] = 4.0
        funestra.tick(viewport=WINDOW)

        (tmp_path / "paused.txt").write_text("1", encoding="utf-8")
        now[0] = 5.0
        caplog.clear()
        with caplog.at_level(logging.INFO):
            funestra.tick(viewport=WINDOW)

        assert [record.getMessage() for record in caplog.records
                if "moves again" in record.getMessage()] == []
