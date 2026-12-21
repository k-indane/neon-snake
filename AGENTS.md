# AGENTS.md — Neon Snake

Entry point for AI agents working in this repo. Read this first; open
`SPEC.md` (frozen contract) only when touching game rules, the CLI, or the
build. This file is deliberately short — it is the low-context onboarding
path. The codebase is ~2k lines; targeted greps beat full-file reads.

## What this is

Neon Snake: a pygame-ce snake game, fixed 1920×1080 window, tick-based
logic, shipped as ONE double-clickable Windows exe (`dist/NeonSnake.exe`).
Python 3.14 in `.venv` (pygame-ce, pyinstaller, pytest).

## Lean-codebase principle (standing order)

This repo is deliberately small. Every change must reduce or justify clutter:

- Prefer editing an existing module over creating a new file.
- No new dependencies without a stated need.
- No new planning/history/status docs — git history is the record.
- Behavior-preserving refactors must be *proven*: tests green, smoke output
  byte-identical, and for visual changes captured frames pixel-identical.
- Docs live in exactly three places: this file (workflow), `SPEC.md`
  (contract), `README.md` (user-facing).

## Module map

| Path | Role |
|---|---|
| `neon_snake/core.py` | Game rules: grid, snake, food, scoring, speed. **Pure — never import pygame.** |
| `neon_snake/theme.py` | Palette + `Layout` geometry (cell size, offsets, single `px()` scaling rule). Pure. |
| `neon_snake/particles.py` | Eat-burst particle system. |
| `neon_snake/music.py` | Background music: track discovery, fade loop, volume. Imported lazily like the renderer. |
| `neon_snake/renderer.py` | All pygame drawing. No game rules, no geometry math. |
| `neon_snake/smoke.py` | Headless smoke engine (autopilot + invariants). **No pygame.** |
| `neon_snake/main.py` | Game loop, input, CLI. pygame imported lazily inside `run_windowed()` only. |
| `tests/` | pytest suite (headless; SDL dummy drivers). |
| `scripts/` | `run_tests.py`, `smoke_check.py`, `make_icon.py`, shared `venv_util.py`. |
| `build.py` | PyInstaller one-file build → `dist/NeonSnake.exe`. |

## Commands (repo root, venv python)

```
.venv/Scripts/python.exe -m pytest tests -q
.venv/Scripts/python.exe -m neon_snake --smoke-test 600 --seed 42
.venv/Scripts/python.exe scripts/smoke_check.py --exe dist/NeonSnake.exe --frames 200 --seed 7
.venv/Scripts/python.exe build.py
```

## Invariants (do not break)

- `core.py`, `theme.py`, `smoke.py` never import pygame.
- `--smoke-test` sets `SDL_VIDEODRIVER=dummy` before any pygame import.
- CLI contract (SPEC §5): exactly one `SMOKE OK` line on success (exit 0);
  `SMOKE FAIL: <reason>` on stderr (exit 1).
- Window is fixed 1920×1080; all geometry derives from `theme.Layout` —
  never hardcode pixel sizes in the renderer.
- Every drawn frame is presented (`pygame.display.flip()`), regression-tested.
- Seeded RNG stays deterministic (food placement; particle call order).
- Music is best-effort: missing track or audio device → silent game, never a
  crash. `assets/music/` is gitignored — copyrighted audio never enters the
  repo; `build.py` bundles it into the exe only when present.

## Workflow: develop → QA subagent → commit (mandatory)

1. **Main agent** plans and implements. Keep diffs small and scoped; run the
   commands above before handing off.
2. **Activate QA**: hand the changeset to a QA subagent (Hermes:
   `delegate_task`) — what changed, why, and the commands to verify. QA
   verifies *independently*: re-runs tests/smoke/build itself, reviews the
   diff for scope creep and invariant violations, checks every claim
   against reality. QA never trusts the handoff summary and never edits
   code; it reports back **PASS/FAIL with severity-tagged findings**.
3. **Main agent** acts on the report: on PASS, commit; on FAIL, fix and
   re-run QA. No change reaches `main` without a QA PASS.
4. Commit: small scoped messages on branch `main` — what + why + evidence,
   e.g. `feat: wall-wrap mode (SPEC §3 updated); qa: PASS (23 tests, smoke
   identical)`. Never commit `.venv/`, `build/`, `dist/` (gitignored).

## Environment pitfalls (Windows)

- Shell is git-bash/MSYS: `cd /c/...` works for bash builtins, but native
  programs (python, git, pyinstaller) need `C:/`-style path arguments.
- Use only the repo venv interpreter (`.venv/Scripts/python.exe`).
- Headless verification: SDL dummy drivers always; never leave windows or
  processes open.
- A `--windowed` exe has no console: guard every print (`safe_print`).
- Rebuilding over a running/locked `dist/NeonSnake.exe` fails with
  WinError 5 — ensure no instance is running, then rebuild.

## Fast orientation for a new agent

1. This file (~2 min read).
2. `git log --oneline -20` — recent intent and history.
3. `SPEC.md` only if touching the rules/CLI/build contract.
4. Targeted greps; read whole files only when the task demands it.

## History

The build-phase multi-agent protocol (`PLAN.md`, `handoffs/`) was retired
during the 2026-12 simplification pass; recover it from git history
(`git log --all -- PLAN.md`). The QA-gate concept survives above,
simplified to a per-changeset subagent review.