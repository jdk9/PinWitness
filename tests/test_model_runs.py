"""Recreate every returned evidence view, including wrong topics, without a model."""
from contextlib import redirect_stdout
from io import StringIO
import json
import unittest

from pinwitness.__main__ import main
from pinwitness.query import PROMPT, BILINGUAL, TOPICS
from tools import model_check as checks


class RecordedRuns(unittest.TestCase):
    def test_archive_matches_public_files_and_every_returned_answer(self):
        hashes = {f: checks.sha(checks.ROOT / f) for f in checks.FILES}
        direct = {}
        for topic in TOPICS:
            with redirect_stdout(StringIO()) as out:
                code = main(["ask", str(checks.ROOT / checks.B), "--base", str(checks.ROOT / checks.A),
                             "--log", str(checks.ROOT / checks.LOG), "--topic", topic, "--json"])
            self.assertEqual(code, 0)
            direct[topic] = json.loads(out.getvalue())
        direct["other"] = {"topic": "other", "evidence": None}
        for name in checks.MODELS:
            doc = json.loads((checks.ROOT / f"docs/evidence/models/{name}.json").read_bytes())
            with redirect_stdout(StringIO()):
                checks.verify(name, hashes, doc)
            for row in doc["results"]:
                with self.subTest(model=name, question=row["question"]):
                    self.assertNotIn(row["question"], PROMPT + BILINGUAL)
                    reply = row["reply"].copy()
                    chosen = reply.pop("raw").strip()
                    self.assertEqual(row["exit"], 2 if chosen == "other" else 0)
                    self.assertEqual(reply, direct[chosen])
                    self.assertEqual(row["passed"], chosen == row["expected"])

    def test_matching_label_without_the_expected_evidence_is_insufficient(self):
        for case in checks.CASES:
            lang, question, expected = case
            reply = dict(topic=expected, raw=expected, evidence={}, status="blocked", plan=checks.PLAN)
            row = dict(language=lang, question=question, expected=expected,
                       reply=reply, exit=2 if expected == "other" else 0)
            self.assertFalse(checks.score(case, row))
