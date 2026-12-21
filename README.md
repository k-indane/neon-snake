# Neon Snake

A fast, polished take on the classic snake game: steer a neon snake down a
rain-slicked cyberpunk street, devour glowing energy canisters to grow, and
chase a high score — all at a smooth 60 FPS in a single desktop window.

## Controls

| Input | Action |
|---|---|
| Arrow keys / WASD | Turn (starts the game from the menu) |
| Space or P | Pause / resume |
| Esc | Pause while playing · quit from the menu / game-over screen |
| ↑ / ↓ (or ← / →) while paused | Music volume, ±5 % per press |
| R | Restart the round after game over |
| Window close | Quit |

Rules: walls and the snake's own body are deadly (no wrap-around). Each food
eaten grows the snake by one segment, adds 10 points, and slightly speeds the
game up. The best score is kept for the session.

## Music & sound effects

The game plays background music from `assets/music/` — drop in any `.mp3`,
`.ogg` or `.wav` file (the folder is gitignored, so bring your own tracks).
Songs fade in on launch, fade out near the end, pause for a couple of
seconds, then start again from the top and loop forever. While paused
(Esc), ↑ / ↓ adjusts the volume with instant feedback; the pause screen
shows the current level. No track in the folder? The game simply runs in
silence.

Sound effects need no files at all — they're synthesized on the fly in
`neon_snake/sfx.py`: a bubbly rising blip when you eat (with a few pitch
variants so rapid pickups don't sound robotic), a deflating-balloon warble
when you die, and a rising bubble arpeggio when a run starts. Like the
music, they're best-effort: no audio device just means silence.

## Run from source

Requires Python 3.11+ and the dependencies in `requirements.txt`.

```bash
# 1. Create a virtual environment (repo root)
python -m venv .venv

# 2. Activate it
#    Windows (cmd/PowerShell):
.venv\Scripts\activate
#    Windows (Git Bash):
source .venv/Scripts/activate
#    Linux / macOS:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Play
python -m neon_snake
```

Optional CLI flags: `--seed INT` for a deterministic food sequence,
`--fps INT` to cap the render frame rate.

## Build the executable

From the repo root, with the virtual environment active (or simply present —
`build.py` finds `.venv` automatically):

```bash
python build.py
```

This produces a single, double-clickable Windows executable at
`dist/NeonSnake.exe`. Prerequisites: the repo virtual environment with
`requirements.txt` installed (PyInstaller is included), and the `assets/`
icon (the build falls back gracefully if the icon is missing). The first
build takes a couple of minutes; PyInstaller analyzes and bundles pygame.

Useful variants:

```bash
python build.py --dry-run        # print the exact PyInstaller command, build nothing
python scripts/smoke_check.py --exe dist/NeonSnake.exe --frames 200 --seed 7
```

## Project layout

```
neon-snake/
├── run_game.py          # PyInstaller entry point (wraps neon_snake.main)
├── build.py             # one-file executable build script
├── requirements.txt     # dependencies
├── neon_snake/          # game package
│   ├── core.py          # pure game logic (no rendering)
│   ├── smoke.py         # headless smoke-test engine (no pygame)
│   ├── theme.py         # palette + pixel-layout geometry (no pygame)
│   ├── particles.py     # eat-burst particle system
│   ├── music.py         # background music: discovery, fade loop, volume
│   ├── sfx.py           # synthesized sound effects (eat / death / start)
│   ├── scene.py         # cyberpunk scene: static layers + draw passes
│   ├── renderer.py      # all pygame drawing
│   └── main.py          # game loop, input, states, CLI
├── tests/               # pytest suite (headless)
├── scripts/
│   ├── venv_util.py     # shared repo-venv resolution helper
│   ├── run_tests.py     # headless test runner
│   ├── smoke_check.py   # headless smoke check for source and/or exe
│   └── make_icon.py     # regenerates assets/icon.ico
├── assets/icon.ico      # application icon
└── assets/music/        # your tracks here (gitignored, optional)
```

## Troubleshooting

- **Windows SmartScreen warns about `NeonSnake.exe`** — the executable is not
  code-signed, so SmartScreen may show "Windows protected your PC". Click
  **More info → Run anyway**. This is expected for unsigned builds.
- **The first build is slow** — PyInstaller bundles the whole pygame runtime
  into one file; expect a couple of minutes. Later builds are faster.
- **`python -m neon_snake` fails with "No module named pygame"** — the
  virtual environment is not active, or dependencies were not installed.
  Re-run `pip install -r requirements.txt` inside `.venv`.
- **Tests or smoke checks open no window (by design)** — headless runs use
  the SDL dummy drivers; use `python scripts/run_tests.py` and
  `python scripts/smoke_check.py` for verification without a display.
- **A built exe seems to do nothing in a terminal** — the windowed build has
  no console; launch it by double-clicking, and judge automated runs by exit
  code (`scripts/smoke_check.py` does exactly that).
- **No music in the game** — drop an audio file (`.mp3` / `.ogg` / `.wav`)
  into `assets/music/` and relaunch. The folder is not part of the repo, so a
  fresh clone starts in silence by design. Sound effects never need files —
  if *those* are missing too, check the system audio output device.
