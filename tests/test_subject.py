"""Corrections and references are syntactic. Targets must still exist on the panel."""
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from pinwitness import analysis, desk, lookup, native, subject
from pinwitness.__main__ import NAMES, VERDICT
from tests import test_ask_lab
from tests.support import ROOT
from tests.test_check_selection import panel
from tests.test_spoken_pins import NODE, run_js


CASES = (
    ("pins", "DT5第七脚说错了，是第九脚", ["DT5.9"]),
    ("pins", "MC8 pin 2. Corrected to pin 3.", ["MC8.3"]),
    ("pins", "ＭＣ８ 的 ３ 脚写错了，应该是 ２ 脚", ["MC8.2"]),
    ("pins", "MC8 pin 3 was a typo. I meant pin 2", ["MC8.2"]),
    ("pins", "此前提到 DT5。只论 MC8，二脚和三脚呢？", ["MC8.2", "MC8.3"]),
    ("pins", "上次是 DT5.9，这回请看 MC8.2 和 XN2.4", ["MC8.2", "XN2.4"]),
    ("pins", "On the map: MC8 and XN2. For the XN2 end alone, is pin 9 accessible?", ["XN2.9"]),
    ("pins", "I copied MC8 pin 2 by mistake. Check pin 9 of DT5 and pin 4 of XN2.", ["DT5.9", "XN2.4"]),
    ("pins", "DT5 pin nine was marked. Two positions back from there, is pin seven used?", ["DT5.7"]),
    ("pins", "抄的是 MC8第3脚和DT5第7脚。只核对前者", ["MC8.3"]),
    ("pins", "XN2.9 与 MC8.2，只查后者", ["MC8.2"]),
    ("pins", "pin 9 on DT5 and pin 4 on XN2. What net does the former carry?", ["DT5.9"]),
    ("pins", "MC8 pin 3 and DT5 pin 7. Focus on the latter.", ["DT5.7"]),
    ("pins", "DT5 的七、九脚里，只核对后者", ["DT5.9"]),
    ("pins", "Pins 2 and 3 on MC8. Check the former.", ["MC8.2"]),
    ("pins", "On XN2, pins 4 and 9. What does the latter carry?", ["XN2.9"]),
    ("pins", "MC8.3、MC8.2，前者和后者按顺序列", ["MC8.3", "MC8.2"]),
    ("pins", "MC8.2 和 XN2.4，后者跟 DT5.9", ["XN2.4", "DT5.9"]),
    ("steps", "交班记了 P1，我要复核的却是 P3。实测是多少？", ["P003"]),
    ("steps", "P1 和 W1，只看后者", ["W001"]),
    ("steps", "P2 和 P3，我只查前者和 P4", ["P002", "P004"]),
    ("steps", "P1 and P2. I only need the latter and P4.", ["P002", "P004"]),
    ("steps", "P5 is in the notes. I only need P2 and W1. Did the latter pass?", ["W001"]),
    ("steps", "P2 and P4. Did the former pass?", ["P002"]),
    ("steps", "P4 另排。只看 P1、P2 和 W1", ["P001", "P002", "W001"]),
    ("steps", "The ticket says P1, but the review shifted to P3.", ["P003"]),
    ("steps", "P2 got crossed out. Use P5.", ["P005"]),
    ("steps", "P6 was noted, but we're grouping P3, P2 and W1.", ["P003", "P002", "W001"]),
    ("steps", "I can read P3 and P6, but for P3 itself, what was logged?", ["P003"]),
    ("steps", "指的是 MC8.2 对 DT5 的 7 脚说错了，是 9 脚", ["P002"]),
    ("steps", "From P1 switch to P2 and then W1", ["P001", "P002", "W001"]),
    ("steps", "P1, P2, and P3. Read all three", ["P001", "P002", "P003"]),
    ("steps", "P1, ignore P2, P3", ["P001", "P003"]),
    ("steps", "P2，P4 的记录填错了吗？", ["P002", "P004"]),
    ("steps", "P2? Now only P4?", ["P002", "P004"]),
    ("pair", "上次讨论 AUX 和 RAILB，今天换成 RAILA。计划包含 RAILA 和 RAILB 的隔离吗？", ["RAILA", "RAILB"]),
    ("pair", "Earlier we discussed AUX and RAILB. We replaced AUX with RAILA. Check RAILA and RAILB.", ["RAILA", "RAILB"]),
    ("pins", "MC8 的 2 脚说错了，是 8 脚", None),
    ("pins", "DT5.9。现在只看 MC8.2 和 FA9.8", None),
    ("pins", "MC8 pin 3 and XN2 pin 9. Two positions back from that, is pin 7 used?", None),
    ("pins", "DT5 pin 9. Two positions back from there, what is the net?", None),
    ("pins", "MC8.3、XN2.9 和 DT5.9，我只看前者", None),
    ("pins", "MC8.3 和 P2，核对后者", None),
    ("pins", "MC8.2 or XN2.4. Check the former.", None),
    ("pins", "Only the latter.", None),
    ("pins", "MC8.3 and MC8.3, focus on the latter", None),
    ("pins", "DT5 的 7、9、12 脚，只列后者", None),
    ("steps", "P1. I only need P3 and P999.", None),
    ("steps", "之前是 P3，现在只看 P1 到 P4", None),  # retracted middle of a range
    ("steps", "P1, only P3 or P4", None),
    ("steps", "P1。只问 P2: MC8.3", None),
)

