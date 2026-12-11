from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

import pygame
from app_support.bell import ListeningBell
from app_support.haglio_settings import the_computers_library
from app_support.logging_utils import install_exception_logging, kept_in_a_file
from app_support.processes import wait_for_end
from app_support.threading_utils import start_daemon_thread
from app_support.win32 import set_app_user_model_id

from ..channel_manifest import EVERY_CHANNEL, channel_flag, channels_from_args
from ..funestra import Channels, Funestra, Users
from ..funestra_priority import ahead_on_the_processor
from ..funestra_setup import FunestraSetup
from ..funestra_verbs import QUIT
from ..playlist import PlaylistItem, read_playlist
from ..zoom_to_fit import ZoomsNothing, ZoomToFit, zoom_leaving_vr_alone
from .asks import tell_the_app_a_key, tell_the_app_it_came_forward
from .cli import build_parser, resolve_playlist
from .genau_launch import GenauLaunch, genau_from_args
from .input import Input
from .placement import WindowPlacement
from .window import (
    before_the_window_exists,
    claim_the_sessions_taskbar_identity,
    replace_pygames_logo_with,
    run_the_window,
    take_outside_resizes,
    wear_the_sessions_taskbar_button,
)
from .window_verbs import WindowVerbs

logger = logging.getLogger(__name__)

_PUMP_THE_WINDOW_EVERY_S = 0.1
AppEnds = Callable[[int, Callable[[], None]], None]


def set_up_logging(log_file: Path | None = None) -> logging.Logger:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    if log_file is not None:
        logging.getLogger().addHandler(kept_in_a_file(log_file))
    install_exception_logging(logger)
    return logger


def main(argv: list[str] | None = None, *, channels: Sequence[str] = EVERY_CHANNEL,
         silent: bool = False) -> int:
    args = build_parser(channels).parse_args(argv)
    set_up_logging(args.log_file)
    if args.playlist is None:
        logger.error("No videos to play (need %s)", channel_flag("playlist"))
        return 1
    with ahead_on_the_processor():
        return _run(args, resolve_playlist(args), channels=channels, silent=silent)


def _open_window(placement: WindowPlacement, claim_identity, *, hidden: bool = False) -> int:
    # SDL: before the window exists and before pygame.init(), or SDL eats the click that focuses
    # this window (funestra.sdl_hints).
    before_the_window_exists()
    # Windows reads a process's taskbar identity as each window is created.
    claim_the_sessions_taskbar_identity(placement.taskbar_identity, claim=claim_identity)
    pygame.init()
    if placement.x is not None and placement.y is not None:
        os.environ["SDL_VIDEO_WINDOW_POS"] = f"{placement.x},{placement.y}"
    replace_pygames_logo_with(pygame, placement.icon)
    # Borderless, so the client area is the place it was given: mpv paints into this window by its
    # handle and the pygame surface is never blitted.
    pygame.display.set_mode((placement.width, placement.height),
                            pygame.NOFRAME | (pygame.HIDDEN if hidden else 0))
    take_outside_resizes(pygame)
    pygame.display.set_caption(placement.title)
    hwnd = pygame.display.get_wm_info()["window"]
    wear_the_sessions_taskbar_button(hwnd, placement.taskbar_identity)
    return hwnd


def _a_list_once_one_is_written(channels: Channels, still_wanted: Callable[[], bool],
                                flicks: Path | None) -> list[PlaylistItem] | None:
    written = threading.Event()
    written.set()
    bells = [ListeningBell(path, on_ring=written.set)
             for path in (channels.command, channels.playlist, flicks) if path is not None]
    try:
        while True:
            pygame.event.get()
            if not still_wanted():
                return None
            if written.is_set():
                written.clear()
                if QUIT in _lines_of(channels.command):
                    return None
                playlist = read_playlist(channels.playlist)
                if playlist or (flicks is not None and read_playlist(flicks)):
                    return playlist
            written.wait(_PUMP_THE_WINDOW_EVERY_S)
    finally:
        for bell in bells:
            bell.close()


def _lines_of(path: Path | None) -> list[str]:
    try:
        return path.read_text(encoding="utf-8").split() if path else []
    except OSError:
        return []


def _once_it_ends(pid: int, then: Callable[[], None]) -> None:
    start_daemon_thread(target=lambda: (wait_for_end(pid), then()), name="its app ends")


def _the_end_of(pid: int | None, when_the_app_ends: AppEnds) -> threading.Event:
    ended = threading.Event()
    if pid is not None:
        when_the_app_ends(pid, ended.set)
    return ended


class _EndsWithItsApp:
    def __init__(self, ended: threading.Event, funestra) -> None:
        self._ended, self._funestra = ended, funestra
        self._quit = False

    def look(self) -> None:
        if self._ended.is_set() and not self._quit:
            self._quit = True
            self._funestra.apply(QUIT)


def _kino_and_genau(launch: GenauLaunch | None, notice: Path | None,
                    zoom: ZoomToFit | ZoomsNothing) -> Users | None:
    if launch is None:
        return None
    from .genau_here import kino_and_genau  # noqa: PLC0415

    return kino_and_genau(launch, notice=notice, zoom=zoom)


def _run(args, playlist: list[PlaylistItem], *, channels: Sequence[str] = EVERY_CHANNEL,
         silent: bool = False, claim_identity=set_app_user_model_id,
         when_the_app_ends: AppEnds = _once_it_ends,
         library: Callable[[], Path | None] = the_computers_library) -> int:
    placement = WindowPlacement.from_args(args)
    files = Channels(**channels_from_args(args, channels))
    genau = genau_from_args(args)
    window = _open_window(placement, claim_identity, hidden=args.hidden)
    the_app_ended = _the_end_of(args.ends_with, when_the_app_ends)
    playlist = playlist or _a_list_once_one_is_written(
        files, lambda: not the_app_ended.is_set(), None if genau is None else genau.flicks)
    if playlist is None:
        pygame.quit()
        return 0
    logger.info("Funestra playing %d item(s)", len(playlist))
    zoom = zoom_leaving_vr_alone(library(), args.vr_folder)
    funestra = Funestra.on_window(window, FunestraSetup(
        channels=files, playlist=playlist,
        audible=not (silent or args.no_audio), tiles=placement.tiles,
        window_verbs=WindowVerbs(pygame),
        users=_kino_and_genau(genau, files.notice, zoom),
        zoom=zoom,
    ))
    window_input = Input(
        funestra,
        keys=partial(tell_the_app_a_key, files.dashboard_cmd) if args.keys else None,
        focused=partial(tell_the_app_it_came_forward, files.dashboard_cmd) if args.keys else None)
    ends_with_its_app = _EndsWithItsApp(the_app_ended, funestra)

    def deal(events, viewport: tuple[int, int]) -> None:
        ends_with_its_app.look()
        window_input.deal(events, viewport)

    run_the_window(pygame, funestra, deal)
    return 0
