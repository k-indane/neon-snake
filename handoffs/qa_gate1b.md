# Handoff: qa — Gate 1b (Stage B fix round 1 re-verification)

Status: DONE — **VERDICT: PASS — Gate 1b PASS — cleared for Stage C.**
Zero BLOCKER, zero MAJOR, zero MINOR. D1 and D2 resolved and independently re-proved; V1–V3 resolved per the orchestrator's visual re-pass (not relitigated here; diff-scope review below confirms the fixes are correct and confined).

## Deliverables

- `handoffs/qa_gate1b.md` — this report (only repo file touched by QA).
- Independent probe scripts in the QA scratch dir (NOT committed, per rules): `gate1b_icon_probe.py` (raw bottom-up decode vs design render, pygame-loader decode, negative control), `gate1b_lum_probe.py` (frame luminance cross-check).

## Verification — per-task results (all re-run by QA, nothing trusted from handoffs)

| Task | Result | Evidence (command → key output) |
|---|---|---|
| 1a. G1-1 tests | **PASS** | `...python.exe scripts/run_tests.py` → `17 passed in 0.01s`, exit 0. |
| 1b. G1-2 core purity | **PASS** | `grep -in pygame neon_snake/core.py` → no matches, exit 1. |
| 1c. G1-3 smoke 500/42 | **PASS** | `-m neon_snake --smoke-test 500 --seed 42` → `SMOKE OK seed=42 frames=265 score=190 state=GAME_OVER`, exit 0 (byte-identical to Stage A). |
| 1d. G1-3 smoke 100/7 | **PASS** | `--smoke-test 100 --seed 7` → `SMOKE OK seed=7 frames=100 score=60 state=PLAYING`, exit 0. |
| 1e. G1-3 failure path | **PASS** | `--smoke-test -5 --seed 1` → exit 1; stdout empty; `SMOKE FAIL: frames must be >= 0 (got -5)` on stderr only (verified by stream-separated runs). |
| 1f. build.py --dry-run | **PASS** | exit 0; prints cwd + `...\python.exe -m PyInstaller --noconfirm --onefile --windowed --name NeonSnake C:\Users\custu\neon-snake\run_game.py --icon C:\Users\custu\neon-snake\assets\icon.ico` — matches SPEC §8, icon flag present. (End-to-end build NOT run — Stage C, orchestrator-triggered.) |
| 2. D1 icon orientation | **RESOLVED — PASS** | See dedicated section below: three independent proofs + regeneration byte-identity. |
| 3. D2 banner ordering | **RESOLVED — PASS** | `...python.exe scripts/run_tests.py 2>&1 \| cat` → banner `running: ... -m pytest tests -q (cwd=...)` prints BEFORE `................. [100%] / 17 passed in 0.01s`; exit 0 propagates through the pipe. |
| 4. Fix-diff review | **PASS — in scope** | See section below. |
| 5. Git hygiene | **PASS** | `git log --oneline` → 9 commits, all prefixed: `[orch]`×4 (2f1e50c, 625e245, a9bf07a, 8c0a1b3), `[dev1]`×2 (f86dfa7, 60abbc8), `[dev2]`×2 (146fe3b, 78c7604), `[qa]`×1 (f871399). `git status --porcelain` → empty (clean). `git ls-files` → 23 files; grep for `.venv/dist/build/__pycache__/.pytest_cache/*.png` → none tracked. `git diff --stat f871399..HEAD` → exactly 7 files, all attributable to the 4 new commits (PLAN.md [orch]; renderer.py + dev1 handoff; make_icon.py + run_tests.py + icon.ico + dev2 handoff). SPEC.md untouched. |
| 6. Cross-check handoffs | **PASS — claims reproduce** | See section below; one measurement-formula note, ruled non-defect. |

## D1 resolution evidence (independent, from the committed file on disk)

