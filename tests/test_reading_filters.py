"""Exercise the status resolver and the offline desk on one in-memory work order."""
import json
import unittest

from pinwitness import analysis, desk, lookup, native, query
from pinwitness.__main__ import NAMES, VERDICT, audit_readings
from tests import test_ask_lab as ui
from tests.test_plan_query import panel


# Address order, active predicate, resulting rows and the request. The empty
# address means every planned row is eligible, including supplemental checks.
CASES = (
    ("W001 P004 P003 P002", None, "W001 P004 P003 P002",
     "列出 W001、P004、P003 和 P002 在表上实际填的值和判定，尚未填写的也请帮我注明。"),
    ("P001 P004", None, "P001 P004",
     "请把 P001 和 P004 的记录逐项给我，空白格子也一并列出。"),
    ("P003 P004 P001", None, "P003 P004 P001",
     "请说一下 P003、P004、P001 每行记了什么，跳过的和没填的也标清。"),
    ("P003 P004 P001", None, "P003 P004 P001",
     "Show entries and verdicts for P003, P004 and P001, including any empty cells."),
    ("P003 P004 P001", None, "P003 P004 P001",
     "What entries and decisions are recorded for P003, P004 and P001 including any missing entries?"),
    ("P003 P004 P001", None, "P003 P004 P001",
     "Give me a breakdown of the reading and verdict for each of P003, P004 and P001, with blanks and skips too."),
    ("P003 P004 P005", None, "P003 P004 P005",
     "Give the recorded continuity and the verdicts for P003, P004 and P005."),
    ("P003 P004 P005", None, "P003 P004 P005",
     "列出 P003、P004 和 P005 的实际值和逐项判定，没填写的也备注。"),
    ("P004 P001 P003", None, "P004 P001 P003",
     "Only list failures on P004, P001 and P003. No, read out each one, even if blank."),
    ("P004 P001 P003", None, "P004 P001 P003",
     "只看 P004、P001、P003 有出入的项。算了，工单里这几项逐一填了什么？漏填的也标出来。"),
    ("P004 P001 P003", "pending", "P004",
     "只列 P004、P001、P003 中空白的行，跳过的除外。"),
    ("P004 P001 P003", "pending", "P004",
     "请逐项列出 P004、P001、P003 中漏填的记录。"),
    ("P004 P001 P003", "pending", "P004",
     "Which of P004, P001 and P003 have missing entries? Leave out skips."),
    ("P004 P001 P003", "skip", "P003",
     "先筛 P004、P001、P003 没填的记录。改查原范围内哪些明确标了跳过，未填写的先不列。"),
    ("P004 P001 P003", "skip", "P003",
     "List blank results on P004, P001 and P003. Switch the filter. Report rows marked skip within the same group, excluding empty ones."),
    ("P004 P001 P003", "skip", "P003",
     "Which rows for P004, P001 and P003 are blank? No, I want explicit skips, without counting blank cells."),
    ("P004 P001 P003", "unmeasured", "P004 P003",
     "Find blank entries for P004, P001 and P003, including any skips."),
    ("P004 P001 P003", "unmeasured", "P004 P003",
     "Only list skipped rows for P004, P001 and P003, including any blanks."),
    ("P004 P001 P003", "mismatch", "P001",
     "Find skipped records for P004, P001 and P003. Scratch that, report mismatches in that same group."),
    ("", "mismatch", "P001 W001",
     "List skipped rows on P003. Scratch that, report mismatches across the full worksheet."),
    ("", "mismatch", "P001 W001",
     "查 P003 的跳过记录。算了，改查整张工单中所有有出入的记录。"),
    ("", "mismatch", "P001 W001",
     "查 P003 的实测值。改查全单，错项有哪些？"),
    ("", "mismatch", "P001 W001",
     "Which rows on the entire work order show that the recorded continuity does not agree with the plan?"),
    ("", "mismatch", "P001 W001",
     "Report all rows where the measured continuity differs from the drawing."),
    ("", "mismatch", "P001 W001",
     "Which entries have recorded continuity that disagrees with the plan?"),
    ("", "mismatch", "P001 W001",
     "Where did the recorded continuity fail to match the expected state?"),
    ("", "mismatch", "P001 W001",
     "Which rows list actual continuity inconsistent with the design?"),
    ("P001 P002 P003 P004 P005 P006 P007", "mismatch", "P001",
     "Show what rows have recorded continuity readings that disagree with the expected result."),
    ("", "closedMismatch", "W001",
     "Which rows recorded continuity instead of an open?"),
    ("", "openMismatch", "P001",
     "List the entries that read open despite expecting continuity."),
    ("", "skip", "P003",
     "Which entries were blank? Change the filter. I want explicitly skipped rows, excluding blanks."),
    ("", "skip", "P003",
     "Which entries were explicitly marked as skipped, as opposed to just left blank?"),
    ("", "skip", "P003",
     "Only list skips, excluding any rows whose results are blank."),
    ("", "skip", "P003",
     "只要工单里明确标了跳过的，没有填值的都排除。"),
    ("P001 P003 P004", None, "P001 P003 P004",
     "Give me the actual readings and verdicts for P001, P003 and P004. Include any blank entries and explicit skips."),
    ("P004 P001 P003", "measured", "P001",
     "List all entries for P004, P001 and P003. Do not include blanks and skips."),
    ("P004 P001 P003", "measured", "P001",
     "列出 P004、P001、P003 的工单记录，不包括空白和跳过。"),
    ("P004 P001 P003", "unmeasured", "P004 P003",
     "List all rows with no actual reading for P004, P001 and P003, including blanks and skips."),
    ("P004 P001 P003", "skip", "P003",
     "List every row marked skip for P004, P001 and P003. Do not include blank cells."),
    ("P004 P001 P003", "pending", "P004",
     "只看 P004、P001、P003，有哪些还没写？标了跳过的不算。"),
)

