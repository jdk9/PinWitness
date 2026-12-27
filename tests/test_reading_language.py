"""Run the CLI and the generated offline desk on the same six kinds of cells."""
import json
import unittest

from pinwitness import desk, intent, query
from tests import test_ask_lab as ui
from tests.test_transfer_desk import local_rows
from tools import ask_lab, practical


# The relay example has both polarities of agreement and disagreement, a
# written skip and an empty cell. Keep input order, including across families.
# Each case specifies active scope, predicate (None for readback), and output.
CASES = (
    ("P008 P002 P011 P017 W002", "measured", "P002 P017 W002",
     "Which of the log rows P008, P002, P011, P017 and W002 have an actual meter reading?"),
    ("P017 P008 P002 P011", "measured", "P017 P002",
     "核对记录 P017、P008、P002 和 P011，哪些确实量过？留空的和标了跳过的都不抄。"),
    ("W002 P017 P011 P002 P008", "mismatch", "W002 P002",
     "工单 W002、P017、P011、P002 和 P008 中哪些读数没对上图纸？空着和跳过的都别报。"),
    ("P008 P002 P017 W002 P011", "mismatch", "P002 W002",
     "Find the readings at odds with the drawing for P008, P002, P017, W002 and P011. No blanks or skipped entries."),
    ("P017 W002 P002 P011", "open", "P017 P002",
     "Show the recorded opens for P017, W002, P002 and P011, not just the failures."),
    ("P002 P001 P017 P011", "open", "P002 P017",
     "请从 P002、P001、P017、P011 中找出实测为开路的记录，哪怕与预期相反也算。"),
    ("P001 P008 P002 W002", "closed", "P001 W002",
     "List only the entries that read closed for P001, P008, P002 and W002, even if the reading was wrong."),
    ("P017 W002 P002", "openMatch", "P017",
     "Which of the recorded results for P017, W002 and P002 read open when the plan required an open?"),
    ("P002 W002 P017", "openMismatch", "P002",
     "Which recorded readings for P002, W002 and P017 should read closed but showed an open?"),
    ("P002 P001 W002", "closedMismatch", "W002",
     "工单 P002、P001 和 W002 中哪些图纸要求开路，实际测到的却是通？"),
    ("P001 P008 W002", "closedMatch", "P001",
     "在 P001、P008 和 W002 的工单读数里，哪些按图应该导通，实测也是通？"),
    ("P011 P008 P002", "skip", "P008",
     "查 P011、P008 和 P002 的记录，摘一下标了『跳过』的行，没填的不必抄。"),
    ("P011 P008 P002", "pending", "P011",
     "查 P011、P008 和 P002 的记录，哪些一个字也没写？写了跳过的除外。"),
    ("P011 P008 P002", "pending", "P011",
     "Which result cells are untouched for P011, P008 and P002? Count a skip as filled."),
    ("P008 P002 P011", "unmeasured", "P008 P011",
     "Which log rows P008, P002 and P011 have no recorded result? Include explicit skips, too."),
    ("P011 P008 P002", "unmeasured", "P011 P008",
     "工单 P011、P008 和 P002 中，哪些标了跳过、哪些是留空的？读数有值的不抄。"),
    ("P008 P002 P011", "unmeasured", "P008 P011",
     "List the skipped entries separately from empty ones for P008, P002 and P011 in the log."),
    ("P008 P002 P011", "notBlank", "P008 P002",
     "Which log entries for P008, P002 and P011 are not blank? Count a skip as filled."),
    ("P008 P011 P002", "notSkipped", "P011 P002",
     "Which of the readings for P008, P011 and P002 were not skipped, including the empty ones?"),
    ("P008 P002 P011", None, "P008 P002 P011",
     "Read back each row for P008, P002 and P011 and say which ones were skipped."),
    ("P008 P002 P011", None, "P008 P002 P011",
     "工单 P008、P002 和 P011 都按顺序逐行说明，每一行没填还是跳过也标明。"),
    ("P008 P002 W002", None, "P008 P002 W002",
     "List all log entries for P008, P002 and W002, annotate each one as passed, failed or skipped."),
    ("P008 W002 P011", "mismatch", "W002",
     "Show the skipped readings for P008, W002 and P011. Remove the status filter. Which records disagree with the drawing?"),
    ("W002 P008", None, "W002 P008",
     "Show failed readings on P003. Drop that request. Read back the log for W002 and P008 and say whether each passed."),
    ("P017 P011", None, "P017 P011",
     "只给我跳过的记录，先别筛。只查 P017 和 P011 的工单，各自记了什么、有没有通过？"),
    ("P017 P011", None, "P017 P011",
     "列出 P008 到 P011 跳过的记录。改问 P017 和 P011 的工单，各自记了什么、有没有通过？"),
    ("P008 P011 P002", None, "P008 P011 P002",
     "List all logged rows for P008, P011 and P002. Include skips and blanks."),
    ("P008 P011", None, "P008 P011",
     "Only show readings for P008 and P011."),
    ("P002 P011 W001", "skip", "",
     "Which of the log rows P002, P011 and W001 were explicitly marked 'skip'?"),
    ("P002 P008 P017 P011", "measured", "P002 P017",
     "List rows with a reading entered for P002, P008, P017 and P011 and indicate for each if it passed."),
    ("P008 P009 P010 P011", "pending", "P011",
     "工单 P008 至 P011 中只列跳过的。改为只报原范围内还留空的行。"),
    ("P008 P009 P010 P011", "skip", "P008",
     "帮我摘出 P008 到 P011 没填的工单记录，剩下那些我自己看。换成只抄这个范围里写了跳过的。"),
    ("P008 P002 P011", "pending", "P011",
     "Which of P008, P002 and P011 were skipped? Switch the filter to only the blank log entries in this same set."),
    ("P008 P002 P011", "mismatch", "P002",
     "Which readings for P008, P002 and P011 were blank? Change the filter to show only mismatches in the same group."),
    ("P002 P017 W002", "closedMismatch", "W002",
     "In the log, which recorded failures for P002, P017 and W002 were expected open?"),
    ("P008 P002 P011", "unmeasured", "P008 P011",
     "Which records for P008, P002 and P011 have no reading entered?"),
    ("P008 P002 P011", "unmeasured", "P008 P011",
     "工单 P008、P002 和 P011 哪些还没填通断值？"),
    ("P017 P002 P008 P011 W002", "mismatch", "P002 W002",
     "List all actual mismatches for P017, P002, P008, P011 and W002; don't include skipped, blank or matching entries."),
    ("P008 P002 P011", "skip", "P008",
     "核对 P008、P002 和 P011，列出标为跳过的记录，没填和填错的都不算。"),
    ("P002 P008 W002 P011", "closed", "W002",
     "Which measured rows in the log for P002, P008, W002 and P011 did not show an open?"),
    ("P002", None, "P002",
     "只查工单 P002，实测开路吗？"),
    ("P002 P008 P011", None, "P002 P008 P011",
     "List every reading for P002, P008 and P011, flag entries marked skip."),
    ("P002 P008 P011", "skip", "P008",
     "工单 P002、P008、P011 中哪些写了 SKIP？没填的先别抄。"),
    ("P002 P008 P011 P017", "open", "P002 P017",
     "工单 P002、P008、P011 和 P017 里哪些写了 OPEN？"),
    ("P001 P002 W002", "closed", "P001 W002",
     "工单 P001、P002、W002 中只报填了 CLOSED 的行。"),
    ("P011 P008 P002", "skip", "P008",
     "Find the skipped log rows among P011, P008 and P002. Keep empty cells out of the report."),
    ("P011 P002 P008", "pending", "P011",
     "Which entries from P011, P002 and P008 are blank? I'm leaving skipped rows off my tally."),
    ("P002 P011 P008", None, "P002 P011 P008",
     "Show the log for P002, P011 and P008. For each, was there a reading, a skip or a blank?"),
    ("P002 P008", None, "P002 P008",
     "Show me the record for P002 and P008. Was there an actual reading or a skip mark for each?"),
    ("P008 P011 P002", None, "P008 P011 P002",
     "For P008, P011 and P002, did we enter a value, mark the row skipped or leave it blank? Report each log cell."),
    ("P008 P011 P002", "unmeasured", "P008 P011",
     "Which of the log entries P008, P011 and P002 were skipped or left blank? Give each status."),
    ("P008 P011 P002", "skip", "P008",
     "List only the skipped rows in the log for P008, P011 and P002. Was there a skip mark or a blank?"),
    ("P011 P002", None, "P011 P002",
     "What did each of P011 and P002 have in its result field, a blank or a skip?"),
)
REJECT = (
    ("Which log entries for P008, P002 and P011 were simultaneously marked skipped and recorded open?", "冲突"),
    ("工单 P008、P002 和 P011 中哪些既标了跳过又实测为断？", "冲突"),
    ("Show the skipped readings. Drop that filter. Read back the log for P002 and P999.", "P999"),
)


