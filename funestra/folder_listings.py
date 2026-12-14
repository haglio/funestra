# pCloud lists a folder at once and can take hours over one file in it, so a video's size and date
# come from its folder's listing.
from __future__ import annotations

import os
from pathlib import Path, PurePath
from typing import NamedTuple


class _Listed(NamedTuple):
    name: str
    stat: os.stat_result


class FolderListings:
    def __init__(self) -> None:
        self._read: dict[str, dict[str, _Listed]] = {}

    def size(self, video: str | Path) -> int:
        listed = self._listed(video)
        return 0 if listed is None else listed.stat.st_size

    def modified(self, video: str | Path) -> float:
        listed = self._listed(video)
        return 0.0 if listed is None else listed.stat.st_mtime

    def holds(self, path: str | Path) -> bool:
        return self._listed(path) is not None

    def spelled(self, path: str | Path) -> str | None:
        whole = PurePath(os.path.abspath(path))
        spelled = whole.anchor
        for part in whole.parts[1:]:
            listed = self._listed(os.path.join(spelled, part))
            if listed is None:
                return None
            spelled = os.path.join(spelled, listed.name)
        return spelled

    def _listed(self, video: str | Path) -> _Listed | None:
        folder, name = os.path.split(os.path.abspath(video))
        key = os.path.normcase(folder)
        if key not in self._read:
            self._read[key] = _listing_of(folder)
        return self._read[key].get(os.path.normcase(name))


def _listing_of(folder: str) -> dict[str, _Listed]:
    try:
        with os.scandir(folder) as listing:
            return {
                os.path.normcase(entry.name): _Listed(entry.name, entry.stat(follow_symlinks=False))
                for entry in listing
            }
    except OSError:
        return {}
