"""Face and background boxes, and the per-face gain table, for lightcraft:face-lift.

Usage (run with LCX, which keeps Pillow and numpy visible):
  LCX facelift.py boxes BOXES.json --faces faces-A.json faces-B.json --ids 501-503
        [--low NAME|ID:NAME ...] [--up ID:NAME ...] [--glasses NAME|ID:NAME ...] [--replace]
  LCX facelift.py draw BOXES.json --images DIR --out crops.png [--suffix nm] [--ids ...]
  LCX facelift.py set BOXES.json ID KEY x0,x1,y0,y1 [--tile crops.png.json]
  LCX facelift.py gains BOXES.json --off DIR[:SUFFIX] --on DIR[:SUFFIX] [--ids ...] [--no-cover]
  LCX facelift.py shine BOXES.json --images DIR[:SUFFIX] [--ids ...] [--hot 170] [--min 2.0] [--ignore NAME ...]

BOXES.json is {"501": {"Sarah": "x0,x1,y0,y1", "Sarah:ckL": ..., "Sarah:ckR": ..., "bg1": ..., "bg2": ...}}
in fractions of the frame. A key without ":" that isn't bg1..bg3 is a face box. "NAME:lit" and
"NAME:shadow" replace the cheek pair in the shadow test (light from above, profile faces).

boxes  builds face and cheek boxes from LightCraft's face rectangles (faces-<Name>.json, or
       faces-unnamed.json whose faces are named Face<index>, the saved
       result of the people step). Face band, as a fraction of the rect height: 0.38-0.70 by default,
       0.45-0.65 for --low (children, tilted or smiling faces), 0.45-0.56 for --up (a child looking
       up with the mouth open), 0.52-0.70 for --glasses (below the lens rim). Existing boxes are kept
       unless --replace. Background boxes are never guessed: add them with `set`.
draw   one tile per face with its boxes (yellow face, cyan cheeks), dark faces brightened, with pixel
       ticks; writes OUT.json so `set --tile` can turn tile pixels back into frame fractions.
set    stores a hand-placed box. With --tile the numbers are pixels in that face's tile picture.
gains  face before -> after on every face box, with blown %, cheek ratio, background and frame blown.
       Flags: NOT COVERED (gain within 5 %), BLOWN (over 2 %, with the clipped channels), COLOUR
       (B/R or G/R moved by more than 12 %: skin turning yellow or odd). Use it for mask off/on
       (mask-off.sh), and for before/after a look or a denoise batch (--no-cover there: a face
       that didn't change is no coverage problem).
shine  per NAME:shine box (forehead to upper lip, written by `boxes` with NAME:eyes, the eye band left
       out of the count): share of pixels with luma >= --hot and share with a channel at 255. Prints
       `ID NAME hot N.N% blown N.N% SHINE` when hot is --min % or more, else `... ok`, then `SHINE n of m faces`.
       --ignore skips the named boxes (a bauble found as a face): `ID NAME skip (ignored)`; a shine box under
       1.5 % of the frame width is skipped too: `ID NAME skip (tiny)`. Skipped boxes are not counted.
Images are DIR/ID-SUFFIX.jpg; SUFFIX defaults to the folder name.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lcargs import parse_ids  # noqa: E402

BANDS = {"adult": (0.38, 0.70), "low": (0.45, 0.65), "up": (0.45, 0.56), "glasses": (0.52, 0.70)}
BG = ("bg1", "bg2", "bg3")


def load(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def store(path, boxes):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(boxes, f, indent=0)
        f.write("\n")


def fmt(x0, x1, y0, y1):
    return ",".join(f"{min(1.0, max(0.0, v)):.3f}" for v in (x0, x1, y0, y1))


def region(text):
    r = [float(v) for v in text.split(",")]
    if len(r) != 4 or r[0] >= r[1] or r[2] >= r[3]:
        sys.exit(f"facelift: a box is x0,x1,y0,y1 with x0<x1 and y0<y1, got {text!r}")
    return r


def face_keys(entry):
    return [k for k in entry if ":" not in k and k not in BG]


def wanted(boxes, ids):
    out = parse_ids(ids) if ids else [int(k) for k in boxes]
    missing = [i for i in out if str(i) not in boxes]
    if missing:
        print("no boxes for:", ",".join(map(str, missing)))
    return [str(i) for i in out if str(i) in boxes]


def face_rects(files):
    """{"501": {"Sarah": rect}} from faces-<Name>.json files; faces.unnamed's list gives FaceN (its index)."""
    out = {}
    for path in files:
        name = os.path.splitext(os.path.basename(path))[0]
        name = name[6:] if name.startswith("faces-") else name
        d = load(path)
        res = d.get("result", d)
        for c in res.get("confirmed", []):
            out.setdefault(str(c["photo"]), {})[name] = c["rect"]
        for c in res.get("faces", []):
            out.setdefault(str(c["photo"]), {})[f"Face{c.get('index', 0)}"] = c["rect"]
    return out


