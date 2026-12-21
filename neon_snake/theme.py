"""Visual constants and pixel geometry for Neon Snake (SPEC.md §7).

Pure Python — no pygame import — so the palette and the layout math are
testable headlessly and reusable by any front-end. :class:`Layout`
computes every pixel measurement once at startup; the renderer, the
scene module and the particle system only read from it.

Scaling rule: all style values are tuned as *baselines* for ``BASE_CELL``
(48 px) cells; :meth:`Layout.px` maps a baseline to pixels at the
current cell size. Rescaling the game means touching this module only.
"""

from __future__ import annotations

from dataclasses import dataclass

# -- window --------------------------------------------------------------------
WINDOW_WIDTH = 1920  # fixed 1080p window (16:9)
WINDOW_HEIGHT = 1080
HUD_HEIGHT = 72      # top steel-gantry bar height in pixels
BASE_CELL = 48       # design-baseline cell size; layout scale = cell / BASE_CELL
FONT_NAME = "consolas"

# -- palette: cyberpunk-street anchors (REDESIGN-SPEC §1) -----------------------
ASPHALT_DARK = (0x12, 0x17, 0x1B)    # wet asphalt, dark end
ASPHALT_LIGHT = (0x1D, 0x24, 0x29)   # wet asphalt, light end
SHADOW_TEAL = (0x0D, 0x1B, 0x21)     # misty teal night shadows
STEEL = (0x2B, 0x30, 0x36)           # weathered dark steel
RUST = (0x4A, 0x3B, 0x32)            # rusted steel, warm tone
CONCRETE = (0x3C, 0x42, 0x46)        # concrete curbs
NEON_GREEN = (0x39, 0xFF, 0x6A)      # acid green: SCORE label, snake core
NEON_CYAN = (0x00, 0xE5, 0xFF)       # electric cyan: score value, snake glow
NEON_PINK = (0xFF, 0x2E, 0x88)       # hot pink: BEST label, food canister
AMBER = (0xFF, 0x9E, 0x2C)           # warm amber: noodle stall, status lights
HAZARD_YELLOW = (0xD9, 0xA7, 0x26)   # hazard yellow: stripes, curb paint
BEACON_RED = (0xFF, 0x2A, 0x2A)      # brake-light / beacon red
HUD_WHITE = (0xF4, 0xF8, 0xFF)       # BEST value, overlay body text

# -- palette: derived support tones (scene shading around the anchors) ----------
ASPHALT_BASE = (0x16, 0x1B, 0x20)
ASPHALT_SEAM_HI = (52, 60, 68)
ASPHALT_SEAM_LO = (14, 18, 22)
STEEL_DARK = (0x1B, 0x1F, 0x24)
STEEL_MID = (0x26, 0x2B, 0x31)
STEEL_HI = (0x4A, 0x52, 0x5A)
STEEL_EDGE = (0x33, 0x3A, 0x42)
BLACK_CABLE = (0x0A, 0x0D, 0x11)
RAIN_COLOR = (178, 188, 198)
STEAM_COLOR = (214, 226, 232)
PLASMA_GLASS = (0x0E, 0x3A, 0x44)    # conduit tube glass around the plasma
PLASMA_CORE = NEON_GREEN             # glowing plasma core
PLASMA_CORE_DIM = (0x1F, 0x8A, 0x42)
PLASMA_HI = (0xD9, 0xFF, 0xE6)       # plasma highlight
PINK_GLASS = (0x7E, 0x17, 0x43)      # canister glass around the pink core

# -- semantic aliases used by the renderer / overlays ---------------------------
BG_COLOR = SHADOW_TEAL               # window base under the scene layers
SNAKE_BODY = NEON_GREEN              # interim until the entity art unit lands
SNAKE_HEAD = (0x7E, 0xFF, 0x9E)      # lighter green-cyan head tint
EYE_COLOR = SHADOW_TEAL
FOOD_COLOR = NEON_PINK
FOOD_SPARK = (0xFF, 0xC2, 0xDC)
HUD_LINE = STEEL_EDGE                # pause volume-bar frame
TEXT_COLOR = HUD_WHITE
DIM_TEXT = (0x9F, 0xB4, 0xC8)
TITLE_SHADOW = (0x0F, 0x3A, 0x24)
GAME_OVER_SHADOW = (0x3A, 0x0F, 0x1C)
VEIL = (2, 4, 10, 185)  # near-black translucent dim layer behind overlays


def window_size() -> tuple[int, int]:
    """Pixel size of the game window: fixed 1920×1080 (1080p)."""
    return (WINDOW_WIDTH, WINDOW_HEIGHT)


@dataclass(frozen=True)
class Layout:
    """Pixel geometry for one window + grid combination.

    Attributes:
        cell: pixel size of one grid cell (square).
        board_w / board_h: board size in pixels.
        off_x / off_y: board top-left corner in window pixels (centred
            under the HUD bar).
        hud_h: HUD bar height in pixels.
        scale: ``cell / BASE_CELL`` — the style/juice scaling factor.
    """

    cell: int
    board_w: int
    board_h: int
    off_x: int
    off_y: int
    hud_h: int
    scale: float

    @classmethod
    def for_grid(
        cls,
        screen_w: int,
        screen_h: int,
        grid_w: int,
        grid_h: int,
        hud_h: int = HUD_HEIGHT,
    ) -> "Layout":
        """Largest square cell that fits the grid; board centred under the HUD."""
        avail_h = screen_h - hud_h
        cell = max(8, min(screen_w // grid_w, avail_h // grid_h))
        board_w = cell * grid_w
        board_h = cell * grid_h
        return cls(
            cell=cell,
            board_w=board_w,
            board_h=board_h,
            off_x=(screen_w - board_w) // 2,
            off_y=hud_h + (avail_h - board_h) // 2,
            hud_h=hud_h,
            scale=cell / BASE_CELL,
        )

    def px(self, baseline: float, minimum: int = 0) -> int:
        """Map a design-baseline pixel value to the current cell size.

        Baselines are tuned for ``BASE_CELL`` cells; the result is
        ``max(minimum, round(baseline * scale))``. This is the single
        place the scaling rule lives.
        """
        return max(minimum, round(baseline * self.scale))