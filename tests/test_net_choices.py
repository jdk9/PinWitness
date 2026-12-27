"""Clarifying a port is an explicit second lookup, never an inferred measurement."""
import unittest
from pinwitness import lookup
from tests import test_ask_lab as ui, test_transfer_desk as desk
from tools import practical

QUESTION="I need the transmit contact on CN4. Which net was on that pin in R versus S?"


class NetChoices(unittest.TestCase):
    def test_error_lists_literal_options_only(self):
        (row,output),=desk.local_rows([("serial","en",QUESTION,"changes")],practical.BOARDS)
        self.assertEqual((row["exit"],output),(2,{}))
        for token in ("不推断收发方向","UART_RX  →  --pin CN4.5","UART_TX  →  --pin CN4.2"):
            self.assertIn(token,row["stderr"])
        self.assertNotIn("--step",row["stderr"])

    def test_case_collisions_are_not_shortcuts(self):
        table={"HF7.1":{"net":"UART_RX"},"HF7.2":{"net":"UART_TX"},"HF7.3":{"net":"uart_tx"}}
        for q,choices in (("Which transmit pin on HF7?",[("UART_RX","HF7.1")]),
                          ("Which transmit pin on HF8?",[])):
            with self.assertRaises(lookup.DirectionRequest) as caught:
                lookup.mentioned(q,table,networks=True)
            self.assertEqual(caught.exception.options,choices)

    @unittest.skipUnless(ui.NODE,"Offline check requires Node.js")
    def test_desk_waits_for_a_choice(self):
        ui.DeskTests.play(self,r"""
scene("serial");
ask("I need the transmit contact on CN4. Which net was on that pin in R versus S?");
assert.equal($("raw").textContent,"");
assert.ok($("proof").hidden);
const opts=$("answer").children.find(n=>n.className==="actions").children;
assert.equal(opts.length,2);
const pick=opts.find(n=>n.textContent==="UART_RX · CN4.5");
pick.onclick();
assert.ok($("raw").textContent.includes("--pin CN4.5"));
assert.ok(!$("raw").textContent.includes("--pin CN4.2"));
assert.equal($("question").value,"CN4.5");
""")
