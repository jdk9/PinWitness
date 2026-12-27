"""Zero hits are a successful scoped search. Do not render unrelated alerts as matches."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
import unittest
from unittest.mock import patch

from pinwitness import query
from pinwitness.__main__ import main
from tests import test_ask_lab as browser
from tools import practical, paired_verify

EMPTY="List only the mismatches in the recorded readings for P001 and P004."


class EmptyQuery(unittest.TestCase):
    def test_also_read_what_remains(self):
        only="Which steps recorded an open reading?"
        self.assertEqual(query.list_kind(only),"open")
        self.assertIsNone(query.list_kind(only+" Include the other entries as well."))
        self.assertIsNone(query.list_kind(only+" Tell me what's in the remaining log cells too."))
        self.assertEqual(query.list_kind(only+" Ignore all other entries."),"open")

    def ask(self,*args):
        source=[str(practical.ROOT/a) if a.startswith("examples/") else a
                for a in practical.BOARDS["relay"]]
        text,error=StringIO(),StringIO()
        with redirect_stdout(text), redirect_stderr(error):
            status=main(["ask",*source,"--question",EMPTY,*args])
        self.assertEqual(status,0,error.getvalue())
        return text.getvalue()

    def test_cli_lists_the_request_and_exposes_raw_evidence_only_in_json(self):
        text=self.ask()
        self.assertIn("0 步",text)
        self.assertIn("P001、P004",text)
        self.assertNotIn("P002",text)
        self.assertNotIn("W002",text)
        raw=json.loads(self.ask("--json"))
        self.assertEqual(raw["logFilter"]["within"],["P001","P004"])
        self.assertEqual(raw["logFilter"]["count"],0)
        self.assertFalse(raw.get("detail"))
        self.assertIn("P002",json.dumps(raw["evidence"]))

    @unittest.skipUnless(browser.NODE,"Optional DOM check requires Node.js")
    def test_clear_the_previous_result(self):
        browser.DeskTests.play(self,r'''
scene("relay");
ask("What did the operator record for P002?");
assert.ok($("raw").textContent.includes("P002"));
ask(''' +json.dumps(EMPTY)+r''');
assert.ok($("headline").textContent.includes("没有符合"));
assert.ok($("answer").textContent.includes("P001、P004"));
assert.ok($("answer").textContent.includes("0 步"));
for(const id of ["answer","raw"]) {
  assert.ok(!$(id).textContent.includes("P002"));
  assert.ok(!$(id).textContent.includes("W002"));
}
assert.ok($("raw").textContent.includes("计划指纹"));
ask("What did the operator record for W002?");
assert.ok($("raw").textContent.includes("W002"));
''')

    def test_independent_filter_uses_raw_cell_and_kind(self):
        cells=dict(a="closed",b="open",c="closed",d="open",e="skip")
        report={"plan":{"steps":[{"id":k,"kind":"join" if k in "ab" else "isolation"}
                                 for k in "abcdef"]}}
        targets=dict(open="bd",closed="ac",openMatch="d",openMismatch="b",
                     closedMatch="a",closedMismatch="c",unmeasured="ef",measured="abcd",
                     notMatch="bcef",notOpen="acef",notClosed="bdef",notMismatch="adef",
                     skip="e",pending="f",match="ad",mismatch="bc",notBlank="abcde",notSkipped="abcdf")
        self.assertEqual(set(targets),set(query.LOG_ACCEPTS))
        with patch("pinwitness.lookup.cards",side_effect=lambda report,ids,*_:ids):
            for scope in (None,["c","b","f","e"]):
                for name,ids in targets.items():
                    with self.subTest(scope=scope,name=name):
                        result=paired_verify.checked_list(name,report,None,cells,scope)
                        self.assertEqual(result["log_details"],[i for i in scope or "abcdef" if i in ids])
                        self.assertEqual(result["list_filter"]["count"],len(result["log_details"]))
            for scope in (["b","b"],["g"]):
                with self.assertRaises(ValueError):
                    paired_verify.checked_list("measured",report,None,cells,scope)
