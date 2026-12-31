from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app_support.osr2_hold import PARK

from .main_hud import HOLD_VERB, hold_verb


@dataclass(frozen=True)
class Osr2Hold:
    paused: bool
    control: str


def ask_as_it_changes(ask: Callable[[str], object], was: Osr2Hold | None, now: Osr2Hold) -> None:
    if now == was:
        return
    just_paused = now.paused and (was is None or not was.paused)
    parked_by_the_pause = now.paused and now.control not in HOLD_VERB
    ask(PARK if just_paused or parked_by_the_pause else hold_verb(now.control))


def ask_as_the_app_quits(ask: Callable[[str], object], control: str) -> None:
    ask(HOLD_VERB.get(control, PARK))


def ask_as_the_app_starts(ask: Callable[[str], object]) -> None:
    ask(PARK)
