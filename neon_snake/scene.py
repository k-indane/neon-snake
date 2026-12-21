"""Static cyberpunk scene for Neon Snake: pre-rendered layers + draw passes.

Architecture: LAYER-CACHED COMPOSITOR (arena pick, 2026-12-21).
The whole static scene is pre-rendered once into named offscreen layers:

  * ``city_left`` / ``city_right``  -- wet street flanks (roofs, signs, props)
  * ``arena_floor``                 -- asphalt, grid seams, puddles, curbs
  * ``gantry``                      -- top steel truss HUD (static part)
  * ``fg_left`` / ``fg_right``      -- foreground sagging power cables

The renderer composites those layers in SPEC section 6 order and calls the
draw passes below for the dynamic content:

  2. dynamic puddle / neon glow layer   (shimmer, beacons, sign flicker)
  3. entities                          (glow pooling, canister, snake, cones)
  4. atmosphere                        (steam, corner cables, rain)
  5. gantry HUD blit                   (static)

Per-frame entity geometry comes from :meth:`Scene.sync`, which derives the
snake topology from the live :class:`~neon_snake.core.Game`.

Every random source is a ``random.Random(<fixed seed>)`` created in this
module; the global ``random`` module is never touched, so two runs produce
byte-identical frames. All grid geometry comes from the repo's ``Layout``.
"""

from __future__ import annotations

import math
import random

import pygame

from .theme import (
    AMBER,
    ASPHALT_BASE,
    ASPHALT_DARK,
    ASPHALT_LIGHT,
    ASPHALT_SEAM_HI,
    ASPHALT_SEAM_LO,
    BEACON_RED,
    BLACK_CABLE,
    CONCRETE,
    HAZARD_YELLOW,
    NEON_CYAN,
    NEON_GREEN,
    NEON_PINK,
    PINK_GLASS,
    PLASMA_CORE,
    PLASMA_CORE_DIM,
    PLASMA_GLASS,
    PLASMA_HI,
    RAIN_COLOR,
    RUST,
    STEEL,
    STEEL_DARK,
    STEEL_EDGE,
    STEEL_HI,
    STEEL_MID,
    STEAM_COLOR,
)

# Fixed seeds -- every decorative randomness source hangs off these.
# (The palette lives in theme.py now: one source of truth, SPEC §7.)
SEED_SCENE = 20261221


def _mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _scale_color(c, k):
    return (max(0, min(255, int(c[0] * k))),
            max(0, min(255, int(c[1] * k))),
            max(0, min(255, int(c[2] * k))))


# --------------------------------------------------------------------------
# Small sprite builders (opaque additive / per-pixel-alpha).
# NOTE: pygame's BLEND_RGB_ADD ignores source alpha, so additive sprites are
# built as opaque surfaces whose RGB is already premultiplied by intensity.
# --------------------------------------------------------------------------
def radial_add(size, color, falloff=2.0, peak=1.0):
    """Opaque radial glow sprite for additive (BLEND_RGB_ADD) blits."""
    buf = bytearray(size * size * 3)
    c = (size - 1) / 2.0
    r = size / 2.0
    cr, cg, cb = color
    for y in range(size):
        dy = y - c
        dy2 = dy * dy
        row = y * size
        for x in range(size):
            dx = x - c
            d = math.sqrt(dx * dx + dy2) / r
            if d < 1.0:
                v = (1.0 - d) ** falloff * peak
                i = (row + x) * 3
                buf[i] = int(cr * v)
                buf[i + 1] = int(cg * v)
                buf[i + 2] = int(cb * v)
    return pygame.image.frombytes(bytes(buf), (size, size), "RGB").convert()


def radial_alpha(size, color, falloff=2.0, peak_a=255):
    """Per-pixel-alpha radial sprite for normal (alpha) blending."""
    buf = bytearray(size * size * 4)
    c = (size - 1) / 2.0
    r = size / 2.0
    cr, cg, cb = color
    for y in range(size):
        dy = y - c
        dy2 = dy * dy
        row = y * size
        for x in range(size):
            dx = x - c
            d = math.sqrt(dx * dx + dy2) / r
            if d < 1.0:
                a = int(peak_a * (1.0 - d) ** falloff)
                i = (row + x) * 4
                buf[i] = cr
                buf[i + 1] = cg
                buf[i + 2] = cb
                buf[i + 3] = a
    return pygame.image.frombytes(bytes(buf), (size, size), "RGBA")


def smear_add(w, h, color, peak=1.0, fx=2.0, fy=1.4):
    """Soft vertical reflection smear (opaque, additive)."""
    buf = bytearray(w * h * 3)
    cx = (w - 1) / 2.0
    cy = (h - 1) / 2.0
    cr, cg, cb = color
    for y in range(h):
        ny = abs(y - cy) / (h / 2.0)
        fyv = max(0.0, 1.0 - ny) ** fy
        row = y * w
        for x in range(w):
            nx = abs(x - cx) / (w / 2.0)
            v = max(0.0, 1.0 - nx) ** fx * fyv * peak
            i = (row + x) * 3
            buf[i] = int(cr * v)
            buf[i + 1] = int(cg * v)
            buf[i + 2] = int(cb * v)
    return pygame.image.frombytes(bytes(buf), (w, h), "RGB").convert()


def cone_add(length, half_angle, color, peak=1.0):
    """Headlight light-cone sprite: apex at left edge, pointing +x."""
    h = int(2.0 * length * math.tan(half_angle)) + 6
    w = length + 4
    buf = bytearray(w * h * 3)
    cy = (h - 1) / 2.0
    apex_x = 2.0
    cr, cg, cb = color
    for y in range(h):
        dy = y - cy
        row = y * w
        for x in range(w):
            dx = x - apex_x
            if dx <= 0.5:
                continue
            dist = math.hypot(dx, dy)
            if dist > length:
                continue
            ang = math.atan2(abs(dy), dx)
            if ang > half_angle:
                continue
            d = dist / length
            fall = max(0.0, 1.0 - d) ** 1.5
            ang_fall = max(0.0, 1.0 - (ang / half_angle) ** 2)
            v = fall * ang_fall * peak
            # soft fade right at the apex so the lamp housing stays readable
            v *= min(1.0, dx / 6.0)
            i = (row + x) * 3
            buf[i] = int(cr * v)
            buf[i + 1] = int(cg * v)
            buf[i + 2] = int(cb * v)
    return pygame.image.frombytes(bytes(buf), (w, h), "RGB").convert()


def grain_tile(rng, size=192):
    """Low-alpha noise tile (dark + light speckle) for wet asphalt grain."""
    buf = bytearray(size * size * 4)
    for i in range(size * size):
        r = rng.random()
        if r < 0.52:
            col = (10, 13, 16)
            a = rng.randint(6, 15)
        else:
            col = (48, 56, 64)
            a = rng.randint(5, 13)
        if rng.random() < 0.05:
            col = (72, 82, 92)
            a = rng.randint(12, 20)
        o = i * 4
        buf[o] = col[0]
        buf[o + 1] = col[1]
        buf[o + 2] = col[2]
        buf[o + 3] = a
    return pygame.image.frombytes(bytes(buf), (size, size), "RGBA")


def stripe_tile(period=20, yellow_w=10):
    """Seamless 45-degree hazard stripe tile (opaque)."""
    tile = pygame.Surface((period, period))
    for y in range(period):
        for x in range(period):
            if (x + y) % period < yellow_w:
                tile.set_at((x, y), HAZARD_YELLOW)
            else:
                tile.set_at((x, y), (0x14, 0x18, 0x1C))
    return tile


def _rounded_ring_points(rect, radius, step=6):
    """Sample points around a rounded-rect perimeter (for wear chips)."""
    x, y, w, h = rect
    pts = []
    # top edge
    for px in range(x + radius, x + w - radius, step):
        pts.append((px, y))
    # top-right corner
    for a in range(0, 91, 12):
        rad = math.radians(a)
        pts.append((x + w - radius + int(radius * math.sin(rad)),
                    y + radius - int(radius * math.cos(rad))))
    # right edge
    for py in range(y + radius, y + h - radius, step):
        pts.append((x + w, py))
    # bottom-right corner
    for a in range(0, 91, 12):
        rad = math.radians(a)
        pts.append((x + w - radius + int(radius * math.cos(rad)),
                    y + h - radius + int(radius * math.sin(rad))))
    # bottom edge
    for px in range(x + w - radius, x + radius, -step):
        pts.append((px, y + h))
    # bottom-left corner
    for a in range(0, 91, 12):
        rad = math.radians(a)
        pts.append((x + radius - int(radius * math.sin(rad)),
                    y + h - radius + int(radius * math.cos(rad))))
    # left edge
    for py in range(y + h - radius, y + radius, -step):
        pts.append((x, py))
    # top-left corner
    for a in range(0, 91, 12):
        rad = math.radians(a)
        pts.append((x + radius - int(radius * math.cos(rad)),
                    y + radius - int(radius * math.sin(rad))))
    return pts


def _catenary(p0, p1, sag, samples=18):
    """Quadratic-bezier sag between two points, control pulled toward sag."""
    mx = (p0[0] + p1[0]) / 2.0
    my = (p0[1] + p1[1]) / 2.0
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    length = math.hypot(dx, dy) or 1.0
    # perpendicular forced downward (+y) so positive sag = gravity droop
    nx, ny = -dy / length, dx / length
    if ny < 0:
        nx, ny = -nx, -ny
    cx = mx + nx * sag
    cy = my + ny * sag
    pts = []
    for i in range(samples + 1):
        t = i / samples
        u = 1.0 - t
        pts.append((u * u * p0[0] + 2 * u * t * cx + t * t * p1[0],
                    u * u * p0[1] + 2 * u * t * cy + t * t * p1[1]))
    return pts


def _draw_cable(surf, p0, p1, sag, width=3, color=BLACK_CABLE, hi=(0x27, 0x2D, 0x34)):
    pts = _catenary(p0, p1, sag)
    pygame.draw.lines(surf, color, False, pts, width)
    hi_pts = [(x, y - 1) for (x, y) in pts]
    pygame.draw.lines(surf, hi, False, hi_pts, 1)
    # anchor insulators
    for (ax, ay) in (p0, p1):
        pygame.draw.rect(surf, (0x17, 0x1C, 0x21), pygame.Rect(ax - 2, ay - 3, 5, 7),
                         border_radius=1)


