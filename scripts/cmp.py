"""Crop-aware BEFORE | AFTER comparison images (for reviewing edits that include a crop).

Usage (Bash, after lc-env.sh):
  LCX cmp.py pair -Before B.jpg -After A.jpg [-Crop x0,x1,y0,y1] -Out OUT.jpg [-H 900]
  LCX cmp.py three -Before B.jpg -Crop "Original aspect=x0,x1,y0,y1" -Crop "Chosen=x0,x1,y0,y1" -Out OUT.jpg [-H 700]
pair:  BEFORE (the full original frame, the crop outlined in yellow, the cut area dimmed) beside AFTER
       (the edited, cropped render). Without -Crop, BEFORE is shown plain. Prints "saved WxH cut NN%".
three: one panel per repeated -Crop NAME=REGION (cut from the unedited BEFORE), then "Uncropped".
       Each panel is titled with its name and "cut NN%". Prints "saved WxH".
Regions are fractions of the frame, origin top-left. -H is the panel height in px.
Needs Pillow and numpy. Exits 2 with "bad crop: ..." on a malformed region.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lcargs import fix_argv  # noqa: E402
from lcimg import Image, ImageDraw, box, files, font, save  # noqa: E402

GAP, BAR, BG = 16, 44, (24, 24, 24)
OPTS = ["-Before", "-After", "-Crop", "-Out", "-H"]


def cut_percent(r):
    """Percent of the frame a crop r = [x0, x1, y0, y1] removes."""
    return round(100 * (1 - (r[1] - r[0]) * (r[3] - r[2])))


def region(text):
    """'x0,x1,y0,y1' -> [x0, x1, y0, y1], or None when malformed."""
    parts = [p for p in re.split(r"[,\s]+", text.strip()) if p]
    try:
        r = [float(p) for p in parts]
    except ValueError:
        return None
    if len(r) != 4 or not (0 <= r[0] < r[1] <= 1 and 0 <= r[2] < r[3] <= 1):
        return None
    return r


def scaled(im, h):
    return im.resize((max(1, round(im.width * h / im.height)), h), Image.LANCZOS)


def title(draw, xy, text, f):
    draw.text(xy, text, fill="white", font=f)


def finish(o, out):
    save(o, out, "PNG" if out.lower().endswith(".png") else "JPEG")


def pair(a, ap):
    r = None
    if a.Crop:
        if len(a.Crop) != 1 or (r := region(a.Crop[0])) is None:
            ap.error(f"bad crop: {' '.join(a.Crop)}")
    before, after = files([a.Before, a.After])
    h = max(1, a.H)
    with Image.open(before) as A, Image.open(after) as B:
        A = scaled(A.convert("RGB"), h)
        B = scaled(B.convert("RGB"), h)
    if r:
        px = box(r, A.width, A.height)
        dim = Image.blend(A, Image.new("RGB", A.size, "black"), 0.6)
        dim.paste(A.crop(px), px[:2])
        ImageDraw.Draw(dim).rectangle(px, outline=(255, 215, 0), width=3)
        A = dim
    o = Image.new("RGB", (A.width + GAP + B.width, h + BAR), BG)
    o.paste(A, (0, BAR))
    o.paste(B, (A.width + GAP, BAR))
    d, f = ImageDraw.Draw(o), font(24)
    cut = f"  (yellow = crop, cut {cut_percent(r)}%)" if r else ""
    title(d, (10, 10), "BEFORE" + cut, f)
    title(d, (A.width + GAP + 10, 10), "AFTER", f)
    finish(o, a.Out)
    print(f"saved {o.width}x{o.height}" + (f" cut {cut_percent(r)}%" if r else ""))


def three(a, ap):
    named = []
    for text in a.Crop or []:
        name, eq, reg = text.rpartition("=")
        r = region(reg) if eq and name.strip() else None
        if r is None:
            ap.error(f"bad crop: {text}")
        named.append((name.strip(), r))
    if not named:
        ap.error("three needs at least one -Crop NAME=REGION")
    (before,) = files([a.Before])
    h = max(1, a.H)
    panels = []
    with Image.open(before) as A:
        A = A.convert("RGB")
        for name, r in named:
            panels.append((f"{name}  cut {cut_percent(r)}%", scaled(A.crop(box(r, A.width, A.height)), h)))
        panels.append(("Uncropped", scaled(A, h)))
    o = Image.new("RGB", (sum(p.width for _, p in panels) + GAP * (len(panels) - 1), h + BAR), BG)
    d, f, x = ImageDraw.Draw(o), font(24), 0
    for label, p in panels:
        o.paste(p, (x, BAR))
        title(d, (x + 10, 10), label, f)
        x += p.width + GAP
    finish(o, a.Out)
    print(f"saved {o.width}x{o.height}")


def main(argv):
    ap = argparse.ArgumentParser(prog="cmp.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, h in (("pair", 900), ("three", 700)):
        p = sub.add_parser(name)
        p.add_argument("-Before", required=True)
        if name == "pair":
            p.add_argument("-After", required=True)
        p.add_argument("-Crop", action="append")
        p.add_argument("-Out", required=True)
        p.add_argument("-H", type=int, default=h)
    a = ap.parse_args(fix_argv(argv, OPTS))
    (pair if a.cmd == "pair" else three)(a, ap)


if __name__ == "__main__":
    main(sys.argv[1:])
