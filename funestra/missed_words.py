from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass

from funestra.as_he_reads_it import as_he_reads_it
from funestra.said_to_a_funestra import UNRECOGNIZED

DID_NOT_CATCH_IT = "couldn't catch what you said"
PRESS_ENTER_TO_ACCEPT = "(press Enter to accept)"


@dataclass(frozen=True)
class MissLine:
    logged: str
    shown: str
    then: str = ""


NOT_SURE_ENOUGH = MissLine("not sure enough of a command", "not sure enough of",
                           PRESS_ENTER_TO_ACCEPT)
NO_COMMAND = MissLine(UNRECOGNIZED, UNRECOGNIZED)
TOO_QUIET = MissLine("too quiet to act on", "too quiet to act on")


@dataclass(frozen=True)
class Miss:
    line: MissLine
    words: str
    heard: str
    doubted: str = ""

    @property
    def shown(self) -> str:
        return f"{self.line.shown}: {self.words}{self._then}"

    @property
    def logged(self) -> str:
        count = len(self.words.split())
        return f"{self.line.logged} ({count} word{'' if count == 1 else 's'}){self._then}"

    @property
    def _then(self) -> str:
        return f" {self.line.then}" if self.line.then else ""


def miss_in(recognition) -> Miss | None:
    doubted = recognition.refused_phrase or recognition.unconfirmed_phrase
    if doubted:
        return Miss(NOT_SURE_ENOUGH, as_he_reads_it(doubted), doubted, doubted)
    if recognition.unrecognized_text:
        return Miss(NO_COMMAND, recognition.unrecognized_text, recognition.unrecognized_text)
    if recognition.silent_reading:
        return Miss(TOO_QUIET, recognition.silent_reading, recognition.silent_reading)
    return None



class NotSureOf:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._doubted: tuple[str, float] | None = None

    def keep(self, phrase: str, *, spoken_at: float) -> None:
        with self._lock:
            self._doubted = (phrase, spoken_at)

    def forget(self) -> None:
        with self._lock:
            self._doubted = None

    def accept(self, hand_on: Callable[..., None]) -> bool:
        with self._lock:
            doubted, self._doubted = self._doubted, None
        if doubted is None:
            return False
        phrase, spoken_at = doubted
        hand_on(phrase, spoken_at=spoken_at)
        return True
