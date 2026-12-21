from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from .genau_status import GenauStatus
from .satellite_hud import HudModel
from .status import FunestraStatus
from .video_groups import same_file


def items_of(shown: HudModel | None) -> tuple[str, ...]:
    if shown is None:
        return ()
    return tuple(cell.path for cell in (shown.corner, *shown.actions) if cell is not None and cell.path)


def _place_of(items: tuple[str, ...], path: str) -> int | None:
    return next((at for at, item in enumerate(items) if same_file(item, path)), None)


SWITCH_AHEAD_S = 0.4


@dataclass(frozen=True)
class MainScreen:
    path: str = ""
    left_s: float | None = None
    locked: bool = False
    in_genau: bool = False


def _seconds(left_ms: int | None) -> float | None:
    return None if left_ms is None else left_ms / 1000.0


def main_screen(*, kino_shows: bool, kino: FunestraStatus, genau: GenauStatus) -> MainScreen:
    if kino_shows:
        return MainScreen(kino.video, left_s=_seconds(kino.left_ms), locked=kino.locked)
    return MainScreen(genau.flick, left_s=_seconds(genau.left_ms), locked=genau.locked, in_genau=True)


def _nothing() -> None:
    return None


@dataclass(frozen=True)
class ColumnLoop:
    at: str = ""
    arrived: bool = False

    def pressed(self, shown: HudModel | None, on_screen: str) -> ColumnLoop | None:
        if not on_screen or _place_of(items_of(shown), on_screen) is None:
            return None
        if self.at:
            return ColumnLoop()
        return ColumnLoop(at=on_screen)

    def following(self, shown: HudModel | None) -> str:
        items = items_of(shown)
        place = _place_of(items, self.at) if self.at else None
        return "" if place is None else items[(place + 1) % len(items)]

    def moves_on(self, shown: HudModel | None, screen: MainScreen, play: Callable[[str], object], *,
                 hold: Callable[[], object] = _nothing) -> ColumnLoop:
        if not self.at or not screen.path:
            return self
        here = same_file(self.at, screen.path)
        if here and screen.in_genau and not screen.locked:
            hold()
        if here and not self.arrived:
            return replace(self, arrived=True)
        if not self.arrived or (here and (screen.left_s is None or screen.left_s > SWITCH_AHEAD_S)):
            return self
        following = self.following(shown)
        if not following:
            return self
        play(following)
        return ColumnLoop(at=following)

def nav_map_around(shown: HudModel | None, on_screen: str, *, looping: bool) -> dict:
    if shown is None or shown.corner is None or not on_screen:
        return {}
    at = _place_of(items_of(shown), on_screen)
    if at is None:
        return {}
    return {
        "current_action": shown.current_action,
        "corner": shown.corner,
        "seeds": shown.seeds,
        "actions": shown.actions,
        "seed_count": shown.seed_count,
        "action_count": shown.action_count,
        "playing": ("corner", 0) if at == 0 else ("action", at - 1),
        "active_loop": "action" if looping else "",
    }
