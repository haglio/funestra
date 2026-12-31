from __future__ import annotations

from .status import FunestraStatus
from .status import status_fields as leading_fields
from .volume import VolumeHud


def status_fields(playback, handoff_touch_ms: int | None, *,
                  read_at: float = 0.0) -> dict[str, str]:
    return {
        **leading_fields(FunestraStatus(
            video=str(playback.current_video),
            position_ms=int(playback.position_ms),
            duration_ms=int(playback.duration_ms),
            paused=playback.is_paused,
            locked=playback.is_locked,
            speed=playback.speed,
            image=playback.showing_image,
            read_at=read_at,
            left_ms=getattr(playback, "left_ms", None),
            silent=getattr(playback, "silent", None),
        )),
        "showing": str(playback.showing),
        "playlist_length": str(playback.playlist_length),
        "has_funscript": "1" if playback.has_funscript else "0",
        "funscript_resting": "1" if playback.funscript_resting else "0",
        "funscript_driving": "1" if getattr(playback, "funscript_driving", False) else "0",
        "handoff_touch_ms": "" if handoff_touch_ms is None else str(int(handoff_touch_ms)),
        "portrait": "" if playback.portrait is None else "1" if playback.portrait else "0",
        "loads": str(playback.loads),
        "asked_load": str(playback.asked_load),
        "asked_step": str(playback.asked_step),
        "idle": "1" if playback.idle else "0",
    }


def volume_fields(hud: VolumeHud) -> dict[str, str]:
    return {"volume": str(hud.volume), "muted": "1" if hud.muted else "0"}
