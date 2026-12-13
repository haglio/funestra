from __future__ import annotations

import contextlib
import io
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from app_support import testing
from app_support.black_margins import ShownPart

from funestra import flick_decode
from funestra.flick_decode import load_flick_frames

WIDTH, HEIGHT = 4, 2
GEOMETRY = "stream=width,height:stream_tags=rotate"


class _ReadOnlyIntoTheImage(io.BytesIO):
    def __init__(self, raw: bytes):
        super().__init__(raw)
        self.reads = 0

    def read(self, *_args):
        raise AssertionError("a frame read as bytes is a second copy of it to make and throw away")

    def readinto(self, into) -> int:
        self.reads += 1
        return super().readinto(into)


class _FakeFfmpeg:
    def __init__(self, raw: bytes, *, returncode: int = 0, stderr: bytes = b""):
        self.stdout = _ReadOnlyIntoTheImage(raw)
        self.stderr = io.BytesIO(stderr)
        self._returncode = returncode
        self.killed = False

    def kill(self) -> None:
        self.killed = True

    def wait(self) -> int:
        return self._returncode


@pytest.fixture
def answering():
    with contextlib.ExitStack() as stack:
        yield lambda answers: stack.enter_context(testing.ffprobe_answering(answers))


@pytest.fixture
def ffmpeg(monkeypatch, answering):
    def install(raw: bytes, *, size: str = f"{WIDTH},{HEIGHT}", **kwargs):
        started: list = []
        probe = answering({GEOMETRY: size})

        def decode(cmd):
            started.append(_FakeFfmpeg(raw, **kwargs))
            started[-1].command, started[-1].probed_before = cmd, probe.call_count
            return started[-1], started[-1].stdout

        monkeypatch.setattr(flick_decode, "_start_ffmpeg", decode)
        return started
    return install


def _frame_bytes(value: int) -> bytes:
    return bytes([value]) * (WIDTH * HEIGHT * 3)


def test_every_frame_of_the_flick_comes_back_as_an_image_of_its_size_the_whole_flick_in_memory_since_genau_jumps_to_any_frame_at_any_moment(ffmpeg):
    ffmpeg(_frame_bytes(10) + _frame_bytes(20) + _frame_bytes(30))

    frames = load_flick_frames(Path("scene one.mp4"))

    assert [frame.shape for frame in frames] == [(HEIGHT, WIDTH, 3)] * 3
    assert [int(frame[0, 0, 0]) for frame in frames] == [10, 20, 30]
    assert all(isinstance(frame, np.ndarray) for frame in frames)


def test_a_torn_last_frame_is_left_off(ffmpeg):
    ffmpeg(_frame_bytes(10) + _frame_bytes(20)[:5])

    assert len(load_flick_frames(Path("scene one.mp4"))) == 1


def test_a_failed_decode_says_what_ffmpeg_said(ffmpeg):
    ffmpeg(b"", returncode=1, stderr=b"moov atom not found")

    with pytest.raises(RuntimeError, match="moov atom not found"):
        load_flick_frames(Path("scene one.mp4"))


def test_a_flick_with_no_frames_is_refused(ffmpeg):
    ffmpeg(b"")

    with pytest.raises(RuntimeError, match="No frames"):
        load_flick_frames(Path("scene one.mp4"))


def test_the_decode_is_under_way_while_the_size_is_asked_for_so_a_step_does_not_wait_out_one_program_before_starting_the_next(ffmpeg):
    started = ffmpeg(_frame_bytes(10))

    load_flick_frames(Path("scene one.mp4"))

    assert started[0].probed_before == 0


def test_a_size_that_cannot_be_read_ends_the_decode_that_had_started(ffmpeg):
    started = ffmpeg(_frame_bytes(10), size="N/A")

    with pytest.raises(RuntimeError, match="size"):
        load_flick_frames(Path("scene one.mp4"))

    assert started[0].killed
    assert started[0].stdout.closed


def test_a_flick_with_black_margins_drawn_in_is_decoded_as_the_image_inside_them(ffmpeg):
    started = ffmpeg(_frame_bytes(10) + _frame_bytes(20), size="8,2")

    frames = load_flick_frames(Path("scene one.mp4"), ShownPart(WIDTH, HEIGHT, 2, 0))

    assert [frame.shape for frame in frames] == [(HEIGHT, WIDTH, 3)] * 2
    assert started[0].command[started[0].command.index("-vf") + 1] == "crop=4:2:2:0"


