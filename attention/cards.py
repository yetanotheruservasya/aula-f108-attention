"""An app's card for the screen: its name in its colour on white, in the format the keyboard takes.
White because erased flash is white: only the pieces the letters touch have to be sent."""
import os

from aula import cable


def card_key(app):
    return "".join(c if c.isalnum() else "_" for c in app["name"])


def render_card(app, cfg):
    """240x135 white, the app's name centred in its colour. Returns (PIL image, bin bytes)."""
    from PIL import Image, ImageDraw, ImageFont
    W, H, K = 240, 135, 4  # drawn 4x larger, then scaled down: smooth letters
    path = cfg["font"] if os.path.isabs(cfg["font"]) else os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", cfg["font"])
    name = app["name"]

    def font(sz):
        f = ImageFont.truetype(path, int(sz))
        if cfg.get("font_style"):
            f.set_variation_by_name(cfg["font_style"])
        return f
    cap = int(cfg["cap_px"]) * K
    size = cap * 1.45
    for _ in range(4):  # capital letters cap_px tall, whatever the font
        f = font(size)
        _, ct, _, cb = f.getbbox("H")
        size *= cap / (cb - ct)
    while True:
        f = font(size)
        l, t, r, b = f.getbbox(name)
        if r - l <= (W - 16) * K or size < 8 * K:
            break
        size *= 0.97
    cl, ct, cr, cb = f.getbbox("H")
    big = Image.new("RGB", (W * K, H * K), (255, 255, 255))
    ImageDraw.Draw(big).text(((W * K - (r - l)) / 2 - l, H * K / 2 - (ct + cb) / 2), name, font=f,
                             fill=tuple(app.get("rgb", (40, 40, 40))))
    img = big.resize((W, H), Image.LANCZOS)
    # smoothing leaves near-white pixels around the letters: make them white, each would cost a packet
    img = img.point(lambda v: 255 if v > 235 else v)
    return img, cable.frames_to_bin([img], [1000])
