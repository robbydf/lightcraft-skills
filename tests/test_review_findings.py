"""CLI failures, restore safety and edge cases of the run helpers (fake lightcraft-cli)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from test_run_helpers import FakeCli, dev, read, write
from test_scripts import HAVE_IMG, SCRIPTS, catalog, git_bash, run


def lcjson(what, result, command):
    text = json.dumps({"command": command, "ok": True, "result": result})
    return subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "lcjson.py"), what],
                          input=text, capture_output=True, text=True).stdout.strip()


def amounts(cli, pid):
    return [m["adjust"]["amount"] for m in cli.state(pid)["masks"]]


@unittest.skipUnless(git_bash(), "no bash")
class MaskOffSafety(unittest.TestCase):
    def test_develop_get_failure_is_an_error(self):
        cli = FakeCli({"7": dev([100])}, fail_get=True)
        code, out = cli.sh("mask-off.sh", cli.home + "/nm", 7)
        self.assertNotEqual(code, 0, out)
        self.assertFalse(os.path.exists(os.path.join(cli.home, "nm", "7-nm.jpg")))

    def test_photo_without_mask_is_skipped_with_a_warning(self):
        cli = FakeCli({"7": dev()})
        code, out = cli.sh("mask-off.sh", cli.home + "/nm", 7)
        self.assertEqual(code, 0, out)
        self.assertIn("7 has no mask", out)
        self.assertFalse(os.path.exists(os.path.join(cli.home, "nm", "7-nm.jpg")))

    def test_amounts_survive_a_killed_run(self):
        cli = FakeCli({"7": dev([0, 0])})   # what a killed run leaves behind, with its record
        nm = os.path.join(cli.home, "nm")
        write(os.path.join(nm, "7.amounts"), "1:100 2:33.333333\n")
        code, out = cli.sh("mask-off.sh", "--restore", cli.home + "/nm")
        self.assertEqual(code, 0, out)
        self.assertEqual(amounts(cli, 7), [100, 33.333333])
        self.assertFalse(os.path.exists(os.path.join(nm, "7.amounts")))

    def test_record_removed_and_exact_amount_restored(self):
        cli = FakeCli({"7": dev([33.333333])})
        code, out = cli.sh("mask-off.sh", cli.home + "/nm", 7)
        self.assertEqual(code, 0, out)
        self.assertEqual(amounts(cli, 7), [33.333333])
        self.assertFalse(os.path.exists(os.path.join(cli.home, "nm", "7.amounts")))

    def test_run_folder_stop_flag(self):
        cli = FakeCli({"7": dev([100])})
        write(os.path.join(cli.home, "stop"), "")
        code, out = cli.sh("mask-off.sh", cli.home + "/nm", 7)
        self.assertEqual(code, 3, out)
        self.assertNotIn("app.export", cli.calls() if os.path.exists(os.path.join(cli.home, "calls.log")) else "")

    def test_name_filter_leaves_other_masks(self):
        photo = dev([100, 100])
        photo["masks"][1]["name"] = "Ground"
        cli = FakeCli({"7": photo})
        code, out = cli.sh("mask-off.sh", cli.home + "/nm", 7, "--name", "Subject")
        self.assertEqual(code, 0, out)
        adjusted = [l for l in cli.calls().splitlines() if l.startswith("mask.adjust")]
        self.assertTrue(adjusted and all('"id": "1"' in l for l in adjusted), adjusted)


@unittest.skipUnless(git_bash(), "no bash")
class OtherShellFailures(unittest.TestCase):
    def test_iso_failure_reported(self):
        cli = FakeCli({"501": {}}, fail_metadata=True)
        code, out = cli.sh("iso.sh", 501)
        self.assertNotEqual(code, 0, out)
        self.assertIn("501 error", out)

    def test_add_to_mask_with_parts_without_seg(self):
        photo = dev([100])
        photo["masks"][0]["components"] = [{"shape": {}}, {"shape": {}}]   # brush / subject parts
        cli = FakeCli({"4": photo})
        code, out = cli.sh("seg-chain.sh", cli.home, 4, "Subject", "--add", "boy in cap", "--max", 8)
        self.assertEqual(code, 0, out)
        done = read(os.path.join(cli.home, "seg-4.done"))
        self.assertIn("(prepare:", done)
        self.assertNotIn("\n", done.strip())

    def test_batch_rejects_a_line_without_parts(self):
        cli = FakeCli({"1": dev()})
        jobs = os.path.join(cli.home, "jobs.txt")
        write(jobs, "1|\n")
        code, out = cli.sh("seg-batch.sh", cli.home, "Subject", jobs)
        self.assertIn("0 ok, 1 failed", read(os.path.join(cli.home, "seg-batch.done")), out)
        self.assertEqual(cli.state(1)["masks"], [])

    def test_batch_after_timeout_waits_then_goes_on(self):
        cli = FakeCli({"1": dev(), "2": dev()})
        jobs = os.path.join(cli.home, "jobs.txt")
        write(jobs, "1|nothing here\n2|girl\n")
        code, out = cli.sh("seg-batch.sh", cli.home, "Subject", jobs, "--max", 1)
        self.assertEqual(code, 0, out)
        self.assertIn("1 ok, 1 failed 1", read(os.path.join(cli.home, "seg-batch.done")))

    def test_batch_stops_when_sam_stays_busy_after_a_timeout(self):
        cli = FakeCli({"1": dev(), "2": dev()}, busy_after_add=True)
        jobs = os.path.join(cli.home, "jobs.txt")
        write(jobs, "1|nothing here\n2|girl\n")
        cli.env["SEG_BATCH_IDLE_MAX"] = "2"
        code, out = cli.sh("seg-batch.sh", cli.home, "Subject", jobs, "--max", 1)
        self.assertEqual(code, 4, out)
        self.assertEqual(cli.state(2)["masks"], [])

    def test_denoise_rerun_after_another_change(self):
        cli = FakeCli({"1": dev()})
        code, out = cli.sh("denoise-batch.sh", cli.home, 75, 1)
        self.assertEqual(code, 0, out)
        path = os.path.join(cli.home, "state.json")
        state = json.loads(read(path))
        state["photos"]["1"]["light"]["exposure"] = 0.3   # the look reverted or changed in between
        write(path, json.dumps(state))
        code, out = cli.sh("denoise-batch.sh", cli.home, 75, 1)
        self.assertEqual(code, 0, out)

    def test_denoise_stop_code_and_bad_per(self):
        cli = FakeCli({"1": dev()})
        for bad in (0, "x"):
            code, out = cli.sh("denoise-batch.sh", cli.home, 75, 1, "--per", bad)
            self.assertEqual(code, 1, out)
            self.assertIn("--per", out)
        write(os.path.join(cli.home, "stop"), "")
        code, out = cli.sh("denoise-batch.sh", cli.home, 75, 1)
        self.assertEqual(code, 3, out)


class Python(unittest.TestCase):
    def test_iso_prefers_iso_speed_never_sensitivity_type(self):
        exif = [{"name": "Sensitivity Type", "value": "2"}, {"name": "ISO Speed", "value": "6400"}]
        self.assertEqual(lcjson("iso", {"exif": exif}, "photo.allMetadata"), "6400")
        self.assertEqual(lcjson("iso", {"exif": exif[:1]}, "photo.allMetadata"), "?")
        self.assertEqual(lcjson("iso", {"exif": exif[:1] + [{"name": "Recommended Exposure Index", "value": "800"}]},
                                "photo.allMetadata"), "800")

    def test_chunklist_keeps_untimed_and_split_series_and_size(self):
        d = tempfile.mkdtemp()
        photos = [{"id": i, "fileName": f"{i}.ARW", "captured": f"2026-11-01T10:00:{s:02d}", "flag": f}
                  for i, s, f in ((1, 0, "none"), (2, 8, "reject"), (3, 16, "none"), (4, 40, "none"))]
        photos.append({"id": 5, "fileName": "5.ARW", "captured": None, "flag": "none"})
        catalog(os.path.join(d, "p.json"), photos)
        write(os.path.join(d, "faces-A.json"),
              json.dumps({"result": {"confirmed": [{"photo": i, "rect": {}} for i in (1, 4, 5)]}}))
        code, out = run("chunklist.py", os.path.join(d, "p.json"), "--faces",
                        os.path.join(d, "faces-A.json"), "--size", 2, "--out", d)
        self.assertEqual(code, 0, out)
        self.assertEqual(read(os.path.join(d, "chunk01.txt")).strip(), "1,3")   # the reject doesn't split it
        self.assertEqual(read(os.path.join(d, "chunk02.txt")).strip(), "4,5")

    def test_review_keeps_a_keep_question_with_other_options(self):
        d = tempfile.mkdtemp()
        write(os.path.join(d, "review.jsonl"), json.dumps(
            {"id": 1, "decide": {"q": "Keep this edit?", "options": ["Keep", "Revert the look, keep denoise"]}}) + "\n")
        code, out = run("review.py", os.path.join(d, "p.html"), d)
        self.assertIn("1 to decide", out)

    def test_editlog_accepts_ladder(self):
        d = tempfile.mkdtemp()
        run("editlog.py", d, "init")
        code, out = run("editlog.py", d, "done", 1, "r1", "ladder=daylight", "mask=none")
        self.assertEqual(code, 0, out)

    def test_cards_rejects_images_it_would_drop_or_mislabel(self):
        d = tempfile.mkdtemp()
        write(os.path.join(d, "a.png"), "a")
        write(os.path.join(d, "a.jpg"), "a")
        for card in ({"batch": "pass", "before": os.path.join(d, "a.jpg")},
                     {"id": 1, "before": os.path.join(d, "a.png")}):
            write(os.path.join(d, "in.jsonl"), json.dumps(card) + "\n")
            code, out = run("cards.py", os.path.join(d, "out"), os.path.join(d, "in.jsonl"))
            self.assertNotEqual(code, 0, out)
        self.assertFalse(os.path.exists(os.path.join(d, "out")))


@unittest.skipUnless(HAVE_IMG, "needs Pillow and numpy")
class GainsEdges(unittest.TestCase):
    def test_black_after_background_and_no_cover(self):
        from PIL import Image, ImageDraw
        d = tempfile.mkdtemp()
        write(os.path.join(d, "b.json"), json.dumps({"9": {"A": "0,0.5,0,1", "bg1": "0.5,1,0,1"}}))
        for name, bg in (("nm", 60), ("fin", 0)):
            os.makedirs(os.path.join(d, name))
            im = Image.new("RGB", (100, 100), (80, 80, 80))
            ImageDraw.Draw(im).rectangle([50, 0, 99, 99], fill=(bg, bg, bg))
            im.save(os.path.join(d, name, f"9-{name}.jpg"), quality=100)
        args = ("facelift.py", "gains", os.path.join(d, "b.json"), "--off", os.path.join(d, "nm"),
                "--on", os.path.join(d, "fin"))
        code, out = run(*args)
        self.assertEqual(code, 0, out)
        self.assertIn("NOT COVERED", out)
        code, out = run(*args, "--no-cover")
        self.assertNotIn("NOT COVERED", out)


if __name__ == "__main__":
    unittest.main()
