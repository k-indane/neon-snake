# Handoff: dev2 — Stage B (fix round 1)

Status: DONE

Deliverables (fix diff summary — only my files touched; dev1's files untouched):
- `scripts/make_icon.py` — **D1 fix**: `surf_to_ico_image()` now calls
  `tobytes/tostring(..., "RGBA", False)` (top-down source rows) so the existing
  bottom-up write loop produces spec-correct BMP row order (previously
  `flipped=True` already returned bottom-up rows and the loop double-flipped
  them → file stored top-down → flipped render). Added permanent
  `check_orientation()` self-check: decodes every stored image honoring
  bottom-up rows and hard-asserts the magenta food-orb centroid lies in the
  UPPER half (runs on every regeneration). Strengthened the pygame
  round-trip: after `pygame.image.load`, the orb centroid of the
  pygame-decoded surface must also be upper-half (AssertionError otherwise).
  Also fixed headless incompatibility (`convert_alpha()` needs a display →
  explicit SRCALPHA blit instead).
- `assets/icon.ico` — regenerated (15,086 bytes; 16/32/48 px, 32-bit; same
  structure as Stage A, corrected row order).
- `scripts/run_tests.py` — **D2 fix**: `print(..., flush=True)` on the
  "running:" banner so it reaches a pipe before the child pytest output.

Verification (real commands + output; all from repo root):
- Semantics probe (2×2 surface, red pixel at image (0,0)):
  `flipped=False: file-row0=(255,0,0,255,...)` (top row first) vs
  `flipped=True: file-row0=(0,0,0,0,...)` (bottom row first) → confirms QA's
  root cause: `flipped=True` already returns bottom-up; the reversal loop
  then flipped it back to top-down.
- `python scripts/make_icon.py` → exit 0:
  `orientation OK: entry 0 16x16: orb centroid y=3.50/16 (upper half), 12 px`
  `orientation OK: entry 1 32x32: orb centroid y=7.00/32 (upper half), 32 px`
  `orientation OK: entry 2 48x48: orb centroid y=11.13/48 (upper half), 62 px`
  `pygame round-trip OK: (16, 16) ...`
  `pygame-decoded orientation OK: orb centroid y=13.9/64 (upper half), 228 px`
  (centroids match design: food at y=60/256 → 3.75/16, 7.5/32, 11.25/48).
- Independent from-disk probe (scratch script, parses assets/icon.ico, decodes
  32x32 entry bottom-up): `raw bottom-up decode: orb centroid y=7.00/32, 32 px
  (design expects ~7.5)` → RAW-BYTE ORIENTATION: PASS; cross-check via
  `pygame.image.load` → `orb centroid y=13.91/64` → PYGAME-DECODER ORIENTATION:
  PASS; probe exit 0.
- Negative control (scratch script): re-reverses each entry's XOR rows to
  simulate the old top-down bug → `check_orientation` REJECTS it:
  `NEGATIVE CONTROL PASS: buggy (top-down) file rejected -> entry 0 (16x16):
  orb centroid y=11.5 not in upper half` → the check is not vacuous.
- Visual proof: rendered the on-disk file through pygame's ICO loader to PNG;
  vision inspection: magenta orb UPPER-right, snake head toward orb, not
  flipped.
- D2: `python scripts/run_tests.py 2>&1 | cat` → banner line
  `running: ...python.exe -m pytest tests -q (cwd=...)` appears BEFORE
  `.................  [100%] / 17 passed in 0.02s`; exit 0.
- Regression: `python build.py --dry-run` output unchanged, icon flag still
  present (`--icon C:\Users\custu\neon-snake\assets\icon.ico`), exit 0.
- `py_compile` on scripts/make_icon.py, scripts/run_tests.py, build.py,
  scripts/smoke_check.py, run_game.py → OK.
- Full PyInstaller build NOT run (Stage C is orchestrator-triggered after
  Gate 1b). No windows/processes left open (all pygame work headless +
  pygame.quit()).

Decisions:
- Kept QA's suggested minimal fix (True→False at the tobytes/tostring calls)
  rather than removing the reversal loop — the loop's bottom-up write is the
  spec-correct half of the encoding; the flag was the wrong half.
- Made the orientation assertion permanent inside make_icon.py (not just a
  one-off probe) so any future regeneration re-proves orientation; the
  negative control proves the assertion discriminates.
- Probe/negative-control scripts kept in the Hermes scratch dir, not the repo
  (repo hygiene: only owned deliverables committed).

Questions:
- @qa: please re-run your orientation probe at Gate 1b against the committed
  assets/icon.ico — the from-disk raw decode and pygame-loader decode both
  place the orb centroid in the upper half (numbers above).

Risks / Follow-ups:
- None known. Stage C exe build will embed the corrected icon via
  `--icon assets/icon.ico` (dry-run confirms the flag path).
