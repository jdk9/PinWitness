"""Offline replay on previously unseen requests. Rebuild every answer and explicitly named item."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))

from tools import field_run as field, paired_verify as verify, paired_run as run, model_check, serial_fixture
from pinwitness import analysis, native, lookup, query, intent
from pinwitness.__main__ import audit_readings

DATA=field.DATA
SERIAL_PLAN="08361bf1ac07ec13b6d0f0727bc41c9fa59feb6fc8243a6ea0fd3bbeaf2ceb5b"
BASE, FIRST, LAST=field.VERSIONS
PROTOCOL="fc046683510a521129ffcf821f9ae4ffeb12aabea6e9a55df6107fab221659f5"
REFERENCES="24da67ea218341a85a21bbebd6b9f2e34f34c2eb0b2748c71193778ca030865a"
HISTORY="1d26b25961ed29a2c2af6487aad5c490c4664ef3d87eb637aa8f5817d9f21405"


def facts(scene):
    """Expected numbers are independent of the program's chosen topic."""
    if scene=="conflict":
        plan=model_check.PLAN
        changes=[("J5.3","SDA","SCL",249), ("J5.4","SCL","SDA",250)]
        coverage=dict(total=20,unassigned=0,accessible=20,hidden=[],singles=[],totalNets=4,
                      selected=["3V3","GND","SCL","SDA"],joins=16,naive=40,isolate=6,possible=6,extra=2)
        log=dict(status="failed",tested=4,failed=["W001"],
                 pending=[f"P{i:03d}" for i in range(1,23) if i not in (12,16)],
                 mismatches=[dict(id="W001",a="J4.3",b="J5.3",expected="open",recorded="closed")],
                 conflicts=dict(open=["W002"],path=["P012","W001","P016"]))
        probes={"J5.3":dict(anchors=["J4.4","J4.3"],nets=["SCL","SDA"],current="P012",previous="W001"),
                "J5.4":dict(anchors=["J4.3","J4.4"],nets=["SDA","SCL"],current="P016",previous="W002")}
        progress=dict(total=24,tested=4,matched=3,skipped=[],blank=log["pending"])
    elif scene=="serial":
        plan=SERIAL_PLAN
        changes=[("CN4.2","UART_RX","UART_TX",37),("CN4.5","UART_TX","UART_RX",40)]
        coverage=dict(total=20,unassigned=0,accessible=18,hidden=["CN2.4","CN1.1"],singles=[],totalNets=5,
                      selected=["3V3","GND","RESET","UART_RX","UART_TX"],joins=13,naive=24,isolate=3,
                      possible=10,extra=2)
        log=dict(status="incomplete",tested=13,failed=[],pending=["P004","P005","P010","P012","P015"],
                 mismatches=[])
        probes={"CN4.2":dict(anchors=["CN3.5","CN3.2"],nets=["UART_TX","UART_RX"],current="P013",previous="W001"),
                "CN4.5":dict(anchors=["CN3.2","CN3.5"],nets=["UART_RX","UART_TX"],current="P010",previous="W002")}
        progress=dict(total=18,tested=13,matched=13,skipped=["P004","P010"],blank=["P005","P012","P015"])
    else:
        raise ValueError("Unknown fixture")
    def valid(goal,code,doc):
        if goal=="other":
            return model_check.valid(goal,code,doc)
        if (code or doc["topic"]!=goal or doc["raw"].strip()!=goal or
                doc["plan"]!=plan or doc["status"]!="blocked"):
            return False
        e=doc["evidence"]
        if goal=="changes":
            return [(x["kind"],x["key"],x["old"]["net"],x["new"]["net"],
                     x["old"]["evidence"]["mapping"],x["new"]["evidence"]["mapping"]) for x in e]==[
                ("swap",k,a,b,n,n) for k,a,b,n in changes]
        return e=={"probes":probes,"log":log,"coverage":coverage}[goal]
    return valid,progress


