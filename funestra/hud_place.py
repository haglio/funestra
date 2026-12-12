from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

from funestra.hud_placement import HudCorner, HudEdge
from funestra.modes import read_mode

HUD_CORNER = "hud_corner"
HUD_MINIMIZED = "hud_minimized"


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

    def saved(self) -> dict[str, str | bool]:
        return {"corner": self.corner, "edge": self.edge, "minimized": self.minimized}

    @classmethod
    def restored(cls, saved: Mapping[str, object]) -> HudPlace:
        return cls(read_mode(HudCorner, saved.get("corner"), cls.corner),
                   read_mode(HudEdge, saved.get("edge"), cls.edge),
                   saved.get("minimized") in (True, "1"))

    def facts(self) -> list[str]:
        return [f"{HUD_CORNER}|{self.corner}", f"{HUD_MINIMIZED}|{1 if self.minimized else 0}"]

    def told(self, fact: str, argument: str) -> HudPlace:
        if fact == HUD_CORNER:
            return replace(self, corner=read_mode(HudCorner, argument, self.corner))
        if fact == HUD_MINIMIZED:
            return replace(self, minimized=argument == "1")
        return self
