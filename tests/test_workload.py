"""Check quantities, distinct pairs and reference patterns independently of topic selection."""
from collections import Counter
from itertools import combinations
import json
import unittest

from pinwitness import lookup
from tests import test_ask_lab as browser
from tests.test_desk import invoke, AB
from tools import ask_lab, bus_fixture as fixture


class WorkloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = fixture.HOME
        cls.bus = ("ask", root/"E.epcb2", "--base", root/"D.epcb2", "--face", "bottom",
                   "--skip", "X2.5", "--skip", "X1.7", "--isolation", "4",
                   "--log", root/"readings.json")
        cls.boards = ask_lab.data()["scenes"]

    def test_complete_worksheet_and_overlap(self):
        view = json.loads(invoke(self,*self.bus,"--json","--topic","coverage","--explain"))
        w = view["workload"]
        self.assertEqual(w,self.boards["bus"]["work"])
        self.assertEqual(w["measurements"],dict(tested=22,pending=0,failed=2,conflict=False))
        self.assertEqual((w["saved"],w["unreachable"],w["unplanned"],w["both"]),(24,5,6,4))
        self.assertEqual(w["counts"],dict(AUX=2,BUS_H=4,BUS_L=4,ENABLE=4,GND=7,WAKE=0))
        self.assertEqual(w["visits"]["X4.3"],dict(join=1,isolate=1,extra=1))
        self.assertNotIn("X2.5",w["visits"])
        self.assertNotIn("含未测项目",json.dumps(view,ensure_ascii=False))
        text = invoke(self,*self.bus,"--question","X4.3 在检查表中出现几次？")
        for phrase in ("出现 3 次","常规同网 1 次","常规隔离 1 次","补测 1 次","P004","P017","W002","待测 0 步"):
            self.assertIn(phrase,text)
        self.assertIn("出现 0 次",invoke(self,*self.bus,"--pin","X2.5"))
        self.assertIn("未发现被导通路径反驳", invoke(self,*self.bus,"--question","哪些组的读数互相矛盾？"))

    def test_no_readings_do_not_imply_zero_progress(self):
        result = json.loads(invoke(self,"ask",*AB,"--topic","coverage","--explain","--json"))
        self.assertIsNone(result["workload"]["measurements"])
        self.assertIn("未提供记录","".join(result["summary"]))
        self.assertNotIn("待测 0 步","".join(result["summary"]))
        self.assertIn("无法核对",lookup.consistency({"tested":0,"conflict":False}))

    def test_all_scheduled_steps_count_and_distinct_pair_set(self):
        for name,board in self.boards.items():
            work = board["work"]
            with self.subTest(name=name):
                terminals=Counter(p["key"] for c in board["cards"] for p in c["pins"])
                self.assertEqual(terminals,{p:sum(row.values()) for p,row in work["visits"].items()})
                states=Counter()
                for a,b in combinations(board["topics"]["coverage"]["selected"],2):
                    pair=lookup.isolation_pair(work,b,a)
                    records=[c["id"] for c in board["cards"] if {p["net"] for p in c["pins"]}=={a,b}]
                    self.assertEqual(pair["steps"],records)
                    states[pair["state"]]+=1
                self.assertEqual(states["planned"],board["scope"]["planned"])
                self.assertEqual(states["unreachable"],work["unreachable"])
                self.assertEqual(states["unplanned"],work["unplanned"])
                self.assertEqual(sum(states.values()),board["scope"]["possible"])

    def test_direct_pair_requires_distinct_exact_names(self):
        for a,b,want,ids,missing in (
            ("AUX","GND","unplanned",[],[]),
            ("WAKE","GND","unreachable",[],["WAKE"]),
            ("BUS_L","BUS_H","planned",["P020","W001","W002"],[])):
            result=json.loads(invoke(self,*self.bus,"--net-pair",a,b,"--json"))
            self.assertEqual(result["plan"], self.boards["bus"]["plan"])
            self.assertEqual(result["evidence"],dict(nets=sorted((a,b)),state=want,steps=ids,unreachable=missing))
            self.assertEqual(invoke(self,*self.bus,"--net-pair",b,a).strip(),result["text"])
        for a,b in (("aux","GND"),("GND","GND"),("SDA","GND")):
            invoke(self,*self.bus,"--net-pair",a,b,code=2)
        invoke(self,*self.bus,"--net-pair","AUX","GND","--model","not-used",code=2)

    def test_literal_and_ambiguous_pairs(self):
        work=self.boards["bus"]["work"]
        for q in ("AUX 和地有没有安排隔离？","Does the isolation schedule include a comparison of AUX with ground?",
                  "Does the plan check isolation between ＡＵＸ and GND?"):
            self.assertEqual(lookup.named_pair(q,work)["nets"],["AUX","GND"])
        for q in ("AUX", "AUX GND BUS_H", "AUX AUX", "AUX2 and GND", "AUX GND1"):
            self.assertIsNone(lookup.named_pair(q,work))
        self.assertIsNone(lookup.named_pair("AUX to ground",dict(work,excluded=["DGND"])))
        self.assertIsNone(lookup.named_pair("AUX GND",dict(work,excluded=["aux"])))
        self.assertIsNone(lookup.named_pair("A GND",dict(work,counts={"A":1,"GND":2})))
        self.assertIsNone(lookup.named_pair("AUX GND DGND",dict(work,excluded=["DGND"])))

    def test_reference_order_and_inconclusive_states(self):
        result=json.loads(invoke(self,*self.bus,"--topic","probes","--explain","--json"))
        pairs=result["patterns"]
        self.assertEqual(pairs,self.boards["bus"]["patterns"])
        self.assertEqual([x["pattern"] for x in pairs],["current","baseline"])
        self.assertEqual(pairs[1]["steps"],["P004","W002"])
        self.assertEqual(pairs[1]["recorded"],["open","closed"])
        self.assertIn("不能单独确认",result["summary"][0])
        self.assertTrue(all(p["pattern"]=="conflict" for p in self.boards["conflict"]["patterns"]))
        self.assertEqual(self.boards["serial"]["patterns"][1]["pattern"],"incomplete")
        single = {"diagnosis":{"U1.1":{"current":"P001","previous":"W002"}}}
        for log,state in ((None,"no-log"),({"P001":"closed","W002":"skip"},"incomplete"),
                          ({"P001":"closed","W002":"closed"},"neither"),({"P001":"open","W002":"open"},"neither")):
            self.assertEqual(lookup.reference_patterns(single,log,{})[0]["pattern"],state)
            self.assertFalse(lookup.reference_patterns(single,log,{},[{"id":"P001"}]))

    @unittest.skipUnless(browser.NODE,"Optional JavaScript test requires Node.js")
    def test_desk_does_not_keep_an_old_pair_or_report_across_boards(self):
        browser.DeskTests.play(self,r"""
scene("bus");
const pair=(a,b)=>{$("netA").value=a;$("netB").value=b;$("checkPair").onclick();return $("pairNote").textContent};
assert.match(pair("AUX","GND"),/两边都可达.*未安排/);
assert.match(pair("GND","WAKE"),/WAKE.*无可达点/);
assert.match(pair("GND","GND"),/不同/);
assert.match(pair("BUS_L","BUS_H"),/P020、W001、W002/);
$("pairNote").children[1].children[2].onclick();
assert.match($("headline").textContent,/W002/);
$("netA").onchange();
assert.equal($("pairNote").textContent,"");
ask("AUX 和地有没有安排隔离？");
assert.match($("answer").textContent,/AUX ↔ GND 两边都可达/);
assert.match($("answer").textContent,/已填通断 22 步，待测 0 步/);
assert.doesNotMatch($("answer").textContent,/含未测项目/);
ask("X4.3 在检查表中出现几次？");
assert.match($("answer").textContent,/出现 3 次.*补测 1 次/);
topics[1].onclick();
assert.match($("answer").textContent,/P004 断 → W002 通.*与基准线序预期一致/);
pair("BUS_H","BUS_L");scene("conflict");
assert.equal($("pairNote").textContent,"");
assert(![...$("netA").children].some(n=>n.value==="BUS_H"));
assert.match($("answer").textContent,/有矛盾，请先复测/);
assert.doesNotMatch($("answer").textContent,/线序预期一致/);
scene("return");assert.equal($("netA").children.length,2);
""")
