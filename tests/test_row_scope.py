"""Physical scope, planned checks and recorded values on an independent fixture."""
import json
import unittest

from pinwitness import analysis, desk, lookup, native, query
from pinwitness.__main__ import NAMES, VERDICT, audit_readings
from tests import test_ask_lab as ui
from tests.test_plan_query import panel


# Keep both orientations of the same two connectors. P007 is stored in the
# opposite order to the other four main-plan rows that touch VR2.
BETWEEN = "P001 P002 P003 P007 W001 W002"
LOCAL = "P004 P008 P009 P010 P011 P012 P013 P014 P015 P016 P017"
CASES = (
    ("List all checks between VR2 and HQ6", BETWEEN),
    ("HQ6 和 VR2 之间的检查，包含额外测试", BETWEEN),
    ("VR2 与 HQ6 之间的步骤，排除补测", "P001 P002 P003 P007"),
    ("List supplementary rows between HQ6 and VR2", "W001 W002"),
    ("List the checks between VR2 and HQ6 where both pad numbers are in {3,2}", "P002 P003 W001 W002"),
    ("列出 VR2 和 HQ6 之间的检查，两端脚号都在 {2、3}，只查同网检查", "P002 P003"),
    ("只查一端在 VR2、另一端在 HQ6 的检查项", BETWEEN),
    ("List pairs with one tip at HQ6 and the other on VR2", BETWEEN),
    ("List rows with at least one tip at VR2", "P001 P002 P003 P006 P007 W001 W002"),
    ("列出两个端点都在 HQ6 的记录", LOCAL),
    ("Find readings involving HQ6.1 within a single connector", "P009 P012 P014 P015"),
    ("列出接头内部的同网检查", "P004"),
    ("List GND continuity checks inside the same connector", "P004"),
    ("列出跨接头的补测项目", "W001 W002"),
    ("List checks between different connectors but not supplemental rows", "P001 P002 P003 P005 P006 P007"),
    ("List PULSE continuity checks between different headers", "P005 P006 P007"),
    ("List all rows within a single header, omit isolation checks", "P004"),
    ("按倒序查 P007 至 P003 的记录，只看涉及 VR2 的行", "P007 P006 P003"),
    ("List all W rows", "W001 W002"),
    ("筛出以 W 开头的记录", "W001 W002"),
    ("List all rows starting with W", "W001 W002"),
    ("List all checks between HQ6 and VR2 except W001", "P001 P002 P003 P007 W002"),
    ("List regular checks and supplemental checks between HQ6 and VR2", BETWEEN),
    ("列出 VR2 和 HQ6 之间的常规检查与补测检查", BETWEEN),
    ("List all rows between VR2 and HQ6 not involving HQ6.2", "P001 P003 P007 W002"),
    ("List all rows between VR2 and HQ6 not involving HQ6.99", None),
    ("List the drive_a continuity checks between HQ6 and VR2", "P002"),
    ("List all rows between HQ6 and VR2 involving DRIVE_A", "P002 W001 W002"),
    ("List bogus continuity checks between HQ6 and VR2", None),
    ("List all checks within the same header, leave out isolation checks.", "P004"),
    ("Give the data check from HQ6 to VR2 and the pulse check from VR2 to DF8, both readings", "P001 P006"),
    ("Are there exactly two checks between VR2 and HQ6?", None),
    ("List the six checks between VR2 and HQ6", BETWEEN),
    ("List all checks between HQ6 and VR2 except W020", None),
    ("List all checks between HQ6 and VR2 except P006", None),
    ("List all checks between HQ6 and UNKNOWN77", None),
    ("List all checks between HQ6 and HQ6", None),
    ("List all checks between HQ6 and VR2 or DF8", None),
    ("List all rows between HQ6 and VR2 within a single header", None),
    ("List all rows between VR2 and HQ6 where both pin numbers are in {1,88}", None),
    ("List all rows between VR2 and HQ6 with both pin numbers in {1,1}", None),
    ("List all rows between VR2 and HQ6 with pin 4", None),
    ("List all rows between VR2 and HQ6 checking NOT_A_NET", None),
    ("List MISSING continuity checks within a single connector", None),
    ("List all rows touching HQ6.99 within the same connector", None),
    ("List rows within a single connector on VR2", None),
    ("List rows within a single connector between DF8 and VR2", None),
    ("检查两端都在 HQ6 还是 VR2 的记录", None),
    ("列出涉及 VR2 的记录，并查 ZT86 的第七脚", None),
    ("List all rows between HQ6 and VR2, but only the first one", None),
)
LOG = (
    ("Which readings between VR2 and HQ6 disagree with the plan?", "mismatch", "P001 W001"),
    ("List all entries involving VR2, leave out skipped rows", "notSkipped", "P001 P002 P007 W001 W002"),
    ("Show the mismatches between VR2 and HQ6; exclude rows that were marked closed.", "openMismatch", "P001"),
    ("Which measurements are incorrect, but not the open ones?", "closedMismatch", "P008 W001"),
    ("List open readings between VR2 and HQ6", "open", "P001 W002"),
    ("List only recorded open or closed entries", "measured", "P001 P002 P005 P008 P009 W001 W002"),
    ("Which rows are blank between different headers? Leave out skips and checks within a single header.", "pending", "P007"),
    ("Which entries touching VR2 were skipped or blank?", "unmeasured", "P003 P006 P007"),
    ("查涉及 VR2 的记录，列出所有跳过和留空的步骤", "unmeasured", "P003 P006 P007"),
    ("List the recorded open readings between HQ6 and VR2", "open", "P001 W002"),
    ("List all rows between VR2 and HQ6 recorded closed", "closed", "P002 W001"),
    ("VR2 与 HQ6 之间，哪些实填为通的行跟图纸相反？", "closedMismatch", "W001"),
    ("查一下 VR2 与 HQ6 之间的记录，只查实填为断且跟预期相符的行", "openMatch", "W002"),
    ("List all rows with one tip on VR2 recorded open despite expecting continuity", "openMismatch", "P001"),
    ("List matching readings between HQ6 and VR2 that were recorded closed", "closedMatch", "P002"),
    ("List measurements involving VR2 with no reading", "unmeasured", "P003 P006 P007"),
    ("哪些记录有一端在 VR2 且还没有通断读数？", "unmeasured", "P003 P006 P007"),
    ("查跨接头记录，哪些还没填？跳过的先别算。", "pending", "P007"),
    ("列出涉及 VR2、实填栏明确标了跳过的行，没填的不列。", "skip", "P003 P006"),
    ("List blank entries within a single header, no skips", "pending", "P004 P011 P012 P013 P014 P015 P016 P017"),
    ("Which entries involving VR2 were explicitly skipped?", "skip", "P003 P006"),
    ("列出涉及 VR2 且已填过通断的记录，说明每行是否符合预期。", "measured", "P001 P002 W001 W002"),
    ("Which entries involving TP5 were explicitly skipped?", "skip", ""),
    ("List all entries starting with W that were recorded open", "open", "W002"),
    ("只查 P003、P007 两项，各填了什么？没填的也要标一下。", None, "P003 P007"),
    ("Show the entries for P001 and P002, and whether each matched the drawing", None, "P001 P002"),
    ("Read back the entries for P001 through P004. Keep empty rows separate from skips.", None, "P001 P002 P003 P004"),
    ("P001、P002、P004 看不清是填了通还是断，麻烦把原记录逐项读一遍。", None, "P001 P002 P004"),
    ("P001 至 P004 哪些实填为断？其余几项各写了什么？", None, "P001 P002 P003 P004"),
    ("How many have readings and how many are skipped or blank?", None, ""),
    ("Can the continuity readings be true together?", None, ""),
)


class RowScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prior = analysis.freeze(panel(True))
        cls.doc = analysis.report(panel(), cls.prior, diagnose=True, isolation=-1)
        cls.recorded = dict(P001="open", P002="closed", P003="skip", P005="closed", P006="skip",
                            P008="closed", P009="open", P010="skip", W001="closed", W002="open")
        plan = cls.doc["plan"]
        log = dict(schema=analysis.LOG, plan=plan["id"], results=cls.recorded)
        cls.audit = audit_readings(plan, log, True)
        cls.board = desk.snapshot(cls.doc, cls.prior, cls.audit, cls.recorded, NAMES, VERDICT)

    def test_planned_scope_without_readings(self):
        for text, ids in CASES:
            with self.subTest(q=text):
                if ids is None:
                    with self.assertRaises(native.BoardError):
                        lookup.requested(text, self.doc, prior=self.prior)
                else:
                    self.assertEqual(lookup.requested(text, self.doc, prior=self.prior), ids.split())

    def test_state_value_and_physical_scope(self):
        for q, target, ids in LOG:
            with self.subTest(q=q):
                words = query.log_request(q)
                steps = lookup.requested(words, self.doc, prior=self.prior)
                kind = query.list_kind(words)
                self.assertEqual(kind, target)
                if kind:
                    cards = lookup.cards(self.doc, steps or [r["id"] for r in self.doc["plan"]["steps"]],
                                         self.audit, self.recorded)
                    steps = [r["id"] for r in cards if query.log_accepts(kind, r)]
                self.assertEqual(steps, ids.split())

    @unittest.skipUnless(ui.NODE, "Node.js required for the offline resolver")
    def test_offline_uses_the_same_subset_and_explanation(self):
        # Exercise the actual in-page resolver independently of topic choice.
        page = desk.page(desk.data([self.board], NAMES))
        page = page.replace("  change();", "  change(); globalThis.rowsFor={related, logSelection};")
        plan = [(q, ids.split() if ids is not None else None) for q, ids in CASES]
        log = [(q, query.LOG_LABELS.get(kind), ids.split()) for q, kind, ids in LOG]
        ui.DeskTests.play(self, "const cases=" + json.dumps([plan,log]) + ";\n" + r"""
for (const [q,ids] of cases[0]) {
  if (ids===null) assert.throws(()=>rowsFor.related(q),/步骤|位号|脚|焊盘|范围|网名|版本|点对|计划/,q);
  else assert.deepEqual(rowsFor.related(q).map(r=>r.id),ids,q);
}
for (const [q,label,ids] of cases[1]) {
  const {rows,note}=rowsFor.logSelection(q);
  assert.deepEqual(rows.map(r=>r.id),ids,q);
  assert.equal(label?note.includes(label):!note,true,q);
}
""", html=page)
