# Neon Snake — Orchestration Plan & Communication Protocol

Author: Orchestrator (main Hermes agent). This file is the source of truth for team
structure, stage gates, and how agents communicate. `SPEC.md` is the frozen technical
contract. Neither file may be edited by dev/QA agents — request changes via `@orch` in
a handoff; the orchestrator applies them and re-commits.

## 1. Goal

Ship a visually polished, functionally complete Snake game ("Neon Snake") as a single
double-clickable Windows executable at `dist/NeonSnake.exe`, built by a small agent team
with formal verification gates.

## 2. Team & Roles

| Agent | Role | File ownership |
|---|---|---|
| **Orchestrator** | Plans, writes/frozen spec, relays ALL inter-agent messages, runs gates, decides GO/NO-GO, delivers to user | `PLAN.md`, `SPEC.md`, `.gitignore`, relay messages |
| **Develop 1 (`dev1`)** | Game engine: pure logic core, pygame renderer, input, states, CLI (`--smoke-test`), unit tests | `neon_snake/**`, `tests/**` |
| **Develop 2 (`dev2`)** | Build & release engineering: PyInstaller pipeline, helper scripts, app icon, README | `run_game.py`, `build.py`, `requirements.txt`, `scripts/**`, `assets/**`, `README.md` |
| **QA (`qa`)** | Independent verification at each gate. Runs everything itself; never trusts handoff claims. Never edits code — files defects instead | `handoffs/qa_*.md` reports only |

Ownership is exclusive: an agent never modifies files owned by another agent.

## 3. Stages & Gates

| Stage | Owner(s) | Content | Exit criteria |
|---|---|---|---|
| **G0 Setup** | orch | Repo + git init, `.venv` (pygame-ce 2.5.8, pyinstaller 6.22.3, pytest 9.2.0 on Python 3.14.9), headless pygame verified, PLAN+SPEC committed | DONE (committed) |
| **Stage A** (parallel) | dev1 + dev2 | dev1: full game per SPEC + passing tests + verified smoke run. dev2: full build infra per SPEC (working `build.py`, scripts, icon, README) | Both handoffs committed to `handoffs/` |
| **Gate 1** | qa | Source review vs SPEC acceptance criteria **G1**; QA independently runs tests + smoke | Verdict in `handoffs/qa_gate1.md`: PASS → Stage C; FAIL → Stage B |
| **Stage B** (fix rounds, max 2) | orch relays → owning dev | Orchestrator relays QA defect list to the owning developer; dev fixes, re-verifies, commits, updates handoff; QA re-runs Gate 1 (Gate 1b) | Gate 1 PASS |
| **Stage C** | dev2 | Build `dist/NeonSnake.exe` via `build.py` from committed (reviewed) code; self-check exe with `scripts/smoke_check.py --exe` | Exe exists + exe smoke passes |
| **Gate 2** | qa | Verify acceptance criteria **G2**: exe smoke via `smoke_check.py --exe`, README commands actually executed, git hygiene | Sign-off in `handoffs/qa_gate2.md` → Stage D |
| **Stage D** | orch | Final orchestrator verification + delivery to user | User receives exe path |

Rules:
- Stage C starts only on Gate 1 PASS — the exe must be built from reviewed code.
- Fix rounds are strictly sequential: QA → orchestrator → owning dev → re-verify → QA.
  No agent skips the orchestrator.
- Any agent reporting `BLOCKED` in a handoff halts its stage until the orchestrator
  resolves or reassigns.

## 4. Communication Protocol

Children cannot call each other or the user directly. All inter-agent communication
happens through two channels:

1. **Orchestrator relay** — task assignments and `continue` messages quoting the exact
   excerpt of the peer message being relayed.
2. **Persistent handoff files** — `handoffs/<agent>_<stage>.md`, committed to git, so
   every agent can read the full message history of the project.

Addressing convention inside handoffs and relay messages: name the target explicitly —
`@dev1:`, `@dev2:`, `@qa:`, `@orch:`.

