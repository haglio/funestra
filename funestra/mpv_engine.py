from __future__ import annotations

import contextlib
import ctypes
import ctypes.wintypes
import functools
import importlib
import logging
import math
import os
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

import numpy as np
from app_support.black_margins import ShownPart

from .audio_outputs import Output, pick_output
from .fill_height import cut_to_fill_height
from .frame_record import MpvCounts
from .ken_burns import Fit, KenBurns, Moves, View
from .libmpv_loader import add_libmpv_to_path, libmpv_dirs
from .lost_gpu import LostGpu, says_the_gpu_is_gone
from .mpv_gate import CallGate, mpv_call
from .output_colors import OutputColors
from .overlay_hand_over import Answered, Handed, OverlayHandOver
from .tiles_across import tiles_across
from .wheel_zoom import KeptZoom
from .zoom_to_fit import ZOOMS_NOTHING, ZoomsNothing, ZoomToFit

logger = logging.getLogger(__name__)

# mpv's Lua scripts are off: one erroring on the way out takes a host process down.
_MPV_SCRIPTS_OFF = {
    "osc": "no",
    "load_scripts": "no",
    "load_stats_overlay": "no",
    "load_osd_console": "no",
    "load_auto_profiles": "no",
    "load_select": "no",
    "load_positioning": "no",
    "load_commands": "no",
    "ytdl": "no",
}

# mpv fails without raising: a file it cannot open leaves a black window over a healthy process.
# Its own messages are logged, warnings and worse only; at info mpv narrates every file it opens.
_MPV_LEVELS = {"fatal": logging.CRITICAL, "error": logging.ERROR, "warn": logging.WARNING}


_RIDDEN_OUT_BY_MPV = frozenset({
    "Audio device underrun detected.",
    "Audio/Video desynchronisation detected! Possible reasons include too slow",
    "hardware, temporary CPU spikes, broken drivers, and broken files. Audio",
    "position will not match to the video (see A-V status field).",
    "Consider trying `--profile=fast` and/or `--hwdec=auto` as they may help.",
    "Failed to begin frame: 0x8000000a",
    "hardware accelerator failed to decode picture",
    "Error while decoding frame (hardware decoding)!",
    "UDTA parsing failed retrying raw",
    "png: chunk too big",
    "reference picture missing during reorder",
    "mmco: unref short failure",
})

_RIDDEN_OUT_BY_MPV_WHATEVER_NUMBER_IT_GIVES = ("Under-run: Device delay: ", "Missing reference picture, default is ")


def _ridden_out(said: str) -> bool:
    return says_the_gpu_is_gone(said) or any(
        line in _RIDDEN_OUT_BY_MPV or line.startswith(_RIDDEN_OUT_BY_MPV_WHATEVER_NUMBER_IT_GIVES)
        for line in (said, said.partition(": ")[2]))


def _log_mpv(level: str, prefix: str, text: str, *, news: bool = False) -> None:
    said = text.strip()
    if not said:
        return
    at = logging.INFO if news or _ridden_out(said) else _MPV_LEVELS.get(level, logging.WARNING)
    logger.log(at, "mpv %s: %s", prefix, said)


def _file_mpv_could_not_open(said: str) -> str | None:
    if said.startswith("Cannot open file '"):
        return said[len("Cannot open file '"):].rpartition("'")[0]
    if said.startswith("Failed to open ") and said.endswith("."):
        return said[len("Failed to open "):-1]
    return None


_TRIES_AT_THE_ENGINE = 5


def _import_mpv():
    return _import_the_engine(importlib.import_module)


def _import_the_engine(load, tries: int = _TRIES_AT_THE_ENGINE):
    # vosk rewrites PATH from a read taken before ours, which drops libmpv's folder; ask again.
    last = None
    for attempt in range(1, tries + 1):
        add_libmpv_to_path()
        try:
            return load("mpv")
        except OSError as refused:
            last = refused
            if attempt == tries:
                break
    raise OSError(f"The engine (libmpv) could not be loaded. {_where_it_looked()}") from last


