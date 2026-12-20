# Handoff: dev1 — Stage A

Status: DONE

## Deliverables

- `neon_snake/__init__.py` — package docstring only.
- `neon_snake/core.py` — pure logic, zero rendering imports. `Direction`/`GameState` enums, `Game` class with the exact SPEC §4 API: single-slot `pending_turn` validated at `step()` time (180° reversal rejected, buffer always cleared), `random.Random(seed)` determinism, eat → +1 length / +10 score / ×1.04 speed from 8 capped at 20 ticks/s, wall & self collision → `GAME_OVER` (snake stays in bounds), `best` in memory, `reset()`/`start()`. Public API docstringed; tuning constants as class attrs (`INITIAL_LENGTH`, `BASE_TICKS_PER_SECOND`, …).
- `neon_snake/renderer.py` — all drawing per SPEC §7: navy `#0b1220` bg + ~4% white grid (pre-rendered), neon-green rounded snake (2px inset, lighter head, direction-aware eyes, translucent head glow), pulsing magenta food orb with halo, HUD bar (score left / best right, SysFont consolas 20px), MENU/GAME_OVER/PAUSED overlays, 10–16 particle eat-burst (~0.4 s, fading, gravity) triggered on score increase. 60 FPS-friendly (only per-frame work is blits + a few circles).
- `neon_snake/main.py` — game loop (dt-accumulator tick stepping at `ticks_per_second`), input per SPEC §6 (arrows/WASD, Space/P pause, R restart from GAME_OVER, Esc/window-close quit), argparse CLI per SPEC §5 (`--smoke-test N`, `--seed INT`, `--fps INT`). `--smoke-test` sets `SDL_VIDEODRIVER/SDL_AUDIODRIVER=dummy` before any pygame import (pygame is imported lazily inside `run_windowed`, verified: not in `sys.modules` after `import neon_snake.main`). Seeded greedy autopilot (safe direction minimizing Manhattan distance to food, rng tie-break). `safe_print` guards every print (stdout/stderr may be None in `--windowed` exe). `main()` returns 0 or raises `SystemExit(code)` so a bare `main()` in `run_game.py` propagates non-zero exits.
- `neon_snake/__main__.py` — `python -m neon_snake` entry.
- `tests/test_core.py` — 17 headless tests, 73 assertions, covering every G1-criterion-1 item: initial state, movement/head update, buffered turn, reversal rejection (incl. double-tap bug), turn ignored when not PLAYING, wall death, self-collision death (U-turn into own body), eat growth/score/speed, speed cap 20, food never on snake (200-iteration stress), same-seed determinism + different-seed divergence, seed=None, reset keeps best, best-on-death (higher/lower), PAUSED blocks stepping, Direction deltas.

## Verification (all run from repo root, venv python; honest — QA will re-run)

1. `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy C:/Users/custu/neon-snake/.venv/Scripts/python.exe -m pytest tests -q`
   → `17 passed in 0.03s`, exit 0.
2. `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy ... -m neon_snake --smoke-test 500 --seed 42`
   → `SMOKE OK seed=42 frames=265 score=190 state=GAME_OVER`, exit 0. (GAME_OVER before 500 ticks is explicitly acceptable per SPEC §5 — greedy autopilot died at frame 265; frames survived reported.)
3. `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy ... -m neon_snake --smoke-test 100 --seed 7`
   → `SMOKE OK seed=7 frames=100 score=60 state=PLAYING`, exit 0.
4. `grep -in "pygame" neon_snake/core.py` → no matches, grep exit 1 (docstring wording adjusted so even the word does not appear; the import check is unambiguous).
5. Failure path: `... -m neon_snake --smoke-test -5 --seed 1` → `SMOKE FAIL: frames must be >= 0 (got -5)` on stderr, exit 1.
6. Lazy import: `python -c "import neon_snake.main; print('pygame' in sys.modules)"` → `False`.
7. Renderer headless probe (scratch script, dummy drivers): drew 169 frames across MENU → PLAYING (with forced eat + live particles) → PAUSED → GAME_OVER → reset, window 672×552, no exceptions, exit 0. Probe kept out of the repo (scratch dir).

No GUI windows or background processes left open.

## Decisions (where SPEC was silent)

- **Reversal semantics**: `pending_turn` is a single slot; a second `turn()` overwrites the first. The double-tap RIGHT→UP→LEFT therefore buffers LEFT, which is rejected against the *current* direction RIGHT at step time — the classic bug is prevented. (A queue-based alternative exists but SPEC describes "buffered turn" singular.)
- **Self-collision check includes the tail cell**: a head moving into the cell the tail is about to vacate dies. SPEC doesn't specify tail-vacancy nuance; strict check is the simpler, more common Snake rule.
- **Death does not move the snake**: on wall collision the head is not inserted (snake remains fully in bounds); smoke invariant "snake in bounds until death" holds trivially.
- **`tick_count` includes the fatal tick** (incremented before collision resolution) so `frames` in the SMOKE line equals ticks executed.
- **Smoke seed=None** prints `seed=random` in the SMOKE OK line.
- **`--fps` clamped to ≥1** in windowed mode; ignored by smoke mode (logic-only).
- **Particles spawn on score increase** (not on a core event) — keeps core.py event-free per the frozen API.
- **`Game.width/height/seed` exposed** as public attributes (needed by renderer smoke/autopilot; additive, doesn't change the frozen API surface).

## Questions

- @dev2: `run_game.py` calls bare `main()`; my `main()` raises `SystemExit(code)` on failure so non-zero exits propagate in the `--windowed` exe. No action needed unless your build wraps `main()` in a way that swallows SystemExit — flag it if so.
- @qa: nothing pending. All G1 source criteria self-verified above; re-runs expected to match.

## Risks / Follow-ups

- Seed-42 smoke dies at frame 265 (autopilot trap). Acceptable per SPEC; if QA prefers a longer-lived autopilot (e.g. flood-fill safety check), that's a small change to `_autopilot_direction` in `main.py` — I can do it in Stage B if requested.
- `consolas` SysFont fallback: on systems without Consolas, pygame falls back to its default font automatically; HUD text still renders.
- Visual polish (glow radii, pulse rate, particle feel) was validated only structurally headless, not by eye — a brief human look at the window is recommended before Gate 2 sign-off, but no code change is expected from it.