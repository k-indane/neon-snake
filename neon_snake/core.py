"""Pure game logic for Neon Snake.

This module is the authoritative simulation of the game: grid, snake,
food, scoring, tick speed and round lifecycle. It is pure Python with
zero rendering dependencies (Gate 1 greps this file for rendering
imports), so it can be unit-tested headlessly and reused by any
front-end.

Public API (frozen by SPEC.md §4):

* :class:`Direction` — the four movement directions and their deltas.
* :class:`GameState` — ``MENU`` / ``PLAYING`` / ``PAUSED`` / ``GAME_OVER``.
* :class:`Game` — one round of Snake; see its docstring.
"""

from __future__ import annotations

import random
from enum import Enum, auto


class Direction(Enum):
    """Grid movement directions; the enum value is the ``(dx, dy)`` delta."""

    UP = (0, -1)
    DOWN = (0, 1)
    LEFT = (-1, 0)
    RIGHT = (1, 0)

    @property
    def delta(self) -> tuple[int, int]:
        """The ``(dx, dy)`` grid offset this direction applies per tick."""
        return self.value

    def is_opposite(self, other: "Direction") -> bool:
        """Return ``True`` when ``other`` is the exact 180° reversal of this."""
        ax, ay = self.value
        bx, by = other.value
        return ax == -bx and ay == -by


class GameState(Enum):
    """Lifecycle states of a round."""

    MENU = auto()
    PLAYING = auto()
    PAUSED = auto()
    GAME_OVER = auto()


class Game:
    """Tick-based Snake simulation for a ``width``×``height`` grid.

    The snake starts centered with length 3 facing RIGHT. Walls kill (no
    wrap-around) and so does running into the snake's body. Eating food
    grows the snake by one cell, adds :attr:`SCORE_PER_FOOD` points and
    multiplies the tick rate by :attr:`SPEEDUP_PER_FOOD`, capped at
    :attr:`MAX_TICKS_PER_SECOND`. ``best`` survives :meth:`reset` and is
    refreshed when a round ends.

    Determinism: constructing with the same ``seed`` and calling the same
    methods in the same order always produces the same food sequence;
    ``seed=None`` (the default) uses an unseeded RNG.

    Attributes:
        snake: Cell coordinates ``(x, y)``, head first.
        direction: Direction the snake last moved.
        pending_turn: Buffered turn, applied and validated by the next
            :meth:`step` (``None`` when nothing is buffered).
        food: Coordinate of the single food item.
        score: Points in the current round.
        best: Best score of the session; kept across :meth:`reset`.
        state: Current :class:`GameState`.
        ticks_per_second: Current logic tick rate.
        tick_count: Logic ticks executed this round (including the fatal
            tick that ended it).
    """

    INITIAL_LENGTH: int = 3
    BASE_TICKS_PER_SECOND: float = 8.0
    SPEEDUP_PER_FOOD: float = 1.04
    MAX_TICKS_PER_SECOND: float = 20.0
    SCORE_PER_FOOD: int = 10

    def __init__(
        self, width: int = 24, height: int = 18, seed: int | None = None
    ) -> None:
        """Create a game in :attr:`GameState.MENU` with a fresh board."""
        self.width = width
        self.height = height
        self.seed = seed
        self._rng = random.Random(seed)
        self.state = GameState.MENU
        self.best = 0
        self._setup_round()

    # -- round setup -----------------------------------------------------

    def _setup_round(self) -> None:
        """(Re-)initialise everything that belongs to a single round."""
        cx, cy = self.width // 2, self.height // 2
        self.snake: list[tuple[int, int]] = [
            (cx, cy),
            (cx - 1, cy),
            (cx - 2, cy),
        ]
        self.direction = Direction.RIGHT
        self.pending_turn: Direction | None = None
        self.score = 0
        self.ticks_per_second = self.BASE_TICKS_PER_SECOND
        self.tick_count = 0
        self._place_food()

    def _pick_free_cell(self) -> tuple[int, int]:
        """Pick a uniformly random cell that is not occupied by the snake."""
        occupied = set(self.snake)
        free = [
            (x, y)
            for x in range(self.width)
            for y in range(self.height)
            if (x, y) not in occupied
        ]
        if not free:  # practically unreachable: the grid would be full
            return self.snake[0]
        return self._rng.choice(free)

    def _place_food(self) -> None:
        """Put the food on a fresh random free cell."""
        self.food: tuple[int, int] = self._pick_free_cell()

    # -- state transitions --------------------------------------------------

    def start(self) -> None:
        """Enter :attr:`GameState.PLAYING` from :attr:`GameState.MENU`."""
        if self.state is GameState.MENU:
            self.state = GameState.PLAYING

    def turn(self, d: Direction) -> None:
        """Buffer a turn request.

        Ignored unless the game is PLAYING. The buffered turn is applied
        by the next :meth:`step`, which also rejects it if it is a 180°
        reversal of the current direction.
        """
        if self.state is GameState.PLAYING:
            self.pending_turn = d

    def step(self) -> None:
        """Advance the simulation by exactly one logic tick.

        Does nothing unless the game is PLAYING. Applies the buffered
        turn (if any) after rejecting 180° reversals, moves the head,
        resolves wall / self collision, and handles eating: grow by one,
        add score, speed up (capped) and respawn the food.
        """
        if self.state is not GameState.PLAYING:
            return
        self.tick_count += 1
        if self.pending_turn is not None:
            if not self.pending_turn.is_opposite(self.direction):
                self.direction = self.pending_turn
            self.pending_turn = None
        head_x, head_y = self.snake[0]
        dx, dy = self.direction.delta
        new_head = (head_x + dx, head_y + dy)
        if not (0 <= new_head[0] < self.width and 0 <= new_head[1] < self.height):
            self._end_round()  # wall collision; the snake stays in bounds
            return
        if new_head in self.snake:
            self._end_round()  # self collision
            return
        self.snake.insert(0, new_head)
        if new_head == self.food:
            self.score += self.SCORE_PER_FOOD
            self.ticks_per_second = min(
                self.MAX_TICKS_PER_SECOND,
                self.ticks_per_second * self.SPEEDUP_PER_FOOD,
            )
            self._place_food()
        else:
            self.snake.pop()

    def _end_round(self) -> None:
        """Flag death (wall or self collision) and record the best score."""
        self.state = GameState.GAME_OVER
        self.best = max(self.best, self.score)

    def reset(self) -> None:
        """Start a brand-new round; ``best`` is kept, state becomes PLAYING."""
        self._setup_round()
        self.state = GameState.PLAYING