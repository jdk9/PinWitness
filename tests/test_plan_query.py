"""Address a plan by its own edges, independently of the topic and the log."""
import copy
import unittest
from unittest.mock import patch

from pinwitness import analysis, desk, lookup, native
from pinwitness.__main__ import NAMES, VERDICT
from tests.support import artificial, point
from tests.test_spoken_pins import NODE, run_js


def panel(old=False):
    # Four in a line, two positions interchanged at one end of a second
    # signal family, and two ground pads that share a connector.
    return artificial(
        point("HQ6.1", "PULSE", (0, 30)), point("VR2.1", "PULSE", (4, 30)),
        point("DF8.1", "PULSE", (8, 30)), point("TP5.1", "PULSE", (12, 30)),
        point("HQ6.2", "DRIVE_A", (0, 0)), point("HQ6.3", "DRIVE_B", (0, 9)),
        point("VR2.2", "DRIVE_A" if old else "DRIVE_B", (4, 9)),
        point("VR2.3", "DRIVE_B" if old else "DRIVE_A", (4, 0)),
        point("HQ6.4", "GND", (0, 1)), point("HQ6.5", "GND", (0, 2)),
        point("HQ6.6", "DATA", (0, 33)), point("VR2.6", "DATA", (4, 33)))


CASES = (
    ("PULSE 的同网检查清单", ["P005", "P006", "P007"]),
    ("Which three checks are between pulse pads?", ["P005", "P006", "P007"]),
    ("Which two checks are between pulse pads?", None),
    ("Which checks are between absent pads?", None),
    ("Which pins on HQ6 and VR2 make up the continuity check for PULSE?", ["P007"]),
    ("Which pads on HQ6 and TP5 make up the continuity check for PULSE?", None),
    ("Show the continuity check for PULSE between HQ6 and VR2", ["P007"]),
    ("PULSE 的同网检查，触点分别在 HQ6 和 VR2", ["P007"]),
    ("从 HQ6 到 TP5，PULSE 的同网检查按顺序依次列出", ["P007", "P006", "P005"]),
    ("List the continuity checks for pulse in order from TP5 to VR2", ["P005", "P006"]),
    ("从 HQ6 到 TP5，PULSE 的同网检查", None),
    ("The PULSE check from HQ6 to TP5", None),
    ("PULSE 从 HQ6 到 VR2 的连通性", ["P007"]),
    ("PULSE 从 HQ6 到 VR2 的连通性，另查 HQ6.999", None),
    ("以 VR2 为一端的 PULSE 导通步骤各记了什么", ["P006", "P007"]),
    ("PULSE 上 VR2 分别对 HQ6 和 DF8 的两项", ["P007", "P006"]),
    ("PULSE: VR2 to both DF8 and HQ6", ["P006", "P007"]),
    ("PULSE 上 VR2 分别对 HQ6 和 TP5 的两项", None),
    ("PULSE 上 VR2 分别对 HQ6 和 HQ6 的两项", None),
    ("PULSE 上 VR2 分别对 HQ6 和 ZZ70 的两项", None),
    ("PULSE 和 DATA 上 VR2 分别对 HQ6 和 DF8 的两项", None),
    ("PULSE 和 DATA 的同网检查", None),
    ("pulse check from DF8 to VR2 and the data check from VR2 to HQ6", ["P006", "P001"]),
    ("pulse check from DF8 to VR2 and the data check from VR2 to XX9", None),
    ("pulse check from DF8 to VR2 or the data check from VR2 to HQ6", None),
    ("pulse check from DF8 to VR2 and the data check from VR2 to HQ6, W909", None),
    ("pulse check from DF8 to VR2 and the data check from VR2 to HQ6, HQ6.99", None),
    ("HQ6 和 VR2 的两组同号脚，3 对 3、2 对 2", ["W002", "W001"]),
    ("HQ6 和 VR2 的两组同号脚，3 对 2、2 对 3", None),
    ("HQ6 和 VR2 的两组同号脚，3 对 3、9 对 9", None),
    ("HQ6 和 VR2 的两组同号脚，3 对 3", None),
    ("HQ6 和 VR2 的同号脚，3 对 3、3 对 3", None),
    ("Read each same-numbered pair of drive contacts on VR2 and HQ6", ["W001", "W002"]),
    ("Read each same-numbered pair of data contacts on VR2 and HQ6", None),
    ("Read each same-numbered pair of drive contacts on VR2 and TP5", None),
    ("两端均为第 3 脚的那条补测", ["W002"]),
    ("两边都在 1 号脚的那条补测", None),
    ("Supplemental check using pin two on both ends", ["W001"]),
    ("HQ6 上 B 路驱动对地", ["P010"]),
    ("HQ6 上 C 路驱动对地", None),
    ("VR2 上 B 路驱动对地", None),
    ("PULSE 和 DATA 隔离的步骤", ["P009"]),
    ("PULSE-to-DATA isolation test at HQ6", ["P009"]),
    ("PULSE-to-DATA isolation test at DF8", None),
    ("PULSE-to-PULSE isolation test at HQ6", None),
    ("PULSE-to-UNKNOWN isolation test at HQ6", None),
    ("DRIVE_A-to-DRIVE_B isolation check at HQ6", ["P011"]),
    ("All isolation checks including the extra rows, DRIVE_A-to-DRIVE_B isolation", ["P011", "W001", "W002"]),
    ("The two checks between HQ6.2 and the pads on VR2", ["P002", "W001"]),
    ("Each check between pin 2 of HQ6 and the pads on VR2", ["P002", "W001"]),
    ("Each VR2-to-HQ6 check involving HQ6 pin 3", ["P003", "W002"]),
    ("Each VR2-to-DF8 check involving HQ6 pin 3", None),
    ("Each VR2-to-HQ6 check involving HQ6 pin 99", None),
    ("Each check between HQ6.2 and the pads on VR2, and HQ6.6", None),
    ("HQ6 第 2 脚，跟 VR2 的 2 脚、3 脚配对", ["W001", "P002"]),
    ("HQ6 第 2 脚，跟 VR2 的 2 脚、99 脚配对", None),
    ("HQ6 pin 3 to the two DRIVE pads on VR2", ["P003", "W002"]),
    ("HQ6 pin 1 to the two DRIVE pads on VR2", None),
    ("HQ6 pin 3 to the two FAKE pads on VR2", None),
    ("Between HQ6's two grounds", ["P004"]),
    ("Between HQ6's two grounds and VR2.2", None),
    ("Between VR2's two grounds", None),
    ("Which pin is common to the first two P steps?", ["P001", "P002"]),
    ("First two W rows", ["W001", "W002"]),
    ("First three W rows", None),
    ("前两项 P 组检查", ["P001", "P002"]),
    ("First two P steps except HQ6.6", None),
    ("First two P steps except P002", None),
    ("First two P steps and W001", ["P001", "P002", "W001"]),
    ("First two P steps and first two W steps", ["P001", "P002", "W001", "W002"]),
    ("First two P steps and W808", None),
    ("First two P steps and P002", None),
    ("First two P steps through the third", None),
    ("First 99999999999999999999999 P steps", None),
    ("First 0 P steps", None),
    ("First 999 P steps and P001", None),
    ("The check from HQ6 to VR2", None),
    ("The check between PULSE pads", None),
    ("Each check between HQ6.2 and the pads on VR2 or HQ6.6", None),
    ("HQ6 和 VR2 的同号脚", None),
    ("all checks between pulse pads and unknown pads", None),
    ("all checks between pulse pads that involve a single connector", None),
    ("missing and pulse check from DF8 to VR2", None),
    ("unknown 和 PULSE 的同网检查", None),
    ("PULSE 的同网检查，只有前两步", None),
    ("PULSE 的同网检查和 W001", None),
    ("PULSE 的同网检查，pin twenty", None),
    ("PULSE 的同网检查，the eleventh pad", None),
    ("PULSE 的同网检查还要查某个脚", None),
    ("DRIVE_A and DRIVE_B isolation, supplemental only", ["W001", "W002"]),
    ("PULSE 与 DATA 隔离，额外补测", None),
)


