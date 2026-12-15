from __future__ import annotations

import contextlib
from collections.abc import Callable
from pathlib import Path

from .drawn_file import DrawnFile
from .mpv_engine import _import_mpv, _MpvControl, _shared_options, open_with_every_event_read
from .mpv_gate import mpv_call
from .zoom_to_fit import ZOOMS_NOTHING, ZoomsNothing, ZoomToFit

_FRAME_PRESENT = 1
_FRAME_REDRAW = 2


# libmpv's render API needs the host's OpenGL context current on the calling thread when this
# is built, on every render and when it is closed.
class MpvRenderEngine(_MpvControl):
    def __init__(
        self,
        get_proc_address: Callable[[str], int | None],
        *,
        muted: bool = False,
        loop_file: bool = True,
        prefetch: bool = False,
        audio: bool = True,
        zoom: ZoomToFit | ZoomsNothing = ZOOMS_NOTHING,
        playable: Callable[[Path], str] = str,
    ) -> None:
        self._address_of = playable
        self._video_at: dict[str, str] = {}
        super().__init__(looping=loop_file, zoom=zoom, playable=self._address_kept_for)
        mpv = _import_mpv()
        options = _shared_options(muted=muted, loop_file=loop_file, prefetch=prefetch, audio=audio)
        # No window to own: libmpv renders on demand into the caller's FBO.
        options["vo"] = "libmpv"
        options["log_handler"] = self.hear_mpv
        self._adopt(open_with_every_event_read(mpv, options))
        self._drawn_file = DrawnFile()
        self._file_heard = {
            mpv.MpvEventID.FILE_LOADED: self._drawn_file.opened,
            mpv.MpvEventID.PLAYBACK_RESTART: self._drawn_file.started,
        }
        self._mpv.register_event_callback(self._note_event)

        def _resolve(_ctx, name: bytes):
            return get_proc_address(name.decode("utf-8"))

        # Held on self: libmpv calls this for the context's whole lifetime, and
        # a garbage-collected ctypes callback is a hard crash, not an error.
        self._get_proc_address = mpv.MpvGlGetProcAddressFn(_resolve)
        self._render_context = mpv.MpvRenderContext(
            self._mpv,
            "opengl",
            opengl_init_params={"get_proc_address": self._get_proc_address},
        )

        def next_frame_flags() -> int:
            # python-mpv's own next_frame_info lookup builds its param without a value and raises.
            info = mpv.MpvRenderParam("next_frame_info", {"flags": 0, "target_time": 0})
            mpv._mpv_render_context_get_info(self._render_context.handle, info)
            return info.value.flags

        self._next_frame_flags = next_frame_flags

    def _address_kept_for(self, video: Path) -> str:
        address = self._address_of(video)
        self._video_at[address] = str(video)
        return address

    def _note_event(self, event) -> None:
        heard = self._file_heard.get(event.event_id.value)
        if heard is not None:
            heard(self._path)

    def load(self, path: Path, start_ms: float | None = None) -> None:
        # mpv may hand over one last frame of the old file after the switch was asked for.
        self._drawn_file.asked_for(self._playable(path))
        super().load(path, start_ms)

    def wake_on_updates(self, wake: Callable[[], None]) -> None:
        self._render_context.update_cb = wake

    @property
    @mpv_call(False)
    def has_frame_to_draw(self) -> bool:
        if self._render_context.update():
            self._drawn_file.announced()
        return self._drawn_file.owed

    @mpv_call()
    def render(self, fbo: int, width: int, height: int, *, flip_y: bool = False) -> str | None:
        # Without block_for_target_time=False libmpv holds the call until the frame's display time,
        # and a host compositing on its own clock (a 90 Hz headset loop over 30 fps videos) must
        # not inherit that pacing.
        # mpv keeps the video's shape inside any target, so only a target of the video's own shape
        # is filled edge to edge.
        self._viewport = (int(width), int(height))
        flags = self._next_frame_flags()
        self._render_context.render(
            flip_y=flip_y,
            block_for_target_time=False,
            opengl_fbo={"fbo": int(fbo), "w": int(width), "h": int(height)},
        )
        address = self._drawn_file.drawn(
            new_frame=bool(flags & _FRAME_PRESENT) and not flags & _FRAME_REDRAW)
        return self._video_at.get(address, address)

    def _release(self) -> None:
        # libmpv: a render context outstanding when the core is destroyed is undefined behavior.
        with contextlib.suppress(Exception):
            self._render_context.free()
        super()._release()
