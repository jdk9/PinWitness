"""Replay the registered questions, in their original order, outside the archive."""
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))

from tools import greenhouse_scene, shift_truth, transfer_run
from tools.greenhouse_capture import digest, encode, sources, write_first

DATA = ROOT/"docs/evidence/shift"
load = shift_truth.load


def command(folder, questions, output):
    """One clean CLI process per question. No labels, examples or targets enter its arguments."""
    boards = shift_truth.arguments()
    with output.open("x",encoding="utf-8",newline="\n") as stream:
        for i,(scene,_,q,_) in enumerate(questions,1):
            code, out, err, _ = transfer_run.invoke(folder, transfer_run.FULL, scene, q, None, None, boards=boards)
            write_first(stream,dict(id=i,exit=code,stdout=out,stderr=err))
            if not i%10:
                print(i,"/",len(questions),"captured",flush=True)


def config():
    from tools import ask_lab
    from pinwitness import desk
    from pinwitness.__main__ import NAMES
    boards = {v[0]:v for v in (*ask_lab.SCENES,greenhouse_scene.SCENE)}
    return desk.data([ask_lab.scene(*boards[name]) for name in shift_truth.BOARDS],NAMES,public=True)


def offline(questions, output):
    """Run the actual embedded JavaScript in a DOM harness. This is not a browser rendering test."""
    from pinwitness import desk
    from tests.test_lab_view import DOM, NODE
    if not NODE:
        raise ValueError("Node.js is required for the offline script")
    document = desk.page(config())
    payload, = re.findall(r'<script id="data" type="application/json">(.*?)</script>',document,re.S)
    script, = re.findall(r'<script>(.*?)</script>',document,re.S)
    start = DOM + """
const byKey = id=>ids.get(id);
Object.defineProperty(Element.prototype,"textContent",{
  get(){return (this.text||"")+this.children.map(y=>y.textContent).join(" ")},
  set(s){this.text=String(s);this.children=[]}
});
Element.prototype.addEventListener=function(name,cb){this["on"+name]=cb};
const tabs=["changes","probes","log","coverage"].map(t=>{
  const el=new Element(); el.dataset.topic=t; return el;
});
document.querySelectorAll=q=>{assert.equal(q,"[data-topic]");return tabs};
const location={hash:""};
"""
    for key in re.findall(r'\bid="([^"]+)"',document.split('<script id="data"')[0]):
        start += 'new Element().id='+json.dumps(key)+';\n'
    start += 'new Element().id="data"; byKey("data").textContent='+json.dumps(payload)+';\n'
    start += 'byKey("scene").value="conflict";byKey("question").value="";\n'
    prompts = [[s,q] for s,_,q,_ in questions]
    exercise = "\nconst prompts="+json.dumps(prompts)+";\n"+"""
prompts.forEach(([scene,q],i)=>{
  const id=i+1;
  try {
    if(byKey("scene").value!==scene) {
      byKey("scene").value=scene;
      byKey("scene").onchange();
    }
    byKey("question").value=q;
    byKey("go").onclick();
    const result={id,scene:byKey("scene").value,proofHidden:byKey("proof").hidden,linksHidden:byKey("links").hidden};
    for(const key of ["topic","headline","answer","raw","notice"])result[key]=byKey(key).textContent;
    console.log(JSON.stringify(result));
  } catch (err) {
    console.log(JSON.stringify({id,error:String(err.name)}));
  }
});
"""
    with output.open("xb") as stream:
        proc = subprocess.run([NODE,"-"],input=(start+script+exercise).encode(),stdout=stream,
                              stderr=subprocess.PIPE,timeout=450)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode("utf8","replace")[-1200:])


def reproduce(edition, source, output):
    spec = load(DATA/"manifest.json")
    mode = "current" if edition=="offline" else edition
    if edition=="offline" and source!=ROOT:
        raise ValueError("Run this file from the registered current checkout")
    if sources(source)!=spec[mode]["inputs"] or shift_truth.arguments()!=spec["boards"]:
        raise ValueError("Check out the registered program")
    if any(digest(source/f)!=h for f,h in spec["fixtures"].items()):
        raise ValueError("Check the seven fixture directories in the worktree")
    if digest(DATA/"questions.json")!=spec["paper"]["questions"]:
        raise ValueError("The question list has changed")
    questions = load(DATA/"questions.json")
    if edition=="offline":
        offline(questions,output)
    else:
        command(source,questions,output)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition",choices=("previous","current","offline"))
    parser.add_argument("--source",type=Path,default=ROOT)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    reproduce(args.edition,args.source.resolve(),args.out)
