#!/usr/bin/env python3
"""
Generates crisp supersampled PNG icons (16x16, 48x48, 128x128)
for the UK SIM Keep-Alive & +44 Formatter Chrome MV3 extension.
"""

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def draw_master_icon(size: int = 512) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded squircle background with clean vertical navy-cobalt gradient
    pad = int(size * 0.04)
    radius = int(size * 0.225)

    grad = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    for y in range(size):
        t = y / max(1, size - 1)
        r = int(15 * (1 - t) + 23 * t)
        g = int(23 * (1 - t) + 58 * t)
        b = int(42 * (1 - t) + 138 * t)
        for x in range(size):
            grad.putpixel((x, y), (r, g, b, 255))

    mask = Image.new("L", (size, size), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle([pad, pad, size - pad - 1, size - pad - 1], radius=radius, fill=255)
    img.paste(grad, (0, 0), mask)

    draw = ImageDraw.Draw(img)

    # Subtle inner border highlight
    draw.rounded_rectangle(
        [pad + 3, pad + 3, size - pad - 4, size - pad - 4],
        radius=radius - 2,
        outline=(255, 255, 255, 36),
        width=4,
    )

    # SIM card silhouette (white card with top-right diagonal chamfer)
    sx0, sy0 = int(size * 0.22), int(size * 0.16)
    sx1, sy1 = int(size * 0.78), int(size * 0.84)
    cut = int(size * 0.14)
    sim_poly = [
        (sx0 + 24, sy0),
        (sx1 - cut, sy0),
        (sx1, sy0 + cut),
        (sx1, sy1 - 24),
        (sx1 - 24, sy1),
        (sx0 + 24, sy1),
        (sx0, sy1 - 24),
        (sx0, sy0 + 24),
    ]
    draw.polygon(sim_poly, fill=(255, 255, 255, 248))

    # Gold contact chip rectangle inside upper half of SIM
    cx0, cy0 = int(size * 0.34), int(size * 0.26)
    cx1, cy1 = int(size * 0.64), int(size * 0.46)
    draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=20, fill=(245, 184, 65, 255), outline=(209, 145, 29, 255), width=5)
    mid_x = (cx0 + cx1) // 2
    mid_y = (cy0 + cy1) // 2
    draw.line([(mid_x, cy0 + 6), (mid_x, cy1 - 6)], fill=(209, 145, 29, 255), width=4)
    draw.line([(cx0 + 6, mid_y), (cx1 - 6, mid_y)], fill=(209, 145, 29, 255), width=4)

    # Crisp "+44" typography inside lower half of SIM card
    font_candidates = [
        "/System/Library/Fonts/SFNS.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    font = None
    for fp in font_candidates:
        if Path(fp).exists():
            try:
                font = ImageFont.truetype(fp, int(size * 0.21))
                break
            except Exception:
                continue
    if font is None:
        font = ImageFont.load_default()

    label = "+44"
    bbox = draw.textbbox((0, 0), label, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (size - tw) // 2 - bbox[0]
    ty = int(size * 0.54) - bbox[1]
    draw.text((tx, ty), label, font=font, fill=(15, 23, 42, 255))

    # Emerald active status badge at bottom-right corner
    bx, by, br = int(size * 0.77), int(size * 0.78), int(size * 0.105)
    draw.ellipse([bx - br - 8, by - br - 8, bx + br + 8, by + br + 8], fill=(15, 23, 42, 255))
    draw.ellipse([bx - br, by - br, bx + br, by + br], fill=(16, 185, 129, 255))
    # White checkmark inside status dot
    draw.line(
        [(bx - int(br * 0.45), by + 2), (bx - int(br * 0.10), by + int(br * 0.38)), (bx + int(br * 0.48), by - int(br * 0.34))],
        fill=(255, 255, 255, 255),
        width=11,
        joint="curve",
    )

    return img


def main() -> None:
    icons_dir = Path(__file__).resolve().parent / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)
    master = draw_master_icon(512)
    for target in (16, 48, 128):
        resized = master.resize((target, target), Image.Resampling.LANCZOS)
        out_path = icons_dir / f"icon{target}.png"
        resized.save(out_path, format="PNG", optimize=True)
        print(f"Generated {out_path} ({target}x{target}, {out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
