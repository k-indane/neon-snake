"""Headless tests for the cyberpunk scene module (SPEC §7).

The scene's observable contract: decoration randomness stays sealed (the
global random module is never touched, so game determinism never depends
on render detail), two builds from the same Layout are byte-identical,
and sync() encodes the live snake topology the entity draw passes read.
"""

from __future__ import annotations

import os

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import random

import pygame
import pytest

from neon_snake.core import Direction, Game, GameState
from neon_snake.scene import Scene
from neon_snake.theme import Layout


@pytest.fixture(scope="module")
def scene_init():
    """pygame window + fonts for the module (Scene converts surfaces,
    which needs a display; the dummy driver keeps it headless)."""
    pygame.init()
    pygame.display.set_mode((1920, 1080))
    yield
    pygame.quit()


def test_scene_build_is_sealed_and_reproducible(scene_init) -> None:
    """Two Scenes from the same Layout are byte-identical, and building
    them never touches the global random module."""
    lay = Layout.for_grid(1920, 1080, 24, 18)
    state_before = random.getstate()
    s1 = Scene(lay)
    s2 = Scene(lay)
    assert random.getstate() == state_before
    for name in ("city_left", "city_right", "arena_floor", "gantry"):
        a = pygame.image.tostring(getattr(s1, name), "RGB")
        b = pygame.image.tostring(getattr(s2, name), "RGB")
        assert a == b, f"{name} layer differs between builds"


def test_sync_encodes_live_topology(scene_init) -> None:
    """sync() derives head/tail/elbow topology, bellows joints and cell
    centres from the live game state on the Layout-derived grid."""
    lay = Layout.for_grid(1920, 1080, 24, 18)
    sc = Scene(lay)
    g = Game(seed=7)
    g.state = GameState.PLAYING
    g.direction = Direction.RIGHT
    g.snake = [(12, 9), (11, 9), (11, 8), (10, 8)]  # two 90-degree turns
    sc.sync(g)

    kinds = [s["kind"] for s in sc.segments]
    assert kinds == ["head", "elbow", "elbow", "tail"]
    assert sc.segments[0]["f"] == Direction.RIGHT.delta
    assert sc.segments[3]["axis"] == (1, 0)  # tail axis points at the body
    assert len(sc.joints) == 3

    hx, hy = sc.snake_centers[0]
    assert (hx, hy) == (lay.off_x + 12 * lay.cell + lay.cell // 2,
                        lay.off_y + 9 * lay.cell + lay.cell // 2)
    fx, fy = sc.food_center
    assert (fx, fy) == (lay.off_x + g.food[0] * lay.cell + lay.cell // 2,
                        lay.off_y + g.food[1] * lay.cell + lay.cell // 2)


def test_sync_straight_body_link(scene_init) -> None:
    """Consecutive collinear cells encode as straight body segments."""
    lay = Layout.for_grid(1920, 1080, 24, 18)
    sc = Scene(lay)
    g = Game(seed=7)
    g.state = GameState.PLAYING
    g.direction = Direction.RIGHT
    g.snake = [(12, 9), (11, 9), (10, 9)]
    sc.sync(g)
    assert [s["kind"] for s in sc.segments] == ["head", "body", "tail"]
    assert sc.segments[1]["axis"] == (1, 0)