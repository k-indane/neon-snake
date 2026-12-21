"""Headless smoke test for Neon Snake (SPEC.md §5).

Drives the pure-logic engine for N ticks with a seeded greedy autopilot
and verifies engine invariants after every tick. This module is pure
Python + stdlib (NO pygame): it must stay importable before — and
independent of — any display initialisation.

Output contract (frozen by SPEC §5):

* success: exactly one ``SMOKE OK`` line on stdout, exit code 0.
* failure: one ``SMOKE FAIL: <reason>`` line on stderr, exit code 1.

Reaching GAME_OVER before N ticks is acceptable; the frames survived are
reported. Every print goes through :func:`safe_print` because
``sys.stdout`` / ``sys.stderr`` may be ``None`` in a PyInstaller
``--windowed`` exe.
"""

from __future__ import annotations

import random
import sys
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


class SmokeError(Exception):
    """Raised when a smoke-test invariant is violated."""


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
        if d.is_opposite(game.direction):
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
        safe_print(f"SMOKE FAIL: {type(exc).__name}: {exc}", file=sys.stderr)
        return 1
    seed_label = "random" if seed is None else str(seed)
    safe_print(
        f"SMOKE OK seed={seed_label} frames={game.tick_count} "
        f"score={game.score} state={game.state.name}"
    )
    return 0