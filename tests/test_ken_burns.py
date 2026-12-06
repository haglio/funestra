from __future__ import annotations

import itertools
import math
import random

import numpy as np
import pytest
from dealt_moves import CREEP, DRIFT, Deals

from funestra.ken_burns import (
    CLOSEST,
    ZOOMED_IN,
    Fit,
    KenBurns,
    Move,
    Moves,
    View,
    pan,
    zoom_in,
    zoom_out,
)


def assert_view(view: View, zoom: float, x: float, y: float) -> None:
    assert (view.zoom, view.align_x, view.align_y) == pytest.approx((zoom, x, y))


def test_a_zoom_in_starts_on_the_whole_image_and_ends_closer_about_its_spot():
    move = zoom_in(-0.5, 0.25)

    assert_view(move.at(0.0), 1.0, -0.5, 0.25)
    assert_view(move.at(1.0), ZOOMED_IN, -0.5, 0.25)


def test_a_zoom_out_starts_close_about_its_spot_and_ends_on_the_whole_image():
    move = zoom_out(0.75, -1.0)

    assert_view(move.at(0.0), ZOOMED_IN, 0.75, -1.0)
    assert_view(move.at(1.0), 1.0, 0.75, -1.0)


def test_a_pan_holds_the_image_closer_and_crosses_it_to_the_opposite_corner():
    move = pan(1.0, -1.0)

    assert_view(move.at(0.0), ZOOMED_IN, 1.0, -1.0)
    assert_view(move.at(0.5), ZOOMED_IN, 0.0, 0.0)
    assert_view(move.at(1.0), ZOOMED_IN, -1.0, 1.0)


def test_a_move_grows_the_image_by_the_same_factor_in_every_equal_stretch_of_it():
    move = Move(View(zoom=1.0), View(zoom=4.0))

    assert move.at(0.5).zoom == pytest.approx(2.0)


def kind_of(move: Move) -> str:
    if move.start.zoom < move.end.zoom:
        return "in"
    if move.start.zoom > move.end.zoom:
        return "out"
    return "pan"


def dealt(count: int, seed: int = 7) -> list[Move]:
    moves = Moves(random.Random(seed))
    return [moves.deal() for _ in range(count)]


def test_no_two_images_in_a_row_get_the_same_kind_of_move():
    kinds = [kind_of(move) for move in dealt(300)]

    assert all(one != next_one for one, next_one in itertools.pairwise(kinds))
    assert set(kinds) == {"in", "out", "pan"}


def test_an_image_set_off_from_rest_zooms_in_and_the_next_one_moves_another_way():
    moves = Moves(random.Random(7))

    for _ in range(50):
        assert kind_of(moves.from_rest()) == "in"
        assert kind_of(moves.deal()) != "in"


def test_a_zoom_is_about_a_spot_anywhere_in_the_image_not_only_its_middle():
    spots = [(move.start.align_x, move.start.align_y) for move in dealt(300) if kind_of(move) != "pan"]

    assert all(-1.0 <= x <= 1.0 and -1.0 <= y <= 1.0 for x, y in spots)
    assert max(abs(x) for x, _ in spots) > 0.9
    assert max(abs(y) for _, y in spots) > 0.9


def test_a_pan_sets_off_from_a_corner_so_it_crosses_whichever_way_the_image_has_room():
    pans = [move for move in dealt(300) if kind_of(move) == "pan"]

    assert {(move.start.align_x, move.start.align_y) for move in pans} == {
        (-1.0, -1.0), (-1.0, 1.0), (1.0, -1.0), (1.0, 1.0)}


def held_for_clip_seconds(seconds: float = 4.0, *, now_s: float = 100.0, deals: Deals | None = None) -> KenBurns:
    still = KenBurns(deals or Deals(DRIFT))
    still.set_clip_seconds(seconds, now_s=now_s)
    still.new_image(now_s=now_s)
    return still


def assert_along(view: View, move: Move, progress: float) -> None:
    expected = move.at(progress)
    assert_view(view, expected.zoom, expected.align_x, expected.align_y)


def test_an_image_arrives_at_the_start_of_its_move():
    still = held_for_clip_seconds()

    assert_along(still.view(now_s=100.0), DRIFT, 0.0)


def test_halfway_through_the_hold_it_is_halfway_along_its_move():
    still = held_for_clip_seconds()

    assert_along(still.view(now_s=102.0), DRIFT, 0.5)


