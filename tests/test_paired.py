"""The recorded model output and the board-backed reply are separate obligations."""
from copy import deepcopy
import json
import unittest
from tools import paired_run as run, paired_verify as audit


class PairedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest, cls.cases = audit.inputs()
        cls.views = audit.holdout.direct_views()
        cls.doc = json.loads((run.DATA/"before-qwen3.json").read_bytes())

    def verify(self, doc):
        return audit.verify_document("qwen3", "before", doc, self.manifest, self.cases, self.views, None)

    def test_version_file_order_metadata_and_unedited_bytes(self):
        self.assertEqual(len(self.verify(self.doc)), len(self.cases))
        for key in ("commit", "questions", "model", "runtime"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.verify(dict(self.doc, **{key: None}))
        rows = self.doc["runs"]
        for changed in (rows[1:], rows[::-1], [rows[0]]*len(rows)):
            with self.assertRaises(ValueError):
                self.verify(dict(self.doc, runs=changed))
        doc = deepcopy(self.doc)
        doc["responses"][rows[0]["sha256"]] += " "
        with self.assertRaisesRegex(ValueError, "changed CLI output"):
            self.verify(doc)

    def test_wrong_label_blocked_by_guard_is_a_failure(self):
        expected = "other"
        output = dict(topic="other", raw=" probes\n", evidence=None,
                      disagreement=dict(index="other", model="probes"))
        result = audit.verify_answer("demo", expected, dict(exit=2, error=None),
                                     json.dumps(output), self.views, "other")
        self.assertTrue(result.blocked)
        self.assertFalse(result.passed)
        self.assertEqual(result.raw, "probes")
        self.assertEqual(result.selected, "other")

    def test_checks_real_evidence_even_if_selecting_the_wrong_topic(self):
        for target in ("log", "coverage"):
            reply = deepcopy(self.views["log"][1])
            reply["raw"] = " log\n"
            row = dict(exit=0, error=None)
            self.assertEqual(audit.verify_answer("demo", target, row, json.dumps(reply),
                                                 self.views).passed, target == "log")
            reply["evidence"]["tested"] += 1
            with self.assertRaisesRegex(ValueError, "full evidence"):
                audit.verify_answer("demo", target, row, json.dumps(reply), self.views)

    def test_error_counts_as_miss_and_keeps_denominator(self):
        for error, code, text in (("no output", 2, ""), ("timeout", -1, ""),
                                  ("invalid json", 1, "not json"), ("missing topic", 0, "{}")):
            outcome = audit.verify_answer("demo", "other", dict(exit=code, error=error), text, self.views)
            self.assertFalse(outcome.passed)
            self.assertEqual(outcome.error, error)
        good = audit.Result("other", "other", True)
        groups = audit.aggregate([("zh", "...", "other")], {"trial": [(good, outcome)]})
        self.assertEqual([groups["trial"][k] for k in ("n", "lost", "before", "after", "after_error")],
                         [1, 1, 1, 0, 1])

    def test_complete_scores_and_transition_identities(self):
        cases, index, paired = audit.check()
        self.assertEqual(len(index), len(cases))
        self.assertEqual(set(paired), set(run.MODELS))
        for name, scores in audit.aggregate(cases, paired).items():
            with self.subTest(name=name):
                self.assertEqual(scores["before"], scores["lost"] + scores["both"])
                self.assertEqual(scores["after"], scores["fixed"] + scores["both"])
                self.assertEqual(scores["n"], sum(scores[k] for k in ("both", "lost", "fixed", "neither")))
                self.assertEqual(scores["n"], 250 if name == "all" else 125 if name in ("zh", "en") else 50)
