"""Physical contacts in speech. No intent scores, recorded conversations or model calls."""
import json
import unittest

from pinwitness import analysis, desk, lookup, native
from pinwitness.__main__ import NAMES, VERDICT
from tests import test_ask_lab as ui
from tests.support import artificial, point


def frame(previous="Rack-L", current="Rack-T"):
    def drawing(name, swap):
        pads = []
        for y,ref in enumerate(("BX67","GN82","DY14")):
            for n in range(9,0,-1):
                if ref=="DY14" and n==5:
                    continue
                channel = {2:6,6:2}.get(n,n) if swap and ref=="BX67" else n
                pads.append(point(f"{ref}.{n}",f"COIL_{channel}",(n,y*5)))
        board = artificial(*pads)
        board.name = name
        return board
    base = analysis.freeze(drawing(previous,False))
    return analysis.report(drawing(current,True),base,skip=["BX67.5"]),base


def contacts(*indices):
    return [f"BX67.{n}" for n in indices]


# The fixture deliberately has a skipped contact and a different header
# with a missing number. Coverage must keep the former and reject the latter.
DIRECT = (
    ("BX67 的二到六号脚",contacts(2,3,4,5,6)),
    ("BX67.6 through BX67.3",contacts(6,5,4,3)),
    ("BX67.8, .2, .6, and .4",contacts(8,2,6,4)),
    ("#9 and #7 on bx67",contacts(9,7)),
    ("contacts numbered 5, 8 and 2 at BX67",contacts(5,8,2)),
    ("BX67: 7, 6, 2, and 1",contacts(7,6,2,1)),
    ("BX67 的一、三、七、六脚",contacts(1,3,7,6)),
    ("BX67 的2、4、6、8这四脚",contacts(2,4,6,8)),
    ("BX67 pin 4 to pin 8",contacts(4,8)),
)
PINS = DIRECT + (
    ("从底面数，BX67 的 6 至 3 脚各会用几次？",contacts(6,5,4,3)),
    ("BX67 排针第三脚到第六脚逐个列出来。",contacts(3,4,5,6)),
    ("BX67 的三脚至八脚都覆盖到了吗？",contacts(3,4,5,6,7,8)),
    ("BX67 的 1 到 8 号脚里，列所有双号脚。",contacts(2,4,6,8)),
    ("BX67 的一到六脚，除了第 5 脚。",contacts(1,2,3,4,6)),
    ("BX67.2 through BX67.6, except 4.",contacts(2,3,5,6)),
    ("BX67.6 — GN82.4",["BX67.6","GN82.4"]),
    ("Does BX67.4 to BX67.8 form a pair?",contacts(4,8)),
    ("For BX67 take contacts 1, 4 and also 8.",contacts(1,4,8)),
    ("Count visits to BX67.3? I take that back. Use GN82.8 instead.",["GN82.8"]),
    ("GN82.9 好下针吗？念错端子了，请只查 BX67.5。",contacts(5)),
    ("BX67 第 1、4 脚，数错格了，应该查第 2、6 脚。",contacts(2,6)),
    ("BX67.4? 我问的是同一插座的第六脚。",contacts(6)),
    ("BX67.1? Sorry, actually make that 7 and 8.",contacts(7,8)),
    ("GN82.7? I meant pin 5 on the same connector.",["GN82.5"]),
    ("GN82 pin 3. I meant the same pin number on BX67.",contacts(3)),
    ("GN82 第四脚，改查 BX67 的同号脚。",contacts(4)),
    ("BX67.9. Make that 6 through 4.",contacts(6,5,4)),
    ("BX67.6, 3 visits in all?",contacts(6)),
    ("On BX67 what about pads 1 and 4? Make that 6 and 8.",contacts(6,8)),
    ("GN82.2 — make that BX67.6. How many visits to that pad?",contacts(6)),
    ("BX67.3 and BX67.6. Drop the first one. Is the other accessible?",contacts(6)),
    ("BX67.3、BX67.6、BX67.9。去掉第二个。",contacts(3,9)),
    ("BX67 pins 4, 8 and 1. Leave out the last entry.",contacts(4,8)),
    ("BX67.3? Also GN82.4?",["BX67.3","GN82.4"]),
    ("BX67.3? Sorry, also check GN82.4.",["BX67.3","GN82.4"]),
    ("Can I read BX67.3? What about BX67.4?",contacts(3,4)),
    ("GN82.2? BX67.9?",["GN82.2","BX67.9"]),
    ("Check the rows numbered 5 and 6 on BX67",[]),
    ("BX67 第 2 脚已经碰过 6 次了吗？",contacts(2)),
)
CHANGES = (
    ("BX67 的二到六号脚，只有哪些脚换了网名？",contacts(2,6)),
    ("Which net assignments changed on BX67 pins 1 through 7? Omit pin 2.",contacts(6)),
    ("The terminal map lists BX67 in pin order. Compare positions 3 and 7 in L and T.",contacts(3,7)),
    ("Check the two BX67 entries numbered 1 and 6 on the L drawing and its replacement, T.",contacts(1,6)),
    ("For the L wiring diagram, show the two even pins 2 and 8 on BX67 beside T's pinout.",contacts(2,8)),
    ("Did either pin 2 or pin 7 change on BX67?",contacts(2,7)),
    ("Did either BX67.8 or BX67.6 get reassigned?",contacts(8,6)),
    ("Read GN82. Actually, we only need a revision check for BX67.4.",contacts(4)),
    ("Count pads on GN82. Hold on, the ticket is for BX67. Check contacts 4 and 9.",contacts(4,9)),
    ("Ignore GN82.7 and compare only BX67.2 across L and T.",contacts(2)),
    ("L 版和 T 版，BX67 的 2、4 脚换网了吗？读错了，我问的是第 3、6 脚。",contacts(3,6)),
    ("Which of BX67 pins 1 and 6 changed nets? Make that 2 and 9.",contacts(2)),
    ("On BX67 compare contacts 4 and 8. No, wrong header. On GN82 did either pad 7 or 9 change?",
     ["GN82.7","GN82.9"]),
    ("Old and new labels on BX67.2 and BX67.5 across L and T. Drop the second entry.",contacts(2)),
)
REVISIONS = (
    ("Compare BX67 contacts 2 to 5 in R17 and R24.",contacts(2,3,4,5)),
    ("从 R17 到 R24，BX67 的 2、4、6 脚哪些网名改过？",contacts(2,6)),
    ("R17 和 R24 两版，BX67 的 6 到 4 脚按编号列网名。",contacts(6,5,4)),
    ("In revision R17, what was the label of BX67.1? I meant pin 7.",contacts(7)),
    ("旧版 R17 和新版 R24 的 BX67 引脚 2 和 6 各叫啥？",contacts(2,6)),
)
BAD_VERSIONS = ("Compare BX67.4 in R17 and R88", "What is BX67.4 on old rev R24?",
                "Compare BX67.4 to new revision R17", "请看旧版 R24 的 BX67.3。")