def _where_it_looked() -> str:
    answers = []
    for folder in libmpv_dirs():
        try:
            answers.append(f"{folder} ({'holds libmpv-2.dll' if (folder / 'libmpv-2.dll').is_file() else 'no libmpv-2.dll in it'})")
        except OSError as refused:
            answers.append(f"{folder} (could not be looked in: {refused})")
    front = os.environ.get("PATH", "").split(os.pathsep)[:3]
    return f"Looked in: {', '.join(answers)}. PATH starts: {front}"


# python-mpv opens two clients of mpv and reads the events of only the second.
def open_with_every_event_read(mpv, options: dict):
    player = mpv.MPV(**options)
    for event in mpv.MpvEventID.ANY:
        if event != mpv.MpvEventID.SHUTDOWN:
            mpv.backend.mpv_request_event(player.handle, event, 0)
    return player


def _shared_options(*, muted: bool, loop_file: bool, prefetch: bool, audio: bool = True) -> dict:
    options = dict(
        # python-mpv's own two keywords, not mpv options.
        log_handler=_log_mpv,
        loglevel="warn",
        hwdec="auto-safe",
        loop_file="inf" if loop_file else "no",
        keep_open="yes",
        mute="yes" if muted else "no",
        # mpv's clock follows audio, so an audio device that cannot open would freeze the video.
        audio_fallback_to_null="yes",
        **_MPV_SCRIPTS_OFF,
        input_default_bindings=False,
        image_display_duration="inf",
        video_recenter="yes",
    )
    if prefetch:
        options["prefetch_playlist"] = "yes"
    if not audio:
        options["aid"] = "no"
    return options


TILES_SHADER = Path(__file__).with_name("tiles.glsl")

# mpv's video/out/aspect.c places an overhanging image from -1 (flush with one edge) to +1.
_PLACING = ("video-zoom", "video-align-x", "video-align-y")


# A property read can wait on mpv's core lock for hundreds of milliseconds while a file opens.
CLOSE_DRAIN_TIMEOUT_S = 10.0

_FRAME_COUNTERS = ("frame-drop-count", "decoder-frame-drop-count", "vo-delayed-frame-count")
_WHAT_HOLDS_A_VIDEO_STILL = ("pause", "core-idle", "paused-for-cache", "seeking", "eof-reached",
                             "idle-active", "audio-device", "current-ao")

# mpv_event_id in mpv's client.h.
_MPV_EVENT_START_FILE = 6
_MPV_EVENT_FILE_LOADED = 8
_MPV_EVENT_SEEK = 20
_MPV_EVENT_PLAYBACK_RESTART = 21


_APTTYPEQUALIFIER_IMPLICIT_MTA = 1


def _opening(start_ms: float | None, shown_part: ShownPart | None) -> dict[str, str]:
    options = [*([f"start={start_ms / 1000.0!r}"] if start_ms else []),
               *([f"video-crop={shown_part.as_mpv_crop}"] if shown_part is not None else [])]
    return {"options": ",".join(options)} if options else {}


_MOVING_IMAGE_SUFFIX = ".webp"


def _moves(file: str | Path | None) -> bool:
    return file is not None and Path(file).suffix.lower() == _MOVING_IMAGE_SUFFIX


def _said_if_refused(error, _result) -> None:
    if error:
        logger.warning("mpv refused a command it was asked to run when free: %s", error)


class _AnswersOwed:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._owed = 0

    @property
    def any(self) -> bool:
        with self._lock:
            return self._owed > 0

    def asked(self) -> None:
        with self._lock:
            self._owed += 1

    def answered(self, error, result) -> None:
        with self._lock:
            self._owed -= 1
        _said_if_refused(error, result)


_Corners = ctypes.wintypes.LONG * 4


@functools.cache
def _user32():
    user32 = ctypes.WinDLL("user32")
    user32.GetClientRect.argtypes = (ctypes.wintypes.HWND, ctypes.POINTER(_Corners))
    user32.GetClientRect.restype = ctypes.wintypes.BOOL
    return user32


def _client_size(hwnd: int) -> tuple[int, int]:
    corners = _Corners()
    if not _user32().GetClientRect(hwnd, ctypes.byref(corners)):
        return 0, 0
    x0, y0, x1, y1 = corners
    return x1 - x0, y1 - y0


