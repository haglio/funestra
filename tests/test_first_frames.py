from __future__ import annotations

from pathlib import Path

import numpy as np

from funestra.first_frames import first_frame_of, first_frame_thumbnail


def _video(path: Path, color: tuple[int, int, int], *, frames: int = 3) -> Path:
    import cv2  # noqa: PLC0415

    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 36))
    for _frame in range(frames):
        writer.write(np.full((36, 64, 3), color[::-1], dtype=np.uint8))
    writer.release()
    return path


def test_the_first_frame_of_a_video_is_its_opening_picture(tmp_path: Path):
    video = _video(tmp_path / "made up.avi", (200, 30, 30))

    frame = first_frame_of(video)

    assert frame.size == (64, 36)
    red, green, _blue = frame.getpixel((32, 18))
    assert red > 150 > green


def test_a_file_that_is_no_video_has_no_first_frame(tmp_path: Path):
    unplayable = tmp_path / "not a video.mp4"
    unplayable.write_bytes(b"nothing here")

    assert first_frame_of(unplayable) is None


def test_a_thumbnail_is_made_once_and_found_again_by_the_same_video(tmp_path: Path):
    video = _video(tmp_path / "made up.avi", (30, 200, 30))
    made: list[Path] = []

    def grab(path: Path):
        made.append(path)
        return first_frame_of(path)

    first = first_frame_thumbnail(video, tmp_path / "thumbs", height=18, grab=grab)
    again = first_frame_thumbnail(video, tmp_path / "thumbs", height=18, grab=grab)

    assert first == again
    assert first.exists()
    assert made == [video]


def test_a_video_with_no_first_frame_gets_no_thumbnail(tmp_path: Path):
    unplayable = tmp_path / "not a video.mp4"
    unplayable.write_bytes(b"nothing here")

    assert first_frame_thumbnail(unplayable, tmp_path / "thumbs", height=18) is None
