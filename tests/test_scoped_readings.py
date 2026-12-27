"""A subset of checked readings is neither a plan count nor a new measurement."""
import unittest
from pinwitness import intent, lookup, native
from tests import test_transfer_desk as desk
from tests.test_ask_lab import NODE
from tools import practical


CASES = [
    ("P002 P004 P008","mismatch","P002","在 P002、P004 和 P008 的实测记录里，哪些读数与计划不符？"),
    ("P002 P004 P008","skip","P008","Of P002, P004 and P008 on this worksheet, which checks were skipped?"),
    ("P008 P011 P016","pending","P011","看一下 P008、P011、P016 三项的记录，哪几项仍空着？"),
    ("P001 P004","mismatch","","List only the mismatches in the recorded readings for P001 and P004."),
    ("P001 P002 P016 P017 W001","mismatch","P002","RC2 的第 2 脚这次测到的读数，哪几项与预期相反？"),
    ("P001 P002 P016 P017 W001","mismatch","P002","Which of the readings involving RC2.2 disagree with the expected result?"),
    ("P002 W002","mismatch","P002 W002","从回单里找出涉及 RM12.4 的哪些实测结果和计划对不上？"),
    ("P011 P016 P008 P018","skip","P016 P008","Show only skipped entries for P011, P016, P008 and P018 on this sheet."),
    ("P002 P004 W002","mismatch","P002 W002","P002、P004、W002 这几行填报中，哪些实测值与图纸不一致？"),
    ("P008 P011","","P008 P011","What did the log show for P008 and P011, skipped or blank?"),
    ("P011 W002","mismatch","W002","P002、P008，说错了，只在 P011、W002 里找测错的。"),
    ("P008 P011 W002","mismatch","W002","先查 P002，改口，只列 P008、P011、W002 中测错的步骤。"),
    ("P008 P011 W002","mismatch","W002","不看 P002 了，只在 P008、P011、W002 里找与预期不符的读数。"),
    ("P008 P011 W002","mismatch","W002","前面说 P002 是我口误，我要找 P008、P011 和 W002 里的错读数。"),
    ("P002 P008 P011","mismatch","P002","只看 P002、P008 和 P011，哪些实测和预期不符？"),
    ("P008 P011 W002","mismatch","W002","只查 P008、P011 和 W002，哪些填错了？"),
    ("P002 P011","mismatch","P002","P008, scratch that, find the incorrect readings for P002 and P011."),
    ("P002","","P002","只看 P002，记录和设计预期一致吗？"),
    ("P002","","P002","只看 P002，实测与预期相反吗？"),
    ("P002","","P002","Did the logged value of P002 agree with the expected reading?"),
    ("P002","","P002","把 P002 找出来，实际怎么填的，跟要求对得上吗？"),
    ("P001 P002","","P001 P002","列出 P001 和 P002 的读数，并说明它们是否相符。"),
    ("P002","","P002","Show the recorded reading at P002 and whether it matched the drawing."),
    ("P001 P002","","P001 P002","List the readings for P001 and P002, did they match the expected result?"),
]


