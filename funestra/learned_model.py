from __future__ import annotations

import gzip
import json
import math
import random
from collections.abc import Container, Iterator
from dataclasses import dataclass, field, replace
from itertools import accumulate, pairwise
from pathlib import Path
from statistics import median

PHRASE_SWINGS = 16
_FASTEST_SWING_ANYONE_SCRIPTS_MS = 100.0
_TEMPO_RATIO = math.sqrt(2)
TEMPO_BINS = 10
_RANGE_STEP = 20
RANGE_BINS = 100 // _RANGE_STEP
_WEAKEST_SHARE_OF_THE_USUAL_TRAVEL = 0.6

Class = tuple[int, int, int]


@dataclass(frozen=True)
class Phrase:
    swings: tuple[tuple[int, int], ...]


def tempo_bin(duration_ms: float) -> int:
    if duration_ms <= _FASTEST_SWING_ANYONE_SCRIPTS_MS:
        return 0
    return min(TEMPO_BINS - 1,
               int(math.log(duration_ms / _FASTEST_SWING_ANYONE_SCRIPTS_MS) / math.log(_TEMPO_RATIO)))


def range_bin(position: float) -> int:
    return min(RANGE_BINS - 1, max(0, int(position) // _RANGE_STEP))


def classify(phrase: Phrase) -> Class:
    durations = [duration for duration, _end in phrase.swings]
    highs = [end for i, (_duration, end) in enumerate(phrase.swings) if i % 2 == 0]
    lows = [end for i, (_duration, end) in enumerate(phrase.swings) if i % 2 == 1]
    return (tempo_bin(median(durations)), range_bin(median(lows)), range_bin(median(highs)))


@dataclass
class LearnedModel:
    phrases: dict[Class, list[Phrase]] = field(default_factory=dict)
    successions: dict[Class, dict[Class, int]] = field(default_factory=dict)
    seen: dict[Class, int] = field(default_factory=dict)
    native_cycle_ms: float = 600.0

    def __bool__(self) -> bool:
        return bool(self.phrases)


def measure_native_cycle_ms(model: LearnedModel) -> float:
    durations = [(duration, weight) for phrase, weight in _weighted_phrases(model)
                 for duration, _end in phrase.swings]
    if not durations:
        return LearnedModel.native_cycle_ms
    return 2.0 * _weighted_median(durations)


def without_weak_phrases(model: LearnedModel) -> LearnedModel:
    usual = _weighted_median([(_travel_per_ms(phrase), weight)
                              for phrase, weight in _weighted_phrases(model)])
    weakest_kept = _WEAKEST_SHARE_OF_THE_USUAL_TRAVEL * usual
    strong = {cls: [phrase for phrase in kept if _travel_per_ms(phrase) >= weakest_kept]
              for cls, kept in model.phrases.items()}
    phrases = {cls: kept for cls, kept in strong.items() if kept}
    return replace(
        model,
        phrases=phrases,
        successions={cls: _only(phrases, following)
                     for cls, following in _only(phrases, model.successions).items()},
        seen=_only(phrases, model.seen))


def _weighted_phrases(model: LearnedModel) -> Iterator[tuple[Phrase, float]]:
    for cls, kept in model.phrases.items():
        weight = model.seen.get(cls, len(kept)) / len(kept)
        for phrase in kept:
            yield phrase, weight


def _weighted_median(weighted: list[tuple[float, float]]) -> float:
    ordered = sorted(weighted)
    half = sum(weight for _value, weight in ordered) / 2
    reached = accumulate(weight for _value, weight in ordered)
    return next(value for (value, _weight), so_far in zip(ordered, reached, strict=True)
                if so_far >= half)


def _travel_per_ms(phrase: Phrase) -> float:
    ends = [end for _duration, end in phrase.swings]
    travel = sum(abs(end - start) for start, end in pairwise([ends[-1], *ends]))
    return travel / sum(duration for duration, _end in phrase.swings)


def _only[Value](classes: Container[Class], by_class: dict[Class, Value]) -> dict[Class, Value]:
    return {cls: value for cls, value in by_class.items() if cls in classes}


def save(model: LearnedModel, path: Path) -> None:
    document = {
        "version": 1,
        "phrase_swings": PHRASE_SWINGS,
        "phrases": {
            _key(cls): [[list(swing) for swing in phrase.swings] for phrase in kept]
            for cls, kept in model.phrases.items()
        },
        "successions": {
            _key(cls): {_key(after): count for after, count in following.items()}
            for cls, following in model.successions.items()
        },
        "seen": {_key(cls): count for cls, count in model.seen.items()},
        "native_cycle_ms": model.native_cycle_ms,
    }
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump(document, handle, separators=(",", ":"))


def load(path: Path) -> LearnedModel:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        document = json.load(handle)
    return LearnedModel(
        phrases={
            _class(key): [Phrase(tuple(tuple(swing) for swing in swings)) for swings in kept]
            for key, kept in document["phrases"].items()
        },
        successions={
            _class(key): {_class(after): count for after, count in following.items()}
            for key, following in document["successions"].items()
        },
        seen={_class(key): count for key, count in document["seen"].items()},
        native_cycle_ms=float(document.get("native_cycle_ms", LearnedModel.native_cycle_ms)),
    )


def _key(cls: Class) -> str:
    return ",".join(str(part) for part in cls)


def _class(key: str) -> Class:
    tempo, low, high = (int(part) for part in key.split(","))
    return (tempo, low, high)


def next_class(model: LearnedModel, rng: random.Random, after: Class | None) -> Class:
    following = model.successions.get(after) if after is not None else None
    choices = {cls: count for cls, count in (following or model.seen).items()
               if cls in model.phrases}
    if not choices:
        choices = {cls: len(kept) for cls, kept in model.phrases.items()}
    classes = list(choices)
    return rng.choices(classes, weights=[choices[cls] for cls in classes])[0]


def draw_phrase(model: LearnedModel, rng: random.Random, cls: Class) -> Phrase:
    return rng.choice(model.phrases[cls])
