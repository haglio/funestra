from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from mpv_library_fake import SHUTDOWN, FakeMpvLibrary
from test_mpv_control import FakeMpv
from test_mpv_station import FakeStationMpv

from funestra import mpv_engine, render_engine
from funestra.mpv_engine import MpvEngine, MpvStation
from funestra.render_engine import MpvRenderEngine


@pytest.mark.parametrize(("open_one", "fake"), [
    (lambda: MpvEngine(4242), FakeMpv),
    (lambda: MpvRenderEngine(lambda _name: 0), FakeMpv),
    (lambda: MpvStation.opened([Path("alpha.mp4")]), FakeStationMpv),
], ids=["on a window", "in the headset", "for the radio"])
def test_mpv_sends_no_events_to_the_client_python_mpv_never_reads_or_its_queue_fills_over_a_few_hundred_files(
        monkeypatch, open_one, fake):
    library = FakeMpvLibrary(
        lambda **options: fake(**options) if fake is FakeStationMpv else fake(),
        MpvGlGetProcAddressFn=lambda function: function,
        MpvRenderContext=lambda *_args, **_params: SimpleNamespace())
    monkeypatch.setattr(mpv_engine, "_import_mpv", lambda: library)
    monkeypatch.setattr(render_engine, "_import_mpv", lambda: library)

    open_one()

    assert library.events_sent_to_the_client_nobody_reads == [{SHUTDOWN}]
