"""Step lists and exclusions must resolve completely before applying log filters."""
import unittest

from pinwitness import analysis, lookup, native
from tests import test_transfer_desk as desk
from tests.support import ROOT
from tests.test_spoken_pins import NODE, run_js
from tools import practical


CASES = (
    ("P001、002、003、004 测对了吗？", ["P001", "P002", "P003", "P004"]),
    ("Show readings for P001, 002, 004", ["P001", "P002", "P004"]),
    ("Ｐ ＃４、００１ 和 ００３ 的读数", ["P004", "P001", "P003"]),
    ("Read W2 and 1", ["W002", "W001"]),
    ("P1, 3 and 2", ["P001", "P003", "P002"]),
    ("P001, 002 and P004", ["P001", "P002", "P004"]),
    ("P #2 and P #3", ["P002", "P003"]),
    ("P001、P002、P003，一共几条异常？", ["P001", "P002", "P003"]),
    ("P001、P002 的读数，别看 P001", ["P002"]),
    ("List readings for P001 and W001, not W001", ["P001"]),
    ("P001, ignore P002, P003", ["P001", "P003"]),
    ("忽略 P002 的下一条，只核对 P003", ["P003"]),
    ("P002 至 P005", ["P002", "P003", "P004", "P005"]),
    ("P001 和第 4 步测对了吗？", None),
    ("P001 and the fourth step", None),
    ("P002 的下一步测对了吗？", None),
    ("P002 前一条的读数", None),
    ("Show the reading for the row before P002", None),
    ("P002 and the next one", None),
    ("P002 后移两步的读数", None),
    ("P001 or 002", None),
    ("P001 002 003 的读数", None),
    ("P001、002、003，不查002", None),
    ("P001, 002, W001", None),
    ("P001、W001 和 002", None),
    ("002, P001", None),
    ("P001 及 999", None),
    ("W001, 003", None),
    ("P001、002 脚的读数", None),
    ("P001 and pin 99", None),
    ("P001、002、J5.99 的读数", None),
    ("P001~P004 中去掉 P002 的读数", None),
    ("P001 through P004, except P003", None),
    ("J5.3 的所有实测记录，排除 W001", ["P012", "P020", "P022"]),
    ("All readings for J5.3 except W001", ["P012", "P020", "P022"]),
    ("J5.3 的记录，除去 P012 和 W001", ["P020", "P022"]),
    ("All readings for J5.3 except P012 and W001", ["P020", "P022"]),
    ("J5.3 的实测记录，不包括 W999", None),
    ("All readings for J5.3 except P001", None),
    ("List mismatches except P001, 002", None),
    ("List mismatches except P001 and W", None),
    ("List mismatches except J5.3", None),
    ("List mismatches except P001 through P004", None),
    ("J5.3 的记录，不要排除 W001", None),
    ("所有记录，排除 002", None),
    ("P001 和 P002 的记录，排除 P001 和 P002", None),
)


class StepReferences(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = ROOT / "examples"
        cls.prior = analysis.freeze(native.load(root / "LineCheck-A"))
        cls.doc = analysis.report(native.load(root / "LineCheck-B"), cls.prior, diagnose=True)

    def test_whole_request(self):
        for q, expected in CASES:
            with self.subTest(q=q):
                if expected is None:
                    with self.assertRaises(native.BoardError):
                        lookup.requested(q, self.doc, prior=self.prior)
                else:
                    self.assertEqual(lookup.requested(q, self.doc, prior=self.prior), expected)

    @unittest.skipUnless(NODE, "The offline resolver uses Node.js")
    def test_offline_resolver(self):
        run_js([("forward", "steps", q, expected) for q, expected in CASES])

    def test_log_selection(self):
        wanted = [
            ("forward", "除了 P012 还有哪些异常记录？", ["W001"]),
            ("forward", "P012 之外还有哪些异常记录？", ["W001"]),
            ("forward", "List mismatches other than P012", ["W001"]),
            ("forward", "List mismatches except P012", ["W001"]),
            ("forward", "List mismatches except W001", ["P012"]),
            *(("forward", q, ids) for q, ids in CASES if "J5.3" in q and ids),
            *(("relay", q, ids) for q, ids in CASES[:2]),
        ]
        boards = dict(practical.BOARDS, forward=("examples/LineCheck-B", "--base", "examples/LineCheck-A",
                                                "--log", "examples/simulated-old.json"))
        cases = [(scene, "en" if q.isascii() else "zh", q, "log") for scene, q, _ in wanted]
        records = list(desk.local_rows(cases, boards))
        for (_, q, ids), (meta, reply) in zip(wanted, records):
            with self.subTest(q=q):
                self.assertEqual(meta["exit"], 0, meta["stderr"])
                self.assertEqual(reply["topic"], "log")
                self.assertEqual([r["id"] for r in reply.get("detail", ())], ids)
        if NODE:
            self.assertEqual(desk.compare(self, cases, records), len(wanted))
