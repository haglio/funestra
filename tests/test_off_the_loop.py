from __future__ import annotations

import logging
import threading

import pytest
from app_support.bell import ring
from app_support.threading_utils import wait_until

from funestra import off_the_loop
from funestra.off_the_loop import AtOnce, BehindTheLoop


@pytest.fixture(params=[AtOnce, BehindTheLoop])
def worker(request):
    made = request.param()
    yield made
    made.close()


def test_a_text_published_is_in_its_file_once_the_worker_closes(worker, tmp_path):
    worker.publish(tmp_path / "status.txt", "video=one\n")

    worker.close()

    assert (tmp_path / "status.txt").read_text(encoding="utf-8") == "video=one\n"


def test_commands_asked_reach_the_command_file_in_the_order_asked(worker, tmp_path):
    for command in ("portrait_next", "portrait_lock", "portrait_next"):
        worker.ask(tmp_path / "dashboard_cmd.txt", command)

    worker.close()

    assert (tmp_path / "dashboard_cmd.txt").read_text(encoding="utf-8").split() == [
        "portrait_next", "portrait_lock", "portrait_next"]


def test_what_a_job_made_is_handed_back_when_the_loop_asks_for_what_is_done(worker):
    handed_back: list[int] = []
    worker.do(lambda: 6 * 7, handed_back.append)

    worker.close()
    worker.deliver()

    assert handed_back == [42]


def test_a_job_with_nothing_to_hand_back_is_still_done(worker, tmp_path):
    worker.do((tmp_path / "made").mkdir)

    worker.close()

    assert (tmp_path / "made").is_dir()


