from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from app_support import item_keys
from app_support.file_channel import read_whole, write_whole

logger = logging.getLogger(__name__)

_EVENT_FIELDS = {
    "completion": "completions",
    "skip": "skips",
    "lock": "locks",
}


def watch_stats_path(state_dir: str | Path) -> Path:
    return Path(state_dir) / "watch_stats.json"


def load_watch_stats(stats_file: str | Path) -> dict[str, dict[str, int]]:
    return _counts_in(Path(stats_file)) or {}


def _counts_in(stats_file: Path) -> dict[str, dict[str, int]] | None:
    try:
        counts = json.loads(read_whole(stats_file))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None
    return counts if isinstance(counts, dict) else None


class WatchTracker:
    COMPLETE_FRACTION = 0.85
    SKIP_FRACTION = 0.60
    NAV_WINDOW_S = 3.0

    def __init__(self, *, clock=time.monotonic) -> None:
        self._clock = clock
        self._path = ""
        self._max_fraction = 0.0
        self._last_nav_at = float("-inf")
        self._suppress_departed = False

    def note_user_nav(self) -> None:
        self._last_nav_at = self._clock()

    def note_discard(self) -> None:
        self._suppress_departed = True

    def observe(self, path: str, fraction: float) -> list[tuple[str, str]]:
        if path == self._path:
            if path and self._max_fraction >= self.COMPLETE_FRACTION and fraction < self._max_fraction - 0.5:
                self._max_fraction = max(0.0, fraction)
                return [("completion", path)]
            self._max_fraction = max(self._max_fraction, fraction)
            return []
        events = []
        if self._path and not self._suppress_departed:
            he_moved_on_himself = (self._clock() - self._last_nav_at) <= self.NAV_WINDOW_S
            if self._max_fraction >= self.COMPLETE_FRACTION:
                events.append(("completion", self._path))
            elif he_moved_on_himself and self._max_fraction <= self.SKIP_FRACTION:
                events.append(("skip", self._path))
        self._path = path
        self._max_fraction = max(0.0, fraction)
        self._suppress_departed = False
        return events


def record_watch_event(stats_file: str | Path, video_path: str, event: str) -> None:
    field = _EVENT_FIELDS[event]
    target = Path(stats_file)
    stats = _counts_in(target)
    if stats is None:
        logger.warning("%s could not be read, so this %s was not counted over it", target, event)
        return
    entry = stats.setdefault(item_keys.key_of(video_path), {"completions": 0, "skips": 0, "locks": 0})
    entry[field] = entry.get(field, 0) + 1
    write_whole(target, json.dumps(stats, indent=1), outlasts_a_crash=True)
