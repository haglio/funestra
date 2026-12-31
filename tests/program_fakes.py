from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np
from app_support.black_margins import ShownPart
from app_support.file_channel import append_command

from funestra.flick_overlay import FIRST_TILE_OVERLAY_ID
from funestra.funestra import Channels, Funestra
from funestra.funestra_setup import FunestraSetup
from funestra.genau_engine import EngineSeams
from funestra.hud_kinds import HudFacts, HudKind
from funestra.modes import MainMode
from funestra.off_the_loop import AtOnce, OffTheLoop
from funestra.playlist import PlaylistItem, read_playlist, write_playlist
from funestra.program.genau_here import kino_and_genau
from funestra.program.genau_launch import GenauLaunch
from funestra.satellite_hud import HudModel, hud_text
from funestra.testing import FakeEngine, HeldDecodes
from funestra.zoom_to_fit import ZOOMS_NOTHING

VIEWPORT = (320, 240)


class Standalone:
    def __init__(self, tmp_path: Path, *, hud: bool = False, playing: int = 3, zoom=ZOOMS_NOTHING,
                 playlist: Sequence[PlaylistItem] | None = None, cannot_decode: Sequence[Path] = (),
                 clock: Callable[[], float] = lambda: 100.0,
                 off_the_loop: OffTheLoop | None = None) -> None:
        self._cannot_decode = cannot_decode
        self.decodes = HeldDecodes()
        self.decoded: list[tuple[Path, ShownPart | None]] = []
        self.command = tmp_path / "cmd.txt"
        self.playlist = tmp_path / "playlist.tsv"
        self.status = tmp_path / "status.txt"
        self.flicks = tmp_path / "genau_flicks.tsv"
        self.slides = [tmp_path / f"slide {index}.mp4" for index in range(3)]
        write_playlist(self.playlist, [PlaylistItem(slide) for slide in self.slides[:playing]]
                       if playlist is None else playlist)
        self.engine = FakeEngine()
        self.genaus_command = tmp_path / "genau_cmd.txt"
        launch = GenauLaunch(
            command=self.genaus_command, paused=tmp_path / "genau_paused.txt",
            status=tmp_path / "genau_status.txt", drive=tmp_path / "genau_drive.txt",
            flicks=self.flicks)
        self.funestra = Funestra(self.engine, FunestraSetup(
            channels=Channels(command=self.command, playlist=self.playlist, status=self.status,
                              **self._huds(tmp_path) if hud else {}),
            playlist=read_playlist(self.playlist), clock=clock,
            off_the_loop=off_the_loop or AtOnce(), zoom=zoom,
            users=kino_and_genau(launch, notice=None, zoom=zoom, seams=EngineSeams(
                decode=self._decode,
                frame_rate=lambda _flick: 30.0, clock=clock,
                start_thread=self.decodes,
                off_the_loop=AtOnce))))

    def _decode(self, path: Path, shown_part: ShownPart | None = None) -> list[np.ndarray]:
        self.decoded.append((path, shown_part))
        if path in self._cannot_decode:
            raise RuntimeError(f"made up: {path.name} cannot be decoded")
        return [np.zeros((8, 16, 3), dtype=np.uint8)] * 4

    @staticmethod
    def _huds(tmp_path: Path) -> dict[str, Path]:
        hud = tmp_path / "hud.json"
        hud.write_text(hud_text(HudModel(funestra="portrait", kind=HudKind.SLIDESHOW,
                                         facts=HudFacts(funestra="portrait",
                                                        main_mode=MainMode.GENAU))),
                       encoding="utf-8")
        return {"hud": hud, "dashboard_cmd": tmp_path / "asks.txt"}

    def send(self, *lines: str) -> None:
        for line in lines:
            append_command(self.command, line)
        self.funestra.tick(viewport=VIEWPORT)
        self.funestra.tick(viewport=VIEWPORT)

    def tell_genau(self, *lines: str) -> None:
        for line in lines:
            append_command(self.genaus_command, line)

    def write_flicks(self, *names: str) -> None:
        write_playlist(self.flicks, [PlaylistItem(self.listed_flick(name)) for name in names])

    @staticmethod
    def listed_flick(name: str) -> Path:
        return Path(f"C:/example/flicks/{name}.mp4")

    @property
    def genaus_frame_is_up(self) -> bool:
        return FIRST_TILE_OVERLAY_ID in self.engine.overlays