def test_an_image_with_no_pace_is_held_whole_and_still():
    still = held_for_clip_seconds(0.0)

    assert still.view(now_s=1000.0) == View()


def test_a_frozen_room_holds_the_image_where_its_move_had_got_to():
    still = held_for_clip_seconds()

    still.set_paused(True, now_s=101.0)

    assert_along(still.view(now_s=103.0), DRIFT, 0.25)


def test_the_room_thawing_carries_the_move_on_from_where_it_stopped():
    still = held_for_clip_seconds()
    still.set_paused(True, now_s=101.0)

    still.set_paused(False, now_s=110.0)

    assert_along(still.view(now_s=111.0), DRIFT, 0.5)


def test_turning_the_pace_up_slows_the_move_instead_of_jumping_it_on():
    still = held_for_clip_seconds()

    still.set_clip_seconds(8.0, now_s=102.0)

    assert_along(still.view(now_s=102.0), DRIFT, 0.5)
    assert_along(still.view(now_s=104.0), DRIFT, 0.75)


def test_a_room_told_again_that_it_is_frozen_holds_the_image_from_the_first_time():
    still = held_for_clip_seconds()
    still.set_paused(True, now_s=101.0)

    still.set_paused(True, now_s=103.0)

    assert_along(still.view(now_s=107.0), DRIFT, 0.25)


def test_an_image_stepped_to_while_the_room_is_frozen_waits_at_the_start_of_its_move():
    still = held_for_clip_seconds()
    still.set_paused(True, now_s=101.0)

    still.new_image(now_s=106.0)

    assert_along(still.view(now_s=108.0), DRIFT, 0.0)
    still.set_paused(False, now_s=110.0)
    assert_along(still.view(now_s=111.0), DRIFT, 0.25)


def test_holding_a_moving_image_keeps_it_where_its_move_had_got_to():
    still = held_for_clip_seconds()

    still.set_clip_seconds(0.0, now_s=102.0)

    assert_along(still.view(now_s=110.0), DRIFT, 0.5)


def test_letting_a_held_image_go_carries_its_move_on_from_there():
    still = held_for_clip_seconds()
    still.set_clip_seconds(0.0, now_s=102.0)

    still.set_clip_seconds(4.0, now_s=110.0)

    assert_along(still.view(now_s=111.0), DRIFT, 0.75)


def test_an_image_held_since_it_came_up_sets_off_zooming_in_from_the_whole_image():
    still = held_for_clip_seconds(0.0, deals=Deals(DRIFT, from_rest=CREEP))

    still.set_clip_seconds(4.0, now_s=110.0)

    assert_along(still.view(now_s=110.0), CREEP, 0.0)
    assert_along(still.view(now_s=112.0), CREEP, 0.5)


def test_a_new_image_is_dealt_its_own_move_from_the_start():
    deals = Deals(DRIFT)
    still = held_for_clip_seconds(deals=deals)

    still.new_image(now_s=102.0)

    assert_along(still.view(now_s=102.0), DRIFT, 0.0)
    assert deals.dealt == 2


def test_an_image_whose_hold_has_run_out_waits_at_the_end_of_its_move_for_the_next():
    still = held_for_clip_seconds()

    assert_along(still.view(now_s=104.05), DRIFT, 1.0)


def test_an_image_has_run_out_once_its_pace_has_gone_by():
    still = held_for_clip_seconds()

    assert (still.ran_out(now_s=103.9), still.ran_out(now_s=104.0)) == (False, True)


def test_a_held_image_never_runs_out():
    assert held_for_clip_seconds(0.0).ran_out(now_s=1000.0) is False


def test_a_locked_image_never_runs_out():
    still = held_for_clip_seconds()

    still.set_looping(True, now_s=100.0)

    assert still.ran_out(now_s=1000.0) is False


def test_a_locked_image_makes_the_next_move_dealt_each_time_it_comes_round():
    still = held_for_clip_seconds(deals=Deals(DRIFT, CREEP))

    still.set_looping(True, now_s=100.0)

    assert_along(still.view(now_s=106.0), CREEP, 0.5)


def test_a_locked_image_keeps_one_move_the_whole_way_round():
    still = held_for_clip_seconds(deals=Deals(DRIFT, CREEP, DRIFT))
    still.set_looping(True, now_s=100.0)

    views = [still.view(now_s=now) for now in (105.0, 106.0, 107.0)]

    for view, progress in zip(views, (0.25, 0.5, 0.75), strict=True):
        assert_along(view, CREEP, progress)


