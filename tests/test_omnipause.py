from __future__ import annotations

import pytest
from app_support import osr2_hold

from funestra.main_hud import OSR2_DRIVING, OSR2_PARKED, OSR2_RETRACTED
from funestra.omnipause import (
    DURING_OMNIPAUSE,
    ENTER,
    HEARD_DURING_OMNIPAUSE,
    KEYS_LIVE_DURING_OMNIPAUSE,
    LEAVE,
    TOGGLE,
    Turn,
    VoiceHold,
    VoiceHolds,
    ignored,
    turn,
    turn_the_room,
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


def test_a_toggle_pauses_a_room_that_is_playing():
    assert turn(TOGGLE, paused=False) == Turn(paused=True, osr2_told=osr2_hold.PARK)


def test_a_toggle_plays_a_room_that_is_paused():
    assert turn(TOGGLE, paused=True).paused is False


def test_pausing_again_keeps_the_room_paused_and_the_osr2_parked():
    assert turn(ENTER, paused=True) == Turn(paused=True, osr2_told=osr2_hold.PARK)


def test_playing_hands_the_osr2_back_unless_a_hold_is_keeping_it():
    told = {control: turn(LEAVE, paused=True, osr2_control=control).osr2_told
            for control in (OSR2_DRIVING, OSR2_PARKED, OSR2_RETRACTED)}
    assert told == {OSR2_DRIVING: osr2_hold.RESUME, OSR2_PARKED: osr2_hold.PARK,
                    OSR2_RETRACTED: osr2_hold.RETRACT}


def test_a_turn_names_itself_in_the_log():
    assert turn(ENTER, paused=False).log_line == "OmniPause: entering"
    assert turn(LEAVE, paused=True).log_line == "OmniPause: leaving"


def test_an_unknown_action_is_refused():
    with pytest.raises(ValueError, match="sideways"):
        turn("sideways", paused=False)


def test_turning_the_room_tells_everything_in_it_the_turn_in_order():
    heard = []
    the_turn = turn_the_room(TOGGLE, paused=False, told=(
        lambda turned: heard.append(("first", turned)),
        lambda turned: heard.append(("second", turned))))
    assert heard == [("first", the_turn), ("second", the_turn)]
    assert the_turn.paused is True
