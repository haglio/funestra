from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from funestra import hud_row
from funestra.hud_row import (
    DIAL,
    FLICK_TRACK_W,
    GAP,
    LEAST_TRACK,
    MUTE,
    PARTS_Y,
    ROW_H,
    SCRUBBER,
    TIME_TEXT,
    VOLUME,
    RowHud,
    RowPress,
    RowSection,
    moment_under_the_track,
    row_layout,
    row_part,
    time_under,
    turn_to,
    volume_to,
)
from funestra.loop_dial import DIAL_SIZE
from funestra.playhead import PlayheadHud, framed_playhead, time_text_width, video_playhead
from funestra.scrubber_bar import (
    HEATMAP_ALPHA_PRESENT_BUT_UNOBTRUSIVE_UNDER_THE_VIDEO,
    RED,
    SCRUBBER_HEIGHT,
    YELLOW,
)
from funestra.volume import (
    MAX_VOLUME,
    MIN_VOLUME,
    PAD,
    PLACE_W,
    SPEAKER_W,
    VOLUME_CONTROL_H,
    VOLUME_CONTROL_W,
    VolumeHud,
    volume_control_xy,
)

WIDTH = 400
TIME = PlayheadHud(text="0:04 / 0:10", widest="0:10 / 0:10")
VIDEO = RowHud(position_ms=4_000, duration_ms=10_000, playhead=TIME, volume=VolumeHud(volume=50))
FRAMED = framed_playhead(6, 20, 4_000, 10_000)
FLICK = RowHud(position_ms=4_000, duration_ms=10_000, playhead=FRAMED, loop=(6, 20),
              volume=VolumeHud(volume=50))


def _layout(row: RowHud, width: int = WIDTH, at: tuple[int, int] = (0, 0)):
    return row_layout(row, rect=(*at, width, ROW_H))


class TestHowTheRowIsLaidOut:
    def test_a_videos_row_is_its_time_text_then_the_track_then_the_volume_control(self):
        layout = _layout(VIDEO)

        x, width = layout.time_text
        assert (x, width) == (0, time_text_width(TIME))
        assert layout.dial is None
        assert layout.track == (width + GAP, WIDTH - PLACE_W)

    def test_a_flicks_row_is_its_dial_then_the_time_text_a_videos_row_carries(self):
        layout = _layout(FLICK)

        assert layout.dial == 0
        assert layout.time_text == (DIAL_SIZE + GAP, time_text_width(FRAMED))
        assert layout.track[0] == layout.time_text[0] + layout.time_text[1] + GAP

    def test_a_row_with_nothing_before_its_track_starts_it_at_the_edge(self):
        layout = _layout(RowHud(duration_ms=10_000))

        assert (layout.time_text, layout.dial) == (None, None)
        assert layout.track == (0, WIDTH - PLACE_W)

    def test_a_longer_video_moves_the_track_along_rather_than_the_time_text_over_it(self):
        short = _layout(RowHud(duration_ms=195_000, playhead=video_playhead(0, 195_000, 30)))
        long = _layout(RowHud(duration_ms=7_200_000,
                              playhead=video_playhead(0, 7_200_000, 60)))

        assert long.track[0] > short.track[0]
        assert long.time_text[0] == short.time_text[0] == 0

    def test_a_videos_narrowest_hud_leaves_its_track_no_shorter_than_the_rest_of_its_line(self):
        for row in (VIDEO, RowHud(duration_ms=10_000)):
            layout = _layout(row, width=RowSection.least_width(row))
            track = layout.track[1] - layout.track[0]
            assert track >= layout.width - track

    def test_no_hud_widens_for_a_flicks_track_past_the_room_to_press_it(self):
        widest = RowHud(playhead=framed_playhead(999, 999, 599_000, 599_000), loop=(0, 999))
        layout = _layout(widest, width=RowSection.least_width(widest))

        assert layout.track[1] - layout.track[0] == LEAST_TRACK

    def test_a_flicks_track_stays_short_on_a_wide_hud_and_the_volume_control_keeps_the_end(self):
        layout = _layout(FLICK, width=800)

        assert layout.track[1] - layout.track[0] == FLICK_TRACK_W
        assert volume_control_xy(viewport_w=800, viewport_h=ROW_H, timeline_h=ROW_H)[0] == 800 - VOLUME_CONTROL_W

    def test_the_narrowest_hud_is_one_width_from_one_flick_to_the_next(self):
        def flick(frames: int) -> RowHud:
            return RowHud(position_ms=4_000, duration_ms=10_000, loop=(6, frames),
                          playhead=framed_playhead(6, frames, 4_000, 10_000))

        assert RowSection.least_width(flick(20)) == RowSection.least_width(flick(238))

    def test_the_narrowest_hud_is_one_width_from_one_video_to_the_next(self):
        def video(ms: int) -> RowHud:
            return RowHud(duration_ms=ms, playhead=video_playhead(0, ms, 30))

        assert RowSection.least_width(video(195_000)) == RowSection.least_width(video(2_400_000))