### Wait semantics (blocking gates)

- dev1 and dev2 run **in parallel** in Stage A against the frozen SPEC contract; they
  depend on the contract, not on each other's code. Cross-dependencies are pre-defined
  in SPEC §Repo layout (e.g. `run_game.py` entry point is dev2's).
- Gate 1 begins only when **both** Stage A handoffs are committed.
- Gate verdicts block the next stage; the orchestrator issues the GO signal.
- Deadlock/ambiguity rule: if a handoff contains an unanswered `@`-question from another
  agent, the orchestrator must resolve it in the next relay — questions never go
  unanswered across a stage boundary.

### Handoff template (mandatory at end of every task)

```markdown
# Handoff: <agent> — <stage>
Status: DONE | DONE_WITH_WARNINGS | BLOCKED
Deliverables: <files created/changed>
Verification: <exact commands run + key output lines; honest — QA will re-run>
Decisions: <assumptions made where SPEC was silent>
Questions: <@agent: question ...> or "none"
Risks / Follow-ups: <...>
```

## 5. Engineering Conventions

- **Git**: branch `main`; commit prefixes `[orch]`, `[dev1]`, `[dev2]`, `[qa]`; small
  scoped commits; never rewrite history; never commit `.venv/`, `build/`, `dist/`
  (gitignored); commit your handoff file together with your work.
- **Python**: use ONLY the repo venv interpreter
  `C:/Users/custu/neon-snake/.venv/Scripts/python.exe`. No global installs.
- **Headless rule**: any pygame process used for verification must run with
  `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy` and must not leave windows or processes
  open. See SPEC §Pitfalls (windowed exe has no console — guard stdout).
- **Windows/bash**: the terminal shell is git-bash (MSYS). `cd /c/Users/custu/neon-snake`
  works, but native Windows programs (python.exe, git.exe, pyinstaller) need `C:/`-style
  paths passed as arguments — `/c/...` arguments break them.

## 6. Status Log (orchestrator keeps current)

- [x] G0 setup — repo, venv, deps, headless check, PLAN+SPEC committed (`2f1e50c`).
- [x] Stage A — dev1 game (`f86dfa7`: core/renderer/CLI, 17 tests/73 assertions, smoke verified); dev2 infra (`146fe3b`: build pipeline, scripts, icon, README). Both handoffs committed; tree clean.
- [x] Gate 1 — QA source review — round-1 verdict: **FAIL** (0 BLOCKER, 1 MAJOR, 1 MINOR; report `f871399 [qa]`). All five G1 criteria PASS; dev1's claims reproduced byte-for-byte. Defects: **D1 MAJOR @dev2** (icon ICO rows written top-down → vertically flipped in spec-compliant decoders; would be baked into exe at Stage C), **D2 MINOR @dev2** (run_tests.py banner prints after pytest output when piped). Orchestrator visual pass on QA's 5 frames: playing frame + game-over text clean; filed **V1 MINOR @dev1** (MENU: decorative snake/orb overlap the "Arrows / WASD" text; controls column ragged), **V2 MINOR @dev1** (PAUSED lacks SPEC §7 dim layer), **V3 MINOR @dev1** (eat particles read as faint white specks — brighten + color-match food).
- [x] Stage B — fix round 1/2 COMPLETE: dev1 `60abbc8` (V1 menu clearance + aligned columns, V2 veil on PAUSED/GAME_OVER, V3 bright radial food-colored burst — orchestrator visual re-pass on fresh frames: all FIXED, no regressions); dev2 `78c7604` (D1 bottom-up ICO rows + permanent `check_orientation` guard with negative control, D2 `flush=True`). Tree clean; fix diffs touch owned files only.
- [x] Gate 1b — QA re-verification — **PASS — cleared for Stage C** (report `885f84a [qa]`; zero BLOCKER/MAJOR/MINOR; all five G1 commands re-run green; icon orientation proven 3 independent ways + negative control + byte-identical regen; D2 resolved; fix diffs in scope; hygiene clean; dev1 luminance-figure note ruled non-defect).
- [x] Stage C — exe build COMPLETE: `dist/NeonSnake.exe` — **15,749,231 bytes**, sha256:7b53d17d2368a9fa…, built from reviewed HEAD `0b22a6e` in ~7 s (warnings benign); dev2 self-checks: `smoke_check.py --exe --frames 200 --seed 7` → OVERALL PASS (source `SMOKE OK ... score=120 state=PLAYING`, exe exit 0); windowed-launch probe pid 3688 alive at 6 s then cleanly killed. Handoff `bc80c5e`. Size/hash/tree independently confirmed by orchestrator; no lingering processes.
- [x] Gate 2 — QA exe verification + sign-off — **PASS — Neon Snake approved for delivery** (report `3d0113c [qa]`; zero BLOCKER/MAJOR; exe smoke PASS on seeds 7 & 42 + post-rebuild; every README command executed literally incl. full rebuild; hygiene clean; dev2 Stage C claims reproduced with no overstatements). FINAL delivery artifact = QA's post-rebuild exe: **15,749,965 bytes, sha256:a17fb800d2422222…** (source identical to reviewed HEAD; post-rebuild smoke PASS). One MINOR filed: **M1** (README.md:32 Git Bash activation command fails on Windows) → fix round 2 relayed to dev2 — IN PROGRESS.
- [x] M1 CLOSED — dev2 `239b680`: README activation section now per-shell labeled (cmd/PowerShell `.venv\Scripts\activate`, Git Bash `source .venv/Scripts/activate`, Linux/macOS `source .venv/bin/activate`); verified with repro-before (exit 1) + subshell verify-after (Python 3.14.9, exit 0). Artifact untouched.
- [x] Stage D — DELIVERY — orchestrator final verification complete: tree clean at `239b680`, artifact unchanged (**15,749,965 B, sha256:a17fb800d2422222…**), final exe smoke re-run → OVERALL PASS exit 0. Delivered to user with run instructions.
- [ ] **HOTFIX H1 (user-reported, post-delivery)** — User: exe opens as a completely black, unresponsive window. Diagnosis (systematic-debugging Phase 1, orchestrator): **root cause = missing surface presentation** — `pygame.display.flip()`/`update()` never existed in the windowed path (grep count 0 in renderer.py/main.py; `git log -S` empty since Stage A); `run_windowed` paints the surface every frame but never presents it → black window; input IS processed but invisible. Why every gate missed it: smoke mode is logic-only; headless frames were captured via `image.save(surface)` which bypasses presentation; windowed probes only checked process-aliveness. Real window pixels were never inspected by anyone. **Fix LANDED**: dev1 `7f75594` (strict TDD — flip-counter regression test RED without the one-line `pygame.display.flip()` in `run_windowed`, GREEN with it; 18 tests pass; smoke byte-identical). **Orchestrator source E2E: PASS** — marker-driven real-window harness (real SDL video driver, synthetic keyboard events via monkeypatched `pygame.event.get`): real desktop pixels captured for MENU (title/prompt/controls/HUD), K_UP → gameplay → wall death → GAME_OVER overlay, K_r → restart (fresh horizontal round played to the right wall), clean `EXIT rc=0`, all markers consumed, no leftover processes. **QA Gate 3-source: PASS** (`268dfba [qa]`, zero defects — diff review confirms one-line fix with no scope creep; RED reproduced in scratch copy proving the regression test discriminates; 18 tests + byte-identical smoke lines; hygiene clean). **dev2 rebuild: DONE** (`cc24b23`) — new artifact `dist/NeonSnake.exe` **15,750,869 B, sha256:ba59ba6d38699543…** (smoke self-check OVERALL PASS; windowed-launch probe clean; old a17fb800 exe superseded). **Orchestrator EXE pixel capture: PASS** — rebuilt exe launched detached; real desktop screenshot shows the full MENU (title/prompt/controls/HUD); exe killed, nothing left running. **H1 CLOSED — re-delivered to user.**
