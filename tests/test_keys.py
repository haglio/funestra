from __future__ import annotations

import pytest

from funestra.keys import FUN_TIME_HOTKEYS, meaning


def test_fun_time_reads_each_satellites_step_keys_as_that_satellites_commands():
    assert (FUN_TIME_HOTKEYS["Left"], FUN_TIME_HOTKEYS["a"]) == ("portrait_prev", "landscape_prev")


@pytest.mark.parametrize(("name", "held", "action"), [
    ("left", (), "prev"),
    ("a", (), "prev"),
    ("m", (), "prev"),
    ("down", (), "lock"),
    (",", (), "lock"),
    ("k", (), "trash"),
    ("up", ("shift",), "cycle_version"),
    ("w", ("ctrl",), "hud_up"),
    ("d", ("alt",), "nav_right"),
    ("e", (), "loop"),
    ("home", (), "loop"),
    ("f", (), "favorites_toggle"),
    ("j", (), "speed_down"),
    ("u", (), "robot_hand_center_down"),
    ("return", (), "voice_accept"),
    ("escape", ("shift",), "relief_omnipause"),
])
def test_standalones_one_funestra_reads_every_funestras_keys_as_its_own(name, held, action):
    assert meaning(name, held) == action


def test_a_key_the_table_does_not_name_means_nothing():
    assert meaning("x", ()) is None


def test_space_means_nothing_in_either_app():
    assert meaning("space", ()) is None
    assert "Space" not in FUN_TIME_HOTKEYS
