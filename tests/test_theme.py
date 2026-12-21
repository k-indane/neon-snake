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
from neon_snake.theme import (
    ASPHALT_DARK,
    ASPHALT_LIGHT,
    BEACON_RED,
    HAZARD_YELLOW,
    Layout,
    NEON_CYAN,
    NEON_GREEN,
    NEON_PINK,
    SHADOW_TEAL,
    window_size,
)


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


def test_palette_anchors_match_spec() -> None:
    """The SPEC §1 anchor hexes are the reskin contract."""
    assert NEON_GREEN == (0x39, 0xFF, 0x6A)     # acid green: SCORE, snake core
    assert NEON_CYAN == (0x00, 0xE5, 0xFF)      # electric cyan: score value
    assert NEON_PINK == (0xFF, 0x2E, 0x88)      # hot pink: BEST, canister
    assert ASPHALT_DARK == (0x12, 0x17, 0x1B)   # wet asphalt, dark end
    assert ASPHALT_LIGHT == (0x1D, 0x24, 0x29)  # wet asphalt, light end
    assert SHADOW_TEAL == (0x0D, 0x1B, 0x21)    # misty teal night shadows
    assert BEACON_RED == (0xFF, 0x2A, 0x2A)     # brake-light / beacon red
    assert HAZARD_YELLOW == (0xD9, 0xA7, 0x26)  # hazard yellow