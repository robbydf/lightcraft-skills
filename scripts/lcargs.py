"""Option handling shared by the helper scripts (standard library only).

The helpers keep the option style of the PowerShell scripts they replace, so existing commands keep
working: `-Region 0.1,0.9,0,1`, `-Out x.png`, `-Angles -6,-4,-2,0,2,4,6`. Option names are
case-insensitive (`-region` works too), and a value that starts with '-' is taken as the value, not
as another option, which plain argparse refuses.
"""
import os
import re
import sys

# Print LF, not CRLF, on Windows too, so output compares equal across systems and in Git Bash.
try:
    sys.stdout.reconfigure(newline="\n")
except (AttributeError, ValueError):
    pass


def native_path(p):
    """On Windows, turn an msys path (/c/Users/...) into C:/Users/... . Bash converts paths only on
    the command line, so paths read from list or JSON files arrive as they were typed."""
    if os.name == "nt":
        m = re.match(r"^/([a-zA-Z])(/|$)", p)
        if m:
            return f"{m.group(1).upper()}:/" + p[3:]
    return p


def parse_ids(args):
    """["1,2", "5-7"] or "1 2" -> [1, 2, 5, 6, 7]; exits on a bad id or a reversed range."""
    out = []
    for t in (t for a in ([args] if isinstance(args, str) else args) for t in str(a).replace(",", " ").split()):
        a, dash, b = t.partition("-")
        if not (a.isdigit() and (not dash or b.isdigit())) or (dash and not 0 <= int(b) - int(a) < 100000):
            sys.exit(f"not an id or range: {t!r}")
        out += range(int(a), int(b) + 1) if dash else [int(t)]
    return out


def fix_argv(argv, options, switches=()):
    """Rewrite argv for argparse: `-name value` -> `-Name=value` for the options that take a value,
    and `-name` -> `-Name` for switches. Everything else passes through unchanged."""
    canon = {o.lower(): o for o in options}
    sw = {s.lower(): s for s in switches}
    out, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("-") and len(a) > 1 and not a[1].isdigit() and a[1] != ".":
            name, eq, val = a.partition("=")
            key = name.lower()
            if key in canon:
                if eq:
                    out.append(f"{canon[key]}={val}")
                elif i + 1 < len(argv):
                    out.append(f"{canon[key]}={argv[i + 1]}")
                    i += 1
                else:
                    out.append(canon[key])          # argparse reports the missing value
                i += 1
                continue
            if key in sw and not eq:
                out.append(sw[key])
                i += 1
                continue
        out.append(a)
        i += 1
    return out


if __name__ == "__main__":   # shell helpers: python -I lcargs.py ids 501-503 9  -> 501 502 503 9
    if sys.argv[1:2] != ["ids"] or not sys.argv[2:]:
        sys.exit("usage: lcargs.py ids ID|A-B ...")
    print(*parse_ids(sys.argv[2:]))
