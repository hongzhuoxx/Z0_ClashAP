"""Generate the 256x256 Z0_ClashAP store icon (emerald / gold)."""
from PIL import Image, ImageDraw, ImageFilter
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


# Large centered emblem without a wordmark: lightning bolt flanked by Wi-Fi waves.
import math


def rounded_arc(dd, cx, cy, r, start, end, col, w):
    dd.arc(((cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S),
           start=start % 360, end=end, fill=col, width=round(w * S))
    rc = r - w / 2.0
    for ang in (start, end):
        a = math.radians(ang)
        x, y = cx + rc * math.cos(a), cy + rc * math.sin(a)
        dd.ellipse(((x - w / 2) * S, (y - w / 2) * S,
                    (x + w / 2) * S, (y + w / 2) * S), fill=col)


def arcs(dd, color_outer=EMERALD, color_inner=GOLD):
    for r, col in ((101, color_outer), (75, color_inner)):
        rounded_arc(dd, 128, 128, r, 140, 220, col, 14)
        rounded_arc(dd, 128, 128, r, 320, 400, col, 14)


img = Image.alpha_composite(img, glow_layer(arcs, 6 * S))
arcs(ImageDraw.Draw(img))

bolt = [(145, 30), (78, 137), (121, 137), (109, 226), (179, 111), (135, 111)]
bolt = [(x * S, y * S) for x, y in bolt]


def bolt_glow(dd):
    dd.polygon(bolt, fill=(245, 158, 11, 190))


img = Image.alpha_composite(img, glow_layer(bolt_glow, 7 * S))
d = ImageDraw.Draw(img)
d.polygon(bolt, fill=(245, 158, 11, 255))
d.line(bolt + [bolt[0]], fill=EMERALD, width=5 * S, joint="curve")

img = img.resize((256, 256), Image.LANCZOS)
img.save(out, optimize=True)
print("wrote", out, img.size, img.mode)
