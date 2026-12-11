from __future__ import annotations

import contextlib
import logging
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pygame
import pytest
from app_support.bell import ring
from app_support.black_margins import ShownPart
from PIL import Image

import funestra.program.app as program_app
from funestra.channel_manifest import channel_flag, channels_from_args
from funestra.funestra import Channels
from funestra.funestra_setup import FunestraSetup
from funestra.funestra_verbs import QUIT
from funestra.modes import MainMode
from funestra.playlist import PlaylistItem, write_playlist
from funestra.program.app import _run
from funestra.program.cli import build_parser, resolve_playlist
from funestra.program.window_verbs import WindowVerbs
from funestra.zoom_to_fit import ZOOMS_NOTHING, zoom_for_the_library

WINDOW = (640, 480)


class _FakePygame:
    QUIT = 256
    MOUSEBUTTONDOWN = 1025
    MOUSEMOTION = 1024

    def __init__(self, event_batches=()):
        self._batches = list(event_batches)
        self.quit_called = False
        self.display = SimpleNamespace(
            set_icon=lambda *_a: None,
            set_mode=lambda *_a, **_kw: None,
            set_caption=lambda *_a: None,
            get_wm_info=lambda: {"window": 4242},
            get_window_size=lambda: WINDOW,
        )
        self.event = SimpleNamespace(get=self._next_batch)
        self.time = SimpleNamespace(Clock=lambda: SimpleNamespace(tick=lambda _fps: None))
        self.NOFRAME = 32
        self.HIDDEN = 128
        self.KEYDOWN = 768
        self.mouse = SimpleNamespace(get_pos=lambda: (0, 0))
        self.key = pygame.key
        self.window = SimpleNamespace(resizable=False)
        self.Window = SimpleNamespace(from_display_module=lambda: self.window)

    def _next_batch(self):
        return self._batches.pop(0) if self._batches else []

    def init(self):
        pass

    def quit(self):
        self.quit_called = True


class _FakeFunestra:
    def __init__(self, *, passes: int = 1) -> None:
        self._passes_left = passes
        self.ticks: list[tuple[int, int]] = []
        self.presses: list[tuple] = []
        self.right_presses: list[tuple] = []
        self.motions: list[tuple] = []
        self.closes_requested = 0
        self.closed = False
        self.applied: list[str] = []

    @property
    def stopped(self) -> bool:
        return self._passes_left <= 0

    def tick(self, *, viewport, take_input) -> None:
        take_input()
        self.ticks.append(viewport)
        self._passes_left -= 1

    def press(self, x, y, *, viewport) -> None:
        self.presses.append((x, y, viewport))

    def right_press(self, x, y, *, viewport) -> None:
        self.right_presses.append((x, y, viewport))

    def motion(self, x, y, *, held, viewport) -> None:
        self.motions.append((x, y, held, viewport))

    def close_requested(self) -> None:
        self.closes_requested += 1

    def close(self) -> None:
        self.closed = True

    def apply(self, command: str) -> None:
        self.applied.append(command)
        self._passes_left = 0


class _OpensAFunestra:
    def __init__(self, funestra: _FakeFunestra) -> None:
        self.funestra = funestra
        self.asked: tuple | None = None

    def on_window(self, wid, setup):
        self.asked = (wid, setup)
        return self.funestra


def _loop_args(tmp_path: Path, playlist: list[Path], *, no_audio: bool = False,
               tile: bool = False, **extra: str):
    argv = [channel_flag("playlist"), str(tmp_path / "playlist.tsv"),
            channel_flag("command"), str(tmp_path / "cmd.txt"),
            channel_flag("paused"), str(tmp_path / "paused.txt"),
            channel_flag("status"), str(tmp_path / "status.txt"),
            "--title", "Portrait AI Funestra"]
    if no_audio:
        argv.append("--no-audio")
    if tile:
        argv.append("--tile")
    for flag, value in extra.items():
        argv += [f"--{flag.replace('_', '-')}"] + ([] if value is True else [value])
    (tmp_path / "playlist.tsv").write_text(
        "".join(f"{video}\n" for video in playlist), encoding="utf-8")
    return build_parser().parse_args(argv)


PILLARBOXED = ShownPart(1440, 1080, 240, 0)


def _videos(tmp_path: Path, *names: str) -> list[Path]:
    out = []
    for name in names:
        video = tmp_path / f"{name}.mp4"
        video.write_bytes(b"")
        out.append(video)
    return out