def test_a_locked_image_counts_its_rounds_from_when_it_came_up():
    still = held_for_clip_seconds(deals=Deals(DRIFT, CREEP))
    still.set_looping(True, now_s=100.0)

    assert_along(still.view(now_s=113.0), CREEP, 0.25)


def test_an_image_let_go_of_its_lock_finishes_the_round_it_is_in():
    still = held_for_clip_seconds(deals=Deals(DRIFT, CREEP))
    still.set_looping(True, now_s=100.0)

    still.set_looping(False, now_s=104.5)

    assert_along(still.view(now_s=106.0), CREEP, 0.5)
    assert_along(still.view(now_s=109.0), CREEP, 1.0)


def test_an_image_sent_back_along_its_hold_is_drawn_back_along_its_move():
    still = held_for_clip_seconds()

    still.seek(0.25, now_s=103.0)

    assert_along(still.view(now_s=103.0), DRIFT, 0.25)
    assert still.progress(now_s=104.0) == pytest.approx(0.5)


def test_a_locked_image_sent_back_in_a_later_round_keeps_that_rounds_move():
    still = held_for_clip_seconds(deals=Deals(DRIFT, CREEP))
    still.set_looping(True, now_s=100.0)

    still.seek(0.25, now_s=106.0)

    assert_along(still.view(now_s=106.0), CREEP, 0.25)


def test_a_held_image_sent_along_its_hold_stays_where_it_was_held():
    still = held_for_clip_seconds()
    still.set_clip_seconds(0.0, now_s=102.0)

    still.seek(0.75, now_s=103.0)

    assert_along(still.view(now_s=110.0), DRIFT, 0.5)


def test_a_frozen_image_sent_back_waits_there_until_the_room_thaws():
    still = held_for_clip_seconds()
    still.set_paused(True, now_s=103.0)

    still.seek(0.25, now_s=104.0)

    assert_along(still.view(now_s=108.0), DRIFT, 0.25)
    still.set_paused(False, now_s=108.0)
    assert_along(still.view(now_s=109.0), DRIFT, 0.5)


WIDE = (1920, 1080)


def test_the_whole_image_reaches_mpv_unzoomed_and_centered():
    assert View().placement() == (0.0, 0.0, 0.0)


def test_a_view_reaches_mpv_as_its_zoom_and_how_far_it_leans_each_way():
    assert View(ZOOMED_IN, 1.0, -0.5).placement() == (math.log2(ZOOMED_IN), 1.0, -0.5)


# Mirrors mpv's video/out/aspect.c (aspect_calc_panscan and src_dst_split_scaling, as of
# v0.41.0-724-g71ebd0840) in single precision, truncated to whole pixels, with video-recenter on as
# mpv_engine's shared options set it: the `align = 0.0` branch below is that option.
F32 = np.float32


def mpv_fitted(viewport: tuple[int, int], shown: tuple[int, int]) -> tuple[int, int]:
    (viewport_w, viewport_h), (shown_w, shown_h) = viewport, shown
    width, height = viewport_w, int(F32(viewport_w) / F32(shown_w) * F32(shown_h))
    if height > viewport_h or height < shown_h:
        narrower = int(F32(viewport_h) / F32(shown_h) * F32(shown_w))
        if narrower <= viewport_w:
            width, height = narrower, viewport_h
    return width, height


def mpv_span(viewport: int, fitted: int, video_zoom: float, align: float) -> tuple[int, int]:
    scaled = max(int(F32(fitted) * F32(2.0) ** F32(video_zoom)), 1)
    if viewport >= scaled:
        align = 0.0
    start = int(F32(viewport - scaled) * ((F32(align) + F32(1.0)) / F32(2.0)))
    return start, start + scaled


def drawn(viewport: tuple[int, int], shown: tuple[int, int], view: View) -> list[tuple[int, int, int]]:
    video_zoom, *aligns = view.placement()
    return [(side, *mpv_span(side, fitted, video_zoom, align))
            for side, fitted, align in zip(viewport, mpv_fitted(viewport, shown), aligns, strict=True)]


SHAPES = [(1920, 1080), (832, 1216), (3000, 1000), (1024, 1024)]
CORNERS = [(-1.0, -1.0), (-1.0, 1.0), (1.0, -1.0), (1.0, 1.0)]