def shine_boxes(r):
    w, h = r["x1"] - r["x0"], r["y1"] - r["y0"]
    return (fmt(r["x0"] + 0.15 * w, r["x0"] + 0.85 * w, r["y0"] + 0.05 * h, r["y0"] + 0.80 * h),
            fmt(r["x0"] + 0.10 * w, r["x0"] + 0.90 * w, r["y0"] + 0.30 * h, r["y0"] + 0.48 * h))


def cmd_boxes(a):
    rects, boxes = face_rects(a.faces), load(a.boxes)
    kept, narrow = 0, []
    for pid in map(str, parse_ids(a.ids)):
        if pid not in rects:
            print(f"{pid}: no tagged face (find it by eye)")
            continue
        entry = boxes.setdefault(pid, {})
        for name, r in rects[pid].items():
            if name in entry and not a.replace:
                kept += 1
                entry.setdefault(f"{name}:shine", shine_boxes(r)[0])
                entry.setdefault(f"{name}:eyes", shine_boxes(r)[1])
                continue
            keys = {name, f"{pid}:{name}"}
            kind = ("up" if f"{pid}:{name}" in a.up else "glasses" if keys & set(a.glasses)
                    else "low" if keys & set(a.low) else "adult")
            w, h = r["x1"] - r["x0"], r["y1"] - r["y0"]

            def band(fx0, fx1, fy):
                return fmt(r["x0"] + fx0 * w, r["x0"] + fx1 * w, r["y0"] + fy[0] * h, r["y0"] + fy[1] * h)

            cheek = BANDS[kind] if kind != "adult" else (0.50, 0.62)
            entry[name] = band(0.15, 0.85, BANDS[kind])
            entry[f"{name}:ckL"] = band(0.16, 0.33, cheek)
            entry[f"{name}:ckR"] = band(0.67, 0.84, cheek)
            entry[f"{name}:shine"], entry[f"{name}:eyes"] = shine_boxes(r)
            if 0.17 * w < 0.03:
                narrow.append(f"{pid} {name}")
    store(a.boxes, boxes)
    if kept:
        print(f"kept {kept} existing faces' boxes as they were (--replace rebuilds them)")
    if narrow:
        print("cheek boxes narrower than 3 % of the frame (check a second pair):", ", ".join(narrow))
    print(f"wrote {a.boxes}. Check every box on the image (draw) before measuring.")


