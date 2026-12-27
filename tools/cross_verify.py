"""Offline board, answer, annotation and first-attempt checks for the cross-model series."""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))
from pinwitness import native,analysis,lookup
from tools import cross_run as suite, transfer_verify as common, field_verify as field, ribbon_fixture
from tools.cross_run import trial,run,verify,DATA,BOARDS,MODELS,MODES,STAGES

RIBBON_PLAN="12d097f4fe092a1e576d15dd256275079256ddaab4a987748bc0cbd8786a2bee"


def ribbon():
    """Explicit fixture expectations, including two reasons for hiding the same pad."""
    coverage=dict(total=48,unassigned=1,accessible=41,hidden=["K33.3","K44.7","K11.6","K22.6","K33.6","K44.6"],
        singles=["SHIELD"],selected=["ARM","CLOCK","DATA","FAULT","GND","RETURN","SHIELD","SYNC_N",
        "SYNC_P","TRIG","VREF"],joins=31,naive=73,isolate=5,possible=55,totalNets=11,extra=2)
    distinct={("GND","SYNC_N"),("DATA","RETURN"),("GND","SYNC_P"),("ARM","TRIG"),
              ("RETURN","SYNC_N"),("SYNC_N","SYNC_P")}
    scope=dict(excluded=[],unreachable=["SHIELD"],regular=5,additional=[["SYNC_N","SYNC_P"]],
        planned=6,reachable=45,possible=55,missing=49,
        preview=[list(p) for p in combinations(coverage["selected"],2) if p not in distinct][:12])
    probes={
        "K44.10":dict(current="P022",previous="W001",anchors=["K33.11","K33.10"],nets=["SYNC_N","SYNC_P"]),
        "K44.11":dict(current="P025",previous="W002",anchors=["K33.10","K33.11"],nets=["SYNC_P","SYNC_N"])}
    log=dict(status="failed",failed=["P022","P025","W001","W002"],tested=32,
        pending=["P004","P006","P016","P029","P032","P035"],mismatches=[
            dict(id="P022",a="K33.11",b="K44.10",expected="closed",recorded="open"),
            dict(id="P025",a="K33.10",b="K44.11",expected="closed",recorded="open"),
            dict(id="W001",a="K33.10",b="K44.10",expected="open",recorded="closed"),
            dict(id="W002",a="K33.11",b="K44.11",expected="open",recorded="closed")])
    progress=dict(total=38,tested=32,matched=28,skipped=["P004","P032"],blank=["P006","P016","P029","P035"])
    def valid(topic,code,reply):
        if topic=="other":
            return field.model_check.valid(topic,code,reply)
        if (code or reply["topic"]!=topic or reply["raw"].strip()!=topic or
                reply["plan"]!=RIBBON_PLAN or reply["status"]!="blocked"):
            return False
        e=reply["evidence"]
        if topic=="changes":
            return [(x["key"],x["kind"],x["old"]["net"],x["new"]["net"],
                     x["old"]["evidence"]["mapping"],x["new"]["evidence"]["mapping"]) for x in e]==[
                ("K44.10","swap","SYNC_P","SYNC_N",73,73),("K44.11","swap","SYNC_N","SYNC_P",74,74)]
        return e==dict(probes=probes,log=log,coverage=coverage)[topic]
    return field.context("ribbon",argv=BOARDS["ribbon"],expected=(valid,progress),
                         options=ribbon_fixture.OPTIONS,scope=scope)


def fixtures(*, extra=None, boards=BOARDS):
    original,extended=common.fixtures()
    original["ribbon"]=ribbon()
    if extra:
        original.update(extra)
    # The first 30 familiar examples share the positive B-versus-A plan with the
    # conflict example, but use a separate, two-reading simulated worksheet.
    waiting=[f"P{i:03d}" for i in range(1,23) if i!=12]+["W002"]
    progress=dict(total=24,tested=2,matched=0,skipped=[],blank=waiting)
    original["forward"]=field.context("forward",argv=suite.KNOWN["forward"],
        expected=(field.model_check.valid,progress),options={},scope=field.expected_scope("conflict"))
    for scene,args in {**boards,**suite.KNOWN}.items():
        _,report,pins,_,_,_=original[scene]
        omitted={args[i+1] for i,x in enumerate(args) if x=="--skip"}
        report["excluded"]=sorted(omitted)
        board=native.load(ROOT/args[0])
        face=args[args.index("--face")+1] if "--face" in args else "top"
        table={k:dict(p,onFace=board.pads[k].face,excluded=k in omitted,
                      wrongFace=board.pads[k].face not in ("both",face)) for k,p in pins.items()}
        base=analysis.freeze(native.load(ROOT/args[2]))
        if lookup.points(report,base,pins)!=list(table.values()):
            raise ValueError("Changed physical pin information "+scene)
        extended[scene]=table
    return original,extended


