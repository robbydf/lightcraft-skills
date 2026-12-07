"""Propose a crop that never cuts a person (standard library only).

Usage:
  cropfit.py -W 4608 -H 3072 -Keep 0.2,0.8,0.1,0.95 -Avoid 0,0.08,0,1 -Avoid 0.9,1,0,1
  cropfit.py -W 4608 -H 3072 -Faces faces-unnamed.json -Faces faces-Ana.json -Id 38 -Avoid 0,0.1,0,1

Regions are `x0,x1,y0,y1` (fractions, origin top-left); -Keep, -Avoid and -Faces repeat.
-Faces (with -Id) adds a body box for every face rect of photo N in saved `faces.person` /
`faces.unnamed` outputs. Options: -MaxCut 35 (percent), -Margin 0.03 (of the short edge),
-Aspect original|free, -Floor 0.8 (frame fraction: caps the bottom of every body box made from -Faces,
for seated or kneeling people whose 7.5*h box would run to the frame bottom; -Keep boxes are not capped).
Output lines:
  CROP x0,x1,y0,y1 cut NN% aspect W:H avoid_overlap NN% [(avoid K)] lc=[x0,y0,x1,y1]
      avoid_overlap is the share of the total avoid area inside the crop; K is the 1-based -Avoid
      (command-line order) that overlaps the crop most, shown when avoid_overlap > 0
  KEEP x0,x1,y0,y1                      one per keep box used (given and grown)
  OVER_CAP needs NN% rect ... lc=[...]  original-aspect crop that clears all avoid area, past the cap
  ASPECT free rect ... cut NN% aspect 1.35 avoid_overlap NN% lc=[...]   free-aspect crop within the cap, less avoid
      overlap; the aspect is width:height after the cut
Exit 2 on bad input.

Keep containment: the search runs on an integer grid of 0.005. The keep boxes (plus margin, clamped)
are rounded outward to the grid, and a candidate rect is only considered when it contains that
rounded union and lies inside the frame, so a person box is never cut. The full frame always qualifies.
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lcargs  # noqa: E402

N = 200                      # grid steps per axis (0.005)
EPS = 1e-6


def die(msg):
    print(msg, file=sys.stderr)
    sys.exit(2)


def parse_region(text):
    try:
        v = [float(t) for t in text.split(",")]
    except ValueError:
        v = []
    if len(v) != 4 or not (0 <= v[0] < v[1] <= 1 and 0 <= v[2] < v[3] <= 1):
        die(f"bad region: {text}")
    return v


def body_box(rect, floor=None):
    """Face rect dict -> body box [x0,x1,y0,y1], clamped to the frame; bottom capped at `floor` if given."""
    w, h = rect["x1"] - rect["x0"], rect["y1"] - rect["y0"]
    c = lambda v: min(1.0, max(0.0, v))
    b = [c(rect["x0"] - 1.2 * w), c(rect["x1"] + 1.2 * w), c(rect["y0"] - 0.35 * h), c(rect["y1"] + 7.5 * h)]
    return b if floor is None else b[:3] + [min(b[3], floor)]


def face_rects(paths, photo):
    """Rect dicts for `photo` from saved faces.person / faces.unnamed outputs."""
    out = []
    for p in paths:
        try:
            with open(lcargs.native_path(p), encoding="utf-8-sig") as f:
                d = json.load(f)
            if not d.get("ok", True):
                raise ValueError("not ok")
            r = d.get("result", d)
            faces = r["confirmed"] if isinstance(r.get("confirmed"), list) else r["faces"]
            for fc in faces:
                if str(fc.get("photo")) == str(photo):
                    r = fc["rect"]
                    if not _valid(r["x0"], r["x1"], r["y0"], r["y1"]):
                        raise ValueError("bad rect")
                    out.append(r)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            die(f"bad faces file: {p}")
    return out


def _valid(x0, x1, y0, y1):
    try:
        return 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1
    except TypeError:
        return False


def _lo(v):
    return max(0, math.floor(v * N + EPS))


def _hi(v):
    return min(N, math.ceil(v * N - EPS))


class _Avoid:
    """Avoid boxes as a union of grid cells with a 2D prefix sum for O(1) overlap queries."""

    def __init__(self, avoid):
        cells = [[0] * N for _ in range(N)]
        for x0, x1, y0, y1 in avoid:
            for y in range(_lo(y0), _hi(y1)):
                row = cells[y]
                for x in range(_lo(x0), _hi(x1)):
                    row[x] = 1
        self.p = [[0] * (N + 1) for _ in range(N + 1)]
        for y in range(N):
            run = 0
            for x in range(N):
                run += cells[y][x]
                self.p[y + 1][x + 1] = self.p[y][x + 1] + run
        self.total = self.p[N][N]
        self.edges_x = sorted({v for b in avoid for v in (_lo(b[0]), _hi(b[1]))})
        self.edges_y = sorted({v for b in avoid for v in (_lo(b[2]), _hi(b[3]))})

    def inside(self, x0, y0, x1, y1):
        p = self.p
        return p[y1][x1] - p[y0][x1] - p[y1][x0] + p[y0][x0]


def _union(keep, margin, w, h):
    mx, my = margin * min(w, h) / w, margin * min(w, h) / h
    x0 = min(k[0] for k in keep) - mx
    x1 = max(k[1] for k in keep) + mx
    y0 = min(k[2] for k in keep) - my
    y1 = max(k[3] for k in keep) + my
    return _lo(x0), _hi(x1), _lo(y0), _hi(y1)    # outward-rounded grid cells


def _worst(avoid, rect):
    """1-based index of the avoid box overlapping rect [x0,x1,y0,y1] most (grid cells), or None."""
    best, idx = 0, None
    for i, (x0, x1, y0, y1) in enumerate(avoid, 1):
        ox = max(0, min(_hi(x1), _hi(rect[1])) - max(_lo(x0), _lo(rect[0])))
        oy = max(0, min(_hi(y1), _hi(rect[3])) - max(_lo(y0), _lo(rect[2])))
        if ox * oy > best:
            best, idx = ox * oy, i
    return idx


def _pct(inside, total):
    return round(100 * inside / total) if total else 0


def _search_square(av, u, n_hi, n_lo):
    """Original aspect: scale n/N from n_hi down to n_lo. Best = (inside, -n, ...)."""
    ux0, ux1, uy0, uy1 = u
    best = None
    for n in range(n_hi, n_lo - 1, -1):
        xa, xb = max(0, ux1 - n), min(ux0, N - n)
        ya, yb = max(0, uy1 - n), min(uy0, N - n)
        if xa > xb or ya > yb:
            continue
        for y0 in range(ya, yb + 1):
            for x0 in range(xa, xb + 1):
                v = av.inside(x0, y0, x0 + n, y0 + n)
                if best is None or v < best[0]:
                    best = (v, n, x0, y0)
        if best and best[0] == 0:
            break
    return best


def _candidates(lo, hi, edges, size):
    c = {lo, hi}
    for e in edges:
        c.update((e, e - size))
    return sorted(v for v in c if lo <= v <= hi)


def _search_free(av, u, min_area):
    """Independent width and height with area >= min_area. Best = (inside, -area, w, h, x0, y0).
    The overlap is piecewise bilinear in the position, so only range ends and avoid-box edges matter."""
    ux0, ux1, uy0, uy1 = u
    best = None
    for w in range(max(1, ux1 - ux0), N + 1):
        for h in range(max(1, uy1 - uy0, -(-min_area // w)), N + 1):
            xa, xb = max(0, ux1 - w), min(ux0, N - w)
            ya, yb = max(0, uy1 - h), min(uy0, N - h)
            if xa > xb or ya > yb:
                continue
            for y0 in _candidates(ya, yb, av.edges_y, h):
                for x0 in _candidates(xa, xb, av.edges_x, w):
                    v = av.inside(x0, y0, x0 + w, y0 + h)
                    if best is None or v < best[0] or (v == best[0] and w * h > best[1]):
                        best = (v, w * h, w, h, x0, y0)
    return best


def _rect(x0, y0, w, h):
    return [x0 / N, (x0 + w) / N, y0 / N, (y0 + h) / N]


def fit(w, h, keep, avoid, max_cut=35, margin=0.03, aspect="original"):
    if not keep:
        raise ValueError("no keep box")
    if not (math.isfinite(margin) and margin >= 0):
        raise ValueError("bad margin")
    if not (math.isfinite(max_cut) and 0 <= max_cut < 100):
        raise ValueError("bad maxcut")
    u = _union(keep, margin, w, h)
    av = _Avoid(avoid)
    n_min = math.ceil(N * math.sqrt(max(0.0, 1 - max_cut / 100)) - EPS)
    sq = _search_square(av, u, N, max(1, n_min))          # n = N always qualifies
    over_cap = alt = None
    if aspect == "free":
        free = _search_free(av, u, math.ceil(N * N * (1 - max_cut / 100) - EPS))
        _, area, fw, fh, fx, fy = free
        rect, inside, cut = _rect(fx, fy, fw, fh), free[0], round(100 * (1 - area / (N * N)))
    else:
        inside, n, x0, y0 = sq
        rect, cut = _rect(x0, y0, n, n), round(100 * (1 - (n / N) ** 2))
    if inside > 0:
        far = _search_square(av, u, N, 1)
        if far and far[0] == 0:
            _, n, x0, y0 = far
            over_cap = {"rect": _rect(x0, y0, n, n), "cut": round(100 * (1 - (n / N) ** 2))}
        if aspect != "free":
            free = _search_free(av, u, math.ceil(N * N * (1 - max_cut / 100) - EPS))
            if free and free[0] < inside:
                alt = {"rect": _rect(free[4], free[5], free[2], free[3]),
                       "cut": round(100 * (1 - free[1] / (N * N))), "avoid_left": _pct(free[0], av.total)}
    return {"rect": rect, "cut": cut, "avoid_left": _pct(inside, av.total), "over_cap": over_cap, "aspect_alt": alt,
            "avoid_idx": _worst(avoid, rect) if inside else None}


def aspect_label(w, h):
    g = math.gcd(w, h)
    a, b = w // g, h // g
    return f"{a}:{b}" if max(a, b) <= 20 else f"{w / h:.2f}:1"


def fmt(r):
    return ",".join(f"{v:.3f}" for v in r)


def lc(r):
    return f"lc=[{r[0]:.3f},{r[2]:.3f},{r[1]:.3f},{r[3]:.3f}]"


def main(argv):
    opts = ["-W", "-H", "-Keep", "-Faces", "-Id", "-Avoid", "-MaxCut", "-Margin", "-Aspect", "-Floor"]
    ap = argparse.ArgumentParser(prog="cropfit.py", allow_abbrev=False, add_help=False)
    ap.add_argument("-W", type=int, required=True)
    ap.add_argument("-H", type=int, required=True)
    ap.add_argument("-Keep", action="append", default=[])
    ap.add_argument("-Faces", action="append", default=[])
    ap.add_argument("-Id", type=int)
    ap.add_argument("-Avoid", action="append", default=[])
    ap.add_argument("-MaxCut", type=float, default=35)
    ap.add_argument("-Margin", type=float, default=0.03)
    ap.add_argument("-Aspect", choices=["original", "free"], default="original")
    ap.add_argument("-Floor", type=float)
    a = ap.parse_args(lcargs.fix_argv(argv, opts))
    if a.Floor is not None and not (math.isfinite(a.Floor) and 0 < a.Floor <= 1):
        die("bad floor")
    if a.W <= 0 or a.H <= 0:
        die("bad frame size")
    if not (math.isfinite(a.Margin) and a.Margin >= 0):
        die("bad margin")
    if not (math.isfinite(a.MaxCut) and 0 <= a.MaxCut < 100):
        die("bad maxcut")
    keep = [parse_region(t) for t in a.Keep]
    avoid = [parse_region(t) for t in a.Avoid]
    grown = []
    if a.Faces:
        if a.Id is None:
            die("-Faces needs -Id")
        for p in a.Faces:
            for r in face_rects([p], a.Id):
                b = body_box(r, a.Floor)
                if a.Floor is not None and a.Floor < r["y1"]:
                    die(f"-Floor {a.Floor} is above a face (bottom {r['y1']:.3f}): set it at the lowest foot of anyone")
                if not _valid(*b):
                    die(f"bad faces file: {p}")
                grown.append(b)
    keep += grown
    if not keep:
        die("no keep box")
    res = fit(a.W, a.H, keep, avoid, a.MaxCut, a.Margin, a.Aspect)
    r = res["rect"]
    if a.Aspect == "free":
        label = aspect_label(round((r[1] - r[0]) * a.W), round((r[3] - r[2]) * a.H))
    else:
        label = aspect_label(a.W, a.H)
    which = f" (avoid {res['avoid_idx']})" if res["avoid_left"] > 0 and res["avoid_idx"] else ""
    print(f"CROP {fmt(r)} cut {res['cut']}% aspect {label} avoid_overlap {res['avoid_left']}%{which} {lc(r)}")
    for k in keep:
        print(f"KEEP {fmt(k)}")
    if res["over_cap"]:
        o = res["over_cap"]
        print(f"OVER_CAP needs {o['cut']}% rect {fmt(o['rect'])} {lc(o['rect'])}")
    if res["aspect_alt"]:
        s = res["aspect_alt"]
        sr = s["rect"]
        asp = (sr[1] - sr[0]) * a.W / ((sr[3] - sr[2]) * a.H)
        print(f"ASPECT free rect {fmt(sr)} cut {s['cut']}% aspect {asp:.2f} avoid_overlap {s['avoid_left']}% {lc(sr)}")


if __name__ == "__main__":
    main(sys.argv[1:])
