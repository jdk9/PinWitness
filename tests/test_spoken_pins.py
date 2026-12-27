"""Bilingual bindings and exact plan rows, independent of topic prediction."""
import json
import re
import subprocess
import unittest

from pinwitness import analysis, lookup, native
from tests.test_lab_view import DOM, NODE
from tools import ask_lab


def board_cases():
    """Generate the oracle from the fixtures, not the resolver or the topic model."""
    root = ask_lab.ROOT/"examples"
    boards, cases = {}, []
    for name, _, current, old, _, options, *_ in ask_lab.SCENES:
        if name == "conflict":
            continue
        prior = analysis.freeze(native.load(root/old))
        doc = analysis.report(native.load(root/current),prior,diagnose=True,**options)
        boards[name] = doc, prior
        by_ref = {}
        for key in doc["pads"]:
            ref, num = key.split(".")
            by_ref.setdefault(ref,[]).append(key)
            for q in (f"{ref}#{num}", f"{ref}-{num}", f"{ref}, position {num}",
                      f"请核对 {ref} 那排第 {num} 个孔"):
                cases.append((name,"pins",q,[key]))
        for ref, keys in by_ref.items():
            row = sorted(keys,key=lambda k:int(k.split(".")[1]))
            for q,want in ((f"{ref} 的后两脚", row[-2:]),
                           (f"first and last contacts of {ref}", [row[0],row[-1]]),
                           (f"all {len(row)} positions on {ref}", row),
                           (f"{ref}，整个插座按脚号核对", row),
                           (f"all {len(row)+1} pads on {ref}",None)):
                cases.append((name,"pins",q,want))
        for fixed, pair in doc["plan"]["diagnosis"].items():
            both = [pair["current"],pair["previous"]]
            for q,want in ((f"{fixed} 的双参照",both),
                           (f"Which reference checks are for {fixed}?",both),
                           (f"{fixed} 只查基准版参照脚",both[1:]),
                           (f"only the current reference of {fixed}",both[:1]),
                           (f"{fixed} 与 ZQ97 的两个参照脚",None)):
                cases.append((name,"steps",q,want))
    return boards, cases


