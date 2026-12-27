"""One common, pre-selected panel for the eleven optional local GGUFs."""
from pathlib import Path
import argparse
import hashlib
import inspect
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))

from tools import cross_run, shift_study, shift_truth, shift_scores, transfer_run
from tools.shift_capture import DATA, digest, sources, load, write_first

PANEL=ROOT/"docs/evidence/shift-panel"
RECORDS=None


def indices(cases,styles):
    boards=sorted(shift_truth.BOARDS)
    chosen=[]
    cells=set()
    for i,((scene,lang,_,topic),style) in enumerate(zip(cases,styles),1):
        key=(boards.index(scene),shift_scores.LANGS.index(lang),shift_scores.TOPICS.index(topic))
        if style==shift_scores.STYLES[sum(key)%3]:
            chosen.append(i)
            cells.add(key)
    if len(cases)!=len(styles) or len(cells)!=len(chosen) or len(chosen)!=70:
        raise ValueError("Expected one question for every board, language and topic combination")
    return chosen


def config(cases,styles):
    rules={f.__name__:hashlib.sha256(inspect.getsource(f).encode()).hexdigest()
           for f in (indices,evaluate,capture,transfer_run.runtime)}
    return dict(ids=indices(cases,styles),rules=rules,mode="full",models=cross_run.MODELS,
                runtime=cross_run.verify.RUNTIME,timeout=110)


def capture(name,runner,model,output):
    """Offline only. Never retries: a missing response is itself the recorded outcome."""
    spec=load(DATA/"manifest.json")
    cases,styles=[load(DATA/(n+".json")) for n in ("questions","styles")]
    if (sources(ROOT)!=spec["current"]["inputs"] or spec["panel"]!=config(cases,styles) or
            spec["boards"]!=shift_truth.arguments() or
            any(digest(DATA/(n+".json"))!=spec["paper"][n] for n in ("questions","styles")) or
            any(digest(ROOT/k)!=v for k,v in spec["fixtures"].items())):
        raise ValueError("Use the registered sources, fixtures and questions")
    transfer_run.runtime(name,runner,model,models=cross_run.MODELS)
    with output.open("x",encoding="utf-8",newline="\n") as stream:
        for n,number in enumerate(spec["panel"]["ids"],1):
            scene,_,q,_=cases[number-1]
            code,out,err,error=transfer_run.invoke(ROOT,transfer_run.FULL,scene,q,runner,model,boards=spec["boards"])
            write_first(stream,dict(id=n,question=number,exit=code,stdout=out,stderr=err,error=error))
            if n%10==0:
                print(name,n,"/ 70",flush=True)


def evaluate(records, cases, goals, world, ids, index_rows):
    """Do not silently credit a mistaken model merely because the independent guard intervened."""
    from pinwitness.query import HINTS
    if len(records)!=len(ids):
        raise ValueError("Incomplete model run")
    rows=[]
    for n,(record,number) in enumerate(zip(records,ids),1):
        if record.get("id")!=n or record.get("question")!=number:
            raise ValueError("Reordered question")
        case=cases[number-1]
        result=shift_scores.grade(record,case,goals[number-1],world[case[0]],external=True)
        trace=shift_scores.trace(record)
        reference=shift_scores.trace(index_rows[number-1])
        decision=result["first"]
        if trace:
            if (decision not in shift_scores.TOPICS or not reference or trace["index"]!=reference["index"] or
                    trace["reason"]!=reference["reason"] or trace.get("hint")!=HINTS[reference["index"]]):
                raise ValueError("Unexpected suggestion or unsupported model trace")
            if record["stdout"] and shift_scores.reply(record).get("raw")!=trace["raw"]:
                raise ValueError("Response and raw model decision differ")
        elif record["stdout"]:
            raise ValueError("Missing model trace")
        empty=not record["stdout"].strip()
        if empty!=(record.get("error") in ("no output","timeout")):
            raise ValueError("Missing error accounting")
        blocked=bool(trace and trace["index"]=="other" and decision!="other")
        if blocked and not empty and shift_scores.reply(record).get("topic")!="other":
            raise ValueError("Guard did not suppress the mismatched request")
        rows.append(dict(id=number,blocked=blocked,empty=empty,**result))
    return rows


def totals(rows):
    return {k:sum(r[k] for r in rows) for k in ("routed","complete","empty","blocked","exposed")}


def verify(folder=PANEL):
    if not RECORDS or digest(folder/"records.json")!=RECORDS:
        raise ValueError("First-answer panel has changed")
    index=load(folder/"records.json")
    files={k+".jsonl" for k in cross_run.MODELS}
    if (set(index["answers"])!=files or index["manifest"]!=digest(DATA/"manifest.json") or
            any(digest(folder/f)!=h for f,h in index["answers"].items())):
        raise ValueError("A model response file changed")
    cases,styles,goals,world,_=shift_study.paper()
    spec=load(DATA/"manifest.json")["panel"]
    if config(cases,styles)!=spec:
        raise ValueError("Changed models or subset")
    if (not shift_study.RECORDS or digest(DATA/"records.json")!=shift_study.RECORDS or
            load(DATA/"records.json")["current.jsonl"]!=digest(DATA/"current.jsonl")):
        raise ValueError("Changed reference transcripts")
    index_rows=shift_study.transcript(DATA/"current.jsonl",len(cases))
    return {name:evaluate(shift_study.transcript(folder/(name+".jsonl"),70),cases,goals,world,
                          spec["ids"],index_rows) for name in cross_run.MODELS}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model",choices=list(cross_run.MODELS))
    parser.add_argument("--runner",type=Path)
    parser.add_argument("--gguf",type=Path)
    parser.add_argument("--out",type=Path)
    parser.add_argument("--rows",action="store_true")
    a=parser.parse_args()
    if a.model:
        if not (a.runner and a.gguf and a.out):
            parser.error("Provide --runner, --gguf and a fresh --out file")
        capture(a.model,a.runner.resolve(),a.gguf.resolve(),a.out)
    else:
        if a.runner or a.gguf or a.out:
            parser.error("Replay needs --model")
        panel=verify()
        print(json.dumps(panel if a.rows else {k:totals(v)for k,v in panel.items()},ensure_ascii=False,sort_keys=True))
