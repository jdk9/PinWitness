"""Public CLI workflow, report contents and result codes. All runs use temporary outputs."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import csv
from io import StringIO
import json
import os
import re
import subprocess
import sys

from pinwitness import __version__, analysis, render
from pinwitness.__main__ import main
from tests.support import A, B, ROOT, Workspace, artificial, packed, point, records, section


def payload(html):
    embedded, = re.findall(r'<script\s+[^>]*type="application/json"[^>]*>(.*?)</script>', html, re.S)
    return embedded


class CommandLine(Workspace):
    def invoke(self, expected, *argv):
        output, errors = StringIO(), StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            try:
                rc = main([str(arg) for arg in argv])
            except SystemExit as ex:
                rc = ex.code
        self.assertEqual(rc, expected, (argv, output.getvalue(), errors.getvalue()))
        if rc == 2:
            self.assertTrue(errors.getvalue())
            self.assertNotIn("Traceback", errors.getvalue())
        else:
            self.assertFalse(errors.getvalue())
        return output.getvalue()

    def check(self, expected, *args, folder="report"):
        dest = self.work / folder
        self.invoke(expected, "check", *args, "-o", dest)
        return json.loads((dest / "report.json").read_text(encoding="utf-8"))

    def test_module_entry_returns_gate_code_and_keeps_both_sources_unchanged(self):
        self.assertIn(__version__, self.invoke(0, "--version"))
        before = {p: p.read_bytes() for folder in (A, B) for p in folder.rglob("*") if p.is_file()}
        dst = self.work / "结果"
        proc = subprocess.run([sys.executable, "-B", "-m", "pinwitness", "check", str(B),
                               "--base", str(A), "-o", str(dst)], cwd=ROOT,
                              capture_output=True, encoding="utf-8", timeout=20)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("J5.3", proc.stdout)
        self.assertIn("J5.4", proc.stdout)
        self.assertIn("PCB1.epcb2:", proc.stdout)
        lines = self.invoke(1, "check", B, "--base", A, "--explain", "-o", dst)
        for number in (249,250):
            for rev, side in (("A", "基准"), ("B", "新版")):
                self.assertIn(f"{side}  LineCheck-{rev} / PCB1.epcb2:{number}", lines)
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        self.assertEqual(json.loads((dst / "report.json").read_text("utf-8"))["status"], "blocked")

    def test_uncompared_compatible_and_scoped_locked_check(self):
        self.assertEqual(self.check(0, A)["status"], "uncompared")
        self.assertEqual(self.check(0, B, "--base", B, "--strict")["status"], "compatible")
        path = self.work / "locks/J5.json"
        self.invoke(0, "lock", A, "--ref", "J5", "-o", path)
        data = json.loads(path.read_text("utf-8"))
        self.assertEqual((data["schema"], data["refs"], len(data["pins"])), (analysis.LOCK, ["J5"], 4))
        doc = self.check(1, B, "--lock", path, "--net", "GND", "--net", "3V3",
                         "--skip", "J1.1", "--face", "bottom", "--isolation", "0")
        self.assertEqual(doc["baseline"]["refs"], ["J5"])
        self.assertEqual({i["key"] for i in doc["issues"]}, {"J5.3", "J5.4"})
        self.assertEqual(doc["plan"]["face"], "bottom")
        summary = doc["plan"]["summary"]
        self.assertEqual((set(summary["selected"]), summary["hidden"]), ({"3V3", "GND"}, ["J1.1"]))
        self.assertEqual((summary["joins"], summary["isolate"]), (7, 0))

    def test_redirected_output_is_utf8_even_with_a_legacy_code_page(self):
        dest = self.work / "换脚报告"
        for encoding, board, expected, message in (
                ("gbk", B, 1, "↔ J5.4"),
                ("cp1252", self.work / "空.epcb2", 2, "文件不存在")):
            with self.subTest(encoding=encoding):
                proc = subprocess.run(
                    [sys.executable, "-B", "-m", "pinwitness", "check", str(board),
                     "--base", str(A), "--diagnose", "-o", str(dest)],
                    cwd=ROOT, env={**os.environ, "PYTHONIOENCODING": encoding},
                    capture_output=True, encoding="utf-8", timeout=20)
                self.assertEqual(proc.returncode, expected, proc.stderr)
                self.assertIn(message, proc.stdout if expected == 1 else proc.stderr)

    def test_strict_review_changes_only_exit_code(self):
        lock = self.work / "scope.json"
        self.invoke(0, "lock", A, "--ref", "J1", "--ref", "J2", "-o", lock)
        ordinary = self.check(0, B, "--lock", lock)
        strict = self.check(1, B, "--lock", lock, "--strict")
        self.assertEqual(strict, ordinary)
        self.assertEqual(strict["status"], "review")
        self.assertEqual([i["kind"] for i in strict["issues"]], ["peers", "peers"])

    def test_multiple_boards_and_tolerance_are_forwarded_to_both_sides(self):
        src = self.board_file(records() + section(uid="p2", name="Rev2", x=110))
        args = [src, "--board", "Rev2", "--base", src, "--base-board", "p1"]
        doc = self.check(1, *args, "--strict")
        self.assertEqual(doc["status"], "review")
        self.assertAlmostEqual(doc["issues"][0]["mm"], .254)
        self.assertEqual(self.check(0, *args, "--tolerance", ".254")["status"], "compatible")

    def test_existing_lock_output_alias_and_non_json_destination_are_rejected(self):
        path = self.work / "report.json"
        self.invoke(0, "lock", A, "-o", path)
        original = path.read_bytes()
        self.invoke(2, "lock", B, "-o", path)
        self.invoke(2, "check", B, "--lock", path, "-o", self.work)
        self.invoke(2, "lock", A, "-o", self.work / "x.epcb2")
        self.invoke(2, "lock", A, "--ref", "missing", "-o", self.work / "unknown.json")
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(list(self.work.iterdir()), [path])

    def test_symlink_target_is_never_overwritten(self):
        sentinel = self.write("keep.json", "unchanged")
        link = self.work / "report.json"
        self.symlink(link, sentinel)
        self.invoke(2, "check", A, "-o", self.work)
        self.assertEqual(sentinel.read_text(), "unchanged")
        self.assertTrue(link.is_symlink())

    def test_input_errors_have_diagnostics_exit_two_and_no_reports(self):
        dest = self.work / "rejected"
        lock = self.write("invalid.json", "[]")
        for args in (["--base-board", "PCB1"], ["--base", B, "--lock", lock], ["--lock", lock],
                     ["--board", "missing"], ["--face", "edge"], ["--isolation", "-2"],
                     ["--net", "absent"], ["--skip", "J9.8"], ["--tolerance", "nan"],
                     ["--tolerance", "-1"]):
            with self.subTest(args=args):
                self.invoke(2, "check", A, *args, "-o", dest)
        for content in ("null", "{", '{"schema":"x","schema":"x"}', b"\xff"):
            self.write(lock.name, content)
            self.invoke(2, "check", B, "--lock", lock, "-o", dest)
        self.assertFalse(dest.exists())

    def test_audit_observed_pending_failed_and_unusable_records_have_distinct_codes(self):
        doc = self.check(0, A)
        plan = doc["plan"]
        report = self.work / "report/report.json"
        expected = {s["id"]: "closed" if s["kind"] == "join" else "open" for s in plan["steps"]}
        first = plan["steps"][0]["id"]
        for code, status, values in [(0, "observed", expected), (3, "incomplete", {}),
                                     (3, "incomplete", {**expected, first: "skip"}),
                                     (4, "failed", {**expected, first: "open"})]:
            log = dict(schema=analysis.LOG, plan=plan["id"], results=values)
            recorded = self.write("record.json", packed(log))
            verdict = json.loads(self.invoke(code, "audit", report, recorded))
            self.assertEqual(verdict["status"], status)
            explained = json.loads(self.invoke(code, "audit", report, recorded, "--explain"))
            detail = explained.pop("mismatches")
            self.assertEqual(explained, verdict)
            step = plan["steps"][0]
            self.assertEqual(detail, [dict(id=first, a=step["a"], b=step["b"],
                                          expected="closed", recorded="open")] if code == 4 else [])
        other = self.check(0, B, folder="other")
        self.assertNotEqual(other["plan"]["id"], plan["id"])
        self.invoke(2, "audit", self.work / "other/report.json", recorded)
        self.invoke(2, "audit", self.work / "other/report.json", recorded, "--explain")
        for change in [dict(schema="pinwitness/report-2"), dict(digest="0" * 64), dict(plan=None)]:
            altered = self.write("altered.json", packed({**doc, **change}))
            self.invoke(2, "audit", altered, recorded)
        altered = deepcopy(doc)
        altered["plan"]["steps"][0]["kind"] = "isolate"
        self.invoke(2, "audit", self.write("altered.json", packed(altered)), recorded)

    def test_html_payload_json_and_csv_contain_the_same_probes(self):
        doc = self.check(1, B, "--base", A)
        folder = self.work / "report"
        html = (folder / "index.html").read_text("utf-8")
        self.assertEqual(json.loads(payload(html)), doc)
        self.assertIn("connect-src 'none'", html)
        self.assertNotRegex(html, r'<script[^>]*\bsrc=')
        self.assertIn("@media print", html)
        data = (folder / "probes.csv").read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(data, render.table(doc).encode("utf-8"))
        self.assertNotIn(b"\r\r\n", data)
        rows = list(csv.DictReader(StringIO(data.decode("utf-8-sig"))))
        self.assertEqual(len(rows), 22)
        for row, step in zip(rows, doc["plan"]["steps"]):
            self.assertEqual(row["步骤"], step["id"])
            self.assertEqual(row["预期"], "通" if step["kind"] == "join" else "断")
            self.assertEqual(row["人工记录"], "")
            self.assertEqual(row["计划指纹"], doc["plan"]["id"])
            self.assertEqual(float(row["间距 (mm)"]), step["distance"])
            for col in ("A", "B"):
                key = step[col.lower()]
                p = doc["pads"][key]
                self.assertEqual((row["测点 " + col], row["网络 " + col]), (key, p["net"]))
                for coord in ("X", "Y"):
                    self.assertEqual(float(row[f"{coord} {col} (mm)"]), p[coord.lower()])

    def test_csv_matches_fixed_probe_and_refers_to_both_diagnostic_partners(self):
        doc = self.check(1, B, "--base", A, "--diagnose")
        sheet = csv.DictReader(StringIO(render.table(doc).removeprefix("\ufeff")))
        rows = {row["步骤"]:row for row in sheet}
        self.assertEqual([k for k,r in rows.items() if r["配对步骤"]], ["P012","P016","W001","W002"])
        for key, test in doc["plan"]["diagnosis"].items():
            x, y = rows[test["current"]], rows[test["previous"]]
            self.assertEqual((x["线序固定点"],y["线序固定点"]), (key,key))
            self.assertEqual((x["配对步骤"],y["配对步骤"]), (y["步骤"],x["步骤"]))
            self.assertEqual((x["参照网络"],y["参照网络"]),("新版","旧版"))

    def test_report_round_trips_quoted_text_and_csv_treats_formula_prefixes_as_labels(self):
        hostile = '</script><b>&"板,号"</b>'
        for prefix in ("=", "+", "-", "@", "  +"):
            label = prefix + hostile
            b = artificial(point("@A.1", label, (-1, 0)), point("J2.1", label, (1, 2)))
            doc = analysis.report(b)
            html = render.html(doc)
            encoded = payload(html)
            self.assertNotIn(hostile, html)
            self.assertNotRegex(encoded, "[<>&]")
            self.assertEqual(json.loads(encoded), doc)
            row, = list(csv.DictReader(StringIO(render.table(doc).removeprefix("\ufeff"))))
            self.assertEqual(row["网络 A"], "'" + label)
            self.assertEqual(row["网络 B"], "'" + label)
            self.assertIn("'@A.1", [row["测点 A"], row["测点 B"]])
            self.assertIn("-1", [row["X A (mm)"], row["X B (mm)"]])
