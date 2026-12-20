#!/usr/bin/env python3
"""Build NeonSnake.exe with PyInstaller (one-file, windowed).

Run from the repo root with the repo virtualenv:

    python build.py            # real build -> dist/NeonSnake.exe
    python build.py --dry-run  # print the exact PyInstaller command only

The repo venv (``.venv``) is resolved automatically: ``sys.executable`` is
used when already running inside it, otherwise ``.venv/Scripts/python.exe``
(Windows) or ``.venv/bin/python`` (POSIX). PyInstaller is always invoked
through that interpreter so the bundled game comes from the venv's packages.

On success the ABSOLUTE path of the produced executable is printed and the
exit code is 0. On failure a clear error is printed to stderr and the exit
code is non-zero. Stale ``build/`` artifacts and a previous
``dist/NeonSnake.exe`` are removed before building so a failed build can
never masquerade as success.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP_NAME = "NeonSnake"
ENTRY = ROOT / "run_game.py"
ICON = ROOT / "assets" / "icon.ico"


def find_venv_python() -> Path | None:
    """Return the repo venv interpreter, or None if it cannot be found.

    Prefers ``sys.executable`` when it already is the repo venv python,
    otherwise the canonical ``.venv`` location, if it exists.
    """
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build dist/NeonSnake.exe with PyInstaller (one-file, windowed)."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the exact PyInstaller command without executing it",
    )
    args = parser.parse_args(argv)

    if not ENTRY.exists():
        print(f"ERROR: entry point not found: {ENTRY}", file=sys.stderr)
        return 1

    py = find_venv_python()
    if py is None:
        rel = ".venv/Scripts" if os.name == "nt" else ".venv/bin"
        print(
            "ERROR: repo virtualenv not found at "
            f"{ROOT / '.venv'}.\n"
            "Create it and install dependencies first:\n"
            "  python -m venv .venv\n"
            f"  {rel}/python -m pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 1

    cmd = [
        str(py),
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--windowed",
        "--name",
        APP_NAME,
        str(ENTRY),
    ]
    if ICON.exists():
        cmd += ["--icon", str(ICON)]
    else:
        print(f"note: icon not found at {ICON} — building without a custom icon")

    if args.dry_run:
        print("dry run — PyInstaller command (NOT executed):")
        print(f"  cwd: {ROOT}")
        print(f"  {subprocess.list2cmdline(cmd)}")
        return 0

    # Clean stale artifacts so the success check below is meaningful.
    build_dir = ROOT / "build"
    if build_dir.exists():
        shutil.rmtree(build_dir, ignore_errors=True)
    exe = ROOT / "dist" / (APP_NAME + (".exe" if os.name == "nt" else ""))
    if exe.exists():
        exe.unlink()

    print(f"building {APP_NAME} with {py} ...")
    try:
        rc = subprocess.run(cmd, cwd=str(ROOT)).returncode
    except OSError as exc:
        print(f"ERROR: could not launch PyInstaller: {exc}", file=sys.stderr)
        return 1
    if rc != 0:
        print(f"ERROR: PyInstaller failed with exit code {rc}", file=sys.stderr)
        return rc if rc > 0 else 1
    if not exe.exists():
        print(f"ERROR: build reported success but output is missing: {exe}",
              file=sys.stderr)
        return 1

    print(f"BUILD OK: {exe.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
