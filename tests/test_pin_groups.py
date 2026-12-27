"""Scoped pad lists on synthetic connectors, independent of intent scoring."""
import unittest

from pinwitness import lookup, native
from tests.test_spoken_pins import NODE, run_js


class PinGroups(unittest.TestCase):
    def setUp(self):
        self.pads = {f"{ref}.{n}": {"net": f"N{n}"}
                     for ref in ("AB7", "AB8", "AB9", "HD42")
                     for n in (1, 2, 3, 4, 6, 8)}

    def check(self, queries, expected):
        for q in queries:
            for networks in (False, True):
                with self.subTest(q=q, networks=networks):
                    if expected is None:
                        with self.assertRaises(native.BoardError):
                            lookup.mentioned(q, self.pads, networks=networks)
                    else:
                        self.assertEqual(lookup.mentioned(q, self.pads, networks=networks), expected)

    def test_one_position_in_either_order(self):
        self.check((
            "第六个孔在 HD42、AB7 上各自接哪条线？",
            "第六脚，HD42 与 AB7",
            "6 号针，分别看 HD42 和 AB7",
            "6 号针，一个在 HD42，另一个在 AB7",
            "HD42、AB7这两只接头的第6脚",
            "两边都取第 6 脚，一边 HD42，另一边 AB7",
            "HD42 和 AB7 这两个 6 号脚",
            "HD42 跟 AB7 接线完成，两端的第六号位",
            "先记录 HD42、AB7，两个插头的第 6 脚上是什么？",
            "position six at each of HD42 and AB7",
            "What does #6 on HD42 and AB7 do?",
            "pin 6, HD42 and AB7",
            "pin 6 at socket HD42 and socket AB7",
            "slot 6 of HD42 as well as AB7",
            "contact 6 on both connectors HD42 and AB7",
            "HD42-to-AB7 link, check slot 6 on each end",
            "HD42-to-AB7 cable, compare their two number 6 pads",
            "Do the pin-6 markings agree? Inspect the labels for HD42 and AB7.",
            "HD42 and AB7, sixth terminal on each",
            "pin 6 at HD42 and the same pin number at AB7",
        ), ["HD42.6", "AB7.6"])

    def test_explicit_distribution_in_owner_then_pin_order(self):
        self.check((
            "holes #8 and #1 on each of AB9, AB7 and HD42",
            "For each of AB9, AB7 and HD42, list positions 8 and 1",
            "AB9, AB7 and HD42, positions 8 and 1 on each connector",
            "AB9、AB7 和 HD42 各自的第八脚、第一脚",
            "AB9、AB7、HD42 每个插座上的 8、1 两根针",
            "AB9 / AB7 / HD42 各取第 8、1 脚",
            "8、1 号脚，AB9、AB7 和 HD42 各看一次",
        ), [f"{r}.{n}" for r in ("AB9", "AB7", "HD42") for n in (8, 1)])

    def test_compact_scoped_numbers(self):
        self.check((
            "只看 AB8 靠外侧的 4、6 两只脚",
            "请查 AB8 上标着的第 4、6 脚",
            "AB8 的脚号为四、六",
            "AB8 的编号为 4 和 6",
            "AB8 上孔位编号 4 和 6",
            "For AB8, I mean the terminals marked 4 and 6",
            "Look at AB8. Take the corners numbered 4 and 6. Show each pad.",
            "AB8 pins numbered 4 and 6",
        ), ["AB8.4", "AB8.6"])
        self.check(("AB7 pins 8, 4, 2 and 1", "AB7 的第 8、4、2、1 脚"),
                   ["AB7.8", "AB7.4", "AB7.2", "AB7.1"])

    def test_independent_assignments_and_anaphora(self):
        self.check(("AB7 的 3 脚和同一插头的第 4 脚，跟 AB9 的 2 脚",),
                   ["AB7.3", "AB7.4", "AB9.2"])
        self.check(("AB7.3, then terminal 4 on the same connector, then AB9.2",),
                   ["AB7.3", "AB7.4", "AB9.2"])
        self.check(("先说 AB9 这头，2 脚分别对 AB7 的 6 脚和 3 脚核对",),
                   ["AB9.2", "AB7.6", "AB7.3"])
        self.check(("At AB9, for contact 2, where on AB7 are the two references?",),
                   ["AB9.2"])
        self.check(("3rd pin of AB8 and HD42 pin 4", "AB8.3 and HD42.4",
                    "AB8 pin 3 and pin 4 of HD42", "AB8 第 3 脚与 HD42 第四脚"),
                   ["AB8.3", "HD42.4"])
        self.assertEqual(lookup.mentioned("pin 1 on AB7 and AB8's N6", self.pads, networks=True),
                         ["AB7.1", "AB8.6"])
        self.check(("AB7 pin 2 and pin 3 on AB8 and HD42",
                    "AB7 的 2 脚对 AB8、HD42 的 3 脚",
                    "AB7 的 2 脚分别对 AB8 和 HD42 的 3 脚"),
                   ["AB7.2", "AB8.3", "HD42.3"])
        self.pads["AB7.A1"] = {"net": "LED"}
        self.check(("AB7.A1 和 AB8 的 2 脚",), ["AB7.A1", "AB8.2"])

    def test_dont_guess_a_pairing_or_drop_an_invalid_target(self):
        self.check((
            "slots 2 and 4 on HD42 and AB7",
            "AB7 和 AB8 的 2、4 脚",
            "AB7 和 AB8 两个插座的第 2、4 脚",
            "AB7 和 AB8 各自的 2 号和 4 号脚",
            "第二脚在 AB7 和 ZX82",
            "pin 4 on each of AB9, HD42 and XX1",
            "pins 3 and 5 on each of AB8 and HD42",
            "contacts 3 and 3 on each of AB8 and HD42",
            "AB9、HD42 两端各自的 6 脚、70 脚",
            "AB7、AB8 每座的 2、5 两脚",
            "AB8 的脚号 2 和 90",
            "AB8.3 and AB9.2, then pad 4 on the same header",
            "slot 3 on each of AB8 or AB9",
            "pin 1 or 4 on AB8 and AB9",
            "AB7 和 AB8 两边的 2 脚（第 3 脚）",
            "AB7 和 AB8 各取 1 脚，另取第 99 脚",
            "AB7 和 AB8 各取 1 脚、99",
            "pin 3 on each of AB7 and AB8 and pin 99",
            "AB7 and AB8, each pin 2, also pin 99",
            "AB7 and AB8, pins 2 through 7 each",
            "AB7 和 AB8 这三个插座的第 2 脚",
            "pin 2 on both AB7, AB8 and AB9",
            "both AB7, AB8 and AB9 pin 2",
            "AB7, AB8 and AB9, pin 2 on both",
            "AB7、AB8、AB9 这两个 2 脚",
            "AB7 和 AB8 各自的 1、2、3 两脚",
            "AB7 pin 2 and pin 3 on each of AB8 and HD42",
            "AB7 pins 1, 3, 4 and 5",
            "AB7 pin 2, also pin 99",
            "AB7 pin -3",
            "AB7 的 2.3 号脚",
            "AB7 pin 2.8",
            "pins 2 and -3 on each of AB7 and AB8",
            "AB7 and AB7 pin 4",
        ), None)

    def test_numbers_that_do_not_name_a_contact(self):
        self.check((
            "AB7 这里是哪一脚？", "AB7 上的哪一号脚？", "AB7 这一脚呢",
            "AB7 和 AB8 这两个插座有多少脚？",
            "AB7 和 AB8 两排的前三脚",
            "AB7, check the rows numbered 4 and 6",
            "AB7 的图纸编号 4 和 6",
            "AB7, 4 readings and 6 skips", "AB7 上 4 次、6 次的统计",
            "pins on AB7 and AB9", "AB7-to-AB9, I have 6 labels",
        ), [])
        self.assertEqual(lookup.mentioned("AB9 第四脚", self.pads, aliases=False), [])
        self.assertEqual(lookup.mentioned("AB9.4 和 HD42.6", self.pads, aliases=False),
                         ["AB9.4", "HD42.6"])

    def test_membership_and_same_number_are_checked_individually(self):
        mates = []
        self.assertEqual(lookup.mentioned("pin 4 of AB8 to the same pin number on HD42",
                                          self.pads, mates=mates), ["AB8.4", "HD42.4"])
        self.assertEqual(mates, [("AB8.4", "HD42.4")])
        self.pads.pop("HD42.4")
        self.check(("pin 4 of AB8 to the same pin number on HD42",
                    "pins 4 and 1 on each of AB7 and HD42"), None)

    @unittest.skipUnless(NODE, "Node.js required to test the offline app")
    def test_scopes_in_offline_page(self):
        cases = (
            ("第九个孔在 K33、K11 上各自接哪条线？", ["K33.9", "K11.9"]),
            ("第九脚，K33 与 K11", ["K33.9", "K11.9"]),
            ("What does #9 on K33 and K11 do?", ["K33.9", "K11.9"]),
            ("K33-to-K11 link, check slot 6 on each end", ["K33.6", "K11.6"]),
            ("K22 和 K33 这两个 4 脚", ["K22.4", "K33.4"]),
            ("K44 和 K11 各取第八、第二脚", ["K44.8", "K44.2", "K11.8", "K11.2"]),
            ("K44 侧面第 3、7 两脚", ["K44.3", "K44.7"]),
            ("pin 3 of K22 to the same pin number on K11", ["K22.3", "K11.3"]),
            ("holes #4 and #3 on each of K11, K33 and K22",
             [f"{r}.{n}" for r in ("K11", "K33", "K22") for n in (4, 3)]),
            ("K22.1, terminal 6 on the same connector, then K33.7", ["K22.1", "K22.6", "K33.7"]),
            ("K11 pin 3 and pin 6 on K22 and K44", ["K11.3", "K22.6", "K44.6"]),
            ("K11 的 3 脚对 K22、K44 的 6 脚", ["K11.3", "K22.6", "K44.6"]),
            ("K11 上的哪一号脚？", []),
            ("K22 和 K44 的 8、5 脚", None),
            ("K11 和 K33 两座各自的第 2、50 号脚", None),
            ("slots 2 and 4 on K11 and K22", None),
            ("pin 1 on each of K11 and U99", None),
            ("pin 2 or 3 on each of K11 and K33", None),
            ("pin 2 on both K11, K22 and K33", None),
            ("pins 2 and 3.5 on each of K11 and K33", None),
            ("K33.3 and K11.6, then slot 2 on the same connector", None),
        )
        run_js([("ribbon", "pins", q, want) for q, want in cases])
