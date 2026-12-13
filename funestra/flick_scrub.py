from __future__ import annotations

from .flick_flip import HALF_A_LOOP
from .robot_hand import RobotHandState, phase_for_position_fraction

LOOPS_END = 1.0
FASTEST_LOOPS_PER_S = 6.0


class FlickScrub:
    def __init__(self) -> None:
        self.phase = 0.0
        self.height = 0.0
        self._stood_somewhere = False
        self._height_known = False
        self._followed_at = 0.0

    def stand_at(self, phase: float) -> None:
        self.phase = phase
        self._stood_somewhere = True
        self._height_known = False

    def follow(self, height: float, now: float, *, turns_at: float) -> float:
        if not self._stood_somewhere:
            self.stand_at(height / 2 if turns_at > height else 1.0 - height / 2)
        if self._height_known:
            self._go_forward(height, turns_at, now - self._followed_at)
        self.height, self._height_known, self._followed_at = height, True, now
        return self.phase

    def _go_forward(self, height: float, turns_at: float, over_s: float) -> None:
        to_go, left = abs(turns_at - self.height), abs(turns_at - height)
        if left >= to_go:
            return
        there = self._phase_at_the_turn(upward=turns_at > self.height)
        step = (there - self.phase) * (1.0 - left / to_go)
        phase = self.phase + min(step, FASTEST_LOOPS_PER_S * over_s)
        self.phase = phase - 1.0 if phase > 1.0 else phase

    def _phase_at_the_turn(self, *, upward: bool) -> float:
        if not upward:
            return LOOPS_END
        return LOOPS_END + HALF_A_LOOP if is_on_the_way_down(self.phase) else HALF_A_LOOP


def is_on_the_way_down(phase: float) -> bool:
    return phase > HALF_A_LOOP


def motion_phase_showing(phase: float, hand: RobotHandState) -> float:
    falling = is_on_the_way_down(phase)
    return phase_for_position_fraction(
        2 * (1 - phase) if falling else 2 * phase, shape=hand.shape, rising=not falling)
