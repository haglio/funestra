from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from funestra.flick_cache import DecodeRequestState, FlickCacheStore
from funestra.flick_loader import FlickLoadController, FlickLoadParts


class JobStarter:
    def __init__(self):
        self.calls: list[tuple[object, tuple[Path, int], str]] = []

    def __call__(self, *, target, args: tuple[Path, int], name: str) -> None:
        self.calls.append((target, args, name))


def _make_loader(*, current_flick_path: Path | None = None, decode_flick=lambda _path: ["f0", "f1"]):
    flick_store = FlickCacheStore(limit=2)
    load_state = DecodeRequestState()
    prefetch_state = DecodeRequestState()
    starter = JobStarter()
    logger = MagicMock()
    active_loaded: list[str] = []

    controller = FlickLoadController(FlickLoadParts(
        flick_store=flick_store,
        load_state=load_state,
        prefetch_state=prefetch_state,
        current_flick_path_getter=lambda: current_flick_path,
        decode_flick=decode_flick,
        start_thread=starter,
        logger=logger,
        on_active_flick_loaded=lambda: active_loaded.append("ready"),
    ))
    return controller, flick_store, load_state, prefetch_state, starter, logger, active_loaded


def test_request_flick_load_adopts_decoded_frames_without_starting_job():
    path = Path("demo.mp4")
    controller, flick_store, _load_state, _prefetch_state, starter, _logger, _active_loaded = _make_loader()
    flick_store.decoded_frame_cache[path] = ["f0", "f1"]

    controller.request_flick_load(path)

    assert path in flick_store.flick_cache
    assert starter.calls == []


def test_request_flick_load_starts_background_job():
    path = Path("demo.mp4")
    controller, _flick_store, load_state, _prefetch_state, starter, _logger, _active_loaded = _make_loader()

    controller.request_flick_load(path)

    assert load_state.loading is True
    assert [(call[1], call[2]) for call in starter.calls] == [((path, 1), "genau-loader")]


def test_a_decode_thread_hands_nothing_over_itself_so_frames_are_taken_up_only_where_the_frame_loop_adopts_them():
    path = Path("demo.mp4")
    controller, flick_store, _load_state, _prefetch_state, starter, _logger, active_loaded = _make_loader(current_flick_path=path)
    controller.request_flick_load(path)
    ((decode, args, _name),) = starter.calls

    decode(*args)

    assert path not in flick_store.flick_cache
    assert active_loaded == []
    controller.adopt_loaded_flick_if_ready()
    assert path in flick_store.flick_cache


def test_adopt_loaded_flick_if_ready_promotes_frames_and_notifies_current_flick():
    path = Path("demo.mp4")
    controller, flick_store, load_state, _prefetch_state, _starter, _logger, active_loaded = _make_loader(current_flick_path=path)
    request_id = load_state.begin(path)
    load_state.record_success(path, ["f0", "f1"], request_id)

    controller.adopt_loaded_flick_if_ready()

    assert path in flick_store.flick_cache
    assert flick_store.flick_cache[path]["frames"] == ["f0", "f1"]
    assert active_loaded == ["ready"]


def test_adopt_loaded_flick_if_ready_takes_up_nothing_from_a_failed_decode():
    path = Path("demo.mp4")
    controller, flick_store, load_state, _prefetch_state, _starter, _logger, active_loaded = _make_loader(current_flick_path=path)
    request_id = load_state.begin(path)
    load_state.record_error(path, "boom", request_id)

    controller.adopt_loaded_flick_if_ready()

    assert path not in flick_store.flick_cache
    assert active_loaded == []


def test_request_prefetch_skips_when_busy():
    path = Path("demo.mp4")
    controller, _flick_store, load_state, _prefetch_state, starter, _logger, _active_loaded = _make_loader()
    load_state.begin(Path("other.mp4"))

    controller.request_prefetch(path)

    assert starter.calls == []


def test_request_prefetch_starts_background_job_for_uncached_path():
    path = Path("demo.mp4")
    controller, _flick_store, _load_state, prefetch_state, starter, _logger, _active_loaded = _make_loader()

    controller.request_prefetch(path)

    assert prefetch_state.loading is True
    assert [(call[1], call[2]) for call in starter.calls] == [((path, 1), "genau-prefetch")]


def test_adopt_prefetch_if_ready_caches_frames_without_active_notification():
    path = Path("demo.mp4")
    controller, flick_store, _load_state, prefetch_state, _starter, _logger, active_loaded = _make_loader()
    request_id = prefetch_state.begin(path)
    prefetch_state.record_success(path, ["f0"], request_id)

    controller.adopt_prefetch_if_ready()

    assert flick_store.decoded_frame_cache[path] == ["f0"]
    assert active_loaded == []


def test_a_flick_switched_to_while_it_was_decoding_ahead_goes_up_when_that_decode_lands():
    path = Path("demo.mp4")
    controller, flick_store, _load_state, prefetch_state, starter, _logger, active_loaded = _make_loader(
        current_flick_path=path)
    request_id = prefetch_state.begin(path)
    controller.request_flick_load(path)
    prefetch_state.record_success(path, ["f0", "f1"], request_id)

    controller.adopt_prefetch_if_ready()

    assert starter.calls == []
    assert flick_store.flick_cache[path]["frames"] == ["f0", "f1"]
    assert path not in flick_store.decoded_frame_cache
    assert active_loaded == ["ready"]