@pytest.mark.parametrize("shown", SHAPES)
@pytest.mark.parametrize("corner", CORNERS)
@pytest.mark.parametrize("zoom", [1.01, ZOOMED_IN, 3.0, 8.0])
def test_no_view_draws_an_edge_of_the_image_inside_the_window(shown, corner, zoom):
    centered = drawn(WIDE, shown, View(zoom))

    for (viewport, start, end), (_, centered_start, _) in zip(
            drawn(WIDE, shown, View(zoom, *corner)), centered, strict=True):
        if start > 0 or end < viewport:
            assert start == centered_start


@pytest.mark.parametrize("shown", SHAPES)
@pytest.mark.parametrize("corner", CORNERS)
def test_a_view_at_the_end_of_its_reach_brings_the_images_edge_up_to_the_windows(shown, corner):
    for viewport, start, end in drawn(WIDE, shown, View(8.0, *corner)):
        assert start <= 0
        assert end >= viewport
        assert min(-start, end - viewport) == 0


def test_an_image_held_for_less_than_its_pace_runs_out_then_on_the_move_of_the_whole_pace():
    still = held_for_clip_seconds()

    still.hold_for(2.0)

    assert (still.ran_out(now_s=101.9), still.ran_out(now_s=102.0)) == (False, True)
    assert_along(still.view(now_s=101.0), DRIFT, 0.25)


def test_a_new_image_holds_for_its_whole_pace_again():
    still = held_for_clip_seconds()
    still.hold_for(2.0)

    still.new_image(now_s=103.0)

    assert (still.holds_for_s, still.ran_out(now_s=106.9)) == (4.0, False)


def test_a_locked_image_held_for_less_than_its_pace_still_never_runs_out():
    still = held_for_clip_seconds()
    still.hold_for(2.0)

    still.set_looping(True, now_s=100.0)

    assert still.ran_out(now_s=103.0) is False


def part_drawn(viewport, shown, view: View, part):
    x0, y0, x1, y1 = part
    return [(side, start + low * (end - start), start + high * (end - start))
            for (side, start, end), (low, high) in zip(
                drawn(viewport, shown, view), ((x0, x1), (y0, y1)), strict=True)]


def test_a_close_up_fits_its_place_in_the_window_and_puts_it_in_the_middle():
    part = (0.25, 0.25, 0.75, 0.75)

    for viewport, start, end in part_drawn(WIDE, WIDE, Fit(WIDE, WIDE).framing(part), part):
        assert start == pytest.approx(0, abs=2)
        assert end == pytest.approx(viewport, abs=2)


@pytest.mark.parametrize("shown", SHAPES)
@pytest.mark.parametrize("part", [(0.75, 0.0, 1.0, 0.25), (0.0, 0.8, 0.3, 1.0), (0.4, 0.3, 0.6, 0.5)])
def test_a_place_anywhere_in_the_image_is_drawn_whole_inside_the_window(shown, part):
    for viewport, start, end in part_drawn(WIDE, shown, Fit(WIDE, shown).framing(part), part):
        assert start >= -1
        assert end <= viewport + 1


def test_a_close_up_on_a_sliver_comes_no_closer_than_any_close_up_comes():
    assert Fit(WIDE, WIDE).framing((0.5, 0.2, 0.5, 0.3)).zoom == CLOSEST


def test_a_place_reaching_past_the_image_is_framed_by_what_of_it_lies_inside():
    fit = Fit(WIDE, WIDE)

    assert fit.framing((-0.5, 0.25, 0.5, 0.75)) == fit.framing((0.0, 0.25, 0.5, 0.75))


def test_a_close_up_before_the_window_is_known_frames_as_if_it_had_the_images_shape():
    part = (0.0, 0.0, 0.5, 0.5)

    assert Fit((0, 0), WIDE).framing(part) == Fit(WIDE, WIDE).framing(part)


def test_a_close_up_on_an_image_laid_out_in_tiles_frames_the_middle_tile():
    strip = (1920, 1080)

    assert Fit(WIDE, strip, tiles=3).framing((0.25, 0.25, 0.75, 0.75)) == Fit(
        WIDE, strip).framing((1.25 / 3, 0.25, 1.75 / 3, 0.75))


FACE = (0.4, 0.1, 0.6, 0.3)
HAND = (0.1, 0.6, 0.3, 0.8)


def locked_with_places(*places, deals: Deals | None = None) -> KenBurns:
    still = held_for_clip_seconds(deals=deals)
    still.set_points_of_interest(places, now_s=100.0)
    still.set_looping(True, now_s=100.0)
    return still


