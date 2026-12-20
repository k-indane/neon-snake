# Handoff: dev1 — Stage B (Gate 1 fix round 1: visual defects V1–V3)

Status: DONE

## Deliverables / per-defect fix summary

All changes confined to `neon_snake/renderer.py`. `core.py`, `main.py`, tests: untouched. No scope creep (no flood-fill autopilot, frame-05 edge artifact not chased per instruction).

- **V1 — MENU text obscured / ragged controls.**
  - `draw()` now skips world elements (snake, head glow, food orb) while `state is MENU`, so overlay text can never be obscured. Grid + HUD remain for context.
  - Controls rewritten as `(key, action)` tuples rendered in two fixed columns: key column right-aligned to a common edge (neon green), action column left-aligned at a fixed gap of 28 px (dim gray). Column widths computed from the widest rendered key/action, block centered on the screen.
- **V2 — PAUSED not dimmed.**
  - Veil color changed from `(0,0,0,150)` to near-black `(2,4,10,185)`; it was already blitted over the field before the PAUSED text, but at 150/255 over an already-dark navy scene it was visually invisible. Objective evidence: mean screen luminance drops 19.0 → 7.9 between the PLAYING and PAUSED frames of the same scene.
  - Nice-to-have (trivial, done): the same veil already covers GAME_OVER, so it is dimmed too (luminance 8.9 vs 19.0 un-veiled).
- **V3 — eat particles read as faint noise.**
  - Palette replaced with the food color family: `#ff4d6d`, light pink `#ff7a92`, hot red `#ff2d55`, pale pink `#ffd6e0`, plus a white-hot core dot `#fff2f5` inside each spark.
  - Sparks are now larger (radius 2.5–4.5 px, was 1.5–3.5), each drawn as a bright core disc + white-hot center + translucent halo (2.2× radius, 35% alpha).
  - Radial structure made deliberate: angles evenly spaced around a random base angle (±0.12 rad jitter) with near-uniform speeds (95–155 px/s), gravity reduced 260→160 px/s² so the ring stays readable for its ~0.4 s life.
  - Fade curve changed from linear to `1 − t²` so alpha holds near maximum through the first half of the burst instead of dimming immediately.
  - Count remains 10–16 per SPEC §7.

## Verification (real commands + output, from repo root)

1. `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy C:/Users/custu/neon-snake/.venv/Scripts/python.exe -m pytest tests -q`
   → `17 passed in 0.03s`, exit 0.
2. `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy ... -m neon_snake --smoke-test 500 --seed 42`
   → `SMOKE OK seed=42 frames=265 score=190 state=GAME_OVER`, exit 0 (byte-identical to Stage A — logic untouched).
3. `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy ... -m neon_snake --smoke-test 100 --seed 7`
   → `SMOKE OK seed=7 frames=100 score=60 state=PLAYING`, exit 0 (identical to Stage A).
4. `grep -in "pygame" neon_snake/core.py` → no match (exit 1); core.py unmodified this round.
5. Re-rendered verification frames, headless at real window size 672×552, to
   `C:\Users\custu\AppData\Local\hermes\cache\scratch\neon_snake_dev1_frames\`:
   - `01_menu.png` (MENU, score 0) — avg_lum 10.1
   - `02_playing.png` (PLAYING mid-game, score 30, len 6) — avg_lum 19.0
   - `03_eat_particles.png` (PLAYING, score 40, burst captured ~0.12 s in) — avg_lum 19.4
   - `04_paused.png` (PAUSED, same scene as 02/03) — avg_lum 7.9
   - `05_game_over.png` (GAME_OVER via right-wall death, score 40, best 40) — avg_lum 8.9
   Render script + PNGs live only in the scratch dir, outside the repo.
6. Self visual-check of the new frames (vision pass): 01 — no world graphics on the menu, title/prompt fully legible, controls in two clean aligned columns; 03 — particles read as bright magenta/pink-red radial ring with white-hot centers around the head, clearly deliberate, not gray specks; 04 — veil measurably dims the scene (58% luminance drop) with large PAUSED text.
7. No windows or background processes left open (all rendering under dummy SDL drivers, processes exited).

## Decisions

- MENU skips the world entirely rather than drawing it dimmed: simplest guarantee that text is never obscured, and the grid+HUD keep the screen from looking empty.
- Veil strengthened to near-black 185/255 rather than adding a second dim pass — one layer, same code path for all three overlays.
- Particle fade `1 − t²` keeps the burst bright longer within the SPEC-mandated ~0.4 s window; count/speed/ttl ranges still satisfy SPEC §7 (10–16 particles, ~0.4 s).

## Questions

- @orch: none. V1–V3 addressed as specified; awaiting your visual re-pass on the five PNGs above.

## Risks / Follow-ups

- None expected. If the orchestrator's re-pass finds the PAUSED veil still too subtle on a real (non-dummy) display, raising VEIL alpha from 185 to ~210 is a one-constant change.
- dev2 has uncommitted work in `scripts/` (make_icon.py, run_tests.py) — I staged only `neon_snake/renderer.py` and this handoff; no conflict expected.