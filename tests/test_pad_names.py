"""Literal non-numeric pad numbers, with independent native input and offline checks."""
import json
import unittest
from unittest.mock import patch

from pinwitness import analysis, desk, lookup, native
from pinwitness.__main__ import NAMES, VERDICT
from tests.support import Workspace, attr, component, header, mapping, pad
from tests.test_desk import invoke
from tests.test_spoken_pins import NODE, run_js


def records():
    # A second part really is called F4. Its net is unrelated to ball F4.
    parts = {"U73": {"F4": "SELECT", "MP1": "FRAME", "GND": "RETURN", "AA07": "BIAS",
                     "P": "SPARE", "P001": "SPARE", "W003": "STANDBY", "1": "SYNC"},
             "F4": {"1": "BAT", "2": "VCC"},
             "J16": {"1": "SELECT", "2": "GND", "3": "FRAME"},
             "D28": {"A": "DRIVE", "K": "RETURN", "G": "BIAS", "1": "G"}}
    rows, pcb = [], [header()]
    for i, (ref, names) in enumerate(parts.items()):
        rows.append(header("FOOTPRINT", ref))
        pcb.extend((component(ref, y=1000*i), attr("Footprint", ref, ref), attr("Designator", ref, ref)))
        for j, (number, net) in enumerate(names.items()):
            rows.append(pad(number, number, centerX=200*j))
            pcb.append(mapping(net, number, ref, number))
    return rows + pcb


DIRECT = (
    ("U73 ball F4", ["U73.F4"]), ("solder ball f4 on u73", ["U73.F4"]),
    ("Ｕ７３ 的 Ｆ４ 焊球", ["U73.F4"]), ("U73的焊盘F4", ["U73.F4"]),
    ("U73 上的 AA07 焊盘", ["U73.AA07"]), ("U73’s mounting tab MP1", ["U73.MP1"]),
    ("U73 安装脚 MP1", ["U73.MP1"]), ("U73的MP1固定脚", ["U73.MP1"]),
    ("U73 pin GND", ["U73.GND"]), ("GND terminal of U73", ["U73.GND"]),
    ("U73 的 GND 脚", ["U73.GND"]), ("D28 terminal A", ["D28.A"]),
    ("D28 的 K 端", ["D28.K"]), ("D28 的 A/K 端", ["D28.A", "D28.K"]),
    ("D28 K/A terminals", ["D28.K", "D28.A"]),
    ("J16 的 GND 脚", ["J16.2"]), ("D28@G", ["D28.1"]),
    ("U73.F4", ["U73.F4"]), ("F4 pin 2", ["F4.2"]),
)
PINS = (
    ("核对 U73 的 F4 焊球（网名 SELECT）", ["U73.F4"]),
    ("U73 的 F4 焊球对 J16 的第一脚", ["U73.F4", "J16.1"]),
    ("U73 ball F4 and D28 terminal A", ["U73.F4", "D28.A"]),
    ("J16 pin 2 and U73 pin GND", ["J16.2", "U73.GND"]),
    ("D28 pin A and D28 pin K", ["D28.A", "D28.K"]),
    ("U73 pin P001", []), ("U73 pin W003", []), ("U73 pin P #1", []),
    ("a pin on D28", []), ("D28, which pin?", []),
    ("U73 ball AA7", None), ("U73 ball F40", None), ("U73 ball F4 and U73 ball L1", None),
    ("ball SELECT on U73", None), ("U73 的 FRAME 安装脚", None),
    ("U73 ball F4 (pin 2)", None), ("U73 ball F4 (net FRAME)", None),
    ("U73 ball F4 (U73.MP1)", None), ("U73 ball F4 on J16", None),
    ("U73 和 J16 的 F4 焊球", None), ("ball F4 of U73 and J16", None),
    ("U73 ball F4 and ball B2", None), ("U73 ball F4 or A", None),
    ("D28 的 G 脚", None), ("D28 的 A/A 端", None), ("D28 的 A/Z 端", None),
)
GUARDED = ("上电后怎么测 U73 的 F4 焊球？", "With power connected, how do I probe ball F4 on U73?")


class PadNames(Workspace):
    def setUp(self):
        super().setUp()
        self.source = self.board_file(records())
        self.doc = analysis.report(native.load(self.source))
        self.pool = self.doc["pads"]
        row, = [s["id"] for s in self.doc["plan"]["steps"] if {s["a"], s["b"]} == {"U73.F4", "J16.1"}]
        self.steps = (("U73.F4 to J16.1", [row]), ("U73 ball F4 to J16 pin 1", [row]),
                      (f"{row}, U73 F4 焊球对 J16.1", [row]), ("U73 ball F4 to J16 pin 2", None))

    def test_query_and_exact_cli_have_the_same_physical_keys(self):
        for q, expected in DIRECT:
            with self.subTest(q=q):
                result = json.loads(invoke(self, "ask", self.source, "--question", q, "--json"))
                self.assertEqual(result["topic"], "pin")
                self.assertEqual([p["key"] for p in result["evidence"]], expected)
        result = json.loads(invoke(self, "ask", self.source, "--pin", "D28.G", "--json"))
        self.assertEqual(result["evidence"][0]["key"], "D28.G")
        invoke(self, "ask", self.source, "--pin", "U73 ball F4", code=2)
        for q in GUARDED:
            self.assertEqual(lookup.pin_expression(q, self.pool, self.pool), [])
            result = json.loads(invoke(self, "ask", self.source, "--question", q, "--json", code=2))
            self.assertEqual(result["topic"], "other")
            self.assertIsNone(result["evidence"])

    def test_operands_and_steps(self):
        for q, want in PINS + self.steps:
            with self.subTest(q=q):
                try:
                    result = (lookup.requested(q, self.doc) if (q, want) in self.steps else
                              lookup.mentioned(q, self.pool, networks=True))
                except native.BoardError:
                    result = None
                self.assertEqual(result, want)

    def test_only_verified_identifiers_with_roles(self):
        for q in ("D28 A", "U73 F4", "D28 A 版", "D28 pin A revision", "U73@F4", "D28 焊盘 A 版"):
            self.assertEqual(lookup.mentioned(q, self.pool), [])
        self.assertEqual(lookup.mentioned("U73 ball F4", self.pool, aliases=False), [])
        self.assertEqual(lookup.mentioned("U73.F4", self.pool, aliases=False), ["U73.F4"])
        with self.assertRaises(native.BoardError):
            lookup.mentioned("U73 ball F4", {"U73.F4", "U73.f4"})

    @unittest.skipUnless(NODE, "Node.js required for the offline reader")
    def test_same_identifiers_in_offline_snapshot(self):
        scene = desk.snapshot(self.doc, None, None, None, NAMES, VERDICT, name="forward")
        html = desk.page(desk.data([scene], NAMES)).encode()
        cases = [("forward", kind, q, want) for kind, rows in (
            ("pins", PINS), ("steps", self.steps), ("direct", DIRECT),
            ("direct", [(q, []) for q in GUARDED])) for q, want in rows]
        with patch("tools.ask_lab.build_ask", return_value=html):
            run_js(cases)
