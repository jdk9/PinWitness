"""Positions in CLI replies and the offline desk refer to the same drawing rows."""
import json
import unittest

from pinwitness import placement
from tests import test_ask_lab as desk
from tests.test_desk import AB, invoke
from tools import ask_lab


class PositionCLI(unittest.TestCase):
    def ask(self, *args):
        return json.loads(invoke(self,"ask",*AB,*args,"--json"))

    def test_coordinates_are_opt_in_for_machine_output(self):
        base=self.ask("--pin","J5.3")
        with_xy=self.ask("--pin","J5.3","--xy")
        self.assertEqual(with_xy.pop("positionNote"),placement.NOTE)
        row,=with_xy.pop("positions")
        self.assertEqual(with_xy,base)
        self.assertEqual(row["key"],"J5.3")
        self.assertEqual([row[k]["net"] for k in ("prior","current")],["SDA","SCL"])
        self.assertEqual(row["delta"]["distance"],0)
        self.assertEqual(row,ask_lab.data()["scenes"]["forward"]["positions"]["J5.3"])

    def test_two_steps_share_one_physical_centre(self):
        reply=self.ask("--step","P012","--step","W001","--xy")
        rows=reply["positions"]
        self.assertEqual({p["key"]for p in rows},{"J5.3","J4.4","J4.3"})
        self.assertEqual(len(rows),3)
        self.assertTrue(all(r["current"]["evidence"]["mapping"]>0 for r in rows))
        text=invoke(self,"ask",*AB,"--step","P012","--xy")
        self.assertIn("未自动对齐",text)
        self.assertIn("45.72",text)

    def test_design_only_and_access_even_without_a_log(self):
        for flags in (("--design-pair","J5.3","J4.3"),("--question","J5.3 和 J4.3")):
            with self.subTest(flags=flags):
                reply=self.ask(*flags,"--xy")
                self.assertEqual({p["key"]for p in reply["positions"]},{"J4.3","J5.3"})

    def test_never_broaden_to_other_pads(self):
        for flags in (("--topic","coverage"),("--net-pair","SDA","SCL"),("--pin","J99.4")):
            self.assertEqual(invoke(self,"ask",*AB,*flags,"--xy","--json",code=2),"")
        reply=json.loads(invoke(self,"ask",*AB,"--xy","--json","--question",
                                "板子正在通电，P012 的两端坐标在哪里？",code=2))
        self.assertEqual(reply["topic"],"other")
        self.assertNotIn("positions",reply)

    @unittest.skipUnless(desk.NODE,"Optional script check requires Node.js")
    def test_tab_switch_and_rejection_remove_coordinates(self):
        desk.DeskTests.play(self,r"""
const loc=()=>$("answer").children.find(x=>x.className==="locator");
ask("J5.3");
assert.equal(loc().open,true);
assert.match(loc().textContent,/SDA.*45\.72.*SCL.*45\.72.*未自动对齐/s);
assert.match($("raw").textContent,/J5\.3 · 设计坐标/);
ask("P012");
const tabs=loc().children[1].children;
assert.equal(tabs.length,2);
tabs[1].onclick();
assert.equal(tabs[0]["aria-pressed"],"false");
assert.equal(tabs[1]["aria-pressed"],"true");
assert.match(loc().children[2].textContent,/焊盘行.*映射行/);
ask("电池还插着，W001 怎么量？");
assert.equal(loc(),undefined);
assert.equal($("raw").textContent,"");
scene("serial");
ask("CN2.4");
assert.ok(loc().textContent.includes("CN2.4"));
assert.ok(!loc().textContent.includes("J5.3"));
""")