def test_a_locked_image_comes_round_to_whichever_stop_its_moves_pick():
    deals = Deals(DRIFT, CREEP, stops=(HAND, None, FACE))
    still = locked_with_places(FACE, HAND, deals=deals)
    framed = Fit((0, 0), (0, 0)).framing

    views = [still.view(now_s=now) for now in (104.0, 108.0, 112.0)]

    assert views == [framed(HAND), CREEP.at(0.0), framed(FACE)]


def test_places_that_arrive_partway_round_are_the_ones_the_next_round_picks_among():
    deals = Deals(DRIFT, stops=(FACE, HAND))
    still = locked_with_places(FACE, HAND, deals=deals)
    still.view(now_s=104.0)

    still.set_points_of_interest((HAND,), now_s=105.0)
    still.view(now_s=108.0)

    assert deals.offered[-1] == (HAND,)


def test_a_new_image_starts_its_round_of_places_on_the_whole_image():
    deals = Deals(DRIFT, CREEP)
    still = locked_with_places(FACE, deals=deals)
    still.view(now_s=104.0)

    still.new_image(now_s=105.0)

    assert still.view(now_s=105.0) == CREEP.at(0.0)
    assert still.view(now_s=109.0) == Fit((0, 0), (0, 0)).framing(FACE)


def test_an_image_let_go_of_its_lock_makes_its_ordinary_move_and_no_close_up():
    deals = Deals(DRIFT)
    still = held_for_clip_seconds(deals=deals)

    still.set_points_of_interest((FACE,), now_s=100.0)

    assert_along(still.view(now_s=102.0), DRIFT, 0.5)
    assert deals.closed_up_on == []


def test_a_close_up_is_framed_for_the_window_the_image_is_in_when_it_comes_round():
    viewport = Fit(WIDE, (832, 1216))
    still = KenBurns(Deals(DRIFT), fit=lambda: viewport)
    still.set_clip_seconds(4.0, now_s=100.0)
    still.new_image(now_s=100.0)
    still.set_points_of_interest((FACE,), now_s=100.0)
    still.set_looping(True, now_s=100.0)

    assert still.view(now_s=104.0) == viewport.framing(FACE)


PLACE = (0.2, 0.4, 0.6, 0.6)
SQUARE = Fit((1000, 1000), (1000, 1000))


def closed_up(count: int, seed: int = 7) -> list[Move]:
    moves = Moves(random.Random(seed))
    return [moves.close_up(SQUARE.framing, PLACE) for _ in range(count)]


def image_edges_in_a_square_window(view: View) -> tuple[float, float]:
    return (view.align_x + 1.0) / 2.0 * (1.0 - view.zoom), (view.align_y + 1.0) / 2.0 * (1.0 - view.zoom)


def test_no_close_up_makes_the_kind_of_move_the_round_before_it_made():
    moves = Moves(random.Random(7))
    dealt_in_turn = [moves.close_up(SQUARE.framing, PLACE) if turn % 3 else moves.deal()
                     for turn in range(300)]

    kinds = [kind_of(move) for move in dealt_in_turn]

    assert all(one != next_one for one, next_one in itertools.pairwise(kinds))


def test_a_close_up_zooms_from_its_places_framing_by_the_ordinary_zoom():
    zooms = [move for move in closed_up(300) if kind_of(move) != "pan"]

    for move in zooms:
        whole, nearer = (move.start, move.end) if kind_of(move) == "in" else (move.end, move.start)
        assert whole == SQUARE.framing(PLACE)
        assert nearer.zoom == pytest.approx(whole.zoom * ZOOMED_IN)
    assert {kind_of(move) for move in zooms} == {"in", "out"}


def test_a_close_up_pan_moves_the_image_across_the_window_as_far_as_a_pan_of_the_whole_image():
    whole = pan(1.0, 1.0)
    whole_shift = [abs(after - before) for before, after in zip(
        image_edges_in_a_square_window(whole.start), image_edges_in_a_square_window(whole.end), strict=True)]
    pans = [move for move in closed_up(300) if kind_of(move) == "pan"]

    for move in pans:
        shift = [abs(after - before) for before, after in zip(
            image_edges_in_a_square_window(move.start), image_edges_in_a_square_window(move.end), strict=True)]
        assert shift == pytest.approx(whole_shift)
    assert pans


def test_a_close_up_framed_at_the_closest_zoom_still_zooms_as_far_as_the_whole_image_does():
    viewport = Fit((1000, 1000), (1000, 1000))
    moves = Moves(random.Random(7))
    speck = (0.5, 0.5, 0.52, 0.52)

    zooms = [move for move in (moves.close_up(viewport.framing, speck) for _ in range(30))
             if move.start.zoom != move.end.zoom]

    assert zooms
    for move in zooms:
        assert max(move.start.zoom, move.end.zoom) / min(move.start.zoom, move.end.zoom) == pytest.approx(
            ZOOMED_IN)


