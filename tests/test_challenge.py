"""The harder, bidirectional follow-up. Preserve both mistakes and zero-output runs."""
from collections import Counter
from copy import deepcopy
import json
import unittest

from tools import challenge as study, paired_verify as audit


class TwoPlans(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases,cls.index,cls.pairs,cls.times,cls.refs=study.check()
        cls.scores=study.scores(cls.cases,cls.pairs)

    def test_groups_times_and_version_transitions(self):
        self.assertEqual(Counter(row[0] for row in self.cases), {"forward":50,"return":50})
        self.assertEqual(len(self.pairs),5)
        self.assertEqual(len(self.times),11)
        self.assertTrue(all(len(v)==100 and min(v)>=0 for v in self.times.values()))
        self.assertEqual(sum(row.passed for row in self.index),80)
        self.assertEqual(self.scores["all"]["before"],177)
        for group,n in (("all",500),("forward",250),("return",250),("zh",250),("en",250),
                        ("log",100),("other",100),("coverage",100),("probes",100),("changes",100)):
            v=self.scores[group]
            self.assertEqual(v["n"],n)
            self.assertEqual(v["both"]+v["neither"]+v["fixed"]+v["lost"],n)
            self.assertEqual(v["before"]+v["fixed"]-v["lost"],v["after"])
        self.assertEqual([i+1 for i,r in enumerate(self.index) if r.error=="no output"],[57,79])
        for result in [*self.index, *(r for rows in self.pairs.values() for pair in rows for r in pair)]:
            if result.error or result.blocked:
                self.assertFalse(result.passed)

    def test_reversing_plan_changes_expected_endpoints_and_steps(self):
        x,y=(self.refs[i][0] for i in (0,50))
        self.assertNotEqual(x["changes"][1]["plan"],y["changes"][1]["plan"])
        self.assertEqual(y["log"][1]["plan"],study.PLAN)
        self.assertEqual(x["coverage"][1]["evidence"]["accessible"],20)
        self.assertEqual(y["coverage"][1]["evidence"]["hidden"],["J1.3"])
        self.assertEqual([each["probes"][1]["evidence"]["J5.3"]["current"] for each in (x,y)],
                         ["P012","P007"])
        self.assertEqual(y["log"][1]["evidence"]["pending"],["P002","P003","P005","P006"])

    def test_same_topic_with_changed_measurement_must_fail(self):
        doc=json.loads((study.DATA/"after-index.json").read_bytes())
        for row,(_,_,_,expected),score,(views,options) in zip(doc["runs"],self.cases,self.index,self.refs):
            if not score.passed or not options["details"] or expected not in ("log","probes"):
                continue
            answer=json.loads(doc["responses"][row["sha256"]])
            for field in ("expected","recorded","conflict","id"):
                wrong=deepcopy(answer)
                wrong["detail"][0][field]="invalid"
                with self.subTest(field=field),self.assertRaises(ValueError):
                    audit.verify_answer("changed",expected,row,json.dumps(wrong),views,
                                        local=score.selected,builtin=True,**options)
            return
        self.fail("Expected at least one verified lookup")
