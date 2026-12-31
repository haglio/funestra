from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from typing import Protocol

from app_support.bell import NewsListener
from app_support.file_channel import publish_whole
from app_support.threading_utils import start_daemon_thread

from .dashboard import ask

logger = logging.getLogger(__name__)

REFUSED_IS_TRIED_AGAIN_S = 0.25
_THREADS_SIDE_BY_SIDE = 3

type Heard[T] = Callable[[], list[T]]


class Follows(Protocol):
    def __call__[T](self, read: Callable[[], T | None], *,
                    rung_by: Iterable[Path]) -> Heard[T]: ...


class OffTheLoop(Protocol):
    def publish(self, path: Path, text: str) -> bool: ...

    def ask(self, command_file: Path | None, command: str) -> None: ...

    def do[T](self, work: Callable[[], T], then: Callable[[T], None] | None = None) -> None: ...

    def side_by_side(self, job: Callable[[], None]) -> None: ...

    def deliver(self) -> None: ...

    def follow[T](self, read: Callable[[], T | None], *,
                  rung_by: Iterable[Path]) -> Heard[T]: ...

    def close(self) -> None: ...


def heard_at_once[T](read: Callable[[], T | None]) -> list[T]:
    heard = read()
    return [] if heard is None else [heard]


def at_once[T](work: Callable[[], T], then: Callable[[T], None] | None = None) -> None:
    done = work()
    if then is not None:
        then(done)


def _logged_if_it_fails(job: Callable[[], None]) -> None:
    try:
        job()
    except Exception:
        logger.exception("A job handed off a Funestra's loop failed")


class AtOnce:
    def publish(self, path: Path, text: str) -> bool:
        return publish_whole(path, text)

    def ask(self, command_file: Path | None, command: str) -> None:
        ask(command_file, command)

    def do[T](self, work: Callable[[], T], then: Callable[[T], None] | None = None) -> None:
        at_once(work, then)

    def side_by_side(self, job: Callable[[], None]) -> None:
        job()

    def deliver(self) -> None:
        pass

    def follow[T](self, read: Callable[[], T | None], *,
                  rung_by: Iterable[Path]) -> Heard[T]:
        return partial(heard_at_once, read)

    def close(self) -> None:
        pass


class BehindTheLoop:
    def __init__(self) -> None:
        self._jobs: queue.SimpleQueue[Callable[[], None] | None] = queue.SimpleQueue()
        self._done: queue.SimpleQueue[Callable[[], None]] = queue.SimpleQueue()
        self._texts: dict[Path, str] = {}
        self._texts_lock = threading.Lock()
        self._refused: set[Path] = set()
        self._try_again_at = 0.0
        self._worker: threading.Thread | None = None
        self._side_by_side: ThreadPoolExecutor | None = None
        self._listening: _Listening | None = None

    def publish(self, path: Path, text: str) -> bool:
        with self._texts_lock:
            already_waiting = path in self._texts
            self._texts[path] = text
        if not already_waiting:
            self._hand_over(partial(self._publish_the_newest, path))
        return True

    def _publish_the_newest(self, path: Path) -> None:
        with self._texts_lock:
            text = self._texts.pop(path)
        if publish_whole(path, text):
            return
        with self._texts_lock:
            self._texts.setdefault(path, text)
        self._refused.add(path)
        self._try_again_at = time.monotonic() + REFUSED_IS_TRIED_AGAIN_S

    def _publish_what_was_refused(self) -> None:
        refused, self._refused = self._refused, set()
        for path in refused:
            self._publish_the_newest(path)

    def ask(self, command_file: Path | None, command: str) -> None:
        self._hand_over(partial(ask, command_file, command))

    def do[T](self, work: Callable[[], T], then: Callable[[T], None] | None = None) -> None:
        def job() -> None:
            done = work()
            if then is not None:
                self._done.put(partial(then, done))

        self._hand_over(job)

    def side_by_side(self, job: Callable[[], None]) -> None:
        if self._side_by_side is None:
            self._side_by_side = ThreadPoolExecutor(
                _THREADS_SIDE_BY_SIDE, thread_name_prefix="funestra-side-by-side")
        self._side_by_side.submit(_logged_if_it_fails, job)

    def deliver(self) -> None:
        while True:
            try:
                hand_back = self._done.get_nowait()
            except queue.Empty:
                return
            hand_back()

    def follow[T](self, read: Callable[[], T | None], *,
                  rung_by: Iterable[Path]) -> Heard[T]:
        if self._listening is None:
            self._listening = _Listening()
        return self._listening.follow(read, rung_by)

    def close(self) -> None:
        if self._listening is not None:
            self._listening.stop()
            self._listening = None
        if self._side_by_side is not None:
            self._side_by_side.shutdown(cancel_futures=True)
            self._side_by_side = None
        if self._worker is None:
            return
        self._jobs.put(None)
        self._worker.join()
        self._worker = None

    def _hand_over(self, job: Callable[[], None]) -> None:
        if self._worker is None:
            self._worker = start_daemon_thread(target=self._work, name="funestra-off-the-loop")
        self._jobs.put(job)

    def _work(self) -> None:
        while (job := self._next_job()) is not None:
            _logged_if_it_fails(job)
        self._publish_what_was_refused()

    def _next_job(self) -> Callable[[], None] | None:
        if not self._refused:
            return self._jobs.get()
        try:
            return self._jobs.get(timeout=max(0.0, self._try_again_at - time.monotonic()))
        except queue.Empty:
            return self._publish_what_was_refused


class _Followed[T]:
    def __init__(self, read: Callable[[], T | None]) -> None:
        self._read = read
        self._heard: queue.SimpleQueue[T] = queue.SimpleQueue()

    def listen(self) -> None:
        try:
            heard = self._read()
        except Exception:
            logger.exception("A file a Funestra follows could not be read")
            return
        if heard is not None:
            self._heard.put(heard)

    def take(self) -> list[T]:
        taken: list[T] = []
        while True:
            try:
                taken.append(self._heard.get_nowait())
            except queue.Empty:
                return taken


class _Listening:
    def __init__(self) -> None:
        self._followed: tuple[_Followed, ...] = ()
        self._news = NewsListener(self._listen, name="funestra-listening")

    def follow[T](self, read: Callable[[], T | None], rung_by: Iterable[Path]) -> Heard[T]:
        followed = _Followed(read)
        self._followed = (*self._followed, followed)
        for path in rung_by:
            self._news.listen_to(path)
        self._news.ring()
        return followed.take

    def _listen(self) -> None:
        for followed in self._followed:
            followed.listen()

    def stop(self) -> None:
        self._news.close()