Probe: `gate1b_icon_probe.py` (scratch). Parses `assets/icon.ico` (15,086 bytes; ICONDIR reserved=0 type=1 count=3; all three BMP headers biSize=40, biHeight=2×h, bpp=32 valid), decodes each entry's XOR rows **honoring bottom-up storage**, isolates magenta orb pixels, computes centroids:

- **Raw decode vs fresh design render (`make_icon.render_master()` smoothscaled)** — exact match, all upper-half:
  - entry 0 16×16: file centroid (12.50, **3.50**) n=12 = design (12.50, 3.50) n=12 ✓
  - entry 1 32×32: file centroid (25.50, **7.00**) n=32 = design (25.50, 7.00) n=32 ✓ (dev2 claimed y≈7.00/32 — reproduced exactly; design expectation ~7.5 ✓)
  - entry 2 48×48: file centroid (38.50, **11.13**) n=62 = design (38.50, 11.13) n=62 ✓
- **pygame ICO-loader decode**: native pick 16×16 → orb centroid (12.50, 3.50), upper half ✓; upscaled 64×64 → (53.22, **13.91**) n=**228** — reproduces dev2's claimed numbers exactly ✓.
- **Negative control (re-reverse stored rows = simulate old bug)**: tampered file rejected by QA's own assert (centroids y=11.50/16, 24.00/32, 35.87/48 — all lower half) AND by dev2's `check_orientation()` (`AssertionError: entry 0 (16x16): orb centroid y=11.5 not in upper half — XOR rows stored top-down`). The guard discriminates; it is not vacuous ✓.
- **Regeneration reproducibility**: ran the fixed `scripts/make_icon.py` from a scratch copy (repo untouched; `git status` clean afterwards) → exit 0; self-check output matches dev2's handoff digit-for-digit (`orientation OK: entry 0 16x16: orb centroid y=3.50/16 ... 12 px`, `entry 1 ... y=7.00/32 ... 32 px`, `entry 2 ... y=11.13/48 ... 62 px`, `pygame-decoded orientation OK: orb centroid y=13.9/64 ... 228 px`); output file is **byte-identical** to the committed `assets/icon.ico` (`cmp` → identical). The committed artifact is exactly what the committed generator produces.

**D1 verdict: RESOLVED.** Fix (`tobytes/tostring(..., "RGBA", False)` + retained bottom-up write loop) is precisely the root cause identified in Gate 1; the added `check_orientation()` guard + strengthened pygame round-trip assert make regressions impossible to miss.

## Fix-diff review (task 4)

**dev1 `60abbc8`** — files: `neon_snake/renderer.py` + `handoffs/dev1_stageB.md` only. `core.py`, `main.py`, `tests/` untouched ✓ (diff stat). Ownership ✓.
- V1: `draw()` skips `_draw_food`/`_draw_snake` while `state is MENU` (grid+HUD kept); controls rebuilt as `(key, action)` tuples, two columns (key right-aligned in fixed-width column, action left-aligned at 28 px gap, block centered). Correct and confined ✓.
- V2: `VEIL` (0,0,0,150) → (2,4,10,185). Veil already blitted for MENU/GAME_OVER/PAUSED, so GAME_OVER is dimmed too — matches the handoff's "nice-to-have" note ✓.
- V3: burst palette → food family (`#ff4d6d/#ff7a92/#ff2d55/#ffd6e0`) + white-hot core `#fff2f5`; radius 1.5–3.5 → 2.5–4.5; speed 60–170 → 95–155; evenly spaced angles ±0.12 rad jitter; gravity 260→160; fade linear → `1−t²` (clamped `max(0.0, ...)`). **SPEC §7 invariants preserved**: count `randint(10,16)` ✓, TTL 0.35–0.45 s ("~0.4 s") ✓, fading ✓. §7-mandated palette constants (BG/snake/food/HUD/text) all unchanged ✓.
- No new dead code/unused imports: repo-wide AST unused-import probe re-run → **0 problems**; `py_compile` on all three changed .py files → exit 0. All new constants referenced.

