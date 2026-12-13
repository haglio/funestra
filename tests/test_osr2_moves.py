from __future__ import annotations

from functools import partial

import pytest

from funestra.funscript import HANDOFF_RAMP_MS
from funestra.osr2_moves import Osr2Moves
from funestra.robot_hand import FULL_INTENSITY, travel_cap
from funestra.tcode import POSITION_MAX, send_move
from funestra.testing import FakeOsr2


def _moves_of(osr2: FakeOsr2) -> Osr2Moves:
    return Osr2Moves(partial(send_move, osr2))


def _standing_at(position: int, osr2: FakeOsr2 | None = None) -> Osr2Moves:
    moves = _moves_of(osr2 or FakeOsr2())
    moves.send(position, 100, 0.0)
    return moves


def _ms_for(travel: float, max_intensity: int) -> float:
    return travel * 1000 / travel_cap(max_intensity)


def test_a_move_is_given_the_time_its_distance_takes_at_the_max_intensity():
    moves = _standing_at(0)

    assert moves.ms_to_reach(POSITION_MAX // 2, 1.0, 37) == pytest.approx(_ms_for(50, 37), abs=1)


def test_part_way_through_a_move_the_distance_is_counted_from_where_the_osr2_has_got_to():
    moves = _standing_at(0)
    moves.send(POSITION_MAX, 1000, 1.0)

    assert moves.ms_to_reach(0, 1.25, 37) == pytest.approx(_ms_for(25, 37), abs=1)


def test_where_the_osr2_stands_is_unknown_until_it_is_sent_somewhere_so_the_far_end_is_allowed_for():
    assert _moves_of(FakeOsr2()).ms_to_reach(0, 0.0, 37) == pytest.approx(_ms_for(100, 37), abs=1)


def test_a_command_that_never_went_out_leaves_the_osr2_where_another_sender_may_have_put_it():
    osr2 = FakeOsr2()
    moves = _standing_at(0, osr2)
    osr2.hears = False

    moves.send(0, 100, 1.0)

    assert moves.ms_to_reach(0, 2.0, 37) == pytest.approx(_ms_for(100, 37), abs=1)


def test_full_max_intensity_asks_for_no_time_at_all():
    assert _moves_of(FakeOsr2()).ms_to_reach(0, 0.0, FULL_INTENSITY) == 0


@pytest.mark.parametrize("max_intensity", [0, 1])
def test_near_zero_max_intensity_the_osr2_still_gets_where_it_is_going_in_the_time_of_a_climb(
        max_intensity):
    moves = _standing_at(POSITION_MAX)

    assert moves.ms_to_reach(0, 1.0, max_intensity) == HANDOFF_RAMP_MS


def test_a_sender_may_count_its_travel_in_its_own_units():
    moves = Osr2Moves(lambda _position, _interval_ms: True, full_travel=100)

    assert moves.ms_to_reach(0, 0.0, 37) == pytest.approx(_ms_for(100, 37), abs=1)


def test_a_motion_that_has_been_caught_up_with_is_held_back_no_more_until_the_next_one():
    moves = _standing_at(0)

    assert moves.ms_to_catch_up(0, 1.0, 37, tick_ms=33) == 0
    assert moves.ms_to_catch_up(POSITION_MAX, 1.0, 37, tick_ms=33) == 0
    moves.set_off_for_a_motion()
    assert moves.ms_to_catch_up(POSITION_MAX, 1.0, 37, tick_ms=33) == pytest.approx(
        _ms_for(100, 37), abs=1)
