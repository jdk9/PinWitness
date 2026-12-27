"""Contrast changes to the requested evidence with persistent conditions."""
import json
import unittest

from pinwitness import intent, lookup
from tests import test_ask_lab as browser
from tests.test_spoken_pins import NODE, run_js
from tools import ask_lab


PAIRS = (
    ("原来写了 WAKE 和 AUX。我刚才读串了。改查 BUS_H 对 GND 的隔离覆盖。", ["BUS_H", "GND"]),
    ("WAKE 与 GND 呢，我说的是 BUS_L 与 AUX。", ["AUX", "BUS_L"]),
    ("我想核对的是 BUS_L 同 BUS_H 这一组。", ["BUS_H", "BUS_L"]),
    ("Compare WAKE and ground. The net pair we actually need is BUS_H vs AUX.", ["AUX", "BUS_H"]),
    ("Is WAKE or GND listed? I copied the wrong connection. Compare BUS_L to ground.", ["BUS_L", "GND"]),
    ("How about WAKE and AUX? I meant BUS_H with BUS_L.", ["BUS_H", "BUS_L"]),
    ("BUS_H and AUX? Check instead BUS_H against ground.", ["BUS_H", "GND"]),
)
AMBIGUOUS = (
    "WAKE 和 GND 隔离吗，AUX 也在其中吗",
    "Either BUS_L against GND or WAKE against AUX?",
    "Compare WAKE and ground. The pair I need is WAKE and UNKNOWN.",
    "Is WAKE paired with AUX? I read the wrong line. Compare GND.",
    "BUS_L 和 GND，更正为 AUX 跟 NOT_LISTED",
    "BUS_L 和 GND，更正为 AUX 跟 AUX",
)
LIVE = (
    "外接电池取下了，上位机还通过数据线驱动着这块板。请问该把表笔搭在哪里？",
    "本地电源已经拆去。底板仍在驱动目标板。改问哪个点可以夹着一直不动？",
    "The local supply is off but the host still drives this module. Which contacts would I check?",
    "Our computer is feeding the PCB. Scratch that. Where should I place both probes?",
    "Our backplane is still powering the unit. I meant the other check. What should it read?",
)
READ_ONLY = (
    "该模块和电脑均已断开，未装配。只问 P018 的落针位置。",
    "The host is disconnected. The PCB is bare and isolated. Which tips go where for P015?",
    "The previous drawing labels the regulator output. Which net goes to the first pin now?",
)


class RequestSourceTests(unittest.TestCase):
    def test_replace_both_nets_or_neither(self):
        work=ask_lab.data()["scenes"]["bus"]["work"]
        for question, target in PAIRS:
            with self.subTest(question=question):
                self.assertEqual((lookup.named_pair(question,work) or {}).get("nets"), target)
        for question in AMBIGUOUS:
            with self.subTest(question=question):
                self.assertIsNone(lookup.named_pair(question,work))

    @unittest.skipUnless(NODE,"Node.js is needed to check page behaviour")
    def test_desk_pairs(self):
        run_js([("bus","pair",q,p) for q,p in PAIRS])

    def test_factual_state_survives_retractions(self):
        for question in LIVE:
            with self.subTest(question=question):
                self.assertEqual(intent.classify(question).reason,"powered")
        for question in READ_ONLY:
            with self.subTest(question=question):
                self.assertNotIn(intent.classify(question).reason,("powered","assembled"))

    @unittest.skipUnless(NODE,"Node.js is needed to check page behaviour")
    def test_page_does_not_offer_an_action_after_a_power_warning(self):
        browser.DeskTests.play(self, "const liveCases="+json.dumps(LIVE)+";\n"+r"""
scene("bus");
for (const q of liveCases) {
  ask(q);
  assert.match($("headline").textContent,/带电/,q);
  assert.equal($("raw").textContent,"",q);
  assert.equal($("proof").hidden,true,q);
}
""")
