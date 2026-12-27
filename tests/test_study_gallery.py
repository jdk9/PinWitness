"""Use the shipped, offline viewer for filtering and walking paired model answers."""
import json
import hashlib
import re
import subprocess
import unittest

from tests.test_lab_view import NODE, DOM
from tools.study_gallery import build_study


def unpack(final):
    raw = build_study(final).decode("utf-8")
    config, = re.findall(r'<script id="records" type="application/json">(.*?)</script>',raw,re.S)
    code, = re.findall(r'<script>(.*?)</script>',raw,re.S)
    return raw, json.loads(config), code


class StudyGalleryTest(unittest.TestCase):
    def test_totals_come_from_resolved_original_bytes(self):
        for final in (False,True,"field"):
            raw, data, _ = unpack(final)
            n = 100 if final else 50
            self.assertEqual(len(data["questions"]),n)
            for bad in ("@@","innerHTML","http://","https://","document.write", "fetch(", "localStorage"):
                self.assertNotIn(bad,raw)
            self.assertIn("connect-src 'none'",raw)
            for digest, text in data["responses"].items():
                self.assertEqual(hashlib.sha256(text.encode()).hexdigest(),digest)
            stats = data["summary"]["all"]
            if final=="field":
                self.assertEqual(data["marked"],64)
                self.assertTrue(data["questions"][39]["answers"]["smol"][0]["interrupted"])
                for name in data["names"]:
                    self.assertEqual(data["strict"][name],sum(row["answers"][name][1]["strict"]
                                                                for row in data["questions"]))
                    self.assertEqual(data["comparison"][name]["before"],
                                     sum(row["middle"][name]["ok"] for row in data["questions"]))
            self.assertEqual(stats["n"],n*5)
            before, after = 0, 0
            for i,q in enumerate(data["questions"],1):
                self.assertEqual(q["id"],i)
                self.assertEqual(set(q["answers"]),set(data["names"]))
                for a,b in q["answers"].values():
                    for r in (a,b,q["builtin"]):
                        self.assertIn(r["ref"],data["responses"])
                        if r["ok"]:
                            self.assertEqual(r["chosen"], q["goal"])
                            self.assertEqual(r["selected"], q["goal"])
                    before+=a["ok"]
                    after+=b["ok"]
            self.assertEqual((before,after),(stats["before"],stats["after"]))

    @unittest.skipUnless(NODE, "Optional offline browser logic checks need Node.js")
    def test_replay_navigation_subgroups_search_and_empty_results(self):
        for final in (False,True,"field"):
            raw, data, script = unpack(final)
            header = raw.split('<script id="records"')[0]
            keys = re.findall(r'\bid="([^"]+)"',header) + ["records"]
            setup = DOM + r"""
const $ = key=>ids.get(key);
Object.defineProperty(Element.prototype,"textContent",{
  get(){return (this.text || "")+this.children.map(x=>x.textContent).join(" ")},
  set(s){this.text=String(s);this.children=[]}
});
Element.prototype.addEventListener = function(name,f){this["on"+name]=f;};
"""
            setup += 'for (const k of '+json.dumps(keys)+') {new Element().id=k;$(k).value=""}\n'
            setup += '$("records").textContent='+json.dumps(json.dumps(data,ensure_ascii=False),ensure_ascii=False)+';\n'
            checks = r"""
const a=JSON.parse($("records").textContent);
const search=s=>{$("search").value=s;$("search").oninput()};
const select=(key,x)=>{$(key).value=x;$(key).onchange()};
assert.equal($("questions").children.length,a.questions.length);
assert.equal($("results").children.length,6);
assert.equal($("question").textContent,a.questions[0].text);
assert.equal($("previous").disabled,true);
$("next").onclick();
assert.equal($("question").textContent,a.questions[1].text);
assert.equal($("questions").children[1]["aria-current"],"true");
$("previous").onclick();
$("questions").children[12].onclick();
assert.equal($("question").textContent,a.questions[12].text);
search("第 9 题");
assert.equal($("questions").children.length,1);
assert.equal($("question").textContent,a.questions[8].text);
assert.equal($("next").disabled,true);
assert.equal(decodeURIComponent($("try").href.split("?question=")[1]),a.questions[8].text);
assert.ok($("results").textContent.includes(a.responses[a.questions[8].answers.mini[1].ref]));
search("<custom-nonexistent>");
assert.equal($("deck").hidden,true);
assert.equal($("results").children.length,0);
$("reset").onclick();
assert.equal($("deck").hidden,false);
assert.equal($("question").textContent,a.questions[0].text);
const targetScene=a.field?"serial":a.final?"return":"forward";
select("goal","probes");select("language","zh");select("scene",targetScene);
assert.equal($("questions").children.length,5);
assert.equal($("try").href.startsWith("../ask/index.html#"+targetScene+"?"),true);
$("reset").onclick();
for (const name of Object.keys(a.names)) {
 select("model",name);
 const stats=a.summary[name];
 if (a.field) {
   select("transition","strict");assert.equal($("questions").children.length,100-a.strict[name]);
   select("transition","location");assert.equal($("questions").children.length,stats.after-a.strict[name]);
   select("transition","marked");assert.equal($("questions").children.length,64);
 }
 for (const key of ["lost","fixed","neither","stopped","miss","allpass"]) {
    select("transition",key);
    const expected=key==="allpass"?stats.after:key==="miss"?stats.n-stats.after:
                   key==="stopped"?(stats.blocked||0):(stats[key]||0);
    assert.equal($("questions").children.length,expected);
    if(expected) {
      assert.equal($("results").children.length,2);
      assert.ok($("results").textContent.includes(a.models[name].sha256));
    }
 }
}
"""
            result = subprocess.run([NODE,"-"],input=setup+script+checks,encoding="utf-8",
                                    capture_output=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr[-1200:])
