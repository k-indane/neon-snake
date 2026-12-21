# Neon Snake — SPEC (frozen contract v1)

Authoritative technical contract for all agents. Change process: route
through a pstack playbook (see `AGENTS.md`), verify against the gates
below, then commit.

## 1. Product

A single-window Windows desktop Snake game, dark neon aesthetic, polished visuals,
distributed as ONE double-clickable executable (`dist/NeonSnake.exe`). Logic is
tick-based; rendering targets 60 FPS.

## 2. Repo layout & ownership

```
neon-snake/                  repo root (git branch main)
├── AGENTS.md                agent entry point: workflow, invariants, pstack routing
├── SPEC.md                  this file
├── .gitignore
├── run_game.py              top-level entry: from neon_snake.main import main; main()
├── build.py                 PyInstaller one-file build → dist/NeonSnake.exe
├── requirements.txt         deps: pygame-ce>=2.5.8, pyinstaller>=6.22, pytest>=9
├── README.md                user-facing docs
├── assets/icon.ico          app icon (generated; OPTIONAL but preferred)
├── assets/music/            user-supplied tracks (gitignored; OPTIONAL)
├── neon_snake/              game package
│   ├── __init__.py
│   ├── __main__.py          # enables: python -m neon_snake
│   ├── core.py              # PURE logic — must NOT import pygame
│   ├── smoke.py             # headless smoke-test engine — must NOT import pygame
│   ├── theme.py             # palette + Layout geometry (pure, no pygame)
│   ├── particles.py         # eat-burst particle system
│   ├── music.py             # background music: discovery, fade loop, volume
│   ├── sfx.py               # synthesized sound effects (eat / death / start)
│   ├── scene.py             # cyberpunk scene: static layers + draw passes
│   ├── renderer.py          # all pygame drawing lives here
│   └── main.py              # loop, input, states, CLI arg parsing
├── tests/                   pytest suite (headless): test_core.py,
│   │                        # test_theme.py, test_scene.py, test_music.py,
│   │                        # test_sfx.py, test_renderer.py,
│   │                        # test_windowed_presentation.py
└── scripts/
    ├── venv_util.py         # shared repo-venv resolution (build.py + scripts)
    ├── run_tests.py         # headless pytest runner (propagates exit code)
    ├── smoke_check.py       # headless smoke runner for source and/or built exe
    └── make_icon.py         # regenerates assets/icon.ico
```

## 3. Game rules

- Grid: default **24 × 18 cells**. Window is a fixed **1920 × 1080** (1080p); the renderer picks the largest square pixel cell that fits under the HUD bar and centres the board.
- Snake starts length 3, centered, moving RIGHT.
- Exactly one food item at a time; never spawns on a snake cell.
- Eating: snake grows by 1, score += 10, tick speed × 1.04 (start 8 ticks/s, cap 20 ticks/s).
- Walls kill (no wrap-around): collision → `GAME_OVER`. Self-collision → `GAME_OVER`.
- Best score is kept in memory across rounds within a session (no file persistence).

## 4. `core.py` contract (pure Python, NO pygame import)

```python
class Direction(Enum): UP DOWN LEFT RIGHT    # deltas: UP=(0,-1), DOWN=(0,1), LEFT=(-1,0), RIGHT=(1,0)
class GameState(Enum): MENU PLAYING PAUSED GAME_OVER

class Game:
    def __init__(self, width: int = 24, height: int = 18, seed: int | None = None): ...
    # attributes:
    #   snake: list[tuple[int, int]]   # head first
    #   direction: Direction           # direction the snake last moved
    #   pending_turn: Direction | None # buffered turn, applied+validated at next step()
    #   food: tuple[int, int]
    #   score: int, best: int
    #   state: GameState
    #   ticks_per_second: float
    #   tick_count: int
    def turn(self, d: Direction) -> None: ...   # buffer a turn; ignored unless state is PLAYING
    def step(self) -> None: ...                 # one logic tick; only advances when PLAYING
    def reset(self) -> None: ...                # new round, keep best, state → PLAYING
    def start(self) -> None: ...                # MENU → PLAYING (first direction keypress)
```

Semantics:
- `turn()` buffers; `step()` applies `pending_turn` only if it is not the 180° reverse of
  the current direction, then clears it. This prevents the classic double-tap reversal bug.
- Determinism: same `seed` ⇒ identical food sequence (use `random.Random(seed)`).
  `seed=None` ⇒ non-deterministic.
- Death (wall/self) sets `state = GAME_OVER` and updates `best`.

