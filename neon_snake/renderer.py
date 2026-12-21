"""All pygame drawing for Neon Snake (SPEC.md §7).

The renderer holds no game rules: each frame it reads a
:class:`~neon_snake.core.Game` and paints the board, HUD, state overlays
and the eat-particle burst. Its only internal state is cosmetic (fonts,
pre-rendered grid/glow/veil surfaces and the live particle list).

Presentation is 1080p: the window is a fixed 1920×1080 and the renderer
derives the pixel cell size from the grid (the largest square cell that
fits under the HUD bar), centring the board. Fonts and particle juice
scale with the cell size relative to the 48 px design baseline.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

import pygame

from .core import Game, GameState

# -- layout ----------------------------------------------------------------
WINDOW_WIDTH = 1920  # fixed 1080p window (16:9)
WINDOW_HEIGHT = 1080
BASE_CELL = 48       # design-baseline cell size fonts/juice scale from
HUD_HEIGHT = 72      # top bar height in pixels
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
PARTICLE_GRAVITY = 160.0  # px/s² baseline — light droop keeps the ring radial
PARTICLE_RADIUS_RANGE = (2.5, 4.5)  # baseline px at BASE_CELL
PARTICLE_SPEED_RANGE = (95.0, 155.0)  # baseline px/s at BASE_CELL
PARTICLE_ANGLE_JITTER = 0.12  # radians of randomness around even spacing

# Food-colored burst palette with a white-hot core (Gate 1 fix V3).
BURST_COLORS = (
    (0xFF, 0x4D, 0x6D),  # food magenta-red
    (0xFF, 0x7A, 0x92),  # light pink
    (0xFF, 0x2D, 0x55),  # hot red
    (0xFF, 0xD6, 0xE0),  # pale pink
)
BURST_CORE = (0xFF, 0xF2, 0xF5)  # white-hot center dot


def window_size() -> tuple[int, int]:
    """Pixel size of the game window: fixed 1920×1080 (1080p)."""
    return (WINDOW_WIDTH, WINDOW_HEIGHT)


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
        sw, sh = screen.get_size()
        self._hud_h = HUD_HEIGHT
        avail_w = sw
        avail_h = sh - self._hud_h
        # Largest square cell that fits the whole grid under the HUD bar.
        self._cell = max(8, min(avail_w // game.width, avail_h // game.height))
        self._board_w = self._cell * game.width
        self._board_h = self._cell * game.height
        self._off_x = (sw - self._board_w) // 2
        self._off_y = self._hud_h + (avail_h - self._board_h) // 2
        # Juice scale relative to the 48 px design baseline.
        s = self._scale = self._cell / BASE_CELL
        self._particles: list[_Particle] = []
        self._prev_score = game.score
        self._grid = self._build_grid()
        self._head_glow = self._build_head_glow()
        self._veil = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        self._veil.fill(VEIL)
        self._hud_font = pygame.font.SysFont(FONT_NAME, max(16, round(28 * s)))
        self._small_font = pygame.font.SysFont(FONT_NAME, max(14, round(22 * s)))
        self._big_font = pygame.font.SysFont(
            FONT_NAME, max(20, round(42 * s)), bold=True
        )
        self._title_font = pygame.font.SysFont(
            FONT_NAME, max(28, round(64 * s)), bold=True
        )
        self._p_radius = (
            PARTICLE_RADIUS_RANGE[0] * s,
            PARTICLE_RADIUS_RANGE[1] * s,
        )
        self._p_speed = (PARTICLE_SPEED_RANGE[0] * s, PARTICLE_SPEED_RANGE[1] * s)
        self._p_gravity = PARTICLE_GRAVITY * s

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
        self.screen.blit(self._grid, (self._off_x, self._off_y))
        # Subtle frame so the centred board reads as intentional in the
        # 16:9 window (the side margins are plain background).
        pygame.draw.rect(
            self.screen,
            HUD_LINE,
            (self._off_x, self._off_y, self._board_w, self._board_h),
            2,
            border_radius=6,
        )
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
            self._off_x + x * self._cell + self._cell // 2,
            self._off_y + y * self._cell + self._cell // 2,
        )

    # -- static surfaces ---------------------------------------------------

    def _build_grid(self) -> pygame.Surface:
        """Pre-render the subtle white grid (~4 % alpha)."""
        surf = pygame.Surface((self._board_w, self._board_h), pygame.SRCALPHA)
        line = (255, 255, 255, GRID_ALPHA)
        for gx in range(0, self._board_w + 1, self._cell):
            pygame.draw.line(surf, line, (gx, 0), (gx, self._board_h))
        for gy in range(0, self._board_h + 1, self._cell):
            pygame.draw.line(surf, line, (0, gy), (self._board_w, gy))
        return surf

    def _build_head_glow(self) -> pygame.Surface:
        """Pre-render the soft translucent glow behind the snake head."""
        radius = int(self._cell * 0.95)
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
        radius = max(2, int(self._cell * 0.30 * pulse))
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
        inset = max(2, round(2 * self._scale))
        radius = max(4, round(8 * self._scale))
        for index, (x, y) in enumerate(game.snake):
            color = SNAKE_HEAD if index == 0 else SNAKE_BODY
            rect = pygame.Rect(
                self._off_x + x * self._cell + inset,
                self._off_y + y * self._cell + inset,
                self._cell - 2 * inset,
                self._cell - 2 * inset,
            )
            pygame.draw.rect(self.screen, color, rect, border_radius=radius)
        self._draw_eyes(game, hx, hy)

    def _draw_eyes(self, game: Game, hx: int, hy: int) -> None:
        """Draw two eyes on the head, oriented along the travel direction."""
        dx, dy = game.direction.delta
        px, py = -dy, dx  # perpendicular to travel
        forward, side = self._cell * 0.18, self._cell * 0.20
        eye_r = max(2, round(3 * self._scale))
        for sign in (-1, 1):
            ex = int(hx + dx * forward + px * side * sign)
            ey = int(hy + dy * forward + py * side * sign)
            pygame.draw.circle(self.screen, EYE_COLOR, (ex, ey), eye_r)

    # -- HUD ------------------------------------------------------------------

    def _draw_hud(self, game: Game) -> None:
        """Draw the top bar: score left, best right (monospace)."""
        width = self.screen.get_width()
        pygame.draw.rect(self.screen, HUD_BG, (0, 0, width, self._hud_h))
        pygame.draw.line(
            self.screen,
            HUD_LINE,
            (0, self._hud_h - 1),
            (width - 1, self._hud_h - 1),
        )
        score = self._hud_font.render(f"SCORE {game.score}", True, SNAKE_BODY)
        best = self._hud_font.render(f"BEST {game.best}", True, TEXT_COLOR)
        y = (self._hud_h - score.get_height()) // 2
        pad = max(8, round(12 * self._scale))
        self.screen.blit(score, (pad, y))
        self.screen.blit(best, (width - best.get_width() - pad, y))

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
            speed = random.uniform(*self._p_speed)
            self._particles.append(
                _Particle(
                    x=float(cx),
                    y=float(cy),
                    vx=math.cos(angle) * speed,
                    vy=math.sin(angle) * speed,
                    life=0.0,
                    ttl=random.uniform(*PARTICLE_TTL_RANGE),
                    radius=random.uniform(*self._p_radius),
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
            p.vy += self._p_gravity * dt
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
        s = self._scale
        if game.state is GameState.MENU:
            self._veil_blit()
            self._draw_title("NEON SNAKE", cx, height // 3)
            self._center_text(
                "Press an arrow key to start",
                self._big_font,
                TEXT_COLOR,
                cx,
                height // 3 + round(70 * s),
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
            gap = max(16, round(28 * s))
            x0 = cx - (key_col + gap + act_col) // 2
            y = height // 2 + round(40 * s)
            line_h = max(18, round(26 * s))
            for key_surf, act_surf in zip(key_surfs, act_surfs):
                # Fixed-width key column (right-aligned) + action column.
                self.screen.blit(key_surf, (x0 + key_col - key_surf.get_width(), y))
                self.screen.blit(act_surf, (x0 + key_col + gap, y))
                y += line_h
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
                height // 3 + round(70 * s),
            )
            self._center_text(
                "Press R to restart · Esc to quit",
                self._small_font,
                DIM_TEXT,
                cx,
                height // 3 + round(120 * s),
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
        off = max(2, round(3 * self._scale))
        self.screen.blit(shad, rect.move(off, off))
        self.screen.blit(surf, rect)