"""Use one synthetic inspection to exercise language, row selection and the offline UI."""
import unittest
from pinwitness import lookup, query
from tests import test_transfer_desk as desk
from tests import test_ask_lab as ui
from tools import bilingual

EXAMPLES = (
    ("帮我列出这份测量记录中跟图上预期相反的项目，连同编号和填入的值。", "mismatch"),
    ("List the mismatches in the test log. Include expected and actual values.", "mismatch"),
    ("检查一下日志，只列那些手动标了跳过的步骤。", "skip"),
    ("Show me only skipped entries in the measurement record.", "skip"),
    ("请列出表单里还空着的格子对应的步骤号。", "pending"),
    ("Which entries on the measurement sheet are still blank?", "pending"),
    ("这次从 EX10 开始交接。查整份日志，有哪些实测结果与预期不一致？", "mismatch"),
    ("How far did we get? Which entries are blank and which are skipped?", None),
    ("Read back P9999 first. Now check the whole log for failed steps.", "invalid"),
    ("前面写到 EX4 了。现在核对整张表，是否存在相互矛盾的读数？", None),
)
TARGETS = {"mismatch":{"P007","W001"}, "skip":{"P003","P023"}, "pending":{"P002","P009","P021","P025"}}


class EntryLists(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = [("motion","zh" if ord(q[0])>127 else "en",q,"log") for q,_ in EXAMPLES]
        cls.answers = list(desk.local_rows(cls.inputs,bilingual.BOARDS))

    def test_matching_rows_have_the_requested_recorded_state(self):
        for (q,wanted),(row,view) in zip(EXAMPLES,self.answers):
            with self.subTest(q=q):
                if wanted=="invalid":
                    self.assertTrue(row["error"])
                    self.assertIn("P9999",row["stderr"])
                    self.assertFalse(view)
                    continue
                self.assertEqual(view["topic"],"log")
                self.assertEqual(row["exit"],0)
                if not wanted:
                    self.assertNotIn("logFilter",view)
                    self.assertNotIn("detail",view)
                    continue
                self.assertEqual(view["logFilter"],{"state":wanted,"count":len(TARGETS[wanted]),
                                                    "label":query.LOG_LABELS[wanted]})
                self.assertEqual({card["id"] for card in view["detail"]},TARGETS[wanted])
                for card in view["detail"]:
                    self.assertEqual(card["result"],wanted)
                    if wanted=="mismatch":
                        self.assertEqual({card["expected"],card["recorded"]},{"open","closed"})
                    else:
                        self.assertEqual(card["recorded"],"skip" if wanted=="skip" else None)
                self.assertIn(view["logFilter"]["label"],view["guide"][0])

    @unittest.skipUnless(ui.NODE,"Requires local Node.js")
    def test_desk_splits_pending_and_skipped(self):
        self.assertEqual(desk.compare(self,self.inputs,self.answers),len(self.inputs))
        ui.DeskTests.play(self,r"""
scene("motion");
ask("List the mismatches in the test log. Include expected and actual values.");
assert.ok($("answer").textContent.includes("预期相反"));
assert.ok($("raw").textContent.includes("整份记录中已填通断与设计预期相反的有 2 步"));
ask("检查一下日志，只列那些手动标了跳过的步骤。");
assert.ok($("raw").textContent.includes("明确跳过的有 2 步"));
assert.ok(!$("raw").textContent.includes("--step W001"));
""")

    def test_unresolved_qualifiers_never_make_an_invented_pair(self):
        data = {"counts":{"SNS0":3,"LATCH":1,"GND":3},"excluded":[],
                "pairs":[{"nets":["GND","SNS0"],"steps":["W014"]}]}
        self.assertEqual(lookup.named_pair("Which checks go from SNS0 to ground?",data),
                         dict(nets=["GND","SNS0"],steps=["W014"],state="planned",unreachable=[]))
        self.assertIsNone(lookup.named_pair("Which checks go from SNS0 to QQQ?",data))
        self.assertIsNone(lookup.named_pair("Plan from SNS0 to GND or LATCH?",data))


class DirectionEvidence(unittest.TestCase):
    def test_only_one_complete_pair_on_one_named_connector_and_revision(self):
        request="新版按 HD17 的收发两路查图，哪些脚换了网名？"
        question="按 T 版查 HD17 的收、发两路，哪些脚换了网名？"
        def pins(*nets):
            return {"HD17."+str(i):dict(net=net) for i,net in enumerate(nets,1)}
        table=pins("GND","RADIO_TX","RADIO_RX","EN")
        base=dict(name="Unit-H",pins=pins("GND","RADIO_TX","EN","RADIO_RX"))
        self.assertEqual(lookup.paired_labels(question,table,base,"Unit-T"),["HD17.2","HD17.3"])
        self.assertEqual(lookup.paired_labels(question.replace("T 版","H 版"),table,base,"Unit-T"),
                         ["HD17.2","HD17.4"])
        self.assertEqual(lookup.paired_labels(request,table,base,"Unit-T"),["HD17.2","HD17.3"])
        for q in [request.replace("新版",""), question.replace("HD17","HD17 和 HD6"), question.replace("收、发两路","发端"),
                  question+" W005", question+" HD17.3"]:
            self.assertEqual(lookup.paired_labels(q,table,base,"Unit-T"),[])
        for nets in [("TX","UART_RX"),("TX0","RX1"),("TX","TX"),("TXD","RX"),
                     ("TX","RX","RX"),("RX","TX","HOST_TX"),("RX","TX<script>")]:
            with self.subTest(nets=nets):
                self.assertEqual(lookup.paired_labels(question,pins(*nets),base,"Unit-T"),[])
