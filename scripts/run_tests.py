#!/usr/bin/env python3
"""Run the Neon Snake test suite headless (SDL dummy video/audio drivers).

Usage (from the repo root):

    python scripts/run_tests.py

The repo venv is resolved automatically (``sys.executable`` if it already is
the venv python, else ``.venv/Scripts/python.exe`` / ``.venv/bin/python``).
Pytest's exit code is propagated unchanged. If ``tests/`` does not exist
yet, a clear message is printed and the exit code is non-zero.
"""

from __future__ import annotations

import os
import subprocess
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


def main() -> int:
    # Headless rule: never let a test run open real windows or touch audio.
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"

    tests_dir = ROOT / "tests"
    if not tests_dir.is_dir():
        print(
            f"ERROR: no tests/ directory at {tests_dir} — the test suite is not "
            "in the repo yet. Nothing to run.",
            file=sys.stderr,
        )
        return 2

    py = find_venv_python()
    if py is None:
        rel = ".venv/Scripts" if os.name == "nt" else ".venv/bin"
        print(
            "ERROR: repo virtualenv not found. Create it and install "
            "dependencies first:\n"
            "  python -m venv .venv\n"
            f"  {rel}/python -m pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 2

    cmd = [str(py), "-m", "pytest", "tests", "-q"]
    # flush=True: the banner must reach a pipe before the child's pytest
    # output does (parent stdout is block-buffered when piped).
    print(f"running: {' '.join(cmd)}  (cwd={ROOT})", flush=True)
    try:
        return subprocess.run(cmd, cwd=str(ROOT)).returncode
    except OSError as exc:
        print(f"ERROR: could not start pytest: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
