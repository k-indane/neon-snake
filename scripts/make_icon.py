#!/usr/bin/env python3
"""Generate assets/icon.ico — the Neon Snake app icon.

Design is rendered headless with pygame-ce at 256x256, downscaled to
16/32/48 px, and packed into a multi-size 32-bit ICO by hand (no Pillow
required). Run from the repo root:

    python scripts/make_icon.py

The script validates the produced file by re-parsing the ICO structure
before writing, and by loading it back with pygame when available.
"""

from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402  (after env setup)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "icon.ico"

BG = (11, 18, 32, 255)        # #0b1220 deep navy
BODY = (57, 255, 136, 255)    # #39ff88 neon green
HEAD = (125, 255, 176, 255)   # #7dffb0 light head
FOOD = (255, 77, 109, 255)    # #ff4d6d magenta/red
GLOW = (57, 255, 136, 70)
FOOD_GLOW = (255, 77, 109, 60)

SIZES = (16, 32, 48)
MASTER = 256


def render_master() -> pygame.Surface:
    """Render the icon design at MASTER resolution on a transparent surface."""
    s = MASTER
    surf = pygame.Surface((s, s), pygame.SRCALPHA)

    # Rounded dark background panel.
    pygame.draw.rect(surf, BG, (0, 0, s, s), border_radius=44)

    # Snake body: smooth rounded polyline (Z/S motif), drawn by stamping
    # filled circles along the path so every joint is perfectly rounded.
    width = 40
    r = width // 2
    waypoints = [(64, 192), (64, 88), (148, 88), (148, 168), (208, 168)]
    for i in range(len(waypoints) - 1):
        (x0, y0), (x1, y1) = waypoints[i], waypoints[i + 1]
        seg_len = max(abs(x1 - x0), abs(y1 - y0))
        steps = max(1, seg_len // 4)
        for t in range(steps + 1):
            f = t / steps
            pygame.draw.circle(surf, BODY, (round(x0 + (x1 - x0) * f),
                                            round(y0 + (y1 - y0) * f)), r)

    # Soft glow behind the head, then the head itself with two eyes.
    head = waypoints[-1]
    pygame.draw.circle(surf, GLOW, head, 40)
    pygame.draw.circle(surf, HEAD, head, 26)
    pygame.draw.circle(surf, BG, (head[0] + 8, head[1] - 8), 5)
    pygame.draw.circle(surf, BG, (head[0] + 8, head[1] + 8), 5)

    # Food orb with glow halo, upper right.
    food = (208, 60)
    pygame.draw.circle(surf, FOOD_GLOW, food, 30)
    pygame.draw.circle(surf, FOOD, food, 18)

    return surf


def surf_to_ico_image(surf: pygame.Surface) -> bytes:
    """Encode one 32-bit surface as a BMP-in-ICO image (BITMAPINFOHEADER + XOR + AND)."""
    w, h = surf.get_size()
    tobytes = getattr(pygame.image, "tobytes", None)  # pygame-ce >= 2.3
    if tobytes is not None:
        rgba = tobytes(surf, "RGBA", False)  # top-down: row 0 = top image row
    else:
        rgba = pygame.image.tostring(surf, "RGBA", False)
    row = w * 4

    xor = bytearray()
    # rgba from tobytes(flipped=False) is TOP-down (row 0 = top image row);
    # BMP/ICO XOR rows are stored BOTTOM-up, so write y=h-1 first.
    for y in range(h - 1, -1, -1):
        src = rgba[y * row:(y + 1) * row]
        bgra = bytearray(row)
        bgra[0::4] = src[2::4]  # R<-B
        bgra[1::4] = src[1::4]  # G<-G
        bgra[2::4] = src[0::4]  # B<-R
        bgra[3::4] = src[3::4]  # A
        xor += bgra

    and_row = ((w + 31) // 32) * 4
    and_mask = b"\x00" * (and_row * h)  # alpha channel carries transparency

    header = struct.pack(
        "<IiiHHIIiiII",
        40,          # biSize
        w,           # biWidth
        h * 2,       # biHeight (XOR + AND)
        1,           # biPlanes
        32,          # biBitCount
        0,           # biCompression = BI_RGB
        len(xor) + len(and_mask),  # biSizeImage
        0, 0, 0, 0,
    )
    return header + bytes(xor) + and_mask


def build_ico(images: list[tuple[int, bytes]]) -> bytes:
    """Pack (size, bmp-image-bytes) pairs into a complete .ico file."""
    count = len(images)
    out = struct.pack("<HHH", 0, 1, count)  # reserved, type=1 (icon), count
    offset = 6 + 16 * count
    entries = bytearray()
    blobs = bytearray()
    for size, blob in images:
        entries += struct.pack(
            "<BBBBHHII",
            size % 256,  # width (0 means 256)
            size % 256,  # height
            0,           # color count
            0,           # reserved
            1,           # planes
            32,          # bit count
            len(blob),
            offset,
        )
        blobs += blob
        offset += len(blob)
    return out + bytes(entries) + bytes(blobs)


def check_orientation(data: bytes) -> None:
    """Decode every stored image honoring bottom-up BMP rows and assert that
    the magenta food-orb centroid lies in the UPPER half of the image (the
    design places the orb at y ~ 60/256 of the master). Raises AssertionError
    if the XOR rows were stored top-down (icon would render vertically
    flipped in any spec-compliant decoder)."""
    _res, _typ, count = struct.unpack("<HHH", data[:6])
    pos = 6
    for i in range(count):
        w_b, h_b, _c, _r, _pl, _bpp, size, off = struct.unpack(
            "<BBBBHHII", data[pos:pos + 16]
        )
        w = 256 if w_b == 0 else w_b
        h = 256 if h_b == 0 else h_b
        xor = off + 40  # skip BITMAPINFOHEADER
        row = w * 4
        sx = sy = n = 0
        for fr in range(h):
            img_y = h - 1 - fr  # BMP: first stored row == BOTTOM image row
            base = xor + fr * row
            for x in range(w):
                b, g, r, a = data[base + x * 4:base + x * 4 + 4]
                if a > 80 and r > 100 and (r - g) > 40 and (r - b) > 20:
                    sx += x
                    sy += img_y
                    n += 1
        if n == 0:
            raise AssertionError(f"entry {i} ({w}x{h}): no orb pixels decoded")
        cy = sy / n
        if cy >= h / 2:
            raise AssertionError(
                f"entry {i} ({w}x{h}): orb centroid y={cy:.1f} not in upper "
                "half — XOR rows stored top-down (icon would render flipped)"
            )
        print(f"orientation OK: entry {i} {w}x{h}: orb centroid "
              f"y={cy:.2f}/{h} (upper half), {n} px")
        pos += 16


def validate(data: bytes) -> None:
    """Re-parse the ICO container; raise on any structural problem."""
    if len(data) < 6:
        raise ValueError("ICO too small")
    reserved, icon_type, count = struct.unpack("<HHH", data[:6])
    if reserved != 0 or icon_type != 1:
        raise ValueError(f"bad ICONDIR header: reserved={reserved} type={icon_type}")
    pos = 6
    for i in range(count):
        if pos + 16 > len(data):
            raise ValueError(f"entry {i}: truncated directory")
        w, h, _c, _r, planes, bpp, size, off = struct.unpack(
            "<BBBBHHII", data[pos:pos + 16]
        )
        w = 256 if w == 0 else w
        h = 256 if h == 0 else h
        if off + size > len(data):
            raise ValueError(f"entry {i}: image data out of bounds")
        bi_size, bi_w, bi_h, bi_planes, bi_bpp = struct.unpack(
            "<IiiHH", data[off:off + 16]
        )
        if bi_size != 40 or bi_w != w or bi_h != h * 2 or bi_bpp != 32:
            raise ValueError(
                f"entry {i}: bad BMP header ({bi_size},{bi_w},{bi_h},{bi_bpp})"
            )
        pos += 16


def main() -> int:
    pygame.init()
    try:
        master = render_master()
        images = []
        for size in SIZES:
            scaled = pygame.transform.smoothscale(master, (size, size))
            images.append((size, surf_to_ico_image(scaled)))
        data = build_ico(images)
        validate(data)
        # Hard orientation proof: decode raw XOR rows honoring bottom-up and
        # require the food-orb centroid to sit in the UPPER half of the image.
        check_orientation(data)

        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_bytes(data)
        print(f"wrote {OUT} ({len(data)} bytes, sizes: {', '.join(map(str, SIZES))})")

        # Extra confidence: pygame can load ICO files; verify round-trip and
        # that pygame's own (spec-compliant) decoder also sees the right side up.
        loaded = None
        try:
            loaded = pygame.image.load(str(OUT))
        except Exception as exc:
            print(f"note: pygame could not load the icon back ({exc}); "
                  "raw-byte orientation check still passed")
        if loaded is not None:
            print(f"pygame round-trip OK: {loaded.get_size()} format={loaded.get_masks()}")
            src = pygame.Surface(loaded.get_size(), pygame.SRCALPHA)
            src.blit(loaded, (0, 0))
            upscaled = pygame.transform.smoothscale(src, (64, 64))
            px = pygame.image.tobytes(upscaled, "RGBA", False)  # top-down RGBA
            sx = sy = n = 0
            for y in range(64):
                row = px[y * 256:(y + 1) * 256]
                for x in range(64):
                    r, g, b, a = row[x * 4:x * 4 + 4]
                    if a > 80 and r > 100 and (r - g) > 40 and (r - b) > 20:
                        sx += x
                        sy += y
                        n += 1
            if n:
                cy = sy / n
                if cy >= 32:
                    raise AssertionError(
                        f"pygame-decoded icon is FLIPPED: orb centroid y={cy:.1f}/64")
                print(f"pygame-decoded orientation OK: orb centroid y={cy:.1f}/64 "
                      f"(upper half), {n} px")
            else:
                print("note: orb pixels not isolatable in the pygame-decoded icon "
                      "(source entry too small); raw-byte orientation check passed")
    finally:
        pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
