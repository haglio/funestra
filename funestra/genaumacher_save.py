from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

from app_support import haglio_settings, siblings
from app_support.subprocess_utils import hidden_subprocess_kwargs

logger = logging.getLogger(__name__)

A_SAVE_IN_GENAUMACHERS_VENV_TAKES_UP_TO_S = 10
LOGGED_ALREADY_WITH_NOTHING_TO_FLASH = ""
_GENAUMACHERS_OWN_FAILURES = (OSError, subprocess.SubprocessError)
_LEVEL_OF_A_FAILED_SAVES_ONLY_WORD = logging.ERROR


def genaumacher_dir() -> Path:
    return siblings.project_dir("genaumacher", haglio_settings.project_roots())


def genaumacher_python(project: Path) -> str:
    python = project / ".venv" / "Scripts" / "python.exe"
    return str(python) if python.is_file() else sys.executable


def where_in_it(position_ms: float, snippet_bounds: tuple[float, float] | None) -> list[str]:
    if snippet_bounds is None:
        return ["--time", str(position_ms / 1000)]
    in_ms, out_ms = snippet_bounds
    return ["--time", str(in_ms / 1000), "--seconds", str((out_ms - in_ms) / 1000)]


def save_a_stroke(video: str, position_ms: float,
                  snippet_bounds: tuple[float, float] | None = None) -> str:
    if not video:
        logger.warning("genaumacher_save: no video playing")
        return LOGGED_ALREADY_WITH_NOTHING_TO_FLASH
    project = genaumacher_dir()
    try:
        result = subprocess.run(
            [genaumacher_python(project), "-m", "genaumacher.create_session",
             "--video", video, *where_in_it(position_ms, snippet_bounds)],
            capture_output=True,
            text=True,
            timeout=A_SAVE_IN_GENAUMACHERS_VENV_TAKES_UP_TO_S,
            cwd=str(project),
            check=False,
            **hidden_subprocess_kwargs(),
        )
    except _GENAUMACHERS_OWN_FAILURES as exc:
        logger.log(_LEVEL_OF_A_FAILED_SAVES_ONLY_WORD, "genaumacher_save error: %s", exc)
        return LOGGED_ALREADY_WITH_NOTHING_TO_FLASH
    if result.returncode != 0:
        logger.log(_LEVEL_OF_A_FAILED_SAVES_ONLY_WORD,
                   "genaumacher_save failed: %s", result.stderr.strip())
        return LOGGED_ALREADY_WITH_NOTHING_TO_FLASH
    session_path = result.stdout.strip()
    logger.info("genaumacher_save: %s", session_path)
    return f"Genaumacher: {Path(session_path).stem if session_path else 'session'}"
