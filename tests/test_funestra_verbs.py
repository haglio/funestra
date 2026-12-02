from __future__ import annotations

from pathlib import Path

import pytest

from funestra import funestra_verbs
from funestra.funestra_verbs import (
    SET_SPEED,
    SET_VOLUME,
    SPEED_DOWN,
    SPEED_UP,
    playback_rate,
    set_volume,
)
from funestra.playlist import PlaylistItem, item_from_line


def _spellings() -> dict[str, str]:
    return {name: value for name, value in vars(funestra_verbs).items()
            if name.isupper() and not name.startswith("_") and isinstance(value, str)}


def test_every_verb_is_spelled_as_a_registry_looks_it_up_upper_cased_and_split_at_the_first_space():
    for name, spelling in _spellings().items():
        assert spelling == name, f"{name} is spelled {spelling!r}"
        assert spelling == spelling.upper()
        assert " " not in spelling


def test_no_two_verbs_share_a_spelling():
    spellings = list(_spellings().values())
    assert len(spellings) == len(set(spellings))


@pytest.mark.parametrize(("spell", "verb"), [
    (funestra_verbs.play_file, funestra_verbs.PLAY_FILE),
    (funestra_verbs.play_next, funestra_verbs.PLAY_NEXT),
])
def test_a_verb_naming_an_item_carries_it_as_the_playlist_would(spell, verb):
    item = PlaylistItem(Path("C:/vids/My Clip.mp4"), Path("C:/scripts/My Clip.funscript"))

    line = spell(item)

    keyword, _, value = line.partition(" ")
    assert keyword == verb
    assert item_from_line(value) == item


def test_a_pace_is_read_as_the_seconds_it_names():
    assert funestra_verbs.pace_seconds("2.5") == 2.5
    assert funestra_verbs.pace_seconds("0") == 0.0


@pytest.mark.parametrize("value", ["-1", "soon", "", "inf", "nan"])
def test_a_value_that_names_no_pace_is_refused(value):
    assert funestra_verbs.pace_seconds(value) is None


class TestAStepToAnotherVersionOfTheItemOnScreen:
    def test_a_step_forward_carries_the_family_in_the_sources_order_the_whole_family_so_the_funestra_steps_from_whichever_file_it_has_up(self):
        versions = [Path("C:/vids/clip_topaz.mp4"), Path("C:/vids/clip.mp4")]

        line = funestra_verbs.step_version(1, versions)

        keyword, _, value = line.partition(" ")
        assert keyword == funestra_verbs.NEXT_VERSION
        assert funestra_verbs.version_items(value) == [PlaylistItem(path) for path in versions]

    def test_a_step_back_is_the_other_verb(self):
        line = funestra_verbs.step_version(-1, [Path("C:/vids/clip_topaz.mp4"), Path("C:/vids/clip.mp4")])

        assert line.partition(" ")[0] == funestra_verbs.PREV_VERSION

    def test_a_value_naming_nothing_carries_no_versions(self):
        assert funestra_verbs.version_items("") == []

    def test_a_family_carries_what_rides_with_each_version_as_a_playlist_line_would(self):
        family = [PlaylistItem(Path("C:/vids/clip_topaz.mp4"), Path("C:/vids/clip_topaz.funscript"),
                               ((0.1, 0.2, 0.3, 0.4),)),
                  PlaylistItem(Path("C:/vids/clip.mp4"))]

        line = funestra_verbs.step_version(1, family)

        assert funestra_verbs.version_items(line.partition(" ")[2]) == family


@pytest.mark.parametrize(("action", "verb"), [
    ("speed_up", SPEED_UP),
    ("speed_down", SPEED_DOWN),
    ("speed_min", f"{SET_SPEED} min"),
    ("speed_max", f"{SET_SPEED} max"),
    ("speed_50", f"{SET_SPEED} 0.5"),
    ("speed_175", f"{SET_SPEED} 1.75"),
])
def test_a_playback_speed_action_names_the_verb_that_sets_the_rate(action, verb):
    assert playback_rate(action) == verb


@pytest.mark.parametrize("action", ["speed_fast", "speed", "next"])
def test_an_action_that_names_no_speed_has_no_rate(action):
    assert playback_rate(action) is None


def test_a_sound_level_is_sent_with_whether_it_is_muted():
    assert set_volume(40, muted=True) == f"{SET_VOLUME} 40 1"
