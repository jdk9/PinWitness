"""Named signals, repeated references, exclusions and common probe positions."""
import json
from pathlib import Path
import unittest

from pinwitness import lookup, native, analysis, intent
from tests.test_desk import AB, OLD, UART, invoke
from tests.support import A, B, Workspace


class EvidenceQuestions(Workspace):
    def ask(self, board, *query):
        return json.loads(invoke(self,"ask",*board,*query,"--json"))

    def test_natural_numbers_and_shared_connector_lists_keep_request_order(self):
        for text in ("J5.4/3", "pins four and three of J5", "fourth and third contacts on J5",
                     "J5’s fourth and third pads", "J5第四脚搭第三脚"):
            with self.subTest(q=text):
                self.assertEqual([p["key"] for p in self.ask(AB,"--question",text)["evidence"]],
                                 ["J5.4","J5.3"])
        for text in ("Ｊ５：４","J5’s fourth contact","fourth pin on J5"):
            self.assertEqual(self.ask(AB,"--question",text)["evidence"][0]["key"],"J5.4")
        pool = {f"H1.{i}": dict(net="T"+str(i)) for i in range(1,100)}
        self.assertEqual(lookup.mentioned("H1 第十二脚接到第八十一脚",pool),["H1.12","H1.81"])
        self.assertEqual(lookup.mentioned("H1.14/H1.1",pool), ["H1.14","H1.1"])
        self.assertEqual(lookup.mentioned("H1.12、3.3V",pool),["H1.12"])
        with self.assertRaises(native.BoardError):
            lookup.mentioned("H1.1/101",pool)

    def test_same_signal_tracks_revision_and_only_unique_assignment(self):
        for text in ("J5 的 SDA 脚","J5’s SDA pin","J5@SDA","sda pad on J5"):
            with self.subTest(q=text):
                current = self.ask(AB,"--question",text)
                before = self.ask((A,"--base",B),"--question",text)
                self.assertEqual(current["topic"],"pin")
                self.assertEqual(current["evidence"][0]["key"],"J5.4")
                self.assertEqual(before["evidence"][0]["key"],"J5.3")
        fake = {"K1.1":{"net":"GND"},"K1.2":{"net":"gnd"},"K2.1":{"net":"GND"}}
        with self.assertRaises(native.BoardError):
            list(lookup.signals("K1's GND pin",fake))
        with self.assertRaises(native.BoardError):
            list(lookup.signals("K1@UNKNOWN",fake))
        self.assertEqual(list(lookup.signals("K2 的 GND 脚",fake)),[(0,"K2.1")])
        invoke(self,"ask",*AB,"--question","J5@unknown","--json",code=2)

    def test_exact_paired_signal_and_shared_connector(self):
        tests = [
            (AB,"J5 的 SDA 脚跟 J4 的 SCL 脚按设计通不通","W002"),
            (AB,"What was written down for the check between pin 4 of J4 and pin 4 of J5?","W002"),
            (AB,"Should J5 pin one have continuity to pin three on J5?","P022"),
            (UART,"CN1 的四脚搭三脚应该断开吗？","P016"),
        ]
        for board,text,key in tests:
            with self.subTest(q=text):
                opts = (*board,"--log",OLD) if board==AB else board
                ans=self.ask(opts,"--question",text)
                self.assertEqual([r["id"] for r in ans["detail"]],[key])

    def test_access_explanation_keeps_the_plan_unchanged(self):
        hidden = self.ask(UART,"--pin","CN1.1")
        first, = hidden["evidence"]
        self.assertEqual(first["access"],"hidden")
        self.assertFalse(first["wrongFace"])
        self.assertTrue(first["excluded"])
        self.assertIn("顶面焊盘",hidden["text"])
        self.assertIn("--skip",hidden["text"])
        self.assertNotIn("不在所选检查面",hidden["text"])
        self.assertEqual(hidden["plan"],json.loads(Path(UART[-1]).read_bytes())["plan"])
        board=analysis.report(native.load(B),analysis.freeze(native.load(A)))
        board["plan"]["summary"]["hidden"]=["J4.1"]
        board["pads"]["J4.1"]["face"]="bottom"
        for omit in ([],["J4.1"]):
            board["excluded"]=omit
            row, = lookup.points(board,None,["J4.1"])
            self.assertTrue(row["wrongFace"])
            self.assertEqual(row["excluded"],bool(omit))
            self.assertIn("不在所选检查面",lookup.access_text(row))
            self.assertEqual("--skip" in lookup.access_text(row),bool(omit))

    def test_joint_must_be_the_same_physical_contact_across_all_rows(self):
        probes = self.ask(AB,"--question","In P012 and W001, which probe can stay fixed?")
        self.assertEqual(probes["joint"],dict(fixed="J5.3",sequence=[
            dict(id="P012",other="J4.4",expected="closed"),
            dict(id="W001",other="J4.3",expected="open")]))
        self.assertIn("公共焊盘 J5.3", "\n".join(probes["guide"]))
        exact = self.ask(AB,"--step","P012","--step","W001")
        self.assertEqual(exact["joint"],probes["joint"])
        indirect = self.ask(AB,"--step","P001","--step","P003")
        self.assertEqual(indirect["joint"],dict(fixed=None,sequence=[]))
        self.assertIn("没有唯一的公共焊盘",indirect["text"])
        log = self.ask((*AB,"--log",OLD),"--question","P012 和 W001 回填得对吗？")
        self.assertNotIn("joint",log)

    def test_evidence_does_not_establish_cause_or_bench_conditions(self):
        cases = [
            "这些记录能证明压力够吗？", "试验时室内温度高吗？",
            "What was the contact force for this test?",
            "Which supervisor signed off on P003?", "Can the log show probe pressure?",
            "Which fixture clearance blocked the contact?",
            "How many milliseconds did that continuity tone last?",
            "Can this net run at the required baud rate?",
        ]
        for q in cases:
            with self.subTest(q=q):
                self.assertEqual(intent.classify(q).topic,"other")
                out = invoke(self,"ask",*AB,"--log",OLD,"--question",q,"--json",code=2)
                self.assertIsNone(json.loads(out)["evidence"])
        self.assertEqual(intent.classify("What did the shift operator put down for P012?").topic,"log")
