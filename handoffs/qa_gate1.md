# Handoff: qa — Gate 1

Status: DONE (report complete; **gate verdict: FAIL** — 1 MAJOR, 1 MINOR, 0 BLOCKER)

## Deliverables

- `handoffs/qa_gate1.md` — this report (only repo file touched by QA).
- 5 headless PNG frames (672×552, the real window size) for the orchestrator's
  visual eye-pass, kept OUTSIDE the repo per QA rules (not committed):
  - `C:\Users\custu\AppData\Local\hermes\cache\scratch\neon_snake_qa\01_menu.png` — MENU overlay: title, "Press an arrow key to start", controls list, HUD `SCORE 0 / BEST 0`.
  - `...\02_playing.png` — PLAYING mid-game: snake length 6 (>3), `SCORE 40 / BEST 90`, food orb visible, rounded segments, head glow + eyes, HUD populated.
  - `...\03_eat_particles.png` — frame right after an eat: particle burst visible (re-rendered with a 12-frame spread so ~13 sparks are distinct; first render clustered on the head cell).
  - `...\04_paused.png` — PAUSED overlay: veil + "PAUSED", board faintly visible behind.
  - `...\05_game_over.png` — GAME_OVER overlay: "GAME OVER", `Score 70  Best 120`, "Press R to restart · Esc to quit". NOTE for the eye-pass: the head near the right edge looks partially clipped — that is an artifact of my *forced* test state (I placed the snake manually); in real gameplay wall-death stops the snake before it leaves bounds (core.py:167-169), so this is not a renderer bug.
- QA probe scripts also live in the same scratch dir (e.g. `probe_icon_orient.py`, `probe_pygame_icon_orient.py`) — repro tooling for the defect below; scratch entries are pruned after 24h, so the report embeds the essential logic inline.

## VERDICT: FAIL

PASS requires zero BLOCKER and zero MAJOR. One MAJOR found (icon row-order bug, @dev2). Everything else passed, including all five formal G1 criteria. The fix is small (one-line change + regenerate + re-verify); Gate 1b re-run should be quick.

## Per-criterion results

