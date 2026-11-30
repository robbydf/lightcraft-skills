"""Add or replace review cards, in the layout review.py expects.

Usage:
  python -I cards.py DIR CARDS.jsonl        # CARDS may be "-" for stdin
Each input line is a review.jsonl card (see review.py) plus, optionally:
  "before", "after": JPEG paths, Windows or /c/... style (cards with an id only), copied to DIR/ID-before.jpg and DIR/ID-after.jpg
  "summary": {"column": value, ...}, written to DIR/summary.tsv
A card replaces the one with the same id (or "batch" name) in DIR/review.jsonl, and a summary row
replaces the row with the same id, so a resumed run leaves no stale rows.
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lcargs import native_path  # noqa: E402


def key(card):
    return f"id:{card['id']}" if "id" in card else f"batch:{card['batch']}"


def read_lines(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig") as f:
        return [l.rstrip("\r\n") for l in f if l.strip()]


def write_lines(path, lines):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(l + "\n" for l in lines))
    os.replace(tmp, path)


def update_summary(path, rows):
    """rows: {id (str): {column: value}}."""
    old = [l.split("\t") for l in read_lines(path)]
    columns = old[0][1:] if old else []
    table = {r[0]: dict(zip(columns, r[1:])) for r in old[1:]}
    for pid, values in rows.items():
        table[pid] = {k: " ".join(str(v).split()) for k, v in values.items()}
        columns += [k for k in values if k not in columns]
    lines = ["\t".join(["id"] + columns)]
    lines += ["\t".join([pid] + [row.get(c, "") for c in columns]) for pid, row in table.items()]
    write_lines(path, lines)


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    folder, source = argv
    if source == "-":
        text = sys.stdin.buffer.read().decode("utf-8-sig")
    else:
        with open(source, encoding="utf-8-sig") as f:
            text = f.read()
    new, rows = [], {}
    for n, line in enumerate(text.splitlines(), 1):  # check every line before writing anything
        if not line.strip():
            continue
        card = json.loads(line)
        if "id" not in card and "batch" not in card:
            sys.exit(f"cards: line {n} has no id (or batch name)")
        for side in ("before", "after"):
            if side in card:
                card[side] = native_path(card[side])
            if side in card and ("id" not in card or not card[side].lower().endswith((".jpg", ".jpeg"))):
                sys.exit(f"cards: line {n}: {side} needs a card with an id and a .jpg file (use crops otherwise)")
            if side in card and not os.path.isfile(card[side]):
                sys.exit(f"cards: line {n}: missing file {card[side]}")
        new.append(card)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "review.jsonl")
    cards = {key(c): c for c in map(json.loads, read_lines(path))}
    for card in new:
        for side in ("before", "after"):
            src = card.pop(side, None)
            if src and "id" in card:
                dest = os.path.join(folder, f"{card['id']}-{side}.jpg")
                if os.path.abspath(src) != os.path.abspath(dest):
                    shutil.copyfile(src, dest)
        summary = card.pop("summary", None)
        if summary and "id" in card:
            rows[str(card["id"])] = summary
        cards[key(card)] = card
    write_lines(path, [json.dumps(c, ensure_ascii=False) for c in cards.values()])
    if rows:
        update_summary(os.path.join(folder, "summary.tsv"), rows)
    print(f"{len(new)} cards written, {len(cards)} in {path}")


if __name__ == "__main__":
    main(sys.argv[1:])
