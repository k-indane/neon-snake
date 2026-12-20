# Handoff: dev1 — HOTFIX H1 (black window: missing display presentation)

Status: DONE

## Root cause recap

`run_windowed()` in `neon_snake/main.py` pumped events and called
`renderer.draw(game, dt, elapsed)` every frame, but never presented the
surface — no `pygame.display.flip()`/`update()` anywhere in the
windowed path. The window stayed black while input silently changed
state. All prior gates missed it because smoke mode is logic-only and
headless frame captures used `pygame.image.save(surface)` (surface
memory, bypasses presentation). Orchestrator diagnosis confirmed; fix
was in my ownership (`neon_snake/`).

## RED evidence (test written and run BEFORE the fix)

New file: `tests/test_windowed_presentation.py` — runs `run_windowed()`
briefly under the dummy video driver (env set at module import, before
any pygame import), monkeypatches `pygame.display.flip` to count calls
and scripts `pygame.event.get` to return a QUIT event after
`FRAMES_BEFORE_QUIT=3` polls (deterministic, ~0.3 s, headless).

Command: `C:/Users/custu/neon-snake/.venv/Scripts/python.exe -m pytest tests/test_windowed_presentation.py -v`

Pre-fix output (abridged):

```
tests/test_windowed_presentation.py::test_windowed_loop_presents_every_drawn_frame FAILED [100%]
>       assert flips["n"] >= 1, (
            "run_windowed never presented a frame (no pygame.display.flip) — "
            "the real window stays black"
        )
E       AssertionError: run_windowed never presented a frame (no pygame.display.flip) — the real window stays black
E       assert 0 >= 1
1 failed in 0.31s
```

(The loop ran and drew frames — `draws >= 3`, `rc == 0`, `polls == 4`
all passed — proving the test fails specifically on missing
presentation, not on a harness error.)

## Fix (one line, `neon_snake/main.py:261`)

```diff
         renderer.draw(game, dt, elapsed)
+        pygame.display.flip()  # present the frame; without this the window stays black
     pygame.quit()
```

Presentation stays in the game loop, NOT in `Renderer.draw` — headless
frame captures depend on the renderer remaining surface-only.
`git diff --stat` before commit: `neon_snake/main.py | 1 +` (nothing
else touched; no scope creep).

## GREEN evidence

`pytest tests/test_windowed_presentation.py -v` → `1 passed in 0.25s`,
exit 0. Assertion `flips == draws == 4` holds: every drawn frame is
presented exactly once.

## Regression evidence (real output, repo root, venv python)

1. `C:/Users/custu/neon-snake/.venv/Scripts/python.exe scripts/run_tests.py`
   → `running: ...python.exe -m pytest tests -q (cwd=C:\Users\custu\neon-snake)` … `18 passed in 0.18s`, runner exit 0 (17 core + 1 new presentation test).
2. `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy ... -m neon_snake --smoke-test 500 --seed 42`
   → `SMOKE OK seed=42 frames=265 score=190 state=GAME_OVER`, exit 0 — byte-identical to previous runs.
3. `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy ... -m neon_snake --smoke-test 100 --seed 7`
   → `SMOKE OK seed=7 frames=100 score=60 state=PLAYING`, exit 0 — byte-identical.

No windows or background processes left open (all runs headless under
dummy drivers; processes exited). `dist/` untouched — exe rebuild is
the orchestrator's trigger.

## Windowed-path sanity check (read-only, per task 4)

- QUIT (window close button) → `running=False`; Esc → same; both exit
  the loop cleanly into `pygame.quit()`. Verified by the new test
  (rc == 0 after scripted QUIT) and by code read.
- R-restart wiring: `K_r` handled only in GAME_OVER (`game.reset()`),
  matching SPEC §6. R during PLAYING/PAUSED/MENU does nothing — by
  design, not a defect.
- Arrow/WASD in MENU: `start()` + buffered `turn()` — correct.
- Nothing else found that would misbehave in a real window.

## Questions

- @orch: none. One FYI for the Gate 2 re-check: per the
  python-windows-exe skill, a one-file `--windowed` build spawns a
  bootloader parent + app child sharing the image name; the
  post-rebuild process check should use `taskkill /F /IM NeonSnake.exe /T`
  so no orphaned window survives. (Not a code issue — dev2/orch territory.)

## Risks / Follow-ups

- The fix is source-level; `dist/NeonSnake.exe` remains black until the
  orchestrator triggers a rebuild from this commit (explicitly out of my
  scope).
- The new test monkeypatches `pygame.display.flip`/`pygame.event.get`;
  if pygame ever changes those call sites, the test fails loudly (not
  silently) — acceptable.
- Tree state at commit: only `neon_snake/main.py` (modified),
  `tests/test_windowed_presentation.py` (new), this handoff. dev2's
  files untouched.