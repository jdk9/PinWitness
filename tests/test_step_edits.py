"""An edit changes one row of the request, never the plan, filters or log."""
import unittest
from unittest.mock import patch

from pinwitness import analysis, desk, lookup, native
from pinwitness.__main__ import NAMES, VERDICT
from tests.support import artificial, point
from tests.test_spoken_pins import NODE, run_js


def fixture(swapped):
    return artificial(
        point("YD2.6", "IRON" if swapped else "COPPER", (0, 0)),
        point("NJ9.2", "COPPER", (-6, 0)), point("LP5.4", "COPPER", (6, 0)),
        point("HZ4.8", "COPPER", (0, 7)), point("BN3.9", "IRON", (0, -5)),
        point("AM6.2", "IRON", (3, -5)), point("DX7.7", "IRON", (5, -5)),
        point("ES7.2", "COPPER" if swapped else "IRON", (9, -5)),
        point("WA8.4", "FERNS", (9, 0)), point("WA8.7", "FERNS", (11, 0)))


JOINT = ("P3, P1 and P8. That last identifier should read P10. "
         "Keeping the first two checks, can one tip stay fixed for all three?")
CASES = (
    (JOINT, "P003 P001 P010"),
    (JOINT.replace("all three", "all four"), None),
    (JOINT.replace("first two", "last two"), None),
    (JOINT.replace("first two", "first nine"), None),
    ("P1、P6、P2。第2个序号报晚了一条，改为 W1，首尾不动。", "P001 W001 P002"),
    ("Ｐ７、Ｐ８、Ｐ４。最后那个编号抄错了，换成 P6，头两项照旧。", "P007 P008 P006"),
    ("P7、P8、P4。最后那个编号抄错了，换成 P6，后两项照旧。", None),
    ("查 P7、P8、P4。我把第二项的前缀记错了，P7 和 P4 保留，P8 改为 W1。", "P007 W001 P004"),
    ("查 P7、P8、P4。我把第三项的前缀记错了，P7 和 P4 保留，P8 改为 W1。", None),
    ("P7、P8、P4。我把最后一项的编号读错了，P4 换成 P6，前两项保留。", "P007 P008 P006"),
    ("P7、P8、P4。我把最后一项的编号读错了，P4 换成 P6，前三项保留。", None),
    ("P9、P4、P8。仅看隔离检查。保留 P9 和 P8，中间那项换成 W1。", "P009 W001 P008"),
    ("P9、P4、P8。仅看隔离检查。保留 P9 和 P8，中间那项换成 P3。", None),
    ("P7、P5、P4。保留 P7，P5 换成 P3，P4 换成 P9。", "P007 P003 P009"),
    ("P7、P5、P4。保留 P7，P5 换成 P3，P5 换成 P9。", None),
    ("P3 and W1. Correction to the second ID only: use P7 in place of W001.", "P003 P007"),
    ("P3 and W1. Correction to the first ID only: use P7 in place of W001.", None),
    ("P3 and W1. Correction to the third ID only, use P7 in place of W1.", None),
    ("P3 and P7. W1 in place of P7, keeping P003.", "P003 W001"),
    ("P3 and P7. W1 in place of P7, keeping P007.", None),
    ("P3 and P7. P7 stays unchanged. W1 in place of P3.", "W001 P007"),
    ("P3 and P7. Keep both unchanged. W1 in place of P7.", None),
    ("P3 and P7. The last entry should read P4 in place of P007.", "P003 P004"),
    ("P3 and P7. The last entry should read P4 in place of P003.", None),
    ("P3 and P7. The last entry should read 4.", None),
    ("P3 and P7. W1 in place of P7. Only regular rows.", None),
    ("P3 and P7. Should I use W1 in place of P7?", None),
    ("P3 and P7. Do not use W1 in place of P7.", None),
    ("P3, P7 and P6. Keep the first and last, but replace the middle with P4.", "P003 P004 P006"),
    ("P3, P7 and P6. Keep the first and last, but replace the first with P4.", None),
    ("P3, P7 and P6. Keep P3 and P6. P4 in place of P7.", "P003 P004 P006"),
    ("P3, P7 and P6. Keep P3 and P6. P4 in place of P6.", None),
    ("P3, P7 and P6. Keep P3 and P9. P4 in place of P7.", None),
    ("P3, P7, P6 and P8. The middle reference should read P5.", None),
    ("P3, P7 and P6. The middle reference could be P5.", None),
    ("P3, P7 and P6. The middle reference should read P5 or P2.", None),
    ("P3, P7 and P6. The middle reference should read P5 through P8.", None),
    ("P3, P7 and P6. The middle reference should read P003.", None),
    ("P3, P7 and P6. P4 in place of P7. The other two stay unchanged.", "P003 P004 P006"),
    ("P3, P7 and P6. P4 in place of P7. The other three stay unchanged.", None),
    ("P3, P7 and p #003. The middle reference should read P4.", None),
    ("P3, 7. Replace P3 with W1.", None),  # must not inherit W for the untouched shorthand
    ("P3, 7. Replace the last with P4.", None),
    ("P3 through P7. The last reference should read P4.", None),
    ("P3 or P7. The last reference should read P4.", None),
    ("P3 and P7. The last reference should read W8.", None),
    ("P3 and P7. The last reference should read P4. Exclude P7.", None),
    ("P3 and P7. The last reference should read P4. Exclude P3.", "P004"),
)


class StepEdits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rigs = {}
        for name, flipped in (("forward", False), ("reverse", True)):
            prior = analysis.freeze(fixture(not flipped))
            doc = analysis.report(fixture(flipped), prior, diagnose=True, isolation=-1)
            cls.rigs[name] = doc, prior

    def test_edited_scope(self):
        doc, prior = self.rigs["forward"]
        for q, expected in CASES:
            with self.subTest(q=q):
                if expected is None:
                    with self.assertRaises(native.BoardError):
                        lookup.requested(q, doc, prior=prior)
                else:
                    self.assertEqual(lookup.requested(q, doc, prior=prior), expected.split())

    def test_contact_and_readings_follow_the_edited_order_on_each_revision(self):
        for name, (doc, prior) in self.rigs.items():
            ids = lookup.requested(JOINT, doc, prior=prior)
            cards = lookup.cards(doc, ids, None, {"P003": "closed", "P008": "skip", "P010": "closed"})
            self.assertEqual([c["result"] for c in cards], ["match", "pending", "mismatch"])
            joint = lookup.shared_contact(cards)
            self.assertEqual(joint["fixed"], "YD2.6" if name == "forward" else None)
            self.assertEqual([(r["other"], r["expected"]) for r in joint["sequence"]],
                             [("NJ9.2", "closed"), ("HZ4.8", "closed"), ("BN3.9", "open")]
                             if name == "forward" else [])

    @unittest.skipUnless(NODE, "Node.js is used for the offline script")
    def test_offline_scopes(self):
        scenes = [desk.snapshot(doc, prior, None, None, NAMES, VERDICT, name=name)
                  for name, (doc, prior) in self.rigs.items()]
        page = desk.page(desk.data(scenes, NAMES)).encode()
        with patch("tools.ask_lab.build_ask", return_value=page):
            run_js([(name, "steps", q, None if expected is None else expected.split())
                    for name in self.rigs for q, expected in CASES])
