"""Evaluate shared-context and cross-language pairs. Only the one question goes to a model."""
from __future__ import annotations

from collections import Counter
from itertools import combinations
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))

from tools import contrast as prior, motion_check, cross_run as base, cross_verify as verify
from tools.contrast import (STAGES, MODES, MODELS, LABELS, DIGEST, trial, run, known, names,
                            paths, load, grade, complete, paired, ground_truth, found, shape)

DATA=ROOT/"docs/evidence/bilingual"
SEED="PinWitness-1.7-bilingual"
BOARDS={**prior.BOARDS,"motion":motion_check.ARGS}
FILES=(*base.FILES,*motion_check.FILES)


def pairs_by_objective(cases, pairs):
    """The first group changes language but keeps the task, the second changes task."""
    languages, objectives = [], []
    for p in pairs:
        a,b = (cases[i-1] for i in p)
        (languages if a[1]!=b[1] else objectives).append(p)
    return languages,objectives


def validate(cases, goals, pairs):
    earlier=prior.manifest()[1]
    seen=[q for _,_,q,_ in earlier+base.manifest()[1]]
    seen.extend(q for _,_,q in load(prior.DATA/"control.json"))
    for path in sorted((ROOT/"tests").glob("*-conditions.tsv")):
        seen.extend(s.split("\t")[-1] for s in path.read_text(encoding="utf8").splitlines() if s)
    counts=base.validate(cases,goals,each=4,excluded=seen,boards=BOARDS)
    if (len(pairs)!=100 or any(not isinstance(p,list) or len(p)!=2 or
            any(type(i) is not int for i in p) for p in pairs)
            or sorted(i for pair in pairs for i in pair)!=list(range(1,201))):
        raise ValueError("Expected 100 disjoint pairs covering all 200 questions")
    languages,objectives=pairs_by_objective(cases,pairs)
    aligned,contrasts=Counter(),Counter()
    for a,b in languages:
        scene,lang,_,first=cases[a-1]
        board,other,_,second=cases[b-1]
        if (scene!=board or first!=second or goals[a-1]!=goals[b-1] or {lang,other}!={"zh","en"}):
            raise ValueError(f"Cross-language intent and expected evidence differ at {a} and {b}")
        aligned[scene,first]+=1
    for a,b in objectives:
        scene,lang,q,first=cases[a-1]
        board,other,text,second=cases[b-1]
        n=0
        for x,y in zip(q,text):
            if x!=y:
                break
            n+=1
        if (scene!=board or lang!=other or first==second or
                len(base.verify.normalized(q[:n]))<(4 if lang=="zh" else 10)):
            raise ValueError(f"Expected common context and distinct intents at {a} and {b}")
        contrasts[scene,tuple(sorted((first,second)))]+=1
    if (aligned!=Counter({(s,t):2 for s in BOARDS for t in LABELS}) or
            contrasts!=Counter({(s,p):1 for s in BOARDS for p in combinations(sorted(LABELS),2)})):
        raise ValueError("Each board needs all ten contrasts and two bilingual pairs per topic")
    lower=dict(marked=116, changes=24,probes=28,log=24,coverage=20,facts=34,
               joint=8,access=8,powered=8,assembled=8)
    if any(counts[k]<n for k,n in lower.items()):
        raise ValueError(f"Missing evidence annotations {counts}")
    return counts


def manifest():
    spec=load(DATA/"manifest.json")
    if (spec["previous"]!=prior.manifest()[0]["current"] or spec["shuffle"]!=SEED or
            not re.fullmatch("[a-f0-9]{40}",spec["current"]["commit"]) or
            spec["previous"]["commit"]==spec["current"]["commit"] or
            spec["fixtures"]!={f:DIGEST(ROOT/f) for f in FILES} or
            spec["models"]!=DIGEST(ROOT/"tools/models.json") or spec["additional"]!=DIGEST(base.EXTRA)
            or any(spec[k]!=DIGEST(DATA/(k+".json")) for k in prior.FILES)
            or load(DATA/"known.json")!=known()):
        raise ValueError("Changed inputs or program")
    cases,goals,pairs=[load(DATA/(k+".json")) for k in prior.FILES[:3]]
    validate(cases,goals,pairs)
    return spec,cases,goals


def fixtures():
    return verify.fixtures(boards=BOARDS,extra={"motion":motion_check.context()})


def capture(*args,**kwargs):
    return prior.capture(*args,scenes=BOARDS,**kwargs)


def prepare(stage,spec,cases,goals,world,refs):
    return prior.prepare(stage,spec,cases,goals,world,refs,scenes=BOARDS)


def check(folder=DATA):
    spec,cases,goals=manifest()
    if folder.resolve()==DATA.resolve():
        sums=load(folder/"records.json")
        if (set(sums)!=set(paths()+["manifest.json","facts.json"]) or
                any(DIGEST(folder/f)!=sha for f,sha in sums.items())):
            raise ValueError("Changed first responses or question bindings")
    verify.ribbon_fixture.verify()
    verify.field.serial_fixture.verify()
    prior.common.bus_fixture.verify()
    world=fixtures()
    if load(DATA/"facts.json")!=ground_truth(cases,goals,world):
        raise ValueError("Changed independent evidence")
    return prior.replay(folder,spec,cases,goals,world,scenes=BOARDS)


if __name__=="__main__":
    prior.main(description=__doc__,dataset=DATA,load_manifest=manifest,
               capture_group=capture,verify_groups=check)
