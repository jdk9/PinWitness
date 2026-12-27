"""A row restriction, a pad restriction and the recorded state are independent."""
import unittest

from pinwitness import lookup, native
from tests import test_transfer_desk as desk
from tests.test_spoken_pins import NODE, board_cases, run_js
from tools import practical


RELAY = (
    ("P001、P003 两项中，只看涉及 RM12.4 的实测记录，有哪些与设计不符？", None),
    ("Among P001 and P003, only show mismatches involving RM12.4", None),
    ("P001 到 P004 中，只看涉及 RM12.4 的实测记录", ["P002"]),
    ("P001 到 P004 中只看涉及 RM12.4 的实测记录", ["P002"]),
    ("P002、W002 里只看 RC2.6 的读数，哪些与设计不符？", ["W002"]),
    ("Within P001 through P004, only show readings for pin 4 on RM12", ["P002"]),
    ("P001 到 P004 中，只看 RM12 的第四脚的实测记录", ["P002"]),
    ("Readings at RM12.4 for P001 through P004", ["P002"]),
    ("P001-P004, readings for RM12.4", ["P002"]),
    ("P004 至 P001 中只看 RC2.6 的读数", ["P004", "P003"]),
    ("P001 至 P004 中只看 RC2.2 到 RM12.4 这一对", ["P002"]),
    ("P001 至 P004 中只看 RC2.6 到 RM12.4 这一对", None),
    ("Among P002, P999 and W002, only show readings involving RC2.6", None),
    ("P002 和 P999 范围内，只看涉及 RM12.4 的记录", None),
)

LINE = (
    ("P012 与 W001 中，只看 J4.3 的读数", ["W001"]),
    ("P012 对 J4.3，W001 对 J4.4，这两项填了什么？", None),
    ("P012 at J4.3 and W001 at J4.4 readings", None),
    ("J4.3 对应 P012，J4.4 对应 W001，填了什么？", None),
    ("P012 触点 J4.3 和 W001 触点 J4.4 实测记录", None),
    ("P012 (J4.3), W001 (J4.4) readings", None),
    ("P012 对 J5.3 和 J4.3，W001 对 J5.3 和 J4.4 读数", None),
    ("P012 at J5.3 to J4.3 and W001 at J5.3 to J4.4 readings", None),
    ("P012 对 J4.4，W001 对 J4.3，这两项填了什么？", ["P012", "W001"]),
    ("P012 at J4.4 and W001 at J4.3 readings", ["P012", "W001"]),
    ("P012（J5.3 接 SDA）读数", None),
    ("P012 (J5.3 connected to SDA) readings", None),
    ("P012（J5.3 接 SCL，第 250 行）读数", None),
    ("P012（J5.3 第 249 行，接 SDA）读数", None),
    ("P012（J5.3 接 SCL，映射行 249）读数", ["P012"]),
    ("P012（J5.3 / SDA）读数", None),
    ("P012（J5.3 接 SCL）读数", ["P012"]),
    ("P012（A 版 J5.3 接 SDA）读数", ["P012"]),
    ("A 版 P012（J5.3 接 SDA）读数", ["P012"]),
    ("P012 与 W001 的公共触点是 J4.3？", None),
    ("P012（J5.3 接 J4.4）读数", ["P012"]),
    ("J5.3 与 J4.4 对应的第 250 行和 241 行，实测读数", None),
    ("J5.3 与 J4.4 对应的第 241 行和 249 行，实测读数", None),
    ("J5.3 与 J4.4 对应的第 249 行和 241 行，实测读数", ["P012"]),
    ("J5.3 and J4.4 on lines 250 and 241, readings", None),
    ("J5.3 (line 249) to J4.4 (line 241) readings", ["P012"]),
)


class Intersection(unittest.TestCase):
    def test_scoped_steps_and_local_claims(self):
        boards, _ = board_cases()
        cases = [(scene, "steps", q, expected) for scene, rows in (("relay", RELAY), ("forward", LINE))
                 for q, expected in rows]
        for scene, _, q, expected in cases:
            doc, prior = boards[scene]
            with self.subTest(question=q):
                if expected is None:
                    with self.assertRaises(native.BoardError):
                        lookup.requested(q, doc, prior=prior)
                else:
                    self.assertEqual(lookup.requested(q, doc, prior=prior), expected)
        if NODE:
            run_js(cases)

    def test_no_overlap_is_different_from_zero_mismatches(self):
        questions = [RELAY[0][0], RELAY[4][0],
                     "P001 到 P004 中，只看涉及 RM12.2 的实测记录，哪些与设计不符？"]
        cases = [("relay", "zh", q, "log") for q in questions]
        result = list(desk.local_rows(cases, practical.BOARDS))
        self.assertEqual(result[0][0]["exit"], 2)
        self.assertIn("指定步骤范围内", result[0][0]["stderr"])
        self.assertFalse(result[0][1])
        for (meta, answer), within, expected in zip(result[1:], (["W002"], ["P004"]), (["W002"], [])):
            self.assertEqual(meta["exit"], 0)
            self.assertEqual(answer["logFilter"]["within"], within)
            self.assertEqual([row["id"] for row in answer.get("detail", [])], expected)
        if NODE:
            self.assertEqual(desk.compare(self, cases, result), len(cases))
