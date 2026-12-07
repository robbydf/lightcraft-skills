"""Tests for scripts/cropfit.py (standard library only, never skipped)."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest

from test_scripts import SCRIPTS, run

sys.path.insert(0, SCRIPTS)
import cropfit  # noqa: E402

W, H = 4608, 3072


def cli(*args, wh=(W, H)):
    return run("cropfit.py", "-W", wh[0], "-H", wh[1], *args)


def crop_rect(out):
    m = re.search(r"^CROP (\S+) ", out, re.M)
    return [float(v) for v in m.group(1).split(",")]


class CropFit(unittest.TestCase):
    def test_runs_isolated(self):
        # the skill runs it as python -I, which leaves the script's folder off sys.path
        r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "cropfit.py"), "-W", "300", "-H", "200",
                            "-Keep", "0.4,0.6,0.4,0.6"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("CROP", r.stdout)

    def test_keep_always_inside(self):
        r = cropfit.fit(W, H, [[0.2, 0.8, 0.1, 0.95]], [[0, 0.08, 0, 1]])["rect"]
        mx, my = 0.03 * H / W, 0.03
        g = [0.2 - mx, 0.8 + mx, 0.1 - my, 0.95 + my]
        self.assertLessEqual(r[0], g[0] + 1e-3)
        self.assertGreaterEqual(r[1], g[1] - 1e-3)
        self.assertLessEqual(r[2], g[2] + 1e-3)
        self.assertGreaterEqual(r[3], g[3] - 1e-3)
        self.assertGreaterEqual(r[0], 0.08 - 1e-3)

    def test_original_aspect(self):
        r = cropfit.fit(W, H, [[0.2, 0.8, 0.1, 0.95]], [[0, 0.08, 0, 1]])["rect"]
        self.assertAlmostEqual((r[1] - r[0]) * W / ((r[3] - r[2]) * H), 1.5, delta=0.01)

    def cap_case(self):
        return cropfit.fit(W, H, [[0.4, 0.6, 0.4, 0.6]], [[0, 0.3, 0, 1], [0.7, 1, 0, 1]])

    def test_cap_respected(self):
        res = self.cap_case()
        self.assertLessEqual(res["cut"], 35)
        oc = res["over_cap"]
        self.assertAlmostEqual(oc["cut"], 84, delta=1)
        r = oc["rect"]
        self.assertGreaterEqual(r[0], 0.3 - 1e-3)
        self.assertLessEqual(r[1], 0.7 + 1e-3)
        mx, my = 0.03 * H / W, 0.03
        self.assertLessEqual(r[0], 0.4 - mx + 1e-3)
        self.assertGreaterEqual(r[1], 0.6 + mx - 1e-3)
        self.assertLessEqual(r[2], 0.4 - my + 1e-3)
        self.assertGreaterEqual(r[3], 0.6 + my - 1e-3)

    def test_no_avoid_means_no_crop(self):
        res = cropfit.fit(W, H, [[0.2, 0.8, 0.1, 0.95]], [])
        self.assertEqual(res["rect"], [0, 1, 0, 1])
        self.assertEqual(res["cut"], 0)
        self.assertEqual(res["avoid_left"], 0)

    def test_keep_touching_edge(self):
        r = cropfit.fit(W, H, [[0.0, 0.3, 0.5, 1.0]], [[0.7, 1, 0, 0.2]])["rect"]
        self.assertAlmostEqual(r[0], 0, places=3)
        self.assertAlmostEqual(r[3], 1, places=3)

    def test_full_frame_keep(self):
        code, out = cli("-Keep", "0,1,0,1", "-Margin", "0.05", "-Avoid", "0,0.1,0,1")
        self.assertEqual(code, 0, out)
        self.assertIn("cut 0%", out)

    def test_bad_region_exit(self):
        code, out = cli("-Keep", "0.5,0.2,0,1")
        self.assertEqual(code, 2)
        self.assertIn("bad region", out)

    def test_no_keep_exit(self):
        code, out = cli("-Avoid", "0,0.1,0,1")
        self.assertEqual(code, 2)
        self.assertIn("no keep box", out)

    ALT = ["-Keep", "0.05,0.95,0.3,0.7", "-Avoid", "0,1,0,0.25", "-Avoid", "0,1,0.8,1"]

    def test_aspect_alternative(self):
        res = cropfit.fit(W, H, [[0.05, 0.95, 0.3, 0.7]], [[0, 1, 0, 0.25], [0, 1, 0.8, 1]])
        alt = res["aspect_alt"]
        self.assertIsNotNone(alt)
        self.assertLessEqual(alt["cut"], 35)
        self.assertLess(alt["avoid_left"], res["avoid_left"])

    def test_cli_line(self):
        code, out = cli(*self.ALT)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"(?m)^CROP \d\.\d{3},\d\.\d{3},\d\.\d{3},\d\.\d{3} cut \d+% aspect 3:2 avoid_overlap \d+%( \(avoid \d+\))? lc=\[")
        self.assertRegex(out, r"(?m)^ASPECT free rect ")
        code, out = cli("-Keep", "0.4,0.6,0.4,0.6", "-Avoid", "0,0.3,0,1", "-Avoid", "0.7,1,0,1")
        self.assertRegex(out, r"(?m)^OVER_CAP needs 8[345]% rect ")

    def test_repeated_options(self):
        code, out = cli("-Keep", "0.1,0.3,0.3,0.9", "-Keep", "0.6,0.8,0.3,0.9",
                        "-Avoid", "0,0.05,0,1", "-Avoid", "0.95,1,0,1")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(re.findall(r"(?m)^KEEP ", out)), 2)
        self.assertIn("avoid_overlap 0%", out)
        r = crop_rect(out)
        self.assertLessEqual(r[0], 0.1)
        self.assertGreaterEqual(r[1], 0.8)
        self.assertLessEqual(r[2], 0.3)
        self.assertGreaterEqual(r[3], 0.9)

    def test_body_box(self):
        b = cropfit.body_box({"x0": 0.45, "x1": 0.55, "y0": 0.2, "y1": 0.3})
        for got, want in zip(b, [0.33, 0.67, 0.165, 1.0]):
            self.assertAlmostEqual(got, want, places=6)
        b = cropfit.body_box({"x0": 0.45, "x1": 0.55, "y0": 0.1, "y1": 0.15})
        self.assertAlmostEqual(b[3], 0.525, places=6)
        self.assertEqual(cropfit.body_box({"x0": 0.0, "x1": 0.1, "y0": 0.2, "y1": 0.3})[0], 0)

    def test_body_box_floor_and_output(self):
        r = {"x0": 0.45, "x1": 0.55, "y0": 0.4, "y1": 0.5}
        with tempfile.TemporaryDirectory() as d:
            f = self.write(d, "f.json", {"ok": True, "result": {"faces": [{"photo": 7, "rect": r}]}})
            code, out = cli("-Faces", f, "-Id", "7", "-Floor", "0.8", "-Keep", "0.1,0.2,0.95,1")
            self.assertEqual(code, 0, out)
            keeps = [l for l in out.splitlines() if l.startswith("KEEP ")]
            self.assertEqual(keeps[0], "KEEP 0.100,0.200,0.950,1.000")
            self.assertEqual(keeps[1].split()[1].split(",")[3], "0.800")
            code, out = cli("-Faces", f, "-Id", "7")
            self.assertIn("1.000", [l for l in out.splitlines() if l.startswith("KEEP ")][0].split()[1].split(",")[3])

    def test_floor_rejects(self):
        for v in ("0", "1.5", "nan", "-0.1"):
            code, out = cli("-Keep", "0.2,0.8,0.2,0.8", "-Floor", v)
            self.assertEqual(code, 2, v)
            self.assertIn("bad floor", out)
        r = {"x0": 0.45, "x1": 0.55, "y0": 0.4, "y1": 0.5}
        with tempfile.TemporaryDirectory() as d:
            f = self.write(d, "f.json", {"ok": True, "result": {"faces": [{"photo": 7, "rect": r}]}})
            code, out = cli("-Faces", f, "-Id", "7", "-Floor", "0.45")
            self.assertEqual(code, 2, out)
            self.assertIn("above a face", out)

    def test_cli_new_formats(self):
        code, out = cli("-Keep", "0.1,0.9,0.1,0.9", "-Avoid", "0,1,0,0.15", "-Avoid", "0,0.12,0,1", wh=(3000, 2000))
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"(?m)^CROP .* avoid_overlap \d+% \(avoid [12]\) lc=\[")
        self.assertNotIn("avoid_left", out)
        m = re.search(r"(?m)^ASPECT free rect (\S+) cut \d+% aspect (\d\.\d\d) avoid_overlap \d+% lc=\[", out)
        self.assertIsNotNone(m, out)
        r = [float(v) for v in m.group(1).split(",")]
        self.assertAlmostEqual((r[1] - r[0]) * 3000 / ((r[3] - r[2]) * 2000), float(m.group(2)), delta=0.02)

    def test_no_avoid_index_without_overlap(self):
        code, out = cli("-Keep", "0.2,0.8,0.2,0.8", "-Avoid", "0,0.1,0,1")
        self.assertIn("avoid_overlap 0% lc=", out)
        self.assertNotIn("(avoid", out)

    def write(self, d, name, obj):
        p = os.path.join(d, name)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(obj, f)
        return p

    def test_faces_files(self):
        r1 = {"x0": 0.4, "x1": 0.5, "y0": 0.2, "y1": 0.3}
        r2 = {"x0": 0.6, "x1": 0.7, "y0": 0.2, "y1": 0.3}
        with tempfile.TemporaryDirectory() as d:
            un = self.write(d, "un.json", {"ok": True, "command": "faces.unnamed", "result": {"faces": [
                {"photo": 7, "index": 0, "rect": r1}, {"photo": 8, "index": 0, "rect": r2}]}})
            pe = self.write(d, "pe.json", {"ok": True, "command": "faces.person", "result": {"confirmed": [
                {"photo": 7, "index": 1, "rect": r2}]}})
            self.assertEqual(len(cropfit.face_rects([un, pe], 7)), 2)
            code, out = cli("-Faces", un, "-Faces", pe, "-Id", "7")
            self.assertEqual(code, 0, out)
            self.assertEqual(len(re.findall(r"(?m)^KEEP ", out)), 2)

    def test_faces_not_ok(self):
        with tempfile.TemporaryDirectory() as d:
            bad = self.write(d, "bad.json", {"ok": False, "error": "x"})
            code, out = cli("-Faces", bad, "-Id", "7")
            self.assertEqual(code, 2)
            self.assertIn("bad faces file", out)

    def test_portrait_frame(self):
        code, out = cli("-Keep", "0.3,0.7,0.3,0.9", wh=(3072, 4608))
        self.assertEqual(code, 0, out)
        self.assertIn("aspect 2:3", out)

    def test_bad_margin_and_maxcut(self):
        for bad in ("-0.1", "nan"):
            code, out = cli("-Keep", "0.2,0.8,0.2,0.8", "-Avoid", "0,0.3,0,1", "-Margin", bad)
            self.assertEqual(code, 2, out)
            self.assertIn("bad margin", out)
        for bad in ("-5", "100", "nan"):
            code, out = cli("-Keep", "0.2,0.8,0.2,0.8", "-Avoid", "0,0.3,0,1", "-MaxCut", bad)
            self.assertEqual(code, 2, out)
            self.assertIn("bad maxcut", out)
        with self.assertRaises(ValueError):
            cropfit.fit(W, H, [[0.2, 0.8, 0.2, 0.8]], [], margin=-0.1)
        with self.assertRaises(ValueError):
            cropfit.fit(W, H, [[0.2, 0.8, 0.2, 0.8]], [], max_cut=-5)

    def grown(self, k, w, h, m=0.03):
        mx, my = m * min(w, h) / w, m * min(w, h) / h
        return [k[0] - mx, k[1] + mx, k[2] - my, k[3] + my]

    def assertContains(self, r, g):
        self.assertLessEqual(r[0], g[0] + 1e-3)
        self.assertGreaterEqual(r[1], g[1] - 1e-3)
        self.assertLessEqual(r[2], g[2] + 1e-3)
        self.assertGreaterEqual(r[3], g[3] - 1e-3)

    def test_free_aspect_contains_keep(self):
        k = [0.2, 0.8, 0.2, 0.8]
        res = cropfit.fit(W, H, [k], [[0, 0.3, 0, 1]], aspect="free")
        self.assertContains(res["rect"], self.grown(k, W, H))
        code, out = cli("-Keep", "0.2,0.8,0.2,0.8", "-Avoid", "0,0.3,0,1", "-Aspect", "free")
        self.assertEqual(code, 0, out)
        r = crop_rect(out)
        label = re.search(r"aspect (\S+)", out).group(1)
        ratio = (r[1] - r[0]) * W / ((r[3] - r[2]) * H)
        self.assertNotEqual(label, "3:2")
        self.assertAlmostEqual(ratio, float(label.split(":")[0]) / float(label.split(":")[1]), delta=0.02)

    def test_portrait_contains_keep(self):
        k = [0.3, 0.7, 0.3, 0.9]
        res = cropfit.fit(3072, 4608, [k], [[0, 0.1, 0, 1]])
        self.assertContains(res["rect"], self.grown(k, 3072, 4608))

    def test_string_photo_id(self):
        r = {"x0": 0.4, "x1": 0.5, "y0": 0.2, "y1": 0.3}
        with tempfile.TemporaryDirectory() as d:
            p = self.write(d, "f.json", {"ok": True, "result": {"faces": [{"photo": "7", "rect": r}]}})
            self.assertEqual(len(cropfit.face_rects([p], 7)), 1)
            self.assertEqual(len(cropfit.face_rects([p], "7")), 1)

    def test_bad_rect_names_file(self):
        good = {"x0": 0.4, "x1": 0.5, "y0": 0.2, "y1": 0.3}
        with tempfile.TemporaryDirectory() as d:
            g = self.write(d, "good.json", {"ok": True, "result": {"faces": [{"photo": 7, "rect": good}]}})
            b = self.write(d, "bad.json", {"ok": True, "result": {"faces": [
                {"photo": 7, "rect": {"x0": 0.6, "x1": 0.5, "y0": 0.2, "y1": 0.3}}]}})
            code, out = cli("-Faces", g, "-Faces", b, "-Id", "7")
            self.assertEqual(code, 2)
            self.assertIn("bad faces file: " + b, out)
            self.assertNotIn(g, out)

    def test_speed(self):
        t = time.time()
        code, out = cli(*self.ALT)
        self.assertEqual(code, 0, out)
        self.assertLess(time.time() - t, 2.0)


if __name__ == "__main__":
    unittest.main()
