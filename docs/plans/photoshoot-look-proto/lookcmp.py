"""Prototype: BEFORE (full frame, crop box drawn, cut area dimmed) | AFTER (edited, cropped).
Usage: python -I lookcmp.py BEFORE AFTER x0,y0,x1,y1 OUT [label]
"""
import sys
from PIL import Image, ImageDraw, ImageFont

before, after, rect, out = sys.argv[1:5]
label = sys.argv[5] if len(sys.argv) > 5 else ""
x0, y0, x1, y1 = (float(v) for v in rect.split(","))
H = 900
A = Image.open(before).convert("RGB")
B = Image.open(after).convert("RGB")
A = A.resize((round(A.width * H / A.height), H), Image.LANCZOS)
B = B.resize((round(B.width * H / B.height), H), Image.LANCZOS)
# dim the area the crop removes
box = (round(x0 * A.width), round(y0 * A.height), round(x1 * A.width), round(y1 * A.height))
dim = Image.blend(A, Image.new("RGB", A.size, "black"), 0.6)
dim.paste(A.crop(box), box[:2])
d = ImageDraw.Draw(dim)
d.rectangle(box, outline=(255, 215, 0), width=3)
gap, top = 16, 44
o = Image.new("RGB", (dim.width + gap + B.width, H + top), (24, 24, 24))
o.paste(dim, (0, top))
o.paste(B, (dim.width + gap, top))
try:
    f = ImageFont.truetype("arial.ttf", 24)
except OSError:
    f = ImageFont.load_default()
lost = 1 - (x1 - x0) * (y1 - y0)
d = ImageDraw.Draw(o)
d.text((10, 10), f"BEFORE  (yellow = crop, {lost:.0%} of frame cut)", fill="white", font=f)
d.text((dim.width + gap + 10, 10), f"AFTER  {label}", fill="white", font=f)
o.save(out, "JPEG", quality=90)
print("saved", o.size)
