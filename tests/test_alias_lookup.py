"""Bind connectors and signals to real pads, independently of topic selection."""
import json
import re
import subprocess
import unittest

from pinwitness import analysis, lookup, native
from tests.test_desk import invoke
from tests.test_lab_view import DOM, NODE
from tools import ask_lab


OLD = "按 F 版，K44 的 SYNC_P 和 K33 的 SYNC_P 应该通吗？"
CURRENT = OLD.replace(" F ", " G ")
BOUND = [
    ("K44.11 (pin 10) to K33.10",None),
    ("K44.11（第十一脚）对 K33.10",["P025"]),
    ("请查 K11.7 到 K33 连接器的第 7 脚，实测是通还是断？",None),
    ("请查 K11.7 到 K33 连接器的第 99 脚，实测是通还是断？",None),
    ("请查 K11.7 到 K33，实测是通还是断？",None),
    ("Check K11.7 to K22 connector pin 7.",["P003"]),
    ("Use REV-F. What is the recorded reading between K44@SYNC_P and K33.10?",["W001"]),
    ("Use REV-X. What is the recorded reading between K44@SYNC_P and K33.10?",None),
    ("版本F下 K44 的 SYNC_P 对 K33.10 的预期通断是什么？",["W001"]),
    ("日志里的 W001（K44.11 到 K33.10）和 P025（K44.10 到 K33.10）各填了什么？",None),
    ("日志里的 W001（K44.10 到 K33.10）和 P025（K44.11 到 K33.10）各填了什么？",["W001","P025"]),
    ("请给出 K44.10 到 K44.11 这一对的实测值，备注上写的是 W001 和 P025。",None),
    ("W001: K44.11 to K33.10, P025: K44.10 to K33.10",None),
    ("K44.11 to K33.10 (W001) and K44.10 to K33.10 (P025)",None),
    ("Please check the reading between K44's SYNC_P pin (pin 10) and K33.10.",None),
    ("按 G 版请查 K44 的 SYNC_P（第 10 脚）到 K33.10 的日志填报？",None),
    ("Please check the reading between K44's SYNC_P pin (pin 11) and K33.10.",["P025"]),
]
CASES = [
    ("ribbon", OLD, ["K44.10", "K33.10"]),
    ("ribbon", CURRENT, ["K44.11", "K33.10"]),
    ("ribbon", "On Rev. F, should SYNC_P on K33 and SYNC_P on K44 beep?", ["K33.10", "K44.10"]),
    ("ribbon", "On the F revision, should K44’s SYNC_P and K33's SYNC_P beep?", ["K44.10", "K33.10"]),
    ("ribbon", "旧图Ｋ４４上的ｓｙｎｃ＿ｐ与Ｋ３３．１０", ["K44.10", "K33.10"]),
    ("ribbon", "K44 的 SYNC_P 和 SYNC_N", ["K44.11", "K44.10"]),
    ("ribbon", "F 版 K44 的 SYNC_P 和 K33 的同名脚应该通吗？", ["K44.10", "K33.10"]),
    ("ribbon", "On rev F, should SYNC_P on K44 beep with the one on K33?", ["K44.10", "K33.10"]),
    ("ribbon", "Compare SYNC_P on K44 and the same signal on K33.", ["K44.11", "K33.10"]),
    ("ribbon", "K44 的 SYNC_P 和 SYNC_N 与 K33 的同名脚", None),
    ("ribbon", "K44 的 SYNC_P 和 K44.11 应该通吗？", None),
    ("ribbon", "K44 的 SYNC_P 和 SYNC_P 应该通吗？", None),
    ("ribbon", "SYNC_N and SYNC_P pins of K44", ["K44.10", "K44.11"]),
    ("ribbon", "K44 的十一和十", ["K44.11", "K44.10"]),
    ("ribbon", "K44.11 和 10", ["K44.11", "K44.10"]),
    ("ribbon", "K44 的 SYNC_P 和 10", ["K44.11", "K44.10"]),
    ("ribbon", "K44 的 SYNC_P、SYNC_N 和 DATA", ["K44.11", "K44.10", "K44.8"]),
    ("ribbon", "忽略 F 版 K44 的 SYNC_N，只问 K44 的 SYNC_P", ["K44.11"]),
    ("ribbon", "F 版 K44 的 SYNC_P 和 K33 的 UNKNOWN", None),
    ("ribbon", "K44 的 SYNC_PX", None),
    ("ribbon", "K44 和 K33 的 SYNC_P 与 SYNC_N", None),
    ("ribbon", "旧版 K44 的 SYNC_P 到了新版换脚了吗？", None),
    ("ribbon", "按 Z 版 K44 的 SYNC_P", None),
    ("ribbon", "K44 的 GND", None),
    ("ribbon", "K44 的 10 和 91", None),
    ("ribbon", "K44 的 3 次记录，3.3V 和 5V", []),
    ("ribbon", "SYNC_N 和 SYNC_P 有没有安排隔离？", []),
    ("ribbon", "P022 和 W001 哪一支表笔可以不动？", []),
    ("ribbon", "What changed on K44?", []),
    ("forward", "J5 的 SDA 跟 J4 SCL", ["J5.4", "J4.4"]),
    ("forward", "Should SDA on J5 beep with the SCL on J4?", ["J5.4", "J4.4"]),
    ("forward", "SDA on J5 and J4’s SCL", ["J5.4", "J4.4"]),
    ("forward", "J5 的 3V3 和 SDA", ["J5.2", "J5.4"]),
    ("forward", "J5's pins 4 and 3", ["J5.4", "J5.3"]),
    ("forward", "J5 的 SDA 现在占的是旧版 SCL 的位置吗？", ["J5.4"]),
    ("forward", "Is J5's SCL now on the old SDA pad?", ["J5.3"]),
    ("forward", "J5@SDA 改版后移到原来 SDA 的位置吗？", ["J5.4","J5.3"]),
    ("forward", "J5@SDA 现在用了旧版 BAD_CLK 的位置吗？", None),
    ("forward", "Which pads on J4 and J5 form the intended end-to-end continuity test for SCL?", ["J4.4","J5.3"]),
    ("forward", "Do J5 and J4 share a path for SDA?", ["J5.4","J4.3"]),
    ("forward", "Do J5 and J4 share a path for SDA_MISSING?", None),
    ("bus", "Is there a revision difference between X1.1 and X1.7?", ["X1.1","X1.7"]),
    ("bus", "Is there a revision difference on X1.1 compared with revision Q?", None),
    ("serial", "Which supply pin on CN2 changed? Look at CN2.4.", ["CN2.4"]),
    ("serial", "Look at CN2.4 and a supply pin on CN3.", None),
    ("serial", "Which POWER pin on CN2 changed? Look at CN2.4.", None),
    ("serial", "Which power pin on CN2 changed?", None),
    ("serial", "Compare CN2@power with CN2.4.", None),
    ("forward", "J5 pin 4 and pin 3 on J4", ["J5.4", "J4.3"]),
    ("forward", "J5 3/4脚", ["J5.3", "J5.4"]),
    ("forward", "J5 pins 4, 3 and 1", ["J5.4", "J5.3", "J5.1"]),
    ("forward", "pins 4, 3 and 1 on J5", ["J5.4", "J5.3", "J5.1"]),
    ("forward", "J5、J4、J3 的 SDA", ["J5.4", "J4.3", "J3.3"]),
    ("forward", "SDA on J5, J4 and J3", ["J5.4", "J4.3", "J3.3"]),
    ("forward", "J5 和 J4 的 3 号脚", ["J5.3", "J4.3"]),
    ("forward", "J5 和 J4 的 3 和 4", None),
    ("forward", "J5 的 SDA 和 J4 的 3.3V", None),
    ("forward", "sda on J5 and unknown on J4", None),
    ("forward", "新旧版的 J5 的 SDA", None),
    ("forward", "A/B 版 J5 的 SDA", None),
    ("forward", "J5 的 SDA 和 P016", ["J5.4"]),
    ("forward", "A 版 J5 和 J4 的 SDA", ["J5.3", "J4.3"]),
    ("return", "A 版 J5 和 J4 的 SDA", ["J5.3", "J4.3"]),
    ("serial", "R 版 CN4 的 UART_RX 和 CN3 的 UART_RX", ["CN4.2", "CN3.2"]),
    ("bus", "BUS_H on X4 and X3, revision D", ["X4.2", "X3.2"]),
    ("bus", "X2 的 GND", None),
]


