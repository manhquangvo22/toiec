#!/usr/bin/env python3
"""Generate multi-size Windows icon.ico matching toeic_web/static/icon.svg.

Uses Pillow when available for crisp anti-aliased typography and gradients;
falls back to a pure Python stdlib (struct + zlib) PNG-in-ICO generator so it
never fails in zero-dependency environments.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

ICO_SIZES: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256)
DEFAULT_OUT_PATH = Path(__file__).resolve().parent.parent.parent / "toeic_web" / "static" / "icon.ico"


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _render_rgba_fallback(size: int) -> bytes:
    """Pure-stdlib RGBA PNG generator rendering the blue/green TOEIC emblem."""
    rows = bytearray()
    radius = size * 0.22
    pad = size * 0.16
    pill_top = int(size * 0.60)
    pill_bot = int(size * 0.78)
    pill_l = int(size * 0.24)
    pill_r = int(size * 0.76)

    for y in range(size):
        rows.append(0)  # PNG filter type 0
        for x in range(size):
            # Rounded-square corner alpha test
            dx = max(radius - x, 0.0, x - (size - 1 - radius))
            dy = max(radius - y, 0.0, y - (size - 1 - radius))
            if dx * dx + dy * dy > radius * radius:
                rows.extend((0, 0, 0, 0))
                continue

            # Diagonal gradient #2563eb -> #1d4ed8
            t = (x + y) / max(1.0, 2.0 * (size - 1))
            r = int(37 + (29 - 37) * t)
            g = int(99 + (78 - 99) * t)
            b = int(235 + (216 - 235) * t)

            # Inner subtle translucent card
            if pad <= x <= size - pad and pad * 1.1 <= y <= size - pad * 1.1:
                r = min(255, r + 24)
                g = min(255, g + 24)
                b = min(255, b + 18)

            # Green "7 PARTS" accent pill
            if pill_l <= x <= pill_r and pill_top <= y <= pill_bot:
                r, g, b = 34, 197, 94

            # White top bar glyph representing "TOEIC"
            if int(size * 0.26) <= x <= int(size * 0.74) and int(size * 0.36) <= y <= int(size * 0.48):
                r, g, b = 255, 255, 255

            rows.extend((r, g, b, 255))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(rows), level=9)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def _pack_pngs_as_ico(png_entries: list[tuple[int, bytes]]) -> bytes:
    header = struct.pack("<HHH", 0, 1, len(png_entries))
    offset = 6 + 16 * len(png_entries)
    dir_entries = bytearray()
    payload = bytearray()
    for sz, png_bytes in png_entries:
        dim = 0 if sz >= 256 else sz
        dir_entries.extend(
            struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png_bytes), offset)
        )
        payload.extend(png_bytes)
        offset += len(png_bytes)
    return header + bytes(dir_entries) + bytes(payload)


def _generate_with_pillow(out_path: Path) -> bool:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False

    base = 512
    img = Image.new("RGBA", (base, base), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Diagonal gradient fill masked to rounded rectangle
    grad = Image.new("RGBA", (base, base), (0, 0, 0, 0))
    g_px = grad.load()
    for y in range(base):
        for x in range(base):
            t = (x + y) / (2.0 * (base - 1))
            r = int(37 + (29 - 37) * t)
            g = int(99 + (78 - 99) * t)
            b = int(235 + (216 - 235) * t)
            g_px[x, y] = (r, g, b, 255)

    mask = Image.new("L", (base, base), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, base - 1, base - 1), radius=112, fill=255
    )
    img.paste(grad, (0, 0), mask)

    # Translucent inner frame
    overlay = Image.new("RGBA", (base, base), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rounded_rectangle(
        (72, 88, base - 72, base - 88),
        radius=56,
        fill=(255, 255, 255, 36),
        outline=(255, 255, 255, 76),
        width=8,
    )
    # Green 7 PARTS badge
    od.rounded_rectangle(
        (132, 304, base - 132, 378),
        radius=36,
        fill=(34, 197, 94, 255),
    )
    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)

    font_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ]
    font_path = next((p for p in font_candidates if Path(p).is_file()), None)
    if font_path:
        title_font = ImageFont.truetype(font_path, 110)
        sub_font = ImageFont.truetype(font_path, 42)
    else:
        title_font = ImageFont.load_default()
        sub_font = ImageFont.load_default()

    draw.text((base / 2, 214), "TOEIC", fill=(255, 255, 255, 255), font=title_font, anchor="mm")
    draw.text((base / 2, 342), "7 PARTS", fill=(255, 255, 255, 255), font=sub_font, anchor="mm")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="ICO", sizes=[(s, s) for s in ICO_SIZES])
    return True


def generate_ico(out_path: Path = DEFAULT_OUT_PATH) -> Path:
    if not _generate_with_pillow(out_path):
        pngs = [(sz, _render_rgba_fallback(sz)) for sz in ICO_SIZES]
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(_pack_pngs_as_ico(pngs))
    return out_path


if __name__ == "__main__":
    written = generate_ico()
    print(f"Generated {written} ({written.stat().st_size} bytes)")
