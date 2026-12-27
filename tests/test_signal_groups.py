"""Detached signal names, revision anchors and cross-drawing pin identity."""
import unittest

from pinwitness import lookup
from pinwitness.native import BoardError
from tests.test_spoken_pins import NODE, run_js


def header(ref, *names):
    return {f"{ref}.{i}": {"net": net} for i, net in enumerate(names, 1)}


class SignalGroups(unittest.TestCase):
    def setUp(self):
        # Three different positions are involved. Asking for two signals on
        # the current drawing alone cannot give the correct union by accident.
        self.new = {**header("HX8", "READY", "FAULT_N", "LATCH", "SHUNT", "SHUNT", "GPIO7"),
                    **header("HX9", "READY", "LATCH", "FAULT_N")}
        self.old = dict(name="Panel-R", pins={
            **header("HX8", "FAULT_N", "LATCH", "READY", "SHUNT", "DRAIN", "GPIO7", "EARLY"),
            **header("HX9", "READY", "LATCH", "FAULT_N")})

    def pins(self, q, **options):
        return lookup.mentioned(q, self.new, networks=True, prior=self.old, current="Panel-T", **options)

    def test_trace_uses_the_named_revision_only(self):
        for q, want in (
            ("先在 R 版排针 HX8 上找 FAULT_N，再看 T 版这只脚的网名。", ["HX8.1"]),
            ("追溯 T 版 HX8 的 FAULT_N，原图该脚位是什么？", ["HX8.2"]),
            ("Locate the LATCH contact at HX8 on Panel-R. What is on that pad in T?", ["HX8.2"]),
            ("Find READY in the T drawing at HX8 and look up the same position in rev R.", ["HX8.1"]),
            ("Check HX8. Which pin carries fault_n in rev R? Follow that contact to rev T.", ["HX8.1"]),
            ("HX8 上，旧图的 SHUNT 在哪个孔位？同一个孔位现在接什么？", ["HX8.4"]),
            ("查旧图 HX8 的 EARLY 在哪个脚号，新图还有这个脚吗？", ["HX8.7"]),
        ):
            with self.subTest(question=q):
                self.assertEqual(self.pins(q, include_removed=True), want)
        with self.assertRaises(BoardError):
            self.pins("查旧图 HX8 的 EARLY 在哪个脚号，新图还有这个脚吗？")

    def test_several_signals_or_connectors_keep_source_order(self):
        for q, want in (
            ("HX8 上找 LATCH、READY 和 FAULT_N 的脚号。", ["HX8.3", "HX8.1", "HX8.2"]),
            ("At HX8, which pins carry latch, ready and fault_n?", ["HX8.3", "HX8.1", "HX8.2"]),
            ("Which pins on HX8 carry FAULT_N and GPIO7 in rev R?", ["HX8.1","HX8.6"]),
            ("Locate T's signals (LATCH and READY) on HX8, with the prior net alongside each.", ["HX8.3","HX8.1"]),
            ("R 版先找 HX9 和 HX8 两端的 FAULT_N，T 版这些焊盘叫什么网？", ["HX9.3","HX8.1"]),
            ("For each of HX8 and HX9 locate the LATCH pin on T and trace that pad to R.", ["HX8.3","HX9.2"]),
        ):
            with self.subTest(question=q):
                self.assertEqual(self.pins(q), want)

    def test_per_revision_positions_are_a_union(self):
        for q, want in (
            ("HX8 的 READY 在 R、T 两版分别是几号脚？", ["HX8.3","HX8.1"]),
            ("找 HX8 的 READY 和 FAULT_N 在旧版 R 和新版 T 各自的脚号。", ["HX8.3","HX8.1","HX8.2"]),
            ("List HX8 pin numbers for LATCH and READY side by side for revs T and R.", ["HX8.3","HX8.1","HX8.2"]),
            ("Which FAULT_N pin on HX9 is used in each revision, rev R and rev T?", ["HX9.3"]),
            ("Do READY and LATCH retain their old pin numbers on HX8 in the new layout?",
             ["HX8.3","HX8.2","HX8.1"]),
            ("Does LATCH stay on the same pin at HX8 in both revisions?", ["HX8.2","HX8.3"]),
            ("HX8 的 READY 在当前版是否沿用原来的脚号？", ["HX8.1","HX8.3"]),
        ):
            with self.subTest(question=q):
                self.assertEqual(self.pins(q), want)

    def test_never_supply_a_missing_operand(self):
        for q in (
            "HX8 上找 SHUNT 的脚位，旧图同一个号是什么？当前版再核一次。",
            "Locate the SHUNT and READY pins on HX8.",
            "Which are the pin numbers for SHUNT on HX8 in both revisions?",
            "Find DRAIN on HX8 in rev T, then follow that pad to rev R.",
            "Find FAULT_N and FAULT_P on HX8 in rev R.",
            "Find fault_n and missing on HX8 in rev T.",
            "找 HX8 的 LATCH 或 READY 的脚位。",
            "找 HX8 的 LATCH 或 BAD7 的脚位。",
            "Find READY or INVALID on HX8.",
            "Find LATCH on HX8 in either rev R or T.",
            "Locate LATCH at HX8 and trace that contact to rev T.",
            "找 HX8 的 LATCH，这是几号脚？该脚在 R 版叫什么？",
            "List HX8 pin numbers for READY in the old rev T and the current rev R.",
            "Find READY at each of HX8 and HX99 on rev R.",
            "分别找 HX8 和 HX9 的 READY 和 LATCH 的脚号。",
            "Trace LATCH on HX8, rev R and rev T, by pin number.",
            "Find READY on HX8 in rev Q, then trace the same contact to rev T.",
            "按旧版 T 查 HX8 的 READY 在几号脚，新版 R 这个脚是什么？",
            "Find READY on HX8 on Panel-Z. Trace that contact to Panel-T.",
            "HX8 的 READY 在新旧图里是几号脚？",
            "HX8 的收、发两路在 R 版各是几号脚？",
        ):
            with self.subTest(question=q), self.assertRaises(BoardError):
                self.pins(q)

    def test_current_and_prior_are_roles_not_alphabetical_order(self):
        q = "按 R 版找 HX8 的 READY，T 版同一个脚位是什么？"
        result = lookup.mentioned(q, self.old["pins"], networks=True,
                                 prior=dict(name="Panel-T", pins=self.new), current="Panel-R")
        self.assertEqual(result, ["HX8.3"])

    def test_revision_and_connector_can_look_like_component_and_step_ids(self):
        result = lookup.mentioned("Locate the INHIBIT pin at P8 on rev R12 and trace that position to rev R15.",
                                  header("P8", "INHIBIT", "LATCH"), networks=True, current="Panel-R15",
                                  prior=dict(name="Panel-R12", pins=header("P8", "LATCH", "INHIBIT")))
        self.assertEqual(result, ["P8.2"])

    def test_direction_in_background_is_not_an_operand(self):
        board = header("HZ3","PORT_TX","PORT_RX")
        isolation = "收发线检查中，PORT_TX 与 PORT_RX 这两个网之间安排了隔离吗？"
        self.assertEqual(lookup.mentioned(isolation, board, networks=True), [])
        explicit = "HZ3 收、发两路有完整标注，PORT_RX 和 PORT_TX 各在几号脚？"
        self.assertEqual(lookup.mentioned(explicit, board, networks=True), ["HZ3.2","HZ3.1"])

    def test_steps_do_not_create_unknown_signal_names(self):
        for q in ("HX8 的 P012 是哪笔记录？", "HX8 P012 记录"):
            self.assertEqual(self.pins(q), [])
        for q in ("HX8@P012", "HX8 的 P012 脚"):
            with self.assertRaises(BoardError):
                self.pins(q)
        self.new["HX8.8"] = {"net":"P012"}
        self.assertEqual(self.pins("HX8 的 P012"), ["HX8.8"])

    @unittest.skipUnless(NODE, "Node.js required for the offline desk")
    def test_desk_binding(self):
        run_js([
            ("forward","pins","按 B 版的图找到 J5 中 SDA 的脚号。A 版该脚位的网名是什么？",["J5.4"]),
            ("return","pins","按 B 版的图找到 J5 中 SDA 的脚号。A 版该脚位的网名是什么？",["J5.4"]),
            ("forward","pins","Find the J5 SCL contact in LineCheck-A. Trace the same pad to B.",["J5.4"]),
            ("forward","pins","Locate the SCL pin in each revision of J5, rev A and rev B.",["J5.4","J5.3"]),
            ("motion","pins","找 EX7 和 EX13 两端的 ENC_A 在 M 版的脚号，当前图中这些脚分别叫什么网？",
             ["EX7.3","EX13.3"]),
            ("serial","pins","Locate each UART_RX pin on CN3 and CN4 in rev S. Trace those pads to R.",
             ["CN3.2","CN4.5"]),
            ("bus","pins","Which pins at X4 take BUS_L and BUS_H in the old drawing? "
             "Trace those pin numbers to the new drawing.",["X4.3","X4.2"]),
            ("ribbon","pins","按 G 版找 K44 的 GND 是哪只脚。F 版同一个脚号叫什么？",None),
            ("serial","pins","按 R 版查 CN4 的收、发两线落在哪个脚号？",None),
            ("ribbon","pins","Which pin carries ARM at K11 in rev G and F?",None),
            ("bus","pins","Which pins on X4 carry BUS_L and BUS_UNKNOWN?",None),
            ("bus","pins","Trace BUS_L on X4, rev D and rev E, by pin number.",None),
        ])