class AliasLookup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = ask_lab.ROOT / "examples"
        cls.boards = {}
        cls.cases = CASES.copy()
        for name, _, current, old, _, options, *_ in ask_lab.SCENES:
            if name == "conflict":  # same pad tables, different readings
                continue
            prior = analysis.freeze(native.load(root / old))
            doc = analysis.report(native.load(root / current), prior, diagnose=True, **options)
            cls.boards[name] = doc, prior
            # Independent oracle, including duplicate nets and unreachable pads.
            for rev, pool in ((doc["name"], doc["pads"]), (prior["name"], prior["pins"])):
                by_ref = {}
                for key, pad in pool.items():
                    if pad["net"]:
                        by_ref.setdefault((pad["ref"], pad["net"]), []).append(key)
                for (ref, net), keys in by_ref.items():
                    for q in (f"{rev} 版 {ref} 的 {net}", f"{net} on {ref}, rev. {rev}"):
                        cls.cases.append((name, q, keys if len(keys) == 1 else None))

    def test_pads(self):
        for scene, text, expected in self.cases:
            doc, old = self.boards[scene]
            with self.subTest(q=text, scene=scene):
                try:
                    actual = lookup.mentioned(text, doc["pads"], networks=True, prior=old, current=doc["name"])
                except native.BoardError:
                    if expected is not None:
                        raise
                    continue
                self.assertEqual(actual, expected)

    def test_scope_and_multiple_contacts(self):
        doc, old = self.boards["ribbon"]
        for q, step in ((OLD, "W001"), (CURRENT, "P025")):
            self.assertEqual(lookup.requested(q, doc, prior=old), [step])
            card, = lookup.cards(doc, [step], None, None)
            self.assertEqual((card["result"], card["recorded"]), ("no-log", None))
        with self.assertRaises(native.BoardError):
            lookup.requested(OLD, doc)
        with self.assertRaises(native.BoardError):
            lookup.requested("K44 的 SYNC_P、SYNC_N 和 DATA 应通吗？", doc, prior=old)
        with self.assertRaises(native.BoardError):
            lookup.requested("K44、K33、K11 的 SYNC_P 应该通吗？", doc, prior=old)
        old_only = {"name": "Example-H", "pins": {"JK9.2": {"net": "LINK+"}}}
        self.assertEqual(lookup.mentioned("H 版 JK9 的 LINK+", {}, networks=True, prior=old_only,
                                          current="Example-J", include_removed=True), ["JK9.2"])
        with self.assertRaises(native.BoardError):
            lookup.mentioned("H 版 JK9 的 LINK+", {}, networks=True, prior=old_only, current="Example-J")

    def test_only_explicit_planned_pairs(self):
        doc, old = self.boards["ribbon"]
        for q, want in (
            *BOUND,
            ("K33.10 对 K44.11 和 K33.11 对 K44.10，现场两笔怎么记？",["P025","P022"]),
            ("K44.10 to K33.11, and k44.11 vs. k33.10",["P022","P025"]),
            ("K44.11 ↔ K33.10、K33.10 ↔ K44.10",["P025","W001"]),
            ("K33.10 和 K44.11 和 K33.11 和 K44.10",None),
            ("K33.10 对 K44.11，K33.11 对 K44.10 和 K11.1",None),
            ("K33.10 对 K44.11，K44.11 对 K33.10",None),
            ("K33.10 to K44.11 to K33.11 to K44.10",None),
            ("K33.10 对 K44.11，K33.10 对 K33.10",None),
            ("K33.10 对 K44.11，K11.10 对 K44.10",None),
        ):
            with self.subTest(q=q):
                if want:
                    self.assertEqual(lookup.requested(q,doc,prior=old),want)
                else:
                    with self.assertRaises(native.BoardError):
                        lookup.requested(q,doc,prior=old)

    def test_cli_distinguishes_drawings_and_readings(self):
        r = ask_lab.ROOT / "examples" / "ribbon-test"
        args = ("ask", r/"G.epcb2", "--base", r/"F.epcb2", "--isolation", 5,
                "--skip", "K11.6", "--skip", "K33.3", "--skip", "K44.7", "--json", "--question")
        result = json.loads(invoke(self, *args, OLD))
        pair, = result["designs"]
        self.assertEqual((pair["step"], pair["prior"]["expected"], pair["current"]["expected"]),
                         ("W001", "closed", "open"))
        self.assertEqual(result["detail"][0]["result"], "no-log")
        unscheduled = OLD.replace("K33", "K11")
        result = json.loads(invoke(self, *args, unscheduled))
        self.assertFalse(result["planned"])
        self.assertNotIn("recorded", result["evidence"])
        invoke(self, *args, unscheduled.replace("应该通吗", "实际测通了吗"), code=2)

    @unittest.skipUnless(NODE, "Node.js required for the offline page")
    def test_desk(self):
        html = ask_lab.build_ask().decode()
        payload, = re.findall(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)
        script, = re.findall(r"<script>(.*?)</script>", html, re.S)
        # Expose the private resolver only inside the in-memory test copy.
        script = script.replace("  change();", "  change(); globalThis.locate=q=>namedPads(q,false,true);"
                                "globalThis.readSteps=q=>related(q).map(row=>row.id);")
        keys = re.findall(r'\bid="([^"]+)"', html.split("<script")[0])
        setup = DOM + r"""
const $=id=>ids.get(id);
document.querySelectorAll=()=>[];
Element.prototype.addEventListener=function(name,fn){this["on"+name]=fn};
Object.defineProperty(Element.prototype,"textContent",{
  get(){return (this.text||"")+this.children.map(x=>x.textContent).join(" ")},
  set(s){this.text=String(s);this.children=[]}
});
""" + "for(const id of " + json.dumps(keys + ["data"]) + ")new Element().id=id;\n"
        setup += '$("data").textContent=' + json.dumps(payload) + ';\n$("scene").value="ribbon";\n'
        checks = "const cases=" + json.dumps(self.cases) + ",bound=" + json.dumps(BOUND) + ";\n" + r"""
const ask=q=>{$("question").value=q;$("go").onclick()};
for (const [i,id] of [[0,"W001"],[1,"P025"]]) {
  ask(cases[i][1]);assert.ok($("raw").textContent.includes("--step "+id));
  if (!i) assert.match($("answer").textContent,/基准 F · 应通.*当前 G · 应断/);
}
ask(cases[0][1].replace("K33","K11"));
assert.match($("raw").textContent,/--design-pair K44\.10 K11\.10/);
assert.doesNotMatch($("raw").textContent,/--step|记录填报/);
ask(cases[0][1].replace("K33","K11").replace("应该通吗","实际测通了吗"));
assert.equal($("raw").textContent,"");
assert.equal($("proof").hidden,true);
ask("K44、K33、K11 的 SYNC_P 应该通吗？");
assert.equal($("raw").textContent,"");
assert.match($("notice").textContent,/一对焊盘/);
assert.deepEqual(readSteps("K44.10 to K33.11, and k44.11 vs. k33.10"),["P022","P025"]);
assert.deepEqual(readSteps("K44.11 ↔ K33.10、K33.10 ↔ K44.10"),["P025","W001"]);
assert.throws(()=>readSteps("K33.10 对 K44.11，K44.11 对 K33.10"));
assert.throws(()=>readSteps("K33.10 to K44.11 to K33.11 to K44.10"));
assert.throws(()=>readSteps("K33.10 对 K44.11，K11.10 对 K44.10"));
for (const [q,expected] of bound) {
  if (expected===null) assert.throws(()=>readSteps(q),undefined,q);
  else assert.deepEqual(readSteps(q),expected,q);
}
for (const [scene,q,expected] of cases) {
  if ($("scene").value!==scene) {$("scene").value=scene;$("scene").onchange()}
  if (expected===null) assert.throws(()=>locate(q),/焊盘|版本|脚号|配对|网名/,q);
  else assert.deepEqual(locate(q),expected,q);
}
"""
        proc = subprocess.run([NODE, "-"], input=setup+script+"\n"+checks, encoding="utf-8",
                              capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
