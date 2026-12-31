from __future__ import annotations

import inspect
import math
import random

import pytest
from import_checks import assert_imports_without

from funestra import learned_motion
from funestra.funscript import HANDOFF_RAMP_MS
from funestra.learned_model import LearnedModel, Phrase, classify
from funestra.learned_motion import (
    LearnedMotionState,
    enable_learned_motion,
    tick_learned_motion,
)
from funestra.robot_hand import (
    RobotHandState,
    WaveformShape,
    bpm_for_speed,
    travel_cap,
    wave_travel,
)
from funestra.robot_hand_driver import MOVE_MS, DeviceHandoff, RobotHandTCodeDriver
from funestra.tcode import HANDOFF_MS
from funestra.testing import FakeOsr2


class FakeTCodeSink:
    def __init__(self):
        self.sent: list[str] = []
        self.wanted: list[bool] = []
        self.closed = False

    def send(self, command: str) -> None:
        self.sent.append(command)

    def want(self, wanted: bool) -> None:
        self.wanted.append(wanted)

    def close(self) -> None:
        self.closed = True


class TestRobotHandTCodeDriver:
    def test_first_call_always_sends(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, min_interval=0.033)
        sender.maybe_send(phase=0.0, now=1.0)
        assert len(sink.sent) == 1

    def test_second_call_within_interval_does_not_send(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, min_interval=0.033)
        sender.maybe_send(phase=0.0, now=1.0)
        sender.maybe_send(phase=0.01, now=1.01)
        assert len(sink.sent) == 1

    def test_second_call_after_interval_sends(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, min_interval=0.033)
        sender.maybe_send(phase=0.0, now=1.0)
        sender.maybe_send(phase=0.1, now=1.05)
        assert len(sink.sent) == 2


class TestTakingOver:
    def test_a_fresh_sender_eases_onto_the_device(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, min_interval=0.033)

        sender.maybe_send(phase=0.0, now=0.05)

        assert f"I{HANDOFF_MS}" in sink.sent[0]

    def test_taking_the_device_back_eases_onto_it_again(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, min_interval=0.033)
        sender.maybe_send(phase=0.0, now=0.05)
        sender.maybe_send(phase=0.25, now=1.0)

        sender.take_over()
        sender.maybe_send(phase=0.5, now=1.05)

        assert f"I{HANDOFF_MS}" in sink.sent[2]

    def test_with_its_output_off_the_motion_runs_on_and_nothing_is_sent(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, min_interval=0.0)

        sender.maybe_send(phase=0.0, now=1.0, output=False)
        sender.maybe_send(phase=0.25, now=1.05, output=False)

        assert (sender.motion_phase, sink.sent) == (0.25, [])

    def test_output_coming_back_eases_onto_the_motion(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, min_interval=0.033)
        sender.maybe_send(phase=0.0, now=0.05)
        sender.maybe_send(phase=0.25, now=1.0)
        sender.maybe_send(phase=0.4, now=1.02, output=False)

        sender.maybe_send(phase=0.5, now=1.05)

        assert f"I{HANDOFF_MS}" in sink.sent[2]

    def test_every_move_of_the_glide_ends_when_the_glide_does_so_it_ends_with_no_step(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, min_interval=0.033)

        sender.take_over()
        sender.maybe_send(phase=0.0, now=0.05)
        sender.maybe_send(phase=0.1, now=0.10)
        sender.maybe_send(phase=0.2, now=0.15)

        assert [int(command.split("I")[1]) for command in sink.sent] == [
            HANDOFF_MS, HANDOFF_MS - 50, HANDOFF_MS - 100]

    def test_the_motion_is_its_own_again_once_the_glide_runs_out(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, min_interval=0.033)
        glide = HANDOFF_MS / 1000

        sender.take_over()
        sender.maybe_send(phase=0.0, now=0.05)
        sender.maybe_send(phase=0.5, now=0.05 + glide + 0.01)
        sender.maybe_send(phase=0.6, now=0.05 + glide + 0.06)

        assert "I50" in sink.sent[2]

    def test_phase_wrap_accumulates_motion_phase(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, min_interval=0.0)
        sender.maybe_send(phase=0.9, now=1.0)
        sender.maybe_send(phase=0.1, now=1.05)
        assert 500 < sender.current_position() < 2000

    def test_no_wrap_advances_motion_phase_normally(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, min_interval=0.0)
        sender.maybe_send(phase=0.0, now=1.0)
        sender.maybe_send(phase=0.5, now=1.05)
        assert sender.current_position() == 9999

    def test_close_delegates_to_sink(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, min_interval=0.033)
        sender.close()
        assert sink.closed is True


