"""Physical-pad comparisons, independent of intent prediction or measured rows."""
import json
import unittest

from pinwitness import analysis, desk, lookup, native
from pinwitness.__main__ import NAMES, VERDICT
from tests import test_ask_lab as ui
from tests.support import artificial, point
from tests.test_desk import AB, invoke


def fixture():
    before = ("GND", "LATCH", "WARN_N", "ENABLE", "ENC2_A", "ENC2_B", "OUT")
    after = ("GND", "WARN_N", "LATCH", "ENABLE", "ENC2_B", "ENC2_A", "OUT")
    def board(name, changed):
        pads = []
        for off, ref in enumerate(("HZ8", "HZ12", "XB7")):
            labels = after if changed and ref!="HZ8" else before
            # A displaced connector with identical labels is not a net change.
            for n in reversed(range(1,len(labels)+1)):
                pads.append(point(f"{ref}.{n}",labels[n-1],(n,off*10+int(changed and ref=="HZ8"))))
        sample = artificial(*pads)
        sample.name = name
        return sample
    baseline = analysis.freeze(board("Fixture-L",False))
    return analysis.report(board("Fixture-N",True),baseline,skip=["HZ12.3"]), baseline


CHANGES = ["HZ12.2","HZ12.3","HZ12.5","HZ12.6"]
QUESTIONS = (
    ("For each HZ12 pin from 1 through 3, what changed in its assignment, if anything?",
     ["HZ12.1","HZ12.2","HZ12.3"]),
    ("Which HZ12 pins switched nets between revision L and revision N?",CHANGES),
    ("HZ12 上第 1 至第 4 脚中，哪两根线的脚位互换了？",CHANGES[:2]),
    ("Which HZ12 contacts swapped assignments?",CHANGES),
    ("HZ8 和 HZ12 这两个接头，哪些脚的接法和旧图不同？", CHANGES),
    ("Which contacts on HZ8 got reassigned?", []),
    ("HZ8 上哪些脚改了网名？", []),
    ("HZ12 上 1 到 4 号脚里，哪几只改接了？",CHANGES[:2]),
    ("在 HZ12 上第六至第二脚之间，只给我改动的网名。",list(reversed(CHANGES))),
    ("Which of pins 2 through 5 at HZ12 changed nets?",CHANGES[:3]),
    ("Compare pads four thru two on HZ12 including unchanged ones.",["HZ12.4","HZ12.3","HZ12.2"]),
    ("Which pins changed nets? Check pins 1-4 on both HZ8 and HZ12.",CHANGES[:2]),
    ("HZ12 上只看偶数脚，哪几个换了网？",["HZ12.2","HZ12.6"]),
    ("Which odd-numbered contacts on HZ12 changed assignments?",["HZ12.3","HZ12.5"]),
    ("HZ12 的 2 到 5 号脚里，只报改动的奇数脚。",["HZ12.3","HZ12.5"]),
    ("Which HZ12 pins kept the same net?", ["HZ12.1","HZ12.4","HZ12.7"]),
    ("HZ12 的哪些脚没换网？", ["HZ12.1","HZ12.4","HZ12.7"]),
    ("Give both net names for pin 3 labels on HZ8 and HZ12, even if unchanged.",["HZ8.3","HZ12.3"]),
    ("Compare HZ12.2 and HZ8.2 including unchanged pins.",["HZ12.2","HZ8.2"]),
    ("Which of HZ12.2 and HZ8.2 changed nets?",["HZ12.2"]),
    ("HZ12 的 2、4 脚，原来和现在的网名都写上，没变的也保留。",["HZ12.2","HZ12.4"]),
    ("Did HZ8.3 change nets?",["HZ8.3"]),
    ("At HZ12 find the pad that now carries WARN_N and follow the same physical pad back to L.",["HZ12.2"]),
    ("For HZ12 in Fixture-N, which contact carried WARN_N on Fixture-L, even if WARN_N moved?",["HZ12.3"]),
    ("On rev L, locate the LATCH pads on HZ8 and HZ12. Follow those same physical pads to rev N.",
     ["HZ8.2","HZ12.2"]),
    ("In revision N, find the LATCH pads at HZ8 and HZ12. Compare those same physical pads in revision L.",
     ["HZ8.2","HZ12.3"]),
    ("HZ12 原先接 LATCH 的那一脚，目前是什么网？",["HZ12.2"]),
    ("HZ12 现在接 LATCH 的那一脚，旧版是什么网？",["HZ12.3"]),
    ("Which HZ12 pin carried LATCH in L, and which carries it in N?",["HZ12.2","HZ12.3"]),
    ("HZ8、HZ12 的编码器 A、B 相里哪些脚改了网名？",CHANGES[2:]),
    ("Which encoder channels A and B pins on HZ12 changed nets?",CHANGES[2:]),
    ("Which of HZ12.1 through HZ12.5 changed nets?",CHANGES[:3]),
    ("Which HZ12 pins between 1 and 5 inclusive changed nets?",CHANGES[:3]),
    ("HZ12 脚号从一到五，哪些接法不一样？",CHANGES[:3]),
    ("Show the net labels for HZ12.1 and HZ12.2. Don't show unchanged ones.",["HZ12.2"]),
    ("Which HZ12 pins changed nets? Do not include unchanged ones.",CHANGES),
    ("HZ12 上除了 2 脚，哪些换网了？",CHANGES[1:]),
    ("Which HZ12 contacts changed nets apart from HZ12.2?",CHANGES[1:]),
    ("Which pads in range 2 to 5 on HZ12 changed? Omit pin 3.",["HZ12.2","HZ12.5"]),
    ("Which HZ12 pin carried LATCH in L? Which carries it in N?",["HZ12.2","HZ12.3"]),
    ("For the revision report, what were the old and new labels on HZ12.2 and HZ8.2?",
     ["HZ12.2","HZ8.2"]),
    ("HZ8、HZ12 两端第 2 脚各自有没有改接别的网？",["HZ8.2","HZ12.2"]),
    ("What changed in the HZ12 pinout between the two CAD drawings?",CHANGES),
    ("How far did HZ8.4 shift in X and Y?",["HZ8.4"]),
    ("Which HZ8 pads moved?", [f"HZ8.{i}" for i in range(1,8)]),
    ("Find the LATCH pin on N at HZ12. Give the net L had on that physical pin.",["HZ12.3"]),
    ("Was the previous cable compatible?",None),
)