## 5. CLI contract (`main.py`, engine in `smoke.py`) — verify these exactly

- `python -m neon_snake` → windowed game (run from repo root).
- `--smoke-test N`: run N logic ticks headless. **Set `SDL_VIDEODRIVER=dummy` and
  `SDL_AUDIODRIVER=dummy` before importing pygame when this flag is present.**
  - Drive the snake with a simple seeded greedy autopilot (prefer the safe direction
    that reduces distance to food; any safe direction otherwise). Reaching GAME_OVER
    before N ticks is acceptable (report frames survived) — the smoke test verifies the
    engine runs without crashing and invariants hold (snake in bounds until death,
    food never on snake).
  - On success print exactly one line starting with `SMOKE OK` including seed, frames,
    score, final state; exit code 0.
  - On failure: print `SMOKE FAIL: <reason>` to stderr; exit code 1.
- `--seed INT` (default random), `--fps INT` (render FPS, default 60).

## 6. Controls

| Input | Action |
|---|---|
| Arrow keys / WASD | Turn (starts game from MENU) |
| Space or P | Pause / resume |
| Esc | Pause while PLAYING; quit from MENU / GAME_OVER |
| ↑ / ↓ or ← / → while PAUSED | Music volume ±5 % (instant) |
| R | Restart round from GAME_OVER |
| Window close | Quit |

## 7. Visual direction (`theme.py` / `scene.py` / `particles.py` / `renderer.py`)

- Constants and pixel geometry live in `theme.py` (palette, `Layout`, one
  `px()` scaling rule); the Cyberpunk Street scene lives in `scene.py`
  (pre-rendered static layers + per-frame draw passes); the eat-burst
  system lives in `particles.py`.

- Scene — a night-city street, baked once at init into named layers and
  composited per frame in this order:
  1. static scene: city flanks (corrugated roofs, HVAC, cantilevered
     blade signs with mount brackets, noodle stall with cafe tables,
     vehicles, vending, crates, cones, dumpster) + wet-asphalt arena
     (grid seams, cracks, manholes, grates, puddles, hazard-stripe
     border, concrete curbs);
  2. dynamic glow: puddle neon shimmer, sign shimmer/flicker, beacon
     blinks;
  3. entities: glow pooling, headlight cones, canister, snake, eat
     particles;
  4. atmosphere: steam wisps, foreground corner cables, rain;
  5. gantry HUD: steel blit, CCTV LED blinks, neon SCORE/BEST text,
     then state overlays.
  Scene decoration randomness is sealed under a private
  `random.Random(seed)`; the global `random` module is untouched by the
  scene.

- Palette anchors (`theme.py`): asphalt `#12171B`/`#1D2429`, night
  shadow `#0D1B21`, steel `#2B3036`, neon green `#39FF6A`, electric
  cyan `#00E5FF`, hot pink `#FF2E88`, amber `#FF9E2C`, hazard yellow
  `#D9A726`, beacon red `#FF2A2A`, HUD white `#F4F8FF`.

- HUD: SCORE/BEST render as neon-tube text — three bloom levels cached
  per (text, color), picked per frame by a closed-form flicker phase;
  the glow composites additively so no dark box shows on the steel.
  Monospace font (`consolas` via SysFont).

- Snake: articulated industrial conduit — weathered riveted collars
  around glowing plasma tubes with ribbed cages, ribbed bellows sleeves
  with a plasma spine at the links, armored head with red side markers
  and dual headlights casting additive cones, tapered tail cap;
  diffused glow pools on the pavement beneath the segments.

- Food: hot-pink energy canister with metallic end caps, pulse and a
  specular pool on the asphalt.

- Atmosphere (pure functions of elapsed time): diagonal rain, steam
  wisps at the bottom corners, antenna/CCTV beacon blinks, sign
  shimmer/flicker, puddle neon smears.

- Overlays: MENU — neon-tube "NEON SNAKE" title + "Press an arrow key
  to start" + controls; GAME_OVER — neon "GAME OVER", score, best,
  "Press R to restart · Esc to quit"; PAUSED — dim screen + neon
  "PAUSED" + music-volume panel (§8). Titles composite in two
  additive bloom passes so pink/white read as tubes on the veiled field.

- Juice: particle burst on eat (10–16 canister-pink sparks, ~0.4 s,
  fading, white-hot cores); keep 60 FPS.

## 8. Audio — music & sound effects (`music.py`, `sfx.py`, `assets/music/`)

