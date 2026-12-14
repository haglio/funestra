from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


def _json_object(path: str | Path | None) -> dict:
    if path is None:
        return {}
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


@dataclass(frozen=True)
class GenauSettings:
    beats_per_loop: float = 1.0
    bpm_smoothing: float = 0.14
    flick_cache_size: int = 2
    shuffle_on_load: bool = True

    @classmethod
    def read(cls, config_path: str | Path | None) -> GenauSettings:
        section = _json_object(config_path).get("genau")
        if not isinstance(section, dict):
            return cls()
        defaults = cls()
        return cls(
            beats_per_loop=float(section.get("beats_per_loop", defaults.beats_per_loop)),
            bpm_smoothing=float(section.get("bpm_smoothing", defaults.bpm_smoothing)),
            flick_cache_size=int(section.get("flick_cache_size", defaults.flick_cache_size)),
            shuffle_on_load=bool(section.get("shuffle_on_load", defaults.shuffle_on_load)),
        )

    def manifest_fields(self) -> dict[str, str]:
        return {
            "beats_per_loop": str(self.beats_per_loop),
            "bpm_smoothing": str(self.bpm_smoothing),
            "flick_cache_size": str(self.flick_cache_size),
            "shuffle_on_load": "1" if self.shuffle_on_load else "0",
        }

    @classmethod
    def from_manifest(cls, section) -> GenauSettings:
        defaults = cls()
        return cls(
            beats_per_loop=float(section.get("beats_per_loop", defaults.beats_per_loop)),
            bpm_smoothing=float(section.get("bpm_smoothing", defaults.bpm_smoothing)),
            flick_cache_size=int(section.get("flick_cache_size", defaults.flick_cache_size)),
            shuffle_on_load=section.get("shuffle_on_load", "1").strip() == "1",
        )
