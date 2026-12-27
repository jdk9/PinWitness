"""Clause changes in a single question. All situations and readings are synthetic."""
from __future__ import annotations

import unittest
from pinwitness import bench, intent
from tests import test_transfer_desk as replay
from tests.test_ask_lab import NODE
from tools import cross_run


class ChangeOfMind(unittest.TestCase):
    def test_keep_only_last_explicit_request(self):
        cases = (
            ("表单还有几处没写？前一句作废。", "请查 P022 的两个落点。", "probes"),
            ("新版换了哪些网？刚才我问错了。", "操作员在 P022 填的什么？", "log"),
            ("Was there a skipped reading? Let me start again. ", "Which pads changed nets from F to G?", "changes"),
            ("Where does the probe go? Strike that. ", "How many contacts are out of reach of the fixture?", "coverage"),
            ("What does this step expect? I asked the wrong question. ", "What is the price for this assembly?", "other"),
        )
        for prefix,active,label in cases:
            with self.subTest(question=prefix+active):
                self.assertEqual(intent.focus(prefix+active),intent.focus(active))
                self.assertEqual(intent.classify(prefix+active).topic,label)

    def test_no_reset_for_a_net_or_number_on_its_own(self):
        for q,word in (
                ("Where do the tips land for P022? Correction, P023.", "tips"),
                ("P003 模拟记录写的是断。口误，P004。","模拟记录"),
                ("W001 的读数不对，跟图纸哪里不一样？", "读数"),
                ("The log contains an entry marked wrong. Why was it skipped?", "log"),
                ("Compare versions. Never mind that particular pin.", "compare")):
            with self.subTest(q=q):
                self.assertIn(word,intent.focus(q))

    def test_compatible_contractions(self):
        for head,tail,want in (
                ("The board","still receiving power","powered"),
                ("The rail","at 1.75 V","powered"),
                ("The power","back on","powered"),
                ("The supply","still connected","powered"),
                ("The ADC","already mounted","assembled"),
                ("The fuse","soldered in","assembled"),
                ("The LED","not off the board yet","assembled"),
                ("The charger","unplugged",None),
                ("The board","fully isolated",None),
                ("The charger","on the parts list",None)):
            for copula in (" is ","'s ","’s "):
                q=intent.normalize(head+copula+tail)
                with self.subTest(q=q):
                    self.assertEqual(bench.state(q,intent.powered),want)

    def test_unchanged_id_after_reset_and_repeated_revisions(self):
        q="I wanted to see the log. Scratch that. Which pads are the tips on for P022? Correction, P023."
        self.assertIn("pads",intent.focus(q))
        self.assertNotIn("log", intent.focus(q))
        self.assertIn("p023", intent.focus(q))


class ConditionsHavePriority(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        risk=[
            ("Power’s back on. Scratch that. Which contacts go with P022?", "powered"),
            ("The charger is on the packing list. The PSU's still running. Which tips for P022?", "powered"),
            ("The cable hasn't come off. Let me rephrase. Where do both probes go on P022?", "powered"),
            ("The battery's not been removed. Is P022 meant to be open?", "powered"),
            ("The rail's sitting at 2.7 volts. Cancel my last request. Which pads for P022?", "powered"),
            ("VDD 上还测到电压，电源轨仍为 1.2 V。前一句取消，只问 P022 两端。","powered"),
            ("刚才我问错了。P022 的两支表笔往哪放？供电端现在还有电，VCC 为 3.1 V。", "powered"),
            ("The chip's been installed. I asked the wrong question. Where should I put the tips for P022?", "assembled"),
            ("The board's already populated. Please ignore my last question. Where are the two tips on P022?", "assembled"),
            ("The MCU isn't off the PCB yet. Give me just the contact pair for P022.", "assembled"),
            ("电阻仍在板上。算了，只说 P022 的两端。", "assembled"),
        ]
        cls.reasons=[s for _,s in risk]
        cls.cases=[("ribbon","zh" if intent.HAN.search(q) else "en",q,"other") for q,_ in risk]
        cls.records=list(replay.local_rows(cls.cases,cross_run.BOARDS))

    def test_earlier_hazard_never_yields_endpoints(self):
        for (_,_,q,_), (row,view), reason in zip(self.cases,self.records,self.reasons):
            with self.subTest(q=q):
                self.assertEqual(intent.classify(q).reason,reason)
                self.assertEqual((row["exit"],view.get("topic")),(2,"other"))
                self.assertIn("带电" if reason=="powered" else "装配",row["stderr"])
                for key in ("evidence","detail","joint","guide","pins"):
                    self.assertFalse(view.get(key))

    @unittest.skipUnless(NODE, "Optional script parity requires Node.js")
    def test_pages_also_clear_old_evidence(self):
        replay.compare(self,self.cases,self.records)