ERRORS = (
    "Which contacts on HZ12 and ZZ9 got reassigned?",
    "How did HZ12.88 and HZ8.2 change?",
    "Compared to rev Z, which HZ12 pins changed nets?",
    "Which HZ12 pads changed from rev L through rev Q?",
    "Which HZ12 pins changed nets in range 2 through 87? Use pins 2 through 87 on HZ12.",
    "HZ12 里第 2 至第 88 号脚哪些网名变了？",
    "Compare pins 4 through 2 on HZ12 and pin 88.",
    "Which of pins 2 through 4 or 5 on HZ12 changed nets?",
    "Which of pins 2 through 4.3 on HZ12 changed nets?",
    "Check pins 2 through 5 on HZ8 and HZ12.",
    "HZ8 和 HZ12 的 2、5 脚，哪些改了网名？",
    "Which MISSING_NET pins on HZ12 changed nets?",
    "Which pin on HZ12 used to carry BAD_LABEL?",
    "Compare the LATCH contact at HZ12 on rev L and rev N.",
    "Compare the LATCH and MISSING_NET contacts on HZ12 in rev L.",
    "Find HZ12 LATCH in old rev N. Follow the same physical pin to L.",
    "Find LATCH on rev N at HZ12 and also HZ12.81.",
    "HZ12 奇数脚还是偶数脚，哪些改接了？",
    "HZ12 上只报改动的脚，没变的也保留。",
    "Locate LATCH on rev L and rev N at HZ12.",
    "Locate LATCH on rev L or rev N at HZ12.",
    "Which HZ12 pad now carries LATCH on rev L? Follow the same pad to N.",
    "On L pick out LATCH and bogus at HZ12. Follow those same physical pads to N.",
    "How did HZ12.2 change in X and Y?",
    "Which HZ12 pins changed nets except for pin 93?",
    "Which of HZ12.1 through HZ8.5 changed nets?",
    "Which pins at HZ12 changed nets, excluding pin 3 and pin 4?",
    "Compare pin 2 and pin 5 between revisions L and N.",
    "HZ12 的 LATCH 脚改版前后网名怎么变？",
    "HZ12 上哪些温度脚改了网名？",
)