class TestRestingAtTheFloor:
    def test_taking_over_resumes_at_the_foot_of_the_swing(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, min_interval=0.0)
        sender.maybe_send(phase=0.5, now=1.0)

        sender.take_over()
        sender.maybe_send(phase=0.5, now=1.05)

        assert sender.current_position() == 0

    def test_losing_the_device_rests_the_published_motion_too(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, min_interval=0.0)
        sender.maybe_send(phase=0.5, now=1.0)
        assert sender.current_position() == 9999

        sender.rest_at_floor()

        assert sender.motion_phase == 0.0
        assert sender.current_position() == 0


class TestTheRiseOutOfThePark:
    def _sender(self):
        sink = FakeTCodeSink()
        state = RobotHandState(amplitude=30, center=50)
        sender = RobotHandTCodeDriver(sink, robot_hand=state, min_interval=0.0)
        sender.maybe_send(phase=0.5, now=0.5)
        sink.sent.clear()
        return sink, sender

    def test_the_takeover_starts_at_the_park_not_the_floor(self):
        sink, sender = self._sender()

        sender.take_over()
        sender.maybe_send(phase=0.7, now=1.0)

        assert sender.current_position() == 0
        assert int(sink.sent[0][2:6]) == pytest.approx(3500 * HANDOFF_MS / HANDOFF_RAMP_MS, abs=5)

    def test_the_climb_is_gradual(self):
        sink, sender = self._sender()

        sender.take_over()
        sender.maybe_send(phase=0.7, now=1.0)
        sender.maybe_send(phase=0.8, now=1.0 + HANDOFF_RAMP_MS / 2000)

        halfway = int(sink.sent[1][2:6])
        assert 1600 < halfway < 1900

    def test_the_swing_holds_until_the_climb_ends(self):
        sink, sender = self._sender()

        sender.take_over()
        sender.maybe_send(phase=0.7, now=1.0)
        sender.maybe_send(phase=0.9, now=1.0 + HANDOFF_RAMP_MS / 1000)

        assert sender.motion_phase == 0.0
        arrived = int(sink.sent[1][2:6])
        assert 3400 < arrived < 3600

    def test_the_motion_is_its_own_again_after_the_climb(self):
        sink, sender = self._sender()

        sender.take_over()
        sender.maybe_send(phase=0.7, now=1.0)
        sender.maybe_send(phase=0.9, now=1.0 + HANDOFF_RAMP_MS / 1000 + 0.1)
        sender.maybe_send(phase=0.15, now=1.0 + HANDOFF_RAMP_MS / 1000 + 0.2)

        assert sender.motion_phase > 0.0
        assert int(sink.sent[2][2:6]) > 3600

    def test_the_published_position_follows_the_climb(self):
        _sink, sender = self._sender()

        sender.take_over()
        assert sender.current_position() == 0

        sender.maybe_send(phase=0.7, now=1.0)
        sender.maybe_send(phase=0.8, now=1.0 + HANDOFF_RAMP_MS / 2000)

        assert 1600 < sender.current_position() < 1900

    def test_at_full_amplitude_there_is_no_hold_by_the_owners_confirmed_rule(self):
        sink = FakeTCodeSink()
        state = RobotHandState(amplitude=100, center=50)
        sender = RobotHandTCodeDriver(sink, robot_hand=state, min_interval=0.0)
        sender.maybe_send(phase=0.0, now=0.5)
        sink.sent.clear()

        sender.take_over()
        sender.maybe_send(phase=0.0, now=1.0)
        sender.maybe_send(phase=0.25, now=1.1)

        assert int(sink.sent[1][2:6]) > 3000


