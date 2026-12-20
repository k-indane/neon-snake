# Handoff: dev2 — HOTFIX Stage C (exe rebuild after display.flip() fix)

Status: DONE

Deliverables:
- `dist/NeonSnake.exe` (gitignored artifact, NOT committed) — rebuilt from HEAD
  `7f75594` ([dev1] HOTFIX H1: `pygame.display.flip()` present-frame fix + regression
  test). Absolute path: `C:\Users\custu\neon-snake\dist\NeonSnake.exe`.
  Size: **15,750,869 bytes**. sha256: `ba59ba6d38699543d71202fea18c5b08724e6acd7550ac3d7d4ee4273ab5f0fe`
  (first 16 hex: **`ba59ba6d38699543`** — differs from the old `a17fb800…` build, as expected).
- `handoffs/dev2_hotfix_rebuild.md` — this file. No source files touched (dev1 owns
  neon_snake/**; the flip fix was already committed there).

Fix-line confirmation (pre-check):
- `git log --oneline | head -3` → `7f75594 [dev1] HOTFIX H1: present frames via
  display.flip() in windowed loop + TDD regression test` on top; tree clean.
- `grep -n "display.flip" neon_snake/main.py` →
  `261:        pygame.display.flip()  # present the frame; without this the window stays black`
  (matches the expected ~:261).

Build evidence:
- `C:/Users/custu/neon-snake/.venv/Scripts/python.exe build.py` from repo root → exit 0,
  duration **14 s** (warm build). No exe-lock error; build.py's stale-artifact cleanup
  removed the old exe first. Key lines: `INFO: Building EXE from EXE-00.toc completed
  successfully.`, `INFO: Build complete! The results are available in:
  C:\Users\custu\neon-snake\dist`, `BUILD OK: C:\Users\custu\neon-snake\dist\NeonSnake.exe`.
- Artifact check: `stat` → 15,750,869 bytes, fresh mtime (2026-12-20 15:35 -0800);
  `sha256sum` as above.

Smoke + probe evidence:
- `python scripts/smoke_check.py --exe dist/NeonSnake.exe --frames 200 --seed 7` → exit 0:
  `PASS  source: SMOKE OK seed=7 frames=200 score=120 state=PLAYING` (byte-identical to
  the Stage C run — determinism holds),
  `PASS  exe: exit code 0 (C:\Users\custu\neon-snake\dist\NeonSnake.exe)`,
  `OVERALL: PASS`.
- Windowed-launch probe (real SDL video path, bounded scratch script, single launch):
  launched exe with no flags → `pid=2296`; after 6 s `alive=True (poll=None)`;
  tasklist showed bootloader `NeonSnake.exe 2296` + app child `NeonSnake.exe 27448`;
  `taskkill /F /IM NeonSnake.exe /T` rc=0 terminated child 27448 then launcher 2296;
  post-kill tasklist: `INFO: No tasks are running which match the specified criteria.`
  → PROBE RESULT: PASS, probe exit 0. Window visible ~6 s (expected/allowed); nothing
  left running. Pixel-level content verification is the orchestrator's job per task note.

Decisions:
- Reused the Stage C bounded probe script verbatim (same launch→wait→tasklist→taskkill
  /T→verify pattern) for consistency of evidence.
- Committed handoff only; dist/ stays out of git per .gitignore.

Questions: none.

Risks / Follow-ups:
- Old delivered artifact (`a17fb800…`, 15,749,965 B) must be replaced everywhere it was
  referenced (user delivery / Stage D) — the corrected artifact is `ba59ba6d…`,
  15,750,869 B. QA re-verification of source (concurrent commits) did not conflict with
  this commit.
