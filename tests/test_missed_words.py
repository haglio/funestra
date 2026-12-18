from __future__ import annotations

from dataclasses import dataclass

import pytest

from funestra.missed_words import (
    DID_NOT_CATCH_IT,
    NO_COMMAND,
    NOT_SURE_ENOUGH,
    TOO_QUIET,
    NotSureOf,
    miss_in,
)


@dataclass(frozen=True)
class Recognition:
    refused_phrase: str = ""
    unconfirmed_phrase: str = ""
    unrecognized_text: str | None = None
    silent_reading: str = ""


@pytest.mark.parametrize("recognition", [
    Recognition(refused_phrase="un park"), Recognition(unconfirmed_phrase="un park")])
def test_a_command_it_doubts_is_shown_as_he_reads_it_with_enter_to_accept(recognition):
    miss = miss_in(recognition)

    assert (miss.line, miss.doubted) == (NOT_SURE_ENOUGH, "un park")
    assert miss.shown == "not sure enough of: unpark (press Enter to accept)"
    assert miss.logged == "not sure enough of a command (1 word) (press Enter to accept)"


def test_words_that_are_no_command_say_so_with_the_words():
    miss = miss_in(Recognition(unrecognized_text="purple monkey"))

    assert (miss.line, miss.doubted) == (NO_COMMAND, "")
    assert miss.shown == "unrecognized voice command: purple monkey"
    assert miss.logged == "unrecognized voice command (2 words)"


def test_words_too_quiet_to_act_on_say_so_with_the_words():
    miss = miss_in(Recognition(silent_reading="next"))

    assert miss.line == TOO_QUIET
    assert miss.shown == "too quiet to act on: next"


@pytest.mark.parametrize("recognition", [Recognition(), Recognition(unrecognized_text="")])
def test_a_sound_with_nothing_to_read_is_no_miss_with_words(recognition):
    assert miss_in(recognition) is None


def test_a_sound_with_no_words_is_not_caught_in_the_words_both_apps_show():
    assert DID_NOT_CATCH_IT == "couldn't catch what you said"



def _accepted(not_sure_of: NotSureOf) -> list[tuple[str, float]]:
    handed_on: list[tuple[str, float]] = []
    not_sure_of.accept(lambda phrase, *, spoken_at: handed_on.append((phrase, spoken_at)))
    return handed_on


def test_enter_hands_on_the_last_doubted_phrase_once_with_when_it_was_said():
    not_sure_of = NotSureOf()
    not_sure_of.keep("un park", spoken_at=4.0)
    not_sure_of.keep("next", spoken_at=7.5)

    assert (_accepted(not_sure_of), _accepted(not_sure_of)) == ([("next", 7.5)], [])


def test_enter_says_whether_there_was_a_doubted_phrase_to_accept():
    not_sure_of = NotSureOf()
    not_sure_of.keep("next", spoken_at=7.5)

    assert [not_sure_of.accept(lambda phrase, *, spoken_at: None) for _ in range(2)] == [
        True, False]


def test_a_forgotten_doubt_leaves_nothing_for_enter():
    not_sure_of = NotSureOf()
    not_sure_of.keep("next", spoken_at=7.5)

    not_sure_of.forget()

    assert _accepted(not_sure_of) == []
