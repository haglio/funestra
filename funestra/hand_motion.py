from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from . import learned_motion
from .learned_motion import LearnedMotionState
from .robot_hand import (
    RobotHandState,
    TraceSpan,
    Waveform,
    trace_window,
    travel_of,
)


class Way(Protocol):
    @property
    def in_play(self) -> bool: ...

    def tick(self, hand: RobotHandState, now: float, *, start_fraction: float) -> None: ...

    def height(self, hand: RobotHandState, phase: float, lead_s: float) -> float: ...

    def turns_at(self, hand: RobotHandState, phase: float) -> float: ...

    def trace(self, hand: RobotHandState, span: TraceSpan) -> tuple[list[float], float]: ...

    def rest_at_floor(self) -> None: ...


class TheBars:
    in_play = True

    def tick(self, hand: RobotHandState, now: float, *, start_fraction: float) -> None:
        pass

    def height(self, hand: RobotHandState, phase: float, lead_s: float) -> float:
        return 100.0 * Waveform.of(hand).height_at(phase + lead_s * hand.bpm / 60.0)

    def turns_at(self, hand: RobotHandState, phase: float) -> float:
        low, high = travel_of(hand)
        return high if Waveform.of(hand).is_rising_at(phase) else low

    def trace(self, hand: RobotHandState, span: TraceSpan) -> tuple[list[float], float]:
        return trace_window(Waveform.of(hand), span)

    def rest_at_floor(self) -> None:
        pass


class AtHome:
    def height(self, hand: RobotHandState, phase: float, lead_s: float) -> float:
        return 0.0

    def turns_at(self, hand: RobotHandState, phase: float) -> float:
        return 0.0

    def trace(self, hand: RobotHandState, span: TraceSpan) -> tuple[list[float], float]:
        return [0.0] * (span.samples + 1), 0.0


_AT_HOME = AtHome()


class Learned:
    def __init__(self, state: LearnedMotionState | None) -> None:
        self._state = state

    @property
    def in_play(self) -> bool:
        return self._state is not None and self._state.active and self._state.has_begun

    def tick(self, hand: RobotHandState, now: float, *, start_fraction: float) -> None:
        if self._state is not None:
            learned_motion.tick_learned_motion(
                hand, self._state, now, start_fraction=start_fraction)

    def height(self, hand: RobotHandState, phase: float, lead_s: float) -> float:
        return learned_motion.position(self._state, hand, lead_s)

    def turns_at(self, hand: RobotHandState, phase: float) -> float:
        return learned_motion.turns_at(self._state, hand)

    def trace(self, hand: RobotHandState, span: TraceSpan) -> tuple[list[float], float]:
        return learned_motion.trace_window(self._state, hand, span.samples, span.span_s)

    def rest_at_floor(self) -> None:
        if self._state is not None:
            learned_motion.rest_at_floor(self._state)


def choose_human_inspired(hand: RobotHandState, learned: LearnedMotionState) -> None:
    hand.off = False
    learned_motion.enable_learned_motion(learned)


def choose_the_waveform(hand: RobotHandState, learned: LearnedMotionState) -> None:
    hand.off = False
    learned_motion.disable_learned_motion(learned)


def turn_the_robot_hand_off(hand: RobotHandState, learned: LearnedMotionState) -> None:
    learned_motion.disable_learned_motion(learned)
    hand.off = True


def ways_the_hand_moves(learned: LearnedMotionState | None) -> tuple[Way, ...]:
    return (
        Learned(learned),
        TheBars(),
    )


class HandMotion:
    def __init__(self, hand: RobotHandState | None, ways: Sequence[Way]) -> None:
        self._hand = RobotHandState() if hand is None else hand
        self._ways = tuple(ways)

    @property
    def max_intensity(self) -> int:
        return self._hand.max_intensity

    @property
    def _way(self) -> Way | AtHome:
        if self._hand.off:
            return _AT_HOME
        return next(way for way in self._ways if way.in_play)

    def tick(self, now: float, *, start_fraction: float = 0.0) -> None:
        for way in self._ways:
            way.tick(self._hand, now, start_fraction=start_fraction)

    def height(self, phase: float, *, lead_s: float = 0.0) -> float:
        return self._way.height(self._hand, phase, lead_s)

    def turns_at(self, phase: float) -> float:
        return self._way.turns_at(self._hand, phase)

    def trace(self, span: TraceSpan) -> tuple[list[float], float]:
        return self._way.trace(self._hand, span)

    def rest_at_floor(self) -> None:
        for way in self._ways:
            way.rest_at_floor()
