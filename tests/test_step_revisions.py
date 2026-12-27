"""Corrections operate on explicit plan rows before any interpretation of readings."""
import json
import unittest
from unittest.mock import patch

from pinwitness import analysis, desk, lookup, native
from pinwitness.__main__ import NAMES, VERDICT
from tests.support import artificial, point
from tests.test_desk import invoke
from tests.test_spoken_pins import NODE, run_js


def jig(swapped):
    # Three spokes share one physical pad in one revision only. Reversing
    # the exchange and changing the isolation budget also changes W's size.
    return artificial(
        point("TA9.8", "SNOW" if swapped else "SAND", (0, 0)),
        point("VN2.4", "SAND", (7, 0)), point("RC3.6", "SAND", (-7, 0)),
        point("NP4.2", "SAND", (0, 7)), point("PL7.7", "SNOW", (0, -4)),
        point("UJ6.1", "SNOW", (2, -4)),
        point("UH5.8", "SAND" if swapped else "SNOW", (8, -4)),
        point("FX2.3", "SILT", (6, -4)), point("YX4.9", "SILT", (8, -2)))


FORWARD = (
    ("P4、P2、P3。保留第二步，第一步更正为 P1。", "P001 P002 P003"),
    ("P4 then P2 then P3. Keep the first, put W2 in slot 2.", "P004 W002 P003"),
    ("P6 and P3. Instead of the first check, use W1.", "W001 P003"),
    ("第１张卡用Ｐ２，第２张卡原用Ｐ４，改为Ｗ１。", "P002 W001"),
    ("P2、P3。把P2换成W1，再将第二项改成P6。", "W001 P006"),
    ("P3和P6，P6抄错了，应该填W1。", "P003 W001"),
    ("P6 followed by W2. Make that P3 for the first card.", "P003 W002"),
    ("Check P3 followed by W1. Keep the first as is and replace the second with P6.", "P003 P006"),
    ("P4, P5 and P6. Correction, W1 should replace P5.", "P004 W001 P006"),
    ("P2 and P6. I copied P2 wrong. Use W2.", "W002 P006"),
    ("P3 and P4, correction, W2.", "P003 W002"),
    ("P2、P3，不对，P5。", "P002 P005"),
    ("P2、P4，P4 抄错了" + " " * 350 + "应该改为 W2。", "P002 W002"),
    ("P5 和 P6 的表笔放哪儿？改成 P2、P3 再查。", "P002 P003"),
    ("P3、P4，P3保留，第二个改成W2。", "P003 W002"),
    ("P2 and P4. Use W2 in place of P2. Add P3.", "W002 P004 P003"),
    ("P1 到 P5 还空着吗？范围变了，按 P4 起至 P6 为止。", "P004 P005 P006"),
    ("P6 through P1? The sequence changed. Check P3 up to and including P5.", "P003 P004 P005"),
    ("P1的表笔怎么放？等下，我拿错了，换成 W1 和 W2。", "W001 W002"),
    ("Did W2 pass? Hold on, that was the previous request. Read P1 and P4.", "P001 P004"),
    ("Show P2? Sorry, I meant the check on P5.", "P005"),
    ("P4 的焊盘呢？P4 作废。P5 要碰哪里？", "P005"),
    ("P4、P1。顺序调整了，改为只查P2、W2、P3。", "P002 W002 P003"),
    ("先看 W 组最后一条。说错了，请列出 P 组的第二行。", "P002"),
    ("I was looking at the W rows. Scratch that. Read the last two P entries.", "P005 P006"),
    ("Last two regular tests and the second add-on check", "P005 P006 W002"),
    ("倒数第二条补测记录", "W001"),
    ("W组第一条和P组最后两项", "W001 P005 P006"),
    ("Show the first P row and the last W entry.", "P001 W002"),
    ("All add-on rows except W2", "W001"),
    ("只看 W 组的隔离检查", "W001 W002"),
    ("All rows excluding P steps", "W001 W002"),
    ("不查 P 组，只读其余的行。", "W001 W002"),
    ("P3、P1和P2 连做，不加W行。哪一只可以一直按住？", "P003 P001 P002"),
    ("按 W2、W1 的次序核对，别再加入 P 组。", "W002 W001"),
    ("只看这三步 P1、P2、P3，W 组先不纳入。", "P001 P002 P003"),
    ("先不加 P 行，列出其余各项。", "W001 W002"),
    ("Show the plan without adding any P rows.", "W001 W002"),
    ("Which tip stays fixed for P3, P2 and P1? Don't add W steps.", "P003 P002 P001"),
    ("Read the entries for P1 and P2, W rows excluded.", "P001 P002"),
    ("Read P1, P2 and W.", None),
    ("列 P1、P2、W 的记录。", None),
    ("List P1 and W2. Do not include W checks.", None),
    ("查 W2 和 W1，W 组不加。", None),
    ("P1 和 P3 的落点，不加 W 组。只查隔离检查。", None),
    ("P and W rows", "P001 P002 P003 P004 P005 P006 W001 W002"),
    ("列出有读数的记录，没填的、跳过的都排除。", ""),
    ("From P2 to W1, which pad can I leave one lead on?", "P002 W001"),
    ("从 P2 到 P5 有能夹着不动的点吗？", "P002 P003 P004 P005"),
    ("P1、P3、P2，哪只表笔能从这三步的第一步始终按到最后一步？", "P001 P003 P002"),
    ("For P2, P1 and P3, can one lead stay fixed from the first step to the last one?", "P002 P001 P003"),
    ("P1 的读数记错了吗？P4 的也念一下。", "P001 P004"),
    ("Did P5 get the wrong reading? Now tell me about P2 as well.", "P005 P002"),
    ("P2? Now only P3?", "P002 P003"),
    ("P2 and P4. Keep the first, replace the first with W2.", None),
    ("P2 and P4. Keep P6, replace P2 with W2.", None),
    ("P3 and P5. Swap P4 for W1.", None),
    ("P2 and P2. Use W1 for the first check.", None),
    ("P2 or P4. Make that W2 for the second item.", None),
    ("P2 and P3. Do I replace P2 with W2?", None),
    ("P2 and P3. Replace P2 with W2 or P6.", None),
    ("P1 and P2. Change the first to W1-W2.", None),
    ("P1、P2，第二步改为W1到W2。", None),
    ("P1 and P2. I meant P4.", None),
    ("P1, correction, 7", None),
    ("P1 这次不查了。", None),
    ("P2 and P3. Use W1 in slot 9.", None),
    ("P2 and P3. Put W1 in slot 0.", None),
    ("P2、P3，改为W1。", None),
    ("P2 到 P5，第二步改成 W1。", None),
    ("P3、P1。把P3换成P1。", None),
    ("P1、P3，第一张换成W9。", None),
    ("第1张用 P3, 第3张用 W2", None),
    ("P2、P1，从这三步的第一步按到最后，哪里不用挪？", None),
    ("P1 through W1 with a fixed probe", None),
    ("From P2 to W1 inclusive, keep one lead fixed", None),
    ("P1 起到 P4 为止，排除 P2", None),
    ("P1 起到", None),
    ("P6 up to 8", None),
    ("P1 up to and including", None),
    ("第二步是哪对点？", None),
    ("Which pads are in the second step?", None),
    ("Show P1 and the next step", None),
    ("The eighth P row", None),
    ("The last 4 add-on checks", None),
    ("P组倒数第0条", None),
    ("The first two W rows and W2", None),
    ("All W rows except W1 and W2", None),
    ("All W rows except W rows", None),
    ("W1 regular W row", None),
    ("排除 P 组的记录，但单列 P1。", None),
    ("只查实测记录，排除。", None),
    ("有读数的记录，没填的都排除 404", None),
)
REVERSED = (
    ("最后两项常规检查和第一项补测", "P008 P009 W001"),
    ("Third P test and the last two P checks", "P003 P008 P009"),
    ("P9 起到 P7，连着 W1", "P009 P008 P007 W001"),
    ("P1 和 P3。第一步改为P7，第二步保持不变。", "P007 P003"),
    ("P5, P6. W1 replaces P5.", "W001 P006"),
    ("P1、P8 和 P9 排在一起，W 行不加入。", "P001 P008 P009"),
    ("Check P1, P8 and P9 without including W rows.", "P001 P008 P009"),
    ("Read the last two W rows", None),
    ("W组倒数第二步", None),
    ("P1, P2 and W1. Use W2 for the second item.", None),
)


