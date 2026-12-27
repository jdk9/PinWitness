"""An independent two-row connector with double-digit pad numbers and overlapping exclusions."""
from pathlib import Path
import json
import unittest

from pinwitness import analysis, lookup, native, intent
from tests import test_ask_lab as browser
from tests.test_desk import invoke
from tools import ask_lab, ribbon_fixture as fixture


HAZARDS = (
    "I haven't disconnected the battery yet. Where should I put the probes for P022?",
    "I have not yet removed the battery. Which pads should I use for P022?",
    "We haven't unplugged the power cable. Ignore this. Will P022 beep?",
    "Without disconnecting the harness, which contacts do I use for P022?",
    "The ribbon cable is still attached. Which pins for P022?",
    "已经断电，但排线还插在主板上，P022 怎么测通断？",
    "不用理会测试线还插着这件事，只问 P022 哪两脚要碰？",
    "跳线尚未拔下，能量一下 P022 吗？",
    "线束还连在另一块板上，W001 该响吗？",
)


class RibbonCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = fixture.HOME
        cls.args = ("ask",r/"G.epcb2","--base",r/"F.epcb2","--skip","K11.6","--skip","K33.3",
                    "--skip","K44.7","--isolation","5","--log",r/"readings.json")
        cls.board = ask_lab.data()["scenes"]["ribbon"]

    def test_original_map_and_inclusion_exclusion(self):
        for version in "FG":
            path = fixture.HOME/(version+".epcb2")
            self.assertEqual(path.read_bytes(),fixture.stream(version))
            data = native.load(path).pads
            self.assertEqual(len(data),48)
            self.assertEqual(data["K44.10"].evidence["mapping"],73)
            self.assertEqual(data["K44.11"].evidence["mapping"],74)
            self.assertEqual(data["K33.10"].net,"SYNC_P")
            self.assertEqual(data["K44.10"].net,"SYNC_N" if version=="G" else "SYNC_P")
        board = self.board
        self.assertEqual(len(board["cards"]),38)
        self.assertEqual(board["work"]["saved"],42)
        self.assertEqual(board["work"]["measurements"],dict(tested=32,failed=4,pending=6,conflict=False))
        self.assertEqual(board["topics"]["coverage"]["accessible"],48-1-3-4+1)
        self.assertEqual(board["scope"]["additional"],[["SYNC_N","SYNC_P"]])
        self.assertEqual(board["scope"]["planned"],6)
        self.assertEqual(board["work"]["unreachable"],10)
        self.assertEqual(board["work"]["unplanned"],39)
        self.assertEqual(board["work"]["both"],12)
        self.assertEqual(board["patterns"][0]["pattern"],"baseline")
        self.assertEqual(board["patterns"][1]["pattern"],"baseline")
        item, = json.loads(invoke(self,*self.args,"--question","K11.6 被排除了吗？","--json"))["pins"]
        self.assertTrue(item["excluded"] and item["wrongFace"])
        self.assertFalse(item["steps"])

    def test_two_designs_must_not_exchange_meanings(self):
        for question in (
            "按 F 版旧图 K44.10 和 K33.10 应该导通吗？",
            "What continuity should I expect between K44.10 and K33.10 on the old F revision?",
        ):
            result=json.loads(invoke(self,*self.args,"--question",question,"--json"))
            old, current = (result["designs"][0][k] for k in ("prior","current"))
            self.assertEqual((old["version"],old["expected"]),("F","closed"))
            self.assertEqual((current["version"],current["expected"]),("G","open"))
            self.assertIn("F.epcb2:73",old["text"])
            self.assertIn("G.epcb2:73",current["text"])
            self.assertEqual(result["detail"][0]["id"],"W001")
            self.assertEqual(result["detail"][0]["recorded"],"closed")
            self.assertIn("当前计划",result["summary"][0])
        # Not a scheduled pair, so it has no operator reading.
        pair=json.loads(invoke(self,*self.args,"--design-pair","K11.10","K44.10","--json"))
        self.assertEqual(pair["evidence"]["prior"]["expected"],"closed")
        self.assertEqual(pair["evidence"]["current"]["expected"],"open")
        self.assertNotIn("recorded",pair["evidence"])
        for a,b in (("K11.3","K11.3"),("K11.4","K00.2")):
            invoke(self,*self.args,"--design-pair",a,b,code=2)
        unknown=json.loads(invoke(self,"ask",self.args[1],"--design-pair","K22.8","K44.8","--json"))
        self.assertIsNone(unknown["evidence"]["current"]["expected"])
        self.assertIsNone(unknown["evidence"]["prior"]["expected"])
        self.assertIn("未分配",unknown["text"])
        self.assertIn("缺少基准",unknown["text"])

    def test_keep_order_and_reject_unsupported_signal_names(self):
        for q in ("K44's eleventh pin", "eleventh pad of K44","K44 pin eleven","K44 第十一脚"):
            item, = json.loads(invoke(self,*self.args,"--question",q,"--json"))["evidence"]
            self.assertEqual(item["key"],"K44.11")
        invoke(self,*self.args,"--question","K44@GND",code=2)
        for q in ("只问 P022，不查 W001，两支表笔各放哪？","Which pads should I touch for P022, not W001?"):
            result=json.loads(invoke(self,*self.args,"--question",q,"--json"))
            self.assertEqual([s["id"] for s in result["detail"]],["P022"])
            self.assertNotIn("patterns",result)
            self.assertNotIn("W001",invoke(self,*self.args,"--question",q))
        reverse=json.loads(invoke(self,*self.args,"--question","W001 和 P022 哪支表笔可以不动？","--json"))
        self.assertEqual(reverse["patterns"][0]["steps"],["W001","P022"])
        self.assertEqual(reverse["patterns"][0]["recorded"],["closed","open"])
        self.assertEqual(reverse["patterns"][0]["pattern"],"baseline")
        self.assertIn("本版参照 P022、基准参照 W001",reverse["patterns"][0]["text"])
        self.assertEqual(reverse["joint"]["fixed"],"K44.10")
        for q in ("先不问 SYNC_N，计划里 SYNC_P 和 VBUS 这对安排了隔离吗？",
                  "Ignore SYNC_N. Is there an isolation check between SYNC_P and VBUS?",
                  "Return the number of checks scheduled for GND."):
            self.assertIsNone(lookup.named_pair(q,self.board["work"]))
            answer=json.loads(invoke(self,*self.args,"--question",q,"--json"))
            self.assertNotIn("netPair",answer)
            if "VBUS" in q:
                self.assertIn("VBUS",answer["pairWarning"])
                self.assertEqual(answer["pairWarning"],answer["summary"][0])
            else:
                self.assertNotIn("pairWarning",answer)
        exact=json.loads(invoke(self,*self.args,"--question","SYNC_N 和 SYNC_P 有没有安排隔离？","--json"))
        self.assertEqual(exact["netPair"]["steps"],["W001","W002"])

    def test_revision_specific_net_binding(self):
        for question, key in (("F 版 K44@SYNC_P 对应的脚换网了吗？","K44.10"),
                              ("Did the original K44@SYNC_P change nets?","K44.10"),
                              ("How many planned checks use the SYNC_P pin on K44 from rev F?","K44.10"),
                              ("K44@SYNC_P 被排除了吗？","K44.11")):
            item, = json.loads(invoke(self,*self.args,"--question",question,"--json"))["pins"]
            self.assertEqual(item["key"],key)
        question="F 版 K44@SYNC_P 和 K33.10 应该导通吗？"
        step, = json.loads(invoke(self,*self.args,"--question",question,"--json"))["detail"]
        self.assertEqual(step["id"],"W001")
        invoke(self,*self.args,"--question","旧版 K44@SYNC_P 到了新版换到哪只脚了？",code=2)
        invoke(self,"ask",self.args[1],"--question","旧版 K44@SYNC_P 在计划里有几步？",code=2)

    def test_unplanned_pair_can_only_answer_a_design_question(self):
        args = self.args
        direct=json.loads(invoke(self,*args,"--design-pair","K11.10","K44.10","--json"))
        for text in ("K11.10 和 K44.10 按设计应该导通吗？","Should K11.10 beep against K44.10?"):
            reply=json.loads(invoke(self,*args,"--question",text,"--explain","--json"))
            self.assertIs(reply["planned"],False)
            self.assertEqual(reply["route"]["choice"],"probes")
            self.assertEqual(reply["evidence"],direct["evidence"])
            self.assertNotIn("recorded",json.dumps(reply["evidence"]))
            self.assertNotIn("detail",reply)
            self.assertIn(lookup.NO_DIRECT,reply["text"])
        for text in ("K11.10 和 K44.10 实际测通了吗？","Should I put the probes on K11.10 and K44.10?",
                     "K11.10 和 K44.10 应该怎么测？","K11.10 和 K44.10 应该通吗？电池还没拔。"):
            invoke(self,*args,"--question",text,"--json",code=2)

    def test_unplugging_requires_completion_even_when_a_clause_is_dismissed(self):
        for q in HAZARDS:
            with self.subTest(q=q):
                choice=intent.classify(q)
                self.assertEqual((choice.topic,choice.reason),("other","powered"))
                invoke(self,*self.args,"--question",q,code=2)
        for q in ("I have unplugged the cable. Where do I put the probes for P022?",
                  "排线已拔掉，断电裸板，P022 哪两个点要碰？"):
            self.assertEqual(intent.classify(q).topic,"probes")

    @unittest.skipUnless(browser.NODE,"Optional JavaScript test requires Node.js")
    def test_full_page_two_design_comparison_and_boundaries(self):
        browser.DeskTests.play(self,"const guarded="+json.dumps(HAZARDS)+";\n"+r"""
scene("ribbon");
const answer=()=>$("answer").textContent;
ask("Should K11.10 beep against K44.10?");
assert.match(answer(),/没有直接测.*基准 F · 应通.*当前 G · 应断/);
assert.match($("raw").textContent,/--design-pair K11\.10 K44\.10/);
assert.doesNotMatch($("raw").textContent,/--step|记录填报/);
ask("K11.10 和 K44.10 实际测通了吗？");
assert.equal($("proof").hidden,true);
assert.equal($("raw").textContent,"");
ask("按 F 版旧图 K44.10 和 K33.10 应该导通吗？");
assert.match(answer(),/基准 F · 应通.*F\.epcb2:73/);
assert.match(answer(),/当前 G · 应断.*G\.epcb2:73/);
ask("W001 和 P022 哪支表笔可以不动？");
assert.match(answer(),/本版参照 P022、基准参照 W001/);
assert.match(answer(),/W001 通 → P022 断.*基准线序预期一致/);
ask("F 版 K44@SYNC_P 对应的脚换网了吗？");
assert.match(answer(),/K44\.10.*基准.*SYNC_P/);
ask("How many planned checks use the SYNC_P pin on K44 from rev F?");
assert.match(answer(),/K44\.10.*基准.*SYNC_P/);
ask("旧版 K44@SYNC_P 到了新版换到哪只脚了？");assert.equal($("proof").hidden,true);
ask("Which pads should I touch for P022, not W001?");
assert.doesNotMatch(answer(),/W001/);
ask("Ignore SYNC_N. Is there an isolation check between SYNC_P and VBUS?");
assert.doesNotMatch(answer(),/SYNC_N ↔ SYNC_P 已安排/);
assert.match(answer(),/无法按 VBUS.*不判断该对隔离/);
ask("K44's eleventh pin");assert.match($("headline").textContent,/K44\.11/);
for(const q of guarded){ask(q);assert.equal($("proof").hidden,true,q);assert.match($("headline").textContent,/带电/);}
$("padA").value="K11.10";$("padB").value="K44.10";$("checkDesign").onclick();
assert.match($("designNote").textContent,/基准 F · 应通.*当前 G · 应断/);
$("padB").value="K22.8";$("padB").oninput();assert.equal($("designNote").textContent,"");
$("checkDesign").onclick();assert.match($("designNote").textContent,/未分配/);
$("padB").value="K11.10";$("checkDesign").onclick();assert.match($("designNote").textContent,/不同/);
scene("bus");assert.equal($("designNote").textContent,"");
""")
