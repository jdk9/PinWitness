"""Retrieval must not use the selected label, and a condition can span several clauses."""
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess
from unittest import TestCase, skipUnless
from unittest.mock import patch

from pinwitness import intent,query,bench,desk
from tools import retrieval_check


class Retrieval(TestCase):
    def test_squared_cosine_of_two_languages(self):
        # A shared term counts twice. Overlap of common identifiers alone is weak.
        left={"address","observed"}
        right={"address","record"}
        pair=intent.example_profile(left,right)
        self.assertEqual(pair,({"address":2,"record":10,"observed":10},24))
        self.assertEqual(pair,intent.example_profile(right,left))
        self.assertAlmostEqual(intent.retrieval(left,11,pair,0.5),.30*144/(11*24)+.70*.5)
        self.assertLess(intent.retrieval({"address"},1,pair,0),
                        intent.retrieval({"record"},10,pair,0))
        self.assertAlmostEqual(intent.retrieval(set(),0,({},0),.5),.35)

    def test_anchors_and_scores_are_separate(self):
        q="Checking an engineering drawing, which pair of pads should the meter touch?"
        reference=intent.classify(q)
        with patch.object(intent,"resolve",return_value=("other","insufficient",())):
            changed=intent.classify(q)
        self.assertEqual(changed.neighbors,reference.neighbors)
        self.assertEqual(query.prompt(q,changed,no_hint=True),query.prompt(q,reference,no_hint=True))
        flipped=replace(reference,topic="changes",scores=())
        self.assertEqual(query.prompt(q,flipped,no_hint=True),query.prompt(q,reference,no_hint=True))
        self.assertFalse(any(intent.HAN.search(text) for _,text,_ in reference.neighbors))
        old,new=retrieval_check.rank(q)
        self.assertEqual(new,list(reference.neighbors[:7]))
        self.assertEqual(len(old),7)

    def test_preserve_disconnected_and_attached_details_together(self):
        q="主电源关了，不过外部线缆一根也没拔。W001 两支表笔要放在哪？"
        attrs=bench.attributes(intent.normalize(q),intent.powered)
        self.assertIn("powerOffNote",attrs)
        self.assertIn("notIsolated",attrs)
        self.assertEqual(bench.restriction(attrs),"powered")
        self.assertEqual(intent.classify(q).reason,"powered")
        self.assertIsNone(bench.restriction(["partsRemoved","powerOffNote"]))

    def test_precomputed_conditions_and_alignment(self):
        rows=intent.samples()
        doc=json.loads(intent.read("intent.json"))
        self.assertEqual(doc["conditions"],intent.example_conditions(rows))
        for left,right in zip(intent.model()[::2],intent.model()[1::2]):
            self.assertEqual((left[2],right[2]),("zh","en"))
            self.assertEqual(left[1],right[1])
            self.assertIs(left[-1],right[-1])

    @skipUnless(shutil.which("node"), "Cross-check the offline page with Node.js")
    def test_context_matches_browser_even_on_repeated_requests(self):
        script=Path(intent.__file__).with_name("selector.js").read_text(encoding="utf-8")+"""
const spec=JSON.parse(require("fs").readFileSync(0,"utf8"));
const cli=require("node:assert/strict"), sel=makeSelector(spec);
for (let i=0;i<spec.samples.length;i++) {
  const q=sel.normalize(spec.samples[i][0]);
  cli.deepEqual(sel.attributes(q),spec.conditions[i],"unfiltered context "+i);
}
"""
        inputs=desk.selector()
        for text in ("主电源关了，下载器还连着。", "The mains supply is switched off.",
                     "No components are installed on this bare board.", "外设仍在给板子供电。"):
            for _ in range(2):
                inputs["samples"].append([text,"other","zh" if intent.HAN.search(text) else "en"])
                inputs["features"].append([])
                inputs["conditions"].append(bench.attributes(intent.normalize(text),intent.powered))
                inputs["weights"].append([0]*len(intent.LABELS))
        job=subprocess.run([shutil.which("node"),"-e",script],text=True,input=json.dumps(inputs,ensure_ascii=False),
                           capture_output=True,timeout=30)
        self.assertEqual(job.returncode,0,job.stderr[-1100:])

    def test_plurality_breaks_ties_by_proximity(self):
        rows=[(1,str(i),t) for i,t in enumerate(("a","b","c","b","c","b","c"))]
        self.assertEqual(retrieval_check.counts(rows,"b"),dict(top=0,most=1,absent=0,shown=3,n=1))
        with self.assertRaises(ValueError):
            retrieval_check.counts([rows[0]]*7,"a")