def expected_scope(scene):
    """Manual count of unordered net pairs. W001 and W002 can cover the same pair."""
    if scene == "conflict":
        return dict(excluded=[], unreachable=[], regular=6, additional=[], planned=6,
                    reachable=6, possible=6, missing=0, preview=[])
    if scene == "serial":
        return dict(excluded=[], unreachable=[], regular=3, additional=[["UART_RX","UART_TX"]],
                    planned=4, reachable=10, possible=10, missing=6, preview=[
                        ["3V3","GND"], ["3V3","UART_RX"], ["GND","RESET"],
                        ["GND","UART_RX"], ["GND","UART_TX"], ["RESET","UART_RX"]])
    raise ValueError("Unknown board")


def context(scene, *, argv=None, expected=None, options=None, scope=None, moved=()):
    argv=argv or field.BOARDS[scene]
    valid,progress=expected or facts(scene)
    current, base=(native.load(ROOT/argv[i]) for i in (0,2))
    lock=analysis.freeze(base)
    if options is None:
        options={} if scene=="conflict" else dict(skip=["CN1.1","CN2.4"],isolation=3)
    report=analysis.report(current,lock,diagnose=True,**options)
    if lookup.coverage(report) != (scope or expected_scope(scene)):
        raise ValueError("Different coverage of distinct isolation pairs")
    values=json.loads((ROOT/argv[-1]).read_bytes())
    readings=audit_readings(report["plan"],values,True)
    record=values["results"]
    if progress!=lookup.progress(readings,record):
        raise ValueError("Misclassified skipped, blank or matching outcomes")
    views={"other":(2,dict(topic="other",evidence=None))}
    for topic in query.TOPICS:
        cmd=[sys.executable,"-B","-X","utf8","-m","pinwitness","ask",*argv,"--topic",topic,"--json"]
        proc=subprocess.run(cmd,cwd=ROOT,check=True,capture_output=True,timeout=30)
        reply=json.loads(proc.stdout)
        if not valid(topic,0,dict(reply,raw=topic)) or reply["board"]!=current.digest:
            raise ValueError(f"{scene}: changed {topic} data")
        views[topic]=(0,reply)

    # Compare every contact with both independent native pin maps, even if the
    # operator asked about a hidden contact or one absent from all measurements.
    pins=lookup.points(report,lock,current.pads,reasons=False)
    index={p["key"]:p for p in pins}
    steps=report["plan"]["steps"]
    def source(board,key):
        p=board.pads[key]
        return dict(net=p.net,source=board.source,line=p.evidence["mapping"])
    hidden=set(views["coverage"][1]["evidence"]["hidden"])
    swaps={x["key"] for x in views["changes"][1]["evidence"] if x["kind"]=="swap"}
    for key in current.pads:
        state = "unassigned" if not current.pads[key].net else "hidden" if key in hidden else "accessible"
        expected=dict(key=key,prior=source(base,key),current=source(current,key),compared=True,
                      changes=(["swap"] if key in swaps else [])+(["moved"] if key in moved else []),access=state,
                      steps=[s["id"] for s in steps if key in (s["a"],s["b"])])
        if index[key]!=expected:
            raise ValueError(f"{scene}: pin facts changed for {key}")
    cards=lookup.cards(report,[s["id"] for s in steps],readings,record)
    group={"P012","P016","W001","W002"} if scene=="conflict" else set()
    if len(cards)!=len(steps) or len(cards)!=progress["total"]:
        raise ValueError("Missing step details")
    for step,card in zip(steps,cards):
        ident=step["id"]
        pins=[dict(source(current,step[k]),key=step[k]) for k in ("a","b")]
        expected="closed" if pins[0]["net"]==pins[1]["net"] else "open"
        actual=record.get(ident)
        outcome=("pending" if actual is None else "skip" if actual=="skip" else
                 "match" if actual==expected else "mismatch")
        if card!=dict(id=ident,pins=pins,expected=expected,recorded=actual,
                      result=outcome,conflict=ident in group):
            raise ValueError(f"{scene}: invalid step card {ident}")
    return views,report,index,{c["id"]:c for c in cards},valid,progress


