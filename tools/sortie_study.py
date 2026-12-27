"""Verify the unseen keypad study or reproduce its answers with the registered software."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
import argparse
import inspect
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))

from tools import sortie_truth as truth, sortie_check, transfer_run, cross_run
from tools import shift_scores as scores, shift_capture as capture, shift_study as prior
from tools.shift_capture import load, digest, write_first, sources
from tools.shift_study import transcript, FILES, summary

DATA = ROOT/"docs/evidence/sortie"
PAPER = ("questions","targets","facts")
RECORDS = "26acf40c54f1a852fa57cc601aa3f2cf89356ad649eba7f7ada517d6331f2ae2"
BOARD = "f4a5727a895be94162525d23327695a68926004c98d43e158a137af61926f723"


def fixtures():
    spec = ROOT/"docs/sortie-SHA256SUMS.txt"
    if digest(spec)!=BOARD:
        raise ValueError("Different independent source list")
    files = {}
    for line in spec.read_text("utf-8").splitlines():
        expected,name = line.split("  ",1)
        if digest(ROOT/name)!=expected:
            raise ValueError("Inconsistent independent fixture or check")
        files[name] = expected
    if len(files)!=9:
        raise ValueError("Expected the two projects, readings and independent checks")
    return files


def preset():
    from tools import sortie_models as panel
    return dict(original=prior.preset(), fixture=digest(Path(truth.__file__)),
                reader={f.__name__:sha256(inspect.getsource(f).encode()).hexdigest()
                        for f in (fixtures, validate, paper, config, boards, reproduce, grade, verify, report)},
                panel=panel.rules())


def validate(cases, goals, world):
    expect = Counter({("sortie",l,t):6 for l in scores.LANGS for t in scores.TOPICS})
    if (len(cases)!=len(goals) or Counter((b,l,t) for b,l,q,t in cases)!=expect or
            Counter(g["need"] for g in goals if g["need"] in scores.REASONS)!=Counter(dict.fromkeys(scores.REASONS,4))):
        raise ValueError("Check the question allocation")
    for (_,lang,q,topic),goal in zip(cases,goals):
        if not q or q!=q.strip() or not q.isprintable() or len(q.encode("utf-8"))>512:
            raise ValueError("Invalid prompt")
        scores.check_goal(topic,goal,world)
    if (sum(bool(g["items"]) for g in goals)!=42 or sum(bool(g["fact"]) for g in goals)!=18):
        raise ValueError("Changed object or fact requirements")
    for fn in (cross_run.verify.normalized,cross_run.shape):
        unique = {fn(q) for _,_,q,_ in cases}
        if len(unique)!=60:
            raise ValueError("Repeated question or template")
        for name in ("independent","shift","handoff"):
            old = DATA.parent/name/"questions.json"
            if old.is_file() and not unique.isdisjoint(fn(q) for _,_,q,_ in load(old)):
                raise ValueError("Previous question was reused")
    assigned = {k:set() for k in ("log","probes")}
    for (*_,topic),g in zip(cases,goals):
        if topic in assigned:
            assigned[topic].update(g["items"])
    if not {"P002","P005","P014","P015","P019"}<=assigned["log"] or len(assigned["probes"])<8:
        raise ValueError("Missing blank, skipped or design cases")


def paper():
    from pinwitness import __version__
    from tools import sortie_models as panel
    meta = load(DATA/"manifest.json")
    if (meta.get("schema")!="pinwitness/sortie-1" or meta["preset"]!=preset() or
            meta["fixtures"]!=fixtures() or meta["boards"]!={"sortie":truth.arguments()} or
            meta["panel"]!=panel.config() or set(meta["paper"])!=set(PAPER) or
            any(digest(DATA/(k+".json"))!=meta["paper"][k] for k in PAPER) or
            meta["current"]["inputs"]==meta["previous"]["inputs"]):
        raise ValueError("Wrong board, software or test conditions")
    if __version__==meta["current"]["version"] and sources(ROOT)!=meta["current"]["inputs"]:
        raise ValueError("Different program inputs")
    sortie_check.verify()
    cases,goals,world = [load(DATA/(name+".json")) for name in PAPER]
    if truth.build()!=world:
        raise ValueError("Incorrect answer key")
    validate(cases,goals,world)
    return cases,goals,world


def boards():
    """Use the exact same registered project even with an older source checkout."""
    return {"sortie":[str(ROOT/x) if x.startswith("examples/") else x for x in truth.arguments()]}


def config():
    from tools import ask_lab, greenhouse_scene
    from pinwitness import desk
    from pinwitness.__main__ import NAMES
    specs = (*ask_lab.SCENES,greenhouse_scene.SCENE,truth.SCENE)
    return desk.data([ask_lab.scene(*spec) for spec in specs],NAMES,public=True)


def reproduce(edition,source,output):
    cases,_,_ = paper()
    meta = load(DATA/"manifest.json")
    key = "current" if edition=="offline" else edition
    if sources(source)!=meta[key]["inputs"]:
        raise ValueError("Use the registered source tree "+meta[key]["commit"])
    if edition=="offline":
        if source.resolve()!=ROOT:
            raise ValueError("Run the browser script in its registered checkout")
        # Supply the eighth scene to the original seven-board DOM harness. No answers are injected.
        with patch.object(capture,"config",config):
            capture.offline(cases,output)
        return
    with output.open("x",encoding="utf-8",newline="\n") as stream:
        for n,(board,_,question,_) in enumerate(cases,1):
            code,out,err,_ = transfer_run.invoke(source,transfer_run.FULL,board,question,None,None,boards=boards())
            write_first(stream,dict(id=n,exit=code,stdout=out,stderr=err))
            if n%10==0:
                print(edition,n,"/ 60",flush=True)


def grade(folder):
    cases,goals,world = paper()
    prev,cur,web = [transcript(folder/f,len(cases)) for f in FILES]
    cfg = config()
    rows = []
    for i,(case,g,a,b,c) in enumerate(zip(cases,goals,prev,cur,web),1):
        board,lang,q,topic = case
        rows.append(dict(id=i,scene=board,lang=lang,topic=topic,question=q,goal=g,
                         previous=scores.grade(a,case,g,world), current=scores.grade(b,case,g,world),
                         parity=scores.parity(b,c,board,cfg)))
    return rows


def report(rows):
    out = {"all":summary(rows)}
    for field in ("lang","topic"):
        out[field] = {k:summary([r for r in rows if r[field]==k]) for k in sorted({r[field]for r in rows})}
    return out


def verify(folder=DATA):
    if not RECORDS or digest(folder/"records.json")!=RECORDS:
        raise ValueError("Changed answer index")
    records=load(folder/"records.json")
    if (set(records)!={*FILES,"manifest.json"} or records["manifest.json"]!=digest(DATA/"manifest.json") or
            any(digest(folder/f)!=records[f] for f in FILES)):
        raise ValueError("Changed first answer or registration")
    return grade(folder)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("verify","previous","current","offline"),nargs="?",default="verify")
    p.add_argument("--source",type=Path,default=ROOT)
    p.add_argument("--out",type=Path)
    p.add_argument("--rows",action="store_true")
    a=p.parse_args()
    if a.mode=="verify":
        if a.out or a.source!=ROOT:
            p.error("Verification uses archived evidence")
        rows=verify()
        print(json.dumps(dict(rows=rows,report=report(rows)) if a.rows else report(rows),ensure_ascii=False))
    else:
        if not a.out or a.rows:
            p.error("Choose a new --out file")
        reproduce(a.mode,a.source.resolve(),a.out.resolve())
