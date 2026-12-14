import pytest

from funestra.testing import FakeOsr2


def test_a_move_says_where_it_heads_and_how_long_it_lasts():
    osr2 = FakeOsr2()

    osr2.at(1.0).send("L09999I250")

    assert osr2.heading_to == pytest.approx(100.0)
    assert osr2.lasts_s == pytest.approx(0.25)
