from __future__ import annotations

import socket

import pytest
from app_support import ports
from app_support.ports import GENAU_UDP

from funestra.osr2_beat import (
    BEAT_PORTS_ENV,
    BEAT_TOLD_AGAIN_WITHIN_S,
    ORIGENERATOR_HEARS_THE_BEAT,
    SHOWING_HEARD_FOR_S,
    SHOWING_TOLD_AGAIN_EVERY_S,
    BeatEnd,
    DeviceMoving,
    FlickShowing,
    Osr2Beat,
    beat_ports,
    the_phase_showing,
)


class _Clock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def _ends(clock=None):
    clock = clock or _Clock(100.0)
    genau = BeatEnd("genau", ports={"genau": 0}, clock=clock)
    origenerator = BeatEnd("origenerator", ports={"genau": genau.port, "origenerator": 0},
                           clock=clock)
    return genau, origenerator, clock


def test_a_told_beat_is_heard_where_its_loop_has_got_to():
    genau, origenerator, _clock = _ends()
    try:
        origenerator.tell(0.25, loop_seconds=2.0)

        heard = genau.heard(now=100.5, waiting_up_to=2.0)

        assert heard.by == "origenerator"
        assert heard.phase_at(100.5) == 0.5
        assert heard.phase_at(102.0) == 0.25
    finally:
        genau.close()
        origenerator.close()


def _with_ends(test):
    genau, origenerator, clock = _ends()
    try:
        test(genau, origenerator, clock)
    finally:
        genau.close()
        origenerator.close()


def test_a_beat_told_while_the_controls_are_paused_stands_still():
    def test(genau, origenerator, _clock):
        origenerator.tell(0.25, loop_seconds=0.0)
        assert genau.heard(now=100.5, waiting_up_to=2.0).phase_at(100.5) == 0.25
    _with_ends(test)


def test_no_beat_is_heard_where_none_was_told():
    def test(genau, _origenerator, _clock):
        assert genau.heard(now=100.0) is None
    _with_ends(test)


def test_a_beat_its_controls_stopped_telling_is_no_longer_heard():
    def test(genau, origenerator, _clock):
        origenerator.tell(0.0, loop_seconds=1.0)

        assert genau.heard(now=100.0 + BEAT_TOLD_AGAIN_WITHIN_S, waiting_up_to=2.0) is not None
        assert genau.heard(now=100.1 + BEAT_TOLD_AGAIN_WITHIN_S) is None
    _with_ends(test)


def test_controls_tell_their_beat_only_when_the_last_told_beat_no_longer_says_where_they_are():
    def test(genau, origenerator, clock):
        origenerator.tell(0.0, loop_seconds=2.0)
        assert genau.heard(now=100.0, waiting_up_to=2.0).at == 100.0

        clock.now = 100.2
        origenerator.tell(0.1, loop_seconds=2.0)
        assert genau.heard(now=clock.now, waiting_up_to=0.2).at == 100.0

        origenerator.tell(0.6, loop_seconds=2.0)
        assert genau.heard(now=clock.now, waiting_up_to=2.0) == Osr2Beat("origenerator", 0.6, 100.2, 2.0)
    _with_ends(test)


def test_controls_tell_their_beat_again_when_its_pace_changes():
    def test(genau, origenerator, clock):
        origenerator.tell(0.0, loop_seconds=2.0)
        genau.heard(now=clock.now, waiting_up_to=2.0)

        origenerator.tell(0.0, loop_seconds=1.0)

        assert genau.heard(now=clock.now, waiting_up_to=2.0).loop_seconds == 1.0
    _with_ends(test)


def test_controls_tell_their_beat_again_before_it_could_be_taken_for_stopped():
    def test(genau, origenerator, clock):
        origenerator.tell(0.0, loop_seconds=4.0)
        genau.heard(now=clock.now, waiting_up_to=2.0)

        clock.now = 100.0 + BEAT_TOLD_AGAIN_WITHIN_S / 2
        origenerator.tell(0.125, loop_seconds=4.0)

        assert genau.heard(now=clock.now, waiting_up_to=2.0).at == clock.now
    _with_ends(test)