def facts(scene,world):
    """Derive answers from checked terminals, individual readings and distinct nets."""
    views,doc,_,cards,_,progress=world[0][scene]
    pins=world[1][scene]
    log=views["log"][1]["evidence"]
    nets=views["coverage"][1]["evidence"]["selected"]
    accessible=[p for p in pins.values() if p["access"]=="accessible"]
    counts=Counter(p["current"]["net"] for p in accessible)
    values={"both":sum(p["onFace"]=="both" for p in accessible),
        "progress":progress,"consistency":bool(log.get("conflicts"))}
    joins=sum(1 for c in cards.values() if c["expected"]=="closed" and c["id"].startswith("P"))
    values["saved"]=sum(n*(n-1)//2 for n in counts.values())-joins
    values["unreachable"]=values["unplanned"]=0
    for a,b in combinations(sorted(nets),2):
        ids=[k for k,c in cards.items() if {p["net"] for p in c["pins"]}=={a,b}]
        missing=[n for n in (a,b) if not counts[n]]
        state="planned" if ids else "unreachable" if missing else "unplanned"
        if not ids:
            values[state]+=1
        values[f"pair@{a}@{b}"]=dict(nets=[a,b],state=state,steps=ids,unreachable=missing)
    for key,p in pins.items():
        values["visits@"+key]=dict(
            join=sum(i.startswith("P") and cards[i]["expected"]=="closed" for i in p["steps"]),
            isolate=sum(i.startswith("P") and cards[i]["expected"]=="open" for i in p["steps"]),
            extra=sum(i.startswith("W") for i in p["steps"]))
    for step,card in cards.items():
        keys=[p["key"] for p in card["pins"]]
        def intent(revision):
            a,b=[pins[k][revision]["net"] for k in keys]
            if not a or not b:
                return None
            return "closed" if a==b else "open"
        values["design@"+step]=dict(keys=keys,prior=intent("prior"),current=intent("current"))
    for fixed,pair in doc["plan"]["diagnosis"].items():
        state=tuple(cards[pair[k]]["recorded"] for k in ("current","previous"))
        if any(x in (None,"skip") for x in state):
            key="incomplete"
        elif values["consistency"]:
            key="conflict"
        else:
            key={("closed","open"):"current",("open","closed"):"baseline"}.get(state,"neither")
        values["pattern@"+fixed]=key
    return values


def ground_truth(cases,goals,world):
    common.check_targets(cases,goals,world)
    all_facts={scene:facts(scene,world) for scene in {x[0] for x in cases}}
    out=[]
    for i,((scene,_,_,_),target) in enumerate(zip(cases,goals),1):
        fact=target["fact"]
        if not fact:
            out.append(None)
            continue
        key,*args=fact.split("@")
        canonical="@".join([key,*sorted(args)]) if key=="pair" else fact
        if canonical not in all_facts[scene]:
            raise ValueError(f"Unknown expectation Q{i} {fact}")
        out.append(all_facts[scene][canonical])
    return out


def found(fact,expected,reply):
    """Additional capability only. Historical versions are never penalized for not emitting it."""
    kind,*args=fact.split("@")
    summary="\n".join(reply.get("summary",()))
    work=reply.get("workload",{})
    if kind=="visits":
        pad,=args
        return (work.get("visits",{}).get(pad,dict(join=0,isolate=0,extra=0))==expected and
                f"{pad} 在计划中出现 {sum(expected.values())} 次" in summary)
    if kind=="pair":
        return reply.get("netPair")==expected and " ↔ ".join(expected["nets"]) in summary
    if kind=="consistency":
        return ("存在互相矛盾的通路" if expected else "未发现被导通路径反驳") in summary
    if kind=="progress":
        return reply.get("progress")==expected
    if kind=="design":
        item=[s for s in reply.get("designs",()) if s["step"]==args[0]]
        return (len(item)==1 and item[0]["keys"]==expected["keys"] and
                all(item[0][side]["expected"]==expected[side] and item[0][side]["text"] in summary
                    for side in ("prior","current")))
    if kind=="pattern":
        return any(item["fixed"]==args[0] and item["pattern"]==expected and item["text"] in summary
                   for item in reply.get("patterns",()))
    wording=dict(saved=f"少 {expected} 步",unreachable=f"{expected} 对有网络无可达点",
                 unplanned=f"{expected} 对两边都可达但未安排",both=f"{expected} 个双面接点")
    return work.get(kind)==expected and wording[kind] in summary


def paths():
    return [path for stage in STAGES for path in [stage+"/references.json",*[
        f"{stage}/{mode}/{name}.json" for mode in MODES for name in suite.names(stage,mode)]]]


def prepare(stage,spec,cases,targets,world,references):
    bundle,boards,requests=suite.settings(spec,cases,stage)
    if stage=="known":
        cases=suite.known()
        targets=[dict(items=[],need="",fact="") for _ in cases]
    common.validate_refs(trial.FULL,references,cases)
    if trial.sources(ROOT,trial.FULL)==bundle[trial.FULL]["inputs"]:
        if trial.reference(ROOT,trial.FULL,requests,boards=boards)!=references:
            raise ValueError("Retrieval references differ from the original program")
    expected=ground_truth(cases,targets,world)
    options=common.contexts(cases,world,trial.FULL,references)
    if stage!="previous":
        options=verify.augment(cases,options,boards,world[0])
    return bundle,cases,targets,expected,references,options


def grade(stage,mode,name,doc,context):
    bundle,cases,goals,expected,refs,options=context
    if name not in suite.names(stage,mode):
        raise ValueError("Unknown model for this stage")
    rows,strict=common.grade(name,mode,doc,bundle,cases,goals,refs,options,models=MODELS)
    facts_ok=[]
    for i,(_,record,target) in enumerate(zip(rows,doc["runs"],goals)):
        if stage!="current" or not target["fact"]:
            facts_ok.append(None)
            continue
        good=strict[i] and found(target["fact"],expected[i],json.loads(doc["responses"][record["sha256"]]))
        facts_ok.append(good)
    return rows,strict,facts_ok


def check(folder=DATA):
    spec,cases,targets=suite.manifest()
    if folder.resolve()==DATA.resolve():
        sums=json.loads((folder/"records.json").read_bytes())
        if (set(sums)!=set(paths()+["manifest.json","facts.json"]) or
                any(run.digest(folder/p)!=h for p,h in sums.items())):
            raise ValueError("Changed archive or request binding")
    ribbon_fixture.verify()
    field.serial_fixture.verify()
    common.bus_fixture.verify()
    world=fixtures()
    expected=ground_truth(cases,targets,world)
    if json.loads((DATA/"facts.json").read_bytes())!=expected:
        raise ValueError("Changed numerical expectations")
    results={}
    environments=set()
    for stage in STAGES:
        refs=json.loads((folder/stage/"references.json").read_bytes())
        context=prepare(stage,spec,cases,targets,world,refs)
        for mode in MODES:
            for name in suite.names(stage,mode):
                doc=json.loads((folder/stage/mode/(name+".json")).read_bytes())
                environments.add(tuple(doc[k] for k in ("python","system","machine")))
                results[stage,mode,name]=grade(stage,mode,name,doc,context)
    if len(environments)!=1:
        raise ValueError("Unexpected mixing of local environments")
    return cases,targets,results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--misses",action="store_true")
    args=p.parse_args()
    cases,targets,results=check()
    for (stage,mode,name),(rows,strict,checks) in results.items():
        extra=[v for v in checks if v is not None]
        count=sum(r.passed for r in rows)
        print(stage,mode,name,f"{count}/{len(rows)}",f"strict {sum(strict)}",
              "no answer",sum(bool(r.error) for r in rows),"guard",sum(r.blocked for r in rows),
              "facts",f"{sum(extra)}/{len(extra)}" if extra else "—")
        if args.misses:
            for i,flag in enumerate(strict):
                if not flag or checks[i] is False:
                    print("  ",i+1,(suite.known() if stage=="known" else cases)[i][2])


if __name__=="__main__":
    main()