ERRORS = (
    "BX67.2 and GN82.3. Sorry, I meant pin 5.",
    "BX67.2. Make that pin 6 or pin 7.",
    "BX67.4. I meant 7 or 8.",
    "BX67.6. Make that 3.5.",
    "BX67.2. I meant the transmit pin.",
    "BX67.3. I meant the same-numbered pad on DY99.",
    "DY14.5. I meant the same-numbered pad on BX67.",
    "GN82 的二、三脚，改查 BX67 的同号脚。",
    "Ignore BX67.3 and check only BX67.3.",
    "BX67.2 and 5 on GN82",
    "BX67.2, .4 and .7 on GN82",
    "查 BX67 第三脚，更正，可能是第五脚。",
    "BX67.2? Sorry, maybe GN82.8 instead.",
    "BX67.3 and BX67.7. Drop the third one.",
    "BX67.3 and BX67.7. Drop the second one. Use BX67.7.",
    "BX67.3 and GN82.4. Skip the first pin. Check BX67.5.",
    "BX67 pins 2 and 8, also 19",
    "BX67 pins 1, 3, 7.5",
    "BX67.2, .4, .79",
    "BX67.2 or 8",
    "Which is it, BX67.2 or BX67.4?",
    "Select either pin 3 or pin 4 on BX67.",
    "DY14 的 3 到 7 脚",
    "DY14 的 1 到 8 脚，只看偶数脚。",
    "BX67.2 through BX67.6 except 9.",
    "BX67 pins 2 through 7, omit pin 3 and pin 4.",
    "DY14.8 through DY14.4",
    "BX67.1 through GN82.5",
    "BX67 和 GN82 的 2、3 脚",
    "The three contacts 2 and 8 on BX67",
    "The two BX67 entries numbered 1, 5 and 9",
    "BX67 的2、4、6、8这三脚",
)
BAD_CHANGES = (
    "Did either pin 3 or pin 99 on BX67 change?",
    "Compare the two even pins 2 and 5 on BX67.",
    "List the odd pins 2 and 6 of BX67.",
    "Compare BX67.4 in L and Q.",
    "The Q wiring list mentions BX67.4. What changed on T?",
    "List contacts 1 through 5 on BX67 and GN82.",
)
REPEATED_PAIR = (
    "BX67.3 与 GN82.3 应该相连吗？我指的是两边各取第三脚。",
    "BX67 的 3 脚对 GN82 的 3 脚，我问的是两端都是 3 号针。",
    "Compare contact three on BX67 with contact 3 on GN82. I mean pin 3 on both ends.",
    "BX67.3 to GN82.3? I meant both tips on contact three.",
)
UNRESOLVED_PAIR = (
    "BX67.3 对 GN82.4，我问的是两端都是 3 号针。",
    "BX67.3 对 GN82.3 应该相连吗？我指的是两边各取第四脚。",
    "BX67.3 to GN82.3? I meant pin 3.",
    "BX67.3 and GN82.3. I meant pin 3 on both connectors or 6.",
    "BX67.3 and GN82.3. I meant both tips on pin 3 through 5.",
    "BX67.3, GN82.3 and DY14.3. I meant both ends at pin 3.",
)


