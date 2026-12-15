from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

from shared_ui.message_shape import answering_his_command, is_answering_his_command

from .file_channel import append_command
from .funestra_verbs import SET_MAX_INTENSITY
from .funscripts_verb import SET_FUNSCRIPTS_ON

HEARD = " heard"


def marked_if_heard(verb: str) -> str:
    return verb + HEARD if is_answering_his_command() else verb


def tell_a_funestra(channel: Path, verb: str) -> bool:
    return append_command(Path(channel), marked_if_heard(verb))


def tell_the_max_intensity(channels: Iterable[Path], max_intensity: int) -> None:
    for channel in channels:
        tell_a_funestra(channel, f"{SET_MAX_INTENSITY} {max_intensity}")


def tell_funscripts_on(channels: Iterable[Path], *, on: bool) -> None:
    for channel in channels:
        tell_a_funestra(channel, f"{SET_FUNSCRIPTS_ON} {int(on)}")


@contextmanager
def answered_as_told(command: str) -> Iterator[str]:
    said = command.rstrip()
    if not said.endswith(HEARD):
        yield command
        return
    with answering_his_command():
        yield said.removesuffix(HEARD)
