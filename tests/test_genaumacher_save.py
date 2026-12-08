from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from funestra import genaumacher_save
from funestra.genaumacher_save import save_a_stroke


def _saved(tmp_path: Path, *, returncode=0, stdout=r"C:\genaumacher\sessions\test.json",
           stderr="", snippet_bounds=None):
    with patch.object(genaumacher_save, "genaumacher_dir", return_value=tmp_path), \
         patch.object(genaumacher_save, "genaumacher_python", return_value="python"), \
         patch.object(genaumacher_save, "subprocess") as mock_subprocess:
        mock_subprocess.run.return_value.returncode = returncode
        mock_subprocess.run.return_value.stdout = stdout
        mock_subprocess.run.return_value.stderr = stderr
        message = save_a_stroke(r"C:\videos\test.mp4", 42500, snippet_bounds)
    return message, mock_subprocess.run


def test_the_save_runs_genaumachers_venv_on_the_video_at_its_moment(tmp_path: Path):
    message, run = _saved(tmp_path)

    run.assert_called_once()
    cmd = run.call_args[0][0]
    assert cmd[:3] == ["python", "-m", "genaumacher.create_session"]
    assert run.call_args.kwargs["cwd"] == str(tmp_path)
    assert cmd[cmd.index("--video") + 1] == r"C:\videos\test.mp4"
    assert cmd[cmd.index("--time") + 1] == "42.5"
    assert "--seconds" not in cmd
    assert message.startswith("Genaumacher: ")
    assert "test" in message


def test_a_save_while_a_snippet_repeats_sends_genaumacher_that_snippet(tmp_path: Path):
    _message, run = _saved(tmp_path, snippet_bounds=(41000, 44500))

    cmd = run.call_args[0][0]
    assert cmd[cmd.index("--time") + 1] == "41.0"
    assert cmd[cmd.index("--seconds") + 1] == "3.5"


def test_a_failed_save_says_nothing_but_its_log_line(tmp_path: Path):
    message, _run = _saved(tmp_path, returncode=1, stdout="", stderr="ffprobe failed")

    assert message == ""


@pytest.mark.parametrize("failure", [
    {"return_value": subprocess.CompletedProcess(["genaumacher"], 1, stdout="", stderr="ffprobe failed")},
    {"side_effect": subprocess.TimeoutExpired(cmd="genaumacher", timeout=10)},
])
def test_a_failed_save_is_logged_as_an_error_and_never_a_crash(tmp_path: Path, caplog, failure):
    with patch.object(genaumacher_save, "genaumacher_dir", return_value=tmp_path), \
         patch.object(genaumacher_save, "genaumacher_python", return_value="python"), \
         patch.object(genaumacher_save.subprocess, "run", **failure), \
         caplog.at_level(logging.DEBUG, logger=genaumacher_save.__name__):
        message = save_a_stroke(r"C:\videos\test.mp4", 42500)

    assert message == ""
    assert [r.levelno for r in caplog.records if r.name == genaumacher_save.__name__] == [
        logging.ERROR]


def test_no_video_playing_means_no_subprocess_at_all():
    with patch.object(genaumacher_save, "subprocess") as mock_subprocess:
        message = save_a_stroke("", 42500)

    mock_subprocess.run.assert_not_called()
    assert message == ""


def test_a_bug_of_our_own_is_never_reported_as_genaumachers(tmp_path: Path):
    with patch.object(genaumacher_save, "genaumacher_dir", return_value=tmp_path), \
         patch.object(genaumacher_save, "genaumacher_python", return_value="python"), \
         patch.object(genaumacher_save.subprocess, "run", side_effect=TypeError("bug")), \
         pytest.raises(TypeError):
        save_a_stroke(r"C:\videos\test.mp4", 42500)


def test_genaumachers_own_venv_runs_the_save_where_it_has_one(tmp_path: Path):
    python = tmp_path / ".venv" / "Scripts" / "python.exe"
    python.parent.mkdir(parents=True)
    python.write_bytes(b"")

    assert genaumacher_save.genaumacher_python(tmp_path) == str(python)


def test_genaumacher_is_found_among_the_haglio_project_roots(tmp_path: Path):
    (tmp_path / "second" / "genaumacher").mkdir(parents=True)
    roots = (tmp_path / "first", tmp_path / "second")

    with patch.object(genaumacher_save.haglio_settings, "project_roots", return_value=roots):
        assert genaumacher_save.genaumacher_dir() == tmp_path / "second" / "genaumacher"