def verified_step(doc):
    row, = [s for s in doc["plan"]["steps"] if {s["a"],s["b"]}=={"BX67.3","GN82.3"}]
    return row["id"]


class ContactLanguage(unittest.TestCase):
    def test_restatement_of_both_endpoints(self):
        doc,old = frame()
        for q in REPEATED_PAIR:
            with self.subTest(q=q):
                self.assertEqual(lookup.mentioned(q,doc["pads"],networks=True),["BX67.3","GN82.3"])
                self.assertEqual(lookup.requested(q,doc,prior=old),[verified_step(doc)])
        for q in UNRESOLVED_PAIR:
            with self.subTest(q=q),self.assertRaises(native.BoardError):
                lookup.requested(q,doc,prior=old)

    def test_scopes_and_rejections(self):
        doc,old = frame()
        pads = doc["pads"]
        for q,want in DIRECT:
            with self.subTest(direct=q):
                self.assertEqual(lookup.pin_expression(q,set(pads),pads),want)
        for q in ("What about BX67.2, .5 and .8?","BX67.2 through BX67.7, what changed?"):
            self.assertEqual(lookup.pin_expression(q,set(pads),pads),[])
        for q,want in PINS:
            with self.subTest(pins=q):
                self.assertEqual(lookup.mentioned(q,pads,networks=True,prior=old,current=doc["name"]),want)
        for q in ERRORS:
            with self.subTest(bad=q),self.assertRaises(native.BoardError):
                lookup.mentioned(q,pads,networks=True,prior=old,current=doc["name"])
        for q,want in CHANGES:
            with self.subTest(changes=q):
                self.assertEqual(lookup.change_pads(q,pads,old,doc["name"],doc["issues"]),want)
        for q in ERRORS+BAD_CHANGES:
            with self.subTest(reject=q),self.assertRaises(native.BoardError):
                lookup.change_pads(q,pads,old,doc["name"],doc["issues"])

    def test_revision_like_component(self):
        doc,old = frame("Rack-R17","Rack-R24")
        for q,want in REVISIONS:
            with self.subTest(changes=q):
                self.assertEqual(lookup.change_pads(q,doc["pads"],old,doc["name"],doc["issues"]),want)
        for q in BAD_VERSIONS:
            with self.subTest(q=q),self.assertRaises(native.BoardError):
                lookup.change_pads(q,doc["pads"],old,doc["name"])

    @unittest.skipUnless(ui.NODE,"Node.js required to run the generated offline desk")
    def test_offline(self):
        snapshots = [desk.snapshot(*frame(*labels),None,None,NAMES,VERDICT,name=name)
                     for name,labels in (("plain",()),("numbered",("Rack-R17","Rack-R24")))]
        html = desk.page(desk.data(snapshots,NAMES)).replace("  change();",
            "  change(); globalThis.bindPads=q=>namedPads(q,false,true); globalThis.byVersion=changePads;"
            " globalThis.pairSteps=q=>related(q).map(row=>row.id);")
        cases = json.dumps([PINS,CHANGES,ERRORS,BAD_CHANGES,REVISIONS,DIRECT,BAD_VERSIONS,
                            REPEATED_PAIR,UNRESOLVED_PAIR,verified_step(frame()[0])])
        ui.DeskTests.play(self,"const [pins,changes,bad,badChanges,rev,direct,badVersions,pairs,badPairs,row]="+cases+";\n"+r"""
for (const q of pairs) {
  assert.deepEqual(bindPads(q),["BX67.3","GN82.3"],q);
  assert.deepEqual(pairSteps(q),[row],q);
}
for (const q of badPairs) assert.throws(()=>pairSteps(q),/脚|位号|焊盘/,q);
for (const [q,want] of pins) assert.deepEqual(bindPads(q),want,q);
for (const [q,want] of changes) assert.deepEqual(byVersion(q),want,q);
for (const q of bad) assert.throws(()=>bindPads(q),/脚|位号|焊盘/,q);
for (const q of bad.concat(badChanges)) assert.throws(()=>byVersion(q),/脚|位号|焊盘|版本/,q);
for (const [q,want] of direct) {
  ask(q);
  assert.deepEqual([...$("raw").textContent.matchAll(/--pin (\S+)/g)].map(m=>m[1]),want,q);
}
scene("numbered");
for (const [q,want] of rev) assert.deepEqual(byVersion(q),want,q);
for (const q of badVersions) assert.throws(()=>byVersion(q),/版本/,q);
""",html=html)
