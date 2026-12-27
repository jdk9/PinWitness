"""Resolve rows on an independent board, without using the topic model."""
import copy
import unittest
from unittest.mock import patch

from pinwitness import analysis, desk, lookup, native
from pinwitness.__main__ import NAMES, VERDICT
from tests.support import artificial, point
from tests.test_spoken_pins import NODE, run_js


def panel(old=False):
    # The nearest stable references are on two different headers. The
    # shortest inter-rail test uses neither the moving pad nor the old anchor.
    return artificial(point("MC8.2", "RAILB" if old else "RAILA", (0, 0)),
                      point("MC8.3", "AUX", (3, 0)), point("DT5.9", "RAILA", (-6, 0)),
                      point("XN2.4", "RAILB", (3, 5)), point("DT5.7", "RAILB", (-7, 0)),
                      point("ZT9.1", "RAILA", (-12, 0)), point("XN2.9", "AUX", (8, 0)))


CASES = (
    ("Read rows P2 through P4, then W1", ["P002", "P003", "P004", "W001"]),
    ("请按 P005 至 P002 倒序核对", ["P005", "P004", "P003", "P002"]),
    ("Ｐ #２–Ｐ４、Ｐ３", ["P002", "P003", "P004"]),
    ("P004 to P006", ["P004", "P005", "P006"]),
    ("P001，P004 和 W001", ["P001", "P004", "W001"]),
    ("Switch from P1 to P4", ["P001", "P004"]),
    ("P001 through P008", None),
    ("P2 through W1", None),
    ("P2 through", None),
    ("P2 through 4", None),
    ("P2 至", None),
    ("P2 through P6, except P5", None),
    ("P2 至 P5，不查 P4", None),
    ("P2 至 P5，略过 P4", None),
    ("P000-P002", None),
    ("P2 至 P999999999999999999999", None),
    ("Was P2 or W1 incorrect?", ["P002", "W001"]),
    ("Did P3 or P4 read closed?", ["P003", "P004"]),
    ("P2 或者 W1 有哪笔填错了？", ["P002", "W001"]),
    ("Give both logged readings, P2 or W1.", ["P002", "W001"]),
    ("Pick P2 or W1 to check for missing readings", None),
    ("P2 还是 W1？", None),
    ("DT5 这段，P2 与 P4 的填报", ["P002", "P004"]),
    ("DT5 的 P005 我看不清了", ["P005"]),
    ("DT5 P001 这项做完了吗", None),
    ("At DT5, review P005.", ["P005"]),
    ("At MC8, review P002 and W001 for a shared contact", ["P002", "W001"]),
    ("At DT5, review P002 and P004 for a shared contact", None),
    ("At DT5, review P002 and W001", None),
    ("P002: XN2.4, W001: DT5.9", None),
    ("P002: DT5.9, W001: XN2.4", ["P002", "W001"]),
    ("MC8.2 分别对 XN2.4 和 DT5.9", ["W001", "P002"]),
    ("MC8.2 against both MC8.3 and DT5.9", ["P006", "P002"]),
    ("MC8.3 and DT5.9, each against MC8.2", ["P006", "P002"]),
    ("MC8.2, one to DT5.9 and another to MC8.3", ["P002", "P006"]),
    ("MC8.2 对 MC8.3、对 XN2.4", ["P006", "W001"]),
    ("MC8.2 against both MC8.3 and DT5.7", None),
    ("MC8.2 to DT5.9 to ZT9.1", None),
    ("MC8.2、MC8.3、XN2.4 逐个读", None),
    ("MC8.2 新旧两个网分别找哪只脚作对照？", ["P002", "W001"]),
    ("Show the reference pad for the old net of MC8.2", ["W001"]),
    ("MC8.2: reference pads for the present net and the old net", ["P002", "W001"]),
    ("MC8.2 的双参照，分别对 DT5.9 和 XN2.4", ["P002", "W001"]),
    ("MC8.2 的双参照，新参照 DT5.9，旧参照 XN2.4", ["P002", "W001"]),
    ("MC8.2 的双参照，新参照 XN2.4，旧参照 DT5.9", None),
    ("MC8.2 old reference DT5.9, new reference XN2.4", None),
    ("MC8.2 reference for the old net", ["W001"]),
    ("MC8.2 的双参照，分别对 DT5.9 和 MC8.3", None),
    ("MC8.2 的双参照只列 DT5.9", None),
    ("MC8.2 and DT5.9 (old reference)", None),
    ("MC8.2 and XN2.4 (current reference)", None),
    ("MC8.2 的双参照对应 P006 和 W001 吗？", None),
    ("MC8.2 和 ZZ9 上的两个参照", None),
    ("MC8.2 的常规隔离检查", ["P006"]),
    ("MC8.2 的补测隔离检查", ["W001"]),
    ("MC8.2 与 XN2.4 的隔离检查", ["W001"]),
    ("W001 regular isolation check", None),
    ("P006 extra isolation test", None),
    ("MC8.2 短路检查，RAILA 和 RAILB", None),
    ("MC8.2 短路检查，RAILA 和 AUX", ["P006"]),
    ("Which short-circuit test uses MC8.2?", ["P006"]),
    ("RAILA 与 RAILB 的跨网短路检查", ["P005"]),
    ("Isolation check for RAILB and RAILA", ["P005"]),
    ("All isolation checks on RAILA and RAILB", ["P005", "W001"]),
    ("RAILA 和 RAILA 的隔离检查", None),
    ("RAILA 和 MISSING 的隔离检查", None),
    ("P006: RAILA 和 RAILB 的隔离检查", None),
    ("MC8.2 与 DT5.9 的隔离检查", None),
)