def test_each_frame_is_an_image_of_its_own_that_can_be_drawn_on(ffmpeg):
    ffmpeg(_frame_bytes(10) + _frame_bytes(20))

    first, second = load_flick_frames(Path("scene one.mp4"))
    first[0, 0, 0] = 99

    assert (int(first[0, 0, 0]), int(second[0, 0, 0])) == (99, 20)


def test_frames_are_read_a_block_at_a_time_since_each_read_waits_its_turn_behind_the_window_drawing_genau(ffmpeg, monkeypatch):
    monkeypatch.setattr(flick_decode, "FRAMES_PER_READ", 4)
    started = ffmpeg(b"".join(_frame_bytes(value) for value in range(8)))

    frames = load_flick_frames(Path("scene one.mp4"))

    assert [int(frame[0, 0, 0]) for frame in frames] == list(range(8))
    assert started[0].stdout.reads == 3


def test_the_last_frames_hold_no_memory_for_frames_the_flick_does_not_have(ffmpeg, monkeypatch):
    monkeypatch.setattr(flick_decode, "FRAMES_PER_READ", 4)
    ffmpeg(b"".join(_frame_bytes(value) for value in range(5)))

    last = load_flick_frames(Path("scene one.mp4"))[-1]

    assert int(last[0, 0, 0]) == 4
    assert (last.base if last.base is not None else last).nbytes == last.nbytes


def test_ffmpeg_can_write_far_ahead_of_genau_so_a_read_waiting_its_turn_comes_back_with_many_frames():
    reader, writer = flick_decode._pipe_far_ahead()
    try:
        assert os.write(writer, bytes(flick_decode.PIPE_AHEAD_BYTES)) == flick_decode.PIPE_AHEAD_BYTES
    finally:
        reader.close()
        os.close(writer)


def test_ffmpeg_writes_its_frames_into_the_pipe_that_runs_far_ahead_and_genau_reads_them_to_the_end(monkeypatch):
    def ffmpeg_writing(cmd, *, stdout, stderr, **_kw):
        os.write(stdout, _frame_bytes(10))
        return SimpleNamespace(cmd=cmd, stderr=stderr)

    monkeypatch.setattr(flick_decode.subprocess, "Popen", ffmpeg_writing)

    proc, frames_stream = flick_decode._start_ffmpeg(["ffmpeg"])
    try:
        assert frames_stream.readall() == _frame_bytes(10)
        assert proc.stderr == flick_decode.subprocess.PIPE
    finally:
        frames_stream.close()


def test_an_ffmpeg_that_cannot_start_leaves_no_pipe_open(monkeypatch):
    pipes = []

    def remembered_pipe():
        pipes.append(real_pipe())
        return pipes[-1]

    def no_ffmpeg(*_args, **_kw):
        raise FileNotFoundError("ffmpeg is not installed")

    real_pipe = flick_decode._pipe_far_ahead
    monkeypatch.setattr(flick_decode, "_pipe_far_ahead", remembered_pipe)
    monkeypatch.setattr(flick_decode.subprocess, "Popen", no_ffmpeg)

    with pytest.raises(FileNotFoundError):
        flick_decode._start_ffmpeg(["ffmpeg"])

    reader, writer = pipes[0]
    assert reader.closed
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.close(writer)


def test_a_pipe_windows_will_not_make_is_refused_out_loud():
    refusing = SimpleNamespace(CreatePipe=lambda *_args: 0)

    with pytest.raises(OSError, match="WinError"):
        flick_decode._pipe_far_ahead(refusing)


@pytest.mark.parametrize(("said", "frames_per_second"), [
    ("30000/1001\n", 30000 / 1001),
    ("24/1\n", 24.0),
    ("25\n", 25.0),
])
def test_a_flick_s_frame_rate_is_read_from_its_video_stream(answering, said, frames_per_second):
    answering({"stream=avg_frame_rate": said.strip()})

    assert flick_decode.read_frames_per_second(Path("scene one.mp4")) == pytest.approx(
        frames_per_second)


