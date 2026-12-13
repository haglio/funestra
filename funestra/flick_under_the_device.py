from __future__ import annotations

from .device_walk import Walk, the_broker_holding, the_hand_taking_back
from .flick_flip import HALF_A_LOOP
from .flick_scrub import FlickScrub, motion_phase_showing
from .genau_controls import GenauControls
from .hands_device import HandsDevice
from .main_hud import HELD_HEIGHT, HOLD_VERB


class FlickUnderTheDevice:
    def __init__(self, controls: GenauControls, device: HandsDevice) -> None:
        self._hand = controls.robot_hand
        self._heard = controls.tcode_enabled
        self._room = controls.app_hold
        self._device = device
        self._scrub = FlickScrub()
        self._walk: Walk | None = None
        self._held: str | None = None
        self._following = self._hand.playing

    def follow_the_room_hold(self, now: float) -> None:
        if self._hand.playing:
            self._room.held = None
        held = self._room.held if self._heard.on else None
        if held is not None and held != self._held:
            self._walk = the_broker_holding(self._scrub.height, now, HOLD_VERB[held])
        following = self._hand.playing
        if following and not self._following:
            self._walk = the_hand_taking_back(self._scrub.height, now)
        self._held, self._following = held, following

    @property
    def stands_still(self) -> bool:
        return not self._hand.playing and self._held is None

    @property
    def on_the_way_down(self) -> bool:
        return self._scrub.phase > HALF_A_LOOP

    def phase(self, now: float, *, with_no_device: float) -> float:
        live = self._device.height
        if live is None:
            return with_no_device
        return self.phase_at(self._height(live, now), now, turns_at=self._turns_at)

    def phase_at(self, height: float, now: float, *, turns_at: float) -> float:
        return self._scrub.follow(height, now, turns_at=turns_at)

    @property
    def _turns_at(self) -> float:
        return self._device.turns_at if self._held is None else HELD_HEIGHT[self._held]

    def _height(self, live: float, now: float) -> float:
        if self._walk is None:
            return live
        return self._walk.height_at(now, live if self._held is None else HELD_HEIGHT[self._held])

    def stand_at(self, phase: float) -> None:
        self._scrub.stand_at(phase)
        self._device.stand_at(motion_phase_showing(phase, self._hand))
