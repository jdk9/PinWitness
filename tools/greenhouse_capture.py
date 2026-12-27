"""Reproduce the Mist CLI and offline JavaScript study. No paid services or external models."""
from pathlib import Path
import json
import hashlib
import subprocess
import sys
import re

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from tools import greenhouse_scene as scene

DATA = ROOT / "docs/evidence/independent"


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",",":"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources(folder):
    return {p.relative_to(folder).as_posix():digest(p) for p in sorted((folder/"pinwitness").glob("*"))
            if p.is_file() and p.name != ".DS_Store"}


def write_first(file, row):
    file.write(encode(row)+"\n")
    file.flush()


def command(folder, questions, output):
    """Run each invocation exactly once. Do not silently drop failures or timeouts."""
    with output.open("x", encoding="utf-8", newline="\n") as file:
        for i, (_, language, q, _) in enumerate(questions,1):
            args = [sys.executable,"-B","-X","utf8","-m","pinwitness","ask",*scene.arguments(),
                    "--question",q,"--json","--trace-choice"]
            try:
                r = subprocess.run(args, cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, timeout=110)
                code, out, err = r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8")
            except subprocess.TimeoutExpired:
                code, out, err = -1, "", "timeout"
            write_first(file, dict(id=i, exit=code, stdout=out, stderr=err))
            if not i%10:
                print("Captured",i,"/",len(questions),flush=True)


def config():
    from pinwitness import desk
    from pinwitness.__main__ import NAMES
    from tools import ask_lab
    return desk.data([ask_lab.scene(*scene.SCENE)], NAMES, public=True)


def offline(questions, output):
    """Run the actual script once on the same questions with the project's lightweight DOM."""
    from tests.test_lab_view import DOM, NODE
    from pinwitness import desk
    if not NODE:
        raise ValueError("Node.js is required to replay the offline page")
    document = desk.page(config())
    payload, = re.findall(r'<script id="data" type="application/json">(.*?)</script>', document, re.S)
    script, = re.findall(r'<script>(.*?)</script>', document, re.S)
    setup = DOM + """
const byKey = key => ids.get(key);
Object.defineProperty(Element.prototype,"textContent", {
  get(){return (this.text || "") + this.children.map(x=>x.textContent).join(" ")},
  set(s){this.text=String(s);this.children=[]}
});
Element.prototype.addEventListener = function(name,callback){this["on"+name] = callback};
const tabs = ["changes","probes","log","coverage"].map(t=>{
  const el=new Element(); el.dataset.topic=t; return el;
});
document.querySelectorAll = q=>{assert.equal(q,"[data-topic]");return tabs;};
const location = {hash:""};
"""
    for key in re.findall(r'\bid="([^"]+)"', document.split('<script id="data"')[0]):
        setup += "new Element().id = "+json.dumps(key)+";\n"
    setup += 'new Element().id="data"; byKey("data").textContent='+json.dumps(payload)+';\n'
    setup += 'byKey("scene").value="mist"; byKey("question").value="";\n'
    rows = "\nconst prompts="+json.dumps([q[2] for q in questions])+""";
prompts.forEach((q,i)=>{
  const id = i+1;
  try {
    byKey("question").value=q;
    byKey("go").onclick();
    const result={id,proofHidden:byKey("proof").hidden,linksHidden:byKey("links").hidden};
    for(const name of ["topic","headline","answer","raw","notice"]) result[name]=byKey(name).textContent;
    console.log(JSON.stringify(result));
  } catch (err) {
    console.log(JSON.stringify({id,error:String(err.name)}));
  }
});
"""
    with output.open("xb") as file:
        res = subprocess.run([NODE,"-"],input=(setup+script+rows).encode("utf-8"),stdout=file,
                             stderr=subprocess.PIPE,timeout=110)
    if res.returncode:
        raise ValueError(res.stderr.decode("utf8","replace")[-600:])


def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition",choices=("previous","current","offline"))
    p.add_argument("--source",type=Path,default=ROOT)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    meta=json.loads((DATA/"manifest.json").read_bytes())
    version = "current" if a.edition=="offline" else a.edition
    folder = a.source.resolve()
    if a.edition=="offline" and folder != ROOT:
        raise ValueError("Use the latest checkout for the offline script")
    if sources(folder)!=meta[version]["inputs"]:
        raise ValueError("Check out the registered program revision")
    if any(digest(folder/f)!=d for f,d in meta["fixtures"].items()):
        raise ValueError("Copy the registered fixtures into the program worktree")
    if digest(DATA/"questions.json") != meta["paper"]["questions"]:
        raise ValueError("Question file has changed")
    questions=json.loads((DATA/"questions.json").read_bytes())
    if a.edition=="offline":
        offline(questions,a.out)
    else:
        command(folder,questions,a.out)


if __name__=="__main__":
    main()
