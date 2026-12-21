"""Headless tests for the pure presentation helpers (theme + particles).

Layout math and particle spawning are pure; no window is ever opened
(dummy SDL drivers are set before any pygame import, per suite
convention).
"""

from __future__ import annotations

import os

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import random

from neon_snake.particles import ParticleSystem
from neon_snake.theme import Layout, window_size


def test_window_size_is_1080p() -> None:
    assert window_size() == (1920, 1080)


def test_layout_default_grid_at_1080p() -> None:
    lay = Layout.for_grid(1920, 1080, 24, 18)
    assert lay.cell == 56
    assert (lay.board_w, lay.board_h) == (1344, 1008)
    assert (lay.off_x, lay.off_y) == (288, 72)
    assert lay.hud_h == 72
    assert lay.scale == 56 / 48


def test_layout_small_window_cell_fits() -> None:
    lay = Layout.for_grid(640, 480, 24, 18)
    # cell is height-bound: (480 - 72) // 18 = 22 < 640 // 24 = 26
    assert lay.cell == 22
    assert lay.off_x == (640 - 22 * 24) // 2
    assert lay.off_y == 72 + ((480 - 72) - 22 * 18) // 2


def test_px_applies_scale_and_minimum() -> None:
    lay = Layout.for_grid(1920, 1080, 24, 18)
    assert lay.px(28, 16) == max(16, round(28 * lay.scale))
    assert lay.px(70) == round(70 * lay.scale)
    assert lay.px(1, 8) == 8  # the minimum wins over a tiny scaled value


def test_particle_spawn_is_deterministic_under_seed() -> None:
    def spark_fields(scale: float) -> list[tuple]:
        random.seed(123)
        ps = ParticleSystem(scale)
        ps.spawn(10, 20)
        return [
            (p.x, p.y, p.vx, p.vy, p.ttl, p.radius, p.color)
            for p in ps.particles
        ]

    assert spark_fields(56 / 48) == spark_fields(56 / 48)
    assert spark_fields(56 / 48) != spark_fields(1.0)