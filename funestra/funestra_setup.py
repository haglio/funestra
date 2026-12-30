from __future__ import annotations

import time
from collections.abc import Callable
from typing import TYPE_CHECKING, NamedTuple

from .cloud_playback import LOOKS_AHEAD_FOR_NOTHING, LooksAhead
from .frame_record import DESKTOP_FRAME_MS
from .off_the_loop import AtOnce, OffTheLoop
from .play_points import PlayPoints
from .playback_setup import Lap, PlaybackSetup
from .playlist import loop_of
from .rides_along import funscripts_of, genaus_of, points_of_interest_of
from .volume_control import AppVolume, VolumeControl
from .zoom_to_fit import ZOOMS_NOTHING, ZoomsNothing, ZoomToFit

if TYPE_CHECKING:
    from .funestra import Channels, HudSurface, Users, UsersFrames
    from .host_controls import HostControls
    from .playlist import PlaylistItem
    from .radio import Tuner
    from .satellite_hud import HudModel
    from .volume import VolumeHud


def nothing_of_its_own(_command: str) -> bool:
    return False


class FunestraSetup(NamedTuple):
    channels: Channels
    playlist: list[PlaylistItem]
    tcode: object = None
    audible: bool = True
    tiles: bool = False
    locked: bool = False
    sound_is_the_rooms: bool = False
    users: Users | None = None
    hud: Callable[[], HudModel | None] | None = None
    muted: bool = True
    hud_surface: HudSurface | None = None
    users_frames: UsersFrames | None = None
    window_verbs: Callable[[str], bool] = nothing_of_its_own
    host_controls: HostControls | None = None
    radio: Tuner | None = None
    on_volume_moved: Callable[[VolumeHud], None] | None = None
    clock: Callable[[], float] = time.monotonic
    frame_ms: float = DESKTOP_FRAME_MS
    frame_clock: Callable[[], float] = time.perf_counter
    file_clock_ns: Callable[[], int] = time.time_ns
    off_the_loop: OffTheLoop = AtOnce()
    window: int | None = None
    zoom: ZoomToFit | ZoomsNothing = ZOOMS_NOTHING
    look_ahead: LooksAhead = LOOKS_AHEAD_FOR_NOTHING

    def playback_setup(self, start_paused: bool, lap: Lap) -> PlaybackSetup:
        return PlaybackSetup(
            start_paused=start_paused, locked=self.locked,
            play_points=PlayPoints(self.channels.play_points, behind=self.off_the_loop.do),
            funscripts=funscripts_of(self.playlist),
            points_of_interest=points_of_interest_of(self.playlist),
            in_genau=genaus_of(self.playlist), loop=loop_of(self.playlist), tcode=self.tcode,
            behind=self.off_the_loop.do, lap=lap, look_ahead=self.look_ahead)

    def volume_on(self, engine) -> AppVolume | VolumeControl:
        if self.sound_is_the_rooms:
            return AppVolume(engine, dashboard_cmd_file=self.channels.dashboard_cmd,
                             live=self.audible, ask=self.off_the_loop.ask)
        return VolumeControl(engine, live=self.audible, muted=self.muted)
