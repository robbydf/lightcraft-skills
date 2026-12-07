"""Tests for the looks section of preferences.example.md: standard library only, no LightCraft needed.

Run from the repo root:
  python -E -m unittest discover -s tests -p test_looks_prefs.py -v
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)

import looks  # noqa: E402


PREFS = os.path.join(ROOT, "preferences.example.md")


class LooksPrefs(unittest.TestCase):
    def setUp(self):
        self.looks, _ = looks.load_prefs(PREFS)

    def test_photoshoot_loaded(self):
        ps = self.looks["look.photoshoot"]
        self.assertEqual(len(ps), 18)
        self.assertEqual(ps["light.blacks"], -32.0)
        self.assertEqual(ps["grading.shadows.hue"], 215.0)
        self.assertEqual(len(self.looks["look.night"]), 13)

    def test_no_extra_looks(self):
        names = {name[len("look."):] for name in self.looks}
        self.assertEqual(names, {"night", "light_show", "daylight", "photoshoot"})


if __name__ == "__main__":
    unittest.main()
