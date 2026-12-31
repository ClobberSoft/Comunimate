"""Draw the voice bar's thermometer: the red bulb, its glow, the tube and the chat dial.

    ComunimateVoice\\.venv\\Scripts\\python.exe tools\\thermo_art.py [preview.png]

The tube is cut into nine pieces in game (Voice.lua), so its round ends keep
their shape while it gets wider or taller. EDGE must match TUBE_EDGE there.
The dial's leather wheel (art/dial) is from Profiteer's dial.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from make_icons import write_tga

MEDIA = Path(__file__).resolve().parent.parent / "Comunimate" / "Media"
S = 4  # drawn this many times bigger, then shrunk for smooth edges
GOLD = [(58, 38, 14), (214, 160, 62), (120, 80, 28)]  # outer line, rim, inner line


def shaded(size, top, bottom):
    """A top-to-bottom color fade."""
    t = np.linspace(0, 1, size[1])[:, None, None]
    rgb = np.array(top) * (1 - t) + np.array(bottom) * t
    return Image.fromarray(np.broadcast_to(rgb, (size[1], size[0], 3)).astype(np.uint8)).convert("RGBA")


def paste(img, fill, shape):
    mask = Image.new("L", img.size, 0)
    shape(ImageDraw.Draw(mask))
    img.paste(fill, (0, 0), mask)


def tube(n=128):
    """Solid, not glass: dark iron inside a gold rim."""
    w = n * S
    img = Image.new("RGBA", (w, w), (0, 0, 0, 0))

    def pill(inset):
        i = inset * S
        return lambda d: d.rounded_rectangle((i, i, w - 1 - i, w - 1 - i), radius=max(1, (n // 2 - 4 - inset) * S), fill=255)
    paste(img, Image.new("RGBA", img.size, GOLD[0]), pill(1))
    paste(img, shaded(img.size, (240, 192, 92), (140, 92, 32)), pill(3))
    paste(img, Image.new("RGBA", img.size, GOLD[0]), pill(9))
    paste(img, shaded(img.size, (20, 15, 13), (44, 34, 29)), pill(11))
    return img.resize((n, n), Image.LANCZOS)


def bulb(n=256):
    w = n * S
    img = Image.new("RGBA", (w, w), (0, 0, 0, 0))

    def disc(inset):
        i = inset * S
        return lambda d: d.ellipse((i, i, w - 1 - i, w - 1 - i), fill=255)
    paste(img, Image.new("RGBA", img.size, GOLD[0]), disc(4))
    paste(img, shaded(img.size, (246, 200, 100), (132, 86, 30)), disc(7))
    paste(img, Image.new("RGBA", img.size, GOLD[0]), disc(20))
    # Red, brighter toward the upper middle.
    y, x = np.mgrid[0:w, 0:w] / w
    d = np.clip(np.hypot(x - 0.46, y - 0.38) / 0.56, 0, 1)[..., None]
    red = np.array((232, 44, 30)) * (1 - d) + np.array((92, 8, 8)) * d
    paste(img, Image.fromarray(red.astype(np.uint8)).convert("RGBA"), disc(24))
    return img.resize((n, n), Image.LANCZOS)


def glow(n=128):
    y, x = np.mgrid[0:n, 0:n] - (n - 1) / 2
    r = np.hypot(x, y) / (n / 2)
    a = np.clip(1 - r, 0, 1) ** 1.6 * 255
    out = np.zeros((n, n, 4), np.uint8)
    out[..., :3], out[..., 3] = (255, 70, 40), a
    return Image.fromarray(out)


def nine(img, w, h, edge, corner):
    """What the game does: corners stay, the middle stretches."""
    n = img.width
    out = Image.new("RGBA", (w, h))
    xs = [(0, edge, 0, corner), (edge, n - edge, corner, w - corner), (n - edge, n, w - corner, w)]
    ys = [(0, edge, 0, corner), (edge, n - edge, corner, h - corner), (n - edge, n, h - corner, h)]
    for x0, x1, dx0, dx1 in xs:
        for y0, y1, dy0, dy1 in ys:
            if dx1 > dx0 and dy1 > dy0:
                out.paste(img.crop((x0, y0, x1, y1)).resize((dx1 - dx0, dy1 - dy0), Image.LANCZOS), (dx0, dy0))
    return out


def dial(names, at, k):
    """The dial as Dial.lua draws it. names: [(name, color, small line above or None)]"""
    import math
    from PIL import ImageFont
    face, r, strips = DIAL[0] * k, DIAL[1] * k // 2, 12
    w, h = DIAL[0] * k, DIAL[1] * k
    out = Image.new("RGBA", (w, h))
    wheel = Image.open(ART / "wheel.png").convert("RGB")
    double = Image.new("RGB", (256, 512))
    double.paste(wheel, (0, 0)), double.paste(wheel, (0, 256))
    strip = math.pi / strips
    for i in range(strips):
        v = ((i * strip + at * math.pi / 3) * r / face) % 1 * 256
        top, bottom = round(r * math.cos(i * strip)), round(r * math.cos((i + 1) * strip))
        piece = double.crop((0, int(v), 256, int(v + strip * r / face * 256) + 1)).resize((face, max(1, top - bottom)))
        out.paste(piece, ((w - face) // 2, h // 2 - top))
    turn = np.arccos(np.clip((h / 2 - np.arange(h) - .5) / r, -1, 1))
    lit = np.array(out).astype(float)
    lit[..., :3] *= (.08 + .92 * np.sin(turn))[:, None, None]
    out = Image.fromarray(lit.astype(np.uint8))
    for x in (0, w - 2 * k):
        out.paste((13, 3, 3, 255), (x, 0, x + 2 * k, h))
    for n in range(math.floor(at) - 1, math.floor(at) + 3):
        turn = (n - at) * math.pi / 3
        if abs(turn) > 1.35:
            continue
        name, color, above = names[n % len(names)]
        layer = Image.new("RGBA", (w, h))
        d = ImageDraw.Draw(layer)
        y = h // 2 + .85 * r * math.sin(turn)
        alpha = int(255 * math.cos(turn) ** 2)
        font = lambda size: ImageFont.truetype("arialbd.ttf", size * k)
        d.text((w // 2 + k, y + k + (6 * k if above else 0)), name, font=font(12), fill=(0, 0, 0, alpha), anchor="mm")
        d.text((w // 2, y + (6 * k if above else 0)), name, font=font(12), fill=(*bytes.fromhex(color), alpha), anchor="mm")
        if above:
            d.text((w // 2, y - 7 * k), above, font=font(10), fill=(255, 255, 255, alpha), anchor="mm")
        out.alpha_composite(layer)
    return out


EDGE = 60  # of 128
DIAL = 92, 68  # WIDTH, HEIGHT in Dial.lua
ART = MEDIA.parent.parent / "art" / "dial"


def main():
    t, b, g = tube(), bulb(), glow()
    write_tga(t, MEDIA / "tube.tga")
    write_tga(b.resize((128, 128), Image.LANCZOS), MEDIA / "bulb.tga")
    write_tga(g, MEDIA / "bulb_glow.tga")
    write_tga(Image.open(ART / "wheel.png").convert("RGBA"), MEDIA / "dial_wheel.tga")
    print("wrote tube, bulb, bulb_glow and dial_wheel")
    if len(sys.argv) > 1:
        preview(t, b, g, sys.argv[1])


def preview(t, b, g, path):
    """Roughly what the game shows, at double size (same measurements as Voice.lua)."""
    from PIL import ImageFont
    sys.path.insert(0, str(MEDIA.parent.parent / "ComunimateVoice"))
    import voice_wave
    k = 2
    font = ImageFont.truetype("arial.ttf", 14 * k)
    sheet = Image.new("RGBA", (510 * k, 500 * k), (62, 78, 58, 255))
    d = ImageDraw.Draw(sheet)
    rows = (("orc_male_cute", True), ("orc_male_cute", False), ("nightelf_female_epic", True), ("mic", True))
    for row, (who, loud) in enumerate(rows):
        x, y = 20 * k, (12 + row * 122) * k
        sheet.alpha_composite(nine(t, 356 * k, 38 * k, EDGE, 18 * k), (x + 34 * k, y + 17 * k))
        if loud:
            sheet.alpha_composite(g.resize((104 * k, 104 * k)), (x - 16 * k, y - 16 * k) if y > 16 * k else (x - 16 * k, 0))
        sheet.alpha_composite(b.resize((72 * k, 72 * k), Image.LANCZOS), (x, y))
        file = "mic_gold.tga" if who == "mic" else f"Mascots/{who}_{'loud' if loud else 'quiet'}.tga"
        size = (56 if who == "mic" else 50) * k
        pic = Image.open(MEDIA / file).convert("RGBA").resize((size, size), Image.LANCZOS)
        sheet.alpha_composite(pic, (x + 36 * k - size // 2, y + 36 * k - size // 2))
        wx, wy = x + 82 * k, y + 36 * k
        if loud:
            rng = np.random.default_rng(row)
            levels = np.abs(np.sin(np.arange(80) / 5.0 + row)) * rng.uniform(.25, 1, 80)
            sheet.alpha_composite(voice_wave.draw(list(levels), 288 * k, 26 * k), (wx, wy - 13 * k))
        else:
            d.text((wx, wy), "We need a tank and a healer", font=font, fill="white", anchor="lm")
            d.text((x + 356 * k, wy), "x", font=font, fill=(255, 210, 60), anchor="mm")
        names = [("Thrall", "ff80ff", "Reply"), ("Party", "aaaaff", None), ("Guild", "40ff40", None), ("Say", "ffffff", None), ("Yell", "ff4040", None)]
        sheet.alpha_composite(dial(names, (0, 1, 1.45, 2)[row], k), (x + 372 * k, y + 2 * k))
        icon = lambda name, n=21: Image.open(MEDIA / "Icons" / "ps" / f"{name}.tga").convert("RGBA").resize((n * k, n * k), Image.LANCZOS)
        if row == 2:  # something else has the controller
            sheet.alpha_composite(icon("touchpad", 26), (x + 219 * k, y + 74 * k))
            continue
        prompts = [(["dpad_vertical"], "Turn"), (["mic"], "Done" if loud else "Send"), (["mic", "mic"], "Cancel"), (["touchpad"], "Back to game")]
        small = ImageFont.truetype("arialbd.ttf", 12 * k)
        width = sum(len(i) * 21 * k + 4 * k + d.textlength(w, font=small) for i, w in prompts) + 3 * 14 * k + 28 * k
        px, py = int(x + 232 * k - width / 2), y + 78 * k
        d.rounded_rectangle((px, py, px + width, py + 36 * k), radius=4 * k, fill=(33, 26, 31), outline=(201, 166, 112), width=k)
        px += 14 * k
        for icons, word in prompts:
            for name in icons:
                sheet.alpha_composite(icon(name), (int(px), py + 7 * k))
                px += 21 * k
            d.text((px + 4 * k, py + 18 * k), word, font=small, fill=(255, 209, 0), anchor="lm")
            px += 4 * k + d.textlength(word, font=small) + 14 * k
    sheet.save(path)


if __name__ == "__main__":
    main()
