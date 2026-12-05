from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

SEPARATOR = " · "

LOCKED_LABEL = "Locked"
UNLOCKED_LABEL = "Unlocked"

LATEST_LABEL = "Latest"
OLDEST_LABEL = "Oldest first"
LONGEST_LABEL = "Longest first"
SHORTEST_LABEL = "Shortest first"
IN_ORDER_LABELS = (LATEST_LABEL, OLDEST_LABEL, LONGEST_LABEL, SHORTEST_LABEL)
SHUFFLE_LABEL = "Shuffle"

FAVORITES_LABEL = "Favorites"

PLAYBACK_SPEED_LABEL = "Playback speed"


ENHANCED_LABEL = "Enhanceds"


def looping_label(axis: str) -> str:
    return f"Looping {axis}s"


@dataclass(frozen=True)
class HudTitleFacts:
    locked: bool
    playing_set: str = ""
    order: str = ""
    favorites: bool = False
    enhanced: bool = False
    filters: Sequence[str] = ()


def hud_title(facts: HudTitleFacts) -> str:
    parts = [facts.playing_set] if facts.playing_set else []
    if facts.locked:
        parts.append(LOCKED_LABEL)
    elif not facts.playing_set:
        parts.append(UNLOCKED_LABEL)
    if facts.order:
        parts.append(facts.order)
    if facts.favorites:
        parts.append(FAVORITES_LABEL)
    if facts.enhanced:
        parts.append(ENHANCED_LABEL)
    parts.extend(word for word in facts.filters if word)
    return SEPARATOR.join(parts)


_REVISION = re.compile(r"\s*\(v\d+\)$")
_VOLUME = re.compile(r"\bVolume\b")


def compilation_label(title: str) -> str:
    volume = title.rsplit(" - ", 1)[-1]
    return _REVISION.sub("", volume).strip()


def compilation_name(title: str) -> str:
    parts = title.split(" - ")
    series_and_volume = parts[1:] if len(parts) > 2 else parts
    return _VOLUME.sub("Vol.", _REVISION.sub("", " - ".join(series_and_volume)).strip())