class TestBehindTheLoop:
    def test_the_caller_never_does_the_work_itself(self):
        worker = BehindTheLoop()
        ran_on: list[str] = []
        worker.do(lambda: ran_on.append(threading.current_thread().name))

        worker.close()

        assert ran_on == ["funestra-off-the-loop"]

    def test_what_a_job_made_is_handed_back_on_the_thread_that_asks_for_it(self):
        worker = BehindTheLoop()
        handed_back_on: list[str] = []
        worker.do(lambda: None,
                  lambda _made: handed_back_on.append(threading.current_thread().name))
        worker.close()

        worker.deliver()

        assert handed_back_on == [threading.current_thread().name]

    def test_texts_for_one_file_that_pile_up_behind_a_slow_write_are_written_as_the_newest_alone(
            self, tmp_path, monkeypatch):
        worker = BehindTheLoop()
        the_first_write_may_go = threading.Event()
        written: list[str] = []

        def slow(path, text):
            the_first_write_may_go.wait()
            written.append(text)
            return True

        monkeypatch.setattr(off_the_loop, "publish_whole", slow)
        for text in ("one", "two", "three", "four"):
            worker.publish(tmp_path / "status.txt", text)
        the_first_write_may_go.set()

        worker.close()

        assert written[-1] == "four"
        assert len(written) <= 2

    def test_a_text_the_disk_refused_is_tried_again_though_nothing_new_is_published(
            self, tmp_path, monkeypatch):
        worker = BehindTheLoop()
        answers, tried = iter([False, False, True]), []
        monkeypatch.setattr(off_the_loop, "publish_whole",
                            lambda _path, text: tried.append(text) or next(answers))
        worker.publish(tmp_path / "status.txt", "one")

        wait_until(lambda: len(tried) == 3)
        worker.close()

        assert tried == ["one", "one", "one"]

    def test_a_newer_text_takes_the_place_of_the_one_the_disk_refused(self, tmp_path, monkeypatch):
        worker = BehindTheLoop()
        written: list[str] = []
        monkeypatch.setattr(off_the_loop, "publish_whole",
                            lambda _path, text: text == "two" and not written.append(text))
        worker.publish(tmp_path / "status.txt", "one")

        worker.publish(tmp_path / "status.txt", "two")
        wait_until(lambda: written)
        worker.close()

        assert written == ["two"]

    def test_a_text_the_disk_refused_is_tried_once_more_as_the_worker_closes(
            self, tmp_path, monkeypatch):
        worker = BehindTheLoop()
        answers, tried = iter([False, True]), []
        monkeypatch.setattr(off_the_loop, "REFUSED_IS_TRIED_AGAIN_S", 3600.0)
        monkeypatch.setattr(off_the_loop, "publish_whole",
                            lambda _path, text: tried.append(text) or next(answers))
        worker.publish(tmp_path / "status.txt", "one")

        worker.close()

        assert tried == ["one", "one"]

    def test_jobs_side_by_side_run_off_the_loop_s_thread_and_none_waits_for_another(self):
        worker = BehindTheLoop()
        both_running, ran_on = threading.Barrier(2), []

        def job() -> None:
            both_running.wait()
            ran_on.append(threading.current_thread())

        worker.side_by_side(job)
        worker.side_by_side(job)
        wait_until(lambda: len(ran_on) == 2)
        worker.close()

        assert threading.current_thread() not in ran_on

    def test_a_job_side_by_side_that_fails_is_logged(self, caplog):
        worker = BehindTheLoop()

        def fails() -> None:
            raise RuntimeError("made up")

        worker.side_by_side(fails)
        wait_until(lambda: caplog.records)
        worker.close()

        assert [record.exc_info[1].args for record in caplog.records] == [("made up",)]

    def test_a_job_that_fails_is_logged_and_the_next_one_still_runs(self, tmp_path, caplog):
        caplog.set_level(logging.ERROR, logger="funestra.off_the_loop")
        worker = BehindTheLoop()

        def fails() -> None:
            raise ValueError("made-up failure")

        worker.do(fails)
        worker.publish(tmp_path / "status.txt", "after")
        worker.close()

        assert (tmp_path / "status.txt").read_text(encoding="utf-8") == "after"
        assert [record.getMessage() for record in caplog.records] == [
            "A job handed off a Funestra's loop failed"]

    def test_what_it_follows_is_read_on_a_thread_of_its_own_never_the_loops(self):
        read_on: list[str] = []
        worker = BehindTheLoop()
        take = worker.follow(lambda: read_on.append(threading.current_thread().name), rung_by=[])

        wait_until(lambda: read_on)
        take()
        worker.close()

        assert set(read_on) == {"funestra-listening"}

    def test_everything_it_follows_is_read_on_one_thread_in_the_order_it_was_handed(
            self, tmp_path):
        told = tmp_path / "told.txt"
        read: list[str] = []
        worker = BehindTheLoop()
        worker.follow(lambda: read.append("first"), rung_by=[told])
        worker.follow(lambda: read.append("second"), rung_by=[told])
        wait_until(lambda: "second" in read)

        ring(told)

        wait_until(lambda: read.count("second") >= 2)
        worker.close()

        assert all(read[at - 1] == "first" for at, was in enumerate(read) if was == "second"), read

    def test_a_read_that_fails_is_logged_and_the_next_one_still_runs(self, tmp_path, caplog):
        caplog.set_level(logging.ERROR, logger="funestra.off_the_loop")
        worker = BehindTheLoop()
        reads = iter([ValueError("made-up failure"), "heard"])

        def read() -> str:
            made = next(reads, None)
            if isinstance(made, Exception):
                raise made
            return made

        told = tmp_path / "told.txt"
        take = worker.follow(read, rung_by=[told])
        wait_until(lambda: caplog.records)
        ring(told)
        taken: list[str] = []
        wait_until(lambda: taken.extend(take()) or taken)
        worker.close()

        assert taken == ["heard"]
        assert [record.getMessage() for record in caplog.records] == [
            "A file a Funestra follows could not be read"]

    def test_a_file_it_follows_by_its_bell_is_read_once_at_the_start_and_again_only_when_it_rings(
            self, tmp_path):
        told = tmp_path / "told.txt"
        reads: list[int] = []
        worker = BehindTheLoop()
        worker.follow(lambda: reads.append(len(reads)), rung_by=[told])
        wait_until(lambda: reads)
        worker.close()
        assert reads == [0]

    def test_a_ring_of_a_file_it_follows_has_it_read_again(self, tmp_path):
        told = tmp_path / "told.txt"
        reads: list[int] = []
        worker = BehindTheLoop()
        worker.follow(lambda: reads.append(len(reads)), rung_by=[told])
        wait_until(lambda: reads)

        ring(told)

        wait_until(lambda: len(reads) >= 2)
        worker.close()
        assert reads == [0, 1]

    def test_closing_stops_following(self):
        before = set(threading.enumerate())
        worker = BehindTheLoop()
        worker.follow(lambda: None, rung_by=[])

        worker.close()

        assert set(threading.enumerate()) <= before

    def test_closing_a_worker_that_was_handed_nothing_starts_no_thread(self):
        before = threading.active_count()

        BehindTheLoop().close()

        assert threading.active_count() == before


def test_what_is_heard_is_taken_in_the_order_it_was_heard_and_nothing_heard_is_left_out(
        worker, tmp_path):
    told = tmp_path / "told.txt"
    heard = iter(["one", None, "two", "three"])
    take = worker.follow(lambda: next(heard, None), rung_by=[told])
    taken: list[str] = []

    def rung_and_taken() -> bool:
        ring(told)
        taken.extend(take())
        return len(taken) >= 3

    wait_until(rung_and_taken)

    assert taken == ["one", "two", "three"]


def test_nothing_is_followed_without_a_bell_to_say_when_to_read_it(worker):
    with pytest.raises(TypeError):
        worker.follow(lambda: None)