LOG = "P001 和 P012，我只核对后者，原始记录实际填了什么？"
LIVE = "板上还有电，P004 另查，现在只看 P012，表笔放在哪里？"


class SubjectSelection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prior = analysis.freeze(panel(True))
        cls.doc = analysis.report(panel(), cls.prior, diagnose=True, isolation=-1)

    def test_targets(self):
        def resolve(kind, q):
            if kind == "pair":
                return lookup.named_pair(q, lookup.workload(self.doc))["nets"]
            if kind == "steps":
                return lookup.requested(q, self.doc, prior=self.prior)
            return lookup.mentioned(q, self.doc["pads"], networks=True, prior=self.prior, current=self.doc["name"])

        for kind, q, want in CASES:
            with self.subTest(q=q):
                if want is None:
                    with self.assertRaises(native.BoardError):
                        resolve(kind, q)
                else:
                    self.assertEqual(resolve(kind, q), want)

    def test_adjective_and_lists_preserved(self):
        for q in ("MC8's former RAILB pad", "Where is the former RAILB pin on MC8?",
                  "P1 and W1, should both be open?", "MC8.3 to DT5.7, MC8.2 to XN2.4",
                  "P2, P3, P4: which two shared a pad?", "Switch from P3 to W1"):
            with self.subTest(q=q):
                self.assertEqual(subject.select(q), q)

    @unittest.skipUnless(NODE, "Node.js required to run the offline app")
    def test_offline_parser(self):
        board = desk.snapshot(self.doc, self.prior, None, None, NAMES, VERDICT, name="forward")
        page = desk.page(desk.data([board], NAMES)).encode()
        with patch("tools.ask_lab.build_ask", return_value=page):
            run_js([("forward", *case) for case in CASES])

    def test_cli_original_safety_context(self):
        for q, rc in ((LOG, 0), (LIVE, 2)):
            cmd = [sys.executable, "-B", "-m", "pinwitness", "ask", "examples/LineCheck-B",
                   "--base", "examples/LineCheck-A", "--log", "examples/simulated-old.json",
                   "--question", q, "--json"]
            proc = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, timeout=30)
            self.assertEqual(proc.returncode, rc, proc.stderr)
            reply = json.loads(proc.stdout)
            if rc:
                self.assertEqual(reply, {"topic": "other", "evidence": None})
                self.assertIn("带电", proc.stderr)
            else:
                self.assertEqual([s["id"] for s in reply["detail"]], ["P012"])

    @unittest.skipUnless(NODE, "Node.js required to run the offline app")
    def test_offline_original_safety_context(self):
        test_ask_lab.DeskTests.play(self, "const [log,live]=" + json.dumps([LOG, LIVE]) + r""";
ask(log);
assert.deepEqual($("raw").textContent.match(/--step \w+/g), ["--step P012"]);
ask(live);
assert.match($("headline").textContent,/带电/);
assert.equal($("raw").textContent,"");
""")
