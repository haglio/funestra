from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Protocol, runtime_checkable

from app_support.file_channel import consume_command_file
from app_support.osr2_slot import Osr2Sender

from .cloud_playback import LookAhead, the_library
from .control_registry import look_up
from .drive_gate import DriveGate
from .flick_overlay import NOTHING_UP, FlickFrame, FlickOverlay
from .frame_record import NO_COUNTS, FrameRecord
from .funestra_controls import VERBS, FunestraControls
from .funestra_setup import FunestraSetup
from .funestra_status import status_fields, volume_fields
from .funestra_verbs import LOCK_PRESSED
from .funscript_jumps import FunscriptJumps
from .his_command import answered_as_told
from .hud_controls import longer_than_a_step
from .hud_corners import HudCorners
from .hud_minimize import NameFlash
from .hud_overlay import (
    ConsoleHud,
    DrawnOn,
    DriveFeed,
    HudOverlay,
    PlayingFacts,
    PublishedHud,
    WindowsOwnHud,
)
from .hud_placement import HudEdge
from .hud_row import RowHud, RowPress, ScrubberRowDraw
from .items_row import ItemsRow, frame_row
from .loop_frames import IN_FRAME_OVERLAY_ID, OUT_FRAME_OVERLAY_ID, LoopFrames
from .main_hud import ModeHud
from .messages import MessageWriter
from .mpv_engine import MpvEngine
from .off_the_loop import BehindTheLoop
from .osr2_visualizer import DrivePublisher
from .outside_buttons import OutsideButtons
from .overlay_hand_over import Handed
from .paused_flag import PausedFlag
from .playback import Playback
from .playback_setup import Lap
from .playlist import PlaylistItem
from .playlist_follower import PlaylistFollower
from .pointer import OMNIPAUSE_TOGGLE, PRESSED_AGAIN, Pointer
from .radio import Radio, RadioFile, radio_file_for
from .runs_here import RunsHere, User
from .satellite_hud import HudModel
from .scrub_hold import ScrubHold
from .scrubber import Heatmap
from .session_quit import quit_gesture
from .status import ON_SCREEN, SHOWN_BY, StatusWriter
from .still_video import MovesAgain, StillVideo, StoodStill
from .tcode import UdpTCodeSink
from .tcode_driver import FunscriptTCodeDriver
from .told_through import NOTHING_NEW, FilesItIsToldThrough
from .volume import VolumeHud
from .volume_control import told_to_the_host
from .whose_turn import WhoseTurn

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Channels:
    playlist: Path | None = None
    command: Path | None = None
    paused: Path | None = None
    status: Path | None = None
    notice: Path | None = None
    play_points: Path | None = None
    hud: Path | None = None
    console: Path | None = None
    dashboard_cmd: Path | None = None
    drive: Path | None = None
    tcode_host: str | None = None
    tcode_port: int | None = None
    osr2_sender: str | None = None
    osr2_port: int | None = None
    osr2_readout: Path | None = None


@runtime_checkable
class HudSurface(Protocol):
    width: int | None

    def overlay(self, ident: int, x: int, y: int, bgra) -> Handed | None: ...

    def remove_overlay(self, ident: int) -> None: ...


@runtime_checkable
class UsersFrames(Protocol):
    def show(self, frame: FlickFrame, viewport: tuple[int, int], *, fills_height: bool = False) -> None: ...

    def hide(self) -> None: ...


class _ReadiesNothingAhead:
    def __init__(self, surface: UsersFrames) -> None:
        self._surface = surface
        self.hide = surface.hide

    def show(self, frame: FlickFrame, viewport: tuple[int, int], *, fills_height: bool = False) -> None:
        self._surface.show(frame, viewport)

    def get_ready(self, soonest_first: Sequence[FlickFrame], viewport: tuple[int, int], *,
                  fills_height: bool = False) -> None:
        pass

    def has_ready(self, _coming: FlickFrame) -> bool:
        return True


