"""Bilingual repairs on nonconsecutive pins and a limited isolation plan."""
import json
import unittest

from pinwitness import analysis, desk, lookup, native
from pinwitness.__main__ import NAMES, VERDICT
from tests import test_ask_lab as ui
from tests.support import artificial, point


def panel(variant=False):
    def drawing(previous):
        pins = [
            point("BK92.17", "SIG_N" if previous else "SIG_P", (0, 0)),
            point("BK92.3", "SIG_P" if previous else "SIG_N", (2, 0)),
            point("AZ7.22", "COIL9", (7, 0)),
            point("FQ6.81", "GND", (7, 9)),
            point("FQ6.18", "TRIP", (3, 9)),
            point("DC33.7", "5V8", (3, 12)),
        ]
        if not variant:
            pins.append(point("LT81.4", "FENCE", (19, 11)))
        board = artificial(*pins)
        board.name = "Rack-J" if previous else "Rack-K"
        return board
    prior = analysis.freeze(drawing(True))
    return analysis.report(drawing(False), prior, skip=["FQ6.18"], isolation=2), prior


PADS = (
    ("BK92.17 and AZ7.22? I meant LT81.4 in place of AZ7.22. Compare both revisions.",
     ["BK92.17", "LT81.4"]),
    ("Compare BK92.3, AZ7.22, FQ6.18 and DC33.7. Drop AZ7.22 from the list.",
     ["BK92.3", "FQ6.18", "DC33.7"]),
    ("FQ6.81、BK92.3 和 AZ7.22。中间的 BK92.3 划掉。", ["FQ6.81", "AZ7.22"]),
    ("FQ6.81, AZ7.22 and BK92.17. Remove the middle entry from my comparison.",
     ["FQ6.81", "BK92.17"]),
    ("AZ7.22、FQ6.81 的网名。后一个尾号看错了，应该是 FQ6.18。前一个不动。",
     ["AZ7.22", "FQ6.18"]),
    ("ＢＫ９２．３ 与 FQ6.18。末尾那个我写串行了，改为 AZ7.22，前一个照旧。", ["BK92.3", "AZ7.22"]),
    ("BK92.17、FQ6.18、AZ7.22。删掉第一项，然后把第二项改成 DC33.7。", ["FQ6.18", "DC33.7"]),
    ("BK92.17, FQ6.18 and AZ7.22. Keep only the first and last pads.", ["BK92.17", "AZ7.22"]),
    ("BK92.17、AZ7.22、FQ6.81、DC33.7。只保留第二项和最后一项。", ["AZ7.22", "DC33.7"]),
    ("BK92.17 and FQ6.81. Keep FQ6.81 but replace the first pad with BK92.3.",
     ["BK92.3", "FQ6.81"]),
    ("BK92 pins 17 and 3. Keep the last one.", ["BK92.3"]),
    ("FQ6 的 81、18 脚。第一项改成 BK92.3。", ["BK92.3", "FQ6.18"]),
    ("BK92.17, AZ7.22 and DC33.7. Replace the first with FQ6.18 and the last with LT81.4.",
     ["FQ6.18", "AZ7.22", "LT81.4"]),
    ("BK92.17 and AZ7.22."+" "*370+"Drop the first pad.", ["AZ7.22"]),
    ("Compare FQ6.18 and BK92.17 across J and K. Drop the second entry, our sheet only marks FQ6.18. "
     "What was assigned there?", ["FQ6.18"]),
    ("BK92.17、AZ7.22 和 DC33.7。去掉中间项，最后核对 BK92.17 和 DC33.7。", ["BK92.17", "DC33.7"]),
    ("BK92.17 and FQ6.81. The second pad was wrong. I meant FQ6.18. "
     "For the first contact and the corrected one, what are the old and new labels?",
     ["BK92.17", "FQ6.18"]),
    ("Which signal is BK92.17 on now, and which was it on before?", ["BK92.17"]),
    ("What net was BK92.3 connected to previously, and which is it on currently?", ["BK92.3"]),
    ("BK92.17 and AZ7.22. Do not drop AZ7.22.", ["BK92.17", "AZ7.22"]),
)
BAD_PADS = (
    "BK92.17 and AZ7.22. Strike the middle pad from that list.",
    "FQ6.18、FQ6.81、AZ7.22。中间的 AZ7.22 删掉。",
    "FQ6.18、FQ6.81、AZ7.22。后者改成 BK92.17。",
    "BK92.17 and AZ7.22. I meant BK92.17 in place of AZ7.22.",
    "BK92.17 and AZ7.22. I meant LT81.999 in place of AZ7.22.",
    "BK92.17 and AZ7.22. Keep only the third entry.",
    "BK92.17 and AZ7.22. Strike the second pad. Check AZ7.22.",
    "BK92.17 and AZ7.22. Drop BK92.17 and AZ7.22.",
    "BK92.17 and AZ7.22. Keep AZ7.22, then drop AZ7.22.",
    "BK92.17 and AZ7.22. Replace BK92.17 with unknown.",
    "BK92.17 and AZ7.22. Replace the last net with DC33.7.",
    "BK92.17 and AZ7.22. Replace the last pad with DC33.7 if possible.",
    "BK92.17 and BK92.17. Drop the last contact.",
    "BK92.17 and AZ7.22. Drop the last one, check BK92.17 and BK92.17.",
    "Which net is BK92.3 on NOW, and what was on it before?",
    "Compare BK92.3 (net now) in both revisions.",
    "Which signal is BK92.17 on SIG_N, now compared with before?",
)
PAIRS = (
    ("Is there isolation between 5V8 and SIG_N? Check 5V8 against SIG_P instead.", ["5V8", "SIG_P"]),
    ("SIG_N and TRIP? Make that SIG_P and ground.", ["GND", "SIG_P"]),
    ("核实 SIG_P 与 FENCE 的隔离。第一条改成 SIG_N，FENCE 留着。", ["FENCE", "SIG_N"]),
    ("SIG_N 对 TRIP，第二条换成 COIL9。核对 COIL9 对 SIG_N。", ["COIL9", "SIG_N"]),
    ("COIL9 and TRIP. Keep TRIP but replace COIL9 with 5V8.", ["5V8", "TRIP"]),
    ("COIL9 and SIG_N? I meant FENCE in place of SIG_N.", ["COIL9", "FENCE"]),
    ("Is COIL9 paired with SIG_N? Wait, it's GND I need opposite COIL9.", ["COIL9", "GND"]),
    ("SIG_P 与 TRIP。我把 FENCE 误写成 TRIP。", ["FENCE", "SIG_P"]),
    ("SIG_P and TRIP. Replace TRIP with 5V8. Check 5V8 and SIG_P.", ["5V8", "SIG_P"]),
    ("SIG_P and TRIP? I meant TRIP with GND instead.", ["GND", "TRIP"]),
    ("SIG_P 和 TRIP。我刚才抄错了，第二条应为 GND。", ["GND", "SIG_P"]),
    ("SIG_P 和 TRIP。先留 TRIP，SIG_P 换成 GND。", ["GND", "TRIP"]),
    ("SIG_P and TRIP. Replace the first with FENCE, then replace the second with 5V8.",
     ["5V8", "FENCE"]),
    ("SIG_P and TRIP? Make that TRIP against FENCE or not?", ["FENCE", "TRIP"]),
)
BAD_PAIRS = (
    "SIG_P and TRIP? I meant FENCE.",
    "SIG_P and TRIP? Make that FENCE and MISSING.",
    "SIG_P and TRIP? Make that FENCE and FENCE.",
    "SIG_P and TRIP? Check FENCE against TRIP or GND instead.",
    "SIG_P and TRIP? Make that TRIP against FENCE or BAD_NET.",
    "核对 SIG_P 与 TRIP。改查 GND 跟 FENCE 或者 bad_label。",
    "SIG_P and TRIP. Replace the last net with SIG_P.",
    "SIG_P 与 TRIP。第一条改成 GND。确认 GND 与 FENCE。",
    "SIG_P and TRIP. I meant GND in place of COIL9.",
    "SIG_P and TRIP. Replace the first pad with GND.",
    "SIG_P and TRIP. Keep TRIP and replace TRIP with GND.",
    "SIG_P and TRIP. Replace TRIP with unknown.",
    "SIG_P 和 TRIP。第二条改成 nonexistent。",
)


