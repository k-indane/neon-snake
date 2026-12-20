# Handoff: qa — Gate 3-source (HOTFIX H1 source re-verification)

Status: DONE — **VERDICT: PASS — Hotfix source verification PASS — exe rebuild cleared to proceed.**
Zero BLOCKER, zero MAJOR, zero MINOR. All six tasks verified with my own commands; dev1's handoff claims reproduce without overstatement.

Scope note: this gate is **source-level only**. Real-desktop pixel E2E (menu/gameplay/restart captures) is being run by the orchestrator in parallel; the exe rebuild (dev2, in progress) and exe-level verification are tracked separately and are **not** covered by this verdict.

## Per-task results

| Task | Result | Evidence (command → key output) |
|---|---|---|
| **1. Diff review (`git show 7f75594`)** | **PASS** | (a) Production change is **exactly one line**: `+        pygame.display.flip()  # present the frame; without this the window stays black` inserted after `renderer.draw(game, dt, elapsed)` **inside** the `while running:` loop of `run_windowed` (`neon_snake/main.py:261`); `pygame.quit()` stays outside the loop. Repo-wide grep: the only `flip`/`display.update` occurrence in production code is `main.py:261`. `Renderer.draw` untouched/surface-only: `git diff 3d0113c..7f75594 --stat -- neon_snake/renderer.py neon_snake/core.py` → **empty**; `draw` signature unchanged (`renderer.py:96`). (b) `tests/test_windowed_presentation.py` (78 lines, new): dummy SDL drivers set at module import **before** `import pygame` (lines 23–26); deterministic (`FRAMES_BEFORE_QUIT=3`, scripted `event.get` pump, `seed=1, fps=240`, no wall-clock dependence); fast (0.23–0.29 s in my runs); asserts `flips["n"] >= 1` with the clear message "run_windowed never presented a frame (no pygame.display.flip) — the real window stays black" (lines 74–77), plus `rc == 0`, `polls == 4`, `draws >= 3`, `flips == draws`. (c) No scope creep: commit stat = exactly 3 files — `neon_snake/main.py` (+1), `tests/test_windowed_presentation.py` (+78, new), `handoffs/dev1_hotfix_flip.md` (+104). |
| **2. RED check (scratch copy, repo untouched)** | **PASS — test discriminates** | Copied `neon_snake/` + `tests/` (HEAD) to `…\scratch\qa_hotfix_red_v2\`. Pristine copy: `1 passed in 0.29s`, exit 0. Removed the flip line in the **scratch copy** (`sed -i`; repo never touched): `flip-lines-remaining=0` → test **FAILED**, exit 1, `AssertionError: run_windowed never presented a frame (no pygame.display.flip) — the real window stays black` / `assert 0 >= 1`, `1 failed in 0.29s` — failure at line 74 (the flips assert) proves the prior asserts (`rc==0`, `polls==4`, `draws>=3`) passed: harness sound, failure specific to missing presentation. Restored `main.py` from repo HEAD → `1 passed in 0.23s`, exit 0. `git status --porcelain` empty after the exercise. (Process note: the harness blocked `rm -rf` of a stale scratch dir in unattended mode; worked around with a fresh directory name — no recursive delete performed.) |
| **3. GREEN regression at real HEAD** | **PASS** | `scripts/run_tests.py` → banner + `18 passed in 0.21s`, exit 0 (17 core + 1 presentation). Smoke 500/42 → `SMOKE OK seed=42 frames=265 score=190 state=GAME_OVER`, exit 0 — **byte-identical** to my Gate-1 record. Smoke 100/7 → `SMOKE OK seed=7 frames=100 score=60 state=PLAYING`, exit 0 — **byte-identical**. Core purity: `grep -in pygame neon_snake/core.py` → no matches (exit 1). `build.py --dry-run` → exit 0, unchanged SPEC §8 command incl. `--icon`. **No end-to-end build run** (dev2 rebuilding concurrently). |
| **4. Hygiene** | **PASS** | 19 commits, `grep -cvE '^\[(orch\|dev1\|dev2\|qa)\]'` → **0 unprefixed**. `git status --porcelain` → clean. `git ls-files` → 29 tracked files, no `.venv/dist/build/__pycache__/.pytest_cache/.png` entries. Processes: every QA-launched process dead and PID-confirmed (probe PIDs 10536/22624/27216 absent; no pytest). **Transparency note:** during the hygiene sweep `tasklist` briefly showed one `NeonSnake.exe` (PID 2296) **not attributable to QA** — all my runs are synchronous/headless and my probe PIDs were already confirmed gone; it vanished on immediate re-check (`NO NeonSnake processes now`), consistent with the orchestrator's declared real-desktop E2E and/or dev2's rebuild verification. QA killed nothing that was not QA's own. |
| **5. Cross-check dev1 handoff** | **PASS — no overstatements** | See section below. |
| **6. Verdict** | **PASS** | Zero BLOCKER/MAJOR/MINOR → "Hotfix source verification PASS — exe rebuild cleared to proceed." |

## Cross-check: `handoffs/dev1_hotfix_flip.md` claims vs observed reality

- **Fix location/content:** "one line, `neon_snake/main.py:261`" ✓ — exact line number and exact diff snippet reproduce; presentation in the loop, not in `Renderer.draw` ✓ (renderer/core byte-unchanged).
- **RED evidence:** claimed `1 failed in 0.31s` with `AssertionError … assert 0 >= 1` and "(draws >= 3, rc == 0, polls == 4 all passed)" ✓ — my independent RED reproduction shows the identical failure text and failure-at-flips-assert placement (which mechanically proves the prior asserts passed); my timing 0.29 s vs claimed 0.31 s (immaterial variance).
- **GREEN evidence:** claimed `1 passed in 0.25s`, `flips == draws == 4` ✓ — my runs pass in 0.23–0.29 s; the equality assert passes; the exact count 4 is consistent with the loop structure (3 empty polls + 1 QUIT iteration, each drawing and flipping once) though PASS output doesn't print counts — implied, not overstated.
- **Regression evidence:** claimed `18 passed in 0.18s` ✓ (mine 0.21 s — immaterial); both smoke lines claimed "byte-identical to previous runs" ✓ verified byte-for-byte against my Gate-1 records.
- **"No windows or background processes left open (all runs headless under dummy drivers)"** ✓ consistent with observation (dummy-driver pytest cannot present a real window; no QA-attributable strays; the transient PID 2296 is attributed above to parallel orchestrator/dev2 activity).
- **"dist/ untouched — exe rebuild is the orchestrator's trigger"** — historical claim at commit time; not retroactively verifiable and consistent with git state and dev2's currently-authorized rebuild. Accepted.
- **Windowed-path sanity claims** ✓ verified by code read: QUIT → `running=False` (main.py:233–234); Esc → same (line 251 region); `K_r` handled only in GAME_OVER → `game.reset()` (line 248); MENU arrows/WASD → `start()` + buffered `turn()` (lines 238–240). "R during PLAYING/PAUSED/MENU does nothing — by design" matches SPEC §6.
- **FYI on `taskkill /F /IM NeonSnake.exe /T` for one-file `--windowed` builds** ✓ accurate — matches my Gate-2 probe experience (bootloader parent + child share the image name).
- **Overstatements found: none.**

## Key-hierarchy decision

- The transient non-QA `NeonSnake.exe` (PID 2296) was **not** killed by QA: the orchestrator declared real-desktop pixel E2E running in parallel and dev2 is rebuilding concurrently; killing an in-flight verification process would sabotage that work. Attribution + natural disappearance documented instead. The gate criterion "kill everything you start" is satisfied (all QA-started processes confirmed dead by PID).
- RED exercise performed on a scratch copy only (first attempt blocked by the harness's unattended-mode guard on `rm -rf`; resolved with a fresh directory — no rule bent, no repo touched).

## Structural lesson (for the project record)

Gates 1/1b/2 verified logic (smoke), surface pixels (`image.save` captures), and process aliveness — but **no gate ever inspected the presented window**, because surface capture bypasses presentation entirely. The regression test now closes that gap at source level by counting real `display.flip` calls under the dummy driver. Real-desktop pixel E2E (orchestrator, parallel) is the complementary end-user-level proof.

## Questions

- none. (Report is the relay artifact for @orch. dev1's `@orch` FYI is acknowledged and consistent with Gate-2 practice.)

## Risks / Follow-ups

- This verdict clears the **source** for rebuild; it is not exe-level verification. The rebuilt exe must pass its own gate (size/hash record, `smoke_check --exe` on two seeds, bounded window probe with `taskkill /F /IM NeonSnake.exe /T`, and — per the structural lesson — real-desktop pixel confirmation by the orchestrator's E2E) before delivery is re-claimed.
- Scratch artifacts (`qa_hotfix_red_v2/` copy) remain outside the repo, 24 h auto-prune; not committed per rules.
- Record for @orch: dev2's M1 fix (`239b680`) observed in README — activation section now lists `.venv\Scripts\activate` (line 30, cmd/PS), `source .venv/Scripts/activate` (line 32, Git Bash), `source .venv/bin/activate` (line 34, Linux/macOS) — matches the Gate-2 M1 suggested fix. My M1 is closed by that commit (not re-litigated here; out of hotfix scope).