# An absent target means the entire request must fail, with no partial rows.
PINS = (
    ("bus","X4’s bus pair, positions 3 and 2",["X4.3","X4.2"]),
    ("bus","At the X3 end, how often is the ENABLE contact there used?",["X3.4"]),
    ("bus","The ENABLE leg from X2 to X3. How often is the ENABLE pad at X2 involved?",["X2.4"]),
    ("bus","X3's BUS_H (X3 pin 3)",None),
    ("bus","X3 pin 2 on X4",None),
    ("bus","X3 和 X4 这两排，the ENABLE pad there",None),
    ("bus","X2 和 X4 各自的第三号位",["X2.3","X4.3"]),
    ("bus","contacts #2 and #7 on X3",["X3.2","X3.7"]),
    ("bus","X2、X3 两排，分别的第 6 个触点",["X2.6","X3.6"]),
    ("bus","position 6 on X4 through X2",["X4.6","X3.6","X2.6"]),
    ("bus","X1 到 X4 的第 7 个孔",["X1.7","X2.7","X3.7","X4.7"]),
    ("bus","X3 第 3 脚到第 5 脚逐个检查",["X3.3","X3.4","X3.5"]),
    ("bus","X3 pins 5 through 3",["X3.5","X3.4","X3.3"]),
    ("bus","X3 的头两脚",["X3.1","X3.2"]),
    ("bus","X3 倒数第二个孔",["X3.6"]),
    ("bus","X2 上两个点，一个是 2，另一个是 4",["X2.2","X2.4"]),
    ("bus","我只看 X3 这排，先问它的第四脚",["X3.4"]),
    ("bus","X3 端这个 ENABLE 焊盘",["X3.4"]),
    ("bus","X4.2 (BUs_H)",None),
    ("bus","D 版 X4.2 (BUS_H)",["X4.2"]),
    ("bus","E 版 X4 第 2 脚（网名 BUS_H）",None),
    ("bus","D、E 两版，X4 上的 BUS_H",None),
    ("bus","X4 的 BUS_H（X4.2）",None),
    ("bus","X4.2 (X4.3)",None),
    ("bus","X4’s third contact (pin 4)",None),
    ("bus","X4 的 BUS_L（第二脚）",["X4.2"]),
    ("bus","X4 的 BUS_L (third contact)",None),
    ("bus","position 6 on X1 through X7",None),
    ("bus","position 2 on X1 through F3",None),
    ("bus","X3 pins 5 through 999999999999999999999",None),
    ("bus","X3 和 X4 各自的 2 号和 3 号脚",None),
    ("forward","J1 第三脚，不对，是第四脚",["J1.4"]),
    ("forward","J2 pin 3, sorry, I meant J4 pin 2",["J4.2"]),
    ("forward","J3.3. Actually, make that pin 2",["J3.2"]),
    ("forward","J3 上我指的是第四脚，刚才说成三脚了",["J3.4"]),
    ("forward","J2 or J3, pin 1",None),
    ("forward","J3 pin 2 or J4 pin 3",None),
    ("forward","J3 and J4, second position on each",["J3.2","J4.2"]),
    ("forward","first contact on both J4 and J5",["J4.1","J5.1"]),
    ("forward","third pin of J2 and of J3",["J2.3","J3.3"]),
    ("forward","from A to B, which is J5's SDA?",None),
    ("forward","Z 图 J5 的 SDA",None),
    ("ribbon","G 版 K44 的 SYNC_N （第十脚）",["K44.10"]),
    ("ribbon","F 版 K44 的 SYNC_N （第十脚）",None),
    ("ribbon","G 版 K44 的 SYNC_N （K44.11）",None),
    ("ribbon","K33 的地线",None),
    ("ribbon","K33 ground pin",None),
)

