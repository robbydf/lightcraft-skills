"""Build face-lift chunk lists from face tags AND series, so untagged people aren't missed.

Usage:
  "$CLI" run --connect catalog.query limit=100000 > photos.json
  python -I chunklist.py photos.json --faces faces-A.json faces-B.json [--gap 10] [--size 25]
                         [--exclude 518,867] [--out DIR]

A series is a run of frames each at most --gap seconds after the previous one. When any frame of a
series has a tagged face, every frame of it is listed: untagged people (a child in a stroller, a face
the detector missed) sit in the same series as tagged ones. Rejected photos, virtual copies and
--exclude ids are left out (they still link the frames around them into one series). A tagged photo
with no capture time is listed on its own. Chunks of about --size ids never split a series. With --out, writes
DIR/chunkNN.txt (comma lists). Check tags by eye: a tag can name a stranger.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bursts import group_photos, load_photos  # noqa: E402
from lcargs import parse_ids  # noqa: E402


def tagged_ids(files):
    out = set()
    for path in files:
        with open(path, encoding="utf-8-sig") as f:
            d = json.load(f)
        out |= {int(c["photo"]) for c in d.get("result", d).get("confirmed", [])}
    return out


def main(argv):
    ap = argparse.ArgumentParser(prog="chunklist.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("photos")
    ap.add_argument("--faces", nargs="+", required=True)
    ap.add_argument("--gap", type=float, default=10.0)
    ap.add_argument("--size", type=int, default=25)
    ap.add_argument("--exclude", nargs="+", default=[])
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    tagged = tagged_ids(a.faces)
    skip = set(parse_ids(a.exclude))
    photos = load_photos(a.photos)
    skip |= {p["id"] for p in photos if p.get("flag") == "reject"}
    untimed = [[p["id"]] for p in photos
               if p["id"] in tagged and p["id"] not in skip and not p.get("captured") and not p.get("deleted") and not p.get("copyOf")]
    # group first, filter after: a reject between two frames must not split their series
    series = [g["ids"] for g in group_photos(photos, a.gap)]
    series = [[i for i in ids if i not in skip] for ids in series if tagged & set(ids) - skip] + untimed
    chunks = []
    for ids in series:
        if not chunks or len(chunks[-1]) + len(ids) > a.size and chunks[-1]:
            chunks.append([])
        chunks[-1] += ids
    listed = [i for c in chunks for i in c]
    untagged = [i for i in listed if i not in tagged]
    if a.out:
        os.makedirs(a.out, exist_ok=True)
    for n, ids in enumerate(chunks, 1):
        line = ",".join(map(str, ids))
        print(f"chunk{n:02d} ({len(ids)}): {line}")
        if a.out:
            with open(os.path.join(a.out, f"chunk{n:02d}.txt"), "w", encoding="utf-8", newline="\n") as f:
                f.write(line + "\n")
    print(f"# {len(listed)} ids in {len(chunks)} chunks")
    print("series, no tag:", ",".join(map(str, untagged)))


if __name__ == "__main__":
    main(sys.argv[1:])
