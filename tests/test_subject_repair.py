"""A repair changes only the named argument. No answers or board IDs enter its grammar."""
import unittest
from unittest.mock import patch

from pinwitness import analysis, desk, lookup, native, subject
from pinwitness.__main__ import NAMES, VERDICT
from tests.test_check_selection import panel
from tests.test_spoken_pins import NODE, run_js


# Exercise record selection, revision lookups, probe pairs and isolation on
# the same synthetic panel. None of its labels have a special parsing role.
CASES = (
    ("pins", "The list says DT5.9. The pad in question is MC8.2.", ["MC8.2"]),
    ("pins", "I noted XN2.9 and ZT9.1. The two pins we need are MC8.3 and DT5.7.", ["MC8.3", "DT5.7"]),
    ("pins", "抄的是 XN2.4。笔记上把 9 写成了 4。请查 XN2.9 的可达性。", ["XN2.9"]),
    ("pins", "先圈了 DT5.7。最后只核 MC8.3。", ["MC8.3"]),
    ("pins", "抄成 DT5，更正为 MC8。请列 MC8.2 和 MC8.3 的网名。", ["MC8.2", "MC8.3"]),
    ("pins", "I mixed up XN2.9 and DT5.7. Please compare MC8.3 and XN2.4 only.", ["MC8.3", "XN2.4"]),
    ("pins", "我把 MC8.2 看成了 DT5.7，原来的网名呢？", ["MC8.2"]),
    ("pins", "I mistook DT5.9 for XN2.9. What does it carry?", ["DT5.9"]),
    ("pins", "MC8.2，别把 DT5.7 算进去。它在顶面吗？", ["MC8.2"]),
    ("pins", "列出 DT5 的 7、9 脚，别按 XN2 的脚号推。", ["DT5.7", "DT5.9"]),
    ("pins", "Pin 9 on DT5 and XN2. Leave the pin 4 labels alone.", ["DT5.9", "XN2.9"]),
    ("pins", "DT5.9 and XN2.4. I don't need pin 3 on MC8.", ["DT5.9", "XN2.4"]),
    ("pins", "Compare MC8.2 and DT5.7 but omit XN2.4.", ["MC8.2", "DT5.7"]),
    ("pins", "MC8.2 and DT5.7. Leave pin two on MC8 out.", ["DT5.7"]),
    ("pins", "I need DT5.7. Count both sides and ignore XN2.4.", ["DT5.7"]),
    ("pins", "MC8.2 和 DT5.7。第二个脚号写错了，改成 XN2.9。", ["MC8.2", "XN2.9"]),
    ("pins", "MC8.2 to DT5.7. Strike the first endpoint and use XN2.9.", ["XN2.9", "DT5.7"]),
    ("steps", "P4 and W1. Use P1, P5 and P3 only.", ["P001", "P005", "P003"]),
    ("steps", "P2 and P5. My mistake, use P3 and W1.", ["P003", "W001"]),
    ("steps", "那张卡写 P2，我要补的是 P5 的操作图。", ["P005"]),
    ("steps", "P1、P4 和 W1，末行写串了，换成 P3。", ["P001", "P004", "P003"]),
    ("steps", "P1, P2, P4. Strike P002, I meant W1, and add P5.", ["P001", "W001", "P004", "P005"]),
    ("steps", "Sketch P1 with P4 and P3. Leave W1 out.", ["P001", "P004", "P003"]),
    ("steps", "Use W1, P3 and P4. Which tip is common? Skip P5 for this group.", ["W001", "P003", "P004"]),
    ("steps", "P1，别加 P5。然后 P3。", ["P001", "P003"]),
    ("steps", "P1, P2 and P4. Leave P2 out.", ["P001", "P004"]),
    ("steps", "只问 MC8.2，别混进 XN2.9 的记录。", ["P002", "P006", "W001"]),
    ("steps", "原单写着 P5。单看 MC8.2 和 DT5.9 这一对。", ["P002"]),
    ("steps", "DT5.7 to MC8.2. Replace DT5.7 with DT5.9.", ["P002"]),
    ("steps", "List P2, P4 and W1. Only show rows touching MC8.2.", ["P002", "W001"]),
    ("pair", "先写了 AUX 与 RAILB。最终只查 RAILB 跟 RAILA 这一对。", ["RAILA", "RAILB"]),
    ("pair", "I wrote AUX and RAILB. Replace AUX with RAILA.", ["RAILA", "RAILB"]),
    ("pair", "原单上 AUX 与 RAILA。我把 RAILB 误写成 AUX。", ["RAILA", "RAILB"]),
    ("pair", "RAILA and RAILB. Strike the second net and use AUX.", ["AUX", "RAILA"]),
    ("pair", "AUX and RAILB. I meant RAILA and RAILB.", ["RAILA", "RAILB"]),
    ("pair", "刚才写了 AUX 与 RAILB，更正成 RAILA 和 AUX。", ["AUX", "RAILA"]),
    ("pins", "I mixed up XN2.4 and DT5.9. Check DT5.9.", ["DT5.9"]),
    ("steps", "P2 and P3. Replace P5 with W1.", None),
    ("steps", "P4 and W1. Replace W1 with P4.", None),
    ("steps", "W1 and P4. Strike the first row and use P4.", None),
    ("pins", "MC8.2 and DT5.7. Leave pin 2 out.", None),
    ("steps", "P2 and P3. Strike the third step and use W1.", None),
    ("steps", "P2 to P4. Strike the second step and use W1.", None),
    ("steps", "P1 or P2. Strike the first step and use P3.", None),
    ("steps", "P2, P002. Strike P2, I meant W1.", None),
    ("steps", "P3 and W1. Use P2 or P4 only.", None),
    ("steps", "P3 and W1. Use P2 and P990 only.", None),
    ("steps", "P3 和 P2，末行写错了，改成 P888。", None),
    ("pins", "I mixed up MC8.2 and DT5.7.", None),
    ("pins", "我把 DT5.7 和 XN2.9 搞混了。", None),
    ("pins", "Could I have misread MC8.2 as DT5.7?", None),
    ("pins", "MC8.2 和 DT5.9。请只核 XN2.4 和 XN2.18。", None),
    ("pins", "MC8.2. Leave MC8.2 out.", None),
    ("pins", "MC8.2 and DT5.9. Replace MC8.2 with P1.", None),
)

