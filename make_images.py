"""Static 240x135 screens for the keyboard: working / idle / neutral (.png preview + .bin to upload).

python make_images.py [out_dir] [--font segoeui.ttf]

All three share the top of the screen (spark + "Claude Code" on black) byte for byte; they differ
only in the bottom strip, rows STRIP_TOP..134. Those rows lie in the last two 4 KB sectors of the
image in the keyboard's flash (sector 14 starts inside row 118), so a switch sends only those
sectors over 2.4G (~4 s instead of ~37 s for a whole frame, aula_24g.Dongle.upload_fast).
The background is pure black (RGB565 0x0000): text turning black again needs no erase at all.
"""
import argparse
import math
import os

from PIL import Image, ImageDraw, ImageFont

import aula_lcd

W, H, S = 240, 135, 4  # S = supersampling
BG = (0, 0, 0)
FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
STRIP_TOP = 119   # first row that may differ between states; row 119 starts at byte 57376 >= sector 14
FIRST_SECTOR = 14  # 14 * 4096 = 57344

STRIP_FONT = "seguibl.ttf"  # Segoe UI Black: the strip is only 16 rows, thin strokes do not read
TOP = {"spark": (226, 122, 86), "text": "Claude Code", "text_c": (225, 219, 208)}
STRIP = {
    # state:  (text, colour) or None for an empty (black) strip
    "working": None,
    "idle": ("ТВОЙ ХОД", (255, 40, 24)),
    "neutral": None,
}


def spark(d, cx, cy, r, color):
    """Twelve tapered rays of alternating length."""
    cx, cy, r = cx * S, cy * S, r * S
    for i in range(12):
        a = math.radians(i * 30 - 90)
        ln = r * (1.0 if i % 2 == 0 else 0.66)
        base, tip, b = r * 0.12, r * 0.05, r * 0.16
        ux, uy = math.cos(a), math.sin(a)
        px, py = -uy, ux
        d.polygon([(cx + ux * b + px * base, cy + uy * b + py * base),
                   (cx + ux * ln + px * tip, cy + uy * ln + py * tip),
                   (cx + ux * ln - px * tip, cy + uy * ln - py * tip),
                   (cx + ux * b - px * base, cy + uy * b - py * base)], fill=color)
        d.ellipse([cx + ux * ln - tip, cy + uy * ln - tip, cx + ux * ln + tip, cy + uy * ln + tip], fill=color)
    c = r * 0.22
    d.ellipse([cx - c, cy - c, cx + c, cy + c], fill=color)


def fit(font_file, text, max_w, max_h):
    """Largest font whose ink box of `text` fits max_w x max_h pixels."""
    for px in range(60, 6, -1):
        f = ImageFont.truetype(os.path.join(FONTS, font_file), px * S)
        l, t, r, b = f.getbbox(text)
        if r - l <= max_w * S and b - t <= max_h * S:
            return f, (l, t, r, b)
    raise ValueError(text)


def centred(d, font_file, text, color, cx, cy, max_w, max_h):
    f, (l, t, r, b) = fit(font_file, text, max_w, max_h)
    d.text((cx * S - (r - l) / 2 - l, cy * S - (b - t) / 2 - t), text, font=f, fill=color)


def layer(draw_fn):
    im = Image.new("RGB", (W * S, H * S), BG)
    draw_fn(ImageDraw.Draw(im))
    return im.resize((W, H), Image.LANCZOS)


def render(state, font_file="segoeui.ttf"):
    top = layer(lambda d: (spark(d, W / 2, 36, 26, TOP["spark"]),
                           centred(d, font_file, TOP["text"], TOP["text_c"], W / 2, 88, 200, 24)))
    strip = STRIP[state]
    if strip:
        bottom = layer(lambda d: centred(d, STRIP_FONT, strip[0], strip[1], W / 2, (STRIP_TOP + H) / 2, 230, 16))
    else:
        bottom = Image.new("RGB", (W, H), BG)
    out = top.copy()
    out.paste(Image.new("RGB", (W, H - STRIP_TOP), BG), (0, STRIP_TOP))  # the top layer may not reach the strip
    out.paste(bottom.crop((0, STRIP_TOP, W, H)), (0, STRIP_TOP))       # strip text may not leave it
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default=os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--font", default="segoeui.ttf")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    bins = {}
    for state in STRIP:
        img = render(state, a.font)
        img.save(os.path.join(a.out, f"{state}.png"))
        bins[state] = aula_lcd.frames_to_bin([img], [1000])
        with open(os.path.join(a.out, f"{state}.bin"), "wb") as fh:
            fh.write(bins[state])
    ref = bins["neutral"]
    for state, b in bins.items():
        diff = next((k for k in range(len(b)) if b[k] != ref[k]), None)
        if diff is not None and diff < FIRST_SECTOR * 4096:
            raise SystemExit(f"{state}: differs at byte {diff}, before sector {FIRST_SECTOR}")
        print(f"{state}: ok" + (f", differs from neutral from byte {diff} (sector {diff // 4096})" if diff else ""))


if __name__ == "__main__":
    main()
