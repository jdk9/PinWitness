"""Verify the self-contained model replay against the published answers."""
from html import escape
import json
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from tools import model_check as checks
from tools.model_gallery import build_gallery


class ModelGallery(unittest.TestCase):
    def setUp(self):
        paths = [checks.ROOT / f"docs/evidence/models/{name}.json" for name in checks.MODELS]
        self.runs = {p: json.loads(p.read_bytes()) for p in paths}

    def page(self):
        # Only replace the in-memory archive, never write a test fixture to the repository.
        read = Path.read_bytes
        with patch.object(Path, "read_bytes", lambda p: json.dumps(self.runs[p]).encode()
                          if p in self.runs else read(p)), \
                patch("subprocess.run", side_effect=AssertionError("unexpected process")):
            page = build_gallery().decode("utf-8")
        rows = [r for run in self.runs.values() for r in run["results"]]
        passed = sum(r["passed"] for r in rows)
        self.assertIn(f"{passed} <span>/ {len(rows)}</span>", page)
        self.assertEqual(page.count('<li class="miss">'), len(rows) - passed)
        return page

    def test_all_questions_choices_raw_outputs_and_versions_are_offline(self):
        page = self.page()
        self.assertNotRegex(page, r"<script|https?://| src=")
        self.assertEqual(re.findall(r'href="([^"]*)"', page), ["../index.html"])
        self.assertEqual(len(re.findall(r"<input[^>]* checked>", page)), 1)
        for i, (_, question, _) in enumerate(checks.CASES):
            self.assertIn(f'id="q{i}" type="radio" name="question" aria-controls="answer{i}"', page)
            self.assertIn(f'<label for="q{i}">', page)
            panel = page.split(f'<article id="answer{i}"')[1].split("</article>")[0]
            self.assertIn(escape(question), panel)
            rows = [run["results"][i]["reply"] for run in self.runs.values()]
            self.assertEqual(re.findall(r"<code>(.*?)</code>", panel),
                             [escape(json.dumps(row["raw"], ensure_ascii=False)) for row in rows])
            for row in rows:
                if "text" in row:
                    self.assertIn(escape(row["text"]), panel)
        for run in self.runs.values():
            for value in run["model"].values():
                self.assertIn(escape(value), page)

    def test_score_updates_when_a_formerly_correct_topic_is_refused(self):
        row = next(r for run in self.runs.values() for r in run["results"]
                   if r["passed"] and r["expected"] != "other")
        row.update(passed=False, exit=2, reply={"topic": "other", "raw": " other\n", "evidence": None})
        self.assertIn("误拒答", self.page())

    def test_unchanged_score_cannot_hide_wrong_display_text(self):
        row = next(r for run in self.runs.values() for r in run["results"] if "text" in r["reply"])
        row["reply"]["text"] = "stale evidence"
        with self.assertRaisesRegex(ValueError, "local evidence"):
            self.page()
