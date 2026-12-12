from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from app_support.gallery_rows import is_video_name

from .watch_stats import record_watch_event


class WhereALockLeads(NamedTuple):
    favorite: Callable[[str], object]
    show: Callable[[str], object]
    stats_file: Path


def a_lock_holds(item: str, leads: WhereALockLeads) -> None:
    if not item:
        return
    if is_video_name(item):
        leads.favorite(item)
        record_watch_event(leads.stats_file, item, "lock")
    leads.show(item)
