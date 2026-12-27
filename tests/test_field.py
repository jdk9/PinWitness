"""Pinned first attempts and original grading rules for the third study."""
import copy
import json
import unittest

from tools import field_verify as field


class FieldArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.questions,cls.rows,cls.checks,cls.timings=field.check()

    def test_full_record_accounting_and_unchanged_topic_scores(self):
        self.assertEqual(len(self.questions),100)
        self.assertEqual(len(field.paths()),19)
        self.assertEqual(sum(len(rs) for group in self.rows.values() for rs in group.values()),1700)
        self.assertEqual(sum(len(x) for x in self.timings.values()),1699)
        self.assertEqual([sum(r.passed for r in self.rows[field.BASE][name])
                          for name in ("qwen3","smol","granite","mini","olmo")],
                         [30,24,27,29,29])
        one=self.rows[field.LAST]
        both=field.tally(self.questions,self.rows[field.FIRST],one)
        self.assertEqual((both["all"]["before"],both["all"]["after"]),(335,435))
        self.assertEqual(sum(r.passed for r in self.rows[field.FIRST]["index"]),79)
        for name,items in self.checks.items():
            with self.subTest(model=name):
                self.assertEqual(sum(r.passed for r in one[name]),87)
                self.assertEqual([i+1 for i,r in enumerate(one[name]) if r.error],[55,59])
                self.assertEqual(len(items),64)
                self.assertEqual(sum(items.values()),57)
                self.assertEqual(sum(field.strict(one[name],items)),86)
                self.assertTrue(one[name][90].passed)
                self.assertFalse(items[91])
        self.assertEqual(one["olmo"][26].raw,"changes")
        self.assertEqual(one["index"][26].raw,"log")
        self.assertEqual(self.questions[26][3],"probes")

    def test_no_success_from_a_stopped_run_and_no_fabricated_elapsed_time(self):
        raw=json.loads((field.DATA/"baseline/smol.json").read_bytes())
        row=raw["runs"][39]
        self.assertEqual(row["interruption"],"KeyboardInterrupt")
        self.assertFalse(self.rows[field.BASE]["smol"][39].passed)
        self.assertIsNone(row["exit"])
        self.assertIsNone(row["elapsed_ms"])
        self.assertEqual(len(field.timings(raw,field.BASE,"smol")),99)
        for changes in (dict(exit=2),dict(elapsed_ms=100),dict(id=30),dict(error=None)):
            bad=copy.deepcopy(raw)
            bad["runs"][39].update(changes)
            with self.assertRaises(ValueError):
                field.timings(bad,field.BASE,"smol")
        with self.assertRaises(ValueError):
            field.timings(raw,field.BASE,"olmo")
