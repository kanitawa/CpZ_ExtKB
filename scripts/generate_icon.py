"""Generate crisp RGBA transparent PNG icons and vector SVG for APPLaunch and AppStore.

Uses pure Python stdlib (zlib + struct) with 4x supersampling for clean edges.
Outputs:
  - assets/cpz_extkb.svg (scalable vector source, viewBox 0 0 100 100)
  - assets/cpz_extkb_100.png (100x100, APPLaunch launcher icon)
  - assets/cpz_extkb_256.png (256x256, CardputerZero AppStore icon)
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

SS = 4  # 4x4 supersampling


def in_rounded_rect(x: float, y: float, x0: float, y0: float, x1: float, y1: float, r: float) -> bool:
    if x < x0 or x > x1 or y < y0 or y > y1:
        return False
    cx = min(max(x, x0 + r), x1 - r)
    cy = min(max(y, y0 + r), y1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def sample_color(x: float, y: float) -> tuple[int, int, int, int]:
    """Sample icon color in normalized [0, 100] x [0, 100] coordinates."""
    CYAN = (56, 189, 248, 255)       # #38BDF8
    DARK_FILL = (15, 23, 42, 255)    # #0F172A
    KEY_FILL = (224, 242, 254, 255)  # #E0F2FE
    PLUG_BODY = (250, 204, 21, 255)  # #FACC15 (amber/yellow accent)
    PLUG_METAL = (226, 232, 240, 255)  # #E2E8F0
    CABLE = (148, 163, 184, 255)     # #94A3B8

    # USB plug metal tip (top center)
    if in_rounded_rect(x, y, 44, 6, 56, 15, 1.5):
        if (46.5 <= x <= 48.5 and 8.5 <= y <= 11.5) or (51.5 <= x <= 53.5 and 8.5 <= y <= 11.5):
            return DARK_FILL
        return PLUG_METAL

    # USB plug hood
    if in_rounded_rect(x, y, 41, 14, 59, 27, 3.0):
        return PLUG_BODY

    # Short cable stem connecting plug to keyboard body
    if in_rounded_rect(x, y, 47.5, 26, 52.5, 39, 1.5):
        return CABLE

    # Keyboard outer frame
    if in_rounded_rect(x, y, 8, 37, 92, 88, 10.0):
        if in_rounded_rect(x, y, 13, 42, 87, 83, 6.0):
            # Row 1: 5 keys
            for i in range(5):
                kx0 = 18 + i * 13.5
                if in_rounded_rect(x, y, kx0, 47, kx0 + 10.0, 56, 2.2):
                    return KEY_FILL
            # Row 2: 5 keys
            for i in range(5):
                kx0 = 18 + i * 13.5
                if in_rounded_rect(x, y, kx0, 60, kx0 + 10.0, 69, 2.2):
                    return KEY_FILL
            # Row 3: side keys + wide spacebar
            if in_rounded_rect(x, y, 18, 72.5, 28, 79.5, 2.2):
                return CYAN
            if in_rounded_rect(x, y, 31.5, 72.5, 68.5, 79.5, 2.2):
                return KEY_FILL
            if in_rounded_rect(x, y, 72, 72.5, 82, 79.5, 2.2):
                return CYAN
            return DARK_FILL
        return CYAN

    return (0, 0, 0, 0)


def write_png(path: Path, width: int, height: int, rgba_rows: list[bytes]) -> None:
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", crc)

    raw = b"".join(b"\x00" + row for row in rgba_rows)
    ihdr = struct.pack("!IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, level=9))
        + chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def render_icon(out_path: Path, size: int) -> None:
    rows: list[bytes] = []
    inv_n = 1.0 / (SS * SS)
    scale = 100.0 / float(size)
    for py in range(size):
        row = bytearray(size * 4)
        for px in range(size):
            ra = ga = ba = aa = 0.0
            for sy in range(SS):
                y = (py + (sy + 0.5) / SS) * scale
                for sx in range(SS):
                    x = (px + (sx + 0.5) / SS) * scale
                    r, g, b, a = sample_color(x, y)
                    af = a / 255.0
                    ra += r * af
                    ga += g * af
                    ba += b * af
                    aa += af
            out_a = aa * inv_n
            if out_a > 1e-6:
                out_r = min(255, int(round((ra * inv_n) / out_a)))
                out_g = min(255, int(round((ga * inv_n) / out_a)))
                out_b = min(255, int(round((ba * inv_n) / out_a)))
                out_ai = min(255, int(round(out_a * 255.0)))
            else:
                out_r = out_g = out_b = out_ai = 0
            idx = px * 4
            row[idx : idx + 4] = bytes((out_r, out_g, out_b, out_ai))
        rows.append(bytes(row))

    write_png(out_path, size, size, rows)
    print(f"Generated {out_path} ({size}x{size}, {out_path.stat().st_size} bytes)")


def write_svg(out_path: Path) -> None:
    """Emit an exact SVG representation matching sample_color() layering (back-to-front)."""
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="256" height="256">',
        '  <!-- Keyboard body -->',
        '  <rect x="8" y="37" width="84" height="51" rx="10" fill="#38BDF8"/>',
        '  <rect x="13" y="42" width="74" height="41" rx="6" fill="#0F172A"/>',
        '  <!-- Row 1 keys -->',
    ]
    for i in range(5):
        kx = 18 + i * 13.5
        lines.append(f'  <rect x="{kx:g}" y="47" width="10" height="9" rx="2.2" fill="#E0F2FE"/>')
    lines.append('  <!-- Row 2 keys -->')
    for i in range(5):
        kx = 18 + i * 13.5
        lines.append(f'  <rect x="{kx:g}" y="60" width="10" height="9" rx="2.2" fill="#E0F2FE"/>')
    lines.extend(
        [
            '  <!-- Row 3 keys -->',
            '  <rect x="18" y="72.5" width="10" height="7" rx="2.2" fill="#38BDF8"/>',
            '  <rect x="31.5" y="72.5" width="37" height="7" rx="2.2" fill="#E0F2FE"/>',
            '  <rect x="72" y="72.5" width="10" height="7" rx="2.2" fill="#38BDF8"/>',
            '  <!-- Cable stem -->',
            '  <rect x="47.5" y="26" width="5" height="13" rx="1.5" fill="#94A3B8"/>',
            '  <!-- USB plug hood -->',
            '  <rect x="41" y="14" width="18" height="13" rx="3" fill="#FACC15"/>',
            '  <!-- USB plug metal tip and pin slots -->',
            '  <rect x="44" y="6" width="12" height="9" rx="1.5" fill="#E2E8F0"/>',
            '  <rect x="46.5" y="8.5" width="2" height="3" fill="#0F172A"/>',
            '  <rect x="51.5" y="8.5" width="2" height="3" fill="#0F172A"/>',
            '</svg>',
        ]
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"Generated {out_path} ({out_path.stat().st_size} bytes)")


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    write_svg(repo_root / "assets" / "cpz_extkb.svg")
    render_icon(repo_root / "assets" / "cpz_extkb_100.png", 100)
    render_icon(repo_root / "assets" / "cpz_extkb_256.png", 256)


if __name__ == "__main__":
    main()
