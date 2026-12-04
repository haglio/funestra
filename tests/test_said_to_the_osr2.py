from __future__ import annotations

import pytest

from funestra.said_to_a_funestra import SAID_TO_A_FUNESTRA
from funestra.said_to_the_osr2 import FASTER, SAID_TO_THE_OSR2, SLOWER, Osr2Speed


@pytest.mark.parametrize(("said", "speed"), [
    ("osr two speed up", FASTER),
    ("o s r two slow down", SLOWER),
    ("oh es are two speed down", SLOWER),
    ("robot hand speed up", FASTER),
    ("robot hand min speed", Osr2Speed(percent=0)),
    ("osr two max speed", Osr2Speed(percent=100)),
    ("robot hand speed seventy", Osr2Speed(percent=70)),
])
def test_a_speed_said_with_the_osr2s_name_is_the_osr2s_speed(said, speed):
    assert SAID_TO_THE_OSR2[said] == speed


def test_no_phrase_is_both_the_osr2s_speed_and_a_funestras():
    assert not set(SAID_TO_THE_OSR2) & set(SAID_TO_A_FUNESTRA)