def test_controls_that_stop_leave_no_beat_to_follow():
    def test(genau, origenerator, clock):
        origenerator.tell(0.0, loop_seconds=2.0)
        genau.heard(now=clock.now, waiting_up_to=2.0)

        origenerator.stop()

        assert genau.heard(now=clock.now, waiting_up_to=2.0) is None
    _with_ends(test)


def test_controls_that_were_not_telling_say_nothing_when_they_stop():
    def test(genau, origenerator, clock):
        origenerator.stop()

        assert genau.heard(now=clock.now, waiting_up_to=0.2) is None
    _with_ends(test)


def test_controls_that_stop_leave_a_beat_other_controls_told_where_it_is():
    clock = _Clock(100.0)
    origenerator = BeatEnd("origenerator", ports={"origenerator": 0}, clock=clock)
    genau = BeatEnd("genau", ports={"origenerator": origenerator.port, "genau": 0}, clock=clock)
    elsewhere = BeatEnd("elsewhere", ports={"origenerator": origenerator.port}, clock=clock)
    try:
        elsewhere.tell(0.0, loop_seconds=2.0)
        origenerator.heard(now=clock.now, waiting_up_to=2.0)
        genau.tell(0.5, loop_seconds=2.0)
        origenerator.heard(now=clock.now, waiting_up_to=2.0)

        genau.stop()

        assert origenerator.heard(now=clock.now, waiting_up_to=2.0).by == "elsewhere"
    finally:
        for end in (origenerator, genau, elsewhere):
            end.close()


def test_controls_never_hear_their_own_beat():
    clock = _Clock(100.0)
    genau = BeatEnd("genau", ports={"genau": 0}, clock=clock)
    try:
        genau.tell(0.0, loop_seconds=2.0)

        assert genau.heard(now=clock.now, waiting_up_to=0.2) is None
    finally:
        genau.close()


def test_what_is_no_beat_is_not_heard_as_one():
    def test(genau, _origenerator, clock):
        stray = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        stray.sendto(b"L0500", ("127.0.0.1", genau.port))
        stray.close()

        assert genau.heard(now=clock.now, waiting_up_to=2.0) is None
    _with_ends(test)


def test_genau_and_origenerator_each_hear_the_beat_on_a_port_of_their_own(monkeypatch):
    monkeypatch.delenv(BEAT_PORTS_ENV)

    assert beat_ports() == {"genau": GENAU_UDP, "origenerator": ORIGENERATOR_HEARS_THE_BEAT}
    assert ORIGENERATOR_HEARS_THE_BEAT not in vars(ports).values()


def test_a_beat_port_another_program_holds_leaves_the_controls_able_to_tell():
    clock = _Clock(100.0)
    genau = BeatEnd("genau", ports={"genau": 0}, clock=clock)
    second = BeatEnd("genau", ports={"genau": genau.port}, clock=clock)
    listener = BeatEnd("origenerator", ports={"origenerator": 0}, clock=clock)
    teller = BeatEnd("genau", ports={"genau": genau.port, "origenerator": listener.port},
                     clock=clock)
    try:
        assert second.heard(now=clock.now) is None
        teller.tell(0.0, loop_seconds=2.0)
        assert listener.heard(now=clock.now, waiting_up_to=2.0).by == "genau"
    finally:
        for end in (genau, second, listener, teller):
            end.close()


@pytest.mark.parametrize(("flipped", "phase"), [(False, 0.4375), (True, 0.9375)])
def test_a_moment_of_the_stroke_is_the_phase_its_frame_shows_at(flipped, phase):
    assert the_phase_showing(750, frame_count=8, frames_per_second=4.0, flipped=flipped) == phase