def contexts(cases, fixtures, stage, frozen=None):
    refs=[]
    for scene,_,q,_ in cases:
        views,report,index,cards,valid,progress=fixtures[scene]
        options=dict(validate=valid,guide_fn=query.details)
        if frozen is not None:
            # Replay the original request parser. Resolve every reported identifier
            # against fresh native input and audited log facts, never saved answer text.
            original = frozen[len(refs)]
            steps = original["steps"]
            options["details"] = [cards[key] for key in steps] if steps is not None else None
            if stage == LAST:
                pads = original["pads"]
                options["pins"] = [index[key] for key in pads] if pads is not None else None
        elif stage!=BASE:
            try:
                ids=lookup.requested(q,report,aliases=stage==LAST)
                options["details"]=[cards[x] for x in ids]
            except (KeyError,native.BoardError):
                options["details"]=None
        if stage==LAST and frozen is None:
            try:
                options["pins"]=[index[k] for k in lookup.mentioned(q,report["pads"])]
            except (KeyError,native.BoardError):
                options["pins"]=None
        if stage==LAST:
            options["progress"]=progress
            options["scope"]=expected_scope(scene)
        refs.append((views,options))
    return refs

def tally(cases, result_a, result_b):
    by_model = {key:list(zip(result_a[key],result_b[key])) for key in run.MODELS}
    groups=verify.aggregate([tuple(row[1:]) for row in cases],by_model)
    for scene in field.BOARDS:
        subset=[i for i,c in enumerate(cases) if c[0]==scene]
        groups[scene]=verify.aggregate([tuple(cases[i][1:]) for i in subset],
            {k:[rows[i] for i in subset] for k,rows in by_model.items()})["all"]
    return groups


def expected_items(question, prompt, options, entries):
    """Read the independently supplied reference targets, never the topic model's guess."""
    key=str(question)
    if key not in entries:
        return None
    kind=prompt[3]
    if kind=="other":
        raise ValueError("Refusals cannot specify expected pins or steps")
    detail=kind in ("probes","log")
    rows=options["details" if detail else "pins"]
    if not rows:
        return False
    found={row["id" if detail else "key"] for row in rows}
    return found==set(entries[key])


def paths():
    files=[]
    for edition in field.VERSIONS:
        files += [f"{edition}/{name}.json" for name in run.MODELS]
        if edition!=BASE:
            files.extend([f"{edition}/index.json",f"{edition}/suggestions.json"])
    return files


def strict(rows, checks):
    """Every question has equal weight. Require exact matches on all marked items."""
    return [row.passed and checks.get(i, True) for i, row in enumerate(rows, 1)]


def timings(doc, stage, name):
    """A stopped subprocess has neither a measured duration nor an observed exit code."""
    times = []
    for r in doc["runs"]:
        elapsed = r["elapsed_ms"]
        if "interruption" in r:
            if ((stage,name,r["id"]) != (BASE,"smol",40) or elapsed is not None
                    or r["interruption"]!="KeyboardInterrupt" or r["exit"] is not None
                    or r["error"]!="no output" or doc["responses"][r["sha256"]]!=""):
                raise ValueError("Unexpected interruption record")
            continue
        if (type(elapsed) not in (float,int) or not math.isfinite(elapsed) or elapsed < 0
                or type(r["exit"]) is not int):
            raise ValueError("Invalid timing or exit")
        times.append(elapsed)
    return times


