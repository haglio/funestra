from __future__ import annotations

import logging
import socket
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .osr2_beat import BeatEnd

AUTO = "AUTO"
BPM = "BPM"
SYNC = "SYNC"


@dataclass
class BrokerFeed:
    lock: threading.Lock = field(default_factory=threading.Lock)
    auto_active: bool = False
    raw_bpm: float | None = None
    sync_pulse_id: int = 0


@dataclass(frozen=True)
class BrokerSnapshot:
    auto_active: bool
    raw_bpm: float | None
    sync_pulse_id: int


def snapshot(feed: BrokerFeed) -> BrokerSnapshot:
    with feed.lock:
        return BrokerSnapshot(
            auto_active=feed.auto_active,
            raw_bpm=feed.raw_bpm,
            sync_pulse_id=feed.sync_pulse_id,
        )


class BeatSender:
    def __init__(self, port: int, *, clock: Callable[[], float] = time.time,
                 again_every_s: float = 0.25) -> None:
        self._end = BeatEnd("origenerator", ports={"genau": port}, clock=clock)
        self._clock, self._again_every_s = clock, again_every_s
        self._turn = threading.Lock()
        self._driving = False
        self._bpm = 0.0
        self._came_round_at = clock()
        self._closed = threading.Event()
        threading.Thread(target=self._go_on_telling, name="beat-sender", daemon=True).start()

    def drive(self, on: bool) -> None:
        with self._turn:
            self._driving = on
            self._tell()

    def bpm(self, bpm: float) -> None:
        with self._turn:
            self._bpm = bpm
            self._tell()

    def sync(self) -> None:
        with self._turn:
            self._came_round_at = self._clock()
            self._tell()

    def close(self) -> None:
        self._closed.set()
        with self._turn:
            self._end.stop()
            self._end.close()

    def _tell(self) -> None:
        if not self._driving:
            self._end.stop()
        elif self._bpm:
            loop_seconds = 60.0 / self._bpm
            phase = (self._clock() - self._came_round_at) / loop_seconds % 1.0
            self._end.tell(phase, loop_seconds=loop_seconds)

    def _go_on_telling(self) -> None:
        while not self._closed.wait(self._again_every_s):
            with self._turn:
                if not self._closed.is_set():
                    self._tell()


_BIND_RETRY_DELAYS = (0.5, 1.0, 2.0)

_READ_TIMEOUT_S = 0.2


def apply_udp_line(feed: BrokerFeed, line: str, logger: logging.Logger) -> None:
    said = line.split(" ", 1)
    verb = said[0].upper()
    arg = said[1].strip() if len(said) > 1 else ""

    with feed.lock:
        if verb == AUTO:
            feed.auto_active = arg == "1"
            logger.info("Received AUTO %s", 1 if feed.auto_active else 0)
        elif verb == BPM:
            try:
                feed.raw_bpm = float(arg)
            except ValueError:
                logger.warning("Invalid BPM payload: %s", line)
        elif verb == SYNC:
            feed.sync_pulse_id += 1


def bind_with_retry(
    sock: socket.socket,
    address: tuple[str, int],
    stop_event: threading.Event,
    logger: logging.Logger,
    retry_delays: tuple[float, ...] = _BIND_RETRY_DELAYS,
) -> bool:
    for attempt, delay in enumerate(retry_delays, 1):
        try:
            sock.bind(address)
            return True
        except OSError as exc:
            logger.warning(
                "UDP bind attempt %d failed on %s:%s: %s — retrying in %.1fs",
                attempt, *address, exc, delay,
            )
            if stop_event.wait(delay):
                return False
    sock.bind(address)
    return True


@dataclass(frozen=True)
class UdpListener:
    host: str
    port: int
    feed: BrokerFeed
    stop_event: threading.Event
    logger: logging.Logger
    retry_delays: tuple[float, ...] = _BIND_RETRY_DELAYS


def udp_reader(listener: UdpListener) -> None:
    logger, stop_event = listener.logger, listener.stop_event
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        if not bind_with_retry(sock, (listener.host, listener.port), stop_event, logger,
                               listener.retry_delays):
            return

        sock.settimeout(_READ_TIMEOUT_S)
        logger.info("Broker UDP listener bound on %s:%s", listener.host, listener.port)

        while not stop_event.is_set():
            try:
                data, _addr = sock.recvfrom(4096)
            except TimeoutError:
                continue
            apply_udp_line(
                listener.feed, data.decode("utf-8", errors="replace").strip(), logger)
    except Exception:
        logger.exception("UDP reader failed")
    finally:
        sock.close()
