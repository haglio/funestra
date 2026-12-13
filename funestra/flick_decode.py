from __future__ import annotations

import ctypes
import ctypes.wintypes
import io
import math
import msvcrt
import os
import subprocess
from pathlib import Path

import numpy as np
from app_support.black_margins import ShownPart
from app_support.subprocess_utils import hidden_subprocess_kwargs
from app_support.video_probe import WHILE_HE_WAITS as the_flick_waited_on


def _frame_size(path: Path, shown_part: ShownPart | None) -> tuple[int, int]:
    if shown_part is not None:
        return shown_part.width, shown_part.height
    frame = the_flick_waited_on.geometry(path)
    if frame is None:
        raise RuntimeError(f"Could not read the size of: {path}")
    return frame.width, frame.height


def read_frames_per_second(path: Path) -> float:
    frames, _, seconds = the_flick_waited_on.stream_entries(path, "stream=avg_frame_rate").partition("/")
    return float(frames) / float(seconds or 1)


FRAMES_PER_READ = 16


def _fill(stream, block: np.ndarray) -> int:
    into = memoryview(block).cast("B")
    filled = 0
    while filled < len(into):
        read = stream.readinto(into[filled:])
        if not read:
            break
        filled += read
    return filled


FLICK_BYTES = 3 * 1024 * 1024 * 1024


class TooBigToHoldWhole(MemoryError):
    pass


def _read_frames(stream, width: int, height: int) -> list[np.ndarray]:
    frames: list[np.ndarray] = []
    while True:
        if len(frames) * width * height * 3 > FLICK_BYTES:
            raise TooBigToHoldWhole(f"{width}x{height} frames past {FLICK_BYTES} bytes")
        block = np.empty((FRAMES_PER_READ, height, width, 3), dtype=np.uint8)
        whole_frames = _fill(stream, block) // block[0].nbytes
        if whole_frames < FRAMES_PER_READ:
            frames.extend(frame.copy() for frame in block[:whole_frames])
            return frames
        frames.extend(block)


PIPE_AHEAD_BYTES = 64 * 1024 * 1024


def _pipe_far_ahead(kernel32=None):
    read_handle, write_handle = ctypes.wintypes.HANDLE(), ctypes.wintypes.HANDLE()
    kernel32 = kernel32 or ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel32.CreatePipe(ctypes.byref(read_handle), ctypes.byref(write_handle), None, PIPE_AHEAD_BYTES):
        raise ctypes.WinError(ctypes.get_last_error())
    reader = io.FileIO(msvcrt.open_osfhandle(read_handle.value, os.O_RDONLY), "rb")
    return reader, msvcrt.open_osfhandle(write_handle.value, 0)


def _start_ffmpeg(cmd: list[str]):
    frames_stream, ffmpeg_writes_into = _pipe_far_ahead()
    try:
        proc = subprocess.Popen(cmd, stdout=ffmpeg_writes_into, stderr=subprocess.PIPE, **hidden_subprocess_kwargs())
    except BaseException:
        frames_stream.close()
        raise
    finally:
        os.close(ffmpeg_writes_into)
    return proc, frames_stream


def _frame_count(path: Path) -> int:
    counted = the_flick_waited_on.stream_entries(path, "stream=nb_frames")
    if counted.isdigit():
        return int(counted)
    return max(1, math.ceil((the_flick_waited_on.duration_seconds(path) or 0.0) * read_frames_per_second(path)))


def _even_size(size: tuple[int, int], shrink: float) -> tuple[int, int]:
    width, height = (max(2, int(side * shrink) // 2 * 2) for side in size)
    return width, height


def _largest_size_that_fits(width: int, height: int, frames: int) -> tuple[int, int]:
    shrink = math.sqrt(FLICK_BYTES / (frames * width * height * 3))
    return _even_size((width, height), shrink)


def _no_larger_than(longest_side: int, size: tuple[int, int]) -> tuple[int, int] | None:
    shrink = longest_side / max(size)
    return None if shrink >= 1 else _even_size(size, shrink)


def _decode_command(path: Path, shown_part: ShownPart | None, size: tuple[int, int] | None) -> list[str]:
    filters = [*([shown_part.as_ffmpeg_crop] if shown_part is not None else []),
               *([f"scale={size[0]}:{size[1]}"] if size is not None else [])]
    shaped = ["-vf", ",".join(filters)] if filters else []
    return ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-an", "-sn", *shaped,
            "-vsync", "0", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]


def _end(proc, frames_stream) -> None:
    proc.kill()
    frames_stream.close()
    proc.stderr.close()
    proc.wait()


def load_flick_frames(path: Path, shown_part: ShownPart | None = None, *,
                      longest_side: int | None = None) -> list[np.ndarray]:
    if longest_side is not None:
        whole = _frame_size(path, shown_part)
        drawn = _no_larger_than(longest_side, whole)
        proc, frames_stream = _start_ffmpeg(_decode_command(path, shown_part, drawn))
        return _decoded(path, proc, frames_stream, drawn or whole)
    proc, frames_stream = _start_ffmpeg(_decode_command(path, shown_part, None))
    try:
        width, height = _frame_size(path, shown_part)
    except BaseException:
        _end(proc, frames_stream)
        raise
    try:
        return _decoded(path, proc, frames_stream, (width, height))
    except TooBigToHoldWhole:
        size = _largest_size_that_fits(width, height, _frame_count(path))
        proc, frames_stream = _start_ffmpeg(_decode_command(path, shown_part, size))
        return _decoded(path, proc, frames_stream, size)


def _decoded(path: Path, proc, frames_stream, size: tuple[int, int]) -> list[np.ndarray]:
    try:
        frames = _read_frames(frames_stream, *size)
    except TooBigToHoldWhole:
        _end(proc, frames_stream)
        raise
    finally:
        frames_stream.close()
    stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    if proc.wait() != 0:
        raise RuntimeError(stderr.strip() or f"ffmpeg failed for {path}")
    if not frames:
        raise RuntimeError(f"No frames decoded from: {path}")
    return frames
