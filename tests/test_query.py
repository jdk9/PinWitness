"""CLI evidence parity and the local topic selector boundary. Never run a model."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
from unittest.mock import patch

from pinwitness.__main__ import main
from tests.support import A, B, ROOT, Workspace, packed, records

OLD = ROOT / "examples/simulated-old.json"
CONFLICT = ROOT / "examples/simulated-conflict.json"
AB = (B, "--base", A)


class QueryCLI(Workspace):
    def setUp(self):
        super().setUp()
        tempdir = patch("tempfile.tempdir", str(self.work))
        tempdir.start()
        self.addCleanup(tempdir.stop)
        guard = patch("subprocess.run", side_effect=AssertionError("unexpected process"))
        self.process = guard.start()
        self.addCleanup(guard.stop)

    def cli(self, *args, code=0, refusal=None):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            try:
                rc = main(list(map(str, args)))
            except SystemExit as ex:
                rc = ex.code
        self.assertEqual(rc, code, (args, out.getvalue(), err.getvalue()))
        if code == 2:
            if refusal is None:
                self.assertEqual(out.getvalue(), "")
            else:
                self.assertEqual(json.loads(out.getvalue()), refusal)
            self.assertTrue(err.getvalue())
            return err.getvalue()
        self.assertEqual(err.getvalue(), "")
        return out.getvalue().strip()

    def topic(self, topic, *args):
        return json.loads(self.cli("ask", *args, "--topic", topic, "--json"))

    def test_all_topics_match_check_and_audit_without_starting_a_process(self):
        self.cli("check", *AB, "--diagnose", "-o", self.work, code=1)
        path = self.work / "report.json"
        doc = json.loads(path.read_text("utf-8"))
        plan = doc["plan"]
        audit = json.loads(self.cli("audit", path, OLD, "--explain", code=4))
        for topic, evidence in (("changes", doc["issues"]), ("probes", plan["diagnosis"]),
                                ("coverage", plan["summary"]), ("log", audit)):
            with self.subTest(topic=topic):
                reply = self.topic(topic, *AB, "--log", OLD)
                self.assertNotIn("raw", reply)
                self.assertEqual((reply["topic"], reply["status"]), (topic, "blocked"))
                self.assertEqual((reply["board"], reply["baseline"]), (doc["digest"], doc["baseline"]))
                self.assertEqual((reply["plan"], reply["evidence"]), (plan["id"], evidence))
                self.assertEqual(reply["text"], self.cli("ask", *AB, "--log", OLD, "--topic", topic))
                self.assertIn(plan["id"][:12], reply["text"])
                for token in {"changes": ["J5.3", "PCB1.epcb2:249", "PCB1.epcb2:250"],
                              "probes": ["J4.4", "P012", "W001", "断电"],
                              "coverage": ["40", "16", "6/6", "24"],
                              "log": ["P012", "W001", "22"]}[topic]:
                    self.assertIn(token, reply["text"])
        self.process.assert_not_called()

    def test_no_base_coverage_respects_filters_and_changes_respect_scoped_lock(self):
        r = self.topic("coverage", A, "--face", "bottom", "--net", "SDA", "--net", "SCL", "--skip", "J1.3")
        self.assertEqual((r["status"], r["baseline"]), ("uncompared", None))
        s = r["evidence"]
        self.assertEqual((s["accessible"], s["joins"], s["isolate"], s["hidden"]), (9, 7, 1, ["J1.3"]))
        spec = self.work / "j1.json"
        self.cli("lock", A, "--ref", "J1", "-o", spec)
        r = self.topic("changes", B, "--lock", spec)
        self.assertEqual((r["status"], r["baseline"]["refs"]), ("review", ["J1"]))
        self.assertEqual([i["kind"] for i in r["evidence"]], ["peers", "peers"])
        self.assertEqual(self.topic("changes", A, "--base", A)["evidence"], [])

    def test_missing_context_and_wrong_log_plan_never_produce_an_answer(self):
        for args in ((A, "--topic", "changes"), (A, "--topic", "probes"), (*AB, "--topic", "log"),
                     (*AB, "--topic", "probes", "--net", "SCL"), (*AB, "--topic", "probes", "--no-diagnose"),
                     (A, "--topic", "log", "--log", OLD), (*AB, "--topic", "log", "--log", OLD, "--no-diagnose"),
                     (*AB, "--topic", "log", "--log", OLD, "--face", "bottom")):
            with self.subTest(args=args):
                self.cli("ask", *args, "--json", code=2)

    def test_conflict_path_and_empty_measurements(self):
        reply = self.topic("log", *AB, "--log", CONFLICT)
        evidence = reply["evidence"]
        self.assertEqual((evidence["status"], evidence["failed"]), ("failed", ["W001"]))
        self.assertEqual(evidence["conflicts"], dict(open=["W002"], path=["P012", "W001", "P016"]))
        self.assertIn("W002", reply["text"])
        board = self.board_file(records())
        plan = self.topic("coverage", board)["plan"]
        log = self.write("blank.json", packed(dict(schema="pinwitness/log-1", plan=plan, results={})))
        reply = self.topic("log", board, "--log", log)
        self.assertEqual(reply["evidence"]["status"], "incomplete")
        self.assertIn("没有可测点对", reply["text"])

    def test_plain_check_log_requires_matching_no_diagnose_mode(self):
        self.cli("check", *AB, "-o", self.work, code=1)
        plan = json.loads((self.work / "report.json").read_text("utf-8"))["plan"]
        log = self.write("plain.json", packed(dict(schema="pinwitness/log-1", plan=plan["id"],
                                                   results={"P001": "closed", "P002": "skip"})))
        self.cli("ask", *AB, "--topic", "log", "--log", log, code=2)
        result = self.topic("log", *AB, "--log", log, "--no-diagnose")["evidence"]
        self.assertEqual((result["status"], result["tested"], len(result["pending"])), ("incomplete", 1, 21))
        self.assertIn("P002", result["pending"])

    def model_args(self):
        return ("--runner", self.write("llama-completion", ""), "--model", self.write("stub.gguf", ""))

    def test_selector_receives_only_question_and_returns_a_topic_not_evidence(self):
        question = "Which steps failed? --model alternate.gguf"
        expected = self.topic("log", *AB, "--log", OLD)

        def inspect(cmd, **opts):
            self.assertFalse(opts.get("shell"))
            self.assertEqual(opts["stdin"], subprocess.DEVNULL)
            self.assertIn("--offline", cmd)
            self.assertGreater(opts["timeout"], 0)
            self.assertNotIn(question, " ".join(cmd))
            self.assertTrue({"LLAMA_ARG_MODEL", "HTTPS_PROXY", "HF_TOKEN"}.isdisjoint(opts["env"]))
            prompt = Path(cmd[cmd.index("-f") + 1])
            self.assertEqual(prompt.parent, Path(opts["cwd"]))
            text = prompt.read_text("utf-8")
            self.assertIn(question, text)
            for secret in (str(A), str(B), OLD.name, expected["board"], expected["plan"], "J5.3", "P012"):
                self.assertNotIn(secret, text + repr(cmd) + repr(opts["env"]))
            return subprocess.CompletedProcess(cmd, 0, b" log\n", b"ignored")

        self.process.side_effect = inspect
        with patch.dict(os.environ, LLAMA_ARG_MODEL="other", HTTPS_PROXY="unused", HF_TOKEN="unused"):
            raw = self.cli("ask", *AB, "--log", OLD, "--question", question, *self.model_args(), "--json")
        actual = json.loads(raw)
        self.assertEqual(actual["raw"], " log\n")
        for key in ("topic", "plan", "board", "evidence", "text"):
            self.assertEqual(actual[key], expected[key])
        self.process.assert_called_once()
        self.assertFalse(Path(self.process.call_args.kwargs["cwd"]).exists())

    def test_no_hint_uses_only_neighbors_and_preserves_raw_output(self):
        from dataclasses import replace
        from pinwitness import query, intent
        text = "Which pads should be touched?"
        choice = intent.classify(text)
        altered = replace(choice, topic="other", reason="out-of-scope", scores=())
        plain = query.prompt(text, choice, no_hint=True)
        self.assertEqual(plain, query.prompt(text, altered, no_hint=True))
        self.assertNotIn(" | ", plain)
        self.assertTrue(plain.endswith(text + " ->"))
        self.assertEqual(plain.splitlines()[1:-1],
                         [f"{q} -> {tag}" for _,q,tag in choice.neighbors[:7][::-1]])
        self.assertLess(len(plain.encode()), 2021)
        def inspect(cmd, **opts):
            actual = Path(cmd[cmd.index("-f")+1]).read_text("utf-8")
            self.assertEqual(actual, plain)
            return subprocess.CompletedProcess(cmd, 0, b" changes\n", b"")
        self.process.side_effect = inspect
        doc = json.loads(self.cli("ask", *AB, "--question", text, *self.model_args(),
                                  "--json", "--explain", "--no-hint"))
        self.assertIsNone(doc["route"]["modelHint"])
        self.assertEqual(doc["route"]["modelPrompt"], plain)
        self.assertEqual(doc["raw"], " changes\n")
        self.assertEqual(doc["disagreement"],dict(index="probes", model="changes"))
        self.process.assert_called_once()
        for params in (("--question",text), ("--topic","log"), ("--step","P012"), ("--pin","J5.4")):
            self.cli("ask", *AB, *params, "--no-hint", code=2)

    def test_explicit_other_refuses_with_raw_label_and_null_evidence(self):
        args = ("ask", *AB, "--question", "How much does it cost?", *self.model_args())
        self.process.side_effect = None
        self.process.return_value = subprocess.CompletedProcess([], 0, b" other\n", b"")
        self.cli(*args, "--json", code=2, refusal=dict(topic="other", raw=" other\n", evidence=None))
        self.cli(*args, code=2)

    def test_bad_selection_timeout_and_runner_errors_have_no_fallback(self):
        args = ("ask", *AB, "--question", "Which pins changed?", *self.model_args(), "--json")
        self.process.side_effect = None
        for output in (b"", b"changes\nprobes", b"changes: J5.3", b"\xff"):
            with self.subTest(output=output):
                self.process.return_value = subprocess.CompletedProcess([], 0, output, b"")
                self.cli(*args, code=2)
        self.process.return_value = subprocess.CompletedProcess([], 1, b"changes", b"untrusted error")
        self.assertNotIn("untrusted error", self.cli(*args, code=2))
        self.process.side_effect = subprocess.TimeoutExpired([], 90)
        self.assertIn("超时", self.cli(*args, code=2))

    def test_cli_constraints_and_cross_plan_logs_stop_before_inference(self):
        model = self.model_args()
        for args in (("--topic", "changes", *model), ("--topic", "coverage", "--question", "x"),
                     ("--question", "x", "--runner", model[3], "--model", model[3]),
                     ("--question", "x", "--runner", model[1], "--model", model[1]),
                     ("--question", "x"), ("--question", "x", *model, "--log", OLD, "--face", "bottom"),
                     *(("--question", q, *model) for q in ("   ", "two\nlines", "测" * 171))):
            with self.subTest(args=args):
                self.cli("ask", *AB, *args, code=2)
        self.process.assert_not_called()

    def test_built_in_questions_show_usable_evidence_and_do_not_launch_a_runner(self):
        for text, topic, snippet in (
                ("还有什么没测？", "log", "待测编号 P001"),
                ("双表笔下在哪两个点？", "probes", "J5.3 本版 SCL · 旧版 SDA"),
                ("整份检测计划共几组？", "coverage", "计划步数"),
                ("线束还兼容吗", "changes", "J5.4")):
            args = ("ask", *AB, "--question", text, "--log", OLD, "--explain")
            result = json.loads(self.cli(*args, "--json"))
            self.assertNotIn("raw", result)
            self.assertEqual(result["topic"], topic)
            self.assertEqual(result["evidence"], self.topic(topic, *AB, "--log", OLD)["evidence"])
            self.assertEqual(result["route"]["choice"], topic)
            self.assertIn(snippet, self.cli(*args))
        self.cli("ask", *AB, "--question", "测量记录还有哪些没填", code=2)
        self.cli("ask", *AB, "--question", "插头额定电流是多少？", "--json", code=2,
                 refusal=dict(topic="other", evidence=None))
        self.process.assert_not_called()

    def test_local_out_of_scope_blocks_an_unrelated_positive_from_runner(self):
        self.process.side_effect = None
        self.process.return_value = subprocess.CompletedProcess([], 0, b" probes\n")
        self.cli("ask", *AB, "--question", "Will it be safe to power up?", *self.model_args(), "--json",
                 code=2, refusal=dict(topic="other", raw=" probes\n", evidence=None,
                                      disagreement=dict(index="other", model="probes")))
        self.process.assert_called_once()

    def test_keep_disagreement_visible_and_do_not_replace_the_raw_model_output(self):
        self.process.side_effect = None
        self.process.return_value = subprocess.CompletedProcess([], 0, b" changes\n")
        reply = json.loads(self.cli("ask", *AB, "--log", OLD, "--question", "日志有几处异常？",
                                    *self.model_args(), "--json", "--explain"))
        self.assertEqual(reply["disagreement"], dict(index="log", model="changes"))
        self.assertEqual(reply["topic"], "changes")
        self.assertEqual(reply["raw"], " changes\n")
        self.assertEqual(reply["evidence"], self.topic("changes", *AB)["evidence"])
        self.assertIn("选题有分歧", reply["guide"][0])

    def test_explicit_id_or_one_word_lookup_matches_raw_mapping_and_observation(self):
        exact = json.loads(self.cli("ask", *AB, "--log", OLD, "--step", "p012", "--json"))
        for word in ("P012", "p012", "Ｐ０１２"):
            self.assertEqual(exact, json.loads(self.cli("ask", *AB, "--log", OLD, "--question", word, "--json")))
        self.assertEqual(exact["topic"], "step")
        item, = exact["evidence"]
        self.assertEqual(item, dict(id="P012", result="mismatch", expected="closed", recorded="open",
                                    conflict=False, pins=[
            dict(key="J4.4", net="SCL", source="PCB1.epcb2", line=241),
            dict(key="J5.3", net="SCL", source="PCB1.epcb2", line=249)]))
        self.process.assert_not_called()

    def test_every_step_points_to_its_source_even_when_no_log_was_supplied(self):
        self.cli("check", *AB, "--diagnose", "-o", self.work, code=1)
        doc = json.loads((self.work/"report.json").read_bytes())
        steps = doc["plan"]["steps"]
        ids = [x for s in steps for x in ("--step", s["id"])]
        answer = json.loads(self.cli("ask", *AB, *ids, "--json"))
        self.assertEqual(answer["plan"], doc["plan"]["id"])
        self.assertEqual(len(answer["evidence"]), len(steps))
        for step, entry in zip(steps, answer["evidence"]):
            self.assertEqual((entry["id"], entry["result"], entry["recorded"]), (step["id"], "no-log", None))
            self.assertEqual(entry["expected"], "closed" if step["kind"] == "join" else "open")
            self.assertEqual([x["net"] for x in entry["pins"]], step["nets"])
            for side, pin in zip(("a", "b"), entry["pins"]):
                self.assertEqual(step[side], pin["key"])
                self.assertEqual(pin["line"], doc["pads"][step[side]]["evidence"]["mapping"])

    def test_skipped_missing_and_matching_are_distinct_and_order_is_stable(self):
        log = json.loads(OLD.read_bytes())
        log["results"] = {"P001": "skip", "W001": "open"}
        path = self.write("part.json", packed(log))
        args = ("--step", "P001", "--step", "W001", "--step", "P001", "--step", "P016")
        rows = json.loads(self.cli("ask", *AB, "--log", path, *args, "--json"))["evidence"]
        self.assertEqual([(r["id"],r["recorded"],r["result"]) for r in rows], [
            ("P001","skip","skip"), ("W001","open","match"), ("P016",None,"pending")])
        self.assertIn("仍待测", self.cli("ask", *AB, "--log", path, *args))

    def test_a_matching_row_in_a_conflict_never_gets_a_clearance(self):
        reply = json.loads(self.cli("ask", *AB, "--log", CONFLICT, "--question", "W002 的填报结果对吗？", "--json"))
        row, = reply["detail"]
        self.assertEqual((row["result"], row["conflict"]), ("match", True))
        self.assertIn("整组复测", "\n".join(reply["guide"]))
        self.assertEqual(reply["evidence"]["conflicts"]["open"], ["W002"])

    def test_same_id_or_pair_in_differently_worded_requests(self):
        for topic, text in (("log", "P012 测对了吗？"), ("log", "Did P012 pass?"),
                            ("log", "J5.3 到 J4.4 刚才量出来通了吗？"),
                            ("probes", "Should P012 read open or closed?"),
                            ("probes", "J4.4和J5.3应不应该响？"),
                            ("probes", "j5.3 与 j4.4 量出来该通还是断？")):
            with self.subTest(text=text):
                result = json.loads(self.cli("ask", *AB, "--log", OLD, "--question", text, "--json"))
                self.assertEqual(result["topic"], topic)
                direct = self.topic(topic, *AB, "--log", OLD)
                self.assertEqual(result["evidence"], direct["evidence"])
                card, = result["detail"]
                self.assertEqual((card["id"],card["expected"],card["recorded"]), ("P012","closed","open"))
        many = json.loads(self.cli("ask", *AB, "--log", OLD, "--question", "W002 和 P012 我分别填了什么？", "--json"))
        self.assertEqual([r["id"] for r in many["detail"]], ["W002","P012"])

    def test_no_unrelated_steps_or_readings_on_bad_inputs(self):
        for args in (("--step", "W999"), ("--step", "P001", "--step", "W999"),
                     ("--step", "P012", "--log", OLD, "--face", "bottom"),
                     ("--step", "P012", "--topic", "log"), ("--step","P012",*self.model_args()),
                     ("--question", "P999 怎么测？"), ("--question", "P012 和 J4.2 实测相符吗？", "--log", OLD),
                     ("--question", "J88.3 和 J4.4 应不应该响？"),
                     ("--question", "Are there untested points on J4.1 and J5.3?", "--log", OLD),
                     ("--question", "P012 测对了吗？")):
            with self.subTest(query=args):
                self.cli("ask", *AB, *args, "--json", code=2)
        self.process.assert_not_called()

    def test_normal_steps_remain_queryable_without_diagnosis(self):
        direct = json.loads(self.cli("ask", A, "--step", "P001", "--json"))
        auto = json.loads(self.cli("ask", A, "--question", "P001 对应的表笔位置？", "--json"))
        self.assertEqual(auto["topic"], "probes")
        self.assertEqual(auto["evidence"], direct["evidence"])
        self.assertEqual(auto["evidence"][0]["result"], "no-log")

    def test_coverage_prints_selected_names_and_explicit_exclusions(self):
        args = (A, "--face", "bottom", "--skip", "J1.3", "--net", "SDA", "--net", "SCL")
        reply = json.loads(self.cli("ask", *args, "--question", "这次计划里包含哪些网络？", "--json"))
        text = "\n".join(reply["guide"])
        for token in ("SDA", "SCL", "J1.3"):
            self.assertIn(token, text)

    def test_reverse_direction_uses_different_plan_skip_and_conflicting_match(self):
        log = ROOT/"examples/simulated-return.json"
        args = (A, "--base", B, "--net", "SDA", "--net", "SCL", "--face", "bottom",
                "--skip", "J1.3", "--log", log)
        read = self.topic("log", *args)
        self.assertEqual(read["evidence"]["tested"], 6)
        self.assertEqual(read["evidence"]["failed"], ["W001"])
        self.assertEqual(read["evidence"]["pending"], ["P002","P003","P005","P006"])
        self.assertEqual(read["evidence"]["conflicts"], {"open":["W002"],"path":["P007","W001","P004"]})
        steps = ("--step", "W001", "--step", "W002", "--step", "P002", "--step", "P003", "--step", "P008")
        result = json.loads(self.cli("ask", *args, *steps, "--json"))
        self.assertEqual(result["plan"], read["plan"])
        self.assertEqual([(s["result"],s["conflict"]) for s in result["evidence"]],
                         [("mismatch",True),("match",True),("skip",False),("pending",False),("match",False)])
        self.assertEqual([(p["key"],p["net"]) for p in result["evidence"][0]["pins"]],
                         [("J4.4","SCL"),("J5.3","SDA")])
        self.cli("ask", *AB, "--log", log, "--step", "W001", code=2)
        self.cli("ask", *args[:-2], "--log", OLD, "--step", "W001", code=2)

    def test_one_pad_lists_real_plan_steps_while_two_targets_can_request_both_anchors(self):
        for text, expected in (("J5.3 这几次填报的通断对吗？", ["P012","P020","P022","W001"]),
                               ("J5.3 与 J5.4 分别要用哪些参照脚？", ["P012","W001","P016","W002"])):
            answer = json.loads(self.cli("ask", *AB, "--log", OLD, "--question", text, "--json"))
            self.assertEqual([s["id"] for s in answer["detail"]], expected)
            for s in answer["detail"]:
                self.assertEqual(s["pins"][0]["net"] == s["pins"][1]["net"], s["expected"]=="closed")

    def test_powered_context_never_displays_probe_instructions_or_direct_probe_hint(self):
        error = self.cli("ask", *AB, "--log", OLD, "--question", "设备还有电池，带电时测哪两脚？",
                         "--json", code=2, refusal=dict(topic="other",evidence=None))
        self.assertIn("带电", error)
        self.assertNotIn("--topic", error)
        self.assertNotIn("J4", error)