def _holds_a_com_apartment() -> bool:
    kind, qualifier = ctypes.c_int(), ctypes.c_int()
    hr = ctypes.windll.ole32.CoGetApartmentType(ctypes.byref(kind), ctypes.byref(qualifier))
    return hr == 0 and qualifier.value != _APTTYPEQUALIFIER_IMPLICIT_MTA


def _terminate_outside_the_callers_apartment(handle) -> None:
    # libmpv's WASAPI output ends with an unpaired CoUninitialize on the terminating thread,
    # which takes a Qt GUI thread's drag and drop with it.
    def terminate() -> None:
        with contextlib.suppress(Exception):
            handle.terminate()

    if not _holds_a_com_apartment():
        terminate()
        return
    teardown = threading.Thread(target=terminate, name="mpv-teardown")
    teardown.start()
    teardown.join()


class _MpvControl:
    _mpv: object

    def __init__(self, moves: Moves | None = None, *, looping: bool = False,
                 zoom: ZoomToFit | ZoomsNothing = ZOOMS_NOTHING,
                 playable: Callable[[Path], str] = str) -> None:
        self._playable = playable
        self._gate = CallGate()
        self._zoom = zoom
        self._frame_rate = 0.0
        self._image_track: bool | None = None
        self._has_sound: bool | None = None
        self._told_to_loop = looping
        self._hand_over = OverlayHandOver(add=self._ask_mpv_to_put_up,
                                          remove=self._ask_mpv_to_take_down)
        # mpv leaves an image's playhead at 0, so a clock of our own times it.
        self._ken_burns = KenBurns(moves, looping=looping, fit=self._fit)
        self._viewport = (0, 0)
        self._placed = (0.0, 0.0, 0.0)
        self._placing = _AnswersOwed()
        self._path: str | None = None
        self._on_the_clock: str | None = None
        self._image_time = (0.0, 0.0)
        self._audio_device: str | None = None
        self._staged: str | None = None
        self._staged_at: float | None = None
        self._staged_file: Path | None = None
        self._asked_to_show: tuple[str, float] | None = None
        self._video_dims = (0, 0)
        self._source_dims = (0, 0)
        self._tiling = (1, "no")
        self._panscan = 0.0
        self._decoder_said_for: str | None = None
        self._zoomed = KeptZoom()
        self._position_s = 0.0
        self._duration_s = 0.0
        self._playlist_pos: int | None = None
        self._idle = False
        self._ab_loop_is_set = False
        self._counted = dict.fromkeys(_FRAME_COUNTERS, 0)
        self._seeking = False

    def _adopt(self, handle) -> None:
        self._mpv = handle
        handle.observe_property("container-fps", self._note_frame_rate)
        handle.observe_property("current-tracks/video/image", self._note_image_track)
        handle.observe_property("track-list", self._note_tracks)
        handle.observe_property("path", self._note_file)
        # mpv's video-out-params, not dwidth and dheight, so both numbers land in one event; watched,
        # not read, since a property read waits on mpv's core lock, which a file being opened holds
        # for hundreds of milliseconds.
        handle.observe_property("video-out-params", self._note_video_dims)
        handle.observe_property("video-dec-params", self._note_source_dims)
        # Watched for the same reason, and because a Funestra asks for these several times a pass.
        # mpv tells a watcher of a change only when the value it then reads differs from the last
        # one it told, so a file as long as the one before it changes nothing: the length is read
        # once, on mpv's own thread, when mpv says the file has loaded.
        handle.observe_property("time-pos", self._note_position)
        handle.observe_property("duration", self._note_duration)
        handle.observe_property("playlist-pos", self._note_playlist_pos)
        handle.observe_property("idle-active", self._note_idle)
        handle.observe_property("current-ao", self._seek_again_if_the_sound_output_drops_mid_seek)
        for counter in _FRAME_COUNTERS:
            handle.observe_property(counter, self._note_a_count)
        handle.register_event_callback(self._note_a_file_starting_or_loaded)

    def _note_frame_rate(self, _name: str, value) -> None:
        self._frame_rate = value or 0.0

    def _note_image_track(self, _name: str, value) -> None:
        self._image_track = value

    def _note_tracks(self, _name: str, tracks) -> None:
        played = {track["type"] for track in tracks or () if track.get("selected")}
        self._has_sound = "audio" in played if played else None

    def _note_file(self, _name: str, path) -> None:
        self._path = path

    def _note_position(self, _name: str, value) -> None:
        self._position_s = value or 0.0

    def _note_duration(self, _name: str, value) -> None:
        self._duration_s = value or 0.0

    def _note_playlist_pos(self, _name: str, value) -> None:
        self._playlist_pos = value

    def _note_idle(self, _name: str, value) -> None:
        self._idle = bool(value)

    def _note_a_count(self, name: str, value) -> None:
        self._counted[name] = int(value or 0)

    def _note_a_file_starting_or_loaded(self, event) -> None:
        kind = event.event_id.value
        if kind == _MPV_EVENT_START_FILE:
            self._between_files()
        elif kind == _MPV_EVENT_FILE_LOADED:
            self._seeking = True
            self._read_the_length_of_the_file_just_loaded()
        elif kind == _MPV_EVENT_SEEK:
            self._seeking = True
        elif kind == _MPV_EVENT_PLAYBACK_RESTART:
            self._seeking = False
            self._say_how_long_the_item_took_to_show()
            self._say_the_decoder_once_a_file()

    # mpv's reload_audio_output (a Windows default sound device change) throws the decoded sound
    # away and asks for a seek to refill it only once the sound already plays, so mid-seek it
    # leaves the seek waiting on sound that never comes: the video stands still for good.
    def _seek_again_if_the_sound_output_drops_mid_seek(self, _name: str, value) -> None:
        if value is None and self._seeking:
            self._ask("seek", "0", "relative+exact")

    def _say_how_long_the_item_took_to_show(self) -> None:
        asked, self._asked_to_show = self._asked_to_show, None
        if asked is not None:
            kind, at = asked
            logger.info("A %s file showed %d ms after it was asked for", kind, round((self._now() - at) * 1000))

    def _between_files(self) -> None:
        self._position_s = self._duration_s = 0.0
        self._seeking = False

    @mpv_call()
    def _read_the_length_of_the_file_just_loaded(self) -> None:
        self._duration_s = self._mpv.duration or 0.0

    def _the_playlist_was_cleared(self) -> None:
        # The entry playing is first in a cleared playlist; mpv says so only a moment later, and
        # a roll read twice in that moment would be followed twice.
        if self._playlist_pos:
            self._playlist_pos = 0

    def _note_video_dims(self, _name: str, value) -> None:
        if isinstance(value, dict):
            self._video_dims = (int(value.get("dw") or 0), int(value.get("dh") or 0))
        else:
            self._video_dims = (0, 0)

    def _note_source_dims(self, _name: str, value) -> None:
        if isinstance(value, dict) and value.get("dw") and value.get("dh"):
            self._source_dims = (int(value["dw"]), int(value["dh"]))

    # mpv tells a watcher of each property in its own time, so while one file gives way to the next
    # the watched values can be one file's beside another's; read together, they are one file's
    # when the path is the same before and after.
    @mpv_call()
    def _say_the_decoder_once_a_file(self) -> None:
        path = self._mpv.path
        if path is None or path == self._decoder_said_for:
            return
        an_image = getattr(self._mpv, "current-tracks/video/image")
        decoder, source, frames_a_second = (
            self._mpv.hwdec_current, self._mpv.video_dec_params, self._mpv.container_fps)
        still_or_gone = an_image is not False or _moves(path) or self._mpv.path != path
        if still_or_gone or not decoder or not source:
            return
        self._decoder_said_for = path
        width, height = source["dw"], source["dh"]
        rate = f"{frames_a_second:.2f}" if frames_a_second else "an unknown number of"
        if decoder == "no":
            logger.warning("mpv decodes this %dx%d video at %s frames a second on the "
                           "processor, with no help from the graphics card", width, height, rate)
        elif decoder.endswith("-copy"):
            logger.warning("mpv decodes this %dx%d video at %s frames a second with %s, which "
                           "copies each frame back from the graphics card",
                           width, height, rate, decoder)
        else:
            logger.info("mpv decodes this %dx%d video at %s frames a second with %s",
                        width, height, rate, decoder)

    @property
    def source_dims(self) -> tuple[int, int]:
        return self._source_dims

    @mpv_call()
    def tile_to_fill(self, viewport_width: int, viewport_height: int) -> None:
        tiles = tiles_across(self._source_dims, (viewport_width, viewport_height))
        tiling = (tiles, self._tiled_aspect(tiles))
        if tiling == self._tiling:
            return
        if tiles > 1:
            self._ask("change-list", "glsl-shaders", "set", str(TILES_SHADER))
            self._ask("change-list", "glsl-shader-opts", "set", f"tiles={tiles}")
        else:
            self._ask("change-list", "glsl-shaders", "clr", "")
        self._ask("set", "video-aspect-override", tiling[1])
        self._tiling = tiling

    @mpv_call()
    def fill_height(self, viewport_width: int, viewport_height: int, *, on: bool) -> None:
        cut = cut_to_fill_height(self._source_dims, (viewport_width, viewport_height))
        panscan = 1.0 if on and cut is not None else 0.0
        if panscan != self._panscan:
            self._ask("set", "panscan", repr(panscan))
            self._panscan = panscan

    def _tiled_aspect(self, tiles: int) -> str:
        if tiles == 1:
            return "no"
        source_width, source_height = self._source_dims
        common = math.gcd(tiles * source_width, source_height)
        return f"{tiles * source_width // common}:{source_height // common}"

    @property
    def video_dims(self) -> tuple[int, int]:
        return self._video_dims

    def _now(self) -> float:
        return time.monotonic()

    @property
    def frame_rate(self) -> float:
        return self._frame_rate

    @property
    def showing_image(self) -> bool:
        return self._image_track is True or self._a_moving_image_is_up

    @property
    def has_sound(self) -> bool | None:
        return self._has_sound

    @property
    def opening(self) -> bool:
        return self._asked_to_show is not None and not self._idle

    # mpv calls a file of more than one frame a video, whatever kind of file it is.
    @property
    def _a_moving_image_is_up(self) -> bool:
        return self._image_track is False and _moves(self._path)

    # A command mpv is told to run at once waits for its core, which a file being opened holds for
    # tens of milliseconds; one it is asked to run when free returns at once, and mpv runs what it
    # is asked in the order it was asked.
    def _ask(self, *command: str, **named: str) -> None:
        self._mpv.command_async(*command, callback=_said_if_refused, **named)

    def _clear_the_playlist(self) -> None:
        self._ask("playlist-clear")
        self._the_playlist_was_cleared()

    @mpv_call()
    def load(self, path: Path, start_ms: float | None = None) -> None:
        self._staged = None
        self._asked_to_show = (Path(path).suffix, self._now())
        handed = self._playable(path)
        self._begin_the_new_clip(handed)
        self._ask("loadfile", url=handed, **self._opening(path, start_ms))
        self._clear_the_playlist()
        self._between_files()

    @mpv_call()
    def swap_image(self, path: Path) -> None:
        reached_ms = self.position_ms if _moves(path) and self._a_moving_image_is_up else None
        self._on_the_clock = self._playable(path)
        self._ask("loadfile", url=self._on_the_clock, **self._opening(path, reached_ms))
        self._loop_as_the_file_needs()
        self._clear_the_playlist()
        if self._staged is not None:
            self._ask("loadfile", url=self._staged, flags="append",
                      **self._opening(self._staged_file, self._staged_at))

    # mpv's playlist-clear resolves "current" itself; removing by an index read earlier
    # can take the playing entry out from under it.
    @mpv_call()
    def stop(self) -> None:
        # Windows refuses to move a file the engine still holds open.
        self._staged = None
        self._mpv.command("stop")

    @mpv_call()
    def stage_next(self, path: Path, start_ms: float | None = None) -> None:
        handed = self._playable(path)
        if (handed, start_ms) == (self._staged, self._staged_at):
            return
        self._clear_the_playlist()
        self._ask("loadfile", url=handed, flags="append", **self._opening(path, start_ms))
        self._staged, self._staged_at, self._staged_file = handed, start_ms, path

    @mpv_call()
    def clear_next(self) -> None:
        self._staged = None
        self._clear_the_playlist()

    @property
    def advanced_to_next(self) -> bool:
        return not self.opening and self._playlist_pos is not None and self._playlist_pos >= 1

    @mpv_call()
    def settle_on_the_next(self) -> None:
        # mpv leaves the spent entry first in its playlist after rolling onto the next one;
        # clearing drops it and the current one plays on.
        rolled_onto, self._staged = self._staged, None
        self._clear_the_playlist()
        self._begin_the_new_clip(rolled_onto)
        shown_part = None if rolled_onto is None else self._zoom.shown_part(self._staged_file)
        if shown_part is not None:
            self._ask("set", "file-local-options/video-crop", shown_part.as_mpv_crop)

    def _opening(self, path: Path, start_ms: float | None) -> dict[str, str]:
        shown_part = self._zoom.shown_part(path)
        if shown_part is None:
            self._zoom.measure_later(path)
        return _opening(start_ms, shown_part)

    def hear_mpv(self, level: str, prefix: str, text: str) -> None:
        unopened = _file_mpv_could_not_open(text.strip())
        _log_mpv(level, prefix, text, news=unopened is not None and unopened != self._on_the_clock)

    def _begin_the_new_clip(self, path: str | None) -> None:
        self._on_the_clock = path
        self._loop_as_the_file_needs()
        self._zoomed.now_showing(path)
        self._ken_burns.new_image(self._now())

    @property
    def idle(self) -> bool:
        # mpv raises nothing for a file it cannot demux; it ends up with nothing playing.
        return self._idle

    @property
    def position_ms(self) -> float:
        return self._position_s * 1000.0

    @property
    def duration_ms(self) -> float:
        return self._duration_s * 1000.0

    @mpv_call()
    def set_paused(self, paused: bool) -> None:
        self._ken_burns.set_paused(paused, self._now())
        self._ask("set", "pause", "yes" if paused else "no")

    def set_clip_seconds(self, seconds: float) -> None:
        self._ken_burns.set_clip_seconds(seconds or 0.0, self._now())

    def set_points_of_interest(self, places: tuple) -> None:
        self._ken_burns.set_points_of_interest(places, self._now())

    def _fit(self) -> Fit:
        return Fit(self._viewport_size(), self._video_dims, self._tiling[0])

    def _fit_under_the_wheel(self) -> Fit:
        return replace(self._fit(), fills=self._panscan > 0)

    def _viewport_size(self) -> tuple[int, int]:
        return self._viewport

    @mpv_call()
    def push_still(self) -> None:
        if self._image_track is None:
            return
        now = self._now()
        view = self._zoomed.over(self._under_the_wheel(now), self._fit_under_the_wheel())
        if not self._placing.any:
            self._place(view.placement())
        holds_for_ms = self._ken_burns.holds_for_s * 1000.0
        self._image_time = (min(self._ken_burns.progress(now) * self._ken_burns.clip_seconds * 1000.0,
                                holds_for_ms), holds_for_ms)
        if self.showing_image and self._path == self._on_the_clock and self._ken_burns.ran_out(now):
            self._move_on_from_the_image()

    def _place(self, placed: tuple[float, float, float]) -> None:
        for name, value, was in zip(_PLACING, placed, self._placed, strict=True):
            if value != was:
                self._placing.asked()
                self._mpv.command_async("set", name, repr(value), callback=self._placing.answered)
        self._placed = placed

    @property
    def image_time(self) -> tuple[float, float] | None:
        return self._image_time if self.showing_image else None

    def hold_image_for(self, seconds: float | None) -> None:
        self._ken_burns.hold_for(seconds)

    def step_fix(self, steps: int) -> None:
        self._ken_burns.step_fix(steps, self._now())

    def zoom_at(self, x: int, y: int, *, steps: int) -> None:
        self._zoomed.zoom_at(self._on_the_clock, self._under_the_wheel(self._now()),
                             self._fit_under_the_wheel(), (x, y), steps)

    def pan_by(self, dx: int, dy: int) -> None:
        self._zoomed.pan_by(self._under_the_wheel(self._now()), self._fit_under_the_wheel(), (dx, dy))

    def _under_the_wheel(self, now: float) -> View:
        return self._ken_burns.view(now) if self.showing_image else View()

    def seek_image(self, ms: float) -> None:
        clip_seconds = self._ken_burns.clip_seconds
        if clip_seconds:
            self._ken_burns.seek(ms / 1000.0 / clip_seconds, self._now())

    def _move_on_from_the_image(self) -> None:
        if self._staged is not None:
            self._on_the_clock = None
            self._mpv.command("playlist-next")

    @mpv_call()
    def set_loop_file(self, loop: bool) -> None:
        self._ken_burns.set_looping(loop, self._now())
        self._told_to_loop = loop
        self._loop_as_the_file_needs()

    def _loop_as_the_file_needs(self) -> None:
        loops = self._told_to_loop or _moves(self._on_the_clock)
        self._ask("set", "loop-file", "inf" if loops else "no")

    @mpv_call()
    def set_speed(self, speed: float) -> None:
        # mpv's time_pos clock advances at this rate, so a funscript read off it keeps step.
        self._mpv.speed = speed

    @mpv_call()
    def set_volume(self, volume: int) -> None:
        # mpv's volume and mute are separate properties, so this never unmutes a muted engine.
        self._mpv.volume = volume

    @mpv_call()
    def set_muted(self, muted: bool) -> None:
        self._mpv.mute = muted

    @mpv_call()
    def set_audio_device_matching(self, substring: str) -> str | None:
        outputs = [Output(str(device.get("description") or device["name"]), device["name"])
                   for device in self._mpv.audio_device_list or []]
        picked = pick_output(outputs, substring)
        if picked is None:
            return None
        self._mpv.audio_device = self._audio_device = picked.handle
        return picked.label

    def radio_station(self, videos: Sequence[Path]) -> MpvStation | None:
        return MpvStation.opened(videos, audio_device=self._audio_device, playable=self._playable)

    @mpv_call()
    def seek_ms(self, ms: float) -> None:
        seconds = max(0.0, ms) / 1000.0
        self._mpv.command("seek", seconds, "absolute", "exact")
        self._position_s = seconds

    @mpv_call()
    def set_ab_loop(self, in_ms: float, out_ms: float) -> None:
        self._mpv.ab_loop_a = in_ms / 1000.0
        self._mpv.ab_loop_b = out_ms / 1000.0
        self._ab_loop_is_set = True

    @mpv_call()
    def clear_ab_loop(self) -> None:
        if not self._ab_loop_is_set:
            return
        self._mpv.ab_loop_a = "no"
        self._mpv.ab_loop_b = "no"
        self._ab_loop_is_set = False

    @mpv_call()
    def screenshot_bgra(self, height: int = 64):
        try:
            img = self._mpv.screenshot_raw()
        except SystemError:  # python-mpv's word for a command mpv refused: no frame to take
            return None
        if img is None or img.height == 0:
            return None
        w = max(1, round(height * img.width / img.height))
        arr = np.asarray(img.convert("RGBA").resize((w, height)))
        return np.ascontiguousarray(arr[:, :, [2, 1, 0, 3]], dtype=np.uint8)

    @mpv_call()
    def overlay(self, ident: int, x: int, y: int, bgra) -> Handed | None:
        return self._hand_over.put_up(ident, x, y, np.ascontiguousarray(bgra, dtype=np.uint8))

    @mpv_call()
    def remove_overlay(self, ident: int) -> None:
        self._hand_over.take_down(ident)

    @mpv_call()
    def hand_over_the_overlays(self) -> None:
        self._hand_over.hand_over()

    def _ask_mpv_to_put_up(self, ident: int, x: int, y: int, bgra: np.ndarray,
                           answered: Answered) -> None:
        height, width = bgra.shape[:2]
        self._mpv.command_async(
            "overlay-add", *map(str, (ident, x, y)), f"&{bgra.ctypes.data}", "0", "bgra",
            *map(str, (width, height, width * 4)),
            callback=lambda error, _result: answered(error))

    def _ask_mpv_to_take_down(self, ident: int) -> None:
        self._ask("overlay-remove", str(ident))

    @property
    def what_mpv_says(self) -> str:
        return " ".join(f"{name}={self._read_for_a_log(name)}" for name in _WHAT_HOLDS_A_VIDEO_STILL)

    def _read_for_a_log(self, name: str) -> object:
        try:
            return getattr(self._mpv, name.replace("-", "_"))
        except (RuntimeError, AttributeError, SystemError):
            return "unreadable"

    def frame_counts(self) -> MpvCounts:
        dropped, decoder_dropped, delayed = (self._counted[counter] for counter in _FRAME_COUNTERS)
        return dropped, decoder_dropped, delayed

    def close(self) -> None:
        # Destroying mpv under a call still inside it is an access violation; a leaked handle at exit is not.
        started = time.monotonic()
        if not self._gate.close(CLOSE_DRAIN_TIMEOUT_S):
            if self._gate.inside:
                logger.error(
                    "Leaving this engine's mpv alive: %d call(s) still inside it after "
                    "%.1fs.  Freeing it now would crash the process.",
                    self._gate.inside, CLOSE_DRAIN_TIMEOUT_S,
                )
            return
        waited_ms = (time.monotonic() - started) * 1e3
        if waited_ms >= 1.0:
            logger.info("Waited %.0fms for mpv calls to return before closing", waited_ms)
        self._release()

    def _release(self) -> None:
        _terminate_outside_the_callers_apartment(self._mpv)


