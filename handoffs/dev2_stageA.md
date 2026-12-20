# Handoff: dev2 — Stage A

Status: DONE

Deliverables:
- `run_game.py` — PyInstaller entry: `from neon_snake.main import main` + `if __name__ == '__main__': main()`.
- `requirements.txt` — pygame-ce>=2.5.8, pyinstaller>=6.22.3, pytest>=9.2.0.
- `build.py` — resolves repo venv python (sys.executable if inside venv, else `.venv/Scripts/python.exe`); runs `python -m PyInstaller --noconfirm --onefile --windowed --name NeonSnake run_game.py` (+ `--icon assets/icon.ico` when the icon exists); cleans stale `build/` and previous `dist/NeonSnake.exe` before building; prints absolute exe path on success (exit 0), clear stderr error + non-zero exit on failure; `--dry-run` prints the exact command (subprocess.list2cmdline) without executing.
- `scripts/run_tests.py` — forces SDL_VIDEODRIVER/SDL_AUDIODRIVER=dummy, runs `<venv python> -m pytest tests -q` from repo root, propagates pytest exit code; if `tests/` absent prints a clear ERROR to stderr and exits 2.
- `scripts/smoke_check.py` — `--exe PATH` (optional), `--frames N` (default 300), `--seed N` (default 42), plus `--timeout S` (default 120). Source target: exit code 0 AND a `SMOKE OK` stdout line required (SPEC §5 contract). Exe target: judged by EXIT CODE ONLY (windowed = no console). Prints PASS/FAIL per target + OVERALL; exit 0 iff all targets pass.
- `scripts/make_icon.py` — headless pygame icon generator (renders 256px master, smoothscales to 16/32/48, hand-packs 32-bit multi-size ICO; struct-validates the container and round-trips through pygame.image.load). No Pillow used or installed.
- `assets/icon.ico` — 15,086 bytes, 3 images (16/32/48 px, 32-bit), dark navy bg + neon-green snake + magenta food orb; visually verified (outline clean, reads as intended).
- `README.md` — user-facing docs: description, controls table (SPEC §6), run-from-source, build steps, layout, troubleshooting (SmartScreen, slow first build, module errors). No agent/orchestration mentions.

Verification (all commands run from repo root with `./.venv/Scripts/python.exe`; real output):
- `python -m py_compile build.py scripts/run_tests.py scripts/smoke_check.py scripts/make_icon.py run_game.py` → exit 0 ("PY_COMPILE OK (all 5)").
- `python build.py --dry-run` → exit 0, prints:
  `C:\Users\custu\neon-snake\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed --name NeonSnake C:\Users\custu\neon-snake\run_game.py --icon C:\Users\custu\neon-snake\assets\icon.ico` (cwd line included; icon flag present because icon exists).
- `python scripts/make_icon.py` → exit 0: "wrote C:\Users\custu\neon-snake\assets\icon.ico (15086 bytes, sizes: 16, 32, 48)"; "pygame round-trip OK". Independent header parse: `00 00 01 00 03 00` → reserved=0 type=1 (icon) count=3; entries 16x16/32x32/48x48, bpp=32, offsets/sizes in bounds → "header check: PASS".
- run_tests.py absent-tests behavior: verified in a scratch dir without `tests/` (repo already has dev1's tests) → `ERROR: no tests/ directory at ...\tests — the test suite is not in the repo yet. Nothing to run.` exit=2. Against the real repo (dev1 committed f86dfa7): `17 passed in 0.02s`, exit 0.
- smoke_check.py source-only (default 300/42): `PASS source: SMOKE OK seed=42 frames=265 score=190 state=GAME_OVER` / `OVERALL: PASS`, exit 0. With `--exe dist/NeonSnake.exe` (not built yet): `FAIL exe: executable not found` / `OVERALL: FAIL`, exit 1 (correct fail-loud behavior).
- `python -c "import run_game"` (headless env) → `run_game import OK: <function main ...>` — entry point wires correctly to dev1's committed `neon_snake.main`.
- G1-criterion spot check: `python -m neon_snake --smoke-test 500 --seed 42` → `SMOKE OK seed=42 frames=265 score=190 state=GAME_OVER`, exit 0.
- Did NOT run build.py end-to-end (per task: game code uncommitted at assignment time; Stage C build is orchestrator-triggered after Gate 1).

Decisions:
- Added `scripts/make_icon.py` (not in SPEC layout) so the icon is reproducible; SPEC grants dev2 ownership of `scripts/**` and `assets/**`. Icon generated with pygame-ce only — Pillow was NOT installed into the venv (hand-crafted ICO writer instead).
- smoke_check.py source target additionally requires the `SMOKE OK` line (not just exit 0), matching SPEC §5's exact-output contract; exe target is exit-code-only per §8/§9.
- build.py resolves paths from `__file__` (repo root) rather than CWD, so it works even if invoked from elsewhere; PyInstaller itself still runs with cwd=repo root.
- build.py deletes a stale `dist/NeonSnake.exe` before building so a failed build cannot leave an old exe that looks fresh.
- smoke_check.py `--timeout` (default 120s/target) added as a guard against a hung exe blocking CI; not in SPEC but harmless and documented in `--help`.

Questions:
- @qa: `scripts/make_icon.py` is an extra file under my ownership; confirm it doesn't conflict with your Gate 1 layout review (it is referenced in README's project layout).
- @orch: none blocking.

Risks / Follow-ups:
- Stage C: real exe build not yet exercised. PyInstaller 6.22.3 + pygame-ce 2.5.8 on Python 3.14 should work, but the first real build may surface hidden-import issues (unlikely for pygame-ce, which ships PyInstaller hooks). If it fails, I will debug in Stage C.
- README build/run commands will be executed literally by QA at Gate 2 — they match what I verified, except `python build.py` end-to-end (deferred to Stage C by design).
- dev1's `tests/` and `neon_snake/` appeared mid-task (commit f86dfa7); my scripts were verified against them incidentally, which only strengthens the evidence.
