from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from shared_ui.message_shape import answering_his_command, is_answering_his_command

from .file_channel import append_command

HEARD = " heard"


def marked_if_heard(verb: str) -> str:
    return verb + HEARD if is_answering_his_command() else verb


def tell_a_funestra(channel: Path, verb: str) -> bool:
    return append_command(Path(channel), marked_if_heard(verb))


@contextmanager
def answered_as_told(command: str) -> Iterator[str]:
    said = command.rstrip()
    if not said.endswith(HEARD):
        yield command
        return
    with answering_his_command():
        yield said.removesuffix(HEARD)
