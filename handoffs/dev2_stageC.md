# Handoff: dev2 — Stage C (exe build)

Status: DONE

Deliverables:
- `dist/NeonSnake.exe` — built artifact (gitignored, NOT committed): absolute path
  `C:\Users\custu\neon-snake\dist\NeonSnake.exe`, size **15,749,231 bytes** (~15.0 MB,
  > 1 MB per G2 criterion 6). Built from reviewed HEAD `0b22a6e` via
  `build.py` (one-file, windowed, icon embedded — PyInstaller log: "Copying icon to EXE").
- `handoffs/dev2_stageC.md` — this file. No script changes were needed in Stage C.

Build evidence:
- Pre-check: `git log --oneline | head -3` → `0b22a6e [orch] Gate 1b PASS logged; Stage C opened`
  on top, `885f84a [qa]` directly below (expected: orch logged the PASS after QA);
  `git status` clean before building.
- `C:/Users/custu/neon-snake/.venv/Scripts/python.exe build.py` from repo root → exit 0.
  Key lines: `Bootloader ...runw.exe` (windowed bootloader), `Copying icon to EXE`,
  `Building EXE from EXE-00.toc completed successfully.`, `Build complete! The results
  are available in: C:\Users\custu\neon-snake\dist`, `BUILD OK: C:\Users\custu\neon-snake\dist\NeonSnake.exe`.
- Build duration: **~7 s** wall clock (PyInstaller internal timestamps ≈ 5.9 s) — much
  faster than the 1–3 min estimate in SPEC §9; machine was warm.
- `build/NeonSnake/warn-NeonSnake.txt`: only standard-benign entries — optional imports
  (numpy, OpenGL, typing_extensions, _scproxy, java/vms platform probes), POSIX-only
  modules (posix, fcntl, pwd, grp, resource, _posixsubprocess — irrelevant on Windows),
  `pygame.__file__` quirk, and `collections.abc` (known PyInstaller-on-3.14 analysis
  false positive; runtime resolution is proven by the passing exe smoke, which exercises
  the full `neon_snake.main` import chain). No action needed; exe passes all checks.

Smoke + probe evidence:
- `python scripts/smoke_check.py --exe dist/NeonSnake.exe --frames 200 --seed 7` → exit 0:
  `PASS  source: SMOKE OK seed=7 frames=200 score=120 state=PLAYING`
  `PASS  exe: exit code 0 (C:\Users\custu\neon-snake\dist\NeonSnake.exe)`
  `OVERALL: PASS` — matches G2 criterion 7 verbatim.
- Windowed-launch probe (real SDL video path, bounded script, single launch):
  launched exe with no flags → `pid=3688`; after 6 s `alive=True (poll=None)`;
  tasklist showed BOTH processes (`NeonSnake.exe 3688` bootloader, `NeonSnake.exe 2064`
  app child); `taskkill /F /IM NeonSnake.exe /T` rc=0 terminated both (child 2064, then
  3688); post-kill tasklist: `INFO: No tasks are running which match the specified
  criteria.`; launcher exit code 1 (expected for a forced terminate). PROBE RESULT: PASS.
  A real window was on the desktop for ~6 s — expected and allowed per task instructions;
  nothing left running.
- No PyInstaller warnings required diagnosis; no fixes were needed (task 5 not invoked).

Decisions:
- Ran the build from the orchestrator-opened HEAD `0b22a6e` (contains QA's Gate 1b PASS
  commit `885f84a` + dev1's Stage B fixes `60abbc8`), per "build from the reviewed HEAD".
- Window probe implemented as one bounded foreground script (launch → sleep 6 → poll →
  tasklist → taskkill /T → verify) rather than a backgrounded shell job, so termination
  and verification are guaranteed in a single step and no process can be left behind.
- Killed by image name with `/T` (tree) because the one-file bootloader spawns a same-named
  child; killing only the launcher PID could orphan it.

Questions:
- @qa: at Gate 2, `smoke_check --exe dist/NeonSnake.exe --frames 200 --seed 7` is fully
  deterministic (SPEC §4 seeding) — source line should reproduce `frames=200 score=120
  state=PLAYING`; exe judging is exit-code-only per §8. No deviations expected.

Risks / Follow-ups:
- The exe embeds the corrected (Gate 1b-verified) icon; Explorer may show a cached icon
  for `dist/NeonSnake.exe` if the file was previewed before — cosmetic only.
- First launch on a clean Windows machine may trigger SmartScreen (unsigned exe) — already
  documented in README troubleshooting; nothing to fix.
- Stage C complete: exe exists, > 1 MB, smoke passes, video path proven. Ready for Gate 2.