class TestLetGoThroughTheRoundTrip:
    def _sender(self):
        sink = FakeTCodeSink()
        state = RobotHandState(amplitude=30, center=50)
        sender = RobotHandTCodeDriver(sink, robot_hand=state, min_interval=0.0)
        sender.maybe_send(phase=0.5, now=0.5)
        return sender

    def test_handing_over_latches_where_the_device_was(self):
        sender = self._sender()

        sender.hand_over()

        assert sender.let_go_position == 6499

    def test_handing_over_sends_nothing_since_the_driver_taking_the_device_walks_it_down(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(
            sink, robot_hand=RobotHandState(amplitude=30, center=50), min_interval=0.0)
        sender.maybe_send(phase=0.5, now=0.5)
        sent_while_driving = list(sink.sent)

        sender.hand_over()

        assert sink.sent == sent_while_driving

    def test_the_latch_survives_the_climb(self):
        sender = self._sender()
        sender.hand_over()

        sender.take_over()
        sender.maybe_send(phase=0.7, now=1.0)
        sender.maybe_send(phase=0.8, now=1.0 + HANDOFF_RAMP_MS / 2000)

        assert sender.let_go_position is not None

    def test_the_latch_clears_when_the_wave_comes_live_which_is_the_edge_the_trace_re_anchors_its_descent_top_on(self):
        sender = self._sender()
        sender.hand_over()

        sender.take_over()
        sender.maybe_send(phase=0.7, now=1.0)
        sender.maybe_send(phase=0.9, now=1.0 + HANDOFF_RAMP_MS / 1000)

        assert sender.let_go_position is None

    def test_a_skipped_climb_clears_it_at_once(self):
        sink = FakeTCodeSink()
        state = RobotHandState(amplitude=100, center=50)
        sender = RobotHandTCodeDriver(sink, robot_hand=state, min_interval=0.0)
        sender.maybe_send(phase=0.5, now=0.5)
        sender.hand_over()

        sender.take_over()

        assert sender.let_go_position is None


    def test_a_takeover_with_nothing_to_climb_ends_a_climb_it_interrupted_or_every_position_after_would_be_shrunk(self):
        sink = FakeTCodeSink()
        state = RobotHandState(amplitude=30, center=50)
        sender = RobotHandTCodeDriver(sink, robot_hand=state, min_interval=0.0)
        sender.maybe_send(phase=0.5, now=0.5)
        sender.take_over()
        sender.maybe_send(phase=0.7, now=1.0)
        sender.maybe_send(phase=0.8, now=1.0 + HANDOFF_RAMP_MS / 4000)
        state.amplitude = 100

        sender.take_over()
        sender.maybe_send(phase=0.2, now=2.0)

        assert int(sink.sent[-1][2:6]) > 9000


class TestWhatTheHandoffMoves:
    def test_it_moves_the_senders_alone_since_the_broker_is_the_orchestrator_s_to_park_and_resume(self):
        assert_imports_without("funestra.robot_hand_driver", "funestra.broker")
        assert set(inspect.signature(DeviceHandoff).parameters) == {"playing", "tcode_sender"}


class TestSenderWithDirectState:
    def test_reads_amplitude_from_state(self):
        sink = FakeTCodeSink()
        state = RobotHandState(amplitude=50, center=50)
        sender = RobotHandTCodeDriver(sink, robot_hand=state, min_interval=0.0)
        sender.maybe_send(phase=0.5, now=1.0)
        assert 7000 < sender.current_position() < 8000

    def test_reads_shape_from_state(self):
        sink = FakeTCodeSink()
        state = RobotHandState(shape=WaveformShape.TRIANGLE)
        sender = RobotHandTCodeDriver(sink, robot_hand=state, min_interval=0.0)
        sender.maybe_send(phase=0.25, now=1.0)
        assert 4900 < sender.current_position() < 5100

    def test_current_position(self):
        sink = FakeTCodeSink()
        state = RobotHandState()
        sender = RobotHandTCodeDriver(sink, robot_hand=state, min_interval=0.0)
        sender.maybe_send(phase=0.5, now=1.0)
        assert sender.current_position() == 9999




class FakeSender:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def take_over(self) -> None:
        self.calls.append("take_over")

    def hand_over(self) -> None:
        self.calls.append("hand_over")


class TestTheSender:
    def test_a_hand_that_starts_moving_arms_the_climb_out_of_the_park(self):
        sender = FakeSender()
        handoff = DeviceHandoff(playing=False, tcode_sender=sender)

        handoff.watch(True)

        assert sender.calls == ["take_over"]

    def test_a_hand_that_stops_walks_the_motion_down_and_rests_it(self):
        sender = FakeSender()
        handoff = DeviceHandoff(playing=True, tcode_sender=sender)

        handoff.watch(False)

        assert sender.calls == ["hand_over"]

    def test_it_is_the_edge_and_not_the_state_that_is_acted_on(self):
        sender = FakeSender()
        handoff = DeviceHandoff(playing=True, tcode_sender=sender)

        handoff.watch(False)
        handoff.watch(False)
        handoff.watch(False)

        assert sender.calls == ["hand_over"]

    def test_the_first_tick_reads_against_the_state_it_was_built_in(self):
        sender = FakeSender()

        DeviceHandoff(playing=True, tcode_sender=sender).watch(True)

        assert sender.calls == []

    def test_a_build_with_no_sender_still_follows_the_edge(self):
        handoff = DeviceHandoff(playing=False)

        handoff.watch(True)
        handoff.watch(False)


class TestLearnedMotionOnTheWire:
    def _learned(self, *, playing: bool = True):
        phrase = Phrase(tuple((500, 80 if i % 2 == 0 else 20) for i in range(16)))
        model = LearnedModel(phrases={classify(phrase): [phrase]}, seen={classify(phrase): 1},
                             native_cycle_ms=60_000 / bpm_for_speed(50))
        hand = RobotHandState(playing=playing, amplitude=100, intended_center=50)
        learned = LearnedMotionState(model=model, rng=random.Random(1))
        enable_learned_motion(learned)
        tick_learned_motion(hand, learned, now=10.0)
        for i in range(1, 6):
            tick_learned_motion(hand, learned, now=10.0 + i * 0.05)
        return hand, learned

    def test_the_device_is_sent_where_the_phrases_have_the_motion(self):
        hand, learned = self._learned()
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, robot_hand=hand, learned=learned, min_interval=0.033)

        sender.maybe_send(phase=0.6, now=11.0)

        assert sender.current_position() == 4000
        after_the_glide = learned_motion.position(learned, hand, HANDOFF_MS / 1000)
        assert int(sink.sent[-1][2:6]) == pytest.approx(after_the_glide * 99.99, abs=1)

    def test_losing_the_device_rests_the_phrases_at_the_floor(self):
        hand, learned = self._learned()
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, robot_hand=hand, learned=learned, min_interval=0.033)

        sender.hand_over()

        assert sender.let_go_position == 4000
        assert sender.current_position() == 0