def _run_loop(tmp_path: Path, args, *, fake=None, passes: int = 1, claim_identity=None,
              wear_button=lambda *_worn: None, before_the_window=lambda: None, **how):
    fake = fake or _FakePygame()
    how.setdefault("library", lambda: None)
    opens = _OpensAFunestra(_FakeFunestra(passes=passes))
    with patch("funestra.program.app.pygame", fake), \
         patch("funestra.program.app.before_the_window_exists", before_the_window), \
         patch("funestra.program.app.wear_the_sessions_taskbar_button", wear_button), \
         patch("funestra.program.app.Funestra", opens):
        code = _run(args, playlist=resolve_playlist(args), claim_identity=claim_identity, **how)
    return code, opens, fake


def test_a_funestra_wears_the_icon_the_session_hands_it(tmp_path):
    handed = tmp_path / "preview_icon.ico"
    Image.new("RGBA", (16, 16), (200, 30, 30, 255)).save(handed)
    args = _loop_args(tmp_path, _videos(tmp_path, "v0"), icon=str(handed))
    fake = _FakePygame()
    worn = []
    fake.display.set_icon = worn.append
    fake.image = pygame.image

    _run_loop(tmp_path, args, fake=fake)

    assert len(worn) == 1


def test_the_funestra_is_opened_on_the_window_with_what_the_launch_hands_it(tmp_path):
    args = _loop_args(tmp_path, _videos(tmp_path, "v0", "v1"))

    _code, opens, _fake = _run_loop(tmp_path, args)

    wid, setup = opens.asked
    assert wid == 4242
    assert setup._replace(window_verbs=None) == FunestraSetup(
        channels=Channels(**channels_from_args(args)),
        playlist=resolve_playlist(args),
        audible=True,
        tiles=False,
        window_verbs=None,
    )


def test_it_zooms_past_black_margins_recorded_in_the_computers_library(tmp_path):
    flat, vr = _videos(tmp_path, "scene", "room")[0], tmp_path / "vr" / "room.mp4"
    vr.parent.mkdir()
    vr.write_bytes(b"")
    args = _loop_args(tmp_path, [flat], vr_folder=str(vr.parent))
    for video in (flat, vr):
        zoom_for_the_library(tmp_path, measure=lambda _video: PILLARBOXED).shown_part_now(video)

    _code, opens, _fake = _run_loop(tmp_path, args, library=lambda: tmp_path)

    zoom = opens.asked[1].zoom
    assert zoom.shown_part(flat) == PILLARBOXED
    assert zoom.shown_part(vr) is None, "a VR video fills the headset's view as it was made"


def test_on_a_computer_with_no_library_it_zooms_nothing(tmp_path):
    args = _loop_args(tmp_path, _videos(tmp_path, "v0"))

    _code, opens, _fake = _run_loop(tmp_path, args, library=lambda: None)

    assert opens.asked[1].zoom is ZOOMS_NOTHING


def test_launched_with_genaus_files_it_opens_with_kino_first_and_genau_beside_it(tmp_path):
    args = _loop_args(tmp_path, _videos(tmp_path, "v0"), genau_command_file=str(tmp_path / "g.txt"),
                      genau_paused_file=str(tmp_path / "gp.txt"),
                      genau_status_file=str(tmp_path / "gs.txt"),
                      genau_drive_file=str(tmp_path / "gd.txt"),
                      genau_flicks_file=str(tmp_path / "flicks.tsv"), genau_beat_port="50601")

    _code, opens, _fake = _run_loop(tmp_path, args)

    assert list(opens.asked[1].users) == [MainMode.KINO, MainMode.GENAU]


def test_no_audio_opens_a_silent_one(tmp_path):
    args = _loop_args(tmp_path, _videos(tmp_path, "v0"), no_audio=True)

    _code, opens, _fake = _run_loop(tmp_path, args)

    assert opens.asked[1].audible is False


def test_tile_opens_one_that_tiles_its_item(tmp_path):
    args = _loop_args(tmp_path, _videos(tmp_path, "v0"), tile=True)

    _code, opens, _fake = _run_loop(tmp_path, args)

    assert opens.asked[1].tiles is True


def test_each_pass_hands_it_the_windows_size_until_it_stops_then_closes_it(tmp_path):
    args = _loop_args(tmp_path, _videos(tmp_path, "v0"))

    code, opens, fake = _run_loop(tmp_path, args, passes=3)

    assert code == 0
    assert opens.funestra.ticks == [WINDOW, WINDOW, WINDOW]
    assert opens.funestra.closed
    assert fake.quit_called


def _press(pos, button=1):
    return SimpleNamespace(type=_FakePygame.MOUSEBUTTONDOWN, button=button, pos=pos)