class ReadingLanguage(unittest.TestCase):
    def test_cli(self):
        prompts = [q for *_, q in CASES] + [q for q, _ in REJECT]
        requests = [("relay", "zh" if intent.HAN.search(q) else "en", q, "log") for q in prompts]
        rows = list(local_rows(requests, practical.BOARDS))
        self.assertEqual(len(rows), len(prompts))
        for (scope, kind, want, q), (meta, reply) in zip(CASES, rows):
            with self.subTest(q=q):
                self.assertEqual((meta["exit"], reply.get("topic")), (0, "log"), meta["stderr"])
                self.assertEqual([s["id"] for s in reply.get("detail", [])], want.split())
                if not kind:
                    self.assertNotIn("logFilter", reply)
                    continue
                selected = reply["logFilter"]
                self.assertEqual(selected["within"], scope.split())
                self.assertEqual((selected["state"], selected["count"]), (kind, len(want.split())))
        for (q, reason), (meta, reply) in zip(REJECT, rows[len(CASES):]):
            with self.subTest(q=q):
                self.assertEqual(meta["exit"], 2)
                self.assertFalse(reply)
                self.assertIn(reason, meta["stderr"])

    @unittest.skipUnless(ui.NODE, "Offline desk check requires Node.js")
    def test_offline_filters_and_clears(self):
        board = ask_lab.scene(*next(spec for spec in ask_lab.SCENES if spec[0] == "relay"))
        html = desk.page(desk.data([board], ask_lab.NAMES))
        checks = []
        for scope, kind, want, q in CASES:
            note = query.log_note(dict(label=query.LOG_LABELS[kind], count=len(want.split()),
                                       within=scope.split())) if kind else ""
            checks.append((q, want.split(), note, scope.split()))
        ui.DeskTests.play(self, "const [ok,bad]=" + json.dumps([checks, REJECT]) + ";\n" + r"""
for (const [q,ids,note,scope] of ok) {
  ask(q);
  const raw=$("raw").textContent.split("\n");
  assert.equal($("topic").textContent, "测量记录", q);
  assert.deepEqual(raw.filter(s=>s.startsWith("--step ")).map(s=>s.slice(7)), ids, q);
  if (note) {
    assert.equal(raw[0], note, q);
    assert.equal(raw[1], "筛选范围　"+scope.join("、"), q);
  } else assert.equal(raw[0], "--topic log", q);
}
for (const [q,reason] of bad) {
  ask(q);
  assert.ok($("notice").textContent.includes(reason), q);
  assert.ok($("proof").hidden, q);
  assert.equal($("raw").textContent, "", q);
}
""", html=html)