**dev2 `78c7604`** — files: `scripts/make_icon.py`, `scripts/run_tests.py`, `assets/icon.ico`, `handoffs/dev2_stageB.md`. All dev2-owned ✓; dev1's files untouched ✓.
- `surf_to_ico_image`: `flipped=True`→`False` at both tobytes/tostring calls; reversal loop retained (now correct: top-down source → bottom-up BMP rows). Comments fixed.
- `check_orientation()`: new permanent guard, called in `main()` before write; bottom-up decode + upper-half centroid assertion per entry, with pixel-count floor (`n == 0` raises). Negative control proves it fires (above). The pygame round-trip assert blits to an explicit SRCALPHA surface (headless-safe) and upscales to 64² — degrades to a printed note if no orb pixels isolate (acceptable; at 16² there are 12).
- `run_tests.py`: `flush=True` on the banner — D2 fix, behavior verified above.
- No scope creep; no dead code introduced (`py_compile` OK, AST scan OK).

## Cross-check: Stage B handoff claims vs observed reality (task 6)

- **dev1 (`handoffs/dev1_stageB.md`): all material claims reproduce.** Renderer-only diff ✓; smoke lines byte-identical ✓; grep-clean core ✓; frames exist in the claimed scratch dir at the claimed names/sizes ✓; no windows/processes left open ✓ (all QA runs synchronous; no strays attributable to QA).
  - **Note (ruled non-defect, formula-dependent):** dev1's claimed mean luminances (10.1/19.0/19.4/7.9/8.9) differ from QA's recomputation of the same PNGs (Rec.601: 11.47/20.71/21.11/9.48/10.55; plain channel avg: 12.93/23.31/23.69/11.24/12.41). dev1 did not state their formula. **Every ordering and drop claim holds**: paused darker than playing (−54% Rec.601 vs claimed −58%), game-over darker than playing, particles add light over plain playing, menu between. The V2 fix itself was visually confirmed FIXED by the orchestrator's re-pass, so the absolute-value mismatch is a measurement-formula artifact, not an overstated fix claim.
- **dev2 (`handoffs/dev2_stageB.md`): every claimed number reproduces exactly** — orientation centroids (3.50/16, 7.00/32, 11.13/48; pygame-decoded 13.9/64, 228 px), negative-control rejection message, D2 pipe behavior, unchanged dry-run with icon flag, 15,086-byte icon, byte-identical regeneration. **No overstatements found.**
- **dev2's `@qa` question answered:** "please re-run your orientation probe at Gate 1b against the committed assets/icon.ico" → **DONE, PASS** — raw bottom-up decode and pygame-loader decode both place the orb centroid in the upper half for all three entries (numbers above). No further action needed from dev2 on D1.

## Decisions

- Luminance absolute-value mismatch between dev1's claim and QA's recomputation ruled a **non-defect** (undisclosed formula; relative claims and the visually-confirmed fix hold). Documented for transparency.
- V1–V3 treated as resolved on the strength of the orchestrator's visual re-pass, per instruction; QA's diff review confirms code correctness/scope but does not re-adjudicate the visual judgment.
- Verdict rule applied as stated: zero BLOCKER/MAJOR + D1/D2 resolved + V1–V3 resolved via orchestrator pass → **PASS**.

## Questions

- none (QA cannot message peers; this report is the relay artifact for @orch). dev2's `@qa` question is answered inline above.

## Risks / Follow-ups

- **Stage C cleared.** Build `dist/NeonSnake.exe` from commit `8c0a1b3` (or later HEAD) — the tree is clean and every G1 criterion re-proved against it. The corrected icon will be embedded via `--icon` (dry-run confirms the flag path).
- Gate 2 reminders (for the next QA round): exe exists >1 MB; `scripts/smoke_check.py --exe dist/NeonSnake.exe --frames 200 --seed 7` exit 0 (exe judged by exit code only — windowed build has no console); README commands executed literally; sign-off in `handoffs/qa_gate2.md`.
- Probe scripts live in the QA scratch dir (24 h prune); D1 evidence is embedded inline above so this report stands alone.