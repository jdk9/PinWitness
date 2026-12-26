"""Recompute the development and hint controls independently of the blind studies."""
import unittest

from pinwitness import intent, query
from tools import regression, hint_probe, holdout


class Regressions(unittest.TestCase):
    def test_known_questions_do_not_become_new_evidence(self):
        groups = regression.check()
        self.assertEqual(set(groups), {"ten", "twenty"})
        self.assertEqual([groups[k]["all"]["before"] for k in ("ten","twenty")], [47,51])
        self.assertEqual([groups[k]["all"]["after"] for k in ("ten","twenty")], [50,99])
        self.assertEqual(groups["twenty"]["all"]["lost"],1)
        self.assertEqual(groups["twenty"]["olmo"]["after"],19)

    def test_interventions_change_only_the_declared_prompt_fields(self):
        for _,q,_ in holdout.inputs()[0]:
            choice = intent.classify(q)
            rows = query.examples(choice)
            self.assertEqual(len(rows),6)
            self.assertEqual({t for _,t in rows},set(intent.LABELS))
            self.assertEqual(sum(t==choice.topic for _,t in rows),2)
            prompt = query.prompt(q,choice)
            self.assertLessEqual(len(prompt.encode()),2020)
            rival, others = hint_probe.versions(q,choice)
            self.assertNotEqual(rival,choice.topic)
            alt=others["alternative"]
            self.assertEqual(prompt.splitlines()[:-1],alt.splitlines()[:-1])
            self.assertEqual(alt.splitlines()[-1],q+" | "+query.HINTS[rival]+" ->")
            self.assertEqual(others["examples"].splitlines()[-1],q+" ->")
            self.assertEqual(others["examples"].splitlines()[1:-1],
                             [f"{text} -> {t}" for text,t in rows])

    def test_all_controls_preserved_including_wrong_outputs(self):
        scores = hint_probe.check()
        self.assertEqual(len(scores),5)
        self.assertEqual(sum(r["examples"] for r in scores.values()),88)
        self.assertEqual(sum(r["hint_wrong"] for r in scores.values()),100)
        self.assertEqual(sum(r["alternative"] for r in scores.values()),17)
        self.assertEqual(sum(r["followed"] for r in scores.values()),78)
