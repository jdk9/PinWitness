"""Independent side, net, log and display checks on the synthetic bus example."""
import json
import unittest

from pinwitness import lookup, native
from tests.support import Workspace
from tests.test_desk import invoke
from tools import ask_lab, bus_fixture as fixture


class BusTest(Workspace):
    def setUp(self):
        super().setUp()
        d = fixture.HOME
        self.args = ("ask", d/"E.epcb2", "--base", d/"D.epcb2", "--face", "bottom",
                     "--skip", "X2.5", "--skip", "X1.7", "--isolation", 4,
                     "--log", d/"readings.json", "--json")

    def test_serialized_maps_are_reproducible(self):
        for rev in "DE":
            p = fixture.HOME/(rev+".epcb2")
            self.assertEqual(p.read_bytes(), fixture.sample(rev))
            parts = native.load(p).pads
            self.assertEqual(len(parts), 28)
            self.assertEqual(parts["X4.2"].net, "BUS_H" if rev=="D" else "BUS_L")
            self.assertEqual(parts["X4.3"].net, "BUS_L" if rev=="D" else "BUS_H")
            self.assertEqual(parts["X4.2"].evidence["mapping"], 45)
            self.assertEqual(parts["X4.3"].evidence["mapping"], 46)
            self.assertEqual({k for k,pad in parts.items() if pad.face=="top"},
                             {"X1.6","X2.6","X3.6","X4.6"})

    def test_every_access_reason_and_duplicate_net(self):
        board = ask_lab.data()["scenes"]["bus"]
        self.assertEqual(len(board["cards"]), 22)
        self.assertEqual([p["key"] for p in board["facts"].values() if p["excluded"]],
                         ["X1.7","X2.5"])
        self.assertEqual(board["facts"]["X1.5"]["access"],"unassigned")
        self.assertEqual(board["facts"]["X2.1"]["onFace"],"both")
        self.assertEqual(board["scope"]["unreachable"],["WAKE"])
        self.assertEqual(board["scope"]["additional"],[])
        view=json.loads(invoke(self,*self.args,"--topic","coverage","--explain"))
        self.assertEqual(view["accessGroups"],dict(excluded=["X1.7","X2.5"],
            wrongFace=["X1.6","X2.6","X3.6","X4.6"],unassigned=["X1.5"]))
        self.assertEqual([board["scope"][k] for k in ("reachable","possible","planned","missing")],
                         [10,15,4,11])
        invoke(self,*self.args,"--question","X2@GND",code=2)
        for text in ("X2@AUX", "X2 的 AUX 脚"):
            item, = json.loads(invoke(self,*self.args,"--question",text))["evidence"]
            self.assertEqual(item, board["facts"]["X2.5"])
            self.assertIn("--skip", lookup.access_text(item))
        item, = json.loads(invoke(self,*self.args,"--question","X2@AUX 被排除了吗？"))["pins"]
        self.assertEqual(item["key"],"X2.5")

    def test_complete_is_not_passed(self):
        answer = json.loads(invoke(self,*self.args,"--question","看一下 P004 和 W002 记录跟预期相符吗"))
        self.assertEqual(answer["topic"], "log")
        self.assertEqual(answer["progress"], dict(total=22,tested=22,matched=20,skipped=[],blank=[]))
        self.assertEqual(answer["evidence"]["failed"], ["P004","W002"])
        self.assertNotIn("conflicts", answer["evidence"])
        self.assertEqual([(c["id"],c["expected"],c["recorded"]) for c in answer["detail"]],
                         [("P004","closed","open"),("W002","open","closed")])
        probe = json.loads(invoke(self,*self.args,"--step","W2","--step","P4"))
        self.assertEqual(probe["joint"]["fixed"],"X4.3")
