"""Check the frozen four-way comparison and operate its filters via Node's DOM stand-in."""
import hashlib
import json
import re
import subprocess
import unittest

from tests.test_lab_view import NODE, DOM
from tools import transfer_gallery as gallery


def unpack(folder=gallery.DATA):
    page=gallery.build_transfer(folder).decode("utf-8")
    block,=re.findall(r'<script id="records" type="application/json">(.*?)</script>',page,re.S)
    client,=re.findall(r'<script>(.*?)</script>',page,re.S)
    return page,json.loads(block),client


def exercise(test,page,data,script):
    keys=re.findall(r'\bid="([^"]+)"',page.split('<script id="records"')[0])+["records"]
    test.assertEqual(len(set(keys)),len(keys))
    setup=DOM+r"""
const $ = key=>ids.get(key);
Object.defineProperty(Element.prototype,"textContent",{
  get(){return (this.text || "")+this.children.map(x=>x.textContent).join(" ")},
  set(s){this.text=String(s);this.children=[]}
});
"""
    setup+='for (const k of '+json.dumps(keys)+') {new Element().id=k;$(k).value=""}\n'
    setup+='const a='+json.dumps(data,ensure_ascii=False,separators=(",",":"))+';\n'
    setup+='$("records").textContent=JSON.stringify(a);const location={hash:"#Q113"};\n'
    checks=r"""
const search=s=>{$("search").value=s;$("search").oninput()};
const select=(key,x)=>{$(key).value=x;$(key).onchange()};
const all=Object.keys(a.models);
const field=k=>$(k).textContent;
assert.equal(field("question"),a.questions[112].text);
assert.equal(decodeURIComponent($("try").href),"../ask/index.html#bus?question="+a.questions[112].text);
$("reset").onclick();
const total=all.length*a.questions.length;
const score=(key,metric)=>a.questions.reduce((s,q)=>s+all.filter(n=>q.answers[key][n][metric]).length,0);
assert.ok(field("count").includes(total+" 组对应答卷"));
assert.ok(field("count").includes(score("plain","strict")+" → "+score("full","strict")));
assert.equal($("questions").children.length,150);
assert.equal($("results").children.length,all.length);
assert.equal($("previous").disabled,true);
$("next").onclick();assert.equal(field("question"),a.questions[1].text);
$("previous").onclick();assert.equal(field("question"),a.questions[0].text);
$("questions").children[20].onclick();assert.equal(field("question"),a.questions[20].text);
select("mode","marked");assert.equal($("questions").children.length,95);
select("mode","extra");assert.equal($("questions").children.length,28);
select("mode","safety");assert.equal($("questions").children.length,8);
select("mode","");select("scene","serial");select("lang","en");
assert.equal($("questions").children.length,25);
select("goal","probes");assert.equal($("questions").children.length,5);
$("reset").onclick();
select("pair","baseline");assert.equal($("metric").disabled,true);
assert.ok(field("count").includes(score("baseline","ok")+" → "+score("full","ok")));
select("model","index");assert.equal($("pair").disabled,true);
assert.equal($("pair").value,"prior");assert.equal($("metric").disabled,false);
select("metric","strict");assert.match(field("count"),/111 → 131/);
select("mode","miss");assert.equal($("questions").children.length,19);
select("mode","error");assert.equal($("questions").children.length,
  a.questions.filter(q=>q.answers.full.index.error||q.answers.prior.index.error).length);
$("reset").onclick();select("model",all[0]);search("第 13 题");
const target=a.questions[12], result=target.answers.full[all[0]];
assert.equal(field("question"),target.text);
assert.ok(field("results").includes(target.prompts.full));
assert.ok(field("results").includes(target.prompts.plain));
assert.ok(field("results").includes(result.output));
if (result.stderr) assert.ok(field("results").includes(result.stderr));
search("unmatched request not in questions");
assert.equal($("deck").hidden,true);assert.equal($("results").children.length,0);
assert.equal(field("question"),"");assert.equal($("try").href,"../ask/index.html");
search("Ｐ００４");assert.ok($("questions").children.length>0);
assert.equal($("deck").hidden,false);$("reset").onclick();
for(const n of all) {
  select("model",n);
  for (const [key,fn] of [["lost",(a,b)=>a&&!b],["fixed",(a,b)=>!a&&b],["neither",(a,b)=>!a&&!b]]) {
    select("mode",key);
    const subset=a.questions.filter(q=>fn(q.answers.plain[n].strict,q.answers.full[n].strict));
    assert.equal($("questions").children.length,subset.length);
    if (subset.length) assert.equal(field("question"),subset[0].text);
  }
}
"""
    proc=subprocess.run([NODE,"-"],input=setup+script+"\n"+checks,encoding="utf-8",
                        timeout=35,capture_output=True)
    test.assertEqual(proc.returncode,0,proc.stderr[-1800:])


class TransferGallery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page,cls.data,cls.client=unpack()

    def test_frozen_first_answers_only(self):
        d=self.data
        self.assertNotIn("@@SCRIPT@@",self.page)
        self.assertEqual(len(d["questions"]),150)
        self.assertEqual(len(d["models"]),5)
        self.assertEqual(gallery.score(d["questions"],"full",["index"],"strict"),(131,150))
        self.assertEqual(gallery.score(d["questions"],"prior",["index"],"strict"),(111,150))
        self.assertIsNone(gallery.score(d["questions"],"baseline",d["models"],"strict"))
        self.assertEqual(len(d["hash"]),64)
        keys=set()
        for q in d["questions"]:
            self.assertTrue(q["prompts"]["plain"].endswith(q["text"]+" ->"))
            for e,answers in q["answers"].items():
                self.assertEqual(set(answers),set(d["models"])|({"index"} if e in ("full","prior") else set()))
                for row in answers.values():
                    keys.add(row["output"])
                    if row["error"]:
                        self.assertFalse(row["ok"])
                    if row["strict"]:
                        self.assertTrue(row["ok"])
                    if row["ok"]:
                        self.assertEqual(row["raw"],q["goal"])
                        self.assertEqual(row["selected"],q["goal"])
        self.assertEqual(set(d["responses"]),keys)
        for key,text in d["responses"].items():
            self.assertEqual(hashlib.sha256(text.encode("utf-8")).hexdigest(),key)

    @unittest.skipUnless(NODE,"Optional interactive check requires Node.js")
    def test_actions_and_original_bytes(self):
        exercise(self,self.page,self.data,self.client)
