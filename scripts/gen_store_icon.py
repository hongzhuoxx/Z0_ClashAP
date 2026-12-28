"""Generate the 256x256 ClashAP store icon (dark navy tile, neon cyan / purple)."""
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import sys

S = 4  # supersampling
W = 256 * S
out = sys.argv[1] if len(sys.argv) > 1 else "assets/store_icon_256.png"

img = Image.new("RGBA", (W, W), (0, 0, 0, 0))

# Background: vertical gradient, deep navy -> near black, inside a rounded tile
grad = Image.new("RGBA", (W, W))
gd = ImageDraw.Draw(grad)
top, bot = (22, 30, 62), (7, 10, 24)
for y in range(W):
    t = y / (W - 1)
    c = tuple(int(top[i] * (1 - t) + bot[i] * t) for i in range(3)) + (255,)
    gd.line([(0, y), (W, y)], fill=c)

mask = Image.new("L", (W, W), 0)
md = ImageDraw.Draw(mask)
pad = 6 * S
md.rounded_rectangle((pad, pad, W - pad, W - pad), radius=54 * S, fill=255)
img.paste(grad, (0, 0), mask)

# Neon glows: purple lower-left, cyan upper-right
glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
gdw = ImageDraw.Draw(glow)
gdw.ellipse((-40 * S, 120 * S, 150 * S, 310 * S), fill=(168, 85, 247, 120))
gdw.ellipse((120 * S, -50 * S, 310 * S, 140 * S), fill=(34, 211, 238, 110))
glow = glow.filter(ImageFilter.GaussianBlur(28 * S))
glow.putalpha(Image.composite(glow.getchannel("A"), Image.new("L", (W, W), 0), mask))
img = Image.alpha_composite(img, glow)

# Tile border: cyan-to-purple gradient stroke
border = Image.new("RGBA", (W, W))
bd = ImageDraw.Draw(border)
for y in range(W):
    t = y / (W - 1)
    a, b = (34, 211, 238), (192, 132, 252)
    c = tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3)) + (255,)
    bd.line([(0, y), (W, y)], fill=c)
ring = Image.new("L", (W, W), 0)
rd = ImageDraw.Draw(ring)
rd.rounded_rectangle((pad, pad, W - pad, W - pad), radius=54 * S, outline=255, width=5 * S)
img.paste(border, (0, 0), ring)

d = ImageDraw.Draw(img)
CYAN = (34, 211, 238, 255)
PURPLE = (192, 132, 252, 255)
WHITE = (236, 254, 255, 255)

def glow_layer(draw_fn, blur):
    layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(layer))
    return layer.filter(ImageFilter.GaussianBlur(blur))

# Wi-Fi AP arcs, centred above the bolt
cx, cy = 128 * S, 92 * S
def arcs(dd, color_outer=CYAN, color_inner=PURPLE):
    for r, col, wdt in ((62, color_outer, 11), (40, color_inner, 11), (18, color_outer, 11)):
        dd.arc((cx - r * S, cy - r * S, cx + r * S, cy + r * S), start=225, end=315, fill=col, width=wdt * S)
    dd.ellipse((cx - 7 * S, cy - 7 * S, cx + 7 * S, cy + 7 * S), fill=WHITE)

img = Image.alpha_composite(img, glow_layer(arcs, 6 * S))
arcs(ImageDraw.Draw(img))

# Lightning bolt (proxy speed), purple fill with cyan outline
bolt = [(138, 92), (88, 166), (122, 166), (108, 226), (172, 146), (136, 146)]
bolt = [(x * S, y * S) for x, y in bolt]
def bolt_glow(dd):
    dd.polygon(bolt, fill=(168, 85, 247, 200))
img = Image.alpha_composite(img, glow_layer(bolt_glow, 8 * S))
d = ImageDraw.Draw(img)
d.polygon(bolt, fill=(147, 51, 234, 255))
d.line(bolt + [bolt[0]], fill=CYAN, width=4 * S, joint="curve")

# Wordmark
font = None
for fp in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
           "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
    try:
        font = ImageFont.truetype(fp, 30 * S)
        break
    except OSError:
        pass
if font:
    text = "ClashAP"
    tw = d.textlength(text, font=font)
    x = (W - tw) / 2
    y = 196 * S
    # subtle shadow for contrast
    d.text((x + 2 * S, y + 2 * S), text, font=font, fill=(0, 0, 0, 160))
    d.text((x, y), text, font=font, fill=WHITE)

img = img.resize((256, 256), Image.LANCZOS)
img.save(out, optimize=True)
print("wrote", out, img.size, img.mode, "font:", bool(font))
