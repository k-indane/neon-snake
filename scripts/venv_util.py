"""Shared helper: locate the repo's virtualenv interpreter.

Used by ``build.py``, ``scripts/run_tests.py`` and ``scripts/smoke_check.py``
so the venv-resolution rule lives in exactly one place. Resolution prefers
``sys.executable`` when it already *is* the repo venv python, otherwise the
canonical ``.venv`` location.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def find_venv_python() -> Path | None:
    """Return the repo venv interpreter, or None if it cannot be found."""
    if os.name == "nt":
        candidate = ROOT / ".venv" / "Scripts" / "python.exe"
    else:
        candidate = ROOT / ".venv" / "bin" / "python"
    try:
        if Path(sys.executable).resolve() == candidate.resolve():
            return Path(sys.executable)
    except OSError:
        pass
    return candidate if candidate.exists() else None