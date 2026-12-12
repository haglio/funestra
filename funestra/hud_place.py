from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

from funestra.hud_placement import HudCorner, HudEdge
from funestra.modes import read_mode

WORN = "hud_"
HUD_CORNER = f"{WORN}corner"
HUD_MINIMIZED = f"{WORN}minimized"


@dataclass(frozen=True)
class HudPlace:
    corner: HudCorner = HudCorner.UPPER_LEFT
    edge: HudEdge = HudEdge.LOWER
    minimized: bool = False

    def moved(self, direction: str, *, in_vr: bool = False) -> HudPlace:
        return self._at((self.edge if in_vr else self.corner).toward(direction))

    def put_in(self, corner: HudCorner, *, in_vr: bool = False) -> HudPlace:
        if in_vr:
            return self._at(HudEdge.LOWER if corner.lower else HudEdge.UPPER)
        return self._at(corner)

    def opened_at(self, word: str, *, in_vr: bool = False) -> HudPlace:
        places = HudEdge if in_vr else HudCorner
        if word not in places:
            return self
        return replace(self._at(places(word)), minimized=False)

    def _at(self, place: HudCorner | HudEdge) -> HudPlace:
        if isinstance(place, HudEdge):
            return replace(self, edge=place)
        return replace(self, corner=place)

    def saved(self, prefix: str = "") -> dict[str, HudCorner | HudEdge | bool]:
        return {f"{prefix}corner": self.corner, f"{prefix}edge": self.edge,
                f"{prefix}minimized": self.minimized}

    @classmethod
    def restored(cls, saved: Mapping[str, object], prefix: str = "") -> HudPlace:
        return cls(read_mode(HudCorner, saved.get(f"{prefix}corner"), cls.corner),
                   read_mode(HudEdge, saved.get(f"{prefix}edge"), cls.edge),
                   saved.get(f"{prefix}minimized") in (True, "1"))

    @classmethod
    def worn_by(cls, hud) -> HudPlace:
        return cls(hud.hud_corner, hud.hud_edge, hud.hud_minimized)

    def facts(self) -> list[str]:
        return [f"{HUD_CORNER}|{self.corner}", f"{HUD_MINIMIZED}|{1 if self.minimized else 0}"]

    def told(self, fact: str, argument: str) -> HudPlace:
        if fact == HUD_CORNER:
            return replace(self, corner=read_mode(HudCorner, argument, self.corner))
        if fact == HUD_MINIMIZED:
            return replace(self, minimized=argument == "1")
        return self
