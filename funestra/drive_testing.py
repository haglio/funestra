from __future__ import annotations

import builtins
import io
import os
from collections import Counter
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch

_WHAT_NO_ERROR_HANDLER_CATCHES = BaseException


class DriveNeverAnswered(_WHAT_NO_ERROR_HANDLER_CATCHES):
    pass


_QUESTIONS = (
    (os, "stat"), (os, "lstat"),
    (os.path, "isfile"), (os.path, "isdir"), (os.path, "islink"),
    (os.path, "exists"), (os.path, "lexists"),
    (os.path, "getmtime"), (os.path, "getsize"), (os.path, "getctime"),
    (os.path, "realpath"),
)


@contextmanager
def files_that_never_answer(folder: Path) -> Iterator[None]:
    silent = {
        os.path.normcase(str(path)) for path in folder.rglob("*") if path.is_file()
    }

    def never(real):
        def asked(path, *args, **kwargs):
            try:
                spelled = os.path.normcase(os.fspath(path))
            except TypeError:
                spelled = ""
            if spelled in silent:
                raise DriveNeverAnswered(spelled)
            return real(path, *args, **kwargs)

        return asked

    with ExitStack() as stack:
        for module, name in _QUESTIONS:
            stack.enter_context(patch.object(module, name, never(getattr(module, name))))
        yield


@contextmanager
def folders_listed() -> Iterator[list[str]]:
    read: list[str] = []
    real = os.scandir

    def listing(where="."):
        read.append(str(where))
        return real(where)

    with patch.object(os, "scandir", listing):
        yield read


_LOOKS = {
    os: ("stat", "scandir", "listdir"),
    os.path: ("exists", "isfile", "isdir"),
    builtins: ("open",),
    io: ("open",),
}


class DiskLooks:
    def __init__(self, monkeypatch, under: Path) -> None:
        self._under = os.path.normcase(os.path.abspath(under))
        self.made: Counter[str] = Counter()
        for module, names in _LOOKS.items():
            for name in names:
                monkeypatch.setattr(module, name, self._counting(name, getattr(module, name)))

    def _counting(self, name: str, look):
        def counted(path=".", *args, **kwargs):
            if isinstance(path, (str, os.PathLike)) and self._is_under(path):
                self.made[name] += 1
            return look(path, *args, **kwargs)
        return counted

    def _is_under(self, path: str | os.PathLike) -> bool:
        spelled = os.path.normcase(os.path.abspath(os.fspath(path)))
        return spelled == self._under or spelled.startswith(self._under + os.sep)

    @property
    def total(self) -> int:
        return sum(self.made.values())
