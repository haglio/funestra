from __future__ import annotations

from funestra.omnipause import (
    DURING_OMNIPAUSE,
    HEARD_DURING_OMNIPAUSE,
    KEYS_LIVE_DURING_OMNIPAUSE,
    VoiceHold,
    VoiceHolds,
    ignored,
)
from funestra.said_to_either_app import PAUSE, PLAY, QUIT, RELIEF


def test_omnipause_hears_only_play_quit_and_stop():
    assert {PLAY, QUIT, RELIEF} == HEARD_DURING_OMNIPAUSE
    assert PAUSE not in DURING_OMNIPAUSE.heard


def test_a_word_omnipause_leaves_unheard_says_it_was_ignored_during_omnipause():
    assert DURING_OMNIPAUSE.ignored("next") == "ignored during OmniPause: next"


def test_any_ignored_line_says_why_and_what_was_said():
    assert ignored("while the headset is off", "next") == "ignored while the headset is off: next"


def test_a_hold_can_hear_an_apps_own_verbs_beside_the_pauses():
    hold = DURING_OMNIPAUSE.also_hearing({"enter_vr"})
    assert hold.heard == HEARD_DURING_OMNIPAUSE | {"enter_vr"}
    assert hold.ignored_while == DURING_OMNIPAUSE.ignored_while


def test_a_hold_is_judged_as_of_the_moment_the_words_were_said():
    holds = VoiceHolds()
    holds.change(DURING_OMNIPAUSE, at=10.0)
    holds.change(None, at=20.0)

    assert holds.when(5.0) is None
    assert holds.when(15.0) is DURING_OMNIPAUSE
    assert holds.when(25.0) is None
    assert holds.now is None


def test_the_same_hold_twice_is_one_change():
    holds = VoiceHolds()
    other = VoiceHold(frozenset({QUIT}), "while not wearing headset")
    holds.change(DURING_OMNIPAUSE, at=1.0)
    holds.change(DURING_OMNIPAUSE, at=2.0)
    holds.change(other, at=3.0)

    assert holds.when(2.5) is DURING_OMNIPAUSE
    assert holds.now is other


def test_only_esc_shift_esc_and_quit_stay_live_on_the_keys_during_omnipause():
    assert KEYS_LIVE_DURING_OMNIPAUSE == ("Esc", "Shift+Esc", "Ctrl+Alt+Q")