INVALID = (
    "Read the entry on P999. Now check the whole worksheet for mismatches.",
    "List blank rows for P999 and P004. Change the filter. Report skipped entries instead.",
    "查 P003 的空白记录。改查整张工单中 P999 和 P001 哪些填错了。",
    "只看 P003、P004 的工单记录，未填写的也列出，排除 P999。",
)


class ReadingFilters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prior = analysis.freeze(panel(True))
        cls.doc = analysis.report(panel(), cls.prior, diagnose=True, isolation=0)
        # P004 is blank. Both directions of failure and both passes occur.
        cls.recorded = dict(P001="open", P002="closed", P003="skip", P005="closed",
                            P006="closed", P007="closed", W001="closed", W002="open")
        plan = cls.doc["plan"]
        log = dict(schema=analysis.LOG, plan=plan["id"], results=cls.recorded)
        cls.audit = audit_readings(plan, log, True)

    def test_scope_and_predicate(self):
        all_ids = [step["id"] for step in self.doc["plan"]["steps"]]
        for scope, kind, expected, q in CASES:
            with self.subTest(question=q):
                request = query.log_request(q)
                ids = lookup.requested(request, self.doc, prior=self.prior)
                self.assertEqual(ids, scope.split())
                self.assertEqual(query.list_kind(request), kind)
                if kind:
                    cards = lookup.cards(self.doc, ids or all_ids, self.audit, self.recorded)
                    ids = [card["id"] for card in cards if query.log_accepts(kind, card)]
                self.assertEqual(ids, expected.split())
        for q in INVALID:
            with self.subTest(question=q), self.assertRaisesRegex(native.BoardError, "P999|排除的步骤"):
                lookup.requested(query.log_request(q), self.doc, prior=self.prior)

    @unittest.skipUnless(ui.NODE, "Optional offline desk check requires Node.js")
    def test_offline_readback_scope_and_filter(self):
        snapshot = desk.snapshot(self.doc, self.prior, self.audit, self.recorded, NAMES, VERDICT)
        html = desk.page(desk.data([snapshot], NAMES))
        html = html.replace("  change();", "  change(); globalThis.selectLog = logSelection;")
        cases = []
        for scope, kind, ids, q in CASES:
            note = query.log_note(dict(label=query.LOG_LABELS[kind], within=scope.split(),
                                       count=len(ids.split()))) if kind else ""
            cases.append((q, scope.split() if kind else [], ids.split(), note))
        ui.DeskTests.play(self, "const [cases,bad]=" + json.dumps([cases, INVALID]) + ";\n" + r"""
for (const [q,scope,ids,note] of cases) {
  const selected=selectLog(q);
  assert.deepEqual(selected.rows.map(row=>row.id),ids,q);
  assert.deepEqual(selected.within || [],scope,q);
  assert.equal(selected.note || "",note,q);
}
for (const q of bad) assert.throws(()=>selectLog(q),/P999|排除的步骤/,q);
""", html=html)