class PlanQuery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prior = analysis.freeze(panel(True))
        cls.doc = analysis.report(panel(), cls.prior, diagnose=True, isolation=-1)

    def test_plan_rows(self):
        for question, expected in CASES:
            with self.subTest(q=question):
                if expected is None:
                    with self.assertRaises(native.BoardError):
                        lookup.requested(question, self.doc, prior=self.prior)
                else:
                    self.assertEqual(lookup.requested(question, self.doc, prior=self.prior), expected)

    def test_no_substitution_for_missing_or_ambiguous_edges(self):
        doc = copy.deepcopy(self.doc)
        rows = doc["plan"]["steps"]
        rows[:] = [r for r in rows if r["id"] not in ("P006", "W002")]
        for question in ("从 HQ6 到 TP5，逐段查 PULSE 的同网检查", "HQ6 pin 3 to the two DRIVE pads on VR2",
                         "each same-numbered pair of drive pins on HQ6 and VR2"):
            with self.subTest(q=question), self.assertRaises(native.BoardError):
                lookup.requested(question, doc, prior=self.prior)
        rows.append(dict(rows[0], id="P800"))
        with self.assertRaises(native.BoardError):
            lookup.requested("data check from HQ6 to VR2", doc)

    def test_ambiguity_on_board_includes_excluded_pads(self):
        for key, net, question in (
                ("VR2.7", "PULSE", "pulse check from DF8 to VR2"),
                ("VR2.7", "DRIVE_C", "HQ6 pin 3 to the two DRIVE pads on VR2"),
                ("VR2.7", "DRIVE", "HQ6 pin 3 to the two DRIVE pads on VR2"),
                ("VR2.7", "DRIVE_A", "HQ6 pin 3 to the two DRIVE pads on VR2"),
                ("VR2.7", "pulse", "pulse check from DF8 to VR2"),
                ("HQ6.7", "AGND", "Between HQ6's two grounds")):
            doc = copy.deepcopy(self.doc)
            doc["pads"][key] = dict(net=net)
            with self.subTest(q=question), self.assertRaises(native.BoardError):
                lookup.requested(question, doc)

    @unittest.skipUnless(NODE, "Node.js required for the offline resolver")
    def test_offline_agrees(self):
        board = desk.snapshot(self.doc, self.prior, None, None, NAMES, VERDICT, name="forward")
        page = desk.page(desk.data([board], NAMES)).encode()
        with patch("tools.ask_lab.build_ask", return_value=page):
            run_js([("forward", "steps", q, expected) for q, expected in CASES])