# --------------------------------------------------------------------------
# Layer builders
# --------------------------------------------------------------------------
def _build_flank_base(surf, rng, road_x0, road_x1, mirror):
    """Wet street base. mirror=False: buildings | road | sidewalk (left strip).
    mirror=True: sidewalk | road | buildings (right strip)."""
    w, h = surf.get_size()
    surf.fill((0x0E, 0x13, 0x17))
    if not mirror:
        bld_x0, bld_x1 = 0, road_x0 - 2
        sw_x0, sw_x1 = road_x1, w
        curb_x = road_x1
        shadow_x = road_x0
    else:
        bld_x0, bld_x1 = road_x1 + 2, w
        sw_x0, sw_x1 = 0, road_x0
        curb_x = road_x0
        shadow_x = road_x1
    pygame.draw.rect(surf, (0x11, 0x17, 0x1C), pygame.Rect(bld_x0, 0, bld_x1 - bld_x0, h))
    pygame.draw.rect(surf, (0x0C, 0x11, 0x16), pygame.Rect(road_x0, 0, road_x1 - road_x0, h))
    pygame.draw.rect(surf, (0x14, 0x1B, 0x21), pygame.Rect(sw_x0, 0, sw_x1 - sw_x0, h))
    # curb line between road and sidewalk + building-edge shadow onto road
    pygame.draw.line(surf, (0x1E, 0x26, 0x2C), (curb_x, 0), (curb_x, h), 2)
    pygame.draw.line(surf, (0x09, 0x0D, 0x11), (shadow_x, 0), (shadow_x, h), 3)
    # wet sheen streaks on road
    for _ in range(26):
        y = rng.randint(0, h - 40)
        x = rng.randint(road_x0 + 4, road_x1 - 20)
        ln = rng.randint(18, 60)
        pygame.draw.line(surf, (0x19, 0x22, 0x29), (x, y), (x + rng.randint(-3, 3), y + ln), 2)
    # vertical wet sheen down the road centre (rain-slicked street)
    rcx = (road_x0 + road_x1) // 2
    for (frac, peak, y0) in ((0.55, 0.09, 0.12), (0.35, 0.07, 0.52)):
        band = smear_add(int(h * frac), 46, (120, 150, 170), peak=peak,
                         fx=2.2, fy=1.1)
        band = pygame.transform.rotate(band, 90)
        surf.blit(band, (rcx - band.get_width() // 2, int(h * y0)),
                  special_flags=pygame.BLEND_RGB_ADD)
    # grain over everything
    _tile_grain(surf, rng)


def _tile_grain(surf, rng, tile=None, variants=None):
    w, h = surf.get_size()
    if tile is None:
        tile = grain_tile(rng)
    if variants is None:
        variants = [tile,
                    pygame.transform.flip(tile, True, False),
                    pygame.transform.flip(tile, False, True),
                    pygame.transform.flip(tile, True, True)]
    ts = tile.get_width()
    for ty in range(0, h, ts):
        for tx in range(0, w, ts):
            surf.blit(variants[rng.randrange(4)], (tx, ty))


def _roof_block(surf, rng, rect, base, corrugate=True):
    x, y, w, h = rect
    pygame.draw.rect(surf, base, rect)
    if corrugate:
        for cx in range(x + 4, x + w - 2, 7):
            pygame.draw.line(surf, _mix(base, (0x00, 0x00, 0x00), 0.50), (cx, y + 3), (cx, y + h - 3), 1)
            pygame.draw.line(surf, _mix(base, (0xFF, 0xFF, 0xFF), 0.10), (cx + 1, y + 3), (cx + 1, y + h - 3), 1)
    # parapet edge
    pygame.draw.rect(surf, _mix(base, (0xFF, 0xFF, 0xFF), 0.10), rect, 2, border_radius=3)
    pygame.draw.rect(surf, _mix(base, (0x00, 0x00, 0x00), 0.45),
                     pygame.Rect(x + 2, y + 2, w - 4, h - 4), 1, border_radius=2)
    # rust patches
    for _ in range(rng.randint(3, 6)):
        rw = rng.randint(18, 44)
        rh = rng.randint(12, 24)
        rx = rng.randint(x + 6, max(x + 7, x + w - rw - 6))
        ry = rng.randint(y + 6, max(y + 7, y + h - rh - 6))
        patch = pygame.Surface((rw, rh), pygame.SRCALPHA)
        pygame.draw.ellipse(patch, RUST + (rng.randint(70, 120),), (0, 0, rw, rh))
        pygame.draw.ellipse(patch, _mix(RUST, (0x00, 0x00, 0x00), 0.4) + (rng.randint(55, 95),),
                            (rw // 4, rh // 4, rw // 2, rh // 2))
        surf.blit(patch, (rx, ry))
    # grime streaks running down from the parapet
    for _ in range(rng.randint(3, 5)):
        sx2 = rng.randint(x + 8, x + w - 8)
        ln = rng.randint(12, 34)
        pygame.draw.line(surf, _mix(RUST, (0x00, 0x00, 0x00), 0.55),
                         (sx2, y + 4), (sx2 + rng.randint(-2, 2), y + 4 + ln), 2)
    # edge pipes
    if rng.random() < 0.7:
        px = x + w - 5
        pygame.draw.line(surf, (0x20, 0x26, 0x2C), (px, y + 6), (px, y + h - 6), 3)
        pygame.draw.line(surf, (0x2C, 0x34, 0x3B), (px - 1, y + 6), (px - 1, y + h - 6), 1)


def _hvac(surf, rng, cx, cy, size=28):
    rect = pygame.Rect(cx - size // 2, cy - size // 2, size, size)
    pygame.draw.rect(surf, (0x1D, 0x23, 0x29), rect, border_radius=3)
    pygame.draw.rect(surf, (0x2A, 0x31, 0x38), rect, 2, border_radius=3)
    fan_r = size // 2 - 5
    pygame.draw.circle(surf, (0x12, 0x17, 0x1B), (cx, cy), fan_r)
    for a in range(0, 360, 120):
        rad = math.radians(a + rng.randint(0, 30))
        pygame.draw.line(surf, (0x33, 0x3B, 0x42), (cx, cy),
                         (cx + int(fan_r * 0.85 * math.cos(rad)),
                          cy + int(fan_r * 0.85 * math.sin(rad))), 2)
    pygame.draw.circle(surf, (0x3A, 0x42, 0x49), (cx, cy), 2)
    # shadow
    pygame.draw.rect(surf, (0x0A, 0x0E, 0x12), pygame.Rect(rect.x + 2, rect.y + size, size - 2, 3))


def _dish(surf, rng, cx, cy, r=12):
    pygame.draw.circle(surf, (0x0A, 0x0E, 0x12), (cx + 2, cy + 2), r)  # shadow
    pygame.draw.circle(surf, (0x24, 0x2B, 0x31), (cx, cy), r)
    pygame.draw.circle(surf, (0x16, 0x1B, 0x20), (cx, cy), r - 3)
    pygame.draw.circle(surf, (0x2E, 0x36, 0x3D), (cx, cy), r - 3, 1)
    # strut + feed arm
    pygame.draw.line(surf, (0x33, 0x3B, 0x42), (cx, cy), (cx + r - 2, cy - r + 2), 2)
    pygame.draw.circle(surf, (0x3A, 0x42, 0x49), (cx + r - 2, cy - r + 2), 2)
    # mount
    pygame.draw.rect(surf, (0x1A, 0x20, 0x26), pygame.Rect(cx - 2, cy + r - 2, 4, 6))


def _antenna(surf, rng, base, tip, beacons, phase):
    pygame.draw.line(surf, (0x20, 0x27, 0x2D), base, tip, 2)
    pygame.draw.line(surf, (0x30, 0x38, 0x3F), (base[0] + 1, base[1]), (tip[0] + 1, tip[1]), 1)
    # cross arms
    mx, my = (base[0] + tip[0]) // 2, (base[1] + tip[1]) // 2
    pygame.draw.line(surf, (0x20, 0x27, 0x2D), (mx - 6, my + 3), (mx + 6, my - 3), 1)
    beacons.append({"pos": tip, "phase": phase})


def _sign(surf, rng, rect, color, glyphs=True, shimmers=None, flicker=False, mount=None):
    """Neon shop sign: dark panel, bright tube bar, glyph ticks, baked halo.

    mount='L'/'R' draws a steel bracket arm on the building side (the side the
    facade is on) so the sign reads as a blade sign cantilevered from the
    building edge over the street, per mockup. The arm is drawn first so the
    sign panel sits on its inner end.
    """
    x, y, w, h = rect
    if mount == "R":
        bx = x + w - 1
        pygame.draw.rect(surf, (0x23, 0x29, 0x2F), pygame.Rect(bx, y + h // 2 - 4, 11, 8))
        pygame.draw.rect(surf, (0x4A, 0x52, 0x5A), pygame.Rect(bx, y + h // 2 - 4, 11, 8), 1)
        pygame.draw.line(surf, (0x39, 0x40, 0x48), (bx + 9, y + h // 2 + 4), (bx + 3, y + h // 2 + 11), 2)
    elif mount == "L":
        bx = x - 10
        pygame.draw.rect(surf, (0x23, 0x29, 0x2F), pygame.Rect(bx, y + h // 2 - 4, 11, 8))
        pygame.draw.rect(surf, (0x4A, 0x52, 0x5A), pygame.Rect(bx, y + h // 2 - 4, 11, 8), 1)
        pygame.draw.line(surf, (0x39, 0x40, 0x48), (bx + 2, y + h // 2 + 4), (bx + 8, y + h // 2 + 11), 2)
    pygame.draw.rect(surf, (0x10, 0x14, 0x18), pygame.Rect(x - 2, y - 2, w + 4, h + 4), border_radius=2)
    pygame.draw.rect(surf, _mix(color, (0x00, 0x00, 0x00), 0.72), rect, 2, border_radius=2)
    # tube core
    if w >= h:
        pygame.draw.line(surf, color, (x + 3, y + h // 2), (x + w - 3, y + h // 2), 3)
    else:
        pygame.draw.line(surf, color, (x + w // 2, y + 3), (x + w // 2, y + h - 3), 3)
    if glyphs:
        n = max(2, (w if w >= h else h) // 12)
        for i in range(n):
            if rng.random() < 0.75:
                if w >= h:
                    gx = x + 4 + i * ((w - 8) / max(1, n - 1))
                    pygame.draw.line(surf, _mix(color, (0xFF, 0xFF, 0xFF), 0.5),
                                     (gx, y + h // 2 - 3), (gx, y + h // 2 + 3), 1)
                else:
                    gy = y + 4 + i * ((h - 8) / max(1, n - 1))
                    pygame.draw.line(surf, _mix(color, (0xFF, 0xFF, 0xFF), 0.5),
                                     (x + w // 2 - 3, gy), (x + w // 2 + 3, gy), 1)
    # baked soft halo (additive, static)
    halo = radial_add(max(w, h) + 34, color, falloff=2.4, peak=0.34)
    surf.blit(halo, (x + w // 2 - halo.get_width() // 2,
                     y + h // 2 - halo.get_height() // 2),
              special_flags=pygame.BLEND_RGB_ADD)
    # wider static light pool the sign casts onto street/sidewalk around it
    pool = radial_add(max(w, h) + 110, color, falloff=2.6, peak=0.11)
    surf.blit(pool, (x + w // 2 - pool.get_width() // 2,
                     y + h // 2 - pool.get_height() // 2),
              special_flags=pygame.BLEND_RGB_ADD)
    if shimmers is not None:
        shimmers.append({"pos": (x + w // 2, y + h // 2), "color": color,
                         "size": max(w, h) + 40, "phase": rng.random() * math.tau,
                         "speed": rng.uniform(0.5, 1.1), "flicker": flicker})


def _awning(surf, rng, rect, color_a):
    x, y, w, h = rect
    pygame.draw.rect(surf, (0x10, 0x14, 0x18), pygame.Rect(x - 1, y - 1, w + 2, h + 2))
    stripe = 6
    i = 0
    for sy in range(y, y + h, stripe):
        c = color_a if (i % 2 == 0) else _mix(color_a, (0x00, 0x00, 0x00), 0.62)
        pygame.draw.rect(surf, c, pygame.Rect(x, sy, w, min(stripe, y + h - sy)))
        i += 1
    pygame.draw.rect(surf, _mix(color_a, (0x00, 0x00, 0x00), 0.5), rect, 1)
    # shadow cast on street
    sh = pygame.Surface((w + 8, 10), pygame.SRCALPHA)
    pygame.draw.ellipse(sh, (0x00, 0x00, 0x00, 90), (0, 0, w + 8, 10))
    surf.blit(sh, (x - 4, y + h))


def _vehicle_sedan(surf, rng, rect, body, facing_up=True, taillights=True):
    x, y, w, h = rect
    pygame.draw.ellipse(surf, (0x08, 0x0B, 0x0E), pygame.Rect(x - 2, y + 3, w + 4, h))  # shadow
    pygame.draw.rect(surf, body, pygame.Rect(x, y, w, h), border_radius=7)
    pygame.draw.rect(surf, _mix(body, (0xFF, 0xFF, 0xFF), 0.14),
                     pygame.Rect(x + 2, y + 2, w - 4, h - 4), 1, border_radius=6)
    # glass
    pygame.draw.rect(surf, (0x10, 0x18, 0x20), pygame.Rect(x + 4, y + int(h * 0.22), w - 8, int(h * 0.2)), border_radius=3)
    pygame.draw.rect(surf, (0x10, 0x18, 0x20), pygame.Rect(x + 4, y + int(h * 0.62), w - 8, int(h * 0.16), ), border_radius=3)
    # roof highlight
    pygame.draw.line(surf, _mix(body, (0xFF, 0xFF, 0xFF), 0.2), (x + 5, y + h // 2), (x + w - 5, y + h // 2), 1)
    if taillights:
        ty = y + h - 4 if facing_up else y + 3
        for lx in (x + 5, x + w - 8):
            pygame.draw.rect(surf, BEACON_RED, pygame.Rect(lx, ty, 4, 3), border_radius=1)
            g = radial_add(18, BEACON_RED, falloff=2.0, peak=0.5)
            surf.blit(g, (lx + 2 - 9, ty + 1 - 9), special_flags=pygame.BLEND_RGB_ADD)


def _vehicle_pickup(surf, rng, rect):
    """Teal-and-white pickup, top-down, parked vertically."""
    x, y, w, h = rect
    teal = (0x1E, 0x6E, 0x76)
    white = (0xB9, 0xC4, 0xC8)
    pygame.draw.ellipse(surf, (0x08, 0x0B, 0x0E), pygame.Rect(x - 2, y + 3, w + 4, h))
    # bed (white) rear, cab (teal) front
    pygame.draw.rect(surf, white, pygame.Rect(x, y + int(h * 0.45), w, int(h * 0.55) - 2), border_radius=5)
    pygame.draw.rect(surf, teal, pygame.Rect(x, y, w, int(h * 0.48)), border_radius=6)
    pygame.draw.rect(surf, _mix(teal, (0xFF, 0xFF, 0xFF), 0.16),
                     pygame.Rect(x + 2, y + 2, w - 4, int(h * 0.44)), 1, border_radius=5)
    # windshield
    pygame.draw.rect(surf, (0x10, 0x18, 0x20), pygame.Rect(x + 4, y + int(h * 0.3), w - 8, int(h * 0.14)), border_radius=3)
    # bed detail lines
    for i in range(3):
        ly = y + int(h * 0.55) + 6 + i * 7
        if ly < y + h - 6:
            pygame.draw.line(surf, _mix(white, (0x00, 0x00, 0x00), 0.35), (x + 4, ly), (x + w - 4, ly), 1)
    # taillights at rear (bottom)
    for lx in (x + 4, x + w - 8):
        pygame.draw.rect(surf, BEACON_RED, pygame.Rect(lx, y + h - 6, 4, 3), border_radius=1)
        g = radial_add(18, BEACON_RED, falloff=2.0, peak=0.45)
        surf.blit(g, (lx + 2 - 9, y + h - 5 - 9), special_flags=pygame.BLEND_RGB_ADD)


def _vehicle_wedge(surf, rng, rect):
    """Wedge cyber-sedan: angular dark body, cyan accent strip, red tail."""
    x, y, w, h = rect
    cx = x + w // 2
    pygame.draw.ellipse(surf, (0x08, 0x0B, 0x0E), pygame.Rect(x - 3, y + 4, w + 6, h))
    body = [
        (cx, y),                    # nose (top)
        (x + w - 4, y + int(h * 0.30)),
        (x + w - 2, y + int(h * 0.78)),
        (x + w - 8, y + h),
        (x + 8, y + h),
        (x + 2, y + int(h * 0.78)),
        (x + 4, y + int(h * 0.30)),
    ]
    pygame.draw.polygon(surf, (0x1E, 0x24, 0x2A), body)
    pygame.draw.polygon(surf, (0x2C, 0x34, 0x3B), body, 2)
    # canopy glass
    pygame.draw.polygon(surf, (0x0E, 0x16, 0x1E),
                        [(cx, y + int(h * 0.24)), (x + w - 10, y + int(h * 0.46)),
                         (x + w - 12, y + int(h * 0.66)), (x + 12, y + int(h * 0.66)),
                         (x + 10, y + int(h * 0.46))])
    # cyan accent strip along the flank
    pygame.draw.line(surf, _mix(NEON_CYAN, (0x00, 0x00, 0x00), 0.35), (x + 5, y + int(h * 0.7)), (x + 5, y + h - 8), 2)
    pygame.draw.line(surf, _mix(NEON_CYAN, (0x00, 0x00, 0x00), 0.35), (x + w - 5, y + int(h * 0.7)), (x + w - 5, y + h - 8), 2)
    g = radial_add(30, NEON_CYAN, falloff=2.2, peak=0.22)
    surf.blit(g, (x - 6, y + h - 26), special_flags=pygame.BLEND_RGB_ADD)
    surf.blit(g, (x + w - 24, y + h - 26), special_flags=pygame.BLEND_RGB_ADD)
    # taillights (rear = bottom)
    for lx in (x + 9, x + w - 14):
        pygame.draw.rect(surf, BEACON_RED, pygame.Rect(lx, y + h - 5, 5, 3), border_radius=1)
        rg = radial_add(16, BEACON_RED, falloff=2.0, peak=0.5)
        surf.blit(rg, (lx + 2 - 8, y + h - 4 - 8), special_flags=pygame.BLEND_RGB_ADD)


def _vending(surf, rng, rect, color):
    x, y, w, h = rect
    pygame.draw.rect(surf, (0x12, 0x17, 0x1C), pygame.Rect(x - 2, y - 2, w + 4, h + 4), border_radius=2)
    pygame.draw.rect(surf, _mix(color, (0x00, 0x00, 0x00), 0.55), rect, border_radius=2)
    pygame.draw.rect(surf, _mix(color, (0x00, 0x00, 0x00), 0.25),
                     pygame.Rect(x + 3, y + 3, w - 6, h - 10), border_radius=2)
    # product rows
    for ry in range(y + 6, y + h - 10, 7):
        pygame.draw.line(surf, _mix(color, (0xFF, 0xFF, 0xFF), 0.35), (x + 5, ry), (x + w - 5, ry), 2)
    # slot
    pygame.draw.rect(surf, (0x0C, 0x10, 0x14), pygame.Rect(x + 4, y + h - 8, w - 8, 5), border_radius=1)
    halo = radial_add(max(w, h) + 30, color, falloff=2.4, peak=0.3)
    surf.blit(halo, (x + w // 2 - halo.get_width() // 2, y + h // 2 - halo.get_height() // 2),
              special_flags=pygame.BLEND_RGB_ADD)


def _stall_noodle(surf, rng, rect, beacons_out=None):
    """Warm-amber noodle stall with cafe tables on the sidewalk."""
    x, y, w, h = rect
    # warm glow pool on the pavement
    pool = radial_add(int(w * 2.4), AMBER, falloff=2.2, peak=0.30)
    surf.blit(pool, (x + w // 2 - pool.get_width() // 2, y + h // 2 - pool.get_height() // 2),
              special_flags=pygame.BLEND_RGB_ADD)
    # stall body
    pygame.draw.rect(surf, (0x24, 0x1D, 0x16), pygame.Rect(x, y, w, h), border_radius=3)
    pygame.draw.rect(surf, (0x3A, 0x2E, 0x20), pygame.Rect(x + 2, y + 2, w - 4, h - 4), 1, border_radius=2)
    # counter (amber lit)
    pygame.draw.rect(surf, _mix(AMBER, (0x00, 0x00, 0x00), 0.45),
                     pygame.Rect(x + 4, y + h - 12, w - 8, 8), border_radius=2)
    pygame.draw.line(surf, AMBER, (x + 5, y + h - 12), (x + w - 5, y + h - 12), 1)
    # slatted stall front (sprites graft: reads as a stall, not a box)
    for k in range(3):
        slat_x = x + 4 + k * 8
        pygame.draw.rect(surf, _mix(AMBER, (0x1A, 0x12, 0x0A), 0.45 + 0.12 * k),
                         pygame.Rect(slat_x, y + 20, 5, h - 34), border_radius=1)
        pygame.draw.line(surf, _mix(AMBER, (0x00, 0x00, 0x00), 0.65),
                         (slat_x, y + 20), (slat_x, y + h - 14), 1)
    # canopy stripes (amber/dark)
    for i, sx in enumerate(range(x + 2, x + w - 2, 8)):
        c = _mix(AMBER, (0x00, 0x00, 0x00), 0.35) if i % 2 == 0 else (0x1C, 0x16, 0x10)
        pygame.draw.rect(surf, c, pygame.Rect(sx, y + 2, 8, 6))
    # lanterns
    for lx in range(x + 8, x + w - 4, 14):
        pygame.draw.circle(surf, AMBER, (lx, y + 12), 2)
        g = radial_add(14, AMBER, falloff=2.0, peak=0.55)
        surf.blit(g, (lx - 7, y + 5), special_flags=pygame.BLEND_RGB_ADD)
    # steam grate beside stall
    gx, gy = x - 14, y + h - 18
    pygame.draw.rect(surf, (0x10, 0x15, 0x19), pygame.Rect(gx, gy, 10, 16), border_radius=2)
    for i in range(4):
        pygame.draw.line(surf, (0x24, 0x2B, 0x31), (gx + 2, gy + 3 + i * 3), (gx + 8, gy + 3 + i * 3), 1)
    # cafe tables + chairs
    for (tx, ty) in [(x + w // 2, y - 16), (x + w // 2, y + h + 16)]:
        pygame.draw.circle(surf, (0x0A, 0x0E, 0x12), (tx + 1, ty + 2), 9)
        pygame.draw.circle(surf, (0x2A, 0x24, 0x1C), (tx, ty), 9)
        pygame.draw.circle(surf, _mix(AMBER, (0x00, 0x00, 0x00), 0.55), (tx, ty), 9, 1)
        pygame.draw.circle(surf, (0x1A, 0x16, 0x10), (tx, ty), 3)
        for ang in (30, 150, 270):
            rad = math.radians(ang)
            cxp = tx + int(13 * math.cos(rad))
            cyp = ty + int(13 * math.sin(rad))
            pygame.draw.circle(surf, (0x22, 0x28, 0x2E), (cxp, cyp), 3)


def _dumpster(surf, rng, rect):
    x, y, w, h = rect
    pygame.draw.rect(surf, (0x0A, 0x0E, 0x12), pygame.Rect(x + 2, y + 3, w, h))
    pygame.draw.rect(surf, (0x22, 0x2C, 0x27), pygame.Rect(x, y, w, h), border_radius=2)
    pygame.draw.rect(surf, (0x38, 0x44, 0x3C), pygame.Rect(x + 2, y + 2, w - 4, h - 4), 1, border_radius=2)
    # lid seam + handles read as a dumpster from above
    pygame.draw.line(surf, (0x10, 0x16, 0x12), (x + w // 2, y + 2), (x + w // 2, y + h - 2), 2)
    pygame.draw.rect(surf, (0x44, 0x50, 0x48), pygame.Rect(x + 4, y + h // 2 - 1, 6, 3), border_radius=1)
    pygame.draw.rect(surf, (0x44, 0x50, 0x48), pygame.Rect(x + w - 10, y + h // 2 - 1, 6, 3), border_radius=1)
    # rust streak
    pygame.draw.rect(surf, _mix(RUST, (0x22, 0x2C, 0x27), 0.4), pygame.Rect(x + 4, y + h - 6, 8, 4))


def _crates(surf, rng, x, y, n=3):
    for i in range(n):
        s = rng.randint(10, 15)
        cx = x + rng.randint(-4, 14)
        cy = y + rng.randint(-4, 14)
        c = (0x33, 0x2C, 0x22) if rng.random() < 0.5 else (0x26, 0x2C, 0x33)
        pygame.draw.rect(surf, _mix(c, (0x00, 0x00, 0x00), 0.5), pygame.Rect(cx + 1, cy + 2, s, s))
        pygame.draw.rect(surf, c, pygame.Rect(cx, cy, s, s))
        pygame.draw.rect(surf, _mix(c, (0xFF, 0xFF, 0xFF), 0.12), pygame.Rect(cx, cy, s, s), 1)
        pygame.draw.line(surf, _mix(c, (0x00, 0x00, 0x00), 0.4), (cx, cy), (cx + s, cy + s), 1)


def _cone(surf, rng, x, y):
    # top-down traffic cone: shadow, amber body, white bands, dark tip
    pygame.draw.ellipse(surf, (0x0A, 0x0E, 0x12), pygame.Rect(x - 6, y + 3, 14, 6))
    pygame.draw.circle(surf, _mix(AMBER, (0x00, 0x00, 0x00), 0.15), (x, y), 6)
    pygame.draw.circle(surf, (0xE4, 0xEA, 0xEE), (x, y), 6, 1)
    pygame.draw.circle(surf, (0xE4, 0xEA, 0xEE), (x, y), 4, 1)
    pygame.draw.circle(surf, _mix(AMBER, (0x00, 0x00, 0x00), 0.5), (x, y), 2)


def _road_details(surf, rng, road_x0, road_x1, h, sign_colors):
    # faded center dashes
    cx = (road_x0 + road_x1) // 2
    for y in range(20, h - 20, 56):
        pygame.draw.line(surf, (0x24, 0x2A, 0x28), (cx, y), (cx, y + 22), 3)
    # manhole
    mh = (cx - 4, 540)
    pygame.draw.circle(surf, (0x0A, 0x0E, 0x12), (mh[0] + 1, mh[1] + 2), 13)
    pygame.draw.circle(surf, (0x1A, 0x20, 0x26), mh, 13)
    pygame.draw.circle(surf, (0x24, 0x2B, 0x31), mh, 13, 2)
    pygame.draw.circle(surf, (0x12, 0x17, 0x1C), mh, 8)
    for a in range(0, 360, 45):
        rad = math.radians(a)
        pygame.draw.line(surf, (0x20, 0x27, 0x2D),
                         (mh[0] + int(4 * math.cos(rad)), mh[1] + int(4 * math.sin(rad))),
                         (mh[0] + int(11 * math.cos(rad)), mh[1] + int(11 * math.sin(rad))), 1)
    # storm grate at curb
    gx = road_x1 - 8
    pygame.draw.rect(surf, (0x0A, 0x0E, 0x12), pygame.Rect(gx, 700, 7, 34), border_radius=1)
    for i in range(6):
        pygame.draw.line(surf, (0x1E, 0x25, 0x2B), (gx + 1, 703 + i * 5), (gx + 6, 703 + i * 5), 1)
    # wet puddles with baked sign reflections
    for (px, py, pw, ph, col) in [
        (road_x0 + 24, 380, 46, 22, sign_colors[0]),
        (road_x1 - 40, 830, 40, 18, sign_colors[1]),
    ]:
        pud = pygame.Surface((pw + 8, ph + 8), pygame.SRCALPHA)
        pygame.draw.ellipse(pud, (0x09, 0x0E, 0x12, 190), (0, 4, pw, ph))
        pygame.draw.ellipse(pud, (0x09, 0x0E, 0x12, 150), (6, 0, pw - 10, ph - 4))
        surf.blit(pud, (px - 4, py - 4))
        sm = smear_add(pw // 2, ph + 10, col, peak=0.30)
        surf.blit(sm, (px + pw // 2 - sm.get_width() // 2, py - 4),
                  special_flags=pygame.BLEND_RGB_ADD)
        pygame.draw.ellipse(surf, (0x1C, 0x24, 0x2A), pygame.Rect(px, py, pw, ph), 1)


def _build_city_left(rng, lay):
    """Left flank: 288px wide, full height under the HUD."""
    w, h = lay.off_x, lay.board_h
    surf = pygame.Surface((w, h)).convert()
    road_x0, road_x1 = 166, 234
    _build_flank_base(surf, rng, road_x0, road_x1, mirror=False)

    beacons = []
    shimmers = []
    sign_colors = [NEON_PINK, NEON_CYAN]

    # roof blocks
    _roof_block(surf, rng, pygame.Rect(8, 36, 158, 260), (0x15, 0x1B, 0x21))
    _roof_block(surf, rng, pygame.Rect(8, 336, 158, 280), (0x17, 0x1C, 0x20))
    _roof_block(surf, rng, pygame.Rect(8, 656, 158, 240), (0x14, 0x1A, 0x20))
    _roof_block(surf, rng, pygame.Rect(8, 916, 120, 72), (0x16, 0x1B, 0x1F))

    _hvac(surf, rng, 110, 140, 26)
    _hvac(surf, rng, 90, 520, 30)
    _hvac(surf, rng, 70, 780, 26)
    _dish(surf, rng, 36, 210, 10)
    _dish(surf, rng, 56, 430, 13)
    _antenna(surf, rng, (140, 96), (120, 56), beacons, 0.0)
    _antenna(surf, rng, (60, 700), (96, 664), beacons, 2.1)

    # alley props
    _dumpster(surf, rng, pygame.Rect(56, 300, 46, 24))
    _crates(surf, rng, 116, 626, 3)
    _crates(surf, rng, 30, 902, 2)

    _awning(surf, rng, pygame.Rect(138, 240, 30, 48), NEON_PINK)
    _awning(surf, rng, pygame.Rect(140, 690, 28, 42), NEON_CYAN)
    _awning(surf, rng, pygame.Rect(140, 830, 28, 44), AMBER)

    # street
    _road_details(surf, rng, road_x0, road_x1, h, sign_colors)
    # shop signs: blade signs cantilevered from the facade over the street,
    # drawn after the road markings so the overhead signs sit on top.
    _sign(surf, rng, pygame.Rect(150, 372, 14, 52), NEON_PINK, shimmers=shimmers)
    _sign(surf, rng, pygame.Rect(164, 470, 56, 16), NEON_CYAN, shimmers=shimmers, flicker=True, mount="L")
    _sign(surf, rng, pygame.Rect(148, 560, 14, 30), AMBER, glyphs=False, shimmers=shimmers)
    _sign(surf, rng, pygame.Rect(140, 120, 16, 40), NEON_CYAN, shimmers=shimmers)
    _vehicle_sedan(surf, rng, pygame.Rect(174, 92, 32, 88), (0x1A, 0x20, 0x26), facing_up=True)
    _vehicle_pickup(surf, rng, pygame.Rect(178, 842, 34, 104))

    # sidewalk: noodle stall, vending, cones
    _stall_noodle(surf, rng, pygame.Rect(240, 688, 30, 60))
    _vending(surf, rng, pygame.Rect(242, 470, 18, 38), NEON_PINK)
    _cone(surf, rng, 250, 800)
    _cone(surf, rng, 262, 828)
    # sidewalk wet sheen
    for _ in range(10):
        sy = rng.randint(0, h - 30)
        pygame.draw.line(surf, (0x1B, 0x23, 0x29), (road_x1 + rng.randint(4, 40), sy),
                         (road_x1 + rng.randint(4, 40), sy + rng.randint(12, 34)), 1)

    return surf, beacons, shimmers


def _build_city_right(rng, lay):
    """Right flank: mirrored street layout, different props."""
    w, h = lay.off_x, lay.board_h  # same 288 width
    surf = pygame.Surface((w, h)).convert()
    # zones mirrored: sidewalk at local x 0..54 (board side), road 54..122, buildings 122..288
    road_x0, road_x1 = 54, 122
    _build_flank_base(surf, rng, road_x0, road_x1, mirror=True)

    beacons = []
    shimmers = []
    sign_colors = [NEON_CYAN, NEON_PINK]

    _roof_block(surf, rng, pygame.Rect(126, 40, 154, 260), (0x16, 0x1B, 0x20))
    _roof_block(surf, rng, pygame.Rect(126, 340, 154, 260), (0x14, 0x1A, 0x20))
    _roof_block(surf, rng, pygame.Rect(126, 640, 154, 260), (0x17, 0x1C, 0x21))
    _roof_block(surf, rng, pygame.Rect(160, 920, 120, 72), (0x15, 0x1A, 0x1F))

    _hvac(surf, rng, 200, 150, 28)
    _hvac(surf, rng, 220, 760, 26)
    _hvac(surf, rng, 170, 470, 24)
    _dish(surf, rng, 230, 430, 12)
    _dish(surf, rng, 156, 120, 10)
    _antenna(surf, rng, (200, 110), (232, 66), beacons, 1.3)
    _antenna(surf, rng, (170, 860), (146, 812), beacons, 3.4)

    _dumpster(surf, rng, pygame.Rect(180, 306, 46, 24))
    _crates(surf, rng, 140, 610, 3)
    _crates(surf, rng, 220, 908, 2)

    _awning(surf, rng, pygame.Rect(112, 252, 30, 48), NEON_CYAN)
    _awning(surf, rng, pygame.Rect(112, 760, 28, 42), NEON_PINK)
    _awning(surf, rng, pygame.Rect(112, 880, 28, 44), AMBER)

    # street (mirrored road details)
    _road_details_mirrored(surf, rng, road_x0, road_x1, h, sign_colors)
    # shop signs: blade signs cantilevered from the facade over the street,
    # drawn after the road markings so the overhead signs sit on top.
    _sign(surf, rng, pygame.Rect(124, 180, 14, 48), NEON_PINK, shimmers=shimmers)
    _sign(surf, rng, pygame.Rect(68, 420, 56, 18), NEON_CYAN, shimmers=shimmers, mount="R")
    _sign(surf, rng, pygame.Rect(124, 700, 14, 28), AMBER, glyphs=False, shimmers=shimmers)
    _sign(surf, rng, pygame.Rect(124, 560, 14, 36), NEON_PINK, shimmers=shimmers, flicker=True)
    _vehicle_sedan(surf, rng, pygame.Rect(66, 122, 32, 88), (0x18, 0x1E, 0x24), facing_up=False)
    _vehicle_wedge(surf, rng, pygame.Rect(62, 848, 42, 100))

    # sidewalk props (board side, local x 0..54)
    _vending(surf, rng, pygame.Rect(14, 300, 18, 38), NEON_PINK)
    _vending(surf, rng, pygame.Rect(14, 610, 18, 38), NEON_CYAN)
    _cone(surf, rng, 30, 812)
    _cone(surf, rng, 20, 838)
    _crates(surf, rng, 24, 180, 2)
    for _ in range(10):
        sy = rng.randint(0, h - 30)
        pygame.draw.line(surf, (0x1B, 0x23, 0x29), (rng.randint(6, 44), sy),
                         (rng.randint(6, 44), sy + rng.randint(12, 34)), 1)

    return surf, beacons, shimmers


def _road_details_mirrored(surf, rng, road_x0, road_x1, h, sign_colors):
    cx = (road_x0 + road_x1) // 2
    for y in range(30, h - 20, 56):
        pygame.draw.line(surf, (0x24, 0x2A, 0x28), (cx, y), (cx, y + 22), 3)
    mh = (cx + 2, 470)
    pygame.draw.circle(surf, (0x0A, 0x0E, 0x12), (mh[0] + 1, mh[1] + 2), 12)
    pygame.draw.circle(surf, (0x1A, 0x20, 0x26), mh, 12)
    pygame.draw.circle(surf, (0x24, 0x2B, 0x31), mh, 12, 2)
    pygame.draw.circle(surf, (0x12, 0x17, 0x1C), mh, 7)
    gx = road_x0 + 1
    pygame.draw.rect(surf, (0x0A, 0x0E, 0x12), pygame.Rect(gx, 560, 7, 34), border_radius=1)
    for i in range(6):
        pygame.draw.line(surf, (0x1E, 0x25, 0x2B), (gx + 1, 563 + i * 5), (gx + 6, 563 + i * 5), 1)
    for (px, py, pw, ph, col) in [
        (road_x0 + 6, 320, 40, 20, sign_colors[0]),
        (road_x1 - 46, 760, 40, 18, sign_colors[1]),
    ]:
        pud = pygame.Surface((pw + 8, ph + 8), pygame.SRCALPHA)
        pygame.draw.ellipse(pud, (0x09, 0x0E, 0x12, 190), (0, 4, pw, ph))
        pygame.draw.ellipse(pud, (0x09, 0x0E, 0x12, 150), (6, 0, pw - 10, ph - 4))
        surf.blit(pud, (px - 4, py - 4))
        sm = smear_add(pw // 2, ph + 10, col, peak=0.30)
        surf.blit(sm, (px + pw // 2 - sm.get_width() // 2, py - 4),
                  special_flags=pygame.BLEND_RGB_ADD)
        pygame.draw.ellipse(surf, (0x1C, 0x24, 0x2A), pygame.Rect(px, py, pw, ph), 1)


def _build_gantry(rng, lay):
    """Top steel truss girder HUD, 1920 x hud_h, static.

    Layout (left to right): CCTV cam, amber status lights, hanging
    cables, stencil + chevrons (center), cables, cyan status lights,
    CCTV cam. SCORE/BEST text is drawn live by the renderer between the
    lights and the stencil; the returned anchors mark those blocks.
    """
    w = lay.off_x * 2 + lay.board_w  # 1920
    h = lay.hud_h
    surf = pygame.Surface((w, h)).convert()

    # base vertical steel gradient
    def _base_at(y):
        t = y / (h - 1)
        if t < 0.5:
            return _mix((0x20, 0x25, 0x2B), STEEL, t / 0.5)
        return _mix(STEEL, (0x18, 0x1C, 0x21), (t - 0.5) / 0.5)

    for y in range(h):
        pygame.draw.line(surf, _base_at(y), (0, y), (w, y), 1)

    # flanges
    pygame.draw.rect(surf, STEEL_DARK, pygame.Rect(0, 0, w, 8))
    pygame.draw.rect(surf, (0x17, 0x1B, 0x20), pygame.Rect(0, h - 8, w, 8))
    pygame.draw.line(surf, STEEL_EDGE, (0, 8), (w, 8), 1)
    pygame.draw.line(surf, STEEL_EDGE, (0, h - 9), (w, h - 9), 1)
    pygame.draw.line(surf, (0x3A, 0x42, 0x49), (0, 1), (w, 1), 1)

    # truss: posts + X braces
    panel = 160
    for px in range(0, w + 1, panel):
        pygame.draw.rect(surf, (0x26, 0x2C, 0x33), pygame.Rect(px - 2, 8, 5, h - 16))
        pygame.draw.line(surf, (0x34, 0x3C, 0x44), (px - 2, 8), (px - 2, h - 8), 1)
    for px in range(0, w, panel):
        pygame.draw.line(surf, (0x22, 0x28, 0x2F), (px, 10), (px + panel, h - 10), 3)
        pygame.draw.line(surf, (0x22, 0x28, 0x2F), (px + panel, 10), (px, h - 10), 3)
        pygame.draw.line(surf, (0x2E, 0x35, 0x3D), (px, 11), (px + panel, h - 9), 1)

    # rivets along flanges
    for rx in range(12, w, 24):
        for ry in (4, h - 5):
            pygame.draw.circle(surf, (0x14, 0x18, 0x1C), (rx + 1, ry + 1), 2)
            pygame.draw.circle(surf, STEEL_HI, (rx, ry), 2)
    # post rivets
    for px in range(0, w + 1, panel):
        for ry in (16, h // 2, h - 17):
            pygame.draw.circle(surf, (0x14, 0x18, 0x1C), (px + 1, ry + 1), 2)
            pygame.draw.circle(surf, (0x3E, 0x46, 0x4E), (px, ry), 2)

    # weathering: rust streaks + scratches
    for _ in range(46):
        rx = rng.randint(4, w - 8)
        rw = rng.randint(2, 5)
        rh = rng.randint(8, 26)
        a = rng.uniform(0.18, 0.38)
        col = _mix(_base_at(9), RUST, a)
        pygame.draw.rect(surf, col, pygame.Rect(rx, 9, rw, rh))
    for _ in range(18):
        rx = rng.randint(4, w - 30)
        ry = rng.randint(12, h - 14)
        col = _mix(_base_at(ry), (0x55, 0x5D, 0x66), rng.uniform(0.10, 0.2))
        pygame.draw.line(surf, col, (rx, ry), (rx + rng.randint(8, 26), ry + rng.randint(-2, 2)), 1)

    # hanging black power cables (kept clear of the text blocks)
    _draw_cable(surf, (300, 7), (520, 7), 22, width=3)
    _draw_cable(surf, (700, 7), (860, 7), 18, width=2)
    _draw_cable(surf, (1080, 7), (1300, 7), 20, width=3)
    _draw_cable(surf, (1400, 7), (1580, 7), 22, width=2)

    # corner CCTV cameras under the beam (bright housing: legible at a glance)
    led_positions = []
    for (cx, flip) in ((40, 1), (w - 40, -1)):
        pygame.draw.rect(surf, (0x14, 0x18, 0x1D), pygame.Rect(cx - 2, 8, 5, 16))  # mount
        body = pygame.Rect(cx - 14, 24, 28, 13)
        pygame.draw.rect(surf, (0x2C, 0x34, 0x3C), body, border_radius=3)
        pygame.draw.rect(surf, (0x4A, 0x54, 0x5E), body, 1, border_radius=3)
        pygame.draw.line(surf, (0x5A, 0x64, 0x6E), (body.x + 4, body.y + 2),
                         (body.right - 4, body.y + 2), 1)  # top highlight
        lx = cx + 10 * flip
        pygame.draw.circle(surf, (0x0D, 0x10, 0x13), (lx, 30), 4)
        pygame.draw.circle(surf, (0x2A, 0x32, 0x3A), (lx, 30), 4, 1)
        pygame.draw.circle(surf, (0x6F, 0xD8, 0xE8), (lx + flip, 29), 1)  # lens glint
        pygame.draw.rect(surf, (0x1A, 0x20, 0x26), pygame.Rect(cx - 14, 37, 28, 3))  # hood
        led = (cx - 10 * flip, 26)
        led_positions.append(led)
        pygame.draw.circle(surf, BEACON_RED, led, 2)  # record dot (blink: draw_gantry_leds)

    # recessed status lights: amber (left) / cyan (right)
    for i, lx in enumerate((84, 106, 128)):
        _status_light(surf, lx, h // 2, AMBER, 0.5 + i * 0.12)
    for i, rx in enumerate((w - 84, w - 106, w - 128)):
        _status_light(surf, rx, h // 2, NEON_CYAN, 0.5 + i * 0.12)

    # Japanese stencil marking (center), weathered
    stencil_font = pygame.font.SysFont("msgothic", 26, bold=True)
    st = stencil_font.render("スネーク", True, (0x78, 0x82, 0x8A)).convert_alpha()
    for _ in range(46):  # weathered stencil: chip a few pixels
        px = rng.randrange(st.get_width())
        py = rng.randrange(st.get_height())
        if st.get_at((px, py)).a > 0:
            st.set_at((px, py), (0, 0, 0, 0))
    st_x = w // 2 - st.get_width() // 2
    surf.blit(st, (st_x, 22))
    # small hazard chevrons flanking the stencil
    for sgn, cx0 in ((-1, st_x - 34), (1, st_x + st.get_width() + 18)):
        for k in range(2):
            bx = cx0 + k * 9 * sgn
            pygame.draw.lines(surf, (0x6E, 0x59, 0x22), False,
                              [(bx, 26), (bx + 6 * sgn, 34), (bx, 42)], 2)

    # SCORE / BEST text is NOT baked: the score changes live, so the
    # renderer draws it each frame between the status lights and the
    # centre stencil. These x anchors keep the blocks clear of both.
    return surf, led_positions, (170, w - 170)


def _status_light(surf, x, y, color, peak):
    pygame.draw.circle(surf, (0x12, 0x16, 0x1A), (x, y), 6)   # recess
    pygame.draw.circle(surf, (0x0C, 0x10, 0x13), (x, y), 6, 1)
    pygame.draw.circle(surf, _scale_color(color, 0.55), (x, y), 3)
    pygame.draw.circle(surf, color, (x, y), 2)
    halo = radial_add(30, color, falloff=2.2, peak=peak)
    surf.blit(halo, (x - 15, y - 15), special_flags=pygame.BLEND_RGB_ADD)


def _build_arena(rng, lay):
    """Wet-asphalt arena: board_w x board_h surface (board-local coords)."""
    bw, bh = lay.board_w, lay.board_h
    cell = lay.cell
    surf = pygame.Surface((bw, bh)).convert()

    # base asphalt + vertical tonal gradient
    surf.fill(ASPHALT_BASE)
    for y in range(bh):
        t = y / (bh - 1)
        c = _mix(ASPHALT_DARK, ASPHALT_LIGHT, 0.35 + 0.4 * math.sin(math.pi * t))
        # keep it subtle: blend only 30% toward the gradient color
        c = _mix(ASPHALT_BASE, c, 0.68)
        pygame.draw.line(surf, c, (0, y), (bw, y), 1)

    # large soft center lightening + corner vignette
    _gs = int(bw * 0.9)
    center_glow = pygame.transform.smoothscale(
        radial_alpha(_gs // 2, (48, 58, 68), falloff=1.6, peak_a=88), (_gs, _gs))
    surf.blit(center_glow, (bw // 2 - center_glow.get_width() // 2,
                            bh // 2 - center_glow.get_height() // 2))
    vg = radial_alpha(420, (0x0A, 0x0E, 0x12), falloff=1.7, peak_a=90)
    for (vx, vy) in ((0, 0), (bw, 0), (0, bh), (bw, bh)):
        surf.blit(vg, (vx - 210, vy - 210))

    # grain
    _tile_grain(surf, rng)

    # broad wet sheen bands (static base; the animated shimmer pass is the
    # atmosphere unit) — cool grey smears, low peak so gameplay stays crisp
    for (sx, sy, sw_, sh_, rot, col) in (
            (160, 140, 540, 84, -7, (150, 172, 188)),
            (620, 500, 640, 96, 5, (132, 162, 182)),
            (280, 790, 500, 76, -4, (140, 166, 184)),
            (860, 180, 420, 64, 8, (128, 156, 176)),
            (120, 520, 380, 60, -6, (124, 152, 172))):
        band = smear_add(sw_, sh_, col, peak=0.11, fx=2.6, fy=1.2)
        band = pygame.transform.rotate(band, rot)
        surf.blit(band, (sx, sy), special_flags=pygame.BLEND_RGB_ADD)

    # thin specular glints: wet asphalt catches point light sources
    glints = pygame.Surface((bw, bh))
    glints.fill((0, 0, 0))
    for _ in range(16):
        gx2 = rng.randint(40, bw - 60)
        gy2 = rng.randint(40, bh - 60)
        ln = rng.randint(14, 42)
        ang = rng.uniform(-0.5, 0.5) + (0 if rng.random() < 0.5 else math.pi / 2)
        pygame.draw.line(glints, (30, 38, 44), (gx2, gy2),
                         (gx2 + int(ln * math.cos(ang)),
                          gy2 + int(ln * math.sin(ang))), 1)
    surf.blit(glints, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    # oil stains / worn patches
    stain = pygame.Surface((220, 140), pygame.SRCALPHA)
    pygame.draw.ellipse(stain, (0x0E, 0x13, 0x17, 95), (0, 20, 160, 100))
    pygame.draw.ellipse(stain, (0x0E, 0x13, 0x17, 80), (60, 0, 150, 90))
    worn = pygame.Surface((180, 120), pygame.SRCALPHA)
    pygame.draw.ellipse(worn, (0x23, 0x2A, 0x30, 60), (10, 10, 150, 90))
    for (px, py) in [(180, 220), (980, 160), (520, 760), (1120, 620), (300, 560)]:
        surf.blit(stain, (px, py))
    for (px, py) in [(700, 300), (1050, 820), (420, 120)]:
        surf.blit(worn, (px, py))

    # grid seams matching the exact game grid (subtle, low contrast;
    # alpha raised from the prototype's 26/30 so the grid reads on camera)
    seams = pygame.Surface((bw, bh), pygame.SRCALPHA)
    for gx in range(bw // cell + 1):
        x = gx * cell
        pygame.draw.line(seams, ASPHALT_SEAM_HI + (110,), (x, 0), (x, bh), 1)
        pygame.draw.line(seams, ASPHALT_SEAM_LO + (95,), (x + 1, 0), (x + 1, bh), 1)
    for gy in range(bh // cell + 1):
        y = gy * cell
        pygame.draw.line(seams, ASPHALT_SEAM_HI + (110,), (0, y), (bw, y), 1)
        pygame.draw.line(seams, ASPHALT_SEAM_LO + (95,), (0, y + 1), (bw, y + 1), 1)
    surf.blit(seams, (0, 0))

    # hairline cracks
    cracks = pygame.Surface((bw, bh), pygame.SRCALPHA)
    for _ in range(6):
        cx = rng.randint(80, bw - 80)
        cy = rng.randint(80, bh - 80)
        ang = rng.uniform(0, math.tau)
        pts = [(cx, cy)]
        for _ in range(rng.randint(4, 7)):
            ang += rng.uniform(-0.9, 0.9)
            step = rng.randint(24, 64)
            cx += int(step * math.cos(ang))
            cy += int(step * math.sin(ang))
            cx = max(20, min(bw - 20, cx))
            cy = max(20, min(bh - 20, cy))
            pts.append((cx, cy))
        pygame.draw.lines(cracks, (0x0C, 0x11, 0x14, 132), False, pts, 1)
        if rng.random() < 0.6 and len(pts) > 3:
            i = rng.randint(1, len(pts) - 2)
            bx, by = pts[i]
            bang = ang + rng.uniform(0.8, 2.2) * rng.choice((1, -1))
            pygame.draw.lines(cracks, (0x0C, 0x11, 0x14, 108), False,
                              [(bx, by), (bx + int(30 * math.cos(bang)),
                                        by + int(30 * math.sin(bang)))], 1)
    surf.blit(cracks, (0, 0))

    # faded corner lane markings
    marks = pygame.Surface((bw, bh), pygame.SRCALPHA)
    inset = 46
    for (ox, oy, sx, sy) in ((inset, inset, 1, 1), (bw - inset, inset, -1, 1),
                             (inset, bh - inset, 1, -1), (bw - inset, bh - inset, -1, -1)):
        for k in range(4):
            d = 16 + k * 13
            x1 = ox + sx * d
            y1 = oy
            x2 = ox
            y2 = oy + sy * d
            jx = rng.randint(-2, 2)
            pygame.draw.line(marks, HAZARD_YELLOW + (40,), (x1 + jx, y1), (x1 + jx, y1 + sy * 12), 3)
            pygame.draw.line(marks, HAZARD_YELLOW + (40,), (x2, y2 + jx), (x2 + sx * 12, y2 + jx), 3)

    surf.blit(marks, (0, 0))

    # manholes
    for (mx, my, mr) in ((210, 300, 22), (1090, 760, 20), (830, 170, 18)):
        pygame.draw.circle(surf, (0x0A, 0x0E, 0x12), (mx + 2, my + 2), mr)
        pygame.draw.circle(surf, (0x18, 0x1E, 0x24), (mx, my), mr)
        pygame.draw.circle(surf, (0x2A, 0x31, 0x38), (mx, my), mr, 3)
        pygame.draw.circle(surf, (0x12, 0x17, 0x1C), (mx, my), mr - 6)
        pygame.draw.circle(surf, (0x20, 0x27, 0x2D), (mx, my), mr - 6, 1)
        for a in range(0, 360, 30):
            rad = math.radians(a)
            pygame.draw.line(surf, (0x1E, 0x25, 0x2B),
                             (mx + int((mr - 12) * math.cos(rad)), my + int((mr - 12) * math.sin(rad))),
                             (mx + int((mr - 2) * math.cos(rad)), my + int((mr - 2) * math.sin(rad))), 1)
        # highlight arc
        pygame.draw.arc(surf, (0x33, 0x3B, 0x42),
                        pygame.Rect(mx - mr + 2, my - mr + 2, 2 * mr - 4, 2 * mr - 4),
                        math.pi * 0.2, math.pi * 0.8, 2)

    # recessed storm grates near the edges
    for (gx, gy, gw, gh, horiz) in [(300, 40, 36, 16, True), (900, 40, 36, 16, True),
                                    (500, bh - 56, 36, 16, True), (1040, bh - 56, 36, 16, True),
                                    (40, 500, 16, 36, False), (bw - 56, 350, 16, 36, False)]:
        pygame.draw.rect(surf, (0x0C, 0x11, 0x15), pygame.Rect(gx, gy, gw, gh), border_radius=2)
        pygame.draw.rect(surf, (0x1F, 0x26, 0x2C), pygame.Rect(gx, gy, gw, gh), 1, border_radius=2)
        n = (gw if horiz else gh) // 6
        for i in range(n):
            if horiz:
                pygame.draw.line(surf, (0x26, 0x2E, 0x34), (gx + 3 + i * 6, gy + 3),
                                 (gx + 3 + i * 6, gy + gh - 3), 2)
            else:
                pygame.draw.line(surf, (0x26, 0x2E, 0x34), (gx + 3, gy + 3 + i * 6),
                                 (gx + gw - 3, gy + 3 + i * 6), 2)

    # rain puddles (glossy dark) with baked faint neon tints
    puddles = _puddle_shapes(rng, lay)
    for p in puddles:
        _draw_puddle(surf, rng, p)

    # border: hazard stripe ring + concrete curb lip + worn yellow paint
    _draw_arena_border(surf, rng, bw, bh)

    return surf, puddles


def _puddle_shapes(rng, lay):
    """Seeded puddle list, kept out of the dead-center readability zone."""
    bw, bh = lay.board_w, lay.board_h
    out = []
    attempts = 0
    while len(out) < 9 and attempts < 400:
        attempts += 1
        w = rng.randint(56, 120)
        h = rng.randint(26, 48)
        x = rng.randint(60, bw - 60 - w)
        y = rng.randint(60, bh - 60 - h)
        cxp, cyp = x + w // 2, y + h // 2
        # keep away from the dead-center readability zone
        if abs(cxp - bw / 2) < 180 and abs(cyp - bh / 2) < 140:
            continue
        col = rng.choice([NEON_CYAN, NEON_GREEN, NEON_PINK, AMBER])
        out.append({"x": x, "y": y, "w": w, "h": h, "color": col})
    # per-puddle animation params (deterministic)
    for i, p in enumerate(out):
        p["phase"] = rng.uniform(0, math.tau)
        p["speed"] = rng.uniform(0.6, 1.4)
        p["dx"] = rng.uniform(-2.0, 2.0)
    return out


def _draw_puddle(surf, rng, p):
    x, y, w, h = p["x"], p["y"], p["w"], p["h"]
    pud = pygame.Surface((w + 16, h + 16), pygame.SRCALPHA)
    # irregular blob: main ellipse + satellites
    pygame.draw.ellipse(pud, (0x0A, 0x10, 0x14, 165), (4, 6, w, h))
    pygame.draw.ellipse(pud, (0x0A, 0x10, 0x14, 130),
                        (2 + rng.randint(0, 8), 2 + rng.randint(0, 6), int(w * 0.6), int(h * 0.7)))
    pygame.draw.ellipse(pud, (0x0A, 0x10, 0x14, 130),
                        (w - int(w * 0.5) + rng.randint(0, 8), h - int(h * 0.6),
                         int(w * 0.55), int(h * 0.8)))
    surf.blit(pud, (x - 8, y - 8))
    # glossy rim (top-left lighter edge)
    pygame.draw.ellipse(surf, (0x22, 0x2A, 0x31), pygame.Rect(x, y, w, h), 1)
    pygame.draw.arc(surf, (0x2C, 0x35, 0x3C), pygame.Rect(x - 1, y - 1, w + 2, h + 2),
                    math.pi * 0.15, math.pi * 0.75, 1)
    # baked faint neon reflection tint (dynamic shimmer adds the live layer)
    sm = smear_add(max(10, w // 2), h + 12, p["color"], peak=0.16)
    surf.blit(sm, (x + w // 2 - sm.get_width() // 2, y - 6),
              special_flags=pygame.BLEND_RGB_ADD)


def _draw_arena_border(surf, rng, bw, bh):
    # --- hazard stripe ring (inset 10..24), rounded outer corners ---
    ring = pygame.Surface((bw, bh), pygame.SRCALPHA)
    tile = stripe_tile(20, 10)
    for ty in range(0, bh, 20):
        for tx in range(0, bw, 20):
            ring.blit(tile, (tx, ty))
    erase = (0, 0, 0, 0)
    # inner hole (playfield side)
    pygame.draw.rect(ring, erase, pygame.Rect(24, 24, bw - 48, bh - 48), border_radius=12)
    # outer 10px border strip (reserved for the concrete lip)
    pygame.draw.rect(ring, erase, pygame.Rect(0, 0, bw, 10))
    pygame.draw.rect(ring, erase, pygame.Rect(0, bh - 10, bw, 10))
    pygame.draw.rect(ring, erase, pygame.Rect(0, 0, 10, bh))
    pygame.draw.rect(ring, erase, pygame.Rect(bw - 10, 0, 10, bh))
    # round the outer corners: erase wedge outside the r=12 arc at inset 10
    r = 12
    corners = [(10, 10, 1, 1), (bw - 10, 10, -1, 1), (10, bh - 10, 1, -1), (bw - 10, bh - 10, -1, -1)]
    for (ox, oy, sx, sy) in corners:
        ccx, ccy = ox + sx * r, oy + sy * r
        arc_pts = []
        for a in range(0, 91, 10):
            rad = math.radians(a)
            # arc facing the corner: from (ox, oy+sy*r) to (ox+sx*r, oy)
            px = ccx - sx * r * math.cos(rad)
            py = ccy - sy * r * math.sin(rad)
            arc_pts.append((px, py))
        poly = [(ox, oy)] + arc_pts
        pygame.draw.polygon(ring, erase, poly)
    # weather the ring: scuffs + paint chips
    wear = pygame.Surface((bw, bh), pygame.SRCALPHA)
    for _ in range(120):
        # pick a point along the ring band
        side = rng.randrange(4)
        if side == 0:
            px, py = rng.randint(0, bw), rng.randint(10, 24)
        elif side == 1:
            px, py = rng.randint(0, bw), rng.randint(bh - 24, bh - 10)
        elif side == 2:
            px, py = rng.randint(10, 24), rng.randint(0, bh)
        else:
            px, py = rng.randint(bw - 24, bw - 10), rng.randint(0, bh)
        s = rng.randint(3, 9)
        if rng.random() < 0.55:
            pygame.draw.ellipse(wear, (0x00, 0x00, 0x00, rng.randint(30, 60)),
                                pygame.Rect(px, py, s, s))
        else:
            pygame.draw.ellipse(wear, ASPHALT_BASE + (rng.randint(90, 150),),
                                pygame.Rect(px, py, s, max(2, s - 2)))
    ring.blit(wear, (0, 0))
    surf.blit(ring, (0, 0))

    # --- concrete curb lip (outermost 9px, rounded corners) ---
    pygame.draw.rect(surf, CONCRETE, pygame.Rect(1, 1, bw - 2, bh - 2), width=9, border_radius=17)
    # lip weathering: chips + rust + inner shadow line
    lip_pts = _rounded_ring_points(pygame.Rect(5, 5, bw - 10, bh - 10), 14, step=10)
    for (px, py) in lip_pts:
        if rng.random() < 0.16:
            s = rng.randint(2, 5)
            c = rng.choice([_mix(CONCRETE, (0x00, 0x00, 0x00), 0.5),
                            _mix(CONCRETE, RUST, 0.4),
                            _mix(CONCRETE, (0xFF, 0xFF, 0xFF), 0.10)])
            pygame.draw.rect(surf, c, pygame.Rect(px - s // 2, py - s // 2, s, s))
    pygame.draw.rect(surf, _mix(CONCRETE, (0x00, 0x00, 0x00), 0.45),
                     pygame.Rect(10, 10, bw - 20, bh - 20), 1, border_radius=12)
    pygame.draw.rect(surf, _mix(CONCRETE, (0xFF, 0xFF, 0xFF), 0.12),
                     pygame.Rect(1, 1, bw - 2, bh - 2), 1, border_radius=17)

    # --- worn yellow inner paint line (inset ~26, broken dashes) ---
    pygame.draw.rect(surf, _mix(HAZARD_YELLOW, ASPHALT_BASE, 0.45),
                     pygame.Rect(26, 26, bw - 52, bh - 52), width=3, border_radius=10)
    paint_pts = _rounded_ring_points(pygame.Rect(27, 27, bw - 54, bh - 54), 10, step=5)
    for (px, py) in paint_pts:
        if rng.random() < 0.42:
            s = rng.randint(2, 6)
            pygame.draw.rect(surf, ASPHALT_BASE, pygame.Rect(px - s // 2, py - s // 2, s, s))
        elif rng.random() < 0.12:
            pygame.draw.rect(surf, _mix(HAZARD_YELLOW, (0x00, 0x00, 0x00), 0.55),
                             pygame.Rect(px - 1, py - 1, 3, 3))


def _build_foreground(rng, lay):
    """Foreground sagging power cables crossing the outer corners (per strip)."""
    w, h = lay.off_x, lay.board_h
    strips = []
    for side in ("left", "right"):
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        if side == "left":
            # top-left corner: two cables crossing diagonally (sag toward street)
            _draw_cable(surf, (0, 96), (128, 0), 20, width=3)
            _draw_cable(surf, (0, 152), (196, 0), 14, width=2)
            # bottom-left corner (bulge upward so the cable stays on-strip)
            _draw_cable(surf, (0, h - 130), (140, h - 1), -16, width=3)
            _draw_cable(surf, (0, h - 74), (86, h - 1), -10, width=2)
            # sagging cable across the street
            _draw_cable(surf, (166, 296), (w - 2, 336), 18, width=2)
            _draw_cable(surf, (166, 640), (w - 2, 600), 16, width=2)
        else:
            _draw_cable(surf, (w, 96), (w - 128, 0), 20, width=3)
            _draw_cable(surf, (w, 152), (w - 196, 0), 14, width=2)
            _draw_cable(surf, (w, h - 130), (w - 140, h - 1), -16, width=3)
            _draw_cable(surf, (w, h - 74), (w - 86, h - 1), -10, width=2)
            _draw_cable(surf, (122, 320), (2, 356), 16, width=2)
            _draw_cable(surf, (122, 660), (2, 700), 14, width=2)
        strips.append(surf)
    return strips


# --------------------------------------------------------------------------
# Dynamic (per-frame) drawing -- entities, light pooling, atmosphere.
# --------------------------------------------------------------------------
def cell_center(lay, gx, gy):
    return (lay.off_x + gx * lay.cell + lay.cell // 2,
            lay.off_y + gy * lay.cell + lay.cell // 2)


class Scene:
    """Cached static layers, sprite bank and scene data.

    Entity geometry is derived from the live game by :meth:`sync`; call it
    before the entity draw passes.
    """

    def __init__(self, lay):
        self.lay = lay
        rng = random.Random(SEED_SCENE)
        self.rng = rng

        # static layers
        self.city_left, beacons_l, shimmers_l = _build_city_left(rng, lay)
        self.city_right, beacons_r, shimmers_r = _build_city_right(rng, lay)
        # left-strip records are local to the strip (x in [0, off_x));
        # right-strip records are local to the right strip. Convert both to
        # window coordinates here so the dynamic passes stay dumb.
        ox, oy = lay.off_x, lay.off_y
        rx0 = ox + lay.board_w
        self.beacons = [{"pos": (b["pos"][0], oy + b["pos"][1]), "phase": b["phase"]}
                        for b in beacons_l]
        self.beacons += [{"pos": (rx0 + b["pos"][0], oy + b["pos"][1]), "phase": b["phase"]}
                         for b in beacons_r]
        self.shimmers = [{"pos": (s["pos"][0], oy + s["pos"][1]), "color": s["color"],
                          "size": s["size"], "phase": s["phase"], "speed": s["speed"],
                          "flicker": s["flicker"]} for s in shimmers_l]
        self.shimmers += [{"pos": (rx0 + s["pos"][0], oy + s["pos"][1]), "color": s["color"],
                           "size": s["size"], "phase": s["phase"], "speed": s["speed"],
                           "flicker": s["flicker"]} for s in shimmers_r]

        self.arena_floor, self.puddles = _build_arena(rng, lay)
        self.gantry, self.led_positions, (self.hud_score_x, self.hud_best_x) = (
            _build_gantry(rng, lay)
        )
        self.fg_left, self.fg_right = _build_foreground(rng, lay)

        # rain overlay (reused each frame)
        self.rain_overlay = pygame.Surface((lay.off_x * 2 + lay.board_w,
                                            lay.off_y + lay.board_h), pygame.SRCALPHA)
        self.rain_drops = []
        rr = random.Random(SEED_SCENE + 77)
        W = lay.off_x * 2 + lay.board_w
        H = lay.off_y + lay.board_h
        for _ in range(110):
            self.rain_drops.append({
                "x0": rr.uniform(-30, W + 30),
                "y0": rr.uniform(-30, H + 30),
                "speed": rr.uniform(430, 780),
                "len": rr.uniform(16, 30),
                "alpha": rr.randint(30, 54),
            })

        # steam wisps near the bottom corners
        self.steam = []
        sr = random.Random(SEED_SCENE + 131)
        vents = [(lay.off_x + 24, lay.off_y + lay.board_h - 26),
                 (lay.off_x + lay.board_w - 24, lay.off_y + lay.board_h - 26),
                 (110, lay.off_y + lay.board_h - 34),
                 (lay.off_x + lay.board_w + 150, lay.off_y + lay.board_h - 34)]
        for vi, (vx, vy) in enumerate(vents):
            for k in range(3):
                self.steam.append({
                    "x": vx + sr.randint(-14, 14),
                    "y": vy + sr.randint(-6, 6),
                    "speed": sr.uniform(0.22, 0.42),
                    "phase": sr.uniform(0, 1),
                    "wobble": sr.uniform(4, 10),
                    "alpha": sr.randint(52, 92),
                    "rise": sr.uniform(56, 86),
                })

        # sprite bank (built once)
        self._build_sprites(rng)

    # -- live entity geometry ------------------------------------------------
    def sync(self, game) -> None:
        """Derive per-frame entity geometry from the live game state.

        The renderer calls this before the entity draw passes. ``segments``
        encodes the topology the conduit art needs (head / straight body /
        elbow / tail) plus the bellows ``joints`` between consecutive cells.
        """
        lay = self.lay
        cells = list(game.snake)
        self.snake_centers = [cell_center(lay, gx, gy) for (gx, gy) in cells]
        self.food_center = cell_center(lay, *game.food)
        n = len(cells)
        fx, fy = game.direction.delta
        segments = []
        for i in range(n):
            cx, cy = self.snake_centers[i]
            if i == 0:
                segments.append({"kind": "head", "c": (cx, cy), "f": (fx, fy)})
            elif i == n - 1:
                ax = cells[n - 2][0] - cells[n - 1][0]
                ay = cells[n - 2][1] - cells[n - 1][1]
                segments.append({"kind": "tail", "c": (cx, cy), "axis": (ax, ay)})
            else:
                dx = cells[i - 1][0] - cells[i][0]
                dy = cells[i - 1][1] - cells[i][1]
                ex = cells[i + 1][0] - cells[i][0]
                ey = cells[i + 1][1] - cells[i][1]
                if (dx, dy) == (-ex, -ey):
                    # straight link: arms point opposite ways
                    segments.append({"kind": "body", "c": (cx, cy), "axis": (dx, dy)})
                else:
                    # 90-degree turn: arms are perpendicular
                    segments.append({"kind": "elbow", "c": (cx, cy),
                                     "arm_a": (dx, dy), "arm_b": (ex, ey)})
        self.segments = segments
        # bellows joints between consecutive cells
        joints = []
        for i in range(n - 1):
            (x0, y0), (x1, y1) = self.snake_centers[i], self.snake_centers[i + 1]
            joints.append({"c": ((x0 + x1) // 2, (y0 + y1) // 2),
                           "axis": (x0 - x1, y0 - y1)})
        self.joints = joints

    def _build_sprites(self, rng):
        # glow pooling under snake segments (3 breathing levels)
        self.pool_colors = [(0x22, 0xE0, 0x8E), (0x18, 0xD8, 0xA0)]
        self.pool_levels = []
        for base in self.pool_colors:
            levels = []
            for k in (0.5, 0.75, 1.0):
                levels.append(radial_add(104, base, falloff=2.1, peak=0.5 * k))
            self.pool_levels.append(levels)
        # head glow (slightly brighter, white-cyan tint)
        self.head_glow_levels = [radial_add(124, (0x4E, 0xF0, 0xC8), falloff=2.0, peak=0.42 * k)
                                 for k in (0.6, 0.8, 1.0)]
        # tube glow over segments
        self.tube_glow_levels = [radial_add(64, (0x2A, 0xE8, 0x9A), falloff=2.2, peak=0.4 * k)
                                 for k in (0.6, 0.8, 1.0)]
        # headlight cones + lamp halos
        self.cone = cone_add(256, math.radians(10.0), (0xCF, 0xE9, 0xF2), peak=0.52)
        self.lamp_halo = radial_add(34, (0xDF, 0xF3, 0xFF), falloff=2.0, peak=0.6)
        self.marker_glow = radial_add(22, BEACON_RED, falloff=2.0, peak=0.5)
        # canister pulse levels
        self.canister_pool = [radial_add(170, NEON_PINK, falloff=2.1, peak=0.30 + 0.14 * i)
                              for i in range(4)]
        self.canister_core = [radial_add(72, (0xFF, 0x6A, 0xAA), falloff=2.0, peak=0.35 + 0.2 * i)
                              for i in range(4)]
        self.canister_glow = [radial_add(84, NEON_PINK, falloff=2.2, peak=0.30 + 0.16 * i)
                              for i in range(4)]
        # puddle shimmer smears per color x 3 levels
        self.smears = {}
        for col in (NEON_CYAN, NEON_GREEN, NEON_PINK, AMBER):
            self.smears[col] = [smear_add(34, 64, col, peak=0.20 + 0.13 * i) for i in range(3)]
        # sign shimmer glows per color x 3 levels
        self.sign_glow = {}
        for col in (NEON_CYAN, NEON_PINK, AMBER):
            self.sign_glow[col] = [radial_add(84, col, falloff=2.3, peak=0.16 + 0.12 * i)
                                   for i in range(3)]
        # beacon halos
        self.beacon_glow = [radial_add(30, (0xFF, 0x4A, 0x4A), falloff=2.0, peak=0.3 + 0.3 * i)
                            for i in range(3)]
        # steam puffs (3 grown sizes, per-pixel alpha)
        puff0 = radial_alpha(56, STEAM_COLOR, falloff=1.7, peak_a=185)
        self.steam_puffs = [puff0,
                            pygame.transform.smoothscale(puff0, (76, 76)),
                            pygame.transform.smoothscale(puff0, (98, 98))]
        # rain drop count etc. already prepared
        self._cone_cache = {}

    def cone_oriented(self, fx, fy):
        """Return (sprite, apex_offset) for a headlight cone facing (fx, fy).

        apex_offset is (dx, dy) from the sprite top-left to the cone apex.
        The base cone points +x with its apex at the left edge; variants are
        cached per cardinal direction. pygame rotate() sends +x -> up at 90,
        so the beam angle is quantised to the four cardinals.
        """
        key = (int(fx), int(fy))
        if key in self._cone_cache:
            return self._cone_cache[key]
        base = self.cone
        w, h = base.get_size()
        cy = (h - 1) / 2.0
        kx, ky = key
        if kx == 1 and ky == 0:
            ang = 0
        elif kx == 0 and ky == -1:
            ang = 90
        elif kx == -1 and ky == 0:
            ang = 180
        elif kx == 0 and ky == 1:
            ang = 270
        else:
            if abs(kx) >= abs(ky):
                ang = 0 if kx > 0 else 180
            else:
                ang = 90 if ky < 0 else 270
        spr = pygame.transform.rotate(base, ang) if ang else base
        if ang == 0:
            off = (2, int(cy))
        elif ang == 90:
            off = (int(cy), w - 3)
        elif ang == 180:
            off = (w - 3, int(cy))
        else:
            off = (int(cy), 2)
        result = (spr, off)
        self._cone_cache[key] = result
        return result


# --------------------------------------------------------------------------
# Per-frame draw passes (called by the renderer in SPEC §7 layer order).
# --------------------------------------------------------------------------
def _level(t):
    """Map 0..1 phase to a 0..2 sprite level index."""
    return max(0, min(2, int(t * 3)))


def draw_dynamic_light(screen, sc, elapsed):
    """Spec section 6 layer 2: dynamic puddle / neon glow layer."""
    # puddle neon reflection shimmer
    for p in sc.puddles:
        ph = elapsed * p["speed"] + p["phase"]
        t = 0.5 + 0.5 * math.sin(ph * math.tau * 0.5)
        lv = _level(t)
        smear = sc.smears[p["color"]][lv]
        dx = p["dx"] * math.sin(ph * math.tau * 0.33)
        wx = sc.lay.off_x + p["x"] + p["w"] // 2 - smear.get_width() // 2 + int(dx)
        wy = sc.lay.off_y + p["y"] - 6
        screen.blit(smear, (wx, wy), special_flags=pygame.BLEND_RGB_ADD)

    # shop-sign shimmer / flicker
    for s in sc.shimmers:
        ph = elapsed * s["speed"] + s["phase"]
        t = 0.5 + 0.5 * math.sin(ph * math.tau * 0.6)
        if s["flicker"]:
            t *= 0.55 + 0.45 * math.sin(ph * math.tau * 2.7) ** 2
        lv = _level(max(0.0, min(1.0, t)))
        glow = sc.sign_glow[s["color"]][lv]
        screen.blit(glow, (s["pos"][0] - glow.get_width() // 2,
                           s["pos"][1] - glow.get_height() // 2),
                    special_flags=pygame.BLEND_RGB_ADD)

    # antenna beacons (blink) + CCTV LEDs
    for b in sc.beacons:
        t = 0.5 + 0.5 * math.sin(elapsed * math.tau * 0.8 + b["phase"])
        bx, by = b["pos"]
        if t > 0.72:
            pygame.draw.circle(screen, (0xFF, 0x5A, 0x5A), (bx, by), 3)
            g = sc.beacon_glow[2]
            screen.blit(g, (bx - 15, by - 15), special_flags=pygame.BLEND_RGB_ADD)
        elif t > 0.4:
            pygame.draw.circle(screen, (0xC2, 0x2A, 0x2A), (bx, by), 2)
        else:
            pygame.draw.circle(screen, (0x6E, 0x18, 0x18), (bx, by), 2)
    # (CCTV LED blink drawn after the opaque gantry blit: draw_gantry_leds)


def draw_glow_pooling(screen, sc, elapsed):
    """Diffused cyan-green glow pooling on the pavement under segments."""
    breath = 0.5 + 0.5 * math.sin(elapsed * math.tau * 0.7)
    for i, seg in enumerate(sc.segments):
        cx, cy = seg["c"]
        if seg["kind"] == "head":
            levels = sc.head_glow_levels
            spr = levels[_level(breath)]
        else:
            phase = elapsed * 0.9 + i * 0.37
            t = 0.5 + 0.5 * math.sin(phase * math.tau * 0.5)
            spr = sc.pool_levels[i % len(sc.pool_levels)][_level(t)]
        screen.blit(spr, (cx - spr.get_width() // 2, cy - spr.get_height() // 2),
                    special_flags=pygame.BLEND_RGB_ADD)


def draw_headlight_cones(screen, sc, elapsed):
    """Additive forward light cones from the dual headlights."""
    head = sc.segments[0]
    cx, cy = head["c"]
    fx, fy = head["f"]
    px, py = -fy, fx
    spr, (adx, ady) = sc.cone_oriented(fx, fy)
    for sgn in (-1, 1):
        lx = cx + fx * 20 + px * 8 * sgn
        ly = cy + fy * 20 + py * 8 * sgn
        # apex exactly on the lamp; beam extends along the facing direction
        screen.blit(spr, (int(lx) - adx, int(ly) - ady),
                    special_flags=pygame.BLEND_RGB_ADD)
        halo = sc.lamp_halo
        screen.blit(halo, (int(lx) - halo.get_width() // 2,
                           int(ly) - halo.get_height() // 2),
                    special_flags=pygame.BLEND_RGB_ADD)


def draw_canister(screen, sc, elapsed):
    """Hot-pink street-tech energy canister with pulse + specular pool."""
    cx, cy = sc.food_center
    # pulse: tuned so elapsed=0.37 lands mid-pulse (lv 2 of 0..3)
    pulse = 0.5 + 0.5 * math.sin(math.tau * 1.2 * elapsed + 0.25)
    lv = max(0, min(3, int(pulse * 4)))

    # vivid pink specular pool beneath
    pool = sc.canister_pool[lv]
    screen.blit(pool, (cx - pool.get_width() // 2, cy - pool.get_height() // 2 + 6),
                special_flags=pygame.BLEND_RGB_ADD)
    core_pool = sc.canister_core[lv]
    screen.blit(core_pool, (cx - core_pool.get_width() // 2, cy - core_pool.get_height() // 2 + 4),
                special_flags=pygame.BLEND_RGB_ADD)

    # grounding shadow (sits below the canister so the pink pool stays vivid)
    sh = pygame.Surface((52, 18), pygame.SRCALPHA)
    pygame.draw.ellipse(sh, (0x08, 0x0B, 0x0E, 90), (0, 0, 52, 18))
    screen.blit(sh, (cx - 26, cy + 2))

    # metallic end caps
    cap_l = pygame.Rect(cx - 26, cy - 12, 10, 24)
    cap_r = pygame.Rect(cx + 16, cy - 12, 10, 24)
    for cap in (cap_l, cap_r):
        pygame.draw.rect(screen, (0x3A, 0x41, 0x48), cap, border_radius=3)
        pygame.draw.rect(screen, (0x56, 0x5E, 0x66),
                         pygame.Rect(cap.x + 1, cap.y + 1, cap.w - 2, cap.h - 2), 1, border_radius=3)
        pygame.draw.line(screen, (0x22, 0x28, 0x2E), (cap.x + 3, cap.y + 5), (cap.x + cap.w - 3, cap.y + 5), 1)
        pygame.draw.line(screen, (0x22, 0x28, 0x2E), (cap.x + 3, cap.y + cap.h - 6), (cap.x + cap.w - 3, cap.y + cap.h - 6), 1)

    # glowing body
    body = pygame.Rect(cx - 18, cy - 10, 36, 20)
    pygame.draw.rect(screen, PINK_GLASS, body, border_radius=8)
    core_col = _mix((0xB2, 0x1F, 0x60), NEON_PINK, 0.35 + 0.65 * pulse)
    pygame.draw.rect(screen, core_col, pygame.Rect(cx - 14, cy - 7, 28, 14), border_radius=6)
    hi_col = _mix((0x8A, 0x30, 0x58), (0xFF, 0xC2, 0xDC), 0.3 + 0.7 * pulse)
    pygame.draw.rect(screen, hi_col, pygame.Rect(cx - 9, cy - 3, 18, 5), border_radius=2)
    pygame.draw.rect(screen, _mix(NEON_PINK, (0x00, 0x00, 0x00), 0.35), body, 1, border_radius=8)
    # energy glint
    screen.set_at((cx - 4, cy - 6), (0xEA, 0xFB, 0xFF))
    screen.set_at((cx + 3, cy + 5), (0xEA, 0xFB, 0xFF))

    # additive glow over the body
    glow = sc.canister_glow[lv]
    screen.blit(glow, (cx - glow.get_width() // 2, cy - glow.get_height() // 2),
                special_flags=pygame.BLEND_RGB_ADD)


def _draw_collar(screen, cx, cy, size=44):
    rect = pygame.Rect(cx - size // 2, cy - size // 2, size, size)
    pygame.draw.rect(screen, STEEL_MID, rect, border_radius=10)
    # bevel: light top/left, dark bottom/right
    pygame.draw.line(screen, (0x3E, 0x45, 0x4D), (rect.x + 6, rect.y + 1), (rect.right - 6, rect.y + 1), 2)
    pygame.draw.line(screen, (0x3E, 0x45, 0x4D), (rect.x + 1, rect.y + 6), (rect.x + 1, rect.bottom - 6), 2)
    pygame.draw.line(screen, (0x15, 0x19, 0x1D), (rect.x + 6, rect.bottom - 1), (rect.right - 6, rect.bottom - 1), 2)
    pygame.draw.line(screen, (0x15, 0x19, 0x1D), (rect.right - 1, rect.y + 6), (rect.right - 1, rect.bottom - 6), 2)
    # corner rivets
    for (rx, ry) in ((rect.x + 6, rect.y + 6), (rect.right - 7, rect.y + 6),
                     (rect.x + 6, rect.bottom - 7), (rect.right - 7, rect.bottom - 7)):
        pygame.draw.circle(screen, (0x12, 0x16, 0x1A), (rx, ry), 2)
        pygame.draw.circle(screen, (0x4A, 0x52, 0x5A), (rx, ry), 1)


def _draw_tube_h(screen, cx, cy, half=17):
    glass = pygame.Rect(cx - half - 2, cy - 9, 2 * half + 4, 18)
    pygame.draw.rect(screen, PLASMA_GLASS, glass, border_radius=7)
    pygame.draw.rect(screen, _mix(NEON_CYAN, (0x00, 0x00, 0x00), 0.45), glass, 1, border_radius=7)
    pygame.draw.rect(screen, PLASMA_CORE, pygame.Rect(cx - half, cy - 6, 2 * half, 12), border_radius=5)
    pygame.draw.rect(screen, PLASMA_HI, pygame.Rect(cx - half + 4, cy - 2, 2 * half - 8, 4), border_radius=2)


def _draw_tube_v(screen, cx, cy, half=17):
    glass = pygame.Rect(cx - 9, cy - half - 2, 18, 2 * half + 4)
    pygame.draw.rect(screen, PLASMA_GLASS, glass, border_radius=7)
    pygame.draw.rect(screen, _mix(NEON_CYAN, (0x00, 0x00, 0x00), 0.45), glass, 1, border_radius=7)
    pygame.draw.rect(screen, PLASMA_CORE, pygame.Rect(cx - 6, cy - half, 12, 2 * half), border_radius=5)
    pygame.draw.rect(screen, PLASMA_HI, pygame.Rect(cx - 2, cy - half + 4, 4, 2 * half - 8), border_radius=2)


def _draw_ribs_h(screen, cx, cy):
    for bx in (cx - 12, cx - 4, cx + 4, cx + 12):
        pygame.draw.rect(screen, (0x17, 0x1C, 0x21), pygame.Rect(bx - 2, cy - 11, 4, 22), border_radius=1)
        pygame.draw.line(screen, (0x2E, 0x35, 0x3C), (bx - 2, cy - 10), (bx - 2, cy + 10), 1)


def _draw_ribs_v(screen, cx, cy):
    for by in (cy - 12, cy - 4, cy + 4, cy + 12):
        pygame.draw.rect(screen, (0x17, 0x1C, 0x21), pygame.Rect(cx - 11, by - 2, 22, 4), border_radius=1)
        pygame.draw.line(screen, (0x2E, 0x35, 0x3C), (cx - 10, by - 2), (cx + 10, by - 2), 1)


def draw_snake(screen, sc, elapsed):
    """Articulated industrial-conduit snake (tail drawn first, head last)."""
    breath = 0.5 + 0.5 * math.sin(elapsed * math.tau * 0.7)

    # segments tail -> head
    for seg in reversed(sc.segments):
        cx, cy = seg["c"]
        kind = seg["kind"]
        if kind == "body":
            ax, ay = seg["axis"]
            _draw_collar(screen, cx, cy)
            if abs(ax) >= abs(ay):
                _draw_tube_h(screen, cx, cy)
                _draw_ribs_h(screen, cx, cy)
            else:
                _draw_tube_v(screen, cx, cy)
                _draw_ribs_v(screen, cx, cy)
            spr = sc.tube_glow_levels[_level(0.5 + 0.5 * math.sin((elapsed * 0.9) * math.tau * 0.5))]
            screen.blit(spr, (cx - spr.get_width() // 2, cy - spr.get_height() // 2),
                        special_flags=pygame.BLEND_RGB_ADD)
        elif kind == "elbow":
            _draw_collar(screen, cx, cy)
            ax, ay = seg["arm_a"]
            bx, by = seg["arm_b"]
            # arms toward both neighbours
            if abs(ax) >= abs(ay):
                glass = pygame.Rect(min(cx, cx + ax * 20), cy - 9, 20, 18)
                pygame.draw.rect(screen, PLASMA_GLASS, glass, border_radius=7)
                pygame.draw.rect(screen, PLASMA_CORE,
                                 pygame.Rect(min(cx, cx + ax * 20) + 3, cy - 6, 17, 12), border_radius=5)
            else:
                glass = pygame.Rect(cx - 9, min(cy, cy + ay * 20), 18, 20)
                pygame.draw.rect(screen, PLASMA_GLASS, glass, border_radius=7)
                pygame.draw.rect(screen, PLASMA_CORE,
                                 pygame.Rect(cx - 6, min(cy, cy + ay * 20) + 3, 12, 17), border_radius=5)
            if abs(bx) >= abs(by):
                glass = pygame.Rect(min(cx, cx + bx * 20), cy - 9, 20, 18)
                pygame.draw.rect(screen, PLASMA_GLASS, glass, border_radius=7)
                pygame.draw.rect(screen, PLASMA_CORE,
                                 pygame.Rect(min(cx, cx + bx * 20) + 3, cy - 6, 17, 12), border_radius=5)
            else:
                glass = pygame.Rect(cx - 9, min(cy, cy + by * 20), 18, 20)
                pygame.draw.rect(screen, PLASMA_GLASS, glass, border_radius=7)
                pygame.draw.rect(screen, PLASMA_CORE,
                                 pygame.Rect(cx - 6, min(cy, cy + by * 20) + 3, 12, 17), border_radius=5)
            # ribbed elbow joint patch at the bend
            joint = pygame.Rect(cx - 9, cy - 9, 18, 18)
            pygame.draw.rect(screen, (0x15, 0x19, 0x1D), joint, border_radius=5)
            pygame.draw.rect(screen, (0x23, 0x28, 0x2E), joint, 1, border_radius=5)
            for k in range(3):
                pygame.draw.line(screen, (0x2A, 0x30, 0x37),
                                 (cx - 6 + k * 4, cy - 6 + k * 4), (cx - 2 + k * 4, cy - 10 + k * 4), 1)
            spr = sc.tube_glow_levels[_level(0.5 + 0.5 * math.sin((elapsed * 0.9 + 0.3) * math.tau * 0.5))]
            screen.blit(spr, (cx - spr.get_width() // 2, cy - spr.get_height() // 2),
                        special_flags=pygame.BLEND_RGB_ADD)
        elif kind == "tail":
            ax, ay = seg["axis"]  # direction toward the previous cell (up)
            _draw_tail(screen, cx, cy, ax, ay)
        elif kind == "head":
            _draw_head(screen, sc, cx, cy, seg["f"], elapsed, breath)

    # bellows joints on top of the collar/tube junctions: dark ribbed
    # sleeve with a plasma spine, so the glow reads as one continuous
    # conduit instead of discrete tiles
    for j in sc.joints:
        jx, jy = j["c"]
        ax, ay = j["axis"]
        if abs(ax) >= abs(ay):  # horizontal joint
            rect = pygame.Rect(jx - 13, jy - 13, 26, 26)
            pygame.draw.rect(screen, (0x15, 0x19, 0x1D), rect, border_radius=4)
            for gx in (jx - 8, jx - 4, jx, jx + 4, jx + 8):
                pygame.draw.line(screen, (0x26, 0x2D, 0x34), (gx, jy - 11), (gx, jy + 11), 2)
            pygame.draw.line(screen, (0x33, 0x3B, 0x43), (rect.x + 3, rect.y + 1), (rect.right - 3, rect.y + 1), 1)
            # plasma spine: continuous light through the connector
            pygame.draw.rect(screen, _mix(NEON_GREEN, PLASMA_GLASS, 0.45),
                             pygame.Rect(jx - 13, jy - 2, 26, 5), border_radius=2)
            pygame.draw.line(screen, PLASMA_CORE, (jx - 10, jy), (jx + 10, jy), 1)
        else:  # vertical joint
            rect = pygame.Rect(jx - 13, jy - 13, 26, 26)
            pygame.draw.rect(screen, (0x15, 0x19, 0x1D), rect, border_radius=4)
            for gy in (jy - 8, jy - 4, jy, jy + 4, jy + 8):
                pygame.draw.line(screen, (0x26, 0x2D, 0x34), (jx - 11, gy), (jx + 11, gy), 2)
            pygame.draw.line(screen, (0x33, 0x3B, 0x43), (rect.x + 1, rect.y + 3), (rect.x + 1, rect.bottom - 3), 1)
            pygame.draw.rect(screen, _mix(NEON_GREEN, PLASMA_GLASS, 0.45),
                             pygame.Rect(jx - 2, jy - 13, 5, 26), border_radius=2)
            pygame.draw.line(screen, PLASMA_CORE, (jx, jy - 10), (jx, jy + 10), 1)


def _draw_tail(screen, cx, cy, ax, ay):
    # tapered metallic cap pointing away from the body
    tx, ty = -ax, -ay          # taper direction
    px, py = -ty, tx           # perpendicular
    def M(lx, ly):
        return (cx + lx * px + ly * tx, cy + lx * py + ly * ty)
    pts = [M(*p) for p in ((-20, -22), (20, -22), (16, 6), (0, 24), (-16, 6))]
    pygame.draw.polygon(screen, (0x0A, 0x0E, 0x12), [(x + 2, y + 2) for (x, y) in pts])
    pygame.draw.polygon(screen, STEEL_MID, pts)
    pygame.draw.polygon(screen, (0x3A, 0x41, 0x49), pts, 2)
    # center spine + cross ribs
    pygame.draw.line(screen, (0x17, 0x1B, 0x20), M(0, -18), M(0, 20), 2)
    for ly, hw in ((-12, 17), (-2, 14), (8, 10)):
        pygame.draw.line(screen, (0x23, 0x28, 0x2E), M(-hw, ly), M(hw, ly), 2)
    # dim tail tip light
    tip = M(0, 20)
    pygame.draw.circle(screen, PLASMA_CORE_DIM, (int(tip[0]), int(tip[1])), 2)


def _draw_head(screen, sc, cx, cy, f, elapsed, breath):
    fx, fy = f
    px, py = -fy, fx  # perpendicular
    # base plate
    _draw_collar(screen, cx, cy, 46)
    # armored nose wedge (points along f)
    nose_local = [(4, -17), (20, -10), (26, 0), (20, 10), (4, 17)]
    pts = []
    for (lx, ly) in nose_local:
        pts.append((cx + lx * fx + ly * px, cy + lx * fy + ly * py))
    pygame.draw.polygon(screen, (0x34, 0x3B, 0x43), pts)
    pygame.draw.polygon(screen, (0x4E, 0x56, 0x5F), pts, 2)
    # center ridge
    pygame.draw.line(screen, (0x17, 0x1B, 0x20), (cx - fx * 16, cy - fy * 16),
                     (cx + fx * 22, cy + fy * 22), 2)
    pygame.draw.line(screen, (0x3A, 0x41, 0x48), (cx - fx * 16 + px, cy - fy * 16 + py),
                     (cx + fx * 22 + px, cy + fy * 22 + py), 1)
    # panel lines
    for k in (-6, 4):
        pygame.draw.line(screen, (0x1A, 0x1F, 0x24),
                         (cx + k * fx - px * 16, cy + k * fy - py * 16),
                         (cx + k * fx + px * 16, cy + k * fy + py * 16), 1)
    # red side markers
    for sgn in (-1, 1):
        mx = cx + px * 19 * sgn + fx * 2
        my = cy + py * 19 * sgn + fy * 2
        pygame.draw.rect(screen, BEACON_RED,
                         pygame.Rect(int(mx) - 4, int(my) - 2, 8, 4), border_radius=1)
        g = sc.marker_glow
        screen.blit(g, (int(mx) - 11, int(my) - 11), special_flags=pygame.BLEND_RGB_ADD)
    # dual headlights + halos (cones drawn in draw_headlight_cones)
    for sgn in (-1, 1):
        lx = cx + fx * 20 + px * 8 * sgn
        ly = cy + fy * 20 + py * 8 * sgn
        pygame.draw.circle(screen, (0x14, 0x18, 0x1C), (int(lx), int(ly)), 5)
        pygame.draw.circle(screen, (0x3A, 0x41, 0x48), (int(lx), int(ly)), 5, 1)
        pygame.draw.circle(screen, (0xEA, 0xFB, 0xFF), (int(lx), int(ly)), 3)


def draw_steam(screen, sc, elapsed):
    """Subtle animated steam wisps rising near the bottom corners."""
    for s in sc.steam:
        t = (elapsed * s["speed"] + s["phase"]) % 1.0
        y = s["y"] - t * s["rise"]
        x = s["x"] + math.sin(t * math.tau * 1.3 + s["phase"] * 6.0) * s["wobble"]
        alpha = s["alpha"] * math.sin(math.pi * t)
        if alpha <= 2:
            continue
        idx = 0 if t < 0.35 else (1 if t < 0.7 else 2)
        puff = sc.steam_puffs[idx]
        puff.set_alpha(int(alpha))
        screen.blit(puff, (int(x) - puff.get_width() // 2, int(y) - puff.get_height() // 2))
    # restore full alpha for other uses
    for puff in sc.steam_puffs:
        puff.set_alpha(255)


def draw_rain(screen, sc, elapsed, lay):
    """Animated diagonal rain streaks across the screen (overlay blit)."""
    ov = sc.rain_overlay
    W, H = ov.get_size()
    ov.fill((0, 0, 0, 0))
    for d in sc.rain_drops:
        y = (d["y0"] + elapsed * d["speed"]) % (H + 60) - 30
        x = (d["x0"] + elapsed * d["speed"] * 0.18) % (W + 60) - 30
        ln = d["len"]
        pygame.draw.line(ov, RAIN_COLOR + (d["alpha"],), (int(x), int(y)),
                         (int(x - ln * 0.38), int(y + ln)), 1)
    screen.blit(ov, (0, 0))


def draw_gantry_leds(screen, sc, elapsed):
    """CCTV status LEDs blink on top of the opaque gantry blit (layer 5+)."""
    for i, (lx, ly) in enumerate(sc.led_positions):
        t = 0.5 + 0.5 * math.sin(elapsed * math.tau * 0.5 + i * 2.4)
        if t > 0.55:
            screen.set_at((lx, ly), (0xFF, 0x4A, 0x4A))
            g = sc.beacon_glow[0]
            screen.blit(g, (lx - 15, ly - 15), special_flags=pygame.BLEND_RGB_ADD)


def draw_static_layers(screen, sc, lay):
    """Spec section 6 layer 1 + 5: cached static blits (called around dynamic)."""
    screen.blit(sc.city_left, (0, lay.off_y))
    screen.blit(sc.city_right, (lay.off_x + lay.board_w, lay.off_y))
    screen.blit(sc.arena_floor, (lay.off_x, lay.off_y))