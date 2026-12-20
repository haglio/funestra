from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from .satellite_hud import HudModel
from .video_groups import same_file


def items_of(shown: HudModel | None) -> tuple[str, ...]:
    if shown is None:
        return ()
    return tuple(cell.path for cell in (shown.corner, *shown.actions) if cell is not None and cell.path)


def _place_of(items: tuple[str, ...], path: str) -> int | None:
    return next((at for at, item in enumerate(items) if same_file(item, path)), None)


@dataclass(frozen=True)
class ColumnLoop:
    at: str = ""
    arrived: bool = False

    def pressed(self, shown: HudModel | None, on_screen: str) -> ColumnLoop | None:
        if not on_screen or _place_of(items_of(shown), on_screen) is None:
            return None
        if self.at:
            return ColumnLoop()
        return ColumnLoop(at=on_screen, arrived=True)

    def moves_on(self, shown: HudModel | None, on_screen: str,
                 play: Callable[[str], object]) -> ColumnLoop:
        if not self.at or not on_screen:
            return self
        if same_file(self.at, on_screen):
            return self if self.arrived else replace(self, arrived=True)
        items = items_of(shown)
        place = _place_of(items, self.at)
        if not self.arrived or place is None:
            return self
        following = items[(place + 1) % len(items)]
        play(following)
        return ColumnLoop(at=following, arrived=False)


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
