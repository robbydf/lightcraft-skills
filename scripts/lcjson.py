"""Read LightCraft CLI output (JSON on stdin) for the edit skill: history cursor, crop, masks.

Usage (pipe one CLI call into it; standard library only, run with python -I):
  "$CLI" run --connect history.list id=ID  | python -I "$LC_SCRIPTS/lcjson.py" cursor   # 12, or null
  "$CLI" run --connect develop.get id=ID   | python -I "$LC_SCRIPTS/lcjson.py" crop     # angle, crop %
  "$CLI" run --connect develop.get id=ID   | python -I "$LC_SCRIPTS/lcjson.py" masks    # mask count
  "$CLI" run --connect develop.get id=ID   | python -I "$LC_SCRIPTS/lcjson.py" geometry # upright etc.
  "$CLI" run --connect develop.get id=ID   | python -I "$LC_SCRIPTS/lcjson.py" seg NAME # "MASKID PARTS READY"
                                             (the mask called NAME; READY = parts with SAM `seg` data;
                                             "none 0 -1" without one, so PARTS == READY is never true)
  "$CLI" run --connect develop.get id=ID   | python -I "$LC_SCRIPTS/lcjson.py" amounts  # "1:100 2:80" per mask (amounts NAME: only those)
  "$CLI" run --connect develop.get id=ID   | python -I "$LC_SCRIPTS/lcjson.py" dncheck BEFORE.json AMOUNT
                                             (only denoise and its noise reduction may differ; exit 1 if not)
  "$CLI" run --connect photo.allMetadata id=ID | python -I "$LC_SCRIPTS/lcjson.py" iso

The CLI prints a blank line or several JSON lines (one per command, e.g. after library.select); this
reads the last line whose "command" matches, so `library.select 'ids=[ID]' history.list` works too.
`crop` prints e.g. `angle=-3.75 crop_per_edge=4.5% area_kept=82.0% constrain_crop=true upright=off`:
crop_per_edge is the largest of the four edges' cut, in % of the frame. Exit 1 with a message if the
command failed or the output has no such result (the last matching line counts).
"""
import json
import sys

WANT = {"cursor": "history.list", "crop": "develop.get", "masks": "develop.get", "geometry": "develop.get",
        "seg": "develop.get", "amounts": "develop.get", "dncheck": "develop.get", "iso": "photo.allMetadata"}
ARGC = {"seg": 2, "dncheck": 3}
DENOISE_KEYS = {"enhance.denoise", "enhance.denoise_on", "detail.nr_luminance", "detail.nr_color"}


def result(text, command):
    found = None
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if o.get("command") == command:
            found = o  # the last matching line wins
    if found is None:
        sys.exit(f"lcjson: no {command} result in the input")
    if not found.get("ok", True):
        sys.exit(f"lcjson: {command} failed: {found.get('error')}")
    return found.get("result") or {}


def crop_line(r):
    c = r.get("crop") or {}
    g = c.get("geometry") or {}
    rect = g.get("rect") or {}
    x0, y0 = rect.get("x0") or 0, rect.get("y0") or 0
    x1 = 1 if rect.get("x1") is None else rect["x1"]
    y1 = 1 if rect.get("y1") is None else rect["y1"]
    cuts = [x0, 1 - x1, y0, 1 - y1]
    area = (x1 - x0) * (y1 - y0)
    geo = r.get("geometry") or {}
    return (f"angle={g.get('angle', 0)} crop_per_edge={max(cuts) * 100:.1f}% area_kept={area * 100:.1f}% "
            f"constrain_crop={str(bool(geo.get('constrain_crop'))).lower()} upright={geo.get('upright', 'off')}")


def flat(o, prefix=""):
    if not isinstance(o, dict):
        return {prefix[:-1]: o}
    out = {}
    for k, v in o.items():
        out.update(flat(v, f"{prefix}{k}."))
    return out


def dncheck(after, before_file, amount):
    with open(before_file, encoding="utf-8-sig") as f:
        before = result(f.read(), "develop.get")
    a, b = flat(before), flat(after)
    other = sorted(k for k in set(a) | set(b) if k not in DENOISE_KEYS and a.get(k) != b.get(k))
    if other:
        sys.exit("changed besides denoise: " + ", ".join(other))
    got = (b.get("enhance.denoise"), b.get("detail.nr_luminance"), b.get("detail.nr_color"))
    if got != (float(amount), 10, 15):
        sys.exit(f"denoise / nr luminance / nr color are {got}, wanted {amount} / 10 / 15")


def amount_of(mask):
    v = (mask.get("adjust") or {}).get("amount")
    return 100 if v is None else v   # missing or null is LightCraft's default


def number(v):
    return str(int(v)) if v == int(v) else repr(float(v))


def iso(r):
    tags = {str(e.get("name", "")).lower(): str(e.get("value")).strip() for e in r.get("exif") or []}
    # never "Sensitivity Type": it is a code (e.g. 2), not an ISO
    for name in ("iso speed", "photographic sensitivity", "iso speed ratings", "recommended exposure index"):
        if tags.get(name):
            return tags[name]
    return "?"


def main(argv):
    named = argv[:1] == ["amounts"] and len(argv) == 2   # amounts [NAME]
    if not argv or argv[0] not in WANT or (len(argv) != ARGC.get(argv[0], 1) and not named):
        sys.exit(__doc__)
    what = argv[0]
    # The CLI writes UTF-8; under python -I a Windows pipe would otherwise be read as the ANSI code page.
    r = result(sys.stdin.buffer.read().decode("utf-8-sig", "replace"), WANT[what])
    if what == "cursor":
        print("null" if r.get("cursor") is None else r["cursor"])
    elif what == "crop":
        print(crop_line(r))
    elif what == "seg":
        m = [x for x in (r.get("masks") or []) if x.get("name") == argv[1]]
        if not m:
            print("none 0 -1")
        else:
            parts = m[-1].get("components") or []
            print(m[-1].get("id"), len(parts), sum(1 for c in parts if (c.get("shape") or {}).get("seg")))
    elif what == "amounts":
        print(" ".join(f"{m.get('id')}:{number(amount_of(m))}" for m in r.get("masks") or []
                       if len(argv) == 1 or m.get("name") == argv[1]))
    elif what == "dncheck":
        dncheck(r, argv[1], argv[2])
    elif what == "iso":
        print(iso(r))
    elif what == "masks":
        print(len(r.get("masks") or []))
    else:
        g = r.get("geometry") or {}
        print(" ".join(f"{k}={json.dumps(g.get(k))}" for k in
                       ("upright", "constrain_crop", "rotate", "vertical", "horizontal", "scale")))


if __name__ == "__main__":
    main(sys.argv[1:])