class CheckSelection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prior = analysis.freeze(panel(True))
        cls.doc = analysis.report(panel(), cls.prior, diagnose=True, isolation=-1)

    def test_only_requested_operations(self):
        for q, expected in CASES:
            with self.subTest(q=q):
                if expected is None:
                    with self.assertRaises(native.BoardError):
                        lookup.requested(q, self.doc, prior=self.prior)
                else:
                    self.assertEqual(lookup.requested(q, self.doc, prior=self.prior), expected)

    def test_reversing_revision_uses_the_new_plan(self):
        prior = analysis.freeze(panel())
        doc = analysis.report(panel(True), prior, diagnose=True, isolation=-1)
        for role, anchor in (("current", "XN2.4"), ("previous", "DT5.9")):
            with self.subTest(role=role):
                ids = lookup.requested("MC8.2 " + role + " reference", doc, prior=prior)
                card, = lookup.cards(doc, ids, None, None)
                self.assertEqual({p["key"] for p in card["pins"]}, {"MC8.2", anchor})

    def test_ranges_and_anchors_are_all_or_nothing(self):
        doc = copy.deepcopy(self.doc)
        doc["plan"]["steps"].pop(2)
        with self.assertRaises(native.BoardError):
            lookup.requested("P1 至 P5", doc, prior=self.prior)
        doc["plan"]["diagnosis"]["MC8.2"]["previous"] = "P006"
        with self.assertRaises(native.BoardError):
            lookup.requested("MC8.2 双参照", doc, prior=self.prior)
        restricted = analysis.report(panel(), self.prior, diagnose=True, isolation=0)
        with self.assertRaises(native.BoardError):
            lookup.requested("RAILA 与 RAILB 的常规隔离检查", restricted, prior=self.prior)

    def test_step_and_net_collision(self):
        board = artificial(point("TR6.2", "P099"), point("FU4.4", "P099", (4, 0)))
        doc = analysis.report(board)
        self.assertEqual(lookup.requested("TR6@P099", doc), ["P001"])
        with self.assertRaises(native.BoardError):
            lookup.requested("TR6 P099", doc)

    @unittest.skipUnless(NODE, "Node.js required for the offline resolver")
    def test_same_checks_in_offline_snapshot(self):
        sample = desk.snapshot(self.doc, self.prior, None, None, NAMES, VERDICT, name="forward")
        page = desk.page(desk.data([sample], NAMES)).encode()
        with patch("tools.ask_lab.build_ask", return_value=page):
            run_js([("forward", "steps", q, expected) for q, expected in CASES])
