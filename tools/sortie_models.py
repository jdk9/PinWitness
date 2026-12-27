"""Matched decisions from the registered local models on all sixty independent keypad requests."""
from hashlib import sha256
from pathlib import Path
import argparse
import inspect
import json
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))

from tools import handoff_models as common, sortie_study as study
from tools.handoff_models import FIRST, MODELS, MODES, fixed, groups, totals, evaluate
from tools.shift_capture import digest, load, sources, write_first
from tools.shift_study import transcript
from tools import transfer_run

DATA=study.DATA
PANEL=ROOT/"docs/evidence/sortie-models"
RECORDS=None


def rules():
    return dict(common=common.rules(),local={f.__name__:sha256(inspect.getsource(f).encode()).hexdigest()
                for f in (config,capture,context,rows,compare,verify)})


def config():
    if len(FIRST)!=5 or len(MODELS)!=11 or any(MODELS[n]!=v for n,v in FIRST.items()):
        raise ValueError("Different model files")
    return dict(ids=list(range(1,61)),models=MODELS,first=FIRST,timeout=110,runtime=common.cross_run.verify.RUNTIME,
                sizes={mode:len(FIRST if mode=="fixed" else MODELS) for mode in MODES})


def capture(name,mode,runner,model,source,output):
    """No retry or replacement. Use another checkout only for the old executable."""
    if (mode,name) not in groups():
        raise ValueError("Unknown group")
    cases,_,_=study.paper()
    meta=load(DATA/"manifest.json")
    ids=config()["ids"]
    transfer_run.runtime(name,runner,model,models=MODELS)
    if mode=="fixed":
        original=fixed()
        with original.isolated(source) as (path,templates),output.open("x",encoding="utf-8",newline="\n") as stream:
            for n,number in enumerate(ids,1):
                _,lang,q,_=cases[number-1]
                start=time.monotonic_ns()
                code,raw,error=original.invoke(path,runner,model,q)
                r=dict(id=n,prompt=templates[lang].format(q=q),raw=raw,exit=code,error=error,
                       ms=(time.monotonic_ns()-start)//1000000)
                write_first(stream,r)
                original.inspect(r,n,lang,q)
                if not n%10:
                    print(name,mode,n,"/ 60",flush=True)
        return
    key="previous" if mode=="previous" else "current"
    if sources(source)!=meta[key]["inputs"]:
        raise ValueError("Use a checkout of "+meta[key]["commit"])
    recipe=transfer_run.PLAIN if mode=="plain" else transfer_run.FULL
    with output.open("x",encoding="utf-8",newline="\n") as stream:
        for n,number in enumerate(ids,1):
            scene,_,q,_=cases[number-1]
            code,out,err,error=transfer_run.invoke(source,recipe,scene,q,runner,model,boards=study.boards())
            write_first(stream,dict(id=n,question=number,exit=code,stdout=out,stderr=err,error=error))
            if not n%10:
                print(name,mode,n,"/ 60",flush=True)


def context():
    if not study.RECORDS or digest(DATA/"records.json")!=study.RECORDS:
        raise ValueError("Need registered built-in answers")
    cases,goals,world=study.paper()
    index=load(DATA/"records.json")
    if index["manifest.json"]!=digest(DATA/"manifest.json") or any(index[k]!=digest(DATA/k)for k in study.FILES):
        raise ValueError("Different question set or answers")
    return (cases,goals,{"sortie":world},config()["ids"],transcript(DATA/"previous.jsonl",60),
            transcript(DATA/"current.jsonl",60))


def rows(folder):
    shared=context()
    expected={mode+"/"+name+".jsonl" for mode,name in groups()}
    actual={p.relative_to(folder).as_posix() for p in folder.rglob("*.jsonl")}
    if actual!=expected:
        raise ValueError("Missing or extra model groups")
    return {mode:{name:evaluate(mode,transcript(folder/mode/(name+".jsonl"),60),shared)
                  for which,name in groups() if mode==which}for mode in MODES}


def compare(data):
    if set(data)!=set(MODES) or {(k,m)for k,v in data.items()for m in v}!=set(groups()):
        raise ValueError("Incomplete model roster")
    out={}
    for mode,entries in data.items():
        if any([r["id"] for r in rows]!=config()["ids"] for rows in entries.values()):
            raise ValueError("Mismatched panel order")
        out[mode]={m:totals(rows)for m,rows in entries.items()}
        out[mode]["all"]=totals([r for rows in entries.values() for r in rows])
    for before,after,metric in (("previous","full","complete"),("plain","full","complete"),
                                ("previous","full","routed"),("plain","full","routed"),
                                ("fixed","plain","routed"),("fixed","full","routed")):
        names=data[before]
        left,right=({(m,r["id"])for m in names for r in data[mode][m] if r[metric]}for mode in (before,after))
        all_correct=[len(set.intersection(*({i for k,i in side if k==m} for m in names))) for side in (left,right)]
        n=len(names)*60
        out["-".join((before,after,metric))]=dict(n=n,unanimous=all_correct,left=len(left),right=len(right),
            both=len(left&right),neither=n-len(left|right),gained=len(right-left),lost=len(left-right))
    return out


def verify(folder=PANEL):
    if not RECORDS or digest(folder/"records.json")!=RECORDS:
        raise ValueError("Model archive index changed")
    spec=load(folder/"records.json")
    expected={mode+"/"+m+".jsonl" for mode,m in groups()}
    if (set(spec["answers"])!=expected or spec["manifest"]!=digest(DATA/"manifest.json") or
            any(digest(folder/k)!=sha for k,sha in spec["answers"].items())):
        raise ValueError("Changed model evidence")
    return rows(folder)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode",choices=MODES)
    p.add_argument("--name",choices=tuple(MODELS))
    for arg in ("runner","gguf","source","out"):
        p.add_argument("--"+arg,type=Path)
    p.add_argument("--rows",action="store_true")
    a=p.parse_args()
    if a.mode:
        if not (a.name and a.runner and a.gguf and a.source and a.out) or a.rows:
            p.error("Use --name --runner --gguf --source --out")
        capture(a.name,a.mode,a.runner.resolve(),a.gguf.resolve(),a.source.resolve(),a.out.resolve())
    else:
        if a.name or a.runner or a.gguf or a.source or a.out:
            p.error("Specify a mode to capture")
        data=verify()
        print(json.dumps(data if a.rows else compare(data),sort_keys=True,ensure_ascii=False))