def test_the_device_is_heard_on_its_way_to_where_the_controls_sent_it():
    def test(genau, origenerator, clock):
        origenerator.tell(0.0, loop_seconds=2.0, moving=DeviceMoving(0.2, 0.6, 0.04))

        heard = genau.heard(now=clock.now, waiting_up_to=2.0)

        assert [heard.height_at(100.0 + late) for late in (0.0, 0.02, 0.04, 0.5)] == (
            pytest.approx([0.2, 0.4, 0.6, 0.6]))
    _with_ends(test)


def test_a_device_standing_still_is_heard_where_it_stands():
    def test(genau, origenerator, clock):
        origenerator.tell(0.0, loop_seconds=0.0, moving=DeviceMoving(0.3, 0.3, 0.0))

        assert genau.heard(now=clock.now, waiting_up_to=2.0).height_at(100.4) == 0.3
    _with_ends(test)


def test_controls_tell_again_the_moment_the_device_is_sent_elsewhere():
    def test(genau, origenerator, clock):
        origenerator.tell(0.0, loop_seconds=0.0, moving=DeviceMoving(0.2, 0.2, 0.04))
        genau.heard(now=clock.now, waiting_up_to=2.0)

        origenerator.tell(0.0, loop_seconds=0.0, moving=DeviceMoving(0.2, 0.3, 0.04))

        assert genau.heard(now=clock.now, waiting_up_to=2.0).moving.toward == 0.3
    _with_ends(test)


def test_the_stroke_genau_shows_is_heard_by_the_app_it_is_sent_to():
    def test(genau, origenerator, clock):
        showing = FlickShowing("C:/flicks/flick one.mp4", frame=3, frame_count=8, frames_per_second=4.0,
                               flipped=True)
        origenerator.show(showing)

        assert genau.flick_showing(now=clock.now, waiting_up_to=2.0) == showing
    _with_ends(test)


_A_STROKE = FlickShowing("C:/flicks/flick one.mp4", frame=3, frame_count=8, frames_per_second=4.0,
                         flipped=False)


def test_genau_showing_nothing_any_more_is_heard_as_nothing_showing():
    def test(genau, origenerator, clock):
        origenerator.show(_A_STROKE)
        genau.flick_showing(now=clock.now, waiting_up_to=2.0)

        origenerator.show(None)

        assert genau.flick_showing(now=clock.now, waiting_up_to=2.0) is None
    _with_ends(test)


def test_what_genau_shows_is_sent_again_only_once_it_changes_or_a_second_has_gone_by():
    listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    listener.bind(("127.0.0.1", 0))
    marker = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    clock = _Clock(100.0)
    genau = BeatEnd("genau", ports={"origenerator": listener.getsockname()[1]}, clock=clock)
    flipped = FlickShowing(_A_STROKE.flick, frame=3, frame_count=8, frames_per_second=4.0, flipped=True)

    def sent() -> int:
        marker.sendto(b"marker", listener.getsockname())
        count = 0
        while listener.recv(4096) != b"marker":
            count += 1
        return count
    try:
        genau.show(_A_STROKE)
        genau.show(_A_STROKE)
        first = sent()
        clock.now += SHOWING_TOLD_AGAIN_EVERY_S
        genau.show(_A_STROKE)
        a_second_on = sent()
        genau.show(flipped)
        changed = sent()
    finally:
        genau.close()
        marker.close()
        listener.close()

    assert (first, a_second_on, changed) == (1, 1, 1)


def test_a_stroke_genau_stopped_saying_it_shows_is_no_longer_heard():
    def test(genau, origenerator, clock):
        origenerator.show(_A_STROKE)
        genau.flick_showing(now=clock.now, waiting_up_to=2.0)

        assert genau.flick_showing(now=clock.now + SHOWING_HEARD_FOR_S + 0.1) is None
    _with_ends(test)
