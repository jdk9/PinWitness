"""Keep connector position, literal net identity and layout evidence separate."""
import unittest

from pinwitness import lookup, signal_groups
from pinwitness.native import BoardError
from tests.test_spoken_pins import NODE, run_js


def row(*labels):
    # Diagonal, regular, and deliberately stored in reverse order.
    return {f"ZQ8.{i}": dict(net=net, x=7+i*1.5, y=2-i*2, face="top")
            for i,net in reversed(list(enumerate(labels,1)))}


class RevisionPins(unittest.TestCase):
    def setUp(self):
        self.current = row("GND", "CTRL_A", "CTRL_B", "READY", "RESET")
        self.prior = dict(name="Panel-X", pins=row("GND", "RESET", "CTRL_A", "CTRL_B", "READY"))

    def pins(self, q):
        return lookup.mentioned(q, self.current, networks=True, prior=self.prior, current="Panel-Y")

    def test_trace_contact_and_follow_signal_are_different(self):
        for q,want in (
            ("What does the former CTRL_A contact on ZQ8 connect to now?", ["ZQ8.3"]),
            ("Which pad of ZQ8 now carries READY? What was on that pad on X?", ["ZQ8.4"]),
            ("X 版 ZQ8 标着 RESET 的那一脚，到了 Y 版属于哪个网？", ["ZQ8.2"]),
            ("从 X 到 Y，ZQ8 上原先接 RESET 的那只脚现在叫什么？", ["ZQ8.2"]),
            ("X、Y 两版，ZQ8 上原先接 RESET 的那只脚分别叫什么？", ["ZQ8.2"]),
            ("ZQ8 原接 READY 的脚，到 Y 版接到哪个网？", ["ZQ8.5"]),
            ("How did the READY pin assignment on ZQ8 change from Y to X?", ["ZQ8.4","ZQ8.5"]),
            ("Which ZQ8 pin carried READY on X, and which carries it on Y?", ["ZQ8.5","ZQ8.4"]),
            ("ZQ8 上的 READY 脚号从 X 到 Y 变了吗？", ["ZQ8.5","ZQ8.4"]),
            ("How did the READY pin assignment on ZQ8 change?", ["ZQ8.5","ZQ8.4"]),
            ("ZQ8 的 READY 每版分别用哪个脚号？", ["ZQ8.5","ZQ8.4"]),
            ("Do both the ground and RESET pads on ZQ8 have coverage?", ["ZQ8.1","ZQ8.5"]),
            ("ZQ8 的地线和 RESET 两脚能测吗？", ["ZQ8.1","ZQ8.5"]),
        ):
            with self.subTest(q=q):
                self.assertEqual(self.pins(q),want)

    def test_unresolved_sources_or_explicit_errors_cannot_be_ignored(self):
        for q in (
            "Which READY pin at ZQ8 in X and Y?",
            "Which are the ground and GND contacts of ZQ8?",
            "Which ZQ8 pin carried READY on X and which carries it on W?",
            "ZQ8 原接 MISSING 的脚，Y版接到哪个网？",
            "ZQ8上原接 READY 的脚，Y 版对照 ZQ8.99",
            "How did the READY and INVALID pin assignments on ZQ8 change from X to Y?",
            "What was on the same pin in X after selecting the READY pad at ZQ8 in Y?",
            "What is the former CTRL_A pad on ZQ8 now? Compare ZQ8.77 as well.",
        ):
            with self.subTest(q=q), self.assertRaises(BoardError):
                self.pins(q)
        self.prior["pins"]["ZQ8.2"]["net"] = "CTRL_A"
        with self.assertRaises(BoardError):
            self.pins("What does the former CTRL_A contact at ZQ8 connect to now?")
        self.current["ZQ8.2"]["net"] = "AGND"
        with self.assertRaises(BoardError):
            self.pins("Do the ground and RESET contacts on ZQ8 have coverage?")
        with self.assertRaises(BoardError):
            lookup.mentioned("How did the READY pin assignment on ZQ8 change?",self.current,networks=True)

    def test_label_families_have_a_literal_stem_and_two_members(self):
        self.assertEqual(self.pins("ZQ8 的两个 CTRL 脚分别是什么？"),["ZQ8.2","ZQ8.3"])
        self.assertEqual(self.pins("Compare the two CTRL pads at ZQ8 in each revision, X and Y."),
                         ["ZQ8.3","ZQ8.4","ZQ8.2"])
        for stem,names in (
            ("serial", ("UART1_RX","UART1_TX")),
            ("sync", ("SYNC_P","SYNC_N")),
            ("link", ("Link+","Link-")),
            ("ground", ("GND","GND")),
        ):
            with self.subTest(stem=stem):
                self.assertEqual(signal_groups.family_keys(row(*names),"zq8",stem),["ZQ8.1","ZQ8.2"])
        for stem,names in (
            ("serial", ("RX","TX")), ("serial", ("UART_TX","UART_RX","UART_CTS")),
            ("serial", ("UART1_RX","UART2_TX")), ("serial", ("UART_TX","UART_TX")),
            ("serial", ("UART_TX","UART_RX","SPI_TX","SPI_RX")),
            ("serial", ("UART0_TX","UART0_RX","UART1_TX","UART1_RX")),
            ("serial", ("SERIAL_A","SERIAL_B")),
            ("sync", ("SYNC_N","SYNC-P")), ("sync", ("SYNC_N","SYNC_P","SYNC_P")),
            ("ctrl", ("CTRL_A","CTRL_B","CTRL")), ("ctrl", ("CTRL_A","CTRL_C")),
            ("ground", ("GND","GND","DGND")), ("ground", ("GND",)),
        ):
            with self.subTest(stem=stem,names=names), self.assertRaises(BoardError):
                signal_groups.family_keys(row(*names),"ZQ8",stem)

    def test_reverse_range_is_inclusive_ordered_and_checked_in_full(self):
        self.assertEqual(self.pins("List pins 4 through 2 on ZQ8"),["ZQ8.4","ZQ8.3","ZQ8.2"])
        self.assertEqual(self.pins("Each of positions two thru four at ZQ8"),["ZQ8.2","ZQ8.3","ZQ8.4"])
        for q in ("pins 2 through 6 on ZQ8", "pins 1 through 2.5 on ZQ8", "pins 2 through 2 on ZQ8",
                  "pins 3 through 5 on ZQ8 and pin 85", "pins 3 through 5 on ZQ8 and AB4",
                  "pins 2 through 4 on ZQ8 or 5", "pins 2 through 99999999999999999999 on ZQ8"):
            with self.subTest(q=q), self.assertRaises(BoardError):
                self.pins(q)
        self.current.pop("ZQ8.3")
        with self.assertRaises(BoardError):
            self.pins("pins 2 through 4 on ZQ8")

    def test_middle_requires_a_unique_regular_row_in_every_requested_drawing(self):
        q = "What is on the middle pin of the five-pin ZQ8 between X and Y?"
        self.assertEqual(self.pins(q),["ZQ8.3"])
        self.assertEqual(self.pins("ZQ8 有五个脚，中间那只脚接哪个网？"),["ZQ8.3"])
        for other in (q.replace("five","seven"), q+" ZQ8.99", q+" and pin 4", q.replace("Y","V")):
            with self.subTest(q=other), self.assertRaises(BoardError):
                self.pins(other)
        for edit in ({"x":42}, {"face":"bottom"}, {"y":None}, {"x":float("nan")}):
            pads = self.prior["pins"]
            saved = pads["ZQ8.2"]
            pads["ZQ8.2"] = dict(saved,**edit)
            with self.subTest(edit=edit), self.assertRaises(BoardError):
                self.pins(q)
            pads["ZQ8.2"] = saved
        self.current.pop("ZQ8.5")
        with self.assertRaises(BoardError):
            self.pins("Check the middle contact of ZQ8")

    def test_translated_shield_requires_unambiguous_board_wide_evidence(self):
        data = dict(counts={"SHIELD":1,"SENSE":2}, excluded=[], pairs=[])
        q = "屏蔽网和 SENSE 有隔离检查吗？"
        self.assertEqual(lookup.named_pair(q,data)["nets"],["SENSE","SHIELD"])
        for competing in ("SHIELD_B","SHLD","屏蔽线","shield"):
            with self.subTest(net=competing):
                self.assertIsNone(lookup.named_pair(q,dict(data,excluded=[competing])))
        self.assertIsNone(lookup.named_pair(q,dict(data,counts={"SHIELD_A":2,"SENSE":1})))

    @unittest.skipUnless(NODE, "Node.js required for the offline desk")
    def test_desk_uses_snapshot_geometry_and_the_same_revision_rules(self):
        run_js([
            ("forward","pins","What net is on the former SDA contact of J5 now?",["J5.3"]),
            ("return","pins","What net is on the former SDA contact of J5 now?",["J5.4"]),
            ("forward","pins","Pin 2 at each of J1 and J4 between LineCheck-A and LineCheck-B",
             ["J1.2","J4.2"]),
            ("serial","pins","CN4 原接 UART_RX 的脚，S 版接到哪里了？",["CN4.2"]),
            ("serial","pins","CN3 两条串口线的脚号从 R 换到 S 变了吗？",["CN3.2","CN3.5"]),
            ("serial","pins","Compare the middle pad of the five-pin CN2 between R and S",["CN2.3"]),
            ("serial","pins","Check the middle contact of the seven-pin CN2",None),
            ("serial","pins","Do the ground and RESET contacts of CN2 have coverage?",["CN2.1","CN2.3"]),
            ("bus","pins","Which X4 pad carried BUS_L on D and which carries it on E?",["X4.3","X4.2"]),
            ("bus","pins","Which X4 pad carried BUS_L on D and which carries it on Q?",None),
            ("bus","pins","List both ground pads of X3",["X3.1","X3.7"]),
            ("motion","pins","List pins 5 through 2 on EX10",["EX10.5","EX10.4","EX10.3","EX10.2"]),
            ("motion","pins","List pins 2 through 3.5 on EX10",None),
            ("motion","pins","How did the ENC_B pin assignment on EX13 change from N to M?",
             ["EX13.3","EX13.4"]),
            ("motion","pins","How did the ENC_B pin assignment on EX13 change?",["EX13.4","EX13.3"]),
            ("ribbon","pins","核对 K33 的两根同步线各自的脚号",["K33.10","K33.11"]),
            ("ribbon","pair","屏蔽网与 CLOCK 有隔离吗？",["CLOCK","SHIELD"]),
            ("relay","pins","Which two DRIVE pads are on RM12 in U and V columns?",["RM12.2","RM12.4"]),
            ("relay","pins","Which two DRIVE pads are on RA5?",None),
        ])