class ScopedReadings(unittest.TestCase):
    def test_state_intersection_and_order(self):
        cases=[("relay","zh" if intent.HAN.search(q) else "en",q,"log") for *_,q in CASES]
        rows=list(desk.local_rows(cases,practical.BOARDS))
        for (scope,kind,want,q),(meta,reply) in zip(CASES,rows):
            with self.subTest(q=q):
                self.assertEqual((meta["exit"], reply.get("topic")),(0,"log"))
                self.assertEqual([r["id"] for r in reply.get("detail",[])],want.split())
                if not kind:
                    self.assertNotIn("logFilter",reply)
                    continue
                state=reply["logFilter"]
                self.assertEqual(state["within"],scope.split())
                self.assertEqual((state["state"],state["count"]),(kind,len(want.split())))
                self.assertTrue(all(r["result"]==kind for r in reply.get("detail",[])))
                self.assertIn(f"指定的 {len(scope.split())} 步中",reply["guide"][0])
        if NODE:
            self.assertEqual(desk.compare(self,cases,rows),len(cases))

    def test_invalid_request_is_not_an_empty_filter(self):
        for q in ("P998 和 P004 的记录里哪些读数与图纸不符？",
                  "Which of the readings at RC2.98 disagree with the plan?"):
            with self.subTest(q=q):
                meta,reply=next(desk.local_rows([("relay","en",q,"log")],practical.BOARDS))
                self.assertNotEqual(meta["exit"],0)
                self.assertFalse(reply.get("logFilter"))

    def test_excluding_a_row_is_not_asking_for_skips(self):
        prompts=[
            ("列出所有实测记录，跳过 P002",20,None),
            ("List all readings, skip P002",20,None),
            ("列出哪些记录与设计不符，略过 P002",1,"mismatch"),
            ("List skipped steps, excluding P008",1,"skip"),
        ]
        cases=[("relay","zh" if intent.HAN.search(q) else "en",q,"log") for q,_,_ in prompts]
        rows=list(desk.local_rows(cases,practical.BOARDS))
        for (q,n,kind),(meta,reply) in zip(prompts,rows):
            with self.subTest(q=q):
                self.assertEqual((meta["exit"],reply.get("topic")),(0,"log"))
                self.assertEqual(reply.get("logFilter",{}).get("state"),kind)
                self.assertEqual(len(reply["detail"]),n)
                selected=[r["id"] for r in reply["detail"]]
                self.assertNotIn("P002",selected)
                if kind:
                    self.assertEqual(selected,["P016" if kind=="skip" else "W002"])
        if NODE:
            self.assertEqual(desk.compare(self,cases,rows),len(cases))

    def test_not_skipped_includes_blanks_but_does_not_mean_passed(self):
        entries=[
            ("只看 P001、P002，哪些没有填错？","match",1,{"P001"}),
            ("Which of P008, P011, P016 and P018 were not skipped?","notSkipped",2,{"P011","P018"}),
            ("列出未跳过的测量项","notSkipped",19,None),
            ("List all blanks excluding skipped ones","pending",2,{"P011","P018"}),
            ("List all non-blank entries on this sheet","notBlank",19,None),
            ("Which entries on the worksheet weren't skipped and aren't blank?","measured",17,None),
            ("哪些记录既没跳过，也没留空？","measured",17,None),
            ("Show skipped entries but not blanks","skip",2,{"P008","P016"}),
            ("表格里哪些不是空白？","notBlank",19,None),
            ("Which entries were not marked as skipped?","notSkipped",19,None),
            ("List the rows that did not match the drawing","mismatch",2,{"P002","W002"}),
            ("Which entries didn't disagree with the plan?","match",15,None),
            ("Which entries were neither skipped nor left blank?","measured",17,None),
            ("List all readings except skipped and blank rows.","measured",17,None),
            ("只列实测值与预期一致的步骤。","match",15,None),
            ("列出测量表里所有填对的项目。","match",15,None),
            ("回单上哪些已填的读数和图纸吻合？","match",15,None),
            ("这份测量表里，哪些步骤已经填了通断值？","measured",17,None),
            ("只给我有实测值的记录，跳过和空白都不要。","measured",17,None),
            ("List the readings that matched the drawing.","match",15,None),
            ("Which recorded results agreed with the expected values?","match",15,None),
            ("Which entries in the test log actually have a measured value?","measured",17,None),
            ("Show only the correct readings for P001, P002 and P008.","match",1,{"P001"}),
            ("只查 P001、P002 和 P011，列出与设计相符的读数。","match",1,{"P001"}),
            ("Which of P001, P002 and P011 have a recorded open or closed result?","measured",2,{"P001","P002"}),
            ("List the measured values only, leaving out blanks and skips.","measured",17,None),
            ("请把 P001、P002 和 P011 中已测过的记录列出来。","measured",2,{"P001","P002"}),
            ("Show entries that are not consistent with the design.","mismatch",2,{"P002","W002"}),
            ("Which of P001 and P002 was recorded incorrectly?","mismatch",1,{"P002"}),
            ("哪些填报和设计不相符？","mismatch",2,{"P002","W002"}),
            ("只列出没测错的项。","match",15,None),
            ("把未测的先列出来，别把跳过算进去。","pending",2,{"P011","P018"}),
            ("把所有没填的列出来，不含跳过。","pending",2,{"P011","P018"}),
        ]
        cases=[("relay","zh" if intent.HAN.search(q) else "en",q,"log") for q,*_ in entries]
        rows=list(desk.local_rows(cases,practical.BOARDS))
        for (q,state,n,ids),(meta,reply) in zip(entries,rows):
            with self.subTest(q=q):
                self.assertEqual((meta["exit"],reply.get("topic")),(0,"log"))
                selection = reply["logFilter"]
                self.assertEqual((selection["state"],selection["count"]),(state,n))
                self.assertEqual(len(reply["detail"]),n)
                if ids:
                    self.assertEqual({r["id"] for r in reply["detail"]},ids)
                if state=="match":
                    self.assertTrue(all(r["expected"]==r["recorded"] for r in reply["detail"]))
                elif state=="measured":
                    self.assertTrue(all(r["recorded"] in ("open","closed") for r in reply["detail"]))
        if NODE:
            self.assertEqual(desk.compare(self,cases,rows),len(cases))

    def test_transition_is_not_an_unbounded_range(self):
        cases=[
            ("Going from P004 to W002, which contact can stay fixed?",["P004","W002"]),
            ("从 W002 到 P003 时两项有共用脚吗？",["W002","P003"]),
            ("从 P002 到 P004 有能固定一支表笔的位置吗？",["P002","P003","P004"]),
            ("Going from P004 to W002, list all readings.",None),
            ("P001 through W001 with a fixed contact",None),
            ("从 P001 到 W002 逐条查记录",None),
        ]
        for text,expected in cases:
            with self.subTest(text=text):
                if expected:
                    self.assertEqual(lookup.steps_in(text,{},[],limit=21),expected)
                else:
                    with self.assertRaises(native.BoardError):
                        lookup.steps_in(text,{},[],limit=21)
