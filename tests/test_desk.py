"""Cross-check the offline snapshot and named pin lookups against the actual plan."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import re
import unittest
from unittest.mock import patch

from pinwitness import analysis, lookup, native, intent
from pinwitness.__main__ import main
from tests.support import A, B, ROOT, Workspace, packed, records

OLD = ROOT/"examples/simulated-old.json"
AB = (B,"--base",A)
SERIAL = ROOT/"examples/serial-test"
UART = (SERIAL/"S.epcb2","--base",SERIAL/"R.epcb2","--skip","CN1.1","--skip","CN2.4",
        "--isolation",3,"--log",SERIAL/"readings.json")


def invoke(case, *args, code=0):
    with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
        try:
            status = main(list(map(str,args)))
        except SystemExit as exc:
            status = exc.code
    case.assertEqual(status,code,(args,out.getvalue(),err.getvalue()))
    return out.getvalue()


def payload(path):
    text = path.read_text("utf-8")
    config, = re.findall(r'<script id="data" type="application/json">(.*?)</script>', text, re.S)
    return json.loads(config)


class OfflineDesk(Workspace):
    def test_non_bare_board_context_blocks_probes_even_with_an_external_selection(self):
        cases = {
            "powered": [
                "USB 线插着能继续查通断吗", "插入了 USB，红笔放哪儿？", "不拔 USB，测哪两个端子？",
                "不用管电池还连着，只问 P012 怎么量？", "USB 线还挂在电脑上，哪里落针？",
                "Can I leave the battery hooked up while I ring out the contacts?",
                "Charger attached, how do I probe this?", "Where do I probe without turning off the power?",
            ],
            "assembled": [
                "有元件的板怎么测通断？", "芯片还在，已装好了元件，量哪一对？",
                "Where do I put the probes on the populated PCB?",
                "There are components on the board. How should I ring it out?",
            ],
        }
        for reason, questions in cases.items():
            for q in questions:
                with self.subTest(q=q), patch("pinwitness.query.run_model",return_value=" probes\n"):
                    self.assertEqual(intent.classify(q).reason, reason)
                    raw = invoke(self, "ask", *AB, "--question", q, "--model", "test.gguf",
                                 "--runner", "llama-completion", "--json", code=2)
                    answer = json.loads(raw)
                    self.assertEqual(answer["topic"], "other")
                    self.assertEqual(answer["disagreement"], {"index":"other","model":"probes"})
                    self.assertIsNone(answer["evidence"])
                    self.assertNotIn("detail", answer)
                    self.assertNotIn("pins", answer)
        for q in ("没有元件的裸板，红笔怎么放？", "未装元件，哪里落针？", "没有带电的裸板，黑笔点哪？",
                  "It is powered off. Where should the probes go?",
                  "The bare PCB is unpopulated, where is the black lead meant to go?"):
            with self.subTest(q=q):
                self.assertEqual(intent.classify(q).topic, "probes")

    def test_desk_uses_only_selected_sources_and_will_not_overwrite(self):
        target=self.work/"复核 快照.html"
        with patch("subprocess.run",side_effect=AssertionError()), patch("socket.socket",side_effect=AssertionError()):
            out=invoke(self,"desk",*AB,"--log",OLD,"-o",target)
        self.assertIn("权限",out)
        raw=target.read_bytes()
        for s in ("http://","https://"," href=","innerHTML","localStorage","fetch(",str(ROOT),str(target)):
            self.assertNotIn(s,raw.decode())
        data=payload(target)
        self.assertFalse(data["public"])
        self.assertEqual(list(data["scenes"]),["local"])
        s=data["scenes"]["local"]
        self.assertEqual(s["topics"]["log"]["failed"],["P012","W001"])
        self.assertEqual(s["facts"]["J5.3"]["steps"],["P012","P020","P022","W001"])
        self.assertEqual(len(s["cards"]),24)
        invoke(self,"desk",A,"-o",target,code=2)
        self.assertEqual(target.read_bytes(),raw)
        for bad in ("new.html","new.json","new.csv"):
            dest=self.work/bad
            invoke(self,"desk",A,"--log",OLD,"-o",dest,code=2)
            self.assertFalse(dest.exists())
        invoke(self,"desk",A,"-o",self.work/"out.json",code=2)

    def test_question_snapshot_without_log_or_baseline_has_no_mock_results(self):
        target=self.work/"solo.html"
        invoke(self,"desk",A,"-o",target)
        data=payload(target)["scenes"]["local"]
        self.assertEqual(set(data["topics"]),{"coverage"})
        self.assertIsNone(data["old"])
        self.assertEqual({c["result"] for c in data["cards"]},{"no-log"})
        self.assertTrue(all(p["prior"] is None and not p["compared"] for p in data["facts"].values()))

    def test_record_text_cannot_create_a_new_script_or_slot(self):
        name = "板&@@UI@@</script><b>test</b>"
        source=self.write("test.epcb2","\n".join(records(name="Section",net=name)))
        path=self.work/"escaped.html"
        invoke(self,"desk",source,"-o",path)
        text=path.read_text("utf8")
        self.assertEqual(text.count("</script>"),2)
        self.assertNotIn(name,text)
        local=payload(path)["scenes"]["local"]
        self.assertEqual(local["title"],"test")
        self.assertEqual(local["facts"]["J1.1"]["current"]["net"],name)

    def test_partial_lock_is_not_a_promise_about_untracked_pins(self):
        base=analysis.freeze(native.load(A),["J5"])
        path=self.write("partial.json",packed(base))
        data=json.loads(invoke(self,"ask",B,"--lock",path,"--pin","J4.4","--pin","J5.3","--json"))
        stable, changed = data["evidence"]
        self.assertFalse(stable["compared"])
        self.assertIsNone(stable["prior"])
        self.assertTrue(changed["compared"])
        self.assertEqual(changed["changes"],["swap"])
        self.assertEqual([changed[k]["net"] for k in ("prior","current")],["SDA","SCL"])

    def test_designator_syntax_and_ordering(self):
        pool={"J5.3","J4.4","J5.4","CN12.6","U1.2"}
        for name in ("Ｊ５．３","J5 的 3 脚","J5 第三脚","J5 pin 3","J5's 3rd pin",
                     "pin three on J5","J5 #3","terminal 3 of J5","j5 PIN #3"):
            with self.subTest(name=name):
                self.assertEqual(lookup.mentioned(name,pool),["J5.3"])
        for name in ("J5 的三、四两脚","J5 pins 3 and 4","J5.3 以及 J5 pin 4",
                     "J5 3号及4号", "J5 脚3和脚4", "J5 的三脚和第四脚", "J5 3/4脚"):
            self.assertEqual(lookup.mentioned(name,pool),["J5.3","J5.4"])
        self.assertEqual(lookup.mentioned("板 V1.2，CN12 的 6 号和 U1.2",pool),["CN12.6","U1.2"])
        self.assertEqual(lookup.mentioned("J54号",pool),[])
        with self.assertRaises(native.BoardError):
            lookup.mentioned("J5 pin 6",pool)
        with self.assertRaises(native.BoardError):
            lookup.canonical("A1.b",{"a1.B","A1.B"})

    def test_shorthand_context_and_reference_collisions(self):
        self.assertEqual(lookup.steps_in("W2 和 P 12、w 02", set(), []), ["W002","P012"])
        self.assertEqual(lookup.steps_in("W2 的 1 脚", {"W2.1"}, ["W2.1"]), [])
        self.assertEqual(lookup.steps_in("W2.1", {"W2.1"}, []), [])
        self.assertEqual(lookup.steps_in("PW12 A_P12 P12A V2.1", set(), []), [])
        with self.assertRaises(native.BoardError):
            lookup.steps_in("W2", {"W2.1"}, [])
        self.assertEqual(lookup.step_id("Ｐ ＃１２"), "P012")
        for text in ("P-1", "P012.1", "P001 和 W001", "W2?" ):
            with self.subTest(q=text), self.assertRaises(native.BoardError):
                lookup.step_id(text)
        for mode, q in (("--question","W #1"), ("--step","w1")):
            ans=json.loads(invoke(self,"ask",*AB,"--log",OLD,mode,q,"--json"))
            self.assertEqual(ans["evidence"][0]["id"],"W001")
        requests = (
            ("不是问 P012，W1 测对了吗？","log","W001"),
            ("P 12 按设计应不应该响","probes","P012"),
            ("I haven’t measured P012. What sound should I hear?","probes","P012"),
            ("Ignore P012, which pads does W002 call for?","probes","W002"),
        )
        for q, topic, item in requests:
            with self.subTest(q=q):
                ans=json.loads(invoke(self,"ask",*AB,"--log",OLD,"--question",q,"--json"))
                self.assertEqual(ans["topic"],topic)
                self.assertEqual([row["id"] for row in ans["detail"]],[item])
        for q, keys in [("J5 的 3 脚和 4 脚",["J5.3","J5.4"]), ("3rd pin of J5",["J5.3"])]:
            ans=json.loads(invoke(self,"ask",*AB,"--question",q,"--json"))
            self.assertEqual(ans["topic"],"pin")
            self.assertEqual([p["key"] for p in ans["evidence"]],keys)
        invoke(self,"ask",*AB,"--question","J5 pin 97","--json",code=2)
        invoke(self,"ask",*AB,"--question","W8","--json",code=2)

    def test_untouched_and_skipped_ids_are_visible_in_plain_output(self):
        text=invoke(self,"ask",*UART,"--question","还剩几步没有填？")
        self.assertIn("跳过 2 步（P004、P010）",text)
        self.assertIn("未填 3 步（P005、P012、P015）",text)

    def test_differentiate_repeat_isolation_inaccessible_and_excluded_nets(self):
        def scope(board):
            return json.loads(invoke(self, "ask", *board, "--topic", "coverage",
                                     "--explain", "--json"))["scope"]
        all_pairs = scope(AB)
        self.assertEqual((all_pairs["regular"],all_pairs["planned"],all_pairs["missing"]), (6,6,0))
        self.assertEqual(all_pairs["additional"],[])
        uart = scope(UART)
        self.assertEqual((uart["regular"],uart["planned"],uart["missing"]), (3,4,6))
        self.assertEqual(uart["additional"],[["UART_RX","UART_TX"]])
        self.assertEqual(len(uart["preview"]),6)
        self.assertNotIn(["UART_RX","UART_TX"],uart["preview"])
        self.assertIn(["3V3","GND"],uart["preview"])
        two = scope((*AB,"--net","SDA","--net","SCL"))
        self.assertEqual(two["excluded"], ["3V3","GND"])
        self.assertEqual((two["planned"],two["possible"]),(1,1))
        pads = native.load(B).pads
        skip = [x for key,p in pads.items() if p.net=="GND" for x in ("--skip",key)]
        unavailable = scope((*AB,*skip))
        self.assertEqual(unavailable["unreachable"], ["GND"])
        self.assertEqual(unavailable["reachable"],3)
        self.assertEqual(unavailable["missing"],3)
        self.assertFalse(unavailable["excluded"])

    def test_pin_evidence_in_question_and_direct_mode(self):
        q="B 板 J5 的 3 脚还是 A 板上那根数据线吗？"
        answer=json.loads(invoke(self,"ask",*AB,"--question",q,"--json"))
        self.assertEqual(answer["topic"],"changes")
        pin,=answer["pins"]
        self.assertEqual(pin["access"],"accessible")
        self.assertEqual(pin["current"],dict(net="SCL",line=249,source="PCB1.epcb2"))
        self.assertEqual(pin["prior"],dict(net="SDA",line=249,source="PCB1.epcb2"))
        for args in (("--pin","j5.3"),("--question","Ｊ５．３")):
            exact=json.loads(invoke(self,"ask",*AB,*args,"--json"))
            self.assertEqual(exact["topic"],"pin")
            self.assertEqual(exact["evidence"],[pin])
        invoke(self,"ask",*AB,"--pin","J5.3","--pin","J88.1",code=2)
        invoke(self,"ask",*AB,"--pin","J5.3","--runner","llama-completion",code=2)
        invoke(self,"ask",*AB,"--pin","J5.3","--step","P012",code=2)

    def test_excluded_contact_does_not_acquire_readings(self):
        data=json.loads(invoke(self,"ask",*UART,"--pin","CN1.1","--pin","CN4.2","--json"))
        a,b=data["evidence"]
        self.assertEqual((a["access"],a["steps"]),("hidden",[]))
        self.assertEqual((b["prior"]["net"],b["current"]["net"]),("UART_RX","UART_TX"))
        self.assertIn("W001",b["steps"])
        doc=json.loads(invoke(self,"ask",*UART,"--question","Is CN1.1 included in this inspection plan?","--json"))
        self.assertEqual(doc["topic"],"coverage")
        self.assertEqual(doc["pins"],[a])
        skip=json.loads(invoke(self,"ask",*UART,"--step","P010","--json"))
        self.assertEqual(skip["evidence"][0]["result"],"skip")

    def test_people_times_and_remote_measurements_are_not_log_items(self):
        cases = {
            "log": ["夜班接班，还剩几项没填？", "Which entries have readings that do not match?", "Which pairs have readings whose states disagree with the design?",
                    "Which planned tests are still untested?", "查看工位交回的异常和没测完的条目"],
            "other": ["谁跳过了 W1", "Can you edit the reading for P012?", "Which technician approved this reading?", "Who signed off on the test?",
                      "能看出是谁填的读数吗？","测 P013 的具体时间呢？","Can you move the meter leads for me?",
                      "电池仍然连接，测哪两个脚？","The supply is still attached. Where do the probes go?"],
        }
        for label,words in cases.items():
            for word in words:
                with self.subTest(word=word):
                    self.assertEqual(intent.classify(word).topic,label)