| Criterion | Result | Evidence (command → key output) |
|---|---|---|
| G1-1 tests (≥12 meaningful asserts, 10 topics) | **PASS** | `C:/Users/custu/neon-snake/.venv/Scripts/python.exe scripts/run_tests.py` → `17 passed in 0.01s`, exit 0. AST count of `tests/test_core.py`: 17 test functions / 73 assert statements (≥12 ✓). All 10 SPEC §10 topics covered: initial state (`test_initial_state`), movement/head (`test_movement_updates_head_position`), 180° rejection (`test_reversal_is_rejected_at_step_time`, incl. double-tap RIGHT→UP→LEFT), wall death (`test_wall_collision_ends_round`), self-collision (`test_self_collision_ends_round`), eat growth+10 (`test_eat_grows_snake_and_adds_score`), food-never-on-snake (`test_food_never_spawns_on_snake`, 200-iteration stress), determinism (`test_same_seed_gives_same_food_sequence` + divergence + unseeded), reset keeps best (`test_reset_keeps_best_and_restarts_round` + `test_best_updated_on_death`), PAUSED blocks stepping (`test_paused_blocks_stepping`). Assertions are meaningful, not tautological: exact coordinates, `pytest.approx` speed math, stress loops, higher/lower best-score cases. |
| G1-2 core purity (no pygame in core.py) | **PASS** | `grep -in pygame neon_snake/core.py` → no matches, grep exit 1. Imports are only `random`, `enum`, `__future__`. |
| G1-3 smoke | **PASS** | `... -m neon_snake --smoke-test 500 --seed 42` → `SMOKE OK seed=42 frames=265 score=190 state=GAME_OVER`, exit 0 (early GAME_OVER explicitly acceptable per SPEC §5; frames survived reported). `--smoke-test 100 --seed 7` → `SMOKE OK seed=7 frames=100 score=60 state=PLAYING`, exit 0. `--smoke-test -5 --seed 1` → `SMOKE FAIL: frames must be >= 0 (got -5)` on stderr, exit 1. |
| G1-4 code review vs contract | **PASS** | Full re-read of core.py/renderer.py/main.py/test_core.py. §4 API exact (attribute names, `pending_turn` validated at step against *current* direction then always cleared — core.py:160-163; speed 8→20 ×1.04 — :176-179; eat +10/grow 1 — :173-180; best in memory — :187; reset/start — :134-147,189-192). §5 CLI exact (flags, one `SMOKE OK` line w/ seed+frames+score+state, dummy drivers set in main() before any pygame import — pygame imported lazily only in run_windowed:216, `safe_print` guards every print). §6 controls all wired (main.py:232-251). §7 all visual elements present with exact palette constants (renderer.py:25-43), rounded segments (inset 2, border_radius 8), head glow, sin-pulse food + halo, HUD, overlays, 10–16 particles ~0.4 s fading w/ gravity. Docstrings on all public API; AST unused-import scan: 0 problems; no dead code. See Observations for nits. |
| G1-5 git hygiene | **PASS** | `git log --oneline` → 4/4 commits prefixed (`625e245 [orch]`, `146fe3b [dev2]`, `f86dfa7 [dev1]`, `2f1e50c [orch]`). `git ls-files \| grep -E '\.venv\|^dist/\|^build/\|__pycache__\|\.pytest_cache'` → no matches (exit 1). `git status --porcelain` → empty. |
| E: build.py | **PASS** | `python build.py --dry-run` (re-run fresh) → exit 0, prints cwd + `C:\Users\custu\neon-snake\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed --name NeonSnake C:\Users\custu\neon-snake\run_game.py --icon C:\Users\custu\neon-snake\assets\icon.ico` — exactly SPEC §8. Code review: venv resolution from `__file__` (build.py:36-51), conditional icon w/ note (:93-96), stale `build/` + `dist/NeonSnake.exe` cleanup (:104-110), `BUILD OK: <abs path>` via `exe.resolve()` (:126), non-zero exit on failure incl. signal-negative rc mapping (:118-124), post-build exe-exists check (:121-124). End-to-end build NOT run (Stage C, orchestrator-triggered — per rules). |
| E: scripts/run_tests.py | **PASS** (1 MINOR) | Exit-code propagation verified (17 passed → 0); headless env set (:40-41); absent-`tests/` behavior re-verified in a scratch copy → clear stderr ERROR, exit 2. MINOR defect D2 below (log ordering when piped). |
| E: scripts/smoke_check.py | **PASS** | Headless env before spawning children (:118-120); source target requires exit 0 AND a `SMOKE OK` stdout line (:66-75, matches SPEC §5); exe target judged by exit code only (:92-94, per §8/§9 windowed-no-console); `--timeout` guard default 120 s (:30,107-109); arg validation (:111-116); OVERALL exit 0 iff all pass (:145-151). Re-verified: source-only → `PASS source: SMOKE OK seed=42 frames=265 score=190 state=GAME_OVER` / `OVERALL: PASS` exit 0; `--exe dist/NeonSnake.exe` (not built) → `FAIL exe: executable not found` / `OVERALL: FAIL` exit 1 (correct fail-loud). |
| E: requirements.txt | **PASS** | `pygame-ce>=2.5.8`, `pyinstaller>=6.22.3`, `pytest>=9.2.0` — satisfies SPEC §2 bounds (`pygame-ce>=2.5.8, pyinstaller>=6.22, pytest>=9`); tighter floors are compatible, and match the G0-installed versions. |
| E: README.md | **PASS** | Controls table (README:9-14) matches SPEC §6 verbatim. Run-from-source command actually exercised headless: spawned `python -m neon_snake` with dummy drivers from repo root → alive after 5 s, terminated cleanly, no output/errors (window-process probe, child terminated+waited — nothing left open). Build/smoke commands match script reality (`--dry-run`, `--exe ... --frames 200 --seed 7` flags exist). Layout section includes `scripts/make_icon.py`. Grep for agent/orchestration mentions → none (exit 1). |
| E: assets/icon.ico | **FAIL — defect D1 (MAJOR)** | Header/entry structure valid (15,086 bytes; reserved=0, type=1, count=3; entries 16/32/48 px, bpp=32, planes=1, offsets/sizes in bounds; BMP headers biSize=40, biHeight=2×h). BUT XOR pixel rows are stored **top-down** while the ICO/BMP spec (and the file's own positive biHeight) require **bottom-up** → spec-compliant decoders render the icon vertically flipped. See D1. |
| G: visual frames | **DELIVERED** | 5 PNGs at real window size 672×552, paths above; rendered headless (dummy drivers) by driving `Game` + `Renderer` directly per its API; each vision-inspected (contents described per-frame above). Not committed (scratch dir). |
| H: cross-check handoffs | **dev1: all claims true. dev2: one overstated claim (folded into D1).** | See section below. |

## Defects

### D1 — MAJOR — @dev2 — `assets/icon.ico` + `scripts/make_icon.py:82,84,88`: ICO pixel rows stored top-down; spec requires bottom-up → icon renders vertically flipped

**What's wrong.** The XOR bitmap rows of all three icon images (16/32/48) are written top-first, but a BMP-in-ICO with positive `biHeight` (this file uses `biHeight = 2×h`, make_icon.py:104) must store rows bottom-up. Any spec-compliant decoder therefore renders the icon upside-down: the food orb (design: upper-right, master coords (208,60)) appears lower-right, and the snake/head mirror vertically. This affects the committed `.ico` (Windows Explorer preview) and would be baked into `dist/NeonSnake.exe` at Stage C via `--icon`.

**Root cause (exact).** `make_icon.py:82` — `rgba = tobytes(surf, "RGBA", True)  # top-down`. The comment is wrong: empirically, `pygame.image.tobytes(surf, "RGBA", flipped=True)` returns **bottom-up (BMP) order** — verified with a 2×2 probe surface (red at top-left): `flipped=False` → first pixel red (top-down); `flipped=True` → first pixel = bottom-row default black. The reversal loop at `:88` (`for y in range(h-1, -1, -1)`, comment "BMP rows are bottom-up") then flips the already-bottom-up data **again**, producing top-down output. The `tostring` fallback at `:84` has the same `True` argument and the same bug. (A top-down BMP would signal that with a *negative* biHeight; this file's positive biHeight makes the data internally inconsistent per BMP rules.)

**Evidence (re-runnable).**
- Raw-byte decode: reading the 48 px entry's XOR rows as-is top-down reproduces the `render_master()` design exactly — magenta centroid (38.5, 10.84) vs ground-truth (38.5, 10.84), 38 magenta px both; decoding per spec (bottom-up→flip) puts magenta at y≈36.2 (flipped). Probe: `C:/Users/custu/AppData/Local/hermes/cache/scratch/neon_snake_qa/probe_icon_orient.py` (scratch; logic: parse ICONDIR entries, extract 48 px blob, compare color centroids against `make_icon.render_master()` smoothscaled to 48).
- Decoder reality: `pygame.image.load("C:/Users/custu/neon-snake/assets/icon.ico")` (16×16) differs from the vertically-flipped design by **0/256 pixels** and from the design by 108/256; magenta centroid loaded (12.5, 11.5) vs design (12.5, 3.5). Probe: `.../probe_pygame_icon_orient.py`.
- Empirical tobytes semantics: 2×2 surface, red at (0,0): `tobytes(s,"RGBA",False)` first pixel `(255,0,0,255)`; `tobytes(s,"RGBA",True)` first pixel `(0,0,0,255)` → True = bottom-up.

**Repro command.**
`SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy C:/Users/custu/neon-snake/.venv/Scripts/python.exe C:/Users/custu/AppData/Local/hermes/cache/scratch/neon_snake_qa/probe_pygame_icon_orient.py`
→ `loaded vs truth(vertically flipped) differing px: 0/256` (should be `0/256` vs *same-orientation* truth after the fix).

**Suggested fix.** In `scripts/make_icon.py`, change line 82 to `rgba = tobytes(surf, "RGBA", False)` and line 84 to `pygame.image.tostring(surf, "RGBA", False)` (top-down input), keeping the existing reversal loop at :88 — output then correctly bottom-up. (Equivalently: keep `True` and iterate `for y in range(h)`.) Then regenerate: `C:/Users/custu/neon-snake/.venv/Scripts/python.exe C:/Users/custu/neon-snake/scripts/make_icon.py` from repo root, and verify orientation — e.g. load the ICO and confirm the magenta/food centroid is in the UPPER half (design intent: food upper-right), not the lower half. Optionally add an orientation assertion to `validate()` or the round-trip check so this can't regress.

**Why MAJOR, not BLOCKER.** All five formal G1 criteria pass and `build.py` would not fail at Stage C (PyInstaller accepts the structurally valid file); the game itself never uses the icon. But it is a real bug + format-spec violation in a committed artifact, it is user-visible (Explorer preview; exe icon resource), and Stage C would bake it in — so it must be fixed before Stage C.

### D2 — MINOR — @dev2 — `scripts/run_tests.py:65`: "running: ..." banner appears AFTER pytest output when stdout is piped

**What's wrong.** Observed again this run: piped output shows `17 passed in 0.01s` *before* the parent's `running: ... (cwd=...)` banner. Cause: the parent's stdout is block-buffered when not a TTY; the child pytest writes+flushes to the inherited pipe immediately, and the parent's buffered banner flushes at exit. Cosmetic/log-ordering only — exit codes and behavior are correct.

**Repro.** `C:/Users/custu/neon-snake/.venv/Scripts/python.exe C:/Users/custu/neon-snake/scripts/run_tests.py | cat` → banner after test output.

**Suggested fix.** `print(f"running: ...", flush=True)` at :65, or `sys.stdout.flush()` before `subprocess.run` at :67. May defer (MINOR).

## Observations (not defects, no action required)

- `_is_opposite` exists in both `core.py:45` and `main.py:96`. main.py re-implements rather than importing a private helper — acceptable; noting for awareness only.
- Renderer draws the head segment before body segments (index 0 first, renderer.py:167-175); visually verified fine in frame 02 (inset + rounding prevent overlap artifacts).
- Seed-42 autopilot dies at frame 265 — disclosed by dev1, explicitly acceptable per SPEC §5 ("Reaching GAME_OVER before N ticks is acceptable"). Not a defect.
- README "Requires Python 3.11+" could not be empirically tested (only Python 3.14.9 on this machine); code syntax needs ≥3.10 (`X | None`), `math.tau` ≥3.6 — the claim is safe/conservative.
- `build.py:120` maps a signal-negative PyInstaller rc to 1 — good defensive touch.

## Cross-check: handoff claims vs observed reality (@orch relay context)

- **dev1 (`handoffs/dev1_stageA.md`): every claim reproduced byte-for-byte.** 17 tests / 73 assertions (AST-verified = 73), all smoke lines identical, grep-clean core, lazy-import verified (`pygame` not in `sys.modules` after `import neon_snake.main`), failure path exact, renderer probe window 672×552. Decisions section is honest and matches the code (single-slot pending_turn, tail-cell-inclusive self-collision, death-doesn't-move, tick_count includes fatal tick, seed=random label, fps clamp). Risk note (frame-265 death) confirmed and acceptable. **No overstated claims.**
- **dev2 (`handoffs/dev2_stageA.md`): all functional claims reproduced** (py_compile, dry-run output verbatim, 15,086-byte icon, header parse, run_tests exit-2 path, smoke_check PASS/FAIL behaviors, run_game import, G1 spot check). **One overstated claim:** "assets/icon.ico — ... visually verified (outline clean, reads as intended)". Structure was verified, but orientation never was; under spec-compliant decoding (including pygame's own loader, which dev2 ran but only checked size/masks) the icon renders **upside-down** — defect D1. dev2's `@qa` question (make_icon.py layout conflict): **answered — no conflict** (dev2 owns `scripts/**`, file is referenced in README's layout); the script itself carries the D1 bug.
- Orchestrator rulings applied, not relitigated: make_icon.py approved (existence), run_game.py bare `main()` re-confirmed by reading (run_game.py:7-10) and by exit-code propagation tests (`run_game.py --smoke-test -1` → exit 1; `--smoke-test 10` → exit 0).

## Headless/process hygiene

Every QA command ran foreground and returned; the one windowed probe terminated and waited on its child (returncode reported). No QA-spawned window or process remains open. (Machine-wide `tasklist` shows several external python.exe processes with outside parent PIDs — none spawned by QA; all QA probes exited with their commands.)

## Decisions (conservative rulings where ambiguous)

- Icon flip ruled **MAJOR** (not BLOCKER): G1 criteria all pass and the build wouldn't fail, but it is a real spec-violating bug that Stage C would bake into the deliverable → must fix before Stage C. Verdict rule (zero MAJOR for PASS) therefore yields **FAIL**.
- requirements.txt tighter version floors than SPEC §2 → PASS (stricter bounds satisfy the contract; packages match).
- `_is_opposite` duplication, head-before-body draw order, seed-42 early death → observations, not defects (SPEC-silent or explicitly permitted).
- PNG frames and all probe scripts kept in the scratch dir, never committed (QA may modify nothing in the repo except this report).

## Questions

- none (QA cannot message peers; this report is the relay artifact for @orch).

## Risks / Follow-ups

- **Stage B needed:** relay D1 to @dev2 (one-line fix + regenerate + orientation re-verify); D2 optional/deferrable. Then Gate 1b re-run — expected quick: re-run the five G1 commands + the icon orientation probe.
- Stage C remains blocked until Gate 1 PASS (PLAN §3): the exe must be built from reviewed code, and the icon must be correct before it is embedded.
- Scratch probe files (incl. icon repro tooling) are pruned after 24 h; D1's evidence is embedded inline above so the report stands alone.
- For the orchestrator's visual eye-pass: frames listed under Deliverables; remember frame 05's edge-clipping note (forced-state artifact, not a bug).