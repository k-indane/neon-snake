"""Eat-burst particle system for Neon Snake (SPEC.md §7 "juice").

A radial ring of canister-pink sparks emitted whenever the snake eats.
Tuning constants are baselines at a ``BASE_CELL`` (48 px) cell and scale
with the factor passed to :class:`ParticleSystem`.

The system draws with the global ``random`` module; the *order* of its
RNG calls (count, base angle, then per spark: jitter, speed, ttl, radius,
colour) is part of the deterministic-frame behaviour the visual harness
relies on — keep it stable when editing :meth:`ParticleSystem.spawn`.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

import pygame

PARTICLE_COUNT_RANGE = (10, 16)  # per SPEC §7
PARTICLE_TTL_RANGE = (0.35, 0.45)  # ~0.4 s per SPEC §7
PARTICLE_GRAVITY = 160.0  # px/s² baseline — light droop keeps the ring radial
PARTICLE_RADIUS_RANGE = (2.5, 4.5)  # baseline px
PARTICLE_SPEED_RANGE = (95.0, 155.0)  # baseline px/s
PARTICLE_ANGLE_JITTER = 0.12  # radians of randomness around even spacing

# Canister-pink burst palette (SPEC §7; NEON_PINK anchor in theme.py)
# with a white-hot core (Gate 1 fix V3 core treatment kept).
BURST_COLORS = (
    (0xFF, 0x2E, 0x88),  # canister neon pink
    (0xFF, 0x6F, 0xB0),  # light pink
    (0xE6, 0x1F, 0x70),  # deep magenta-pink
    (0xFF, 0xC2, 0xDD),  # pale pink
)
BURST_CORE = (0xFF, 0xF2, 0xF5)  # white-hot center dot


@dataclass
class Particle:
    """One eat-burst spark; ``life`` counts up to ``ttl``, then it dies."""

    x: float
    y: float
    vx: float
    vy: float
    life: float
    ttl: float
    radius: float
    color: tuple[int, int, int]


class ParticleSystem:
    """Owns the spark list: spawn on eat, advance per frame, draw per frame."""

    def __init__(self, scale: float) -> None:
        """``scale`` is the layout factor (current cell / ``BASE_CELL``)."""
        self._scale = scale
        self._particles: list[Particle] = []
        self._radius_range = (
            PARTICLE_RADIUS_RANGE[0] * scale,
            PARTICLE_RADIUS_RANGE[1] * scale,
        )
        self._speed_range = (
            PARTICLE_SPEED_RANGE[0] * scale,
            PARTICLE_SPEED_RANGE[1] * scale,
        )
        self._gravity = PARTICLE_GRAVITY * scale

    @property
    def particles(self) -> tuple[Particle, ...]:
        """Read-only view of the live sparks (for tests/inspection)."""
        return tuple(self._particles)

    def spawn(self, cx: int, cy: int) -> None:
        """Emit 10–16 canister-pink sparks as an evenly spaced radial ring.

        Angles are evenly distributed around a random base angle (with a
        small jitter) and speeds are near-uniform, so the burst reads as
        a deliberate neon ring rather than random noise.
        """
        count = random.randint(*PARTICLE_COUNT_RANGE)
        base_angle = random.uniform(0.0, math.tau)
        for i in range(count):
            angle = (
                base_angle
                + i * math.tau / count
                + random.uniform(-PARTICLE_ANGLE_JITTER, PARTICLE_ANGLE_JITTER)
            )
            speed = random.uniform(*self._speed_range)
            self._particles.append(
                Particle(
                    x=float(cx),
                    y=float(cy),
                    vx=math.cos(angle) * speed,
                    vy=math.sin(angle) * speed,
                    life=0.0,
                    ttl=random.uniform(*PARTICLE_TTL_RANGE),
                    radius=random.uniform(*self._radius_range),
                    color=random.choice(BURST_COLORS),
                )
            )

    def update(self, dt: float) -> None:
        """Advance particle motion/fade and drop the expired ones."""
        alive: list[Particle] = []
        for p in self._particles:
            p.life += dt
            if p.life >= p.ttl:
                continue
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.vy += self._gravity * dt
            alive.append(p)
        self._particles = alive

    def draw(self, screen: pygame.Surface) -> None:
        """Blit each particle as a soft halo around a bright core.

        Every spark is a colored disc with a white-hot center dot inside a
        translucent halo; alpha holds near maximum for the first half of
        the lifetime and then fades (1 − t²), keeping the burst bright.
        """
        for p in self._particles:
            t = p.life / p.ttl
            alpha = int(255 * max(0.0, 1.0 - t * t))
            if alpha <= 0:
                continue
            r = max(2, int(p.radius))
            px, py = int(p.x), int(p.y)
            halo_r = int(r * 2.2) + 1
            halo = pygame.Surface((halo_r * 2 + 2, halo_r * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(
                halo, (*p.color, int(alpha * 0.35)), (halo_r + 1, halo_r + 1), halo_r
            )
            screen.blit(halo, (px - halo_r - 1, py - halo_r - 1))
            core = pygame.Surface((r * 2 + 2, r * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(core, (*p.color, alpha), (r + 1, r + 1), r)
            pygame.draw.circle(
                core, (*BURST_CORE, alpha), (r + 1, r + 1), max(1, r // 2)
            )
            screen.blit(core, (px - r - 1, py - r - 1))