PRESERVE = (
    "List missed checks among P2 and P4. Show failed rows only.",
    "P2, P3 and W1. List P2 only if it failed, then show the others.",
    "Keep pin 9 on DT5 and XN2. Leave one probe on DT5.9.",
    "P4 的记录不对吗?P2 的也查一下。",
    "P2, W1. Did they skip P2?",
    "P1 and P3: did the operator ignore P3?",
    "MC8.2 and XN2.4. Do not ignore XN2.4.",
    "P2, P4 and W1. Only show rows touching MC8.2.",
    "P3 和 P4,只取涉及 DT5.7 的行。",
    "DT5 and XN2. Restrict the comparison to pins 7 and 9 on both headers.",
    "P2 的记录和 P4 一样吗?只看 P2 吗?",
    "P3 through P6, skip P4",
    "把 MC8.2 和 DT5.7 调换了,它们各接哪个网?",
    "把 MC8.2 换成 DT5.7 是否影响图纸?",
    "All readings for MC8.2 except W1",
    "MC8.2 的记录里,不要排除 P1",
    "MC8.2 and XN2.4. Include failures, but omit skipped readings.",
)


class SubjectRepair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prior = analysis.freeze(panel(True))
        cls.doc = analysis.report(panel(), cls.prior, diagnose=True, isolation=-1)

    def resolve(self, kind, question):
        if kind == "steps":
            return lookup.requested(question, self.doc, prior=self.prior)
        if kind == "pair":
            return lookup.named_pair(question, lookup.workload(self.doc))["nets"]
        return lookup.mentioned(question, self.doc["pads"], networks=True,
                                prior=self.prior, current=self.doc["name"])

    def test_lookup(self):
        for kind, q, expected in CASES:
            with self.subTest(question=q):
                if expected is None:
                    with self.assertRaises(native.BoardError):
                        self.resolve(kind, q)
                else:
                    self.assertEqual(self.resolve(kind, q), expected)

    def test_preserve_positive_scope_and_predicate(self):
        for q in PRESERVE:
            with self.subTest(question=q):
                self.assertEqual(subject.select(q), q)
        self.assertEqual(subject.select("List failed readings for P1 and P3. Use W1 only."),
                         "List failed readings for W1")
        self.assertEqual(subject.select("找出 P2、P4 的空白记录，最后只查 W1。"), "找出 W1 的空白记录")
        replacement = "Only list blank checks in W1."
        self.assertEqual(subject.select("List failed checks in P1 and P2. " + replacement), replacement)

    @unittest.skipUnless(NODE, "Node.js required for the offline resolver")
    def test_offline_resolver(self):
        sample = desk.snapshot(self.doc, self.prior, None, None, NAMES, VERDICT, name="forward")
        page = desk.page(desk.data([sample], NAMES)).encode()
        with patch("tools.ask_lab.build_ask", return_value=page):
            run_js([("forward", *case) for case in CASES])
