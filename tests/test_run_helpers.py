"""Tests for the run helpers: face boxes and gains, cards, chunk lists, and the shell helpers
against a fake lightcraft-cli (no LightCraft needed)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from test_scripts import HAVE_IMG, SCRIPTS, catalog, git_bash, run

if HAVE_IMG:
    from PIL import Image, ImageDraw


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


FAKE = r'''
import json, os, sys
home = os.environ["FAKE_HOME"]
statefile = os.path.join(home, "state.json")
st = json.load(open(statefile))
args = [a for a in sys.argv[1:] if a not in ("run", "--connect")]
cmds, cur = [], None
for a in args:
    if "=" in a and cur is not None:
        k, v = a.split("=", 1)
        cur[1][k] = v
    else:
        cur = (a, {})
        cmds.append(cur)
sel = st.get("selected")
for name, p in cmds:
    with open(os.path.join(home, "calls.log"), "a") as f:
        f.write(name + " " + json.dumps(p) + "\n")
    res = {}
    if name == "library.select":
        sel = st["selected"] = str(json.loads(p["ids"])[0])
    pid = p.get("id") if name in ("develop.get", "photo.allMetadata", "denoise.toggle", "denoise.status") else sel
    ph = st["photos"].get(str(pid), {})
    if (name == "develop.get" and st.get("fail_get")) or (name == "photo.allMetadata" and st.get("fail_metadata")):
        print(json.dumps({"command": name, "ok": False, "error": "drew no frame"}))
        json.dump(st, open(statefile, "w"))
        sys.exit(1)
    if name == "segment.model.status":
        busy = bool(st.get("busy_after_add") and st.get("added"))
        res = {"installed": True, "loaded": True, "busy": busy, "analyzing": False}
    elif name == "develop.get":
        res = ph
    elif name in ("mask.add", "mask.addComponent"):
        st["added"] = True
        comp = {"shape": {"seg": 1}} if "nothing" not in p.get("text", "") else {"shape": {}}
        if name == "mask.add":
            ph.setdefault("masks", []).append({"id": 1, "name": p["name"], "adjust": {"amount": 100}, "components": [comp]})
        else:
            ph["masks"][0]["components"].append(comp)
    elif name == "mask.adjust":
        for m in ph["masks"]:
            if str(m["id"]) == p["id"]:
                m["adjust"].update(json.loads(p["values"]))
    elif name == "app.export":
        files = []
        os.makedirs(p["dir"], exist_ok=True)
        for i in json.loads(p["ids"]):
            if st.get("fail_export"):
                print(json.dumps({"command": name, "ok": False, "error": "boom"}))
                json.dump(st, open(statefile, "w"))
                sys.exit(1)
            path = os.path.join(p["dir"], "IMG_%s.jpg" % i)
            open(path, "w").write("x")
            files.append({"path": path})
        res = {"files": files}
    elif name == "photo.allMetadata":
        res = {"exif": [{"name": "ISO Speed", "value": ph.get("iso", "100")}]}
    elif name == "app.gpu":
        res = {"enabled": st.get("gpu", True)}
    elif name == "denoise.toggle":
        ph["enhance"]["denoise_on"] = True
        ph["enhance"]["denoise"] = 50
    elif name == "develop.merge":
        for k, v in json.loads(p["settings"]).items():
            ph.setdefault(k, {}).update(v)
        if st.get("clobber"):
            ph["light"]["exposure"] = 9
    elif name == "denoise.status":
        res = {"queued": 0, "running": None, "device": {"kind": "gpu"}, "photo": {"ahead": 0, "state": "ready"}}
    print(json.dumps({"command": name, "ok": True, "result": res}, separators=(",", ":")))
json.dump(st, open(statefile, "w"))
'''


class FakeCli:
    def __init__(self, photos, **extra):
        self.home = tempfile.mkdtemp(prefix="lc fake ")  # a space, like "Japan 2026"
        write(os.path.join(self.home, "fake.py"), FAKE)
        py = sys.executable.replace("\\", "/")
        fake = os.path.join(self.home, "fake.py").replace("\\", "/")
        for name in ("lightcraft-cli", "lightcraft-cli.exe"):
            path = os.path.join(self.home, name)
            write(path, f'#!/bin/sh\nexec "{py}" "{fake}" "$@"\n')
            os.chmod(path, 0o755)
        write(os.path.join(self.home, "state.json"), json.dumps(dict(photos=photos, **extra)))
        self.env = dict(os.environ, FAKE_HOME=self.home, LIGHTCRAFT_HOME=self.home,
                        LIGHTCRAFT_DIR=self.home.replace("\\", "/"))

    def sh(self, script, *args, cwd=None):
        r = subprocess.run([git_bash(), os.path.join(SCRIPTS, script).replace("\\", "/"), *map(str, args)],
                           env=self.env, capture_output=True, text=True, encoding="utf-8", timeout=120,
                           cwd=cwd or self.home)
        return r.returncode, r.stdout + r.stderr

    def state(self, pid):
        return json.loads(read(os.path.join(self.home, "state.json")))["photos"][str(pid)]

    def calls(self):
        return read(os.path.join(self.home, "calls.log"))


def dev(masks=(), denoise=None):
    return {"light": {"exposure": 0}, "enhance": {"denoise": denoise or 0, "denoise_on": bool(denoise)},
            "detail": {"nr_luminance": 35, "nr_color": 25},
            "masks": [{"id": i + 1, "name": "Subject", "adjust": {"amount": a},
                       "components": [{"shape": {"seg": 1}}]} for i, a in enumerate(masks)]}


@unittest.skipUnless(git_bash(), "no bash")
class ShellHelpers(unittest.TestCase):
    def test_lc_env_exports(self):
        cli = FakeCli({})
        env = os.path.join(SCRIPTS, "lc-env.sh").replace("\\", "/")
        r = subprocess.run([git_bash(), "-c", f'source "{env}"; bash -c \'echo "$LC_PY|$LC_SCRIPTS"\''],
                           env=cli.env, capture_output=True, text=True, timeout=60)
        py, scripts = r.stdout.strip().split("|")
        self.assertTrue(py and scripts, r.stdout + r.stderr)

    def test_export_ids_relative_folder(self):
        cli = FakeCli({"5": dev()})
        code, out = cli.sh("export-ids.sh", "rel dir", "before", 2000, 5)
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.exists(os.path.join(cli.home, "rel dir", "5-before.jpg")), out)
        exports = [l for l in cli.calls().splitlines() if l.startswith("app.export")]
        self.assertTrue(os.path.isabs(json.loads(exports[0].split(" ", 1)[1])["dir"]), exports)

    def test_mask_off_restores_amounts(self):
        cli = FakeCli({"7": dev([100, 80])})
        code, out = cli.sh("mask-off.sh", cli.home + "/nm", "7")
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.exists(os.path.join(cli.home, "nm", "7-nm.jpg")), out)
        self.assertEqual([m["adjust"]["amount"] for m in cli.state(7)["masks"]], [100, 80])
        self.assertIn('{\\"amount\\":0}', cli.calls())

    def test_mask_off_restores_when_export_fails(self):
        cli = FakeCli({"7": dev([100])}, fail_export=True)
        code, out = cli.sh("mask-off.sh", cli.home + "/nm", "7")
        self.assertNotEqual(code, 0)
        self.assertEqual(cli.state(7)["masks"][0]["adjust"]["amount"], 100, out)

    def test_seg_batch_points_prompts_and_stop(self):
        cli = FakeCli({"1": dev(), "2": dev(), "3": dev()})
        jobs = os.path.join(cli.home, "jobs.txt")
        write(jobs, "1|girl in red skirt|points=[[0.5,0.5]];exclude=[[0.1,0.1]]\r\n2|points=[[0.2,0.3]]\r\n")
        code, out = cli.sh("seg-batch.sh", cli.home, "Subject", jobs)
        self.assertEqual(code, 0, out)
        self.assertEqual(len(cli.state(1)["masks"][0]["components"]), 2, out)
        self.assertEqual(len(cli.state(2)["masks"][0]["components"]), 1)
        self.assertIn('"exclude": "[[0.1,0.1]]"', cli.calls())
        done = read(os.path.join(cli.home, "seg-batch.done"))
        self.assertIn("2 ok, 0 failed", done)
        self.assertIn("prepare", read(os.path.join(cli.home, "seg-batch.log")))
        write(os.path.join(cli.home, "stop"), "")
        write(jobs, "3|boy in yellow shirt\n")
        code, out = cli.sh("seg-batch.sh", cli.home, "Subject", jobs)
        self.assertEqual(code, 3, out)
        self.assertEqual(cli.state(3)["masks"], [])
        self.assertIn("stopped", read(os.path.join(cli.home, "seg-batch.done")))

    def test_seg_chain_add_to_existing_mask(self):
        cli = FakeCli({"4": dev([100])})
        code, out = cli.sh("seg-chain.sh", cli.home, 4, "Subject", "--add", "boy in cap")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(cli.state(4)["masks"]), 1)
        self.assertEqual(len(cli.state(4)["masks"][0]["components"]), 2)

    def test_iso(self):
        cli = FakeCli({"501": {"iso": "3200"}, "502": {"iso": "100"}})
        code, out = cli.sh("iso.sh", "501-502")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.split(), ["501", "3200", "502", "100"])

    def test_denoise_batch(self):
        cli = FakeCli({"1": dev(), "2": dev(denoise=50)})
        code, out = cli.sh("denoise-batch.sh", cli.home, 75, "1,2")
        self.assertEqual(code, 0, out)
        for i in (1, 2):
            self.assertEqual(cli.state(i)["enhance"], {"denoise": 75, "denoise_on": True})
            self.assertEqual(cli.state(i)["detail"], {"nr_luminance": 10, "nr_color": 15})
        self.assertEqual(cli.calls().count("denoise.toggle"), 1)
        self.assertTrue(os.path.exists(os.path.join(cli.home, "pre-denoise", "1.dev")))
        self.assertIn("ALL DONE", read(os.path.join(cli.home, "denoise-batch.done")))

    def test_denoise_wait_reads_state_in_any_key_order(self):
        # LightCraft 0.22.0 sorts keys: {"ahead":0,"state":"queued"}, {"done":0,"state":"running",...}
        cli = FakeCli({"1": dev()})
        code, out = cli.sh("denoise-wait.sh", cli.home, "--ids", "1", "--interval", 1, "--max", 3)
        self.assertEqual(code, 0, out + read(os.path.join(cli.home, "denoise.done")))
        self.assertIn("done after", read(os.path.join(cli.home, "denoise.done")))

    def test_denoise_batch_stops_on_other_change(self):
        cli = FakeCli({"1": dev()}, clobber=True)
        code, out = cli.sh("denoise-batch.sh", cli.home, 75, "1")
        self.assertNotEqual(code, 0, out)
        self.assertIn("light.exposure", read(os.path.join(cli.home, "denoise-batch.done")))


class LcJsonSeg(unittest.TestCase):
    def test_no_mask_never_reads_as_ready(self):
        text = json.dumps({"command": "develop.get", "ok": True, "result": {"masks": []}})
        r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "lcjson.py"), "seg", "Subject"],
                           input=text, capture_output=True, text=True)
        mask, parts, ready = r.stdout.split()
        self.assertEqual(mask, "none")
        self.assertNotEqual(parts, ready)


class EditLogExtras(unittest.TestCase):
    def setUp(self):
        self.run_dir = tempfile.mkdtemp()
        run("editlog.py", self.run_dir, "init")

    def test_empty_value_and_bad_ladder_rejected(self):
        for bad in ("mask=", "ladder=dim"):
            code, out = run("editlog.py", self.run_dir, "done", 1, "r1", bad)
            self.assertNotEqual(code, 0, out)
        self.assertEqual(read(os.path.join(self.run_dir, "edits.jsonl")), "")

    def test_same_values_across_rounds(self):
        for args in ((869, "r0", "mask=e0.45/s15", "global=0.25"), (873, "r1", "mask=e0.45/s15", "global=0.25"),
                     (880, "r1", "mask=e0.45/s15"), (881, "r1", "mask=none"),
                     (875, "r0", "mask=e0.45/s15", "global=0.25")):
            run("editlog.py", self.run_dir, "done", *args)
        code, out = run("editlog.py", self.run_dir, "same", 873)
        self.assertEqual(code, 0, out)
        self.assertIn("same: 869,875", out)


class ChunkList(unittest.TestCase):
    def test_series_neighbours_join_tagged_photos(self):
        d = tempfile.mkdtemp()
        photos = [{"id": i, "fileName": f"{i}.ARW", "captured": f"2026-11-01T10:00:{s:02d}", "flag": f}
                  for i, s, f in ((1, 0, "none"), (2, 5, "none"), (3, 9, "reject"), (4, 40, "none"))]
        catalog(os.path.join(d, "p.json"), photos)
        write(os.path.join(d, "faces-Enzo.json"),
              json.dumps({"result": {"confirmed": [{"photo": 1, "rect": {}}]}}))
        code, out = run("chunklist.py", os.path.join(d, "p.json"), "--faces",
                        os.path.join(d, "faces-Enzo.json"), "--out", d)
        self.assertEqual(code, 0, out)
        self.assertEqual(read(os.path.join(d, "chunk01.txt")).strip(), "1,2")
        self.assertIn("series, no tag: 2", out)


class Cards(unittest.TestCase):
    def test_upsert_by_id_and_layout(self):
        d = tempfile.mkdtemp()
        out_dir = os.path.join(d, "r01")
        write(os.path.join(d, "a.jpg"), "a")
        src = os.path.join(d, "in.jsonl")
        base = {"id": 5, "file": "IMG_5", "before": os.path.join(d, "a.jpg"), "after": os.path.join(d, "a.jpg")}
        for title, state in (("first", "NOT FINISHED"), ("second", "lifted")):
            write(src, json.dumps(dict(base, title=title, summary={"decision": state})) + "\n")
            code, out = run("cards.py", out_dir, src)
            self.assertEqual(code, 0, out)
        cards = [json.loads(l) for l in read(os.path.join(out_dir, "review.jsonl")).splitlines()]
        self.assertEqual([c["title"] for c in cards], ["second"])
        self.assertNotIn("before", cards[0])
        self.assertEqual(read(os.path.join(out_dir, "summary.tsv")).splitlines(), ["id\tdecision", "5\tlifted"])
        self.assertTrue(os.path.exists(os.path.join(out_dir, "5-before.jpg")))
        self.assertTrue(os.path.exists(os.path.join(out_dir, "5-after.jpg")))


class ReviewExtras(unittest.TestCase):
    def test_batch_card_embed_and_plain_keep(self):
        d = tempfile.mkdtemp()
        write(os.path.join(d, "1-before.jpg"), "abc")
        write(os.path.join(d, "dn.jpg"), "abc")
        keep = {"q": "Keep this edit?", "options": ["Keep", "Change"]}
        write(os.path.join(d, "review.jsonl"),
              json.dumps({"batch": "AI Denoise pass", "crops": [["dn.jpg", "crop"]],
                          "decide": {"q": "Is 75 % right?"}}) + "\n"
              + json.dumps({"id": 1, "decide": keep}) + "\n")
        page = os.path.join(d, "page.html")
        code, out = run("review.py", page, d, "--embed")
        self.assertEqual(code, 0, out)
        self.assertNotIn("WARNING", out)
        self.assertIn("2 photos, 1 to decide", out)
        html = read(page)
        self.assertIn("data:image/jpeg;base64,YWJj", html)
        self.assertIn("AI Denoise pass", html)
        self.assertNotIn('"before": "1-before.jpg"', html)


@unittest.skipUnless(HAVE_IMG, "needs Pillow and numpy")
class FaceLift(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.boxes = os.path.join(self.d, "boxes.json")
        for name in ("Enzo", "Sarah"):
            x = 0.1 if name == "Enzo" else 0.6
            write(os.path.join(self.d, f"faces-{name}.json"), json.dumps(
                {"result": {"confirmed": [{"photo": 9, "rect": {"x0": x, "x1": x + 0.2, "y0": 0.2, "y1": 0.4}}]}}))

    def make_boxes(self, *extra):
        code, out = run("facelift.py", "boxes", self.boxes, "--ids", "9", "--faces",
                        os.path.join(self.d, "faces-Enzo.json"), os.path.join(self.d, "faces-Sarah.json"), *extra)
        self.assertEqual(code, 0, out)
        return json.loads(read(self.boxes))["9"]

    def test_bands(self):
        b = self.make_boxes("--low", "Enzo")
        self.assertEqual(b["Sarah"], "0.630,0.770,0.276,0.340")
        self.assertEqual(b["Enzo"], "0.130,0.270,0.290,0.330")
        self.assertIn("Enzo:ckL", b)
        self.assertEqual(self.make_boxes("--up", "9:Enzo", "--glasses", "Sarah", "--replace")["Sarah"],
                         "0.630,0.770,0.304,0.340")
        self.assertEqual(json.loads(read(self.boxes))["9"]["Enzo"], "0.130,0.270,0.290,0.312")

    def test_hand_box_from_tile_coordinates(self):
        self.make_boxes()
        img = os.path.join(self.d, "nm")
        os.makedirs(img)
        Image.new("RGB", (1000, 1000), (90, 90, 90)).save(os.path.join(img, "9-nm.jpg"))
        sheet = os.path.join(self.d, "crops.png")
        code, out = run("facelift.py", "draw", self.boxes, "--images", img, "--out", sheet, "--ids", "9")
        self.assertEqual(code, 0, out)
        t = json.loads(read(sheet + ".json"))["9:Enzo"]
        s = t["scale"]
        px = [(0.15 * 1000 - t["ox"]) * s, (0.25 * 1000 - t["ox"]) * s,
              (0.30 * 1000 - t["oy"]) * s, (0.35 * 1000 - t["oy"]) * s]
        code, out = run("facelift.py", "set", self.boxes, 9, "Enzo", ",".join(f"{v:.2f}" for v in px),
                        "--tile", sheet + ".json")
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(read(self.boxes))["9"]["Enzo"], "0.150,0.250,0.300,0.350")

    def test_gains_coverage_colour_and_background(self):
        write(self.boxes, json.dumps({"9": {"Enzo": "0,0.2,0,1", "Sarah": "0.2,0.4,0,1",
                                            "bg1": "0.4,0.6,0,1", "bg2": "0.6,0.8,0,1", "bg3": "0.8,1,0,1"}}))
        for name, enzo, sarah in (("nm", (50, 50, 50), (100, 80, 60)), ("fin", (80, 80, 80), (100, 80, 40))):
            os.makedirs(os.path.join(self.d, name))
            im = Image.new("RGB", (100, 100), (60, 60, 60))
            draw = ImageDraw.Draw(im)
            draw.rectangle([0, 0, 19, 99], fill=enzo)
            draw.rectangle([20, 0, 39, 99], fill=sarah)
            draw.rectangle([80, 0, 99, 99], fill=(200, 200, 200))
            im.save(os.path.join(self.d, name, f"9-{name}.jpg"), quality=100, subsampling=0)
        code, out = run("facelift.py", "gains", self.boxes, "--off", os.path.join(self.d, "nm"),
                        "--on", os.path.join(self.d, "fin"), "--ids", "9")
        self.assertEqual(code, 0, out)
        enzo = next(l for l in out.splitlines() if "Enzo" in l)
        sarah = next(l for l in out.splitlines() if "Sarah" in l)
        self.assertIn("+60%", enzo)
        self.assertNotIn("COLOUR", enzo)
        self.assertIn("COLOUR", sarah)
        self.assertIn("NOT COVERED", sarah)
        self.assertIn("bg 60", out)  # median of three


if __name__ == "__main__":
    unittest.main()
