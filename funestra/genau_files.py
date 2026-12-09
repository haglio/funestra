from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from app_support.file_channel import CommandInbox

from .genau_status import GENAU_STATUS_FILENAME
from .osr2_beat import BeatEnd
from .paused_flag import PausedFlag


@dataclass(frozen=True)
class GenauFiles:
    command: Path
    paused: Path
    status: Path | None = None
    drive: Path | None = None
    beat: BeatEnd | None = None

    def commands(self, logger: logging.Logger) -> list[str]:
        return self._inbox.take(logger=logger, uppercase=False)

    def close(self) -> None:
        if "_inbox" in self.__dict__:
            self._inbox.close()

    @cached_property
    def _inbox(self) -> CommandInbox:
        return CommandInbox(self.command)

    def room_is_paused(self) -> bool:
        return self._paused_flag.read()

    @cached_property
    def _paused_flag(self) -> PausedFlag:
        return PausedFlag(self.paused)

    @property
    def status_file(self) -> Path:
        return self.status or self.command.parent / GENAU_STATUS_FILENAME
