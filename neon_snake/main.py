"""Game loop, input handling and CLI for Neon Snake.

CLI contract (SPEC.md §5):

* ``python -m neon_snake`` — windowed game (arrows/WASD turn, Space/P
  pause, R restart, Esc quit).
* ``--smoke-test N`` — run N logic ticks headless with a seeded greedy
  autopilot; prints exactly one ``SMOKE OK`` line on success (exit 0) or
  ``SMOKE FAIL: <reason>`` on stderr (exit 1).
* ``--seed INT`` — RNG seed (default: random). ``--fps INT`` — render FPS
  (default 60).

Design notes:

* pygame is imported **lazily** inside :func:`run_windowed`, never at
  module import time, so ``--smoke-test`` can force the dummy SDL
  drivers before any pygame import happens (SPEC §5/§9).
* :func:`main` returns ``0`` on success and raises ``SystemExit(code)``
  on failure, so a bare ``main()`` call (e.g. ``run_game.py``) still
  propagates a non-zero exit code inside the ``--windowed`` exe.
* Every print goes through :func:`safe_print` because ``sys.stdout`` /
  ``sys.stderr`` may be ``None`` in a PyInstaller ``--windowed`` exe.
"""

from __future__ import annotations

import argparse
import os
import random
import sys
from collections.abc import Sequence
from typing import TextIO

from .core import Direction, Game, GameState


def safe_print(
    *objects: object,
    sep: str = " ",
    end: str = "\n",
    file: TextIO | None = None,
) -> None:
    """``print`` that never crashes.

    Falls back to stderr when ``file``/stdout is ``None`` (possible in a
    ``--windowed`` exe) and silently no-ops when no stream exists.
    """
    stream = file if file is not None else sys.stdout
    if stream is None:
        stream = sys.stderr
    if stream is None:
        return
    try:
        print(*objects, sep=sep, end=end, file=stream)
    except (OSError, ValueError):
        pass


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
# Smoke test (headless engine verification)
# ---------------------------------------------------------------------------


class SmokeError(Exception):
    """Raised when a smoke-test invariant is violated."""


def _is_opposite(a: Direction, b: Direction) -> bool:
    """Return ``True`` when ``a`` reverses ``b`` (180° turn)."""
    ax, ay = a.value
    bx, by = b.value
    return ax == -bx and ay == -by


def _autopilot_direction(game: Game, rng: random.Random) -> Direction | None:
    """Pick a safe direction greedily towards the food.

    Candidates exclude the 180° reversal and any move that would leave
    the grid or land on a snake cell. Among safe candidates the one with
    the smallest Manhattan distance to the food wins; ties are broken
    with ``rng`` so the autopilot is reproducible for a given seed.
    Returns ``None`` when no safe direction exists.
    """
    head_x, head_y = game.snake[0]
    food_x, food_y = game.food
    occupied = set(game.snake)
    best_dist: int | None = None
    ties: list[Direction] = []
    for d in Direction:
        if _is_opposite(d, game.direction):
            continue
        dx, dy = d.value
        nx, ny = head_x + dx, head_y + dy
        if not (0 <= nx < game.width and 0 <= ny < game.height):
            continue
        if (nx, ny) in occupied:
            continue
        dist = abs(nx - food_x) + abs(ny - food_y)
        if best_dist is None or dist < best_dist:
            best_dist = dist
            ties = [d]
        elif dist == best_dist:
            ties.append(d)
    if not ties:
        return None
    return rng.choice(ties)


def _check_invariants(game: Game) -> None:
    """Raise :class:`SmokeError` if any engine invariant is broken."""
    if not game.snake:
        raise SmokeError("snake is empty")
    for x, y in game.snake:
        if not (0 <= x < game.width and 0 <= y < game.height):
            raise SmokeError(f"snake cell ({x}, {y}) out of bounds")
    if len(set(game.snake)) != len(game.snake):
        raise SmokeError("snake contains duplicate cells")
    fx, fy = game.food
    if not (0 <= fx < game.width and 0 <= fy < game.height):
        raise SmokeError(f"food ({fx}, {fy}) out of bounds")
    if game.food in game.snake:
        raise SmokeError("food spawned on the snake")
    expected = Game.INITIAL_LENGTH + game.score // Game.SCORE_PER_FOOD
    if len(game.snake) != expected:
        raise SmokeError(
            f"snake length {len(game.snake)} != expected {expected} for score {game.score}"
        )
    if not (0.0 < game.ticks_per_second <= Game.MAX_TICKS_PER_SECOND + 1e-9):
        raise SmokeError(f"ticks_per_second out of range: {game.ticks_per_second}")


def run_smoke(frames: int, seed: int | None) -> int:
    """Run ``frames`` logic ticks headless; return the process exit code.

    Reaching GAME_OVER early is acceptable (the frames survived are
    reported). Prints exactly one ``SMOKE OK`` line on success or one
    ``SMOKE FAIL: <reason>`` line on stderr.
    """
    if frames < 0:
        safe_print(f"SMOKE FAIL: frames must be >= 0 (got {frames})", file=sys.stderr)
        return 1
    game = Game(seed=seed)
    game.start()
    rng = random.Random(seed)
    try:
        while game.tick_count < frames and game.state is GameState.PLAYING:
            direction = _autopilot_direction(game, rng)
            if direction is not None:
                game.turn(direction)
            game.step()
            _check_invariants(game)
    except SmokeError as exc:
        safe_print(f"SMOKE FAIL: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 — any crash is a smoke failure
        safe_print(f"SMOKE FAIL: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    seed_label = "random" if seed is None else str(seed)
    safe_print(
        f"SMOKE OK seed={seed_label} frames={game.tick_count} "
        f"score={game.score} state={game.state.name}"
    )
    return 0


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
    from .renderer import Renderer, window_size

    game = Game(seed=seed)
    pygame.init()
    screen = pygame.display.set_mode(window_size(game.width, game.height))
    pygame.display.set_caption("Neon Snake")
    renderer = Renderer(screen, game)
    clock = pygame.time.Clock()
    fps = max(1, fps)
    running = True
    accumulator = 0.0
    elapsed = 0.0
    while running:
        dt = clock.tick(fps) / 1000.0
        elapsed += dt
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                direction = _key_direction(event.key, pygame)
                if direction is not None:
                    if game.state is GameState.MENU:
                        game.start()
                        game.turn(direction)
                    elif game.state is GameState.PLAYING:
                        game.turn(direction)
                elif event.key in (pygame.K_SPACE, pygame.K_p):
                    if game.state is GameState.PLAYING:
                        game.state = GameState.PAUSED
                    elif game.state is GameState.PAUSED:
                        game.state = GameState.PLAYING
                elif event.key == pygame.K_r and game.state is GameState.GAME_OVER:
                    game.reset()
                elif event.key == pygame.K_ESCAPE:
                    running = False
        if game.state is GameState.PLAYING:
            accumulator += dt
            interval = 1.0 / game.ticks_per_second
            while accumulator >= interval and game.state is GameState.PLAYING:
                game.step()
                accumulator -= interval
        else:
            accumulator = 0.0
        renderer.draw(game, dt, elapsed)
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