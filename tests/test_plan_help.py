"""Reproduce local check → ask/desk hand-offs without a model, editor or network."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import re
from unittest.mock import patch

from pinwitness import analysis, native
from pinwitness.__main__ import main
from tests.support import A, B, ROOT, Workspace, packed, pcb, records, section, stream


class LocalWorkflow(Workspace):
    def invoke(self, rc, *cmd):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            actual = main(list(map(str, cmd)))
        self.assertEqual(actual, rc, (out.getvalue(), err.getvalue()))
        if rc == 2:
            self.assertEqual(out.getvalue(), "")
            self.assertTrue(err.getvalue())
            return err.getvalue()
        self.assertEqual(err.getvalue(), "")
        return out.getvalue()

    def payload(self, path):
        html = path.read_text(encoding="utf-8")
        self.assertNotIn(str(self.work), html)
        self.assertNotIn(str(ROOT), html)
        return json.loads(re.search(r'<script [^>]*type="application/json"[^>]*>(.*?)</script>', html, re.S)[1])

    def check(self, *flags):
        folder = self.work / "report"
        self.invoke(1, "check", *flags, "-o", folder)
        doc = json.loads((folder / "report.json").read_text("utf-8"))
        self.assertEqual(self.payload(folder / "index.html"), doc)
        return doc


class PlanHelp(LocalWorkflow):
    def test_plain_log_needs_an_explicit_retry_in_both_commands(self):
        flags = B, "--base", A
        plan = self.check(*flags)["plan"]
        log = self.write("log.json", packed(dict(schema=analysis.LOG, plan=plan["id"], results={"P012":"open"})))
        self.invoke(4, "audit", self.work / "report/report.json", log)
        page = self.work / "desk.html"
        for command, args in (("ask", ("--step", "P012")), ("desk", ("-o", page))):
            cmd = command, *flags, "--log", log, *args
            message = self.invoke(2, *cmd)
            self.assertIn("加上 --no-diagnose", message)
            self.assertIn(plan["id"][:12], message)
            self.assertFalse(page.exists())
            with patch("pinwitness.__main__.report", wraps=analysis.report) as build:
                self.assertIn(plan["id"][:12], self.invoke(0, *cmd, "--no-diagnose"))
                self.assertEqual(build.call_count, 1)
        self.assertEqual(self.payload(page)["scenes"]["local"]["plan"], plan["id"])

    def test_reverse_suggestion_preserves_scoped_lock_and_plan_options(self):
        lock = self.work / "j5.json"
        self.invoke(0, "lock", A, "--ref", "J5", "-o", lock)
        flags = B, "--lock", lock, "--face", "bottom", "--net", "SDA", "--net", "SCL", "--skip", "J1.3", "--isolation", "0"
        plan = self.check(*flags, "--diagnose")["plan"]
        log = self.write("log.json", packed(dict(schema=analysis.LOG, plan=plan["id"], results={"W001":"closed"})))
        cmd = "ask", *flags, "--log", log, "--step", "W001"
        message = self.invoke(2, *cmd, "--no-diagnose")
        self.assertIn("移除 --no-diagnose", message)
        self.assertIn(plan["id"][:12], message)
        self.assertIn(plan["id"][:12], self.invoke(0, *cmd))

    def test_no_retry_advice_on_incomplete_match(self):
        flags = B, "--base", A
        plan = self.check(*flags)["plan"]
        valid = dict(schema=analysis.LOG, plan=plan["id"], results={"P012":"open"})
        # The first 63 characters match. A prefix alone cannot justify a suggestion.
        wrong = plan["id"][:-1] + ("0" if plan["id"][-1] != "0" else "1")
        for sample in (dict(valid, plan=wrong), dict(valid, results={"P012":"wrong"}),
                       dict(valid, results={"W001":"closed"}), dict(valid, schema="other"), None):
            log = self.write("invalid.json", packed(sample))
            text = self.invoke(2, "ask", *flags, "--log", log, "--topic", "log")
            self.assertNotIn("--no-diagnose", text)
        log = self.write("plain.json", packed(valid))
        for changed in ((*flags,"--face","bottom"), (*flags,"--skip","J1.1"),
                        (*flags,"--isolation","0"), (A,"--base",B)):
            message = self.invoke(2, "ask", *changed, "--log", log, "--topic", "log")
            self.assertNotIn("--no-diagnose", message)
        self.check(*flags, "--diagnose")
        message = self.invoke(2, "audit", self.work / "report/report.json", log)
        self.assertNotIn("--no-diagnose", message)
        message = self.invoke(2, "ask", B, "--log", ROOT / "examples/simulated-old.json", "--step", "P012")
        self.assertNotIn("--no-diagnose", message)

    def test_explicit_skip_retains_both_exclusion_reasons_outside_plan(self):
        folder = ROOT / "examples/ribbon-test"
        flags = folder / "G.epcb2", "--base", folder / "F.epcb2", "--diagnose", "--isolation", "5"
        doc = self.check(*flags, "--skip", "K33.3", "--skip", "K44.7", "--skip", "K11.6", "--skip", "K11.6")
        self.assertEqual(doc["excluded"], ["K11.6", "K33.3", "K44.7"])
        self.assertEqual(doc["pads"]["K11.6"]["face"], "bottom")
        self.assertNotIn("excluded", doc["plan"])
        self.assertEqual(doc["plan"]["id"], json.loads((folder/"readings.json").read_text("utf-8"))["plan"])
        self.assertNotIn("excluded", self.check(B, "--base", A))


class BoardSelection(LocalWorkflow):
    def test_error_names_the_responsible_option_and_real_choices(self):
        data = stream(records(name="主板") + section(uid="p2", name="副板", net="3V3"))
        sources = (self.write("双板.epcb2", data), self.archive([("a/board.epru", data)]),
                   self.index({"p1":{"title":"主板"}, "p2":{"title":"副板"}}))
        self.board_file(records(name="主板"), "pcb/主板.epcb2")
        self.board_file(records(uid="p2", name="副板", net="3V3"), "pcb/副板.epcb2")
        for path in sources:
            for args, option in [((path,), "--board"), ((B, "--base", path), "--base-board")]:
                error = self.invoke(2, "ask", *args, "--topic", "coverage")
                self.assertIn(option, error)
                self.assertNotIn("--board" if option == "--base-board" else "--base-board", error)
                for text in ("主板", "p1", "副板", "p2"):
                    self.assertIn(text, error)
                self.assertNotIn(str(self.work), error)
            args = "ask", path, "--board", "p1", "--base", path, "--base-board", "副板", "--topic", "changes"
            title = self.invoke(0, *args).splitlines()[0]
            self.assertLess(title.index("副板"), title.index("主板"))

    def test_duplicate_titles_and_untrusted_labels(self):
        path = self.board_file(records() + section(uid="p2") + section(uid="p3", name="/synthetic-folder/hidden"))
        message = self.invoke(2, "ask", path, "--board", "Main", "--topic", "coverage")
        self.assertNotIn("/synthetic-folder", message)
        for uid in ("p1", "p2", "p3"):
            self.assertIn(uid, message)
            self.assertIn(uid, native.load(path, uid).name)

    def test_windows_archive_member_path_is_not_disclosed_in_report(self):
        source = self.archive([(r"C:\private\customer\board.epru", stream(records()))])
        self.assertEqual(native.load(source).source, "board.epru")

    def test_unknown_index_uuid_cannot_be_fixed_by_another_selector(self):
        index = self.index({"p1":{"title":"主板"}})
        self.board_file(records(uid="other", name="主板"), "pcb/主板.epcb2")
        message = self.invoke(2, "ask", B, "--base", index, "--topic", "changes")
        self.assertIn("索引不符", message)
        self.assertNotIn("--board", message)
        self.assertNotIn("--base-board", message)

    def test_equal_filenames_get_distinct_labels_without_changing_lock_or_plan(self):
        a, b = pcb(A), pcb(B)
        lock = self.work / "lock.json"
        self.invoke(0, "lock", a, "-o", lock)
        flags = b, "--lock", lock
        doc = self.check(*flags, "--diagnose")
        self.assertEqual(doc["baseline"]["name"], "PCB1")
        self.assertEqual(doc["name"], "PCB1")
        self.assertEqual(doc["plan"]["id"], json.loads((ROOT/"examples/simulated-old.json").read_text("utf-8"))["plan"])
        old, new = [native.load(path).digest[:12] for path in (a,b)]
        for selector in (("--topic","changes"), ("--pin","J5.3"), ("--design-pair","J5.3","J4.4")):
            reply = self.invoke(0, "ask", *flags, *selector)
            self.assertIn(old, reply)
            self.assertIn(new, reply)
        target = self.work / "desk.html"
        self.invoke(0, "desk", *flags, "-o", target)
        scene = self.payload(target)["scenes"]["local"]
        self.assertIn(old, scene["old"])
        self.assertIn(new, scene["current"])
        self.assertEqual(scene["plan"], doc["plan"]["id"])

    def test_known_named_examples_and_self_comparison_keep_their_labels(self):
        for current in (A, B):
            names = self.invoke(0, "ask", current, "--base", A, "--topic", "changes").splitlines()[0]
            self.assertIn("LineCheck-A → " + current.name, names)
