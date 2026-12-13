from __future__ import annotations

from dataclasses import dataclass

from .flick_flip import HALF_A_LOOP
from .robot_hand import RobotHandState, Waveform, phase_for_position_fraction


@dataclass
class FlickScrub:
    back_half: bool = False
    extreme: float = 0.0
    height: float = 0.0
    started: bool = False

    def stand_at(self, phase: float) -> None:
        self.back_half = phase > HALF_A_LOOP
        self.height = 2 * (1 - phase) if self.back_half else 2 * phase
        self.started = False


def motion_phase_showing(phase: float, hand: RobotHandState) -> float:
    standing = FlickScrub()
    standing.stand_at(phase)
    swing = Waveform.of(hand)
    return phase_for_position_fraction(
        standing.height, shape=swing.shape, amplitude=swing.amplitude, center=swing.center,
        rising=not standing.back_half)


def scrub_flick(state: FlickScrub, height: float, frame_count: int) -> float:
    height = min(1.0, max(0.0, height))
    epsilon = 2.0 / frame_count if frame_count > 0 else 0.0
    if not state.started:
        state.extreme, state.started = height, True
    elif not state.back_half:
        if height >= state.extreme:
            state.extreme = height
        elif height <= state.extreme - epsilon:
            state.back_half, state.extreme = True, height
    elif height <= state.extreme:
        state.extreme = height
    elif height >= state.extreme + epsilon:
        state.back_half, state.extreme = False, height
    state.height = height
    half = state.extreme / 2
    return 1.0 - half if state.back_half else half