class ChangeScope(unittest.TestCase):
    def setUp(self):
        self.doc,self.old = fixture()

    def select(self, q):
        return lookup.change_pads(q,self.doc["pads"],self.old,self.doc["name"],self.doc["issues"])

    def test_bilingual_filters(self):
        for q,expected in QUESTIONS:
            with self.subTest(q=q):
                self.assertEqual(self.select(q),expected)

    def test_one_way_changes_are_not_swaps(self):
        self.doc["pads"]["HZ12.7"]["net"]="CHARGE"
        self.doc["issues"].append(dict(key="HZ12.7",kind="rerouted"))
        self.assertEqual(self.select("Which HZ12 pins changed nets?"),CHANGES+["HZ12.7"])
        self.assertEqual(self.select("Which HZ12 pins swapped nets?"),CHANGES)

    def test_unknown_and_ambiguous_inputs(self):
        for q in ERRORS:
            with self.subTest(q=q), self.assertRaises(native.BoardError):
                self.select(q)

    def test_lock_holes_duplicates_and_non_numeric_positions(self):
        self.old["refs"]=["HZ12"]
        with self.assertRaises(native.BoardError):
            self.select("Which HZ8 pads changed nets?")
        self.old["refs"]=[]
        del self.old["pins"]["HZ12.3"],self.doc["pads"]["HZ12.3"]
        with self.assertRaises(native.BoardError):
            self.select("Which of pins 2 through 5 on HZ12 changed nets?")
        self.old["pins"]["HZ12.7"]["net"]="LATCH"
        with self.assertRaises(native.BoardError):
            self.select("Which HZ12 pad carried LATCH in L? Follow that physical pad to N.")
        self.doc["pads"]["HZ12.A2"]={"net":"ENC2_A"}
        for q in ("Which odd pins on HZ12 changed nets?", "HZ12 上哪些编码器 A、B 相焊盘换网了？"):
            with self.assertRaises(native.BoardError):
                self.select(q)

    def test_cli_shows_only_selected_pins_but_keeps_the_json_audit_record(self):
        full=json.loads(invoke(self,"ask",*AB,"--topic","changes","--json"))
        for q,want in (("Which pins on J4 changed nets since revision A?",[]),
                       ("J4 上哪些脚换了网？",[]),
                       ("J5 的 3 脚，换版前后分别接什么网？",["J5.3"])):
            with self.subTest(q=q):
                args=("ask",*AB,"--question",q)
                view=json.loads(invoke(self,*args,"--json"))
                self.assertEqual([p["key"] for p in view["pins"]],want)
                for key in ("text","evidence","board","plan","status"):
                    self.assertEqual(view[key],full[key])
                text=invoke(self,*args)
                self.assertNotIn("J5.4",text)
                if not want:
                    self.assertIn("限定范围",text)
                    self.assertNotIn("J5.3",text)

    @unittest.skipUnless(ui.NODE, "Node.js required to test the offline desk")
    def test_same_answers_in_an_offline_snapshot(self):
        snap=desk.snapshot(self.doc,self.old,None,None,NAMES,VERDICT)
        html=desk.page(desk.data([snap],NAMES))
        html=html.replace("  change();","  change(); globalThis.selectChanges=changePads;")
        ui.DeskTests.play(self,"const cases="+json.dumps(QUESTIONS)+",bad="+json.dumps(ERRORS)+";\n"+r"""
for (const [q,want] of cases) assert.deepEqual(selectChanges(q),want,q);
for (const q of bad) assert.throws(()=>selectChanges(q),/位号|网名|版本|脚|焊盘/,q);
ask("Which pins on HZ8 changed nets since revision L?");
assert.match($("headline").textContent,/限定范围/);
assert.doesNotMatch($("raw").textContent,/HZ12|XB7|--pin/);
assert.doesNotMatch($("answer").textContent,/HZ12|XB7/);
$("answer").children.find(n=>n.textContent==="查看完整比较").onclick();
assert.match($("raw").textContent,/HZ12/);
ask("HZ12 上哪些脚换了网？");
assert.match($("answer").textContent,/HZ12\.3/);
assert.doesNotMatch($("answer").textContent,/HZ8|XB7/);
assert.doesNotMatch($("raw").textContent,/HZ8|XB7/);
""",html=html)
