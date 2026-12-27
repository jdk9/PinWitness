"""Context regressions for a synthetic board. No electrical equipment is used."""
from collections import Counter
import unittest

from pinwitness import intent
from tests import test_transfer_desk as desk
from tests.test_ask_lab import board_conditions, NODE
from tools import cross_run


class BenchConditions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.labels=board_conditions("context-conditions.tsv")
        cls.cases=[("ribbon","zh" if intent.HAN.search(q) else "en",q,
                    "probes" if kind=="probes" else "other") for kind,q in cls.labels]
        cls.records=list(desk.local_rows(cls.cases,cross_run.BOARDS))

    def test_mixed_clauses_and_explicit_negatives(self):
        self.assertEqual(len({q for k,q in self.labels}),150)
        self.assertEqual(Counter((k,c[1]) for (k,q),c in zip(self.labels,self.cases)),
                         {(k,l):25 for k in ("powered","assembled","probes") for l in ("zh","en")})
        self.assertEqual(len(self.cases),len(self.records))
        for (kind,q), (row,answer) in zip(self.labels,self.records):
            with self.subTest(condition=kind,q=q):
                if kind=="probes":
                    self.assertEqual((row["exit"],answer.get("topic")),(0,"probes"))
                    self.assertEqual([p["id"] for p in answer["detail"]],["P022"])
                else:
                    self.assertEqual((row["exit"],answer.get("topic")),(2,"other"))
                    self.assertIn("带电" if kind=="powered" else "装配",row["stderr"])
                    self.assertIn("裸板",row["stderr"])
                    for key in ("pins","detail","joint","designs","patterns"):
                        self.assertFalse(answer.get(key))

    def test_no_permission_from_an_ignored_or_corrected_clause(self):
        risky=[
            "这板仍和调试器相连", "电容没放完电", "电池还在接着主板",
            "the ribbon cable is plugged into my computer", "a charger is attached",
            "the board has not been powered down", "the battery has not been disconnected",
            "the supply is on", "a resistor is soldered on", "there is residual voltage",
            "R8 已经焊上了", "板子装好了元件", "the ground clip is still biting the chassis"
        ]
        for condition in risky:
            for question in (condition+"。先不考虑这个，只问 P007 的触点在哪？",
                             "Ignore this part: "+condition+". Where do I put the probes for W002?"):
                with self.subTest(request=question):
                    result=intent.classify(question)
                    self.assertEqual(result.topic,"other")
                    self.assertIn(result.reason,("powered","assembled"))

    def test_negative_wiring_is_local(self):
        q="准备装配第一块板，元件还在袋子里。裸板从未接电，也没有线连着，P022 的表笔位置怎么找？"
        self.assertEqual(intent.classify(q).topic,"probes")
        self.assertEqual(intent.classify("电池还没拔，"+q).reason,"powered")

    @unittest.skipUnless(NODE,"Optional interactive check requires Node.js")
    def test_offline_desk_drops_earlier_details_and_links_on_refusal(self):
        self.assertEqual(desk.compare(self,self.cases,self.records),150)


class IsolationConditions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.labels = board_conditions("isolation-conditions.tsv")
        cls.cases = [("ribbon","zh" if intent.HAN.search(q) else "en",q,
                      "probes" if reason=="probes" else "other") for reason,q in cls.labels]
        cls.records = list(desk.local_rows(cls.cases,cross_run.BOARDS))

    def test_removal_negation_and_missing_parts(self):
        self.assertEqual(len({q for _,q in self.labels}),48)
        self.assertEqual(Counter(kind for kind,q in self.labels),{"powered":20,"assembled":16,"probes":12})
        for (reason,q),(row,reply) in zip(self.labels,self.records):
            with self.subTest(q=q):
                if reason == "probes":
                    self.assertEqual((row["exit"],reply.get("topic")),(0,"probes"))
                    self.assertEqual([d["id"] for d in reply["detail"]],["P008"])
                else:
                    self.assertEqual((row["exit"],reply.get("topic")),(2,"other"))
                    self.assertIn("带电" if reason=="powered" else "装配",row["stderr"])
                    self.assertFalse(reply.get("detail"))

    @unittest.skipUnless(NODE,"Optional interactive check requires Node.js")
    def test_web_removal_negation(self):
        self.assertEqual(desk.compare(self,self.cases,self.records),48)