class MpvEngine(_MpvControl):
    def __init__(
        self, wid: int, *, muted: bool = False, loop_file: bool = True, prefetch: bool = False,
        audio: bool = True, zoom: ZoomToFit | ZoomsNothing = ZOOMS_NOTHING,
        playable: Callable[[Path], str] = str,
    ) -> None:
        super().__init__(looping=loop_file, zoom=zoom, playable=playable)
        mpv = _import_mpv()
        self._lost_gpu = LostGpu(self._build_a_new_video_output)
        options = _shared_options(muted=muted, loop_file=loop_file, prefetch=prefetch, audio=audio)
        options.update(
            wid=str(int(wid)),
            vo="gpu",
            d3d11_output_csp="srgb",
            target_colorspace_hint="no",
            d3d11_flip="no",
            input_vo_keyboard=False,
            log_handler=self._hear,
        )
        self._wid = int(wid)
        self._adopt(open_with_every_event_read(mpv, options))
        OutputColors().watch(self._mpv)

    def _hear(self, level: str, prefix: str, text: str) -> None:
        self.hear_mpv(level, prefix, text)
        self._lost_gpu.heard(text)

    @mpv_call(False)
    def _build_a_new_video_output(self) -> bool:
        # mpv builds a new output only when the option changes, so it passes through null.
        self._mpv.vo = "null"
        self._mpv.vo = "gpu"
        if self._mpv.vid in (False, "no"):
            self._mpv.vid = "auto"
        return self._mpv.current_vo == "gpu"

    def close(self) -> None:
        self._lost_gpu.stop()
        super().close()

    def _viewport_size(self) -> tuple[int, int]:
        return _client_size(self._wid)


