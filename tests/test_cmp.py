"""Tests for scripts/cmp.py (crop-aware BEFORE | AFTER comparison images).

One file:  python -E -m unittest discover -s tests -p test_cmp.py -v
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_scripts import HAVE_IMG, SCRIPTS, run  # noqa: E402

if HAVE_IMG:
    from PIL import Image, ImageDraw


@unittest.skipUnless(HAVE_IMG, "needs Pillow and numpy")
class Cmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.b = self.path("b.jpg")
        self.a = self.path("a.jpg")
        self.make_before(self.b, 800, 600)
        Image.new("RGB", (680, 510), (200, 100, 50)).save(self.a, quality=95)

    def path(self, name):
        return os.path.join(self.tmp.name, name)

    @staticmethod
    def make_before(p, w, h):
        im = Image.new("RGB", (w, h), (90, 90, 90))
        ImageDraw.Draw(im).rectangle((350, 250, 450, 350), fill=(255, 255, 255))
        im.save(p, quality=95)

    def pair(self, *extra):
        o = self.path("o.png")
        code, out = run("cmp.py", "pair", "-Before", self.b, "-After", self.a, *extra, "-Out", o)
        return code, out, o

    def test_pair_size_and_cut(self):
        code, out, o = self.pair("-Crop", "0.1,0.95,0.1,0.95", "-H", "300")
        self.assertEqual(code, 0, out)
        self.assertIn("saved 816x344 cut 28%", out)
        self.assertTrue(os.path.isfile(o))

    def test_pair_dims_outside_crop(self):
        _, _, o = self.pair("-Crop", "0.1,0.95,0.1,0.95", "-H", "300")
        with Image.open(o) as im:
            im = im.convert("RGB")
            self.assertTrue(all(v < 45 for v in im.getpixel((5, 49))), im.getpixel((5, 49)))
            self.assertTrue(all(v >= 240 for v in im.getpixel((200, 194))), im.getpixel((200, 194)))

    def test_pair_crop_outline(self):
        _, _, o = self.pair("-Crop", "0.1,0.95,0.1,0.95", "-H", "300")
        with Image.open(o) as im:
            r, g, b = im.convert("RGB").getpixel((200, 75))
        self.assertTrue(r >= 200 and g >= 180 and b <= 60, (r, g, b))

    def test_pair_without_crop(self):
        code, out, o = self.pair("-H", "300")
        self.assertEqual(code, 0, out)
        self.assertIn("saved 816x344", out)
        self.assertNotIn("cut", out)
        with Image.open(o) as im:
            self.assertTrue(all(abs(v - 90) <= 6 for v in im.convert("RGB").getpixel((5, 49))))

    def test_pair_portrait(self):
        self.make_before(self.b, 600, 800)
        code, out, _ = self.pair("-H", "400")
        self.assertEqual(code, 0, out)
        self.assertIn("saved 849x444", out)

    def test_three_panels(self):
        o = self.path("t.png")
        code, out = run("cmp.py", "three", "-Before", self.b,
                        "-Crop", "Original aspect=0.1,0.9,0.1,0.9", "-Crop", "Chosen=0.2,0.8,0.1,0.9",
                        "-Out", o, "-H", "300")
        self.assertEqual(code, 0, out)
        self.assertIn("saved 1132x344", out)

    def test_cut_percent(self):
        sys.path.insert(0, SCRIPTS)
        from cmp import cut_percent
        self.assertEqual(cut_percent([0.04, 0.91, 0.13, 1.0]), 24)
        self.assertEqual(cut_percent([0, 1, 0, 1]), 0)

    def test_bad_crop_rejected(self):
        code, out, _ = self.pair("-Crop", "0.9,0.1,0,1")
        self.assertEqual(code, 2)
        self.assertIn("bad crop", out)


if __name__ == "__main__":
    unittest.main()
