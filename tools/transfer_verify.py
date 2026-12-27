"""Recompute board evidence, selection, grounding and extra checks. No GGUF required."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))

from pinwitness import analysis, lookup, native, query
from tools import field_verify as field, transfer_run as trial, paired_verify as score, bus_fixture
from tools.transfer_run import BASE, PRIOR, PLAIN, FULL, DATA, BOARDS, VERSIONS, run

BUS_PLAN = "fbdf225189116d85a0ba0f1cf4cf1eda70b4ec8ffb60c2e2dde19112a3d5e793"


def bus_context():
    """Expected complete result, computed separately from the direct topic views."""
    coverage = dict(total=28, unassigned=1, accessible=21, hidden=["X2.5","X1.7","X1.6","X2.6","X3.6","X4.6"],
                    singles=["WAKE"],selected=["AUX","BUS_H","BUS_L","ENABLE","GND","WAKE"],
                    joins=16,naive=40,isolate=4,possible=15,totalNets=6,extra=2)
    scope = dict(excluded=[],unreachable=["WAKE"],regular=4,additional=[],planned=4,
                 reachable=10,possible=15,missing=11,preview=[
                     ["AUX","BUS_H"],["AUX","BUS_L"],["AUX","ENABLE"],["AUX","GND"],["AUX","WAKE"],
                     ["BUS_H","WAKE"],["BUS_L","GND"],["BUS_L","WAKE"],["ENABLE","GND"],
                     ["ENABLE","WAKE"],["GND","WAKE"]])
    probes = {
        "X4.2":dict(current="P007",previous="W001",anchors=["X3.3","X3.2"],nets=["BUS_L","BUS_H"]),
        "X4.3":dict(current="P004",previous="W002",anchors=["X3.2","X3.3"],nets=["BUS_H","BUS_L"])}
    log = dict(status="failed",failed=["P004","W002"],pending=[],tested=22,mismatches=[
        dict(id="P004",a="X3.2",b="X4.3",expected="closed",recorded="open"),
        dict(id="W002",a="X3.3",b="X4.3",expected="open",recorded="closed")])
    def valid(goal,exit_code,reply):
        if goal=="other":
            return field.model_check.valid(goal,exit_code,reply)
        if (exit_code or reply["topic"]!=goal or reply["raw"].strip()!=goal
                or reply["plan"]!=BUS_PLAN or reply["status"]!="blocked"):
            return False
        evidence=reply["evidence"]
        if goal=="changes":
            return [(x["key"],x["kind"],x["old"]["net"],x["new"]["net"],x["old"]["evidence"]["mapping"],
                     x["new"]["evidence"]["mapping"]) for x in evidence]==[
                        ("X4.2","swap","BUS_H","BUS_L",45,45),("X4.3","swap","BUS_L","BUS_H",46,46)]
        return evidence==dict(coverage=coverage,probes=probes,log=log)[goal]
    progress = dict(total=22,tested=22,matched=20,skipped=[],blank=[])
    options = dict(face="bottom",skip=["X2.5","X1.7"],isolation=4)
    return field.context("bus",argv=BOARDS["bus"],expected=(valid,progress),options=options,scope=scope)


def fixtures():
    board = {s:field.context(s) for s in field.field.BOARDS}
    board["bus"] = bus_context()
    expanded = {}
    for scene,(views,report,pins,cards,_,_) in board.items():
        args = BOARDS[scene]
        omitted = {args[i+1] for i,x in enumerate(args) if x=="--skip"}
        report["excluded"] = sorted(omitted)
        base = analysis.freeze(native.load(ROOT/args[2]))
        rows = lookup.points(report,base,pins)
        actual = native.load(ROOT/args[0])
        face = "bottom" if scene=="bus" else "top"
        for row in rows:
            key=row["key"]
            side=actual.pads[key].face
            independent=dict(pins[key],onFace=side,excluded=key in omitted,wrongFace=side not in ("both",face))
            if row!=independent:
                raise ValueError("Incorrect side or pad exclusion: "+key)
        expanded[scene]={x["key"]:x for x in rows}
    return board,expanded


def common(cards):
    if not cards or len(cards)<2:
        return None
    count=Counter(p["key"] for c in cards for p in c["pins"])
    same=[k for k,v in count.items() if v==len(cards)]
    if len(same)!=1:
        return dict(fixed=None,sequence=[])
    key=same[0]
    return dict(fixed=key,sequence=[dict(id=c["id"],expected=c["expected"],other=p["key"])
        for c in cards for p in c["pins"] if p["key"]!=key])


def contexts(cases,world,edition,references):
    board, expanded = world
    cases_out=[]
    for i,(scene,_,_,_) in enumerate(cases):
        views,report,pins,cards,validate,progress=board[scene]
        options=dict(validate=validate,guide_fn=query.details)
        if edition!=BASE:
            ref=references[i]
            if ref["plan"]!=report["plan"]["id"]:
                raise ValueError("Wrong reference plan")
            def select(key,bank):
                names=ref[key]
                if names is None:
                    return None
                if not isinstance(names,list) or len(names)!=len(set(names)):
                    raise ValueError("Repeated index")
                return [bank[x] for x in names]
            if edition!=PRIOR:
                pins=expanded[scene]
            detail=select("steps",cards)
            options.update(details=detail,pins=select("changePins",pins),cover_pins=select("coverPins",pins),
                           progress=progress,scope=lookup.coverage(report))
            if edition!=PRIOR:
                options["joint"]=common(detail)
                options["access_groups"]=dict(
                    excluded=sorted(k for k,p in pins.items() if p["access"]=="hidden" and p["excluded"]),
                    wrongFace=sorted(k for k,p in pins.items() if p["access"]=="hidden" and p["wrongFace"]),
                    unassigned=sorted(k for k,p in pins.items() if p["access"]=="unassigned"))
        cases_out.append((views,options))
    return cases_out


def check_targets(cases,goals,world):
    board, expanded=world
    for i,((scene,_,_,goal),expected) in enumerate(zip(cases,goals),1):
        targets=expected["items"]
        rows=board[scene][3] if goal in ("probes","log") else expanded[scene]
        if not set(targets)<=set(rows):
            raise ValueError(f"Q{i}: reference not found in the supplied plan")
        if expected["need"]=="joint" and not common([rows[t] for t in targets])["fixed"]:
            raise ValueError(f"Q{i}: no single physical contact in common")


def matches(response,goal,expected,diagnostic):
    """Grade the evidence actually emitted. The independent target set cannot select a view."""
    ids,need=expected["items"],expected["need"]
    if ids:
        rows,key = ("detail","id") if goal in ("probes","log") else ("pins","key")
        items = response.get(rows,[])
        if len(items)!=len(ids) or {x[key] for x in items} != set(ids):
            return False
    if need=="joint":
        return bool(response.get("joint",{}).get("fixed"))
    if need=="access":
        return all({"excluded","wrongFace","onFace"}<=set(pin) for pin in items)
    if need in ("powered","assembled"):
        keyword = "带电" if need=="powered" else "装配"
        return keyword in diagnostic and "裸板" in diagnostic
    return True


def paths():
    return ([f"{e}/{n}.json" for e in VERSIONS for n in run.MODELS] +
            [f"{e}/{n}.json" for e in (PRIOR,FULL) for n in ("index","references")])


def validate_refs(edition,refs,cases):
    if len(refs)!=len(cases):
        raise ValueError("Missing retrieval inputs")
    for r,(_,_,q,_) in zip(refs,cases):
        hint=r["index"]
        if hint not in query.HINTS or not r["prompt"].endswith("\n"+q+" | "+query.HINTS[hint]+" ->"):
            raise ValueError("Different request or recommendation")
        if edition==FULL:
            if not r["plain"].endswith("\n"+q+" ->") or " | " in r["plain"].splitlines()[-1][len(q):]:
                raise ValueError("Unexpected hint on the plain request")
            if any(" | " in line for line in r["plain"].splitlines()[:-1]):
                raise ValueError("Unexpected hint in the example list")


def trace(edition,name,record,reference,output):
    """Verify the earlier decision, even when resolving a nonexistent point later failed."""
    diagnostic = record["stderr"]
    if edition not in (FULL,PLAIN) or record["error"]=="timeout":
        return None, diagnostic
    line, _, rest = diagnostic.partition("\n")
    if not line.startswith("{"):
        if record["error"] and record["exit"]:
            return None, diagnostic
        raise ValueError("Missing selection trace")
    note=json.loads(line)
    raw=note.get("raw")
    index=reference["index"]
    expected=dict(schema="pinwitness/choice-1",index=index,reason=reference["reason"],
                  raw=raw,hint=query.HINTS[index] if edition==FULL and name!="index" else None)
    if (note!=expected or (name=="index" and raw is not None) or
            name!="index" and (not isinstance(raw,str) or raw.strip() not in query.HINTS)):
        raise ValueError("Wrong selector, hint or literal model decision")
    if not record["error"] and json.loads(output).get("raw")!=raw:
        raise ValueError("Raw model decision changed during lookup")
    return note,rest


def resolved(selected, options):
    """Use the applicable locator, including the separate log scope since 1.8."""
    if selected=="probes" and "drawing" in options:
        return True
    if selected=="log" and "log_details" in options:
        return options["log_details"] is not None
    source={"log":"details","probes":"details","coverage":"cover_pins","changes":"pins"}[selected]
    return options[source] is not None


def grade(name,edition,doc,manifest,cases,goals,refs,contexts,*,models=None):
    version="before" if edition==BASE else "after"
    local = None if edition==BASE else [r["index"] for r in refs]
    snapshot={version:manifest[edition],"questions":manifest["questions"]}
    if doc["edition"]!=edition:
        raise ValueError("Wrong prompt format or program")
    rows=score.verify_document(name,version,doc,snapshot,[r[1:] for r in cases],None,local,contexts,
                               models=models)
    exact=[]
    for i,(result,record,(_,opts)) in enumerate(zip(rows,doc["runs"],contexts)):
        elapsed=record["elapsed_ms"]
        text=doc["responses"][record["sha256"]]
        if "interruption" in record:
            if (record["interruption"]!="KeyboardInterrupt" or text or record["stderr"] or
                    record["exit"] is not None or record["error"]!="no output" or result.passed or
                    type(elapsed) not in (int,float) or not math.isfinite(elapsed) or elapsed<0):
                raise ValueError("Invalid interruption")
            exact.append(False)
            continue
        _,err=trace(edition,name,record,refs[i] if refs else None,text)
        if (type(elapsed) not in (float,int) or not math.isfinite(elapsed) or elapsed<0 or
                not isinstance(err,str) or type(record["exit"]) is not int or
                (not record["exit"] and err)):
            raise ValueError("Invalid timing, exit or diagnostics")
        if edition!=BASE and result.selected and result.selected!="other":
            if not resolved(result.selected,opts):
                raise ValueError("Returned evidence for an unresolved reference")
        good=result.passed
        if good and edition!=BASE:
            reply=json.loads(text)
            good=matches(reply,cases[i][-1],goals[i],err)
        exact.append(good)
    return rows,exact


def check(folder=DATA):
    manifest,cases,goals=trial.inputs()
    if folder.resolve()==DATA.resolve():
        if run.digest(DATA/"records.json") != "8acb19ae6ab261e4e7cfe40ee993e5d3c52deabdbbd243d286e5311ee3424c39":
            raise ValueError("Changed first-run index")
        records=json.loads((DATA/"records.json").read_bytes())
        if (set(records)!=set(paths()+["manifest.json"]) or
                any(run.digest(DATA/key)!=val for key,val in records.items())):
            raise ValueError("Changed first-run records")
    bus_fixture.verify()
    field.serial_fixture.verify()
    world=fixtures()
    check_targets(cases,goals,world)
    requests=[(scene,q)for scene,_,q,_ in cases]
    results,strict,env={},{},set()
    for e in VERSIONS:
        refs=None
        if e in (PRIOR,FULL):
            refs=json.loads((folder/e/"references.json").read_bytes())
            validate_refs(e,refs,cases)
            if trial.sources(ROOT,e)==manifest[e]["inputs"] and trial.reference(ROOT,e,requests)!=refs:
                raise ValueError("Changed prompt, parser or selector")
        elif e==PLAIN:
            refs=json.loads((folder/FULL/"references.json").read_bytes())
        claims=contexts(cases,world,e,refs)
        results[e],strict[e]={},{}
        for name in (*run.MODELS,*(("index",) if e in (PRIOR,FULL) else ())):
            doc=json.loads((folder/e/(name+".json")).read_bytes())
            env.add(tuple(doc[k] for k in ("machine","system","python")))
            rows,flags=grade(name,e,doc,manifest,cases,goals,refs,claims)
            results[e][name]=rows
            if e!=BASE:
                strict[e][name]=flags
    if len(env)!=1:
        raise ValueError("Mixed environments")
    return cases,goals,results,strict


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder",default=DATA,type=Path)
    parser.add_argument("--misses",action="store_true")
    args=parser.parse_args()
    cases,goals,results,strict=check(args.folder)
    print("version model comparable strict errors blocked")
    for e in VERSIONS:
        for k,rows in results[e].items():
            flags=strict[e].get(k)
            print(e,k,sum(r.passed for r in rows),sum(flags) if flags else "-",
                  sum(bool(r.error) for r in rows),sum(r.blocked for r in rows))
            if args.misses and flags:
                print("strict misses", [i for i,ok in enumerate(flags,1) if not ok])
        print("external",sum(r.passed for k in run.MODELS for r in results[e][k]),
              sum(sum(strict[e][k]) for k in run.MODELS) if e!=BASE else "-", "/",len(cases)*len(run.MODELS))
    print("Inspected",len(cases),"questions,",sum(bool(g["items"]) for g in goals),"named targets.")


if __name__=="__main__":
    main()
