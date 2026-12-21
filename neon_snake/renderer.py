"""All pygame drawing for Neon Snake (SPEC.md §7).

The renderer holds no game rules and no geometry maths: pixel geometry
comes from :class:`neon_snake.theme.Layout`, the eat-burst from
:mod:`neon_snake.particles`, and every scaled style value is computed
once in ``__init__`` via ``Layout.px``. Each frame it reads a
:class:`~neon_snake.core.Game` and paints the board, HUD and state
overlays. Its only internal state is cosmetic (fonts, pre-rendered
grid/glow/veil surfaces, the previous score and the particle system).
"""

from __future__ import annotations

import math

import pygame

from .core import Game, GameState
from .particles import ParticleSystem
from .theme import (
    BG_COLOR,
    BOARD_BORDER_RADIUS,
    BOARD_BORDER_WIDTH,
    DIM_TEXT,
    EYE_COLOR,
    FOOD_COLOR,
    FOOD_SPARK,
    FONT_NAME,
    GAME_OVER_SHADOW,
    GRID_ALPHA,
    HUD_BG,
    HUD_LINE,
    Layout,
    SNAKE_BODY,
    SNAKE_HEAD,
    TEXT_COLOR,
    TITLE_SHADOW,
    VEIL,
)

__all__ = ["Renderer"]


