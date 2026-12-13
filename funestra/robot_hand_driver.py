from __future__ import annotations

import threading
from functools import partial
from typing import TYPE_CHECKING

from .flick_flip import HALF_A_LOOP
from .funscript import HANDOFF_RAMP_MS
from .hand_motion import HandMotion, ways_the_hand_moves
from .osr2_moves import Osr2Moves
from .robot_hand import ON_THE_PARK_WITHIN, POSITION_MAX
from .tcode import HandoffGlide, TCodeSink, send_move

if TYPE_CHECKING:
    from .robot_hand import RobotHandState

_RISE_SKIP_BELOW = round(ON_THE_PARK_WITHIN * POSITION_MAX)


class RobotHandTCodeDriver:
    def __init__(
        self,
        sink: TCodeSink,
        *,
        robot_hand: RobotHandState | None = None,
        learned=None,
        min_interval: float = 1.0 / 30.0,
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

    def _compute_position(self) -> int:
        return round(POSITION_MAX * self._motion.height(self._motion_phase) / 100)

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
                if self._rise_started is None:
                    self._rise_started = now
                self._rise = min(1.0, (now - self._rise_started) / (HANDOFF_RAMP_MS / 1000))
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
            elapsed = now - self._last_send_time
            if elapsed < no_sooner_than:
                return
            interval_ms = max(1, min(9999, round(elapsed * 1000)))
            position = round(self._compute_position() * self._rise)
            catching_up = self._moves.ms_to_catch_up(
                position, now, self._motion.max_intensity, tick_ms=self._min_interval * 1000)
            self._moves.send(
                position, max(self._glide.interval_ms(interval_ms, now), catching_up), now)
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
