"""Same 70 new requests, same local binaries. Preserve empty answers and regressions."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import inspect
import json
import re
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))

from tools import cross_run, transfer_run, shift_scores as scores, shift_truth, shift_panel
from tools import handoff_study as study
from tools.shift_capture import digest, load, sources, write_first
from tools.shift_study import transcript

DATA=study.DATA
PANEL=ROOT/"docs/evidence/handoff-models"
RECORDS=None
ORIGINAL="67c1496fa9943312d25039d8a0357be54019edeb7e430493f25a01ddc2ebdf51"
MODES=("previous","plain","full","fixed")
MODELS=cross_run.MODELS
FIRST=cross_run.run.MODELS


def fixed():
    from tools import classic
    # Only the two archive index digests can be inserted into the original controller.
    code=re.sub(rb'^(RECORDS|NEW_PIN)="[0-9a-f]{64}"$',rb'\1=None',Path(classic.__file__).read_bytes(),flags=re.M)
    if sha256(code).hexdigest()!=ORIGINAL or classic.MODELS!=FIRST:
        raise ValueError("Changed fixed-template control")
    return classic


def indices(cases,styles):
    boards=sorted(shift_truth.BOARDS)
    if len(cases)!=210 or len(styles)!=210:
        raise ValueError("Expect a complete 210-question paper")
    cells={(q[0],q[1],q[3],style) for q,style in zip(cases,styles)}
    if cells!={(b,l,t,s) for b in boards for l in scores.LANGS for t in scores.TOPICS for s in scores.STYLES}:
        raise ValueError("Duplicated or omitted style")
    out=[]
    counts=Counter()
    for i,((board,lang,_,topic),style) in enumerate(zip(cases,styles),1):
        cell=(boards.index(board),scores.LANGS.index(lang),scores.TOPICS.index(topic))
        if style==scores.STYLES[(sum(cell)+1)%3]:
            out.append(i)
            counts[cell]+=1
    if len(cases)!=len(styles) or len(out)!=70 or len(counts)!=70:
        raise ValueError("Expect one item per board, language and topic")
    return out


def groups():
    return [(mode,m)for mode in MODES for m in (FIRST if mode=="fixed" else MODELS)]


def rules():
    bound={f.__module__.split(".")[-1]+"."+f.__name__:sha256(inspect.getsource(f).encode()).hexdigest()
           for f in (indices,groups,config,capture,fixed,evaluate,verify,rows,context,totals,compare,
                     shift_panel.evaluate,transfer_run.runtime)}
    return dict(source=bound,control=ORIGINAL)


def config(cases,styles):
    if len(FIRST)!=5 or len(MODELS)!=11 or any(MODELS[m]!=v for m,v in FIRST.items()):
        raise ValueError("Model file identities changed")
    return dict(ids=indices(cases,styles),sizes={mode:len(FIRST if mode=="fixed" else MODELS) for mode in MODES},
                models=MODELS,first=FIRST,runtime=cross_run.verify.RUNTIME,timeout=110)


def capture(name,mode,runner,model,source,output):
    """No retry or replacement. Use another checkout only for the old executable."""
    if (mode,name) not in groups():
        raise ValueError("Unknown group")
    cases,styles,_,_,_=study.paper()
    meta=load(DATA/"manifest.json")
    ids=indices(cases,styles)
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
                    print(name,mode,n,"/ 70",flush=True)
        return
    key="previous" if mode=="previous" else "current"
    if sources(source)!=meta[key]["inputs"] or any(digest(source/f)!=h for f,h in meta["fixtures"].items()):
        raise ValueError("Use a checkout of "+meta[key]["commit"])
    recipe=transfer_run.PLAIN if mode=="plain" else transfer_run.FULL
    with output.open("x",encoding="utf-8",newline="\n") as stream:
        for n,number in enumerate(ids,1):
            scene,_,q,_=cases[number-1]
            code,out,err,error=transfer_run.invoke(source,recipe,scene,q,runner,model,boards=meta["boards"])
            write_first(stream,dict(id=n,question=number,exit=code,stdout=out,stderr=err,error=error))
            if not n%10:
                print(name,mode,n,"/ 70",flush=True)


def evaluate(mode,records,context):
    cases,goals,world,ids,prior,now=context
    if len(records)!=len(ids):
        raise ValueError("Incomplete group")
    if mode in ("previous","full"):
        return shift_panel.evaluate(records,cases,goals,world,ids,prior if mode=="previous" else now)
    plain=[]
    original=fixed() if mode=="fixed" else None
    for n,(r,i) in enumerate(zip(records,ids),1):
        scene,lang,q,topic=cases[i-1]
        if mode=="fixed":
            prediction=original.inspect(r,n,lang,q)
            plain.append(dict(id=i,first=prediction or None,routed=prediction==topic,empty=not prediction))
            continue
        if mode!="plain" or r["id"]!=n or r["question"]!=i:
            raise ValueError("Mismatched unhinted response")
        trace=scores.trace(r)
        reference=scores.trace(now[i-1])
        if not reference or (trace and (trace.get("hint","missing") is not None or
                                       trace["index"]!=reference["index"] or trace["reason"]!=reference["reason"])):
            raise ValueError("Unhinted model should not have an extra suggestion")
        empty=not r["stdout"].strip()
        if empty!=(r["error"]in ("no output","timeout")):
            raise ValueError("Unaccounted empty response")
        if not empty and (not trace or scores.reply(r).get("raw")!=trace.get("raw") or r["error"]):
            raise ValueError("Model output changed")
        result=scores.grade(r,cases[i-1],goals[i-1],world[scene],external=True)
        if trace and result["first"] not in scores.TOPICS:
            raise ValueError("Invalid category")
        blocked=bool(trace and trace["index"]=="other" and result["first"]!="other")
        if blocked and not empty and scores.reply(r).get("topic")!="other":
            raise ValueError("A physical restriction was not honoured")
        plain.append(dict(id=i,blocked=blocked,empty=empty,**result))
    return plain


def context():
    if not study.RECORDS or digest(DATA/"records.json")!=study.RECORDS:
        raise ValueError("Need registered built-in answers")
    cases,styles,goals,world,_=study.paper()
    refs=[]
    for f in ("previous.jsonl","current.jsonl"):
        if digest(DATA/f)!=load(DATA/"records.json")[f]:
            raise ValueError("Changed built-in answers")
        refs.append(transcript(DATA/f,len(cases)))
    return cases,goals,world,indices(cases,styles),*refs


def rows(folder):
    shared=context()
    expected={mode+"/"+name+".jsonl" for mode,name in groups()}
    actual={p.relative_to(folder).as_posix() for p in folder.rglob("*.jsonl")}
    if actual!=expected:
        raise ValueError("Missing or extra model groups")
    return {mode:{name:evaluate(mode,transcript(folder/mode/(name+".jsonl"),70),shared)
                  for which,name in groups() if mode==which}for mode in MODES}


def totals(batch):
    keys=("routed","empty") if "complete" not in batch[0] else ("routed","executed","complete","empty","exposed","blocked")
    return dict(n=len(batch),**{k:sum(bool(r[k])for r in batch)for k in keys})


def compare(groups):
    if (set(groups)!=set(MODES) or
            any(set(groups[mode])!=set(FIRST if mode=="fixed" else MODELS) for mode in MODES)):
        raise ValueError("Incomplete model roster")
    ids=None
    for group in groups.values():
        for batch in group.values():
            keys=[r["id"] for r in batch]
            if (len(keys)!=70 or len(set(keys))!=70 or
                    any(type(i) is not int or not 1<=i<=210 for i in keys) or
                    (ids is not None and keys!=ids)):
                raise ValueError("Incomplete or unpaired panel")
            ids=keys
    result={}
    for mode,data in groups.items():
        result[mode]={name:totals(values)for name,values in data.items()}
        result[mode]["all"]=totals([r for values in data.values()for r in values])
    for before,after,metric in (("previous","full","complete"),("plain","full","complete"),
                                ("previous","full","routed"),("plain","full","routed"),
                                ("fixed","plain","routed"),("fixed","full","routed")):
        left=groups[before]
        right=groups[after]
        changes=dict(gained=0,lost=0,both=0,neither=0)
        shared=set.intersection(*(set(r["id"] for r in values)for values in left.values()))
        if len(shared)!=70:
            raise ValueError("All models must get exactly the same subset")
        for name in left:
            for a,b in zip(left[name],right[name]):
                if a["id"]!=b["id"]:
                    raise ValueError("Comparison is not paired")
                changes[("neither","gained","lost","both")[2*int(a[metric])+int(b[metric])]]+=1
        result["-".join((before,after,metric))]=dict(changes,n=sum(changes.values()),
             left=sum(x[metric] for name in left for x in left[name]),
             right=sum(x[metric] for name in left for x in right[name]),
             unanimous=[len(set.intersection(*(set(x["id"] for x in batch[k] if x[metric])for k in left)))
                        for batch in (left,right)])
    return result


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