class ContactEdits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.boards = [panel(), panel(True)]

    def test_order_and_revision_notes(self):
        doc, prior = self.boards[0]
        def changes(q):
            return lookup.change_pads(q, doc["pads"], prior, doc["name"], doc["issues"])
        def reachable(q):
            return lookup.mentioned(q, doc["pads"], networks=True, prior=prior, current=doc["name"])
        for resolver in (changes, reachable):
            for q, expected in PADS:
                with self.subTest(resolver=resolver.__name__, question=q):
                    self.assertEqual(resolver(q), expected)
            for q in BAD_PADS:
                with self.subTest(resolver=resolver.__name__, question=q), self.assertRaises(native.BoardError):
                    resolver(q)

    def test_pair_is_resolved_on_the_active_board(self):
        doc, prior = self.boards[0]
        data = lookup.workload(doc)
        for q, pair in PAIRS:
            with self.subTest(question=q):
                self.assertEqual(lookup.mentioned(q, doc["pads"], networks=True, prior=prior), [])
                self.assertEqual(lookup.named_pair(q, data), lookup.isolation_pair(data, *pair))
        for q in BAD_PAIRS:
            with self.subTest(question=q):
                self.assertIsNone(lookup.named_pair(q, data))
        doc, prior = self.boards[1]
        self.assertIsNone(lookup.named_pair(PAIRS[5][0], lookup.workload(doc)))
        with self.assertRaises(native.BoardError):
            lookup.change_pads(PADS[0][0], doc["pads"], prior, doc["name"])

    @unittest.skipUnless(ui.NODE, "Node.js required for the offline desk")
    def test_offline_edits_and_board_switch(self):
        snapshots = [desk.snapshot(doc, prior, None, None, NAMES, VERDICT, name=label)
                     for (doc, prior), label in zip(self.boards, ("first", "other"))]
        html = desk.page(desk.data(snapshots, NAMES)).replace("  change();",
            "  change(); globalThis.scopePads=changePads; globalThis.pads=q=>namedPads(q,false,true);"
            " globalThis.pair=q=>namedPair(q)?.sort()||null;")
        cases = json.dumps([PADS, BAD_PADS, PAIRS, BAD_PAIRS])
        ui.DeskTests.play(self, "const [points,invalid,pairs,ambiguous]="+cases+";\n"+r"""
for (const lookup of [scopePads,pads]) {
  for (const [q,want] of points) assert.deepEqual(lookup(q),want,q);
  for (const q of invalid) assert.throws(()=>lookup(q),/焊盘|网名|脚号|位号/,q);
}
for (const [q,want] of pairs) {
  assert.deepEqual(pads(q),[],q);
  assert.deepEqual(pair(q),want,q);
}
for (const q of ambiguous) assert.equal(pair(q),null,q);
scene("other");
assert.equal(pair(pairs[5][0]),null);
assert.throws(()=>scopePads(points[0][0]),/焊盘|脚号/);
scene("first");
assert.deepEqual(pair(pairs[5][0]),pairs[5][1]);
assert.deepEqual(scopePads(points[0][0]),points[0][1]);
""", html=html)
