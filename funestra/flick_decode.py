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
from app_support.subprocess_utils import hidden_subprocess_kwargs


def _ffprobe_video_stream(path: Path, entries: str) -> str:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        f"stream={entries}",
        "-of",
        "csv=p=0:s=x",
        str(path),
    ]
    return subprocess.check_output(cmd, text=True, **hidden_subprocess_kwargs()).strip()


def _ffprobe_size(path: Path) -> tuple[int, int]:
    width, height = _ffprobe_video_stream(path, "width,height").split("x", 1)
    return int(width), int(height)


def read_frames_per_second(path: Path) -> float:
    frames, _, seconds = _ffprobe_video_stream(path, "avg_frame_rate").partition("/")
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


def _seconds_long(path: Path) -> float:
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]
    return float(subprocess.check_output(cmd, text=True, **hidden_subprocess_kwargs()).strip())


def _frame_count(path: Path) -> int:
    counted = _ffprobe_video_stream(path, "nb_frames")
    if counted.isdigit():
        return int(counted)
    return math.ceil(_seconds_long(path) * read_frames_per_second(path))


def _largest_size_that_fits(width: int, height: int, frames: int) -> tuple[int, int]:
    shrink = math.sqrt(FLICK_BYTES / (frames * width * height * 3))
    return max(2, int(width * shrink) // 2 * 2), max(2, int(height * shrink) // 2 * 2)


def _decode_command(path: Path, size: tuple[int, int] | None) -> list[str]:
    scaled = [] if size is None else ["-vf", f"scale={size[0]}:{size[1]}"]
    return ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-an", "-sn", *scaled,
            "-vsync", "0", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]


def _end(proc, frames_stream) -> None:
    proc.kill()
    frames_stream.close()
    proc.stderr.close()
    proc.wait()


def load_flick_frames(path: Path, _frame_cache_dir: Path | None = None) -> list[np.ndarray]:
    proc, frames_stream = _start_ffmpeg(_decode_command(path, None))
    try:
        width, height = _ffprobe_size(path)
    except BaseException:
        _end(proc, frames_stream)
        raise
    try:
        return _decoded(path, proc, frames_stream, (width, height))
    except TooBigToHoldWhole:
        size = _largest_size_that_fits(width, height, _frame_count(path))
        proc, frames_stream = _start_ffmpeg(_decode_command(path, size))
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
