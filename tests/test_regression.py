"""Recompute the development and hint controls independently of the blind studies."""
import unittest
import json
from unittest.mock import patch

from pinwitness import intent, query
from tools import regression, hint_probe, holdout
from tests.test_desk import invoke, AB, OLD


class Regressions(unittest.TestCase):
    def test_recheck_new_replies_including_the_named_signal(self):
        cases, hashes = holdout.inputs(archived=False)
        tag = "qwen3"
        doc = dict(inputs=hashes,model=holdout.original.MODELS[tag],results=[])
        for lang,q,goal in cases:
            code = 2 if goal=="other" else 0
            with patch("pinwitness.query.run_model",return_value=" "+goal+"\n"):
                out = invoke(self,"ask",*AB,"--log",OLD,"--question",q,"--model","dummy.gguf",
                             "--runner","llama-completion","--json",code=code)
            doc["results"].append(dict(language=lang,question=q,expected=goal,
                                       reply=json.loads(out),exit=code,passed=True))
        views=holdout.direct_views()
        self.assertEqual(holdout.verify(tag,doc,cases,hashes,views)["total"],20)
        self.assertEqual([pin["key"] for pin in doc["results"][11]["reply"]["pins"]],["J5.4"])
        self.assertEqual([row["id"] for row in doc["results"][18]["reply"]["detail"]],["P012"])
        details=doc["results"][3]["reply"]["detail"]
        # The question asks for the matching SDA contact on J4. The adjacent
        # SCL isolation row W002 would answer a different question.
        self.assertEqual([r["id"] for r in details],["P016"])
        self.assertEqual([(p["key"], p["net"]) for p in details[0]["pins"]],
                         [("J4.3","SDA"),("J5.4","SDA")])
        self.assertEqual(details[0]["expected"], "closed")
        details[0]["expected"]="open"
        with self.assertRaises(ValueError):
            holdout.verify(tag,doc,cases,hashes,views)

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