def test_behind_a_video_only_a_decode_ahead_of_the_flick_asked_for_is_taken_up():
    asked_for, another = Path("demo.mp4"), Path("another.mp4")
    controller, flick_store, _load_state, prefetch_state, _starter, _logger, _loaded = _make_loader(
        current_flick_path=asked_for)

    prefetch_state.record_success(another, ["f0"], prefetch_state.begin(another))
    controller.adopt_the_flick_asked_for_if_ready()
    left_alone = not flick_store.holds(another)
    prefetch_state.record_success(asked_for, ["f0"], prefetch_state.begin(asked_for))
    controller.adopt_the_flick_asked_for_if_ready()

    assert (left_alone, controller.frames_ready(asked_for)) == (True, True)


def test_a_flick_already_up_to_date_in_the_cache_is_ready_and_starts_no_job():
    path = Path("demo.mp4")
    controller, flick_store, _load_state, _prefetch_state, starter, _logger, _active_loaded = _make_loader()
    flick_store.cache_flick(path, ["f0"])

    assert controller.frames_ready(path) is True
    controller.request_flick_load(path)

    assert starter.calls == []


def test_taking_up_a_prefetched_flick_never_trims_out_the_flick_on_screen():
    on_screen, older, adopted = Path("a.mp4"), Path("b.mp4"), Path("c.mp4")
    controller, flick_store, _load_state, _prefetch_state, _starter, _logger, _active_loaded = _make_loader(
        current_flick_path=on_screen)
    flick_store.cache_flick(on_screen, ["f0"])
    flick_store.cache_flick(older, ["f0"])
    flick_store.decoded_frame_cache[adopted] = ["f0"]

    assert controller.frames_ready(adopted) is True

    assert on_screen in flick_store.flick_cache


def test_what_is_read_beside_the_frames_is_read_on_the_decode_thread_before_the_frames_are_ready():
    path = Path("demo.mp4")
    controller, _flick_store, load_state, _prefetch_state, starter, _logger, _active_loaded = _make_loader()
    read: list[tuple[Path, bool]] = []
    controller.read_beside_the_frames = lambda flick: read.append((flick, load_state.request_id_done is None))
    controller.request_flick_load(path)
    target, args, _name = starter.calls[0]

    target(*args)

    assert read == [(path, True)]
    assert load_state.request_id_done == 1


def test_a_read_beside_the_frames_that_fails_is_warned_of_and_the_frames_still_arrive():
    path = Path("demo.mp4")
    controller, _flick_store, load_state, _prefetch_state, starter, logger, _active_loaded = _make_loader()

    def fails(_flick: Path) -> None:
        raise ValueError("no record")

    controller.read_beside_the_frames = fails
    controller.request_flick_load(path)
    target, args, _name = starter.calls[0]

    target(*args)

    assert (load_state.loaded_frames, load_state.load_error) == (["f0", "f1"], None)
    logger.warning.assert_called_once()


def test_a_flick_whose_read_ahead_failed_is_not_read_ahead_again():
    path = Path("demo.mp4")
    controller, _flick_store, _load_state, prefetch_state, starter, _logger, _active_loaded = _make_loader()
    controller.request_prefetch(path)
    prefetch_state.record_error(path, "moov atom not found", 1)
    controller.adopt_prefetch_if_ready()

    controller.request_prefetch(path)

    assert len(starter.calls) == 1


def test_a_flick_whose_read_ahead_failed_is_decoded_again_once_it_is_asked_for():
    path = Path("demo.mp4")
    controller, _flick_store, _load_state, prefetch_state, starter, _logger, _active_loaded = _make_loader()
    controller.request_prefetch(path)
    prefetch_state.record_error(path, "moov atom not found", 1)
    controller.adopt_prefetch_if_ready()

    controller.request_flick_load(path)

    assert [call[2] for call in starter.calls] == ["genau-prefetch", "genau-loader"]
    assert not controller.could_not_decode(path)


def test_a_flick_whose_decode_failed_when_it_was_put_up_is_known_as_one_that_could_not_be_decoded():
    path = Path("demo.mp4")
    controller, _flick_store, load_state, _prefetch_state, _starter, _logger, _active_loaded = _make_loader()
    controller.request_flick_load(path)
    assert not controller.could_not_decode(path)
    load_state.record_error(path, "moov atom not found", 1)

    controller.adopt_loaded_flick_if_ready()

    assert controller.could_not_decode(path)


def _cannot_decode(_path: Path) -> list:
    raise RuntimeError("Error submitting a packet to the muxer: Invalid argument")


def test_a_read_ahead_that_fails_is_news_since_the_flick_is_decoded_again_when_it_is_put_up():
    path = Path("demo.mp4")
    controller, _flick_store, _load_state, _prefetch_state, starter, logger, _active_loaded = _make_loader(
        decode_flick=_cannot_decode)
    controller.request_prefetch(path)
    target, args, _name = starter.calls[0]

    target(*args)

    logger.warning.assert_not_called()
    assert any("demo.mp4" in str(call) for call in logger.info.call_args_list[1:])


def test_a_flick_that_fails_to_decode_when_it_is_put_up_is_an_error():
    path = Path("demo.mp4")
    controller, _flick_store, _load_state, _prefetch_state, starter, logger, _active_loaded = _make_loader(
        decode_flick=_cannot_decode)
    controller.request_flick_load(path)
    target, args, _name = starter.calls[0]

    target(*args)

    logger.exception.assert_called_once()
