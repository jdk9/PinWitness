"""Audit the signed-off program inputs, all first responses and the counterfactual pairs."""
from pathlib import Path
import argparse
import hashlib
import inspect
import itertools
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))

from tools import shift_capture as capture, shift_truth as truth, shift_scores as scores
from tools.shift_capture import DATA, digest, load

RECORDS = "23769557ca2ac8f24154bdac40589c258f4ac1ed52fb75a75405865791283377"
PAPER = ("questions","styles","targets","facts")
FILES = ("previous.jsonl","current.jsonl","offline.jsonl")


def pairs(cases,styles,goals):
    """Each pair asks for different evidence about the same row or pad on one board."""
    cells = {(q[0],q[1],q[3]):i for i,(q,s) in enumerate(zip(cases,styles)) if s=="paired"}
    out = []
    for scene,lang in itertools.product(sorted(truth.BOARDS),scores.LANGS):
        for left,right in (("changes","coverage"),("probes","log")):
            a,b = cells[scene,lang,left],cells[scene,lang,right]
            if len(goals[a]["items"])!=1 or goals[a]["items"]!=goals[b]["items"]:
                raise ValueError("Paired requests do not share the same object")
            out.append(dict(scene=scene,lang=lang,key=goals[a]["items"][0],left=a+1,right=b+1))
    return out


def preset():
    from tests.test_lab_view import DOM
    from tools import ask_lab, cross_verify, greenhouse_scores, transfer_run, greenhouse_capture
    def fingerprint(s):
        return hashlib.sha256(s.encode()).hexdigest()
    sources = {m.__name__:digest(Path(m.__file__)) for m in (scores,truth,capture,greenhouse_scores,greenhouse_capture)}
    for f in (ask_lab.scene,cross_verify.found,transfer_run.invoke,verify,paired_results,summary,pairs,transcript):
        sources[f.__name__] = fingerprint(inspect.getsource(f))
    sources["DOM"] = fingerprint(DOM)
    return sources


def paper():
    spec = load(DATA/"manifest.json")
    if (spec["preset"]!=preset() or spec["boards"]!=truth.arguments() or
            spec["current"]["commit"]==spec["previous"]["commit"] or
            spec["current"]["inputs"]==spec["previous"]["inputs"] or
            set(spec["paper"])!=set(PAPER) or not spec["fixtures"] or
            any(digest(ROOT/n)!=h for n,h in spec["fixtures"].items()) or
            any(digest(DATA/(n+".json"))!=h for n,h in spec["paper"].items())):
        raise ValueError("Program, exam design, script, fixture or input changed")
    from pinwitness import __version__
    if __version__==spec["current"]["version"] and capture.sources(ROOT)!=spec["current"]["inputs"]:
        raise ValueError("The registered standalone program differs from this build")
    questions,styles,goals,stored = [load(DATA/(name+".json")) for name in PAPER]
    expected = truth.assemble()
    if expected!=stored:
        raise ValueError("Changed board facts")
    scores.validate(questions,styles,goals,expected)
    dual = pairs(questions,styles,goals)
    if len(dual)!=28:
        raise ValueError("Incomplete pair set")
    return questions,styles,goals,expected,dual


def transcript(path,n):
    docs = [json.loads(line) for line in path.read_bytes().splitlines()]
    if len(docs)!=n or any(d.get("id")!=i for i,d in enumerate(docs,1)):
        raise ValueError("Missing or reordered responses")
    return docs


def verify(folder=DATA):
    if not RECORDS or digest(folder/"records.json")!=RECORDS:
        raise ValueError("Incorrect first-answer index")
    index = load(folder/"records.json")
    if (set(index)!={*FILES,"manifest.json"} or index["manifest.json"]!=digest(DATA/"manifest.json") or
            any(digest(folder/f)!=index[f] for f in FILES)):
        raise ValueError("Altered transcript or registration")
    questions,styles,goals,world,dual = paper()
    docs = [transcript(folder/f,len(questions)) for f in FILES]
    cfg = capture.config()
    rows = []
    for i,(q,style,g,prev,cur,ui) in enumerate(zip(questions,styles,goals,*docs),1):
        board,lang,question,topic = q
        rows.append(dict(id=i,scene=board,lang=lang,style=style,topic=topic,question=question,goal=g,
                         previous=scores.grade(prev,q,g,world[board]), current=scores.grade(cur,q,g,world[board]),
                         parity=scores.parity(cur,ui,board,cfg)))
    return rows,paired_results(rows,dual)


def paired_results(rows,dual):
    return [dict(pair,**{key:all(rows[pair[side]-1][key]["complete"] for side in ("left","right"))
                        for key in ("previous","current")}) for pair in dual]


def summary(rows):
    result = dict(n=len(rows),targets=sum(bool(r["goal"]["items"]) for r in rows),
                  facts=sum(bool(r["goal"]["fact"]) for r in rows), parity=sum(r["parity"] for r in rows))
    for edition in ("previous","current"):
        result[edition] = {k:sum(r[edition][k] for r in rows) for k in ("routed","executed","complete")}
        result[edition].update(facts=sum(r[edition]["fact"] is True for r in rows),
                               wrongEvidence=sum(r[edition]["exposed"] for r in rows))
    for kind,mask in (("gained",(False,True)),("lost",(True,False)),("both",(True,True)),("neither",(False,False))):
        result[kind] = [r["id"] for r in rows if (r["previous"]["complete"], r["current"]["complete"])==mask]
    if sum(len(result[k]) for k in ("gained","lost","both","neither"))!=len(rows):
        raise ValueError("Not all answers were scored")
    return result


def report(rows,dual):
    result = {"all":summary(rows),"pairs":{"n":len(dual)}}
    for k in ("previous","current"):
        result["pairs"][k]=sum(r[k] for r in dual)
    for field in ("lang","scene","style","topic"):
        result[field] = {v:summary([r for r in rows if r[field]==v]) for v in sorted({r[field]for r in rows})}
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows",action="store_true",help="Include first-answer diagnostics")
    args=parser.parse_args()
    rows,dual = verify()
    data = report(rows,dual)
    if args.rows:
        data.update(rows=rows, contrasts=dual)
    print(json.dumps(data,ensure_ascii=False,sort_keys=True))
