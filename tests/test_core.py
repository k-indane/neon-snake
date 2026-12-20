"""Headless pytest suite for the pure game logic (SPEC.md §10, G1-1).

Covers: initial state, movement, 180° reversal rejection, wall death,
self-collision death, eat growth/score, food placement, seed
determinism, reset keeping best, and PAUSED blocking stepping.
No pygame is imported anywhere in this suite.
"""

from __future__ import annotations

import pytest

from neon_snake.core import Direction, Game, GameState


def _playing_game(seed: int | None = 1, width: int = 24, height: int = 18) -> Game:
    """Return a fresh game that has already been started (PLAYING)."""
    game = Game(width=width, height=height, seed=seed)
    game.start()
    return game


# -- initial state ----------------------------------------------------------


def test_initial_state() -> None:
    """A new game is in MENU with the documented starting layout."""
    game = Game(seed=42)
    assert game.state is GameState.MENU
    assert len(game.snake) == 3
    assert game.snake[0] == (12, 9)  # centered head on the 24x18 grid
    assert game.snake == [(12, 9), (11, 9), (10, 9)]  # body trails left
    assert game.direction is Direction.RIGHT
    assert game.pending_turn is None
    assert game.score == 0
    assert game.best == 0
    assert game.ticks_per_second == pytest.approx(8.0)
    assert game.tick_count == 0
    assert 0 <= game.food[0] < 24 and 0 <= game.food[1] < 18
    assert game.food not in game.snake


def test_start_transitions_to_playing() -> None:
    """start() moves MENU -> PLAYING; step() is a no-op outside PLAYING."""
    game = Game(seed=7)
    game.step()  # must not advance while in MENU
    assert game.tick_count == 0
    assert game.snake[0] == (12, 9)
    game.start()
    assert game.state is GameState.PLAYING


# -- movement ----------------------------------------------------------------


def test_movement_updates_head_position() -> None:
    """One step moves the head one cell; the body shifts and drops the tail."""
    game = _playing_game(seed=3)
    old_snake = list(game.snake)
    game.step()
    assert game.snake[0] == (old_snake[0][0] + 1, old_snake[0][1])  # moved RIGHT
    assert game.snake[1:] == old_snake[:-1]  # body shifted, tail dropped
    assert len(game.snake) == 3
    assert game.tick_count == 1


def test_turn_applies_buffered_direction_on_next_step() -> None:
    """A buffered perpendicular turn is applied by the next step()."""
    game = _playing_game(seed=3)
    game.turn(Direction.UP)
    assert game.pending_turn is Direction.UP  # buffered, not yet applied
    game.step()
    assert game.direction is Direction.UP
    assert game.snake[0] == (12, 8)  # one cell up
    assert game.pending_turn is None  # cleared after applying


def test_reversal_is_rejected_at_step_time() -> None:
    """180° reversals are buffered but ignored when the step is taken."""
    game = _playing_game(seed=3)
    game.turn(Direction.LEFT)  # reverse of RIGHT
    game.step()
    assert game.direction is Direction.RIGHT  # reversal rejected
    assert game.snake[0] == (13, 9)  # kept moving right
    assert game.pending_turn is None  # buffer cleared either way
    # The double-tap bug: RIGHT -> UP -> LEFT within one tick must not flip.
    # The buffer is single-slot, so LEFT overwrites UP; at step time LEFT is
    # still the 180° reverse of the *current* direction (RIGHT) and is
    # rejected — the snake never turns backwards into itself.
    game.turn(Direction.UP)
    game.turn(Direction.LEFT)
    game.step()
    assert game.direction is Direction.RIGHT  # no reversal happened
    assert game.snake[0] == (14, 9)
    assert game.pending_turn is None


def test_turn_ignored_when_not_playing() -> None:
    """turn() is ignored unless the game is PLAYING."""
    game = Game(seed=3)  # MENU
    game.turn(Direction.UP)
    assert game.pending_turn is None
    game.state = GameState.PAUSED
    game.turn(Direction.UP)
    assert game.pending_turn is None


# -- deaths --------------------------------------------------------------------


def test_wall_collision_ends_round() -> None:
    """Running into a wall sets GAME_OVER and updates best."""
    game = _playing_game(seed=3, width=6, height=6)
    game.food = (0, 0)  # keep random food off the death path
    game.score = 30
    # Head starts at (3, 3) moving RIGHT; the wall (x=6) is hit on step 3.
    for _ in range(2):
        game.step()
    assert game.state is GameState.PLAYING
    game.step()  # head would leave the grid at x=6
    assert game.state is GameState.GAME_OVER
    assert game.best == 30  # best refreshed on death
    # Snake stays in bounds even after death.
    assert all(0 <= x < 6 and 0 <= y < 6 for x, y in game.snake)


def test_self_collision_ends_round() -> None:
    """A U-turn into one's own body sets GAME_OVER."""
    game = _playing_game(seed=3, width=10, height=10)
    # Grow to length 6 by placing food directly in front of the head.
    for _ in range(3):
        hx, hy = game.snake[0]
        game.food = (hx + 1, hy)
        game.step()
    assert len(game.snake) == 6
    game.food = (0, 0)  # keep random food off the collision path
    # U-turn: DOWN then LEFT is safe; UP lands the head on body cell (7, 5).
    for d in (Direction.DOWN, Direction.LEFT):
        game.turn(d)
        game.step()
    assert game.state is GameState.PLAYING
    game.turn(Direction.UP)
    game.step()
    assert game.state is GameState.GAME_OVER