def test_the_robot_hand_wants_the_osr2_through_its_slot():
    sink = FakeTCodeSink()
    sender = RobotHandTCodeDriver(sink)

    sender.want(True)
    sender.want(False)

    assert sink.wanted == [True, False]


class TestSendingOnAClockOfItsOwn:
    def test_following_the_phase_moves_the_position_and_sends_nothing(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, robot_hand=RobotHandState(playing=True, speed=50))
        before = sender.current_position()

        for step in range(1, 4):
            sender.follow(0.1 * step, 1.0 + 0.016 * step)

        assert sink.sent == []
        assert sender.current_position() != before

    def test_a_send_goes_out_every_time_it_is_asked_for_since_the_clock_that_asks_is_already_even(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, robot_hand=RobotHandState(playing=True, speed=50))

        sender.send(1.0)
        well_after_the_glide_onto_the_motion = 2.0
        for beat in range(3):
            sender.send(well_after_the_glide_onto_the_motion + beat / 30)

        assert [command.rsplit("I", 1)[1] for command in sink.sent[1:]] == [str(MOVE_MS)] * 3

    def test_a_send_with_the_output_off_sends_nothing(self):
        sink = FakeTCodeSink()
        sender = RobotHandTCodeDriver(sink, robot_hand=RobotHandState(playing=True, speed=50))

        sender.send(1.0, output=False)

        assert sink.sent == []


