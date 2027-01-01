from __future__ import annotations

import threading
from functools import partial
from typing import TYPE_CHECKING

from .flick_flip import HALF_A_LOOP
from .funscript import HANDOFF_RAMP_MS, up_the_ramp
from .hand_motion import HandMotion, ways_the_hand_moves
from .osr2_moves import Osr2Moves
from .robot_hand import ON_THE_PARK_WITHIN, POSITION_MAX
from .send_clock import SENDS_A_SECOND
from .tcode import HandoffGlide, TCodeSink, send_move

if TYPE_CHECKING:
    from .robot_hand import RobotHandState

MOVE_MS = round(1.5 * 1000 / SENDS_A_SECOND)
_RISE_S = HANDOFF_RAMP_MS / 1000
_RISE_SKIP_BELOW = round(ON_THE_PARK_WITHIN * POSITION_MAX)


class RobotHandTCodeDriver:
    def __init__(
        self,
        sink: TCodeSink,
        *,
        robot_hand: RobotHandState | None = None,
        learned=None,
        min_interval: float = 1.0 / SENDS_A_SECOND,
    ) -> None:
        self._sink = sink
        self._moves = Osr2Moves(partial(send_move, sink))
        self._motion = HandMotion(robot_hand, ways_the_hand_moves(learned))
        self._min_interval = min_interval
        self._last_send_time: float = 0.0
        self._last_phase: float = 0.0
        self._motion_phase: float = 0.0
        self._glide = HandoffGlide()
        self._glide.begin()
        self._rise = 1.0
        self._rise_started: float | None = None
        self._let_go_position: int | None = None
        self._output_was_off = False
        self._one_thread_at_a_time = threading.RLock()

    def take_over(self) -> None:
        with self._one_thread_at_a_time:
            self.rest_at_floor()
            if self._compute_position() > _RISE_SKIP_BELOW:
                self._rise = 0.0
                self._rise_started = None
            else:
                self._rise = 1.0
                self._let_go_position = None
            self._glide.begin()
            self._moves.set_off_for_a_motion()

    def hand_over(self) -> None:
        with self._one_thread_at_a_time:
            self._let_go_position = self.current_position()
            self.rest_at_floor()

    def rest_at_floor(self) -> None:
        with self._one_thread_at_a_time:
            self._motion_phase = 0.0
            self._motion.rest_at_floor()

    def set_motion_phase(self, phase: float) -> None:
        with self._one_thread_at_a_time:
            self._motion_phase = phase

    def _compute_position(self, lead_s: float = 0.0) -> int:
        return round(POSITION_MAX * self._motion.height(self._motion_phase, lead_s=lead_s) / 100)

    def _position_at(self, then: float, now: float) -> int:
        if self._rise >= 1.0:
            return self._compute_position(then - now)
        past_the_rise = max(0.0, then - self._rise_start(now) - _RISE_S)
        return round(self._compute_position(past_the_rise) * self._risen_by(then, now))

    def _rise_start(self, now: float) -> float:
        return now if self._rise_started is None else self._rise_started

    def _risen_by(self, then: float, now: float) -> float:
        return up_the_ramp(then - self._rise_start(now), _RISE_S)

    def current_position(self) -> int:
        return round(self._compute_position() * self._rise)

    @property
    def turns_at(self) -> float:
        with self._one_thread_at_a_time:
            return self._motion.turns_at(self._motion_phase) / 100

    @property
    def motion_phase(self) -> float:
        return self._motion_phase

    @property
    def let_go_position(self) -> int | None:
        return self._let_go_position

    def maybe_send(self, phase: float, now: float, *, output: bool = True) -> None:
        with self._one_thread_at_a_time:
            self.follow(phase, now)
            self.send(now, output=output, no_sooner_than=self._min_interval)

    def follow(self, phase: float, now: float) -> None:
        with self._one_thread_at_a_time:
            if self._rise < 1.0:
                self._rise_started = self._rise_start(now)
                self._rise = self._risen_by(now, now)
                if self._rise >= 1.0:
                    self._let_go_position = None
                self._last_phase = phase
            else:
                delta = phase - self._last_phase
                if delta < -HALF_A_LOOP:
                    delta += 1.0
                self._motion_phase += max(0.0, delta)
                self._last_phase = phase

    def send(self, now: float, *, output: bool = True, no_sooner_than: float = 0.0) -> None:
        with self._one_thread_at_a_time:
            if not output:
                self._output_was_off = True
                return
            if self._output_was_off:
                self._output_was_off = False
                self._glide.begin()
                self._moves.set_off_for_a_motion()
            if now - self._last_send_time < no_sooner_than:
                return
            lasts_ms = self._glide.interval_ms(MOVE_MS, now)
            position = self._position_at(now + lasts_ms / 1000, now)
            catching_up = self._moves.ms_to_catch_up(
                position, now, self._motion.max_intensity, tick_ms=MOVE_MS)
            self._moves.send(position, max(lasts_ms, catching_up), now)
            self._last_send_time = now

    def want(self, wanted: bool) -> None:
        self._sink.want(wanted)

    def close(self) -> None:
        self._sink.close()


class DeviceHandoff:
    def __init__(self, *, playing: bool, tcode_sender=None):
        self.tcode_sender = tcode_sender
        self._playing = playing

    def watch(self, playing: bool) -> None:
        was, self._playing = self._playing, playing
        if playing == was:
            return
        if self.tcode_sender is not None:
            if playing:
                self.tcode_sender.take_over()
            else:
                self.tcode_sender.hand_over()