def _motion(pos, *, held: bool):
    return SimpleNamespace(type=_FakePygame.MOUSEMOTION, pos=pos, buttons=(int(held), 0, 0))


def test_a_left_press_a_right_press_and_a_motion_reach_it_placed_in_the_window(tmp_path):
    args = _loop_args(tmp_path, _videos(tmp_path, "v0"))
    fake = _FakePygame(event_batches=[[_press((10, 20)), _press((11, 21), button=3),
                                       _motion((30, 40), held=True)]])

    _code, opens, _fake = _run_loop(tmp_path, args, fake=fake)

    assert opens.funestra.presses == [(10, 20, WINDOW)]
    assert opens.funestra.right_presses == [(11, 21, WINDOW)]
    assert opens.funestra.motions == [(30, 40, True, WINDOW)]


def test_the_windows_close_is_the_funestras_to_answer_and_the_loop_goes_on(tmp_path):
    args = _loop_args(tmp_path, _videos(tmp_path, "v0"))
    fake = _FakePygame(event_batches=[[SimpleNamespace(type=_FakePygame.QUIT)]])

    _code, opens, _fake = _run_loop(tmp_path, args, fake=fake, passes=2)

    assert opens.funestra.closes_requested == 1
    assert len(opens.funestra.ticks) == 2


def test_the_window_takes_the_size_fun_time_gives_it_from_outside(tmp_path):
    args = _loop_args(tmp_path, _videos(tmp_path, "v0"))

    _code, _opens, fake = _run_loop(tmp_path, args)

    assert fake.window.resizable is True


@pytest.fixture
def plays(monkeypatch):
    played = []
    monkeypatch.setattr(program_app, "set_up_logging", lambda _log_file: None)
    monkeypatch.setattr(program_app, "_run", lambda _args, _playlist, **_how: played.append("plays") or 0)
    return played


def test_the_funestra_plays_ahead_of_background_work(tmp_path, monkeypatch, plays):
    playlist = tmp_path / "playlist.tsv"
    playlist.write_text(f"{_videos(tmp_path, 'v0')[0]}\n", encoding="utf-8")

    @contextlib.contextmanager
    def ahead_on_the_processor():
        plays.append("ahead")
        yield
        plays.append("back")

    monkeypatch.setattr(program_app, "ahead_on_the_processor", ahead_on_the_processor)

    assert program_app.main([channel_flag("playlist"), str(playlist)]) == 0
    assert plays == ["ahead", "plays", "back"]


def test_a_funestra_named_no_list_ends_at_once_saying_so(plays, caplog):
    assert program_app.main([]) == 1
    assert "No videos to play" in caplog.text
    assert plays == []


def test_a_funestra_launched_on_an_empty_list_opens_and_plays_the_list_once_it_is_written(
        tmp_path):
    args = _loop_args(tmp_path, [])
    video = _videos(tmp_path, "v0")[0]
    fake = _FakePygame()
    looked = []

    def the_app_writes_the_list_after_a_while():
        looked.append("looked")
        if len(looked) == 3:
            write_playlist(tmp_path / "playlist.tsv", [PlaylistItem(video)])
        return []

    fake.event.get = the_app_writes_the_list_after_a_while

    code, opens, _fake = _run_loop(tmp_path, args, fake=fake)

    assert code == 0
    assert [item.path for item in opens.asked[1].playlist] == [video]


def test_a_funestra_waiting_for_its_list_reads_it_when_its_bell_rings_never_on_a_clock(
        tmp_path, monkeypatch):
    monkeypatch.setattr(program_app, "_PUMP_THE_WINDOW_EVERY_S", 0.001)
    args = _loop_args(tmp_path, [])
    video = _videos(tmp_path, "v0")[0]
    fake = _FakePygame()
    looked = []

    def written_at_once_and_rung_much_later():
        looked.append("looked")
        if len(looked) == 3:
            (tmp_path / "playlist.tsv").write_text(f"{video}\n", encoding="utf-8")
        if len(looked) == 30:
            ring(tmp_path / "playlist.tsv")
        return []

    fake.event.get = written_at_once_and_rung_much_later

    code, opens, _fake = _run_loop(tmp_path, args, fake=fake)

    assert (code, [item.path for item in opens.asked[1].playlist]) == (0, [video])
    assert len(looked) >= 30


def _genau_args(tmp_path: Path) -> dict[str, str]:
    return {f"genau_{name}_file": str(tmp_path / f"genau_{name}.txt")
            for name in ("command", "paused", "status", "drive", "flicks")} | {
        "genau_beat_port": "50601"}


