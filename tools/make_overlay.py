"""Build the 720x1280 transparent overlay (same size as the reference): controller buttons (top right)
and the instruction caption (bottom left), white monospace text with a thin black
outline (as in the reference), with the buttons drawn inline in the text."""
import sys
from PIL import Image, ImageDraw, ImageFont

W, H = 720, 1280
SS = 2  # supersampling for smooth edges
FONT = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-ExtraBold.ttf"

GREEN = (46, 214, 140, 255)
RED = (235, 64, 72, 255)
PINK = (222, 120, 214, 255)
BLUE = (90, 140, 235, 255)


def button(draw, cx, cy, r, kind):
    """Dark round button with a coloured symbol."""
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(38, 40, 46, 235),
                 outline=(15, 15, 18, 255), width=max(2, r // 20))
    # subtle top highlight
    hr = int(r * 0.92)
    draw.arc([cx - hr, cy - hr, cx + hr, cy + hr], 200, 340,
             fill=(90, 92, 100, 200), width=max(2, r // 22))
    s = r * 0.55
    w = max(3, int(r * 0.11))
    if kind == "triangle":
        pts = [(cx, cy - s * 1.05), (cx + s, cy + s * 0.72), (cx - s, cy + s * 0.72)]
        draw.line(pts + [pts[0]], fill=GREEN, width=w, joint="curve")
    elif kind == "circle":
        draw.ellipse([cx - s, cy - s, cx + s, cy + s], outline=RED, width=w)
    elif kind == "square":
        q = s * 0.85
        draw.rectangle([cx - q, cy - q, cx + q, cy + q], outline=PINK, width=w)
    elif kind == "cross":
        q = s * 0.85
        draw.line([(cx - q, cy - q), (cx + q, cy + q)], fill=BLUE, width=w)
        draw.line([(cx - q, cy + q), (cx + q, cy - q)], fill=BLUE, width=w)


def build(out_path):
    img = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Controller buttons, diamond layout in the top-right corner
    r = 62 * SS
    button(d, 515 * SS, 160 * SS, r, "triangle")
    button(d, 372 * SS, 302 * SS, r, "square")
    button(d, 657 * SS, 302 * SS, r, "circle")
    button(d, 515 * SS, 442 * SS, r, "cross")

    # Caption
    size = 40 * SS
    font = ImageFont.truetype(FONT, size)
    lines = [
        ["Hold", ("circle",), "to make her"],
        ["go faster"],
        ["Press", ("square",), "to make her stop"],
        ["Tap", ("cross",), "2 times to"],
        ['give her a "tip"'],
    ]
    x0 = 30 * SS
    y = 830 * SS
    line_h = 72 * SS
    pad_x, pad_y = 10 * SS, 7 * SS
    icon_r = int(size * 0.6)
    gap_i = 8 * SS
    asc, desc = font.getmetrics()
    for parts in lines:
        # measure
        widths = []
        for p in parts:
            widths.append(icon_r * 2 + 2 * gap_i if isinstance(p, tuple) else d.textlength(p, font=font))
        total = sum(widths)
        top = y - pad_y
        bottom = y + asc + desc * 0.3 + pad_y
        x = x0
        mid = (top + bottom) / 2
        for p, wdt in zip(parts, widths):
            if isinstance(p, tuple):
                button(d, x + gap_i + icon_r, mid, icon_r, p[0])
            else:
                # black outline first, then the full white letter on top
                d.text((x, y), p, font=font, fill=(0, 0, 0, 255),
                       stroke_width=2 * SS, stroke_fill=(0, 0, 0, 255))
                d.text((x, y), p, font=font, fill=(255, 255, 255, 255))
            x += wdt
        y += line_h

    img = img.resize((W, H), Image.LANCZOS)
    img.save(out_path)


if __name__ == "__main__":
    build(sys.argv[1])
