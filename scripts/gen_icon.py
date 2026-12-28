"""Generate crisp 90x90 RGBA APPLaunch icon for ClashAP."""
from PIL import Image, ImageDraw
import sys

out_path = sys.argv[1]
size = 90
img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
draw = ImageDraw.Draw(img)

# Rounded dark navy tile with subtle border
draw.rounded_rectangle((4, 4, 86, 86), radius=18, fill=(13, 21, 40, 255), outline=(56, 189, 248, 220), width=2)

# Wi-Fi AP arcs at top-right (sky blue)
draw.arc((24, 14, 74, 64), start=225, end=315, fill=(56, 189, 248, 255), width=4)
draw.arc((33, 23, 65, 55), start=225, end=315, fill=(16, 185, 129, 255), width=4)

# Shield / Lightning bolt center-bottom (emerald + cyan)
bolt = [(46, 30), (31, 52), (43, 52), (38, 74), (60, 46), (47, 46)]
draw.polygon(bolt, fill=(16, 185, 129, 255))
draw.line(bolt + [bolt[0]], fill=(224, 242, 254, 255), width=2)

img.save(out_path)
print("Generated icon:", out_path)
