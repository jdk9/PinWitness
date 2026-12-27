"""Audit the two sets of first answers on Mist and their offline application trace."""
from pathlib import Path
import argparse
import json
import sys
import hashlib
import inspect

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))
from tools import greenhouse_capture as capture, greenhouse_truth, greenhouse_scores as scores
from tools import greenhouse_check as board

DATA = capture.DATA
RECORDS = "1ac9d37fd67d7d20bb94334de2e99a1b750e7145ceb5256c6b5f567594a89286"
FILES = ("previous.jsonl","current.jsonl","offline.jsonl")
PAPER = ("questions","targets","facts")
PINNED_TOOLS = ("greenhouse_truth","greenhouse_capture","greenhouse_scores","greenhouse_scene",
                "greenhouse_fixture","greenhouse_check")


def judge():
    # The historical verifier can receive its own answer digest; only this fact check is shared.
    from tools import ask_lab
    from tests.test_lab_view import DOM
    from tools import cross_verify
    pins={n:capture.digest(ROOT/"tools"/(n+".py")) for n in PINNED_TOOLS}
    for fn in (cross_verify.found, ask_lab.scene, verify, responses, summary):
        pins[fn.__name__]=hashlib.sha256(inspect.getsource(fn).encode()).hexdigest()
    pins["dom"]=hashlib.sha256(DOM.encode()).hexdigest()
    return pins


def load(path):
    return json.loads(path.read_bytes())


def check_paper():
    meta=load(DATA/"manifest.json")
    # The sealed 1.10 first answers are historical. Check the original
    # program manifest on subsequent releases, even without a Git checkout.
    # greenhouse_capture still requires the exact frozen source for a re-run.
    from pinwitness import __version__
    if (capture.digest(DATA/"manifest.json")!="d826ea972b8036058459d22521936f1f9ecbe3cbc0c4a7ede888bfa28594c702" or
            set(meta["paper"])!=set(PAPER) or
            any(capture.digest(DATA/(n+".json"))!=h for n,h in meta["paper"].items()) or
            (__version__=="1.10.0" and capture.sources(ROOT)!=meta["current"]["inputs"]) or
            meta["previous"]["commit"]==meta["current"]["commit"] or
            meta["judge"]!=judge() or
            not meta["fixtures"] or any(capture.digest(ROOT/f)!=h for f,h in meta["fixtures"].items())):
        raise ValueError("Changed program, evaluation rules, fixture or paper")
    board.verify()
    world=greenhouse_truth.build()
    if world!=load(DATA/"facts.json"):
        raise ValueError("Expected values do not match independent contact tables")
    cases, goals = (load(DATA/(n+".json")) for n in PAPER[:2])
    scores.validate(cases, goals, world)
    return cases,goals,world


def responses(file, count):
    rows=[json.loads(s) for s in file.read_bytes().splitlines()]
    if [row.get("id") for row in rows]!=list(range(1,count+1)):
        raise ValueError("Expected one response per question in the original order")
    return rows


def summary(rows):
    result={"n":len(rows)}
    for side in ("previous","current"):
        result[side]={k:sum(bool(r[side][k])for r in rows)for k in
                      ("selected","executed","exact","reason","fact","complete")}
    result["facts"]=sum(r["current"]["fact"] is not None for r in rows)
    result["parity"]=sum(r["parity"] for r in rows)
    for key,a,b in (("won",False,True),("lost",True,False),("neither",False,False),("both",True,True)):
        result[key]=[r["id"] for r in rows if (r["previous"]["complete"],r["current"]["complete"])==(a,b)]
    if sum(len(result[k])for k in ("won","lost","neither","both"))!=len(rows):
        raise ValueError("Pairing mismatch")
    return result


def verify(folder=DATA):
    if not RECORDS or capture.digest(folder/"records.json")!=RECORDS:
        raise ValueError("Changed first-answer index")
    sums=load(folder/"records.json")
    if (set(sums)!={*FILES,"manifest.json"} or
            capture.digest(DATA/"manifest.json")!=sums["manifest.json"] or
            any(capture.digest(folder/n)!=sums[n] for n in FILES)):
        raise ValueError("Changed first-answer transcript")
    cases,goals,world=check_paper()
    docs=[responses(folder/n,len(cases))for n in FILES]
    cfg=capture.config()
    rows=[]
    for i,(q,g,prev,now,ui) in enumerate(zip(cases,goals,*docs),1):
        rows.append(dict(id=i, lane=q[0],lang=q[1],question=q[2],topic=q[3],goal=g,
                         previous=scores.grade(prev,q,g,world),current=scores.grade(now,q,g,world),
                         parity=scores.parity(now,ui,cfg)))
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rows",action="store_true",help="Print per-question diagnostics")
    args=p.parse_args()
    rows=verify()
    report=dict(all=summary(rows))
    for field in ("lang","lane","topic"):
        report[field]={x:summary([r for r in rows if r[field]==x]) for x in sorted({r[field]for r in rows})}
    if args.rows:
        report["rows"]=rows
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