# -- eating ---------------------------------------------------------------------


def test_eat_grows_snake_and_adds_score() -> None:
    """Eating food: +1 length, +10 score, speed ×1.04, new food elsewhere."""
    game = _playing_game(seed=3)
    game.snake = [(12, 9), (11, 9), (10, 9)]
    game.direction = Direction.RIGHT
    game.food = (13, 9)  # directly in front of the head
    old_speed = game.ticks_per_second
    game.step()
    assert game.score == 10
    assert len(game.snake) == 4
    assert game.snake[0] == (13, 9)
    assert game.ticks_per_second == pytest.approx(old_speed * 1.04)
    assert game.food not in game.snake
    assert game.food != (13, 9)  # food relocated after being eaten


def test_speed_cap_is_20_ticks_per_second() -> None:
    """Speed increases per food but never exceeds the 20 ticks/s cap."""
    game = _playing_game(seed=3)
    for _ in range(60):  # far more meals than needed to hit the cap
        # Fixed straight path: the head always eats at (6, 5), far from walls.
        game.snake = [(5, 5), (4, 5), (3, 5)]
        game.direction = Direction.RIGHT
        game.food = (6, 5)
        game.step()
        assert game.state is GameState.PLAYING
        assert game.ticks_per_second <= 20.0 + 1e-9  # cap never exceeded
    assert game.score == 600
    assert game.ticks_per_second == pytest.approx(20.0)


def test_food_never_spawns_on_snake() -> None:
    """Food placement avoids every snake cell, including after growth."""
    game = _playing_game(seed=11, width=8, height=8)
    for _ in range(200):
        assert game.food not in game.snake
        # Force-eat to keep the snake growing, then re-check placement.
        head_x, head_y = game.snake[0]
        dx, dy = game.direction.value
        game.food = (head_x + dx, head_y + dy)
        game.step()
        if game.state is not GameState.PLAYING:
            game.reset()
        assert game.food not in game.snake
        assert 0 <= game.food[0] < 8 and 0 <= game.food[1] < 8


# -- determinism ---------------------------------------------------------------


def test_same_seed_gives_same_food_sequence() -> None:
    """Two games with the same seed produce identical food sequences."""
    def food_sequence(seed: int) -> list[tuple[int, int]]:
        game = _playing_game(seed=seed)
        seq = [game.food]
        for _ in range(50):
            head_x, head_y = game.snake[0]
            dx, dy = game.direction.value
            game.food = (head_x + dx, head_y + dy)  # force-eat each tick
            game.step()
            seq.append(game.food)
        return seq

    assert food_sequence(99) == food_sequence(99)
    assert food_sequence(99) != food_sequence(123)


def test_unseeded_games_still_run() -> None:
    """seed=None works and still respects the food-not-on-snake rule."""
    game = _playing_game(seed=None)
    for _ in range(30):
        assert game.food not in game.snake
        game.step()
        if game.state is not GameState.PLAYING:
            break


# -- reset / best / pause --------------------------------------------------------


def test_reset_keeps_best_and_restarts_round() -> None:
    """reset() preserves best, zeroes score, and returns to PLAYING."""
    game = _playing_game(seed=3)
    game.score = 70
    game.best = 70
    game.reset()
    assert game.best == 70  # kept in memory across rounds
    assert game.score == 0
    assert game.state is GameState.PLAYING
    assert len(game.snake) == 3
    assert game.snake[0] == (12, 9)
    assert game.direction is Direction.RIGHT
    assert game.ticks_per_second == pytest.approx(8.0)
    assert game.tick_count == 0
    assert game.food not in game.snake


def test_best_updated_on_death() -> None:
    """Dying with a high score refreshes best; a lower score does not."""
    game = _playing_game(seed=3, width=6, height=6)
    game.food = (0, 0)  # keep random food off the death path
    game.score = 40
    for _ in range(4):  # dies on step 3; the extra step is a no-op
        game.step()
    assert game.state is GameState.GAME_OVER
    assert game.best == 40
    game.reset()
    game.food = (0, 0)
    game.score = 5  # die again with a smaller score
    for _ in range(4):
        game.step()
    assert game.state is GameState.GAME_OVER
    assert game.best == 40  # unchanged


def test_paused_blocks_stepping() -> None:
    """step() does nothing while PAUSED; resume continues the round."""
    game = _playing_game(seed=3)
    game.step()
    snapshot = (list(game.snake), game.tick_count, game.score)
    game.state = GameState.PAUSED
    for _ in range(5):
        game.step()
    assert (list(game.snake), game.tick_count, game.score) == snapshot
    game.state = GameState.PLAYING
    game.step()
    assert game.tick_count == snapshot[1] + 1


def test_direction_deltas_match_spec() -> None:
    """Direction enum values are exactly the deltas from SPEC §4."""
    assert Direction.UP.value == (0, -1)
    assert Direction.DOWN.value == (0, 1)
    assert Direction.LEFT.value == (-1, 0)
    assert Direction.RIGHT.value == (1, 0)