def test_a_funestra_launched_with_genau_on_no_list_opens_once_the_app_writes_its_flicks(tmp_path):
    args = _loop_args(tmp_path, [], **_genau_args(tmp_path))
    fake = _FakePygame()
    looked = []

    def the_app_writes_the_flicks_after_a_while():
        looked.append("looked")
        if len(looked) == 3:
            write_playlist(tmp_path / "genau_flicks.txt",
                           [PlaylistItem(Path("C:/example/flicks/alpha.mp4"))])
        return []

    fake.event.get = the_app_writes_the_flicks_after_a_while

    code, opens, _fake = _run_loop(tmp_path, args, fake=fake)

    assert (code, opens.asked[1].playlist) == (0, [])


def test_a_funestra_launched_with_genau_still_opens_on_its_list_when_that_comes_first(tmp_path):
    args = _loop_args(tmp_path, _videos(tmp_path, "v0"), **_genau_args(tmp_path))

    _code, opens, _fake = _run_loop(tmp_path, args)

    assert [item.path.name for item in opens.asked[1].playlist] == ["v0.mp4"]


def test_a_funestra_launched_with_genau_waiting_on_both_lists_ends_when_told_to_quit(tmp_path):
    args = _loop_args(tmp_path, [], **_genau_args(tmp_path))
    (tmp_path / "cmd.txt").write_text(f"{QUIT}\n", encoding="utf-8")

    code, opens, fake = _run_loop(tmp_path, args)

    assert (code, opens.asked, fake.quit_called) == (0, None, True)


def test_a_funestra_still_waiting_for_its_list_ends_when_told_to_quit(tmp_path):
    args = _loop_args(tmp_path, [])
    (tmp_path / "cmd.txt").write_text("QUIT\n", encoding="utf-8")

    code, opens, fake = _run_loop(tmp_path, args)

    assert code == 0
    assert opens.asked is None
    assert fake.quit_called


def test_a_funestra_opens_where_the_launch_placed_it(tmp_path):
    try:
        _run_loop(tmp_path, _loop_args(tmp_path, _videos(tmp_path, "v0"), x="-1200", y="40"))

        assert os.environ["SDL_VIDEO_WINDOW_POS"] == "-1200,40"
    finally:
        os.environ.pop("SDL_VIDEO_WINDOW_POS", None)


def test_a_funestra_takes_its_taskbar_identity_before_its_window_exists(tmp_path):
    order = []
    fake = _FakePygame()
    fake.init = lambda: order.append("window")

    _run_loop(tmp_path, _loop_args(tmp_path, _videos(tmp_path, "v0"), taskbar_identity="Made.Up"),
              fake=fake, claim_identity=order.append)

    assert order == ["Made.Up", "window"]


def test_a_funestras_window_wears_the_sessions_taskbar_button_once_it_exists(tmp_path):
    order = []
    fake = _FakePygame()
    fake.display.set_mode = lambda *_a, **_kw: order.append("window")

    _run_loop(tmp_path, _loop_args(tmp_path, _videos(tmp_path, "v0"), taskbar_identity="Made.Up"),
              fake=fake, claim_identity=lambda _identity: None,
              wear_button=lambda *worn: order.append(worn))

    assert order == ["window", (4242, "Made.Up")]


def test_a_refused_taskbar_identity_never_costs_the_funestra_its_start(tmp_path):
    def refuse(_identity):
        raise OSError("refused")

    code, opens, _fake = _run_loop(
        tmp_path, _loop_args(tmp_path, _videos(tmp_path, "v0"), taskbar_identity="Made.Up"),
        claim_identity=refuse)

    assert code == 0
    assert opens.asked is not None


def test_a_funestra_asked_to_open_hidden_opens_a_window_nobody_sees_yet(tmp_path):
    fake = _FakePygame()
    opened_with = []
    fake.display.set_mode = lambda _size, flags: opened_with.append(flags)

    _run_loop(tmp_path, _loop_args(tmp_path, _videos(tmp_path, "v0"), hidden=True), fake=fake)
    _run_loop(tmp_path, _loop_args(tmp_path, _videos(tmp_path, "v0")), fake=fake)

    assert opened_with == [fake.NOFRAME | fake.HIDDEN, fake.NOFRAME]


def test_the_window_answers_the_verbs_about_itself(tmp_path):
    _code, opens, _fake = _run_loop(tmp_path, _loop_args(tmp_path, _videos(tmp_path, "v0")))

    assert isinstance(opens.asked[1].window_verbs, WindowVerbs)


