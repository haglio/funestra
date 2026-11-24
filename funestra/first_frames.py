from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

from PIL import Image


def first_frame_of(path: Path) -> Image.Image | None:
    import cv2  # noqa: PLC0415 (heavy; only a video needs it)
    capture = cv2.VideoCapture(str(path))
    read, frame = capture.read()
    capture.release()
    if not read:
        return None
    return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))


def _thumbnail_name(video: Path, height: int) -> str:
    try:
        stamp = video.stat().st_mtime_ns
    except OSError:
        stamp = 0
    return hashlib.sha1(f"{video}|{stamp}|{height}".encode()).hexdigest() + ".png"


def first_frame_thumbnail(video: Path, folder: Path, *, height: int,
                          grab: Callable[[Path], Image.Image | None] = first_frame_of,
                          ) -> Path | None:
    thumbnail = folder / _thumbnail_name(video, height)
    if thumbnail.exists():
        return thumbnail
    frame = grab(video)
    if frame is None:
        return None
    width = max(1, round(frame.width * height / max(1, frame.height)))
    folder.mkdir(parents=True, exist_ok=True)
    frame.resize((width, height)).save(thumbnail)
    return thumbnail