STEPS = (
    ("forward","J1’s SDA pin, which pad on J2 should have continuity?",["P013"]),
    ("forward","J1’s SDA pin, which pad on J3 should have continuity?",None),
    ("forward","J1’s SDA pin, which pad on J2 should not have continuity?",None),
    ("forward","J1 的第三脚到 J2 的哪个脚不应导通？",None),
    ("forward","从 J2 向 J3 核对 SDA",["P014"]),
    ("forward","J2 的 2、4 脚，分别跟 J3 上哪只脚是同网？",["P002","P010"]),
    ("forward","J5 第三位的双参照，对着 J4 读哪两行？",["P012","W001"]),
    ("forward","J5 端，从 P012 切换到 W001 的共有脚",["P012","W001"]),
    ("forward","J4 端，从 P012 切换到 W001 的共有脚",None),
    ("forward","Switch from P012 to W001, do they have a common contact?",["P012","W001"]),
    ("ribbon","K44 上第三、第四脚",["P035"]),
    ("ribbon","K11.12, which contact on K22 has continuity?",None),
    ("ribbon","Test TRIG from K11 over to K22",["P026"]),
    ("ribbon","K44，具体是 11 和 10 两个脚，各应配 K33 上哪只脚同网",["P025","P022"]),
    ("serial","CN3 pins 2 and 5, which contacts on CN4 should have continuity with each?",["P010","P013"]),
    ("serial","CN3 pins 2 and 5, which contacts on CN4 should have continuity?",None),
    ("serial","CN4@UART_TX to CN3@UART_TX",["P013"]),
    ("serial","R 版 CN4 的 UART_TX 对 CN3 的 UART_TX",["W002"]),
    ("serial","Is there a common pin if we switch from P013 to W001?",["P013","W001"]),
    ("bus","Which two ground contacts does P014 call for?",["P014"]),
    ("forward","J2 第 3 个孔对 J1 的同号孔",["P013"]),
    ("forward","J1 第 1 脚和第三脚，分别到 J2 同号脚",["P005","P013"]),
    ("forward","J1 pins 3 and 2, each to the same-numbered mate on J2",["P013","P001"]),
    ("forward","J1 pin two against the same pin at J2",["P001"]),
    ("forward","J1.1 to J2, same pin",["P005"]),
    ("forward","position 4 on J1 versus J2, position 4",["P009"]),
    ("forward","Check the 3V3 leg from J3 to J4",["P003"]),
    ("forward","J4.3 and the same pin on J5",["W001"]),
    ("forward","J5.3 vs J4.3 (current reference)",None),
    ("forward","J5.3 vs J4.3 (previous reference)",["W001"]),
    ("forward","J5 第三脚分别与 J4 的 4、3 两脚比",["P012","W001"]),
    ("forward","J4 的3、4脚分别跟 J5 第3脚比",["W001","P012"]),
    ("forward","P001. Oops, make that P003.",["P003"]),
    ("forward","W001，不对，更正为 W002",["W002"]),
    ("forward","P001: J1 pin 2 to J2 pin 2, P013: J1 pin 3 to J2 pin 3",["P001","P013"]),
    ("forward","P013: J1 pin 2 to J2 pin 2, P001: J1 pin 3 to J2 pin 3",None),
    ("forward","J1 pin 3 to J2 pin 3 (P001), J1 pin 2 to J2 pin 2 (P013)",None),
    ("forward","J5.3 and J5.4 each",None),
    ("forward","J1 pins 1 and 2 to the same pin on J2",None),
    ("forward","J1 pin 1 to the same pin on J1",None),
    ("forward","J1 pin 1 to the same pin on J9",None),
    ("forward","J1 和 J2 都没标脚号",None),
    ("forward","J1.3 or J2.3",None),
    ("forward","P001 or P003",None),
    ("forward","Is either P001 or W001 still blank?",["P001","W001"]),
    ("forward","P003 或者 P007 有没有跳过的？",["P003","P007"]),
    ("forward","Should I probe either P003 or P007 next?",None),
    ("forward","P991",None),
    ("forward","J1.3 against terminal 94",None),
    ("forward","J1.3 to another contact on J2",None),
    ("forward","J1.3 to VCC",None),
    ("forward","J1.3 to invalid terminal",None),
    ("forward","J1.3 to pin",None),
    ("forward","J1.3 →",None),
    ("forward","J1，第 99 个孔和 J1.3",None),
    ("forward","J1.3 to pin #3",None),
    ("forward","J1.3 → J1.3",None),
    ("forward","J1.3 to the same pin on J4",None),
    ("forward","J5.3 的双参照，P020 和 W001",None),
    ("forward","J1.2 的两个参照点",None),
    ("serial","CN4.2 to each of CN3 pins 5 and 2",["P013","W001"]),
    ("serial","CN4.2 和 CN3 的2、5脚逐一比",["W001","P013"]),
    ("serial","CN4.2 和 CN3 的2、3脚逐一比",None),
    ("serial","CN2 到 CN3 那条地线",["P003"]),
    ("serial","the transmit path between CN1 and CN2",None),
    ("ribbon","K44 上的 ARM 测到 TRIG",["P035"]),
    ("ribbon","the return path between K11 and K22",["P017"]),
    ("ribbon","the ground run between K11 and K22",None),
    ("ribbon","the ARM run between K33 and K44",None),
    ("bus","the ENABLE trace between X2 and X3",["P009"]),
    ("bus","X3 首尾两脚",["P014"]),
    ("bus","X4 第一和最后一脚",["P016"]),
    ("bus","X4 第三脚 按当前和基准参照",["P004","W002"]),
    ("bus","X4.2 和 X4.3 各自的双参照",["P007","W001","P004","W002"]),
)

