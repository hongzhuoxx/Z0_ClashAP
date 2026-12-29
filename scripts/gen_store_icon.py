"""Generate the 256x256 Z0_ClashAP store icon (v0.1.5 non-root: deep teal-slate tile, emerald / gold, zero overlap)."""
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import sys

S = 4  # supersampling
W = 256 * S
out = sys.argv[1] if len(sys.argv) > 1 else "assets/store_icon_256.png"

img = Image.new("RGBA", (W, W), (0, 0, 0, 0))

# Background: vertical gradient, deep teal-slate -> near black, inside a rounded tile
grad = Image.new("RGBA", (W, W))
gd = ImageDraw.Draw(grad)
top, bot = (15, 46, 46), (4, 16, 18)
for y in range(W):
    t = y / (W - 1)
    c = tuple(int(top[i] * (1 - t) + bot[i] * t) for i in range(3)) + (255,)
    gd.line([(0, y), (W, y)], fill=c)

mask = Image.new("L", (W, W), 0)
md = ImageDraw.Draw(mask)
pad = 6 * S
md.rounded_rectangle((pad, pad, W - pad, W - pad), radius=54 * S, fill=255)
img.paste(grad, (0, 0), mask)

# Glows: gold lower-left, emerald upper-right
glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
gdw = ImageDraw.Draw(glow)
gdw.ellipse((-40 * S, 120 * S, 150 * S, 310 * S), fill=(245, 158, 11, 105))
gdw.ellipse((120 * S, -50 * S, 310 * S, 140 * S), fill=(16, 185, 129, 110))
glow = glow.filter(ImageFilter.GaussianBlur(28 * S))
glow.putalpha(Image.composite(glow.getchannel("A"), Image.new("L", (W, W), 0), mask))
img = Image.alpha_composite(img, glow)

# Tile border: emerald-to-gold gradient stroke
border = Image.new("RGBA", (W, W))
bd = ImageDraw.Draw(border)
for y in range(W):
    t = y / (W - 1)
    a, b = (52, 211, 153), (251, 191, 36)
    c = tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3)) + (255,)
    bd.line([(0, y), (W, y)], fill=c)
ring = Image.new("L", (W, W), 0)
rd = ImageDraw.Draw(ring)
rd.rounded_rectangle((pad, pad, W - pad, W - pad), radius=54 * S, outline=255, width=5 * S)
img.paste(border, (0, 0), ring)

EMERALD = (52, 211, 153, 255)
GOLD = (251, 191, 36, 255)
WHITE = (240, 253, 244, 255)


def glow_layer(draw_fn, blur):
    layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(layer))
    return layer.filter(ImageFilter.GaussianBlur(blur))


# Zone 1 (Top): Wi-Fi AP arcs, y ~ 26..83
cx, cy = 128 * S, 76 * S


def arcs(dd, color_outer=EMERALD, color_inner=GOLD):
    for r, col, wdt in ((50, color_outer, 8), (34, color_inner, 8), (18, color_outer, 8)):
        dd.arc((cx - r * S, cy - r * S, cx + r * S, cy + r * S), start=225, end=315, fill=col, width=wdt * S)
    dd.ellipse((cx - 5.5 * S, cy - 5.5 * S, cx + 5.5 * S, cy + 5.5 * S), fill=WHITE)


img = Image.alpha_composite(img, glow_layer(arcs, 5 * S))
arcs(ImageDraw.Draw(img))

# Zone 2 (Middle): Lightning bolt, y = 96..178 (clear gap from both arcs and wordmark)
bolt = [(134, 96), (96, 143), (124, 143), (118, 178), (160, 129), (132, 129)]
bolt = [(x * S, y * S) for x, y in bolt]


def bolt_glow(dd):
    dd.polygon(bolt, fill=(245, 158, 11, 190))


img = Image.alpha_composite(img, glow_layer(bolt_glow, 7 * S))
d = ImageDraw.Draw(img)
d.polygon(bolt, fill=(245, 158, 11, 255))
d.line(bolt + [bolt[0]], fill=EMERALD, width=14, joint="curve")

# Zone 3 (Bottom): Wordmark, y = 194..224
font = None
for fp in (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
):
    try:
        font = ImageFont.truetype(fp, 26 * S)
        break
    except OSError:
        pass
if font:
    text = "Z0_ClashAP"
    bbox = d.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    x = (W - tw) / 2 - bbox[0]
    y = 195 * S - bbox[1]
    d.text((x + 2 * S, y + 2 * S), text, font=font, fill=(0, 0, 0, 170))
    d.text((x, y), text, font=font, fill=WHITE)

img = img.resize((256, 256), Image.LANCZOS)
img.save(out, optimize=True)
print("wrote", out, img.size, img.mode, "font:", bool(font))
