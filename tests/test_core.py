"""Unit tests for the pieces written here rather than vendored.

    python3 -m unittest discover -s tests
"""
import unittest

from eq_datamine import diff, spelltext
from eq_datamine.config import label_key


def eff(slot, spa, base, mx=0, base2=0, calc=100):
    return {"slot": slot, "spa": spa, "base": base, "base2": base2, "calc": calc, "max": mx}


class RenderTest(unittest.TestCase):
    def test_slots_and_duration(self):
        s = {"description": "Burns for between #1 and @1 damage every six seconds for %z.",
             "effects": [eff(1, 0, -3, -5)], "duration_formula": 1, "duration_ticks": 35}
        self.assertEqual(spelltext.render(s),
                         "Burns for between 3 and 5 damage every six seconds for 3m 30s.")

    def test_uncapped_max_is_base(self):
        s = {"description": "Heals #1 to @1.", "effects": [eff(1, 0, 100, 0)]}
        self.assertEqual(spelltext.render(s), "Heals 100 to 100.")

    def test_missing_slot_left_visible(self):
        s = {"description": "Does #3 damage.", "effects": [eff(1, 0, 5)]}
        self.assertEqual(spelltext.render(s), "Does #3 damage.")

    def test_reference_to_other_spell(self):
        other = {"id": 46243, "name": "Snare", "effects": [eff(1, 3, -40)],
                 "duration_formula": 1, "duration_ticks": 10}
        s = {"description": "Triggers *46243%N, slowing by *46243#1% for *46243%Z.",
             "effects": [eff(1, 0, 1)]}
        self.assertEqual(spelltext.render(s, {46243: other}.get),
                         "Triggers Snare, slowing by 40% for 1m.")

    def test_unresolved_reference_kept(self):
        s = {"description": "Triggers *999%N.", "effects": []}
        self.assertEqual(spelltext.render(s, lambda i: None), "Triggers *999%N.")

    def test_trailer_dropped(self):
        s = {"description": "Heals you.{39}%Q", "effects": []}
        self.assertEqual(spelltext.render(s), "Heals you.")

    def test_named_tag(self):
        s = {"description": "Lowers your faction with {45}#1.", "effects": [eff(1, 0, 1791)]}
        self.assertEqual(spelltext.render(s, named={(45, 1791): "Shades of Alra"}),
                         "Lowers your faction with Shades of Alra.")

    def test_quoted_columns(self):
        s = {"description": "Hits %T targets, %L times, hate %H.", "effects": [],
             "max_targets": 4, "hit_number": 3, "hate": -500}
        self.assertEqual(spelltext.render(s), "Hits 4 targets, 3 times, hate 500.")

    def test_duration_text(self):
        self.assertEqual(spelltext.duration_text(50, 0), "permanent")
        self.assertEqual(spelltext.duration_text(1, 0), "instant")
        self.assertEqual(spelltext.duration_text(1, 610), "up to 1h 1m")


class LabelOrderTest(unittest.TestCase):
    def test_same_day_order(self):
        labels = ["2026-12-01-post-patch", "2026-12-01-pre-patch", "2026-10-23-pre-hotfix",
                  "2026-10-23-post-patch", "2026-08-25-pre-patch-2", "2026-08-25-post-patch",
                  "2026-08-25-post-patch-2", "2026-08-25-pre-patch", "2026-08-20-baseline"]
        self.assertEqual(sorted(labels, key=label_key), [
            "2026-08-20-baseline",
            "2026-08-25-pre-patch", "2026-08-25-post-patch",
            "2026-08-25-pre-patch-2", "2026-08-25-post-patch-2",
            "2026-10-23-post-patch", "2026-10-23-pre-hotfix",
            "2026-12-01-pre-patch", "2026-12-01-post-patch",
        ])


class DiffHelpersTest(unittest.TestCase):
    def test_slot_changes(self):
        a = [eff(1, 9, 1, calc=108)]
        b = [eff(1, 9, 0, calc=1002), eff(2, 0, 5)]
        out = diff.slot_changes(a, b)
        self.assertEqual(out[0], "slot 1 (wisdom): base 1 → 0, calc 108 → 1002")
        self.assertTrue(out[1].startswith("slot 2: added"))

    def test_starting_changes(self):
        a = [{"kind": "race", "id": 130, "who": "Kerran", "adjust": -1000}]
        b = [{"kind": "race", "id": 130, "who": "Kerran", "adjust": -50},
             {"kind": "class", "id": 1, "who": "Warrior", "adjust": 100}]
        self.assertEqual(diff.starting_changes(a, b),
                         ["+ Warrior (class): +100", "Kerran (race): -1000 → -50"])

    def test_component_changes(self):
        a = [{"index": 1, "kind": "task", "value": 5, "text": "Visit East Cabilis", "optional": False}]
        b = [{"index": 1, "kind": "task", "value": 5, "text": "Visit Cabilis", "optional": False}]
        self.assertEqual(diff.component_changes(a, b), ["“Visit East Cabilis” → “Visit Cabilis”"])


if __name__ == "__main__":
    unittest.main()