class StepRevisions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rigs = []
        for name, swap, budget, cases in (("forward", False, 0, FORWARD), ("reverse", True, -1, REVERSED)):
            prior = analysis.freeze(jig(not swap))
            doc = analysis.report(jig(swap), prior, diagnose=True, isolation=budget)
            cls.rigs.append((name, doc, prior, cases))

    def test_planned_ids(self):
        for name, doc, prior, cases in self.rigs:
            for q, expected in cases:
                with self.subTest(scene=name, question=q):
                    if expected is None:
                        with self.assertRaises(native.BoardError):
                            lookup.requested(q, doc, prior=prior)
                    else:
                        self.assertEqual(lookup.requested(q, doc, prior=prior), expected.split())

    def test_cli_validates_the_actual_contact_and_original_safety_context(self):
        for swapped, expected in ((False, "TA9.8"), (True, None)):
            with patch("pinwitness.__main__.load", side_effect=[jig(swapped), jig(not swapped)]):
                out = invoke(self, "ask", "current", "--base", "base", "--isolation", "0", "--json",
                             "--question", "裸板 P3、P2、P4 的表笔落点，第三步换成 P1。哪些焊盘能固定？")
                reply = json.loads(out)
                self.assertEqual([r["id"] for r in reply["detail"]], ["P003", "P002", "P001"])
                self.assertEqual(reply["joint"]["fixed"], expected)
        with patch("pinwitness.__main__.load", side_effect=[jig(False), jig(True)]):
            out = invoke(self, "ask", "current", "--base", "base", "--json", "--question",
                         "USB cable still attached. P1? Scratch that. Where should the probes go for P2?", code=2)
            self.assertEqual(json.loads(out)["topic"], "other")
            self.assertNotIn("detail", json.loads(out))

    @unittest.skipUnless(NODE, "Node.js is used for the offline script")
    def test_offline(self):
        scenes = [desk.snapshot(doc, prior, None, None, NAMES, VERDICT, name=name)
                  for name, doc, prior, _ in self.rigs]
        page = desk.page(desk.data(scenes, NAMES)).encode()
        with patch("tools.ask_lab.build_ask", return_value=page):
            run_js([(name, "steps", q, None if expected is None else expected.split())
                    for name, _, _, cases in self.rigs for q, expected in cases])
