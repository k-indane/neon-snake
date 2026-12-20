"""All pygame drawing for Neon Snake (SPEC.md §7).

The renderer holds no game rules: each frame it reads a
:class:`~neon_snake.core.Game` and paints the board, HUD, state overlays
and the eat-particle burst. Its only internal state is cosmetic (fonts,
pre-rendered grid/glow/veil surfaces and the live particle list).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

import pygame

from .core import Game, GameState

# -- layout ----------------------------------------------------------------
CELL_SIZE = 28  # pixels per grid cell
HUD_HEIGHT = 48  # top bar height in pixels
FONT_NAME = "consolas"

# -- palette (SPEC §7) -------------------------------------------------------
BG_COLOR = (0x0B, 0x12, 0x20)  # deep navy background
GRID_ALPHA = 10  # ~4 % white for the subtle grid lines
SNAKE_BODY = (0x39, 0xFF, 0x88)  # neon green
SNAKE_HEAD = (0x7D, 0xFF, 0xB0)  # lighter head green
EYE_COLOR = (0x0B, 0x12, 0x20)
FOOD_COLOR = (0xFF, 0x4D, 0x6D)  # pulsing magenta/red orb
FOOD_SPARK = (0xFF, 0xC2, 0xCE)
HUD_BG = (0x10, 0x1A, 0x2E)
HUD_LINE = (0x1E, 0x2A, 0x44)
TEXT_COLOR = (0xE6, 0xF7, 0xFF)
DIM_TEXT = (0x9F, 0xB4, 0xC8)
TITLE_SHADOW = (0x0F, 0x3A, 0x24)
VEIL = (2, 4, 10, 185)  # near-black translucent dim layer behind overlays

PARTICLE_COUNT_RANGE = (10, 16)  # per SPEC §7
PARTICLE_TTL_RANGE = (0.35, 0.45)  # ~0.4 s per SPEC §7
PARTICLE_GRAVITY = 160.0  # px/s² — light droop keeps the ring clearly radial
PARTICLE_RADIUS_RANGE = (2.5, 4.5)
PARTICLE_SPEED_RANGE = (95.0, 155.0)
PARTICLE_ANGLE_JITTER = 0.12  # radians of randomness around even spacing

# Food-colored burst palette with a white-hot core (Gate 1 fix V3).
BURST_COLORS = (
    (0xFF, 0x4D, 0x6D),  # food magenta-red
    (0xFF, 0x7A, 0x92),  # light pink
    (0xFF, 0x2D, 0x55),  # hot red
    (0xFF, 0xD6, 0xE0),  # pale pink
)
BURST_CORE = (0xFF, 0xF2, 0xF5)  # white-hot center dot


def window_size(width: int, height: int) -> tuple[int, int]:
    """Pixel size of the game window for a ``width``×``height`` grid."""
    return (width * CELL_SIZE, height * CELL_SIZE + HUD_HEIGHT)


@dataclass
class _Particle:
    """One eat-burst spark; ``life`` counts up to ``ttl``, then it dies."""

    x: float
    y: float
    vx: float
    vy: float
    life: float
    ttl: float
    radius: float
    color: tuple[int, int, int]


class Renderer:
    """Paints a :class:`~neon_snake.core.Game` onto a pygame screen."""

    def __init__(self, screen: pygame.Surface, game: Game) -> None:
        """Build fonts and pre-rendered surfaces for the given screen."""
        self.screen = screen
        self._grid_width = game.width * CELL_SIZE
        self._grid_height = game.height * CELL_SIZE
        self._particles: list[_Particle] = []
        self._prev_score = game.score
        self._grid = self._build_grid()
        self._head_glow = self._build_head_glow()
        self._veil = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        self._veil.fill(VEIL)
        self._hud_font = pygame.font.SysFont(FONT_NAME, 20)
        self._small_font = pygame.font.SysFont(FONT_NAME, 16)
        self._big_font = pygame.font.SysFont(FONT_NAME, 30, bold=True)
        self._title_font = pygame.font.SysFont(FONT_NAME, 46, bold=True)

    # -- frame ---------------------------------------------------------

    def draw(self, game: Game, dt: float, elapsed: float) -> None:
        """Render one frame.

        Args:
            game: The simulation to visualise (read-only).
            dt: Seconds since the previous frame; drives particles.
            elapsed: Seconds since start; drives the food pulse.
        """
        self._detect_eat(game)
        self.screen.fill(BG_COLOR)
        self.screen.blit(self._grid, (0, HUD_HEIGHT))
        if game.state is not GameState.MENU:
            # MENU keeps the field clear so overlay text is never obscured.
            self._draw_food(game, elapsed)
            self._draw_snake(game)
        self._update_particles(dt)
        self._draw_particles()
        self._draw_hud(game)
        self._draw_overlay(game)

    # -- geometry helpers ------------------------------------------------

    def _cell_center(self, x: int, y: int) -> tuple[int, int]:
        """Pixel-space center of grid cell ``(x, y)``."""
        return (
            x * CELL_SIZE + CELL_SIZE // 2,
            HUD_HEIGHT + y * CELL_SIZE + CELL_SIZE // 2,
        )

    # -- static surfaces ---------------------------------------------------

    def _build_grid(self) -> pygame.Surface:
        """Pre-render the subtle white grid (~4 % alpha)."""
        surf = pygame.Surface((self._grid_width, self._grid_height), pygame.SRCALPHA)
        line = (255, 255, 255, GRID_ALPHA)
        for gx in range(0, self._grid_width + 1, CELL_SIZE):
            pygame.draw.line(surf, line, (gx, 0), (gx, self._grid_height))
        for gy in range(0, self._grid_height + 1, CELL_SIZE):
            pygame.draw.line(surf, line, (0, gy), (self._grid_width, gy))
        return surf

    def _build_head_glow(self) -> pygame.Surface:
        """Pre-render the soft translucent glow behind the snake head."""
        radius = int(CELL_SIZE * 0.95)
        surf = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        center = (radius, radius)
        pygame.draw.circle(surf, (*SNAKE_HEAD, 35), center, radius)
        pygame.draw.circle(surf, (*SNAKE_HEAD, 45), center, int(radius * 0.6))
        return surf

    # -- board elements ------------------------------------------------------

    def _draw_food(self, game: Game, elapsed: float) -> None:
        """Draw the pulsing food orb with its glow halo."""
        cx, cy = self._cell_center(*game.food)
        pulse = 1.0 + 0.18 * math.sin(elapsed * 5.0)
        radius = max(2, int(CELL_SIZE * 0.30 * pulse))
        halo_radius = int(radius * 2.1)
        halo = pygame.Surface(
            (halo_radius * 2 + 2, halo_radius * 2 + 2), pygame.SRCALPHA
        )
        pygame.draw.circle(
            halo, (*FOOD_COLOR, 50), (halo_radius + 1, halo_radius + 1), halo_radius
        )
        self.screen.blit(halo, (cx - halo_radius - 1, cy - halo_radius - 1))
        pygame.draw.circle(self.screen, FOOD_COLOR, (cx, cy), radius)
        spark_offset = max(1, radius // 3)
        pygame.draw.circle(
            self.screen,
            FOOD_SPARK,
            (cx - spark_offset, cy - spark_offset),
            max(1, radius // 4),
        )

    def _draw_snake(self, game: Game) -> None:
        """Draw the glow, the rounded body segments and the head with eyes."""
        head_x, head_y = game.snake[0]
        hx, hy = self._cell_center(head_x, head_y)
        glow = self._head_glow
        self.screen.blit(
            glow, (hx - glow.get_width() // 2, hy - glow.get_height() // 2)
        )
        inset = 2
        for index, (x, y) in enumerate(game.snake):
            color = SNAKE_HEAD if index == 0 else SNAKE_BODY
            rect = pygame.Rect(
                x * CELL_SIZE + inset,
                HUD_HEIGHT + y * CELL_SIZE + inset,
                CELL_SIZE - 2 * inset,
                CELL_SIZE - 2 * inset,
            )
            pygame.draw.rect(self.screen, color, rect, border_radius=8)
        self._draw_eyes(game, hx, hy)

    def _draw_eyes(self, game: Game, hx: int, hy: int) -> None:
        """Draw two eyes on the head, oriented along the travel direction."""
        dx, dy = game.direction.delta
        px, py = -dy, dx  # perpendicular to travel
        forward, side = CELL_SIZE * 0.18, CELL_SIZE * 0.20
        for sign in (-1, 1):
            ex = int(hx + dx * forward + px * side * sign)
            ey = int(hy + dy * forward + py * side * sign)
            pygame.draw.circle(self.screen, EYE_COLOR, (ex, ey), 3)

    # -- HUD ------------------------------------------------------------------

    def _draw_hud(self, game: Game) -> None:
        """Draw the top bar: score left, best right (monospace, ~20 px)."""
        width = self.screen.get_width()
        pygame.draw.rect(self.screen, HUD_BG, (0, 0, width, HUD_HEIGHT))
        pygame.draw.line(
            self.screen, HUD_LINE, (0, HUD_HEIGHT - 1), (width - 1, HUD_HEIGHT - 1)
        )
        score = self._hud_font.render(f"SCORE {game.score}", True, SNAKE_BODY)
        best = self._hud_font.render(f"BEST {game.best}", True, TEXT_COLOR)
        y = (HUD_HEIGHT - score.get_height()) // 2
        self.screen.blit(score, (12, y))
        self.screen.blit(best, (width - best.get_width() - 12, y))

    # -- particles ---------------------------------------------------------------

    def _detect_eat(self, game: Game) -> None:
        """Spawn a burst when the score went up since the previous frame."""
        if game.score > self._prev_score:
            self._spawn_burst(game)
        self._prev_score = game.score

    def _spawn_burst(self, game: Game) -> None:
        """Emit 10–16 food-colored sparks as an evenly spaced radial ring.

        Angles are evenly distributed around a random base angle (with a
        small jitter) and speeds are near-uniform, so the burst reads as a
        deliberate neon ring rather than random noise.
        """
        cx, cy = self._cell_center(*game.snake[0])
        count = random.randint(*PARTICLE_COUNT_RANGE)
        base_angle = random.uniform(0.0, math.tau)
        for i in range(count):
            angle = (
                base_angle
                + i * math.tau / count
                + random.uniform(-PARTICLE_ANGLE_JITTER, PARTICLE_ANGLE_JITTER)
            )
            speed = random.uniform(*PARTICLE_SPEED_RANGE)
            self._particles.append(
                _Particle(
                    x=float(cx),
                    y=float(cy),
                    vx=math.cos(angle) * speed,
                    vy=math.sin(angle) * speed,
                    life=0.0,
                    ttl=random.uniform(*PARTICLE_TTL_RANGE),
                    radius=random.uniform(*PARTICLE_RADIUS_RANGE),
                    color=random.choice(BURST_COLORS),
                )
            )

    def _update_particles(self, dt: float) -> None:
        """Advance particle motion/fade and drop the expired ones."""
        alive: list[_Particle] = []
        for p in self._particles:
            p.life += dt
            if p.life >= p.ttl:
                continue
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.vy += PARTICLE_GRAVITY * dt
            alive.append(p)
        self._particles = alive

    def _draw_particles(self) -> None:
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
            self.screen.blit(halo, (px - halo_r - 1, py - halo_r - 1))
            core = pygame.Surface((r * 2 + 2, r * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(core, (*p.color, alpha), (r + 1, r + 1), r)
            pygame.draw.circle(
                core, (*BURST_CORE, alpha), (r + 1, r + 1), max(1, r // 2)
            )
            self.screen.blit(core, (px - r - 1, py - r - 1))

    # -- overlays ----------------------------------------------------------------

    def _draw_overlay(self, game: Game) -> None:
        """Draw the MENU / GAME_OVER / PAUSED overlay for the current state."""
        width = self.screen.get_width()
        height = self.screen.get_height()
        cx = width // 2
        if game.state is GameState.MENU:
            self._veil_blit()
            self._draw_title("NEON SNAKE", cx, height // 3)
            self._center_text(
                "Press an arrow key to start",
                self._big_font,
                TEXT_COLOR,
                cx,
                height // 3 + 70,
            )
            controls = (
                ("Arrows / WASD", "turn"),
                ("Space / P", "pause"),
                ("R", "restart"),
                ("Esc", "quit"),
            )
            key_surfs = [
                self._small_font.render(k, True, SNAKE_BODY) for k, _ in controls
            ]
            act_surfs = [
                self._small_font.render(a, True, DIM_TEXT) for _, a in controls
            ]
            key_col = max(s.get_width() for s in key_surfs)
            act_col = max(s.get_width() for s in act_surfs)
            gap = 28
            x0 = cx - (key_col + gap + act_col) // 2
            y = height // 2 + 40
            for key_surf, act_surf in zip(key_surfs, act_surfs):
                # Fixed-width key column (right-aligned) + action column.
                self.screen.blit(key_surf, (x0 + key_col - key_surf.get_width(), y))
                self.screen.blit(act_surf, (x0 + key_col + gap, y))
                y += 26
        elif game.state is GameState.GAME_OVER:
            self._veil_blit()
            self._draw_title(
                "GAME OVER",
                cx,
                height // 3,
                color=FOOD_COLOR,
                shadow=(0x3A, 0x0F, 0x1C),
            )
            self._center_text(
                f"Score {game.score}    Best {game.best}",
                self._big_font,
                TEXT_COLOR,
                cx,
                height // 3 + 70,
            )
            self._center_text(
                "Press R to restart · Esc to quit",
                self._small_font,
                DIM_TEXT,
                cx,
                height // 3 + 120,
            )
        elif game.state is GameState.PAUSED:
            self._veil_blit()
            self._center_text("PAUSED", self._title_font, TEXT_COLOR, cx, height // 2)

    def _veil_blit(self) -> None:
        """Dim the whole screen with the pre-rendered translucent veil."""
        self.screen.blit(self._veil, (0, 0))

    def _center_text(
        self, text: str, font: pygame.font.Font, color: tuple[int, int, int],
        cx: int, cy: int,
    ) -> None:
        """Render ``text`` centered on ``(cx, cy)``."""
        surf = font.render(text, True, color)
        self.screen.blit(surf, surf.get_rect(center=(cx, cy)))

    def _draw_title(
        self,
        text: str,
        cx: int,
        cy: int,
        color: tuple[int, int, int] = SNAKE_BODY,
        shadow: tuple[int, int, int] = TITLE_SHADOW,
    ) -> None:
        """Render the big title with a soft offset shadow."""
        surf = self._title_font.render(text, True, color)
        shad = self._title_font.render(text, True, shadow)
        rect = surf.get_rect(center=(cx, cy))
        self.screen.blit(shad, rect.move(3, 3))
        self.screen.blit(surf, rect)