class TestGettingToTheHandWithinTheMaxIntensity:
    def _taking_over_from_the_top(self, hand, *, seconds):
        osr2 = FakeOsr2(standing_at=100)
        driver = RobotHandTCodeDriver(osr2, robot_hand=hand)
        driver.take_over()
        for k in range(round(seconds * 30)):
            now = 10 + k / 30
            driver.follow(k / 30 * hand.bpm / 60 % 1.0, now)
            driver.send(osr2.at(now)._clock)
        return osr2, driver

    def test_taking_the_osr2_from_the_far_end_never_moves_it_faster_than_the_max_intensity(self):
        hand = RobotHandState(playing=True, speed=20, amplitude=20, center=10, max_intensity=20)

        osr2, driver = self._taking_over_from_the_top(hand, seconds=6)

        assert 0 < osr2.fastest <= travel_cap(20) * 1.02
        assert abs(osr2.height - driver.current_position() / 100) < 2

    def test_once_it_is_there_the_motions_own_fastest_stretch_is_left_alone(self):
        hand = RobotHandState(playing=True, speed=60, amplitude=100, center=50,
                              shape=WaveformShape.ROUNDED_SQUARE, max_intensity=37)

        osr2, _driver = self._taking_over_from_the_top(hand, seconds=8)

        assert osr2.fastest > travel_cap(37) * 1.5


class TestMovingAsTheMotionDoes:
    A_SECOND_AND_A_HALF_PAST_TAKING_OVER = 45

    def _driving(self, sends, *, gap=1 / 30):
        hand = RobotHandState(playing=True, speed=80, amplitude=100, shape=WaveformShape.SINE)
        osr2 = FakeOsr2(standing_at=0)
        driver = RobotHandTCodeDriver(osr2, robot_hand=hand)
        driver.take_over()
        apart = []
        for sent in range(sends):
            now = 10.0 + sent * gap
            driver.follow(sent * gap * hand.bpm / 60 % 1.0, now)
            apart.append(abs(osr2.at(now).height - driver.current_position() / 100))
            driver.send(now)
        return osr2, hand, apart

    def test_the_osr2_is_where_the_motion_is_since_each_move_is_aimed_where_the_motion_will_be_when_it_ends(self):
        _osr2, _hand, apart = self._driving(90)

        assert max(apart[self.A_SECOND_AND_A_HALF_PAST_TAKING_OVER:]) < 2

    def test_taking_the_osr2_ends_with_no_jerk(self):
        osr2, hand, _apart = self._driving(60)
        the_motion_s_own_top_speed = math.pi / 2 * wave_travel(100, hand.bpm)

        assert osr2.fastest < the_motion_s_own_top_speed * 1.2

    def test_a_send_that_comes_late_never_finds_the_osr2_standing_still(self):
        halfway_down = 35
        osr2, _hand, _apart = self._driving(halfway_down + 1)
        the_last_send = 10.0 + halfway_down / 30

        due, late = (osr2.at(the_last_send + ticks / 30).height for ticks in (1, 1.4))

        assert abs(late - due) > 2

    def test_a_send_after_a_hitch_moves_the_osr2_no_slower_than_any_other(self):
        osr2, _hand, _apart = self._driving(60)
        usual = osr2.lasts_s
        osr2, _hand, _apart = self._driving(20, gap=0.2)

        assert osr2.lasts_s == usual
