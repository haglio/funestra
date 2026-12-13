from __future__ import annotations

from functools import partial
from pathlib import Path

from ..flick_list import FlickList, GenauOnAList
from ..funestra import Users
from ..genau import STANDARD_SEAMS, Genau, GenauOutputs, seams_that_zoom
from ..genau_engine import EngineSeams, GenauChannels
from ..genau_notifier import TellsNobody
from ..genau_settings import GenauSettings
from ..messages import MessageWriter
from ..modes import MainMode
from ..osr2_beat import beat_ports
from ..runs_here import AddsNothing
from ..tcode import SendsNowhere
from ..zoom_to_fit import ZOOMS_NOTHING, ZoomsNothing, ZoomToFit
from .genau_launch import GenauLaunch


def kino_and_genau(launch: GenauLaunch, *, notice: Path | None,
                   seams: EngineSeams = STANDARD_SEAMS,
                   zoom: ZoomToFit | ZoomsNothing = ZOOMS_NOTHING) -> Users:
    start = partial(_genau, launch, MessageWriter(notice), seams_that_zoom(zoom, seams))
    return {MainMode.KINO: lambda _playback: AddsNothing(),
            MainMode.GENAU: lambda _playback: GenauOnAList(FlickList(launch.flicks), start)}


def ports_of_the_beat(launch: GenauLaunch) -> dict[str, int]:
    return beat_ports() | ({"genau": launch.beat_port} if launch.beat_port else {})


def _genau(launch: GenauLaunch, messages: MessageWriter, seams: EngineSeams,
           flicks: FlickList) -> Genau:
    return Genau(flicks, settings=GenauSettings(),
                 channels=GenauChannels(command=launch.command, paused=launch.paused,
                                        status=launch.status, drive=launch.drive,
                                        beat=ports_of_the_beat(launch)),
                 outputs=GenauOutputs(notifier=TellsNobody(), tcode_sink=SendsNowhere(),
                                      messages=messages),
                 seams=seams)