DIRECT = [(f"Ｊ５．３{sep}j4.3",["J5.3","J4.3"])
          for sep in ("和","，",", ","与","以及","/"," & ","+","、"," AND ")] + [
    ("J5.3，j5.3 与 J4.4 / J1.1",["J5.3","J4.4","J1.1"]),
    ("J5.3 和 ZQ17.9",None),
    ("J5.3 和 J4.3 读数呢？",[]),
    ("J5.3 and J4.3?",[]),
    ("P001, J5.3 and J4.3",[]),
    ("J5.3; J4.3",[]),
    ("J5.3 到 J4.3",[]),
    ("J5.3 and J4.3, ",[]),
    ("请只列 J5.3 和 J4.3",[]),
]

HINT = "方向描述不能确定真实收发端或唯一焊盘。%s请注明版本、插座位号和完整网名或脚号。"
HINTS = (
    ("On CN4, identify the transmit contact. Compare to CN3.", "当前图纸中 CN4 的相关网名有 UART_RX、UART_TX。"),
    ("Which is the receive pin on CN1?", "当前图纸中 CN1 的相关网名有 UART_RX、UART_TX。"),
    ("S 版 CN3 的接收脚", "当前图纸中 CN3 的相关网名有 UART_RX、UART_TX。"),
    ("R 版 CN3 的发送脚", ""),
    ("CN9 的发送脚", ""),
    ("Where is the transmit pin?", ""),
    ("只查一下接收脚", ""),
    ("CN3 和 CN4 各自的接收脚", ""),
    ("CN1 的发送脚和 CN3 的接收脚", ""),
)


def run_js(cases):
    # Instrument only this in-memory copy of the offline desk, leaving the
    # production HTML and all topic decisions untouched.
    html = ask_lab.build_ask().decode()
    payload, = re.findall(r'<script id="data" type="application/json">(.*?)</script>',html,re.S)
    script, = re.findall(r"<script>(.*?)</script>", html, re.S)
    script = script.replace("  change();", """  change(); globalThis.resolve={
      pins:q=>namedPads(q,false,true),
      steps:q=>related(q).map(row=>row.id),
      hint:q=>{try {related(q);return ""} catch (err) {return err.message}},
      direct:q=>{
        $("question").value=q;run();
        if($("topic").textContent!==data.label.pin) return [];
        return [...$("raw").textContent.matchAll(/--pin ([A-Za-z0-9.]+)/g)].map(m=>m[1]);
      },
      pair:q=>namedPair(q)?.sort()
    };""")
    keys = re.findall(r'\bid="([^"]+)"',html.split("<script")[0])
    setup = DOM + """
const $=id=>ids.get(id);
document.querySelectorAll=()=>[];
Element.prototype.addEventListener=function(name,fn){this["on"+name]=fn};
""" + "for(const id of "+json.dumps(keys+["data"])+")new Element().id=id;\n"
    setup += '$("data").textContent='+json.dumps(payload)+';\n$("scene").value="forward";\n'
    checks = "const cases="+json.dumps(cases)+";\n"+r"""
for (const [scene,kind,q,want] of cases) {
  if ($("scene").value!==scene) {$("scene").value=scene;$("scene").onchange()}
  if (kind==="direct" && want===null) {
    assert.deepEqual(resolve.direct(q),[],q);
    assert.match($("notice").textContent,/焊盘/);
    assert.equal($("raw").textContent,"");
  } else if (want===null) assert.throws(()=>resolve[kind](q),/步骤|位号|脚|焊盘|范围|网名|版本|点对|计划/,q);
  else assert.deepEqual(resolve[kind](q),want,q);
}
"""
    proc = subprocess.run([NODE,"-"], input=setup+script+"\n"+checks,
                          encoding="utf-8",capture_output=True,timeout=30)
    if proc.returncode:
        raise AssertionError(proc.stderr[-1500:])