def _too_big_to_hold_whole(monkeypatch, answering, frames: int, counted: str | None = None,
                           frame_size: str = "8,4") -> list[list[str]]:
    big, small = (8, 4), (4, 2)
    commands: list[list[str]] = []
    answering({GEOMETRY: frame_size, "stream=nb_frames": counted or str(frames),
               "stream=avg_frame_rate": "2/1", "format=duration": str(frames / 2)})

    def decode(cmd):
        commands.append(cmd)
        width, height = small if any("scale=4:2" in arg for arg in cmd) else big
        process = _FakeFfmpeg(bytes([7]) * (width * height * 3 * frames))
        return process, process.stdout

    monkeypatch.setattr(flick_decode, "_start_ffmpeg", decode)
    monkeypatch.setattr(flick_decode, "FRAMES_PER_READ", 1)
    monkeypatch.setattr(flick_decode, "FLICK_BYTES", 100)
    return commands


def test_a_flick_too_big_to_hold_whole_is_decoded_again_at_the_largest_size_that_fits(monkeypatch, answering):
    commands = _too_big_to_hold_whole(monkeypatch, answering, frames=4)

    frames = load_flick_frames(Path("scene one.mp4"))

    assert [frame.shape for frame in frames] == [(2, 4, 3)] * 4
    assert "scale=4:2" in commands[-1]


def test_a_too_big_flick_whose_container_does_not_count_its_frames_is_sized_from_its_length(monkeypatch, answering):
    _too_big_to_hold_whole(monkeypatch, answering, frames=4, counted="N/A")

    frames = load_flick_frames(Path("scene one.mkv"))

    assert [frame.shape for frame in frames] == [(2, 4, 3)] * 4


def test_a_flick_still_too_big_at_the_size_that_should_fit_is_refused_and_its_decode_ended(monkeypatch, answering):
    commands = _too_big_to_hold_whole(monkeypatch, answering, frames=4)
    monkeypatch.setattr(flick_decode, "_largest_size_that_fits", lambda *_size: (8, 4))

    with pytest.raises(flick_decode.TooBigToHoldWhole):
        load_flick_frames(Path("scene one.mp4"))

    assert len(commands) == 2


@pytest.mark.parametrize(("longest_side", "shape", "scaled"), [
    (4, (2, 4, 3), True), (8, (4, 8, 3), False), (20, (4, 8, 3), False)])
def test_a_flick_drawn_small_is_decoded_no_larger_than_it_is_drawn(
        monkeypatch, answering, longest_side, shape, scaled):
    commands = _too_big_to_hold_whole(monkeypatch, answering, frames=1)

    frames = load_flick_frames(Path("scene one.mp4"), longest_side=longest_side)

    assert ([frame.shape for frame in frames], ["scale=4:2" in command for command in commands]) == (
        [shape], [scaled])


def test_a_too_big_flick_with_black_margins_is_shrunk_from_the_image_inside_them(monkeypatch, answering):
    commands = _too_big_to_hold_whole(monkeypatch, answering, frames=4, frame_size="16,4")

    frames = load_flick_frames(Path("scene one.mp4"), ShownPart(8, 4, 4, 0))

    assert [frame.shape for frame in frames] == [(2, 4, 3)] * 4
    assert commands[-1][commands[-1].index("-vf") + 1] == "crop=8:4:4:0,scale=4:2"


def test_every_question_asked_about_a_flick_runs_ahead_of_background_work_since_the_flick_is_waited_on(monkeypatch, answering):
    _too_big_to_hold_whole(monkeypatch, answering, frames=4, counted="N/A")
    probes = answering({GEOMETRY: "8,4", "stream=nb_frames": "N/A",
                        "stream=avg_frame_rate": "2/1", "format=duration": "2"})

    load_flick_frames(Path("scene one.mkv"))
    flick_decode.read_frames_per_second(Path("scene one.mkv"))

    lowered = subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.IDLE_PRIORITY_CLASS
    asked = [call.args[0][call.args[0].index("-show_entries") + 1] for call in probes.call_args_list]
    assert {"stream=nb_frames", "format=duration", "stream=avg_frame_rate", GEOMETRY} <= set(asked)
    assert not [call for call in probes.call_args_list if call.kwargs["creationflags"] & lowered]
