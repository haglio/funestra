from __future__ import annotations

import random
from itertools import pairwise

import pytest

from funestra.flag import Flag
from funestra.flick_scrub import FASTEST_LOOPS_PER_S
from funestra.flick_under_the_device import FlickUnderTheDevice
from funestra.genau_controls import GenauControls
from funestra.hands_device import HandsDevice
from funestra.learned_motion import LearnedMotionState, load_default_model, tick_learned_motion
from funestra.main_hud import OSR2_PARKED
from funestra.robot_hand import RobotHandState, WaveformShape
from funestra.robot_hand_beat import BeatEngine
from funestra.robot_hand_driver import RobotHandTCodeDriver
from funestra.tcode import TCodeSink

TICK_S = 1 / 120
BPM = 60.0


class _Nowhere(TCodeSink):
    def __init__(self) -> None:
        pass

    def send(self, command: str) -> None:
        pass

    def want(self, wanted: bool) -> None:
        pass

    def close(self) -> None:
        pass


class _Played:
    def __init__(self, hand: RobotHandState, *, human_inspired: bool = False) -> None:
        self.hand = hand
        self.learned = LearnedMotionState(
            model=load_default_model(), active=human_inspired, rng=random.Random(7))
        self.controls = GenauControls(
            engine=BeatEngine(), paused=Flag(), step_flick=lambda _step: None, robot_hand=hand)
        self.driver = RobotHandTCodeDriver(_Nowhere(), robot_hand=hand, learned=self.learned)
        self.device = HandsDevice(hand, self.controls.tcode_enabled, self.driver)
        self.under = FlickUnderTheDevice(self.controls, self.device)
        self.now, self.beat = 100.0, 0.0

    def tick(self) -> float:
        self.now += TICK_S
        self.beat = (self.beat + TICK_S * self.hand.bpm / 60.0) % 1.0
        tick_learned_motion(self.hand, self.learned, self.now)
        self.device.drive(self.beat, self.now, the_hand_has_it=True)
        self.under.follow_the_room_hold(self.now)
        return self.under.phase(self.now, with_no_device=0.0)

    def phases(self, seconds: float) -> list[float]:
        return [self.tick() for _ in range(round(seconds / TICK_S))]


def _steps(phases: list[float]) -> list[float]:
    return [(after - before + 0.5) % 1.0 - 0.5
            for before, after in pairwise(phases)]


def _hand(**bars) -> RobotHandState:
    return RobotHandState(playing=True, bpm=BPM, **bars)


@pytest.mark.parametrize("shape", list(WaveformShape))
@pytest.mark.parametrize(("amplitude", "center"), [(100, 50), (37, 50), (30, 85), (60, 20)])
def test_the_flick_only_moves_forward_and_never_skips_at_a_turn(shape, amplitude, center):
    played = _Played(_hand(amplitude=amplitude, center=center, shape=shape))
    played.phases(2.0)

    steps = _steps(played.phases(5.0))

    assert min(steps) >= 0.0
    assert max(steps) < 0.04


def test_human_inspired_motion_only_moves_the_flick_forward_and_never_skips():
    played = _Played(_hand(amplitude=37, center=50), human_inspired=True)
    played.phases(2.0)

    steps = _steps(played.phases(120.0))

    assert min(steps) >= 0.0
    assert max(steps) < 0.06


def test_human_inspired_moves_too_quick_to_show_half_the_flick_are_caught_up_never_skipped():
    played = _Played(_hand(amplitude=37, center=50, speed=100), human_inspired=True)
    played.phases(2.0)

    steps = _steps(played.phases(120.0))

    assert min(steps) >= 0.0
    assert max(steps) <= FASTEST_LOOPS_PER_S * TICK_S + 1e-9


@pytest.mark.parametrize("amplitude", [100, 37])
def test_the_flick_plays_round_once_for_each_rise_and_fall_of_the_osr2(amplitude):
    played = _Played(_hand(amplitude=amplitude, center=50))
    played.phases(2.0)

    assert sum(_steps(played.phases(10.0 + TICK_S))) == pytest.approx(10.0, abs=0.05)


def test_the_flick_is_halfway_when_the_osr2_turns_at_the_top_and_round_again_at_the_bottom():
    played = _Played(_hand(amplitude=37, center=50))
    played.phases(2.0)
    shown = [(played.tick(), played.device.height) for _ in range(round(1.0 / TICK_S))]

    at_the_top = max(shown, key=lambda seen: seen[1])[0]
    at_the_bottom = min(shown, key=lambda seen: seen[1])[0]

    assert at_the_top == pytest.approx(0.5, abs=0.02)
    assert min(at_the_bottom, 1.0 - at_the_bottom) == pytest.approx(0.0, abs=0.02)


def test_a_change_of_the_bars_halfway_up_is_no_skip():
    played = _Played(_hand(amplitude=100, center=50))
    played.phases(2.2)
    before = played.tick()
    played.hand.amplitude, played.hand.center = 30, 20

    steps = _steps([before, *played.phases(3.0)])

    assert min(steps) >= 0.0
    assert max(steps) < 0.04


def test_parking_the_osr2_halfway_up_takes_the_flick_forward_to_its_end():
    played = _Played(_hand(amplitude=100, center=50))
    played.phases(2.2)
    before = played.tick()
    played.hand.playing = False
    played.controls.app_hold.held = OSR2_PARKED

    phases = [before, *played.phases(5.0)]

    assert min(_steps(phases)) >= 0.0
    assert max(_steps(phases)) < 0.04
    assert phases[-1] == pytest.approx(1.0)