class SpokenPins(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.boards, cls.cases = board_cases()
        cls.cases.extend((scene, "pins", q, want) for scene,q,want in PINS)
        cls.cases.extend((scene, "steps", q, want) for scene,q,want in STEPS)
        cls.cases.extend(("forward", "direct", q, want) for q,want in DIRECT)
        cls.cases.extend(("serial","hint",q,HINT%names) for q,names in HINTS)
        cls.cases.append(("bus","pair","is BUS_H shorted to ground in the isolation list?",["BUS_H","GND"]))

    def test_contacts_and_rows(self):
        for scene,kind,q,want in self.cases:
            doc,prior = self.boards[scene]
            with self.subTest(scene=scene,q=q):
                try:
                    if kind=="pins":
                        actual=lookup.mentioned(q,doc["pads"],networks=True,prior=prior,current=doc["name"])
                    elif kind=="direct":
                        actual=lookup.pin_expression(q,set(doc["pads"]),doc["pads"])
                    elif kind=="hint":
                        with self.assertRaises(native.BoardError) as error:
                            lookup.requested(q,doc,prior=prior)
                        actual=str(error.exception)
                    elif kind=="pair":
                        actual=lookup.named_pair(q,lookup.workload(doc))["nets"]
                    else:
                        actual=lookup.requested(q,doc,prior=prior)
                except native.BoardError:
                    if want is not None:
                        raise
                else:
                    self.assertEqual(actual,want)

    def test_no_designator_or_pin_gaps_are_filled_in(self):
        board={"HT6.1":{"net":"GND"},"HT6.3":{"net":"SENSE"},"HT8.1":{"net":"DGND"}}
        for q in ("HT6 的首尾脚", "position 1 on HT6 through HT8", "HT6 的地线",
                  "HT6 串到 HT8 同号脚", "HT6 第 2 脚", "HT6 pins 1 through 3"):
            with self.subTest(q=q), self.assertRaises(native.BoardError):
                lookup.mentioned(q,board,networks=True)

    def test_literal_bus_net_and_partial_baseline(self):
        board={"HT6.1":{"net":"BUS"},"HT6.2":{"net":"DATA"},"HT6.3":{"net":"GND"}}
        self.assertEqual(lookup.mentioned("HT6’s BUS pin",board,networks=True),["HT6.1"])
        self.assertEqual(lookup.mentioned("HT6 第1脚对 HT8 同号脚",[*board,"HT8.1"]),["HT6.1","HT8.1"])
        with self.assertRaises(native.BoardError):
            lookup.mentioned("HT6's bus pair, positions 2 and 3",board,networks=True)
        lock={"name":"V","pins":board,"refs":["HT6"]}
        self.assertEqual(lookup.mentioned("V 版 HT6 的 GND",board,networks=True,prior=lock),["HT6.3"])
        with self.assertRaises(native.BoardError):
            lookup.mentioned("V 版 HT6 的地线",board,networks=True,prior=lock)

    def test_direction_is_not_a_net_or_a_reading(self):
        board={f"HT8.{i}":dict(net=net) for i,net in enumerate(
            ("TXD","RADIO_RX","TXD","TX0","SPI_TX","TX1","CONTEXT","UART_TX<script>"),1)}
        board["HT9.1"]={"net":"USART_RX"}
        with self.assertRaises(native.BoardError) as error:
            lookup.mentioned("Which transmit pin on HT8?",board,networks=True)
        self.assertEqual(str(error.exception),HINT%"当前图纸中 HT8 的相关网名有 RADIO_RX、SPI_TX、TX0、TX1等。")
        self.assertEqual(lookup.mentioned("HT8@SPI_TX",board,networks=True),["HT8.5"])
        self.assertEqual(lookup.mentioned("Does HT8 transmit data?",board,networks=True),[])

    @unittest.skipUnless(NODE, "Node.js required to test the offline app")
    def test_same_results_in_desk(self):
        run_js(self.cases)
