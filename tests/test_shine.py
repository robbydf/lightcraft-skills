"""Tests for `facelift.py shine` and the NAME:shine / NAME:eyes keys written by `facelift.py boxes`."""
import json
import os
import re
import tempfile
import unittest

from test_scripts import HAVE_IMG, run

if HAVE_IMG:
    from PIL import Image

SKIN = (190, 140, 110)


def patch(im, x0, x1, y0, y1, colour):
    im.paste(Image.new("RGB", (x1 - x0, y1 - y0), colour), (x0, y0))


@unittest.skipUnless(HAVE_IMG, "needs Pillow and numpy")
class Shine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = os.path.join(self.tmp.name, "renders")
        os.makedirs(self.d)
        im = Image.new("RGB", (400, 400), SKIN)
        patch(im, 48, 72, 48, 72, (245, 240, 235))
        patch(im, 264, 344, 88, 120, (250, 250, 250))
        patch(im, 184, 188, 96, 100, (255, 255, 255))
        im.save(os.path.join(self.d, "501-after.jpg"), quality=95)
        self.boxes = os.path.join(self.tmp.name, "boxes.json")
        with open(self.boxes, "w") as f:
            json.dump({"501": {
                "A": "0.1,0.4,0.1,0.4", "A:shine": "0.1,0.4,0.1,0.4", "A:eyes": "0.1,0.4,0.3,0.35",
                "A:ckL": "0.1,0.2,0.2,0.3", "bg1": "0.8,0.9,0.8,0.9",
                "E:shine": "0.6,0.9,0.1,0.4", "E:eyes": "0.6,0.9,0.2,0.3",
                "G:shine": "0.45,0.55,0.1,0.4",
                "B:shine": "0.6,0.9,0.6,0.9"}}, f)

    def shine(self, *extra, images=None):
        return run("facelift.py", "shine", self.boxes, "--images", images or self.d + ":after", *extra)

    def line(self, out, name):
        return next(l for l in out.splitlines() if l.startswith(f"501 {name} "))

    def hot(self, line):
        return float(re.search(r"hot ([\d.]+)%", line).group(1))

    def test_shine_flagged(self):
        code, out = self.shine()
        line = self.line(out, "A")
        self.assertTrue(4.3 <= self.hot(line) <= 5.3, line)
        self.assertTrue(line.endswith("SHINE"), line)

    def test_eye_band_ignored(self):
        line = self.line(self.shine()[1], "E")
        self.assertIn("hot 0.0%", line)
        self.assertTrue(line.endswith("ok"), line)

    def test_glint_only_ok(self):
        line = self.line(self.shine()[1], "G")
        self.assertTrue(line.endswith("ok"), line)

    def test_plain_ok(self):
        line = self.line(self.shine()[1], "B")
        self.assertIn("hot 0.0%", line)
        self.assertTrue(line.endswith("ok"), line)

    def test_summary(self):
        out = self.shine()[1]
        self.assertEqual(out.strip().splitlines()[-1], "SHINE 1 of 4 faces")

    def test_min_flag(self):
        line = self.line(self.shine("--min", "6")[1], "A")
        self.assertTrue(line.endswith("ok"), line)

    def test_only_shine_keys(self):
        out = self.shine()[1]
        lines = [l for l in out.splitlines() if l.startswith("501 ")]
        self.assertEqual(len(lines), 4, out)

    def test_ignore_and_tiny(self):
        with open(self.boxes, "w") as f:
            json.dump({"501": {"A:shine": "0.1,0.4,0.1,0.4", "A:eyes": "0.1,0.4,0.3,0.35",
                               "T:shine": "0.5,0.51,0.1,0.4", "B:shine": "0.6,0.9,0.6,0.9"}}, f)
        code, out = self.shine("--ignore", "A")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.line(out, "A").strip(), "501 A skip (ignored)")
        self.assertEqual(self.line(out, "T").strip(), "501 T skip (tiny)")
        self.assertEqual(out.strip().splitlines()[-1], "SHINE 0 of 1 faces")
        code, out = self.shine()
        self.assertEqual(out.strip().splitlines()[-1], "SHINE 1 of 2 faces")
        code, out = self.shine("--ignore", "Zed")
        self.assertEqual(code, 0, out)
        self.assertIn("WARN --ignore Zed: no such shine box", out)

    def test_images_suffix(self):
        code, out = self.shine(images=self.d)
        self.assertIn("501", out)
        self.assertIn("skipped", out)
        self.assertNotIn("hot", out)

    def test_boxes_adds_shine_keys(self):
        faces = os.path.join(self.tmp.name, "faces-Ana.json")
        with open(faces, "w") as f:
            json.dump({"ok": True, "result": {"confirmed": [
                {"photo": 501, "rect": {"x0": 0.4, "x1": 0.5, "y0": 0.2, "y1": 0.4}}]}}, f)
        out_boxes = os.path.join(self.tmp.name, "new.json")
        code, out = run("facelift.py", "boxes", out_boxes, "--faces", faces, "--ids", "501")
        self.assertEqual(code, 0, out)
        with open(out_boxes) as f:
            entry = json.load(f)["501"]
        for key, want in (("Ana:shine", [0.415, 0.485, 0.21, 0.36]), ("Ana:eyes", [0.41, 0.49, 0.26, 0.296])):
            got = [float(v) for v in entry[key].split(",")]
            for g, w in zip(got, want):
                self.assertAlmostEqual(g, w, places=3)
        for k in ("Ana:shine", "Ana:eyes"):
            del entry[k]
        with open(out_boxes, "w") as f:
            json.dump({"501": entry}, f)
        code, out = run("facelift.py", "boxes", out_boxes, "--faces", faces, "--ids", "501")
        with open(out_boxes) as f:
            entry = json.load(f)["501"]
        self.assertIn("Ana", entry)
        self.assertIn("Ana:shine", entry)
        self.assertIn("Ana:eyes", entry)

    def test_boxes_unnamed_faces(self):
        faces = os.path.join(self.tmp.name, "faces-unnamed.json")
        with open(faces, "w") as f:
            json.dump({"ok": True, "result": {"faces": [
                {"index": 0, "photo": 501, "rect": {"x0": 0.4, "x1": 0.5, "y0": 0.2, "y1": 0.4}},
                {"index": 3, "photo": 501, "rect": {"x0": 0.6, "x1": 0.7, "y0": 0.2, "y1": 0.4}},
                {"index": 0, "photo": 502, "rect": {"x0": 0.1, "x1": 0.2, "y0": 0.2, "y1": 0.4}}]}}, f)
        out_boxes = os.path.join(self.tmp.name, "unnamed.json")
        code, out = run("facelift.py", "boxes", out_boxes, "--faces", faces, "--ids", "501")
        self.assertEqual(code, 0, out)
        self.assertNotIn("no tagged face", out)
        with open(out_boxes) as f:
            d = json.load(f)
        self.assertEqual(list(d), ["501"])
        for k in ("Face0", "Face0:shine", "Face0:eyes", "Face3", "Face3:shine", "Face3:eyes"):
            self.assertIn(k, d["501"])
        got = [float(v) for v in d["501"]["Face3:shine"].split(",")]
        for g, w in zip(got, [0.615, 0.685, 0.21, 0.36]):
            self.assertAlmostEqual(g, w, places=3)


if __name__ == "__main__":
    unittest.main()
