"""Register/replay the second seven-board trial. The first trial is held intact."""
from pathlib import Path
from hashlib import sha256
import argparse
import inspect
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from tools import shift_study as original, shift_scores as scores, shift_truth as truth
from tools import shift_capture as capture
from tools.shift_capture import digest, load, sources
from tools.shift_study import FILES, PAPER, pairs, paired_results, transcript, report, summary

DATA = ROOT/"docs/evidence/handoff"
RECORDS = "52e410e7eb13c7e90e2efbc49e096aea4cb998762110d2eefc317038e8d737a8"


def preset():
    """Bind the previous rubric plus this reader, the runners and the model test design."""
    from tools import handoff_models
    return dict(original=original.preset(),
                reader={f.__name__:sha256(inspect.getsource(f).encode()).hexdigest()
                        for f in (paper, reproduce, grade, verify, report, summary)},
                panel=handoff_models.rules())


def paper():
    from pinwitness import __version__
    from tools import handoff_models as panel
    meta = load(DATA/"manifest.json")
    if (meta.get("schema")!="pinwitness/handoff-1" or meta["preset"]!=preset()
            or meta["boards"]!=truth.arguments() or not meta["fixtures"]
            or any(digest(ROOT/n)!=h for n,h in meta["fixtures"].items())
            or set(meta["paper"])!=set(PAPER)
            or any(digest(DATA/(k+".json"))!=meta["paper"][k] for k in PAPER)
            or meta["current"]["commit"]==meta["previous"]["commit"]
            or meta["current"]["inputs"]==meta["previous"]["inputs"]):
        raise ValueError("Changed test conditions or paper")
    if __version__==meta["current"]["version"] and sources(ROOT)!=meta["current"]["inputs"]:
        raise ValueError("Program changed after registration")
    cases, styles, goals, world = [load(DATA/(name+".json")) for name in PAPER]
    if world!=truth.assemble():
        raise ValueError("Fixture and stored facts disagree")
    scores.validate(cases,styles,goals,world)
    links = pairs(cases,styles,goals)
    if (len(links)!=28 or meta["panel"]!=panel.config(cases,styles)
            or sum(bool(g["fact"]) for g in goals)!=42 or sum(bool(g["items"]) for g in goals)!=147):
        raise ValueError("Design no longer matches the declared sample")
    from tools import cross_run
    old = original.load(original.DATA/"questions.json")
    def keys(items):
        return [{fn(q) for _,_,q,_ in items} for fn in (cross_run.verify.normalized,cross_run.shape)]
    for seen, now in zip(keys(old),keys(cases)):
        if len(now)!=len(cases) or not seen.isdisjoint(now):
            raise ValueError("Repeated earlier wording or repeated template")
    return cases, styles, goals, world, links


def reproduce(edition, source, output):
    cases, *_ = paper()
    meta = load(DATA/"manifest.json")
    key = "current" if edition=="offline" else edition
    if (sources(source)!=meta[key]["inputs"] or any(digest(source/f)!=h for f,h in meta["fixtures"].items())):
        raise ValueError("Use a checkout of "+meta[key]["commit"])
    if edition=="offline":
        if source.resolve()!=ROOT:
            raise ValueError("Run offline capture from the registered candidate")
        capture.offline(cases,output)
    else:
        capture.command(source,cases,output)


def grade(folder):
    cases, styles, goals, world, links = paper()
    prev,cur,ui = [transcript(folder/f,len(cases)) for f in FILES]
    cfg = capture.config()
    rows = []
    for i,(case,s,g,a,b,c) in enumerate(zip(cases,styles,goals,prev,cur,ui),1):
        board,lang,q,topic = case
        rows.append(dict(id=i,scene=board,lang=lang,style=s,topic=topic,question=q,goal=g,
                         previous=scores.grade(a,case,g,world[board]),
                         current=scores.grade(b,case,g,world[board]),
                         parity=scores.parity(b,c,board,cfg)))
    return rows,paired_results(rows,links)


def verify(folder=DATA):
    if not RECORDS or digest(folder/"records.json")!=RECORDS:
        raise ValueError("Changed answer index")
    bound = load(folder/"records.json")
    if (set(bound)!={*FILES,"manifest.json"} or bound["manifest.json"]!=digest(DATA/"manifest.json")
            or any(digest(folder/f)!=bound[f] for f in FILES)):
        raise ValueError("Changed answer or manifest")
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
        rows,links=verify()
        data=report(rows,links)
        if a.rows:
            data=dict(rows=rows,pairs=links,report=data)
        print(json.dumps(data,ensure_ascii=False,sort_keys=True))
    else:
        if not a.out or a.rows:
            p.error("Use a new --out path for each capture")
        reproduce(a.mode,a.source.resolve(),a.out.resolve())