- Tracks are **user-supplied**: drop any `.mp3` / `.ogg` / `.wav` into
  `assets/music/` (gitignored — copyrighted audio is never committed; the
  first file in sorted order wins). `build.py` bundles the folder into the
  exe with `--add-data` when non-empty; frozen builds resolve it via
  `sys._MEIPASS`.
- Loop: fade in on start → play → fade out over the last ~2 s → ~1.5 s of
  silence → replay from the top with fade in → forever.
- Volume: 0–100 %, default 70 %; the PAUSED screen shows the bar and
  ↑ / ↓ (or ← / →) adjust ±5 % with instant audio feedback.
- **Sound effects** (`sfx.py`) are **synthesized in code** — no audio
  assets, nothing to download: sine-sweep "bubbly" blips rendered to
  in-memory 16-bit mono WAV at 22 050 Hz. Eat: rising blip, four pitch
  variants picked at random so rapid pickups don't sound machine-gunned.
  Death: descending warble over a low thud (deflating balloon). Start:
  rising four-note arpeggio (C5-E5-G5-C6), played on MENU start and on
  R-restart. Cues fire from the game loop: score increase → eat,
  PLAYING→GAME_OVER transition → death, run start → start.
- **Best-effort**: no track, no audio device or any mixer error must never
  crash or stall the game — it runs silent (`MusicPlayer.available` /
  `SfxPlayer.available` False).

## 9. Build contract

- `build.py`: run from repo root with the repo venv; invoke PyInstaller with
  `--noconfirm --onefile --windowed --name NeonSnake --icon assets/icon.ico run_game.py`
  (icon flag only if the icon exists; plus `--add-data assets/music;assets/music`
  when that folder is non-empty). On success print the absolute path of
  `dist/NeonSnake.exe`; exit non-zero on failure.
- `scripts/run_tests.py`: sets headless env vars, runs `python -m pytest tests -q`,
  propagates the exit code.
- `scripts/smoke_check.py`: `--exe PATH` (optional), `--frames N` (default 300),
  `--seed N` (default 42). Runs the source smoke test; if `--exe` given, also runs
  `<exe> --smoke-test N --seed S`. Prints `PASS`/`FAIL` per target; exit code reflects
  overall result. NOTE: a `--windowed` exe prints nothing (no console) — success = exit
  code 0 (see §Pitfalls).

## 10. Pitfalls (verified on this machine — do not rediscover)

- `--windowed` PyInstaller exes have NO console: `sys.stdout` may be `None`. Guard every
  print (helper `safe_print`) so smoke mode can't crash on print; rely on exit codes.
- Headless verification always needs `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy`.
- git-bash translates `/c/...` for its own builtins but NOT for native Windows program
  arguments — pass `C:/Users/custu/neon-snake/...` style paths to python.exe/git.exe.
- pygame-ce provides the `pygame` module (import pygame, not pygame_ce).
- First PyInstaller build takes 1–3 minutes; run it foreground with a generous timeout.

## 11. Acceptance criteria (what the verify step checks against)

**Gate 1 — source (G1):**
1. `scripts/run_tests.py` exits 0; suite has ≥12 meaningful assertions covering: initial
   state, movement updates head position, 180° reversal rejected, wall death,
   self-collision death, eat → growth + score +10, food never spawns on snake,
   determinism (same seed twice), reset keeps best, PAUSED blocks stepping.
2. `core.py` contains no pygame import (grep-verified).
3. `python -m neon_snake --smoke-test 500 --seed 42` exits 0 and prints a `SMOKE OK` line.
4. Public API documented (docstrings), no dead code/unused imports, code readable.
5. Git hygiene: prefixed commits; `.venv/`, `dist/`, `build/` not committed;
   `assets/music/` never committed.
6. Music and SFX are best-effort: missing track / audio device → silent
   game, no crash (covered by `tests/test_music.py`, `tests/test_sfx.py`).

**Gate 2 — exe (G2):**
7. `dist/NeonSnake.exe` exists and is > 1 MB.
8. `scripts/smoke_check.py --exe dist/NeonSnake.exe --frames 200 --seed 7` exits 0.
9. README instructions verified by actually running the commands (run-from-source and
   build steps).
10. Verification evidence in the commit message (test counts, smoke output, exe checks). Build-phase handoffs were retired 2026-12-20; sign-offs live in commit messages / git history.

**Non-goals:** no committed audio assets (SFX are synthesized, §8; music is
user-supplied), no file-persisted high scores, no network, no mobile targets,
no installer (bare exe only).