class Renderer:
    """Paints a :class:`~neon_snake.core.Game` onto a pygame screen."""

    def __init__(self, screen: pygame.Surface, game: Game) -> None:
        """Build fonts and pre-rendered surfaces for the given screen."""
        self.screen = screen
        sw, sh = screen.get_size()
        self._layout = Layout.for_grid(sw, sh, game.width, game.height)
        lay = self._layout
        # Scaled style values, computed once (baselines in theme.py).
        self._inset = lay.px(2, 2)
        self._seg_radius = lay.px(8, 4)
        self._eye_radius = lay.px(3, 2)
        self._hud_pad = lay.px(12, 8)
        self._title_shadow_off = lay.px(3, 2)
        self._menu_prompt_dy = lay.px(70)
        self._menu_controls_dy = lay.px(40)
        self._menu_gap = lay.px(28, 16)
        self._menu_line_h = lay.px(26, 18)
        self._over_score_dy = lay.px(70)
        self._over_hint_dy = lay.px(120)
        # PAUSED screen doubles as the music settings panel.
        self._pause_title_dy = lay.px(110, 70)
        self._pause_label_dy = lay.px(24, 14)
        self._vol_bar_dy = lay.px(60, 36)
        self._vol_bar_w = lay.px(430, 230)
        self._vol_bar_h = lay.px(16, 10)
        self._pause_hint_dy = lay.px(125, 78)
        self._particles = ParticleSystem(lay.scale)
        self._prev_score = game.score
        self._grid = self._build_grid()
        self._head_glow = self._build_head_glow()
        self._veil = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        self._veil.fill(VEIL)
        self._hud_font = pygame.font.SysFont(FONT_NAME, lay.px(28, 16))
        self._small_font = pygame.font.SysFont(FONT_NAME, lay.px(22, 14))
        self._big_font = pygame.font.SysFont(FONT_NAME, lay.px(42, 20), bold=True)
        self._title_font = pygame.font.SysFont(FONT_NAME, lay.px(64, 28), bold=True)

    # -- frame ---------------------------------------------------------

    def draw(
        self,
        game: Game,
        dt: float,
        elapsed: float,
        music_volume: float | None = None,
    ) -> None:
        """Render one frame.

        Args:
            game: The simulation to visualise (read-only).
            dt: Seconds since the previous frame; drives particles.
            elapsed: Seconds since start; drives the food pulse.
            music_volume: Current music volume (0–1) for the PAUSED
                settings panel; ``None`` when no music is available.
        """
        self._detect_eat(game)
        lay = self._layout
        self.screen.fill(BG_COLOR)
        self.screen.blit(self._grid, (lay.off_x, lay.off_y))
        # Subtle frame so the centred board reads as intentional in the
        # 16:9 window (the side margins are plain background).
        pygame.draw.rect(
            self.screen,
            HUD_LINE,
            (lay.off_x, lay.off_y, lay.board_w, lay.board_h),
            BOARD_BORDER_WIDTH,
            border_radius=BOARD_BORDER_RADIUS,
        )
        if game.state is not GameState.MENU:
            # MENU keeps the field clear so overlay text is never obscured.
            self._draw_food(game, elapsed)
            self._draw_snake(game)
        self._particles.update(dt)
        self._particles.draw(self.screen)
        self._draw_hud(game)
        self._draw_overlay(game, music_volume)

    # -- geometry helpers ------------------------------------------------

    def _cell_center(self, x: int, y: int) -> tuple[int, int]:
        """Pixel-space center of grid cell ``(x, y)``."""
        lay = self._layout
        return (
            lay.off_x + x * lay.cell + lay.cell // 2,
            lay.off_y + y * lay.cell + lay.cell // 2,
        )

    # -- static surfaces ---------------------------------------------------

    def _build_grid(self) -> pygame.Surface:
        """Pre-render the subtle white grid (~4 % alpha)."""
        lay = self._layout
        surf = pygame.Surface((lay.board_w, lay.board_h), pygame.SRCALPHA)
        line = (255, 255, 255, GRID_ALPHA)
        for gx in range(0, lay.board_w + 1, lay.cell):
            pygame.draw.line(surf, line, (gx, 0), (gx, lay.board_h))
        for gy in range(0, lay.board_h + 1, lay.cell):
            pygame.draw.line(surf, line, (0, gy), (lay.board_w, gy))
        return surf

    def _build_head_glow(self) -> pygame.Surface:
        """Pre-render the soft translucent glow behind the snake head."""
        radius = int(self._layout.cell * 0.95)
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
        radius = max(2, int(self._layout.cell * 0.30 * pulse))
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
        lay = self._layout
        head_x, head_y = game.snake[0]
        hx, hy = self._cell_center(head_x, head_y)
        glow = self._head_glow
        self.screen.blit(
            glow, (hx - glow.get_width() // 2, hy - glow.get_height() // 2)
        )
        for index, (x, y) in enumerate(game.snake):
            color = SNAKE_HEAD if index == 0 else SNAKE_BODY
            rect = pygame.Rect(
                lay.off_x + x * lay.cell + self._inset,
                lay.off_y + y * lay.cell + self._inset,
                lay.cell - 2 * self._inset,
                lay.cell - 2 * self._inset,
            )
            pygame.draw.rect(self.screen, color, rect, border_radius=self._seg_radius)
        self._draw_eyes(game, hx, hy)

    def _draw_eyes(self, game: Game, hx: int, hy: int) -> None:
        """Draw two eyes on the head, oriented along the travel direction."""
        dx, dy = game.direction.delta
        px, py = -dy, dx  # perpendicular to travel
        cell = self._layout.cell
        forward, side = cell * 0.18, cell * 0.20
        for sign in (-1, 1):
            ex = int(hx + dx * forward + px * side * sign)
            ey = int(hy + dy * forward + py * side * sign)
            pygame.draw.circle(self.screen, EYE_COLOR, (ex, ey), self._eye_radius)

    # -- HUD ------------------------------------------------------------------

    def _draw_hud(self, game: Game) -> None:
        """Draw the top bar: score left, best right (monospace)."""
        lay = self._layout
        width = self.screen.get_width()
        pygame.draw.rect(self.screen, HUD_BG, (0, 0, width, lay.hud_h))
        pygame.draw.line(
            self.screen, HUD_LINE, (0, lay.hud_h - 1), (width - 1, lay.hud_h - 1)
        )
        score = self._hud_font.render(f"SCORE {game.score}", True, SNAKE_BODY)
        best = self._hud_font.render(f"BEST {game.best}", True, TEXT_COLOR)
        y = (lay.hud_h - score.get_height()) // 2
        self.screen.blit(score, (self._hud_pad, y))
        self.screen.blit(best, (width - best.get_width() - self._hud_pad, y))

    # -- eat detection (delegates the burst to ParticleSystem) ----------------

    def _detect_eat(self, game: Game) -> None:
        """Spawn a burst when the score went up since the previous frame."""
        if game.score > self._prev_score:
            cx, cy = self._cell_center(*game.snake[0])
            self._particles.spawn(cx, cy)
        self._prev_score = game.score

    # -- overlays ----------------------------------------------------------------

    def _draw_overlay(
        self, game: Game, music_volume: float | None = None
    ) -> None:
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
                height // 3 + self._menu_prompt_dy,
            )
            controls = (
                ("Arrows / WASD", "turn"),
                ("Space / P", "pause"),
                ("Esc", "pause · quit"),
                ("↑ / ↓ paused", "music volume"),
                ("R", "restart"),
            )
            key_surfs = [
                self._small_font.render(k, True, SNAKE_BODY) for k, _ in controls
            ]
            act_surfs = [
                self._small_font.render(a, True, DIM_TEXT) for _, a in controls
            ]
            key_col = max(s.get_width() for s in key_surfs)
            act_col = max(s.get_width() for s in act_surfs)
            x0 = cx - (key_col + self._menu_gap + act_col) // 2
            y = height // 2 + self._menu_controls_dy
            for key_surf, act_surf in zip(key_surfs, act_surfs):
                # Fixed-width key column (right-aligned) + action column.
                self.screen.blit(key_surf, (x0 + key_col - key_surf.get_width(), y))
                self.screen.blit(act_surf, (x0 + key_col + self._menu_gap, y))
                y += self._menu_line_h
        elif game.state is GameState.GAME_OVER:
            self._veil_blit()
            self._draw_title(
                "GAME OVER",
                cx,
                height // 3,
                color=FOOD_COLOR,
                shadow=GAME_OVER_SHADOW,
            )
            self._center_text(
                f"Score {game.score}    Best {game.best}",
                self._big_font,
                TEXT_COLOR,
                cx,
                height // 3 + self._over_score_dy,
            )
            self._center_text(
                "Press R to restart · Esc to quit",
                self._small_font,
                DIM_TEXT,
                cx,
                height // 3 + self._over_hint_dy,
            )
        elif game.state is GameState.PAUSED:
            self._veil_blit()
            cy = height // 2
            self._center_text(
                "PAUSED", self._title_font, TEXT_COLOR, cx, cy - self._pause_title_dy
            )
            if music_volume is None:
                self._center_text(
                    "no music track in assets/music",
                    self._small_font,
                    DIM_TEXT,
                    cx,
                    cy + self._pause_label_dy,
                )
            else:
                self._center_text(
                    f"MUSIC VOLUME  {round(music_volume * 100)}%",
                    self._hud_font,
                    TEXT_COLOR,
                    cx,
                    cy + self._pause_label_dy,
                )
                bar_x = cx - self._vol_bar_w // 2
                bar_y = cy + self._vol_bar_dy
                pygame.draw.rect(
                    self.screen,
                    HUD_LINE,
                    (bar_x, bar_y, self._vol_bar_w, self._vol_bar_h),
                    border_radius=self._vol_bar_h // 2,
                )
                fill_w = max(
                    0, min(self._vol_bar_w, int(self._vol_bar_w * music_volume))
                )
                if fill_w > 0:
                    pygame.draw.rect(
                        self.screen,
                        SNAKE_BODY,
                        (bar_x, bar_y, fill_w, self._vol_bar_h),
                        border_radius=self._vol_bar_h // 2,
                    )
            self._center_text(
                "↑ / ↓ volume · Space / Esc resume",
                self._small_font,
                DIM_TEXT,
                cx,
                cy + self._pause_hint_dy,
            )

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
        self.screen.blit(shad, rect.move(self._title_shadow_off, self._title_shadow_off))
        self.screen.blit(surf, rect)