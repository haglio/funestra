from __future__ import annotations

import pytest

from funestra.as_he_reads_it import as_he_reads_it


@pytest.mark.parametrize(("heard", "shown"), [
    ("un park", "unpark"),
    ("un mute portrait", "unmute portrait"),
    ("h i on", "H I on"),
    ("h i off", "H I off"),
    ("o s r two control off", "OSR2 control off"),
    ("oh es are two control off", "OSR2 control off"),
    ("osr two off", "OSR2 off"),
    ("enter v r", "enter VR"),
    ("jump to fun script", "jump to funscript"),
    ("fun scripts on", "funscripts on"),
    ("next", "next"),
    ("go now mode", "genau mode"),
])
def test_a_phrase_is_shown_in_one_spelling_however_the_recognizer_writes_it(heard, shown):
    assert as_he_reads_it(heard) == shown


def test_letters_that_only_end_one_word_and_start_another_are_left_alone():
    assert as_he_reads_it("with i on") == "with i on"
