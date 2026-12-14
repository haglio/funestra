from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass

from app_support import osr2_hold

from funestra.main_hud import HOLD_VERB, OSR2_DRIVING
from funestra.said_to_either_app import PLAY, QUIT, RELIEF

ENTER, LEAVE, TOGGLE = "enter", "leave", "toggle"

HEARD_DURING_OMNIPAUSE: frozenset[str] = frozenset({PLAY, QUIT, RELIEF})
KEYS_LIVE_DURING_OMNIPAUSE: tuple[str, ...] = ("Esc", "Shift+Esc", "Ctrl+Alt+Q")


def ignored(why: str, said: str) -> str:
    return f"ignored {why}: {said}"


@dataclass(frozen=True)
class VoiceHold:
    heard: frozenset[str]
    ignored_while: str

    def also_hearing(self, verbs: Collection[str]) -> VoiceHold:
        return VoiceHold(self.heard | frozenset(verbs), self.ignored_while)

    def ignored(self, said: str) -> str:
        return ignored(self.ignored_while, said)


DURING_OMNIPAUSE = VoiceHold(HEARD_DURING_OMNIPAUSE, "during OmniPause")


class VoiceHolds:
    def __init__(self) -> None:
        self._changes: list[tuple[float, VoiceHold | None]] = []

    @property
    def now(self) -> VoiceHold | None:
        return self._changes[-1][1] if self._changes else None

    def change(self, hold: VoiceHold | None, *, at: float) -> None:
        if hold != self.now:
            self._changes.append((at, hold))

    def when(self, moment: float) -> VoiceHold | None:
        changes_by_then = bisect_right(self._changes, moment, key=lambda change: change[0])
        return self._changes[changes_by_then - 1][1] if changes_by_then else None


@dataclass(frozen=True)
class Turn:
    paused: bool
    osr2_told: str

    @property
    def log_line(self) -> str:
        return "OmniPause: entering" if self.paused else "OmniPause: leaving"


def turn(action: str, *, paused: bool, osr2_control: str = OSR2_DRIVING) -> Turn:
    if action == TOGGLE:
        action = LEAVE if paused else ENTER
    if action == ENTER:
        return Turn(paused=True, osr2_told=osr2_hold.PARK)
    if action == LEAVE:
        return Turn(paused=False, osr2_told=HOLD_VERB.get(osr2_control, osr2_hold.RESUME))
    raise ValueError(f"Unsupported omnipause action: {action}")


def turn_the_room(action: str, *, paused: bool, told: Iterable[Callable[[Turn], None]],
                  osr2_control: str = OSR2_DRIVING) -> Turn:
    the_turn = turn(action, paused=paused, osr2_control=osr2_control)
    for tell in told:
        tell(the_turn)
    return the_turn
