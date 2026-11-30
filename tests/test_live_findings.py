"""Gaps a live face-lift run found in the helpers."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from test_run_helpers import read, write
from test_scripts import HAVE_IMG, SCRIPTS, run

if HAVE_IMG:
    from PIL import Image


def faces(d, width=0.2):
    write(os.path.join(d, "faces-Sarah.json"), json.dumps(
        {"result": {"confirmed": [{"photo": i, "rect": {"x0": 0.4, "x1": 0.4 + width, "y0": 0.2, "y1": 0.4}}
                                  for i in (8, 9)]}}))
    return os.path.join(d, "faces-Sarah.json")


class Boxes(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.boxes = os.path.join(self.d, "boxes.json")

    def make(self, *extra, width=0.2):
        return run("facelift.py", "boxes", self.boxes, "--faces", faces(self.d, width), "--ids", "8,9", *extra)

    def test_says_when_boxes_were_kept(self):
        self.make()
        code, out = self.make("--low", "Sarah")
        self.assertIn("kept 2 existing", out)
        self.assertIn("--replace", out)

    def test_low_and_glasses_take_id_name(self):
        code, out = self.make("--low", "9:Sarah")
        self.assertEqual(code, 0, out)
        b = json.loads(read(self.boxes))
        self.assertEqual(b["8"]["Sarah"].split(",")[2], "0.276")
        self.assertEqual(b["9"]["Sarah"].split(",")[2], "0.290")
        self.make("--glasses", "8:Sarah", "--replace")
        self.assertEqual(json.loads(read(self.boxes))["8"]["Sarah"].split(",")[2], "0.304")

    def test_warns_on_narrow_cheek_boxes(self):
        code, out = self.make(width=0.1)
        self.assertIn("narrower than 3 %", out)


@unittest.skipUnless(HAVE_IMG, "needs Pillow and numpy")
class Gains(unittest.TestCase):
    def test_missing_render_is_skipped_and_rgb_shown_in_compare(self):
        d = tempfile.mkdtemp()
        write(os.path.join(d, "b.json"), json.dumps({"8": {"A": "0,1,0,1"}, "9": {"A": "0,1,0,1"}}))
        for name, ids in (("nm", (8, 9)), ("fin", (9,))):
            os.makedirs(os.path.join(d, name))
            for i in ids:
                Image.new("RGB", (50, 50), (90, 80, 70)).save(os.path.join(d, name, f"{i}-{name}.jpg"))
        code, out = run("facelift.py", "gains", os.path.join(d, "b.json"), "--off", os.path.join(d, "nm"),
                        "--on", os.path.join(d, "fin"), "--no-cover")
        self.assertEqual(code, 1, out)   # a skipped photo must not look like success
        self.assertNotIn("Traceback", out)
        self.assertIn("8  skipped: no", out)
        self.assertIn("RGB ", next(l for l in out.splitlines() if l.startswith("  A")))


class NullAmount(unittest.TestCase):
    def test_null_mask_amount_counts_as_100(self):
        reply = json.dumps({"command": "develop.get", "ok": True, "result": {"masks": [{"id": 1, "adjust": {"amount": None}}]}})
        r = subprocess.run([sys.executable, "-E", os.path.join(SCRIPTS, "lcjson.py"), "amounts"],
                           input=reply, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "1:100"), r.stderr)


class UntimedCopies(unittest.TestCase):
    def test_untimed_virtual_copy_is_left_out(self):
        d = tempfile.mkdtemp()
        write(os.path.join(d, "p.json"), json.dumps(
            {"result": {"photos": [{"id": 8}, {"id": 9, "copyOf": 8}]}}))
        write(os.path.join(d, "f.json"), json.dumps({"result": {"confirmed": [{"photo": 8}, {"photo": 9}]}}))
        code, out = run("chunklist.py", os.path.join(d, "p.json"), "--faces", os.path.join(d, "f.json"))
        self.assertEqual(code, 0, out)
        self.assertIn("# 1 ids in 1 chunks", out)


class CardPaths(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "msys paths are a Windows matter")
    def test_msys_image_path(self):
        d = tempfile.mkdtemp()
        write(os.path.join(d, "a.jpg"), "a")
        drive, rest = os.path.splitdrive(os.path.join(d, "a.jpg"))
        msys = "/" + drive[0].lower() + rest.replace("\\", "/")
        write(os.path.join(d, "in.jsonl"), json.dumps({"id": 1, "before": msys}) + "\n")
        code, out = run("cards.py", os.path.join(d, "out"), os.path.join(d, "in.jsonl"))
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.exists(os.path.join(d, "out", "1-before.jpg")))


if __name__ == "__main__":
    unittest.main()