def _key(key, mod=0):
    return SimpleNamespace(type=_FakePygame.KEYDOWN, key=key, mod=mod)


_FakePygame.KEYDOWN = 768


def test_a_funestra_asked_for_its_keys_tells_the_app_each_one_pressed_on_it(tmp_path):
    asks = tmp_path / "asks.txt"
    args = _loop_args(tmp_path, _videos(tmp_path, "v0"), keys=True, dashboard_cmd_file=str(asks))
    fake = _FakePygame(event_batches=[[_key(pygame.K_LEFT, pygame.KMOD_LSHIFT), _key(pygame.K_RETURN)]])

    _run_loop(tmp_path, args, fake=fake)

    assert asks.read_text(encoding="utf-8").split() == ["key|left|shift", "key|return|"]


def test_a_funestra_not_asked_for_its_keys_keeps_them_to_itself(tmp_path):
    asks = tmp_path / "asks.txt"
    args = _loop_args(tmp_path, _videos(tmp_path, "v0"), dashboard_cmd_file=str(asks))

    _run_loop(tmp_path, args, fake=_FakePygame(event_batches=[[_key(pygame.K_LEFT)]]))

    assert not asks.exists()


def test_a_funestra_ends_once_the_app_it_was_started_for_has_gone(tmp_path):
    args = _loop_args(tmp_path, _videos(tmp_path, "v0"), ends_with="4321")
    watched = []

    def gone_at_once(pid, then):
        watched.append(pid)
        then()

    _code, opens, _fake = _run_loop(tmp_path, args, passes=3, when_the_app_ends=gone_at_once)

    assert (opens.funestra.applied, watched) == ([QUIT], [4321])


def test_a_funestra_whose_app_is_still_there_plays_on(tmp_path):
    args = _loop_args(tmp_path, _videos(tmp_path, "v0"), ends_with="4321")

    _code, opens, _fake = _run_loop(tmp_path, args, passes=3,
                                    when_the_app_ends=lambda _pid, _then: None)

    assert opens.funestra.applied == []
    assert len(opens.funestra.ticks) == 3


def test_a_funestra_started_for_no_app_watches_for_no_app_to_end(tmp_path):
    def never(_pid, _then):
        raise AssertionError("watched an app it was not started for")

    _code, opens, _fake = _run_loop(tmp_path, _loop_args(tmp_path, _videos(tmp_path, "v0")),
                                    passes=3, when_the_app_ends=never)

    assert len(opens.funestra.ticks) == 3


def test_a_funestra_still_waiting_for_its_list_ends_once_its_app_has_gone(tmp_path):
    args = _loop_args(tmp_path, [], ends_with="4321")

    code, opens, fake = _run_loop(tmp_path, args, when_the_app_ends=lambda _pid, then: then())

    assert (code, opens.asked, fake.quit_called) == (0, None, True)


def test_the_focusing_click_is_asked_for_before_the_window_exists(tmp_path):
    order = []
    fake = _FakePygame()
    fake.init = lambda: order.append("window")

    _run_loop(tmp_path, _loop_args(tmp_path, _videos(tmp_path, "v0")), fake=fake,
              before_the_window=lambda: order.append("asked for the click"))

    assert order == ["asked for the click", "window"]


def test_asked_to_keep_a_log_the_program_writes_what_it_logs_to_a_file_that_stops_growing(tmp_path):
    log_file = tmp_path / "kept" / "funestra.log"
    root = logging.getLogger()
    before = list(root.handlers)
    try:
        program_app.set_up_logging(log_file)
        logging.getLogger("funestra.made_up").warning("a made-up line")
        [kept] = [handler for handler in root.handlers if handler not in before]
        kept.flush()

        assert "a made-up line" in log_file.read_text(encoding="utf-8")
        assert 0 < kept.maxBytes <= 1_000_000
    finally:
        for handler in [handler for handler in root.handlers if handler not in before]:
            root.removeHandler(handler)
            handler.close()


def test_the_program_keeps_its_log_in_the_file_named_on_its_command(tmp_path, monkeypatch, plays):
    kept_in = []
    monkeypatch.setattr(program_app, "set_up_logging", kept_in.append)
    playlist = tmp_path / "playlist.tsv"
    playlist.write_text(f"{_videos(tmp_path, 'v0')[0]}\n", encoding="utf-8")

    program_app.main([channel_flag("playlist"), str(playlist), "--log-file", str(tmp_path / "funestra.log")])

    assert kept_in == [tmp_path / "funestra.log"]
