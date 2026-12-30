from __future__ import annotations

from functools import partial
from pathlib import Path

from app_support.osr2_slot import Osr2Sender

from ..flick_list import FlickList, GenauOnAList
from ..funestra import Users
from ..genau import ROBOT_HAND, STANDARD_SEAMS, Genau, GenauOutputs, seams_that_zoom
from ..genau_engine import EngineSeams, GenauChannels
from ..genau_notifier import TellsNobody
from ..genau_settings import GenauSettings
from ..messages import MessageWriter
from ..modes import MainMode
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


def the_robot_hands_sink(launch: GenauLaunch) -> Osr2Sender | SendsNowhere:
    if not launch.robot_hand_port:
        return SendsNowhere()
    return Osr2Sender(ROBOT_HAND, port=launch.robot_hand_port)


def _genau(launch: GenauLaunch, messages: MessageWriter, seams: EngineSeams,
           flicks: FlickList, start_flick: Path | None) -> Genau:
    return Genau(flicks, settings=GenauSettings(),
                 channels=GenauChannels(command=launch.command, paused=launch.paused,
                                        status=launch.status, drive=launch.drive),
                 outputs=GenauOutputs(notifier=TellsNobody(), tcode_sink=the_robot_hands_sink(launch),
                                      messages=messages),
                 start_flick=start_flick, seams=seams)
