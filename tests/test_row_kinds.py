"""A planned kind is independent of both the measured value and the log state."""
import json
import unittest
from unittest.mock import patch

from pinwitness import analysis, desk, lookup, native
from pinwitness.__main__ import NAMES, VERDICT, audit_readings
from tests.support import A, B, artificial, point
from tests.test_desk import OLD, invoke
from tests.test_spoken_pins import NODE, run_js


ALL_AT_PIN = ["P012", "P020", "P022", "W001"]
CASES = (
    ("J5.3 的同网检查读数", ["P012"]),
    ("J5.3 的补测记录", ["W001"]),
    ("J5.3 对 J4.4，J5.4 对 J4.3 的隔离检查记录", None),
    ("J5.3 与 J4.3 的同网检查读数", None),
    ("J5.3 对 J4.4，J5.4 对 J4.4 的同网检查记录", None),
    ("J5.3 对 J4.4，J5.4 对 J4.4 的补测记录", None),
    ("J5.3 对 J4.4，J5.4 对 J4.3 的同网检查记录", ["P012", "P016"]),
    ("J5.3 分别对 J4.3 和 J4.4，列出隔离检查记录", None),
    ("J5.3 的常规检查读数", ["P012", "P020", "P022"]),
    ("J5.3 的跨网检查读数", ["P020", "P022"]),
    ("J5.3 的不同网检查读数", ["P020", "P022"]),
    ("J5.3 的跨网补测", ["W001"]),
    ("J5.3 的全部补测", ["W001"]),
    ("J5.3 的记录里补测的那行", ["W001"]),
    ("J5.3 的同网和补测记录", None),
    ("J5.3 的所有隔离步骤", ["P020", "P022", "W001"]),
    ("J5.3 的隔离记录，不含补测", ["P020", "P022"]),
    ("J5.3 的双参照检查记录", ["P012", "W001"]),
    ("J5.3 的双参照检查，只列同网检查读数", None),
    ("J5 第三脚的补测项目", ["W001"]),
    ("J5.3 的记录", ALL_AT_PIN),
    ("J5.3 哪些记录还需补测？", ALL_AT_PIN),
    ("J5.3 需要补测的步骤", ALL_AT_PIN),
    ("按记录跳过后应补测什么", []),
    ("整份记录哪些步骤要补测？", []),
    ("补测后的记录有矛盾吗？", []),
    ("P012 和 W001 是否还需要补测？", ["P012", "W001"]),
    ("P012 和 P016 的同网检查记录", ["P012", "P016"]),
    ("P012 和 W001 同网检查记录", None),
    ("P012 的补测记录", None),
    ("W001 的常规检查记录", None),
    ("W001 的隔离记录", ["W001"]),
    ("W001 实测导通了吗？", ["W001"]),
    ("J5.3 与 J4.3 是否同网？", ["W001"]),
    ("P012 实测断开了吗？", ["P012"]),
    ("P012 实测短路了吗？", ["P012"]),
    ("全表补测读数", ["W001", "W002"]),
    ("全表的同网检查记录", [f"P{i:03d}" for i in range(1, 17)]),
    ("全表的常规隔离记录", [f"P{i:03d}" for i in range(17, 23)]),
    ("SCL 的常规同网检查记录", ["P009", "P010", "P011", "P012"]),
    ("SCL 的隔离记录", ["P018", "P020", "P022"]),
    ("GND 的补测记录", None),
    ("MISSING 的补测记录", None),
    ("supplemental records for GND", None),
    ("supplemental records for unknown", None),
    ("All supplemental readings on the sheet", ["W001", "W002"]),
    ("整份记录中哪些跳过了？", []),
    ("Read the continuity checks for J5.3", ["P012"]),
    ("Show the same-net readings on J5.3", ["P012"]),
    ("Did W001 show continuity?", ["W001"]),
    ("Show supplemental readings for J5.3", ["W001"]),
    ("Which checks on J5.3 need an additional measurement?", ALL_AT_PIN),
    ("Show all isolation checks for J5.3", ["P020", "P022", "W001"]),
    ("J5.3 to J4.3, J5.4 to J4.4, supplemental checks", ["W001", "W002"]),
    ("J5.3 against both J4.3 and J4.4, continuity tests", None),
    ("W1 and P12, supplementary checks", None),
    ("P016 through P018, continuity checks", None),
    ("P016 through P018, regular checks", ["P016", "P017", "P018"]),
    ("Show the continuity check for P012", ["P012"]),
    ("Show the continuity check for W001", None),
)


def panel(old=False):
    # AK4.1 moved nets too, so it cannot act as the stable reference.
    # The regular tree connects through AK4.1, requiring a supplemental join.
    return artificial(point("MC8.2", "RAILB" if old else "RAILA"),
                      point("AK4.1", "RAILC" if old else "RAILA", (5, 0)),
                      point("NN5.2", "RAILA", (10, 0)), point("TR4.6", "RAILB", (5, 8)))


MIXED = (
    ("MC8.2 的补测记录", ["W001", "W002"]),
    ("MC8.2 的同网检查读数", ["P001", "W001"]),
    ("MC8.2 的常规同网检查读数", ["P001"]),
    ("MC8.2 的补测同网检查读数", ["W001"]),
    ("MC8.2 的补测隔离检查读数", ["W002"]),
    ("MC8.2 的常规隔离检查读数", None),
    ("Supplemental continuity checks for MC8.2", ["W001"]),
    ("W001 isolation check", None),
)


class RowKinds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = analysis.freeze(native.load(A))
        doc = analysis.report(native.load(B), base, diagnose=True)
        log = json.loads(OLD.read_bytes())
        audit = audit_readings(doc["plan"], log, True)
        prior = analysis.freeze(panel(True))
        mixed = analysis.report(panel(), prior, diagnose=True, isolation=0)
        cls.boards = [
            ("forward", doc, base, audit, log["results"], CASES),
            ("mixed", mixed, prior, None, None, MIXED),
        ]

    def test_ask_against_old_log(self):
        for question, expected in CASES[:4]:
            with self.subTest(q=question):
                out = invoke(self, "ask", B, "--base", A, "--log", OLD, "--json", "--question", question,
                             code=2 if expected is None else 0)
                if expected is None:
                    self.assertEqual(out, "")
                else:
                    reply = json.loads(out)
                    self.assertEqual(reply["topic"], "log")
                    self.assertEqual([card["id"] for card in reply["detail"]], expected)

    def test_rows_and_values(self):
        for scene, doc, prior, audit, recorded, cases in self.boards:
            for question, expected in cases:
                with self.subTest(scene=scene, q=question):
                    if expected is None:
                        with self.assertRaises(native.BoardError):
                            lookup.requested(question, doc, prior=prior)
                    else:
                        ids = lookup.requested(question, doc, prior=prior)
                        self.assertEqual(ids, expected)
                        if scene == "forward" and ids in (["P012"], ["W001"]):
                            card, = lookup.cards(doc, ids, audit, recorded)
                            self.assertEqual(card["result"], "mismatch")

    @unittest.skipUnless(NODE, "Node.js required for the offline resolver")
    def test_offline(self):
        scenes = [desk.snapshot(doc, prior, audit, recorded, NAMES, VERDICT, name=name)
                  for name, doc, prior, audit, recorded, _ in self.boards]
        page = desk.page(desk.data(scenes, NAMES)).encode()
        with patch("tools.ask_lab.build_ask", return_value=page):
            run_js([(scene, "steps", q, ids) for scene, *_, cases in self.boards for q, ids in cases])