def check(folder=DATA):
    manifest, cases=field.inputs()
    targets=json.loads((DATA/"targets.json").read_bytes())
    if run.digest(DATA/"manifest.json")!=PROTOCOL or run.digest(DATA/"replay.json")!=REFERENCES:
        raise ValueError("Historical study or parser references changed")
    frozen = json.loads((DATA/"replay.json").read_bytes())
    same = field.sources(ROOT,LAST)==manifest[LAST]["inputs"]
    if folder.resolve()==DATA.resolve():
        if run.digest(DATA/"records.json")!=HISTORY:
            raise ValueError("Changed list of original answers")
        digests=json.loads((DATA/"records.json").read_bytes())
        if (set(digests)!=set(paths()+["manifest.json"]) or
                any(run.digest(DATA/name)!=h for name,h in digests.items())):
            raise ValueError("First-run data changed")
    serial_fixture.verify()
    fixtures={key:context(key) for key in field.BOARDS}
    for number,items in targets.items():
        scenario,_,_,kind=cases[int(number)-1]
        bank=fixtures[scenario][3 if kind in ("log","probes") else 2]
        if not set(items)<=set(bank):
            raise ValueError("Unknown reference item at "+number)
    results, extras, env, times = {}, {}, set(), {}
    for stage in field.VERSIONS:
        version="before" if stage==BASE else "after"
        snapshot={version:manifest[stage],"questions":manifest["questions"]}
        refs=contexts(cases,fixtures,stage,frozen.get(stage))
        suggestions=None
        names=list(run.MODELS)
        if stage!=BASE:
            names.append("index")
            suggestions=json.loads((folder/stage/"suggestions.json").read_bytes())
            if len(suggestions)!=len(cases) or set(suggestions)-set(run.LABELS):
                raise ValueError("Incomplete suggestions")
            if stage==LAST and same and suggestions!=[intent.classify(row[2]).topic for row in cases]:
                raise ValueError("Suggestions differ from the current classifier")
        results[stage]={}
        for name in names:
            doc=json.loads((folder/stage/(name+".json")).read_bytes())
            env.add(tuple(doc[k] for k in ("machine","system","python")))
            rows=verify.verify_document(name,version,doc,snapshot,[x[1:] for x in cases],None,suggestions,refs)
            times[(stage,name)]=timings(doc,stage,name)
            for i, (row,(_, opts)) in enumerate(zip(rows,refs),1):
                if ((row.selected in ("log","probes") and opts.get("details",()) is None) or
                        (row.selected in ("coverage","changes") and opts.get("pins",()) is None)):
                    raise ValueError(f"{stage}/{name}: output for unknown point at {i}")
                if stage==LAST:
                    matches=expected_items(i,cases[i-1],opts,targets)
                    if matches is not None:
                        extras.setdefault(name,{})[i]=row.passed and matches
            results[stage][name]=rows
    if len(env)!=1:
        raise ValueError("Mixed test environments")
    return cases, results, extras, times


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--folder",type=Path,default=DATA)
    ap.add_argument("--misses",action="store_true")
    args=ap.parse_args()
    cases,results,extras,times=check(args.folder)
    for version in (FIRST,LAST):
        print(version,"built-in",sum(i.passed for i in results[version]["index"]),"/",len(cases))
    for old in (BASE,FIRST):
        print(old,"to",LAST)
        print("Group          n  old  new fixed lost both neither errors(old/new) guard")
        for key,row in tally(cases,results[old],results[LAST]).items():
            print(f"{key:10} {row['n']:5} {row['before']:4} {row['after']:4} {row['fixed']:4}"
                  f" {row['lost']:4} {row['both']:5} {row['neither']:5}     "
                  f"{row['before_error']:3}/{row['after_error']}       {row['blocked']:3}")
    print("Question-specific evidence from the current version")
    for key,rows in extras.items():
        full = strict(results[LAST][key], rows)
        print(key, sum(rows.values()), "/", len(rows), "failed", [i for i,v in rows.items() if not v],
              "strict",sum(full),"/",len(full))
    if args.misses:
        for i,case in enumerate(cases):
            misses={k:rows[i].error or rows[i].raw for k,rows in results[LAST].items() if not rows[i].passed}
            if misses:
                print(i+1,*case,misses)
    print("Checked all returned evidence views and the marked items offline.")


if __name__=="__main__":
    main()