def cmd_draw(a):
    from lcimg import Image, ImageDraw, native_path
    boxes, tiles, meta = load(a.boxes), [], {}
    folder = native_path(a.images)
    suffix = a.suffix or os.path.basename(os.path.normpath(folder))
    for pid in wanted(boxes, a.ids):
        with Image.open(os.path.join(folder, f"{pid}-{suffix}.jpg")) as src:
            im = src.convert("RGB")
        W, H = im.size
        for name in face_keys(boxes[pid]):
            x0, x1, y0, y1 = region(boxes[pid][name])
            side = max((x1 - x0) * W, (y1 - y0) * H) * 1.1
            cx, cy = (x0 + x1) / 2 * W, (y0 + y1) / 2 * H
            ox, oy = int(max(0, cx - side)), int(max(0, cy - side))
            crop = im.crop((ox, oy, int(min(W, cx + side)), int(min(H, cy + side))))
            thumb = crop.convert("L").resize((32, 32))
            if sum(thumb.tobytes()) / 1024 < 70:
                crop = crop.point(lambda v: int(255 * (v / 255) ** 0.5))
            s = 360 / max(crop.size)
            crop = crop.resize((max(1, round(crop.width * s)), max(1, round(crop.height * s))), Image.LANCZOS)
            d = ImageDraw.Draw(crop)
            for key, text in boxes[pid].items():
                if key == name or key.startswith(name + ":"):
                    b = region(text)
                    d.rectangle([(b[0] * W - ox) * s, (b[2] * H - oy) * s, (b[1] * W - ox) * s, (b[3] * H - oy) * s],
                                outline="yellow" if key == name else "cyan")
            for t in range(0, 361, 60):
                d.line([(t, 0), (t, 6)], fill="white")
                d.line([(0, t), (6, t)], fill="white")
                d.text((t + 2, 7), str(t), fill="white")
                d.text((8, t - 5), str(t), fill="white")
            tile = Image.new("RGB", (360, 384), "black")
            tile.paste(crop, (0, 24))
            ImageDraw.Draw(tile).text((4, 6), f"{pid} {name} ({(x1 - x0) * W:.0f}px box)", fill="yellow")
            tiles.append(tile)
            meta[f"{pid}:{name}"] = {"ox": ox, "oy": oy, "scale": s, "W": W, "H": H}
    if not tiles:
        sys.exit("facelift draw: no face boxes for these ids")
    cols = min(4, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 362, rows * 386), "white")
    for n, tile in enumerate(tiles):
        sheet.paste(tile, ((n % cols) * 362, (n // cols) * 386))
    out = native_path(a.out)
    sheet.save(out, "PNG")
    store(out + ".json", meta)
    print(f"saved {out}: {len(tiles)} tiles")


def cmd_set(a):
    boxes = load(a.boxes)
    x0, x1, y0, y1 = region(a.box)
    if a.tile:
        face = a.key.split(":")[0]
        t = load(a.tile).get(f"{a.id}:{face}")
        if not t:
            sys.exit(f"facelift set: no tile for {a.id} {face} in {a.tile}")
        x0, x1 = ((t["ox"] + v / t["scale"]) / t["W"] for v in (x0, x1))
        y0, y1 = ((t["oy"] + v / t["scale"]) / t["H"] for v in (y0, y1))
    boxes.setdefault(str(a.id), {})[a.key] = fmt(x0, x1, y0, y1)
    store(a.boxes, boxes)
    print(a.id, a.key, boxes[str(a.id)][a.key])


def measure_image(path, entry):
    """{key: (luma mean, blown %, clipped channels, mean R, mean G, mean B)}; "frame" is the whole image."""
    from lcimg import box, gray, load_rgb, np
    rgb = load_rgb(path)
    H, W = rgb.shape[:2]
    out = {}
    for key, text in list(entry.items()) + [("frame", "0,1,0,1")]:
        left, top, right, bottom = box(region(text), W, H)
        c = rgb[top:bottom, left:right]
        if c.size == 0:
            sys.exit(f"facelift: box {key} {text} is empty on {path}")
        hit = c == 255
        channels = "".join(n for n, i in zip("RGB", range(3)) if hit[..., i].any())
        mean = c.reshape(-1, 3).mean(axis=0, dtype=np.float64)
        out[key] = (float(gray(c).mean(dtype=np.float64)), 100.0 * float(hit.any(axis=-1).mean()), channels,
                    float(mean[0]), float(mean[1]), float(mean[2]))
    return out


def colour_shift(a, b):
    """Largest relative change of G/R or B/R between two measurements of one box."""
    if min(a[3], b[3]) < 5:
        return 0.0
    shifts = []
    for i in (4, 5):
        before, after = a[i] / a[3], b[i] / b[3]
        if before > 0.02:
            shifts.append(after / before - 1)
    return max(shifts, key=abs, default=0.0)


def background(m):
    vals = sorted(m[k][0] for k in BG if k in m)
    if not vals:
        return None
    return vals[1] if len(vals) == 3 else sum(vals) / len(vals)


def cheeks(m, name):
    for a, b in (("lit", "shadow"), ("ckL", "ckR")):
        if f"{name}:{a}" in m and f"{name}:{b}" in m:
            x, y = m[f"{name}:{a}"][0], m[f"{name}:{b}"][0]
            lit, dark = max(x, y), min(x, y)
            return lit, dark, dark / lit if lit else 0.0
    return None


def folder_suffix(spec):
    from lcimg import native_path
    folder, sep, suffix = spec.rpartition(":")
    if not sep or len(folder) < 2 or "/" in suffix or "\\" in suffix:  # no suffix, or a drive letter
        folder, suffix = spec, ""
    folder = native_path(folder)
    return folder, suffix or os.path.basename(os.path.normpath(folder))


def cmd_gains(a):
    boxes = load(a.boxes)
    off, on = folder_suffix(a.off), folder_suffix(a.on)
    skipped = []
    for pid in wanted(boxes, a.ids):
        renders = [os.path.join(folder, f"{pid}-{suffix}.jpg") for folder, suffix in (off, on)]
        missing = [r for r in renders if not os.path.isfile(r)]
        if missing:
            print(f"{pid}  skipped: no {missing[0]}")
            skipped.append(pid)
            continue
        before, after = (measure_image(r, boxes[pid]) for r in renders)
        bg0, bg1 = background(before), background(after)
        head = f"{pid}  frame blown {before['frame'][1]:.2f} -> {after['frame'][1]:.2f} %"
        if bg0 is not None:
            head += f"  bg {bg0:.0f} -> {bg1:.0f}"
        print(head)
        for name in face_keys(boxes[pid]):
            x, y = before[name], after[name]
            gain = (y[0] / x[0] - 1) if x[0] else 0.0
            line = f"  {name}  face {x[0]:.0f} -> {y[0]:.0f} ({gain * 100:+.0f}%)  blown {x[1]:.1f} -> {y[1]:.1f} %"
            if bg0 and bg1:
                line += f"  of bg {x[0] / bg0 * 100:.0f} -> {y[0] / bg1 * 100:.0f} %"
            c0, c1 = cheeks(before, name), cheeks(after, name)
            if c0:
                line += f"  cheeks {c0[0]:.0f}/{c0[1]:.0f}={c0[2]:.2f} -> {c1[0]:.0f}/{c1[1]:.0f}={c1[2]:.2f}"
            if abs(gain) < 0.05 and not a.no_cover:
                line += "  NOT COVERED"
            if y[1] > 2:
                line += f"  BLOWN ({y[2]})"
            shift = colour_shift(x, y)
            if abs(shift) > 0.12:
                line += f"  COLOUR {shift * 100:+.0f}%"
            if a.no_cover or abs(shift) > 0.12:
                line += f"  RGB {x[3]:.0f}/{x[4]:.0f}/{x[5]:.0f} -> {y[3]:.0f}/{y[4]:.0f}/{y[5]:.0f}"
            print(line)
    if skipped:
        sys.exit(f"facelift: not measured (render missing): {','.join(skipped)}")


def cmd_shine(a):
    from lcimg import box, gray, load_rgb, np
    boxes = load(a.boxes)
    folder, suffix = folder_suffix(a.images)
    flagged = total = 0
    skipped = []
    ids = list(wanted(boxes, a.ids))
    for pid in ids:
        path = os.path.join(folder, f"{pid}-{suffix}.jpg")
        if not os.path.isfile(path):
            print(f"{pid}  skipped: no {path}")
            skipped.append(pid)
            continue
        entry = boxes[pid]
        rgb = load_rgb(path)
        H, W = rgb.shape[:2]
        names = [k[:-6] for k in entry if k.endswith(":shine")]
        for name in face_keys(entry):
            if f"{name}:shine" not in entry:
                print(f"{pid} {name} no shine box (re-run boxes)")
        for name in names:
            if name in a.ignore:
                print(f"{pid} {name} skip (ignored)")
                continue
            sb = region(entry[f"{name}:shine"])
            if (sb[1] - sb[0]) < 0.015:
                print(f"{pid} {name} skip (tiny)")
                continue
            left, top, right, bottom = box(sb, W, H)
            counted = np.zeros((H, W), dtype=bool)
            counted[top:bottom, left:right] = True
            if f"{name}:eyes" in entry:
                el, et, er, eb = box(region(entry[f"{name}:eyes"]), W, H)
                counted[et:eb, el:er] = False
            n = int(counted.sum())
            if n == 0:
                sys.exit(f"facelift: shine box {name} {entry[f'{name}:shine']} is empty on {path}")
            px = rgb[counted]
            hot = 100.0 * float((gray(px) >= a.hot).mean())
            blown = 100.0 * float((px == 255).any(axis=-1).mean())
            flag = hot >= a.min
            total += 1
            flagged += flag
            print(f"{pid} {name} hot {hot:.1f}% blown {blown:.1f}% {'SHINE' if flag else 'ok'}")
    known = {k[:-6] for pid in ids for k in boxes[pid] if k.endswith(":shine")}
    for name in a.ignore:
        if name not in known:
            print(f"WARN --ignore {name}: no such shine box")
    print(f"SHINE {flagged} of {total} faces")
    if skipped:
        sys.exit(f"facelift: not measured (render missing): {','.join(skipped)}")


def main(argv):
    ap = argparse.ArgumentParser(prog="facelift.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("boxes")
    p.add_argument("boxes")
    p.add_argument("--faces", nargs="+", required=True)
    p.add_argument("--ids", nargs="+", required=True)
    p.add_argument("--low", nargs="+", default=[])
    p.add_argument("--up", nargs="+", default=[])
    p.add_argument("--glasses", nargs="+", default=[])
    p.add_argument("--replace", action="store_true")
    p.set_defaults(fn=cmd_boxes)
    p = sub.add_parser("draw")
    p.add_argument("boxes")
    p.add_argument("--images", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--suffix", default="")
    p.add_argument("--ids", nargs="+")
    p.set_defaults(fn=cmd_draw)
    p = sub.add_parser("set")
    p.add_argument("boxes")
    p.add_argument("id", type=int)
    p.add_argument("key")
    p.add_argument("box")
    p.add_argument("--tile")
    p.set_defaults(fn=cmd_set)
    p = sub.add_parser("gains")
    p.add_argument("boxes")
    p.add_argument("--off", required=True)
    p.add_argument("--on", required=True)
    p.add_argument("--ids", nargs="+")
    p.add_argument("--no-cover", action="store_true", help="no NOT COVERED flag (look or denoise compare)")
    p.set_defaults(fn=cmd_gains)
    p = sub.add_parser("shine")
    p.add_argument("boxes")
    p.add_argument("--images", required=True)
    p.add_argument("--ids", nargs="+")
    p.add_argument("--hot", type=float, default=170, help="luma at or above this counts as hot (shine.hot_luma)")
    p.add_argument("--min", type=float, default=2.0, help="hot %% at or above this is flagged SHINE")
    p.add_argument("--ignore", nargs="+", default=[], metavar="NAME", help="box names to skip")
    p.set_defaults(fn=cmd_shine)
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main(sys.argv[1:])