def _painted(row: RowHud, *, width: int = WIDTH, at: tuple[int, int] = (0, 0), heatmap=None):
    layout = _layout(row, width=width, at=at)
    hud = Image.new("RGBA", (at[0] + width + 20, at[1] + ROW_H + 20), (0, 0, 0, 0))
    RowSection().draw(hud, layout, row, heatmap=heatmap)
    return np.asarray(hud), layout


def test_it_draws_everything_inside_the_room_it_was_laid_out_in():
    painted, _ = _painted(FLICK, at=(20, 20))

    inked = np.argwhere(painted[:, :, 3] > 0)
    assert inked.size
    assert inked[:, 0].min() >= 20
    assert inked[:, 0].max() < 20 + ROW_H
    assert inked[:, 1].min() >= 20
    assert inked[:, 1].max() < 20 + WIDTH


def test_it_draws_each_part_where_it_laid_it_out_and_nothing_between_them():
    painted, layout = _painted(FLICK)
    (time_text_x, time_text_w), dial_x = layout.time_text, layout.dial
    track_x0 = layout.track[0]
    middle = PARTS_Y + VOLUME_CONTROL_H // 2

    assert painted[PARTS_Y:PARTS_Y + VOLUME_CONTROL_H, time_text_x:time_text_x + time_text_w, 3].any()
    assert painted[middle, dial_x + DIAL_SIZE // 2, 3] > 0
    assert painted[ROW_H // 2, track_x0 + 5, 3] > 0
    assert painted[middle, dial_x + DIAL_SIZE + GAP // 2, 3] == 0
    assert painted[middle, time_text_x + time_text_w + GAP // 2, 3] == 0


def test_a_flicks_time_text_says_its_frame_and_then_its_time():
    painted, layout = _painted(FLICK)
    time_text_x, time_text_w = layout.time_text
    expected = RowSection()._time_text.bgra(FRAMED)[:, :, [2, 1, 0, 3]]

    drawn = painted[PARTS_Y:PARTS_Y + VOLUME_CONTROL_H, time_text_x:time_text_x + time_text_w].astype(int)
    assert np.abs(drawn - expected).max() <= 1


def test_a_host_with_a_funscript_fills_the_track_with_its_colors():
    row = RowHud(position_ms=0, duration_ms=60_000, playhead=TIME)
    x0, x1 = _layout(row).track
    colors = np.array([(200, 40 + x % 150, 30) for x in range(x1 - x0)], dtype=np.uint8)

    painted, _ = _painted(row, heatmap=colors)

    middle = painted[ROW_H // 2]
    assert middle[x0 + 10:x1 - 10].tolist() == [
        [*color, HEATMAP_ALPHA_PRESENT_BUT_UNOBTRUSIVE_UNDER_THE_VIDEO] for color in colors[10:-10].tolist()]


def test_colors_measured_across_some_other_track_leave_it_plain_since_a_fill_of_the_wrong_length_raises_and_blanks_the_window():
    x0, x1 = _layout(VIDEO).track
    colors = np.array([(200, 40, 30)] * (x1 - x0 + 7), dtype=np.uint8)

    painted, _ = _painted(VIDEO, heatmap=colors)

    assert painted[ROW_H // 2, x0 + 10, :3].tolist() != [200, 40, 30]


def _marks(painted, color) -> list[int]:
    pixels = painted[ROW_H // 2]
    columns = [x for x, pixel in enumerate(pixels.tolist())
               if tuple(pixel[:3]) == tuple(color[:3])]
    marks: list[list[int]] = []
    for x in columns:
        if marks and x == marks[-1][-1] + 1:
            marks[-1].append(x)
        else:
            marks.append([x])
    return [sum(mark) // len(mark) for mark in marks]


def test_a_loop_being_played_shows_its_ends_on_the_track():
    row = RowHud(position_ms=0, duration_ms=60_000, loop_bounds=(15_000, 45_000))

    painted, layout = _painted(row)

    x0, x1 = layout.track
    assert _marks(painted, YELLOW) == [
        pytest.approx(x0 + (x1 - x0) // 4, abs=3),
        pytest.approx(x0 + 3 * (x1 - x0) // 4, abs=3),
    ]


def test_a_loop_still_being_recorded_shows_its_in_point_in_red():
    painted, layout = _painted(RowHud(position_ms=0, duration_ms=60_000, record_in_ms=30_000))

    x0, x1 = layout.track
    assert _marks(painted, RED) == [pytest.approx(x0 + (x1 - x0) // 2, abs=3)]


class TestWhatAPressOnTheRowIsOn:
    LAYOUT = _layout(VIDEO)

    def _part(self, px, py):
        return row_part(px, py, self.LAYOUT)

    def test_the_track_is_the_scrubber(self):
        assert self._part(sum(self.LAYOUT.track) // 2, ROW_H - 4) == SCRUBBER

    def test_the_speaker_mutes_and_the_slider_sets_the_level(self):
        volume_control_x, volume_control_y = volume_control_xy(viewport_w=WIDTH, viewport_h=ROW_H, timeline_h=ROW_H)

        assert self._part(volume_control_x + 4, volume_control_y + VOLUME_CONTROL_H // 2) == MUTE
        assert self._part(volume_control_x + VOLUME_CONTROL_W - 6, volume_control_y + VOLUME_CONTROL_H // 2) == VOLUME

    def test_left_of_the_track_is_the_time_text_which_does_nothing_since_as_a_margin_a_press_there_would_throw_the_item_back_to_its_start(self):
        assert self._part(self.LAYOUT.track[0] - 1, ROW_H // 2) == TIME_TEXT
        assert self._part(self.LAYOUT.time_text[0] + 3, ROW_H // 2) == TIME_TEXT

    def test_above_or_under_the_row_is_on_nothing(self):
        assert self._part(WIDTH // 2, -1) == ""
        assert self._part(WIDTH // 2, ROW_H) == ""

    def test_a_press_along_the_track_names_the_time_under_it(self):
        x0, x1 = self.LAYOUT.track

        assert moment_under_the_track(x0, self.LAYOUT, duration_ms=60_000) == 0
        assert moment_under_the_track(x1, self.LAYOUT, duration_ms=60_000) == 60_000
        assert 29_000 < moment_under_the_track((x0 + x1) // 2, self.LAYOUT, duration_ms=60_000) < 31_000

    def test_a_press_along_the_slider_names_the_level_under_it(self):
        volume_control_x, volume_control_y = volume_control_xy(viewport_w=WIDTH, viewport_h=ROW_H, timeline_h=ROW_H)

        assert volume_to(volume_control_x + SPEAKER_W, volume_control_y, self.LAYOUT) == MIN_VOLUME
        assert volume_to(volume_control_x + VOLUME_CONTROL_W, volume_control_y, self.LAYOUT) == MAX_VOLUME


class TestTheTimeUnderThePointer:
    LAYOUT = _layout(VIDEO)

    def test_each_end_of_the_track_names_that_end_of_the_video_as_the_time_text_writes_it(self):
        x0, x1 = self.LAYOUT.track

        assert time_under(x0, ROW_H - 4, self.LAYOUT, VIDEO) == "0:00"
        assert time_under(x1, ROW_H - 4, self.LAYOUT, VIDEO) == "0:10"

    def test_an_hour_long_video_names_its_hours_as_its_time_text_does(self):
        hour_long = RowHud(duration_ms=3_600_000, playhead=TIME)
        layout = _layout(hour_long)

        assert time_under(layout.track[1], ROW_H - 4, layout, hour_long) == "1:00:00"

    def test_off_the_track_names_no_time(self):
        volume_control_x, volume_control_y = volume_control_xy(viewport_w=WIDTH, viewport_h=ROW_H, timeline_h=ROW_H)

        assert time_under(self.LAYOUT.track[0] - 1, ROW_H // 2, self.LAYOUT, VIDEO) == ""
        assert time_under(volume_control_x + 4, volume_control_y + 4, self.LAYOUT, VIDEO) == ""
        assert time_under(WIDTH // 2, ROW_H, self.LAYOUT, VIDEO) == ""

    def test_past_the_end_of_the_short_track_beside_the_dial_names_no_time(self):
        layout = _layout(FLICK)

        assert time_under(layout.track[1] + 2, ROW_H - 4, layout, FLICK) == ""

    def test_a_row_with_no_length_yet_names_no_time(self):
        unopened = RowHud(duration_ms=0.0)
        layout = _layout(unopened)

        assert time_under(sum(layout.track) // 2, ROW_H - 4, layout, unopened) == ""


class TestWhatAPressOnTheRowAsksFor:
    LAYOUT = _layout(VIDEO, at=(10, 40))
    DURATION_MS = 10_000.0

    def _press(self):
        asked = SimpleNamespace(seeks=[], levels=[], mutes=0)
        press = RowPress(seek=asked.seeks.append, set_volume=asked.levels.append,
                         toggle_mute=lambda: setattr(asked, "mutes", asked.mutes + 1))
        return press, asked

    def _at(self, part: str, along: int = 0) -> tuple[int, int]:
        x, y, width, height = self.LAYOUT.rect
        if part == "track":
            x0, x1 = self.LAYOUT.track
            return x + (along or (x0 + x1) // 2), y + height - 4
        cx, cy = volume_control_xy(viewport_w=width, viewport_h=height, timeline_h=SCRUBBER_HEIGHT)
        across = 4 if part == "speaker" else VOLUME_CONTROL_W - PAD
        return x + cx + across, y + cy + VOLUME_CONTROL_H // 2

    def _squeeze(self, press, point):
        return press.press(*point, layout=self.LAYOUT, duration_ms=self.DURATION_MS)

    def test_a_press_along_the_track_runs_the_clip_there(self):
        press, asked = self._press()

        assert self._squeeze(press, self._at("track")) is True
        assert asked.seeks[-1] == pytest.approx(self.DURATION_MS / 2, abs=200)

    def test_a_press_along_the_slider_sets_the_level(self):
        press, asked = self._press()

        assert self._squeeze(press, self._at("slider")) is True
        assert asked.levels == [100]

    def test_a_press_on_the_speaker_mutes(self):
        press, asked = self._press()

        assert self._squeeze(press, self._at("speaker")) is True
        assert asked.mutes == 1

    def test_a_press_beside_the_row_is_not_taken(self):
        press, asked = self._press()
        x, y, _width, _height = self.LAYOUT.rect

        assert self._squeeze(press, (x - 5, y + 2)) is False
        assert (asked.seeks, asked.levels, asked.mutes) == ([], [], 0)

    def test_a_row_the_hud_never_drew_takes_nothing(self):
        press, _asked = self._press()

        assert press.press(20, 50, layout=None, duration_ms=self.DURATION_MS) is False

    def test_a_drag_along_the_track_keeps_running_the_clip(self):
        press, asked = self._press()
        self._squeeze(press, self._at("track", along=self.LAYOUT.track[0]))

        assert press.drag_to(*self._at("track"), layout=self.LAYOUT,
                             duration_ms=self.DURATION_MS) is True
        assert asked.seeks[-1] == pytest.approx(self.DURATION_MS / 2, abs=200)

    def test_a_drag_across_the_speaker_does_not_flip_the_mute(self):
        press, asked = self._press()
        self._squeeze(press, self._at("slider"))

        press.drag_to(*self._at("speaker"), layout=self.LAYOUT, duration_ms=self.DURATION_MS)

        assert asked.mutes == 0

    def test_a_drag_that_began_elsewhere_is_not_the_rows(self):
        press, asked = self._press()

        assert press.drag_to(*self._at("track"), layout=self.LAYOUT,
                             duration_ms=self.DURATION_MS) is False
        assert asked.seeks == []

    def test_letting_go_ends_the_hold(self):
        press, _asked = self._press()
        self._squeeze(press, self._at("track"))
        assert press.holding is True

        press.release()

        assert press.holding is False


class TestAFlicksDial:
    def _dial_center(self, layout) -> tuple[int, int]:
        return layout.dial + DIAL_SIZE // 2, PARTS_Y + DIAL_SIZE // 2

    def test_a_flicks_row_draws_the_dial_beside_the_track(self):
        painted, layout = _painted(FLICK)
        cx, cy = self._dial_center(layout)

        assert painted[cy, cx, 3] > 0

    def test_the_hand_is_as_far_round_as_the_loops_frames_have_played(self):
        painted, layout = _painted(FLICK)
        cx, cy = self._dial_center(layout)
        ink = painted[:, :, :3].astype(int).sum(axis=2)

        assert ink[cy + 2, cx + 7] > ink[cy - 2, cx - 7] + 150

    def test_a_videos_row_has_no_dial_and_starts_with_its_time_text_instead(self):
        layout = _layout(VIDEO)
        cx, cy = self._dial_center(_layout(FLICK))

        assert layout.dial is None
        assert row_part(cx, cy, layout) == TIME_TEXT

    def test_a_press_on_the_dial_is_on_the_dial_only_where_the_row_has_one(self):
        flick, video = _layout(FLICK), _layout(VIDEO)
        cx, cy = self._dial_center(flick)

        assert row_part(cx, cy, flick) == DIAL
        assert row_part(cx, cy, video) != DIAL

    def test_a_press_round_the_dial_names_the_turn_under_it(self):
        layout = _layout(FLICK)
        cx, cy = self._dial_center(layout)

        assert turn_to(cx, cy - 8, layout) == pytest.approx(0.0, abs=0.02)
        assert turn_to(cx + 8, cy, layout) == pytest.approx(0.25, abs=0.02)
        assert turn_to(cx - 8, cy, layout) == pytest.approx(0.75, abs=0.02)

    def test_a_press_on_the_dial_turns_the_loop_and_a_drag_keeps_turning_it(self):
        layout = _layout(FLICK, at=(10, 40))
        cx, cy = self._dial_center(layout)
        turns: list[float] = []
        press = RowPress(seek_loop=turns.append)

        assert press.press(10 + cx + 8, 40 + cy, layout=layout, duration_ms=10_000.0) is True
        assert press.drag_to(10 + cx, 40 + cy + 8, layout=layout, duration_ms=10_000.0) is True

        assert turns == [pytest.approx(0.25, abs=0.03), pytest.approx(0.5, abs=0.03)]


def test_a_heatmaps_colors_are_made_into_an_array_once_for_all_the_draws_of_it(monkeypatch):
    made: list[int] = []
    real = hud_row.colors_as_an_array
    monkeypatch.setattr(hud_row, "colors_as_an_array",
                        lambda heatmap: made.append(len(heatmap)) or real(heatmap))
    section = RowSection()
    row = RowHud(position_ms=1_000, duration_ms=10_000)
    layout = row_layout(row, rect=(0, 0, 400, ROW_H))
    heatmap = [(200, 40, 40)] * (layout.track[1] - layout.track[0])

    for _ in range(5):
        section.draw(Image.new("RGBA", (400, ROW_H)), layout, row, heatmap=heatmap)

    assert made == [len(heatmap)]
