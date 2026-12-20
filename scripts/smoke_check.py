#!/usr/bin/env python3
"""Headless smoke check for Neon Snake: source package and/or built exe.

Usage (from the repo root):

    python scripts/smoke_check.py [--exe PATH] [--frames N] [--seed N]

Targets:

- source: runs ``<venv python> -m neon_snake --smoke-test N --seed S``
  headless. PASS requires exit code 0 AND a ``SMOKE OK`` line on stdout
  (per the CLI contract in SPEC.md §5).
- exe (only with ``--exe``): runs ``<exe> --smoke-test N --seed S``.
  A ``--windowed`` PyInstaller build has NO console, so stdout may be empty
  or suppressed — success is judged by EXIT CODE ONLY.

Prints one ``PASS``/``FAIL`` line per target. Exit code is 0 only if every
target passed, 1 otherwise.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TIMEOUT_S = 120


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


def _last_meaningful_line(text: str) -> str:
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    return lines[-1] if lines else "(no output)"


def check_source(py: Path, frames: int, seed: int, timeout: int) -> tuple[bool, str]:
    """Run the source smoke test; judge by exit code + SMOKE OK contract."""
    cmd = [str(py), "-m", "neon_snake", "--smoke-test", str(frames),
           "--seed", str(seed)]
    try:
        proc = subprocess.run(
            cmd, cwd=str(ROOT), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return False, f"timed out after {timeout}s"
    except OSError as exc:
        return False, f"could not start source smoke test: {exc}"

    stdout, stderr = proc.stdout or "", proc.stderr or ""
    if proc.returncode != 0:
        return False, (f"exit code {proc.returncode}: "
                       f"{_last_meaningful_line(stderr) or _last_meaningful_line(stdout)}")
    smoke_line = next(
        (ln for ln in stdout.splitlines() if ln.startswith("SMOKE OK")), None
    )
    if smoke_line is None:
        return False, "exit code 0 but no 'SMOKE OK' line on stdout"
    return True, smoke_line.strip()


def check_exe(exe: Path, frames: int, seed: int, timeout: int) -> tuple[bool, str]:
    """Run the built exe smoke test; windowed => judge by exit code only."""
    if not exe.exists():
        return False, f"executable not found: {exe}"
    cmd = [str(exe), "--smoke-test", str(frames), "--seed", str(seed)]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return False, f"timed out after {timeout}s"
    except OSError as exc:
        return False, f"could not start executable: {exc}"
    if proc.returncode != 0:
        return False, f"exit code {proc.returncode} (windowed exe: judged by exit code)"
    return True, f"exit code 0 ({exe})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Headless smoke check for the source package and/or built exe."
    )
    parser.add_argument("--exe", type=Path, default=None, metavar="PATH",
                        help="path to a built NeonSnake.exe to smoke-test as well")
    parser.add_argument("--frames", type=int, default=300, metavar="N",
                        help="number of logic ticks (default: 300)")
    parser.add_argument("--seed", type=int, default=42, metavar="N",
                        help="deterministic seed (default: 42)")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S,
                        metavar="S", help=f"per-target timeout in seconds "
                                          f"(default: {DEFAULT_TIMEOUT_S})")
    args = parser.parse_args(argv)
    if args.frames <= 0:
        parser.error("--frames must be a positive integer")
    if args.seed < 0:
        parser.error("--seed must be non-negative")
    if args.timeout <= 0:
        parser.error("--timeout must be positive")

    # Headless rule for every child process we spawn.
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"

    py = find_venv_python()
    if py is None:
        rel = ".venv/Scripts" if os.name == "nt" else ".venv/bin"
        print("ERROR: repo virtualenv not found. Create it and install "
              "dependencies first:\n"
              "  python -m venv .venv\n"
              f"  {rel}/python -m pip install -r requirements.txt",
              file=sys.stderr)
        return 2

    print(f"smoke check: frames={args.frames} seed={args.seed} "
          f"python={py} root={ROOT}")

    results: list[tuple[str, bool, str]] = []

    ok, detail = check_source(py, args.frames, args.seed, args.timeout)
    results.append(("source", ok, detail))

    if args.exe is not None:
        exe = args.exe if args.exe.is_absolute() else (Path.cwd() / args.exe)
        ok, detail = check_exe(exe.resolve(), args.frames, args.seed, args.timeout)
        results.append(("exe", ok, detail))

    overall = True
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")
        overall = overall and ok

    print("OVERALL: " + ("PASS" if overall else "FAIL"))
    return 0 if overall else 1


if __name__ == "__main__":
    sys.exit(main())