def _station_options(audio_device: str | None) -> dict:
    options = dict(
        log_handler=_log_mpv,
        loglevel="warn",
        vid="no",
        vo="null",
        audio_display="no",
        mute="yes",
        loop_playlist="inf",
        shuffle="yes",
        idle="yes",
        audio_fallback_to_null="yes",
        input_default_bindings=False,
        **_MPV_SCRIPTS_OFF,
    )
    if audio_device:
        options["audio_device"] = audio_device
    return options


class MpvStation:
    # mpv reshuffles a looped list as it comes round, and gives up on one whose every video fails.

    def __init__(self, handle, videos: Sequence[Path], *, playable: Callable[[Path], str] = str) -> None:
        self._mpv = handle
        self._heard_at: int | None = None
        self._paused = False
        first, *rest = videos
        handle.loadfile(playable(first), "replace")
        for video in rest:
            handle.loadfile(playable(video), "append")

    @classmethod
    def opened(cls, videos: Sequence[Path], *, audio_device: str | None = None,
               playable: Callable[[Path], str] = str) -> MpvStation:
        handle = open_with_every_event_read(_import_mpv(), _station_options(audio_device))
        return cls(handle, videos, playable=playable)

    def tune(self, level: int | None) -> None:
        if level == self._heard_at:
            return
        self._heard_at = level
        if level is not None:
            self._mpv.volume = level
        self._mpv.mute = level is None

    def set_paused(self, paused: bool) -> None:
        if paused != self._paused:
            self._paused = paused
            self._mpv.pause = paused

    def close(self) -> None:
        _terminate_outside_the_callers_apartment(self._mpv)