def test_the_whole_image_comes_round_as_often_as_all_the_places_together():
    moves = Moves(random.Random(7))
    places = (FACE, HAND, PLACE)

    stops = [moves.stop_among(places) for _ in range(6000)]

    assert stops.count(None) / len(stops) == pytest.approx(1 / 2, abs=0.03)
    for place in places:
        assert stops.count(place) / len(stops) == pytest.approx(1 / 6, abs=0.03)


def test_stepping_on_goes_from_the_whole_image_to_each_place_in_turn_and_round_to_it_again():
    still = held_for_clip_seconds(deals=Deals(DRIFT, CREEP))
    still.set_points_of_interest((FACE, HAND), now_s=100.0)
    framed = Fit((0, 0), (0, 0)).framing

    views = []
    for _ in range(3):
        still.step_fix(1, now_s=101.0)
        views.append(still.view(now_s=101.0))

    assert views == [framed(FACE), framed(HAND), CREEP.at(0.25)]


def test_an_image_with_no_places_keeps_its_move_when_stepped():
    still = held_for_clip_seconds(deals=Deals(DRIFT, CREEP))

    still.step_fix(1, now_s=101.0)

    assert_along(still.view(now_s=101.0), DRIFT, 0.25)


def test_stepping_back_from_the_whole_image_goes_to_its_last_place():
    still = held_for_clip_seconds(deals=Deals(DRIFT))
    still.set_points_of_interest((FACE, HAND), now_s=100.0)

    still.step_fix(-1, now_s=101.0)

    assert still.view(now_s=101.0) == Fit((0, 0), (0, 0)).framing(HAND)


def test_stepping_on_goes_to_the_place_after_the_one_the_round_picked():
    still = locked_with_places(FACE, HAND, PLACE, deals=Deals(DRIFT, stops=(HAND,)))
    still.view(now_s=104.0)

    still.step_fix(1, now_s=105.0)

    assert still.view(now_s=105.0) == Fit((0, 0), (0, 0)).framing(PLACE)


def test_a_locked_image_stepped_to_a_place_comes_round_to_that_place_again_and_again():
    deals = Deals(DRIFT, CREEP, stops=(None,))
    still = locked_with_places(FACE, HAND, deals=deals)

    still.step_fix(1, now_s=101.0)

    framed = Fit((0, 0), (0, 0)).framing(FACE)
    assert [still.view(now_s=now) for now in (104.0, 108.0)] == [framed, framed]
    assert deals.offered == []


def test_a_locked_image_stepped_to_the_whole_image_comes_round_to_the_whole_image_again():
    deals = Deals(DRIFT, CREEP, stops=(FACE,))
    still = locked_with_places(FACE, deals=deals)
    still.step_fix(1, now_s=101.0)

    still.step_fix(1, now_s=102.0)

    assert (still.view(now_s=104.0), deals.offered) == (CREEP.at(0.0), [])


def test_a_new_image_goes_back_to_picking_its_stops():
    deals = Deals(DRIFT, CREEP, stops=(HAND,))
    still = locked_with_places(FACE, HAND, deals=deals)
    still.step_fix(1, now_s=101.0)

    still.new_image(now_s=102.0)

    assert still.view(now_s=106.0) == Fit((0, 0), (0, 0)).framing(HAND)


def test_a_step_leaves_the_image_its_time_so_an_unlocked_one_moves_on_when_it_would_have():
    still = held_for_clip_seconds(deals=Deals(DRIFT))
    still.set_points_of_interest((FACE,), now_s=100.0)

    still.step_fix(1, now_s=103.0)

    assert (still.progress(now_s=103.0), still.ran_out(now_s=103.9), still.ran_out(now_s=104.0)) == (
        0.75, False, True)


def test_a_kept_place_that_leaves_the_image_hands_the_round_back_to_picking():
    deals = Deals(DRIFT, CREEP, stops=(FACE,))
    still = locked_with_places(FACE, HAND, deals=deals)
    still.step_fix(-1, now_s=101.0)

    still.set_points_of_interest((FACE,), now_s=102.0)

    assert (still.view(now_s=104.0), deals.offered) == (Fit((0, 0), (0, 0)).framing(FACE), [(FACE,)])
