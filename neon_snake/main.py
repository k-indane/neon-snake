"""Game loop, input handling and CLI for Neon Snake.

CLI contract (SPEC.md §5):

* ``python -m neon_snake`` — windowed game (arrows/WASD turn, Space/P/Esc
  pause, arrow keys adjust music volume while paused, R restart, Esc quits
  from MENU / GAME_OVER).
* ``--smoke-test N`` — run N logic ticks headless with a seeded greedy
  autopilot (implemented in :mod:`neon_snake.smoke`); prints exactly one
  ``SMOKE OK`` line on success (exit 0) or ``SMOKE FAIL: <reason>`` on
  stderr (exit 1).
* ``--seed INT`` — RNG seed (default: random). ``--fps INT`` — render FPS
  (default 60).

Design notes:

* pygame is imported **lazily** inside :func:`run_windowed`, never at
  module import time, so ``--smoke-test`` can force the dummy SDL
  drivers before any pygame import happens (SPEC §5/§10).
* :func:`main` returns ``0`` on success and raises ``SystemExit(code)``
  on failure, so a bare ``main()`` call (e.g. ``run_game.py``) still
  propagates a non-zero exit code inside the ``--windowed`` exe.
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Sequence

from .core import Direction, Game, GameState
from .smoke import run_smoke


def build_parser() -> argparse.ArgumentParser:
    """Build the Neon Snake command-line parser."""
    parser = argparse.ArgumentParser(
        prog="neon_snake",
        description="Neon Snake — a neon-styled snake game.",
    )
    parser.add_argument(
        "--smoke-test",
        type=int,
        metavar="N",
        default=None,
        help="run N logic ticks headless (seeded autopilot) and verify invariants",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="RNG seed for food placement (default: random)",
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=60,
        help="render frames per second for the windowed game (default: 60)",
    )
    return parser


# ---------------------------------------------------------------------------
# Windowed game
# ---------------------------------------------------------------------------


def _key_direction(key: int, pygame) -> Direction | None:
    """Map a pygame key constant to a :class:`Direction`, else ``None``."""
    mapping = {
        pygame.K_UP: Direction.UP,
        pygame.K_w: Direction.UP,
        pygame.K_DOWN: Direction.DOWN,
        pygame.K_s: Direction.DOWN,
        pygame.K_LEFT: Direction.LEFT,
        pygame.K_a: Direction.LEFT,
        pygame.K_RIGHT: Direction.RIGHT,
        pygame.K_d: Direction.RIGHT,
    }
    return mapping.get(key)


def run_windowed(seed: int | None, fps: int) -> int:
    """Run the interactive windowed game; return 0 when the player quits."""
    import pygame  # lazy: keeps --smoke-test free of any pygame import
    from .music import VOLUME_STEP, MusicPlayer, find_track
    from .renderer import Renderer
    from .sfx import SfxPlayer
    from .theme import window_size

    game = Game(seed=seed)
    pygame.init()
    screen = pygame.display.set_mode(window_size())
    pygame.display.set_caption("Neon Snake")
    renderer = Renderer(screen, game)
    music = MusicPlayer(find_track())
    music.start()  # best-effort: the game runs silently without a track
    sfx = SfxPlayer()
    sfx.start()  # best-effort: synthesized effects, silent without a device
    clock = pygame.time.Clock()
    fps = max(1, fps)
    running = True
    accumulator = 0.0
    elapsed = 0.0
    while running:
        dt = clock.tick(fps) / 1000.0
        elapsed += dt
        music.update(elapsed)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                direction = _key_direction(event.key, pygame)
                if game.state is GameState.PAUSED:
                    # The pause screen is the settings screen: up/right
                    # raise the music volume, down/left lower it.
                    if direction in (Direction.UP, Direction.RIGHT):
                        music.adjust(VOLUME_STEP)
                    elif direction in (Direction.DOWN, Direction.LEFT):
                        music.adjust(-VOLUME_STEP)
                    elif event.key in (pygame.K_SPACE, pygame.K_p, pygame.K_ESCAPE):
                        game.state = GameState.PLAYING
                elif direction is not None:
                    if game.state is GameState.MENU:
                        game.start()
                        game.turn(direction)
                        sfx.play_start()  # new run from the menu
                    elif game.state is GameState.PLAYING:
                        game.turn(direction)
                elif event.key in (pygame.K_SPACE, pygame.K_p):
                    if game.state is GameState.PLAYING:
                        game.state = GameState.PAUSED
                elif event.key == pygame.K_r and game.state is GameState.GAME_OVER:
                    game.reset()
                    sfx.play_start()  # new run after game over
                elif event.key == pygame.K_ESCAPE:
                    if game.state is GameState.PLAYING:
                        game.state = GameState.PAUSED
                    else:  # MENU or GAME_OVER: nothing to pause, so quit
                        running = False
        if game.state is GameState.PLAYING:
            accumulator += dt
            interval = 1.0 / game.ticks_per_second
            while accumulator >= interval and game.state is GameState.PLAYING:
                score_before = game.score
                game.step()
                accumulator -= interval
                if game.state is GameState.GAME_OVER:
                    sfx.play_death()  # wall or self collision ended the round
                elif game.score > score_before:
                    sfx.play_eat()  # food picked up this tick
        else:
            accumulator = 0.0
        renderer.draw(
            game,
            dt,
            elapsed,
            music_volume=music.volume if music.available else None,
        )
        pygame.display.flip()  # present the frame; without this the window stays black
    pygame.quit()
    return 0


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and run the smoke test or the windowed game.

    Returns ``0`` on success; raises ``SystemExit(code)`` on failure so
    both ``sys.exit(main())`` and a bare ``main()`` propagate the exit
    code correctly.
    """
    args = build_parser().parse_args(argv)
    if args.smoke_test is not None:
        # SPEC §5: dummy SDL drivers must be set before importing pygame.
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"
        code = run_smoke(args.smoke_test, args.seed)
    else:
        try:
            code = run_windowed(args.seed, args.fps)
        except KeyboardInterrupt:
            code = 0
    if code != 0:
        raise SystemExit(code)
    return code