def _readying(surface: UsersFrames | None) -> UsersFrames | None:
    return surface if surface is None or hasattr(surface, "has_ready") else _ReadiesNothingAhead(surface)


Users = Mapping[str, Callable[[Playback], User]]


def osr2_line(channels: Channels) -> FunscriptTCodeDriver | None:
    if channels.osr2_sender:
        return FunscriptTCodeDriver(Osr2Sender(channels.osr2_sender, port=channels.osr2_port))
    if not channels.tcode_host or not channels.tcode_port:
        return None
    return FunscriptTCodeDriver(UdpTCodeSink(channels.tcode_host, channels.tcode_port))


def _told_nothing() -> list[str]:
    return []


class Funestra:
    IN_FRAME_OVERLAY_ID = IN_FRAME_OVERLAY_ID
    OUT_FRAME_OVERLAY_ID = OUT_FRAME_OVERLAY_ID

    def __init__(self, engine, setup: FunestraSetup) -> None:
        channels = setup.channels
        self._engine = engine
        self._setup = setup
        self._channels = channels
        self._hud_surface = setup.hud_surface
        self._off_the_loop = setup.off_the_loop
        self._stop = threading.Event()
        paused_flag = (None if channels.paused is None
                       else PausedFlag(channels.paused, now_ns=setup.file_clock_ns))
        self._paused_told = None if paused_flag is None else paused_flag.read()
        self._frame_record = FrameRecord(
            setup.frame_ms, clock=setup.frame_clock,
            mpv_counts=getattr(engine, "frame_counts", lambda: NO_COUNTS))
        self._playback = Playback(
            [item.path for item in setup.playlist], engine=engine,
            setup=setup.playback_setup(
                start_paused=bool(self._paused_told),
                lap=self._frame_record.lap))
        self._follower = (None if channels.playlist is None
                          else PlaylistFollower(channels.playlist, take=self.take_the_list))
        self._told = self._off_the_loop.follow(FilesItIsToldThrough(
            commands=(_told_nothing if channels.command is None
                      else partial(consume_command_file, channels.command,
                                   logger=logger, uppercase=False)),
            paused=paused_flag, playlist=self._follower,
            paused_at_the_start=self._paused_told).read,
            rung_by=[path for path in (channels.command, channels.paused, channels.playlist)
                     if path is not None])
        self._drive_gate = DriveGate(self.playback)
        self._row = ItemsRow(self.playback, engine)
        self._scrub = ScrubHold(self.playback)
        self._volume = setup.volume_on(engine)
        self._radio = setup.radio if setup.radio is not None else self._radio_beside(channels)
        self._hud = self._hud_for(channels, setup.hud_surface or engine, setup.hud)
        self._name_flash = NameFlash(setup.clock)
        self._flash = ""
        self._users_frames = _readying(setup.users_frames) or FlickOverlay(
            engine, side_by_side=self._off_the_loop.side_by_side)
        self._fills_height = False
        self._corners = None if self._hud is None or setup.hud_surface is not None else HudCorners(
            self._hud, engine, post=self._where_the_hud_asks(channels))
        self._pointer = Pointer(hud=self._hud, corners=self._corners,
                                item=self._press_on_the_item(channels),
                                item_again=partial(self._off_the_loop.ask,
                                                   channels.dashboard_cmd, PRESSED_AGAIN),
                                zoom=self._zoom_at, pan=self._pan_by)
        self._runs_here = RunsHere(
            {name: make(self.playback) for name, make in (setup.users or {}).items()})
        self._whose_turn = WhoseTurn(self.playback, self._runs_here, self._users_frames.has_ready)
        self._have_flicks_measured_ahead(setup.playlist)
        self._controls = FunestraControls(
            self.playback, stop_event=self._stop,
            reload_playlist=None if self._follower is None else self._follower.read_now,
            volume=self._volume, show=self._whose_turn.show, fill_height=self._fill_height,
            scrub=self._scrub, follow_the_list=self._whose_turn.follow_the_list,
            funscript_jumps=FunscriptJumps(self.playback, MessageWriter(channels.notice)))
        self._item_said: tuple | None = None
        self._status = (
            StatusWriter(channels.status, lambda _playback: self.status_fields(),
                         now_source=setup.clock, publish=self._off_the_loop.publish)
            if channels.status else None
        )
        self._loop_frames = LoopFrames(engine, behind=self._off_the_loop.do)
        self._short_of_memory = False
        self._still = StillVideo()

    @property
    def playback(self) -> Playback:
        return self._playback

    def _fill_height(self, on: bool) -> None:
        self._fills_height = on

    def _write_the_status(self) -> None:
        if self._status is None or (self.playback.has_nothing_to_play and not self._runs_here.showing):
            return
        item = self._what_the_status_says_at_once()
        if self._status.write(self.playback, at_once=item != self._item_said):
            self._item_said = item

    def _what_the_status_says_at_once(self) -> tuple:
        playback = self.playback
        return (playback.loads, playback.current_video, playback.portrait,
                playback.has_funscript, playback.funscript_driving, playback.is_locked,
                self._runs_here.showing, self._whose_turn.on_screen)

    def status_fields(self) -> dict[str, str]:
        return {
            **({} if self.playback.has_nothing_to_play else
               status_fields(self.playback, self._drive_gate.handoff_touch(),
                             read_at=self._setup.clock())),
            SHOWN_BY: self._runs_here.showing,
            ON_SCREEN: str(self._whose_turn.on_screen or ""),
            **volume_fields(self._volume.hud),
            **({} if self._setup.window is None else {"window": str(self._setup.window)}),
            **self._runs_here.status_fields()}

    @property
    def runs_here(self) -> RunsHere:
        return self._runs_here

    @property
    def hud(self) -> HudOverlay | None:
        return self._hud

    @property
    def volume(self) -> VolumeHud:
        return self._volume.hud

    @property
    def strip(self) -> Heatmap:
        return self._row.strip

    @property
    def _front(self) -> User:
        return self._runs_here.front

    def _top_block(self) -> ModeHud:
        return self._front.top_block()

    def _hud_for(self, channels: Channels, drawn_on,
                 hud: Callable[[], HudModel | None] | None) -> HudOverlay | None:
        if channels.dashboard_cmd is None:
            if hud is None:
                return None
            return HudOverlay(
                source=WindowsOwnHud(hud, self.apply),
                drawn_on=DrawnOn(drawn_on, minus_on_the_hud=self._hud_surface is None),
                row=self._row_press(), lap=self._frame_record.lap, behind=self._off_the_loop.do,
            )
        if channels.console is not None:
            return HudOverlay(
                source=ConsoleHud(channels.console, channels.dashboard_cmd, self._top_block,
                                  self._off_the_loop.ask, follow=self._off_the_loop.follow),
                drawn_on=DrawnOn(
                    drawn_on, minus_on_the_hud=self._hud_surface is None,
                    width=None if self._hud_surface is None else self._hud_surface.width),
                drive=self._drive_feed(channels),
                row=self._row_press(), host_controls=self._setup.host_controls,
                clock=self._setup.clock, step_here=self.apply, lap=self._frame_record.lap, behind=self._off_the_loop.do,
            )
        if channels.hud is not None:
            return HudOverlay(
                source=PublishedHud(channels.hud, channels.dashboard_cmd,
                                    self._off_the_loop.ask, follow=self._off_the_loop.follow),
                drawn_on=DrawnOn(drawn_on, over_the_video=self._hud_surface is None,
                                 minus_on_the_hud=self._hud_surface is None),
                drive=self._drive_feed(channels),
                row=self._row_press(), clock=self._setup.clock, step_here=self.apply,
                lap=self._frame_record.lap, behind=self._off_the_loop.do,
            )
        return None

    def _drive_feed(self, channels: Channels) -> DriveFeed:
        return DriveFeed(channels.drive, self._drive_gate, self._visualizer_for(channels),
                         self._off_the_loop.follow)

    def _visualizer_for(self, channels: Channels) -> DrivePublisher | None:
        return (None if channels.osr2_readout is None
                else DrivePublisher(channels.osr2_readout, publish=self._off_the_loop.publish))

    def _row_press(self) -> RowPress:
        moved = self._setup.on_volume_moved
        return RowPress(seek=self._seek_along_the_track, hold=self._hold_for_a_scrub,
                        seek_loop=self._seek_round_the_dial,
                        set_volume=told_to_the_host(self._volume.set_level, self._volume, moved),
                        toggle_mute=told_to_the_host(
                            self._volume.toggle_mute, self._volume, moved))

    def _seek_along_the_track(self, ms: float) -> None:
        frame = self._front.own_frame()
        if frame is not None:
            frame.seek_time(ms)
            return
        self._scrub.seek(partial(self._row.seek_along_the_track, ms))

    def _hold_for_a_scrub(self, held: bool) -> None:
        if held:
            self._scrub.hold()
        else:
            self._scrub.let_go()

    def _seek_round_the_dial(self, turn: float) -> None:
        frame = self._front.own_frame()
        if frame is not None:
            frame.seek_loop(turn)

    @classmethod
    def on_window(cls, wid: int, setup: FunestraSetup) -> Funestra:
        library = the_library()
        return cls(
            MpvEngine(wid, muted=setup.muted, loop_file=False, prefetch=True, audio=setup.audible,
                      zoom=setup.zoom,
                      playable=library.playable),
            setup._replace(tcode=osr2_line(setup.channels), off_the_loop=BehindTheLoop(),
                           window=int(wid), look_ahead=LookAhead(library)))

    def _where_the_hud_asks(self, channels: Channels) -> Callable[[str], None]:
        if channels.dashboard_cmd is not None:
            return partial(self._off_the_loop.ask, channels.dashboard_cmd)
        return self.apply

    def _press_on_the_item(self, channels: Channels) -> Callable[[], None]:
        if channels.dashboard_cmd is not None:
            return partial(self._off_the_loop.ask, channels.dashboard_cmd, OMNIPAUSE_TOGGLE)
        return self._ask_what_runs_here_to_pause

    def _ask_what_runs_here_to_pause(self) -> None:
        self._runs_here.ask_to_pause()

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    @property
    def showing(self) -> str:
        return self._runs_here.showing

    @property
    def hud_edge(self) -> HudEdge:
        return HudEdge.LOWER if self._hud is None else self._hud.edge

    @property
    def hud_minimized(self) -> bool:
        return self._hud is not None and self._hud.minimized

    @property
    def outside_buttons(self) -> OutsideButtons | None:
        anchor = None if self._hud_surface is None else self._hud.hud_anchor
        return None if anchor is None else OutsideButtons(anchor.funestra, minimized=anchor.minimized,
                                                         flash=self._flash)

    def set_muted(self, muted: bool) -> None:
        self._volume.set_muted(muted)

    def set_volume(self, volume: VolumeHud) -> None:
        self._volume.set(volume.volume, volume.muted)

    def close_requested(self) -> None:
        if quit_gesture(self._channels.dashboard_cmd):
            self._stop.set()

    def press(self, x: int, y: int, *, viewport: tuple[int, int]) -> None:
        self._pointer.press(x, y)

    def press_again(self, x: int, y: int, *, viewport: tuple[int, int]) -> None:
        self._pointer.press_again(x, y)

    def release(self) -> None:
        self._pointer.release()

    def motion(self, x: int, y: int, *, held: bool, viewport: tuple[int, int]) -> None:
        self._pointer.motion(x, y, held=held)

    def wheel(self, x: int, y: int, steps: int, *, viewport: tuple[int, int]) -> None:
        self._pointer.wheel(x, y, steps)

    def right_press(self, x: int, y: int, *, viewport: tuple[int, int]) -> None:
        self._pointer.right_press(x, y)

    def _zoom_at(self, x: int, y: int, steps: int) -> None:
        self._what_zooms().zoom_at(x, y, steps=steps)

    def _pan_by(self, dx: int, dy: int) -> None:
        self._what_zooms().pan_by(dx, dy)

    def _what_zooms(self):
        return self._engine if self._front.own_frame() is None else self._users_frames

    def wheel_press(self, x: int, y: int, *, viewport: tuple[int, int]) -> None:
        self._pointer.wheel_press(x, y)

    def wheel_release(self) -> None:
        self._pointer.wheel_release()

    def leave(self) -> None:
        self._pointer.leave()

    def tick(self, *, viewport: tuple[int, int],
             take_input: Callable[[], None] = lambda: None) -> None:
        record = self._frame_record
        record.begin()
        take_input()
        record.lap("the pointer and keys")
        self._off_the_loop.deliver()
        record.lap("what came back from behind the loop")
        self._scrub.next_pass()
        record.lap("the scrubber's owed seek")
        self._hear_what_it_is_told(record.lap)
        self._whose_turn.tick()
        self._runs_here.tick()
        record.lap("what runs here")
        self.playback.advance()
        self._say_if_the_video_stands_still()
        self._write_the_status()
        record.lap("the status file")
        if self._setup.tiles:
            self._engine.tile_to_fill(*viewport)
        self._engine.fill_height(*viewport, on=self._fills_height)
        self._engine.push_still()
        record.lap("the still's pan")
        self._tune_the_radio()
        record.lap("the Radio")
        self._paint_if_there_is_memory(viewport)
        record.lap("the HUD and what is drawn over the item")
        record.end()

    def _hear_what_it_is_told(self, lap: Lap) -> None:
        heard = self._told() or [NOTHING_NEW]
        lap("the files it is told through")
        for told in heard:
            if told.paused is not None:
                self._paused_told = told.paused
            self._hold_to_the_paused_flag()
            lap("told by the paused flag")
            if told.playlist is not None:
                self._follower.take_heard(told.playlist)
            lap("told by the playlist file")
            for command in told.commands:
                self.apply(command)
            lap("doing what the command file said")

    def _say_if_the_video_stands_still(self) -> None:
        playback = self.playback
        heard = self._still.note(position_ms=playback.position_ms, now=self._setup.clock(),
                                 should_play=self._the_video_should_play)
        if isinstance(heard, StoodStill):
            logger.warning("The video has stood still at %.0f ms for %.0f s while it should "
                           "play: %s", playback.position_ms, heard.seconds, self._what_holds_it())
        elif isinstance(heard, MovesAgain):
            logger.info("The video moves again after standing still for %.0f s", heard.seconds)

    def _the_video_should_play(self) -> bool:
        playback = self.playback
        return (not self._paused_told and not playback.has_nothing_to_play
                and playback.duration_ms > 0 and not self._engine.showing_image
                and self._front.own_frame() is None)

    def _what_holds_it(self) -> str:
        if self._scrub.held:
            return "the scrubber is held, which keeps it paused"
        return f"mpv says {self._engine.what_mpv_says}"

    def _hold_to_the_paused_flag(self) -> None:
        if self._paused_told is not None:
            self._scrub.told_to_pause(self._paused_told)

    def close(self) -> None:
        self._runs_here.close()
        if self._radio is not None:
            self._radio.close()
        self.playback.close()
        self._off_the_loop.close()

    def _radio_beside(self, channels: Channels) -> Radio | None:
        if not self._setup.audible or channels.playlist is None:
            return None
        return Radio(self._engine.radio_station,
                     dealt_in=RadioFile(radio_file_for(channels.playlist)),
                     behind=self._off_the_loop.do)

    def _tune_the_radio(self) -> None:
        if self._radio is None:
            return
        volume = self._volume.hud
        self._radio.tick(silent=self.playback.silent,
                         level=None if volume.muted else volume.volume,
                         paused=self.playback.is_paused)

    def apply(self, command: str) -> None:
        with answered_as_told(command) as told:
            self._do_as_told(told)

    def _do_as_told(self, command: str) -> None:
        if command.split(maxsplit=1)[:1] == [LOCK_PRESSED]:
            if self._hud is not None:
                self._hud.lock_pressed()
            return
        self.playback.follow_a_roll()
        if self._runs_here.apply(command) or self._setup.window_verbs(command):
            return
        if not look_up(command, VERBS, self._controls):
            logger.warning("Unhandled command: %s", command.strip())

    def take_the_list(self, items: list[PlaylistItem]) -> None:
        self.playback.follow_a_roll()
        self.playback.take_the_list(items)
        self._have_flicks_measured_ahead(items)

    def _have_flicks_measured_ahead(self, items: Sequence[PlaylistItem]) -> None:
        being_decoded = (self.playback.genaus_item, self.playback.genaus_next)
        for item in items:
            if item.in_genau and item.path not in being_decoded:
                self._off_the_loop.do(partial(self._setup.zoom.measure_later, item.path))

    def _paint_if_there_is_memory(self, viewport: tuple[int, int]) -> None:
        try:
            self._paint(viewport)
            self._hand_over_the_overlays()
        except MemoryError:
            if not self._short_of_memory:
                logger.warning("Out of memory drawing over the item; drawing it again on "
                               "the next frame")
            self._short_of_memory = True
        else:
            self._short_of_memory = False

    def _hand_over_the_overlays(self) -> None:
        hand_over = getattr(self._engine, "hand_over_the_overlays", None)
        if hand_over is not None:
            hand_over()
        self._frame_record.lap("handing mpv the images that waited")

    def _paint(self, viewport: tuple[int, int]) -> None:
        lap = self._frame_record.lap
        frame = self._front.own_frame() or (
            NOTHING_UP if self.playback.has_nothing_to_play else None)
        self._users_frames.get_ready(
            [flick for flick in (frame, self._whose_turn.coming_flick) if flick is not None],
            viewport, fills_height=self._fills_height)
        lap("having Genau's frames scaled")
        if frame is None:
            self._users_frames.hide()
            lap("Genau's frame over the item")
            self._paint_hud(viewport, self.scrubber_row(), self.strip.colors, self.playback.speed)
            if self._hud_surface is None:
                self._loop_frames.paint(
                    self.playback, self.strip,
                    None if self._hud is None else self._hud.row_track, viewport[0])
        else:
            self._users_frames.show(frame, viewport, fills_height=self._fills_height)
            lap("Genau's frame over the item")
            self._paint_hud(viewport, frame_row(frame, self._volume.hud), None, 1.0)
            self._loop_frames.take_down()
        lap("the loop's first and last frames over the row")
        if self._corners is not None:
            self._corners.paint(viewport=viewport)
        lap("the plus beside the HUD")

    def scrubber_row(self) -> RowHud:
        return self._row.row(self._volume.hud, self._track_width())

    def _track_width(self) -> int:
        row = None if self._hud is None else self._hud.row
        return 0 if row is None else row.track[1] - row.track[0]

    def _paint_hud(self, viewport: tuple[int, int], row: RowHud | None, colors,
                   playback_speed: float) -> None:
        if self._hud is None:
            return
        scrubber_row = None if row is None else ScrubberRowDraw(row, colors)
        video = self._front.top_block().video or self.playback.name_on_screen
        self._flash = self._name_flash.showing(video)
        self._frame_record.lap("laying out the scrubber row")
        self._hud.tick(video=video, playback_speed=playback_speed, viewport=viewport,
                       scrubber_row=scrubber_row, flash=self._flash, loop=self.playback.loop,
                       playing=PlayingFacts(
                           has_funscript=self.playback.has_funscript,
                           longer_than_a_step=longer_than_a_step(self.playback.duration_ms),
                           image=self.playback.showing_image))

