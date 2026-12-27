"""Verify the final six-board study. No generation, model download or network access by default."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))
from tools import bilingual as prior, contrast, cross_run as base, cross_verify, motion_check, relay_check
from tools.contrast import DIGEST, LABELS, MODES, MODELS, complete, known, load, trial

DATA = ROOT/"docs/evidence/practical"
SEED = "PinWitness-1.8-practical"
LANES = ("short","context","field")
BOARDS = {**prior.BOARDS,"relay":relay_check.ARGS}
FILES = (*prior.FILES,*relay_check.FILES)
STAGES = ("previous","current","panel","known")
PAPERS = ("questions","targets","known","facts","lanes","sample")
# Filled only when the entire response set has been archived.
RECORDS = None


def sample_ids(cases, lanes, *, seed=SEED, styles=LANES):
    """One question per board/language/topic, without seeing wording, targets or answers.

    For each language/topic, order the six scene names by the seeded digest.
    Two of each of the three elicitation styles enter the common panel.
    Keep the original question order. Identifiers are one-based throughout.
    """
    if len(cases)!=len(lanes):
        raise ValueError("Missing author group")
    order = {}
    for lang in ("zh","en"):
        for topic in LABELS:
            prefix = f"{seed}/{lang}/{topic}/"
            scenes = sorted(BOARDS,key=lambda s:hashlib.sha256((prefix+s).encode()).digest())
            for i,scene in enumerate(scenes):
                order[scene,lang,topic] = styles[i%len(styles)]
    keys = [(scene,lang,topic) for scene,lang,_,topic in cases]
    if Counter(zip(keys,lanes)) != Counter((k,lane) for k in order for lane in styles):
        raise ValueError("Each of the three groups must cover every cell exactly once")
    return [i for i,(key,lane) in enumerate(zip(keys,lanes),1) if lane==order[key]]


def validate(cases,goals,lanes,sample):
    before = [prior.manifest()[1],contrast.manifest()[1],base.manifest()[1]]
    exclude = [q for paper in before for _,_,q,_ in paper]
    exclude.extend(q for _,_,q in load(contrast.DATA/"control.json"))
    exclude.extend(q for _,_,q in load(DATA/"development.json"))
    counts = base.validate(cases,goals,each=3,excluded=exclude,boards=BOARDS)
    if sample != sample_ids(cases,lanes) or len(sample)!=60 or any(type(i)!=int for i in sample):
        raise ValueError("The panel must use the predefined balanced selection")
    for (_,lang,q,_),lane in zip(cases,lanes):
        if lane=="short" and (len(q)>32 if lang=="zh" else len(q.split())>15):
            raise ValueError("A short request exceeded its length limit")
    limits = dict(changes=28, probes=32, log=26, coverage=20,
                  marked=120, access=10, joint=8, facts=40, powered=10, assembled=10)
    if any(counts[k]<n for k,n in limits.items()):
        raise ValueError(f"Insufficient explicit checks {counts}")
    return counts


def manifest():
    spec = load(DATA/"manifest.json")
    if (spec["previous"]!=prior.manifest()[0]["current"] or spec["shuffle"]!=SEED or
            not re.fullmatch("[a-f0-9]{40}",spec["current"]["commit"]) or
            spec["previous"]["commit"]==spec["current"]["commit"] or
            spec["fixtures"]!={f:DIGEST(ROOT/f) for f in FILES} or
            spec["models"]!=DIGEST(ROOT/"tools/models.json") or spec["additional"]!=DIGEST(base.EXTRA) or
            any(spec[k]!=DIGEST(DATA/(k+".json")) for k in (*PAPERS,"development")) or
            load(DATA/"known.json")!=known()):
        raise ValueError("Changed program, questions, model identities or native input")
    cases,goals,lanes,sample = [load(DATA/(k+".json")) for k in ("questions","targets","lanes","sample")]
    validate(cases,goals,lanes,sample)
    return spec,cases,goals


def fixtures():
    return cross_verify.fixtures(boards=BOARDS,extra={"motion":motion_check.context(),"relay":relay_check.context()})


def select(items, indices):
    return [items[i-1] for i in indices]


def stage_data(stage, spec, cases, goals, sample):
    if stage not in STAGES:
        raise ValueError("Unknown run group")
    if stage=="panel":
        chosen=select(cases,sample)
        # Use the exact digest of the subset that will be passed to a model.
        stamp=hashlib.sha256((json.dumps(chosen,ensure_ascii=False,indent=2)+"\n").encode()).hexdigest()
        return "current",dict(spec,questions=stamp),chosen,select(goals,sample)
    return stage,spec,cases,goals


def names(stage,mode):
    if stage not in STAGES or mode not in MODES:
        raise ValueError("Invalid run group or mode")
    if stage in ("previous","current"):
        return ["index"] if mode=="full" else []
    return [*MODELS, *(["index"] if stage=="known" and mode=="full" else [])]


def paths():
    return ([s+"/references.json" for s in STAGES if s!="panel"]+
            [f"{s}/{mode}/{tag}.json" for s in STAGES for mode in MODES for tag in names(s,mode)])


def capture(source,stage,mode,name,runner,model,out,spec,cases,goals,sample,resume=None):
    if name=="references":
        if mode!="full" or stage=="panel":
            raise ValueError("The panel uses an exact subset of the current references")
    elif name not in names(stage,mode):
        raise ValueError("Unsupported run combination")
    actual,config,batch,_=stage_data(stage,spec,cases,goals,sample)
    contrast.capture(source,actual,mode,name,runner,model,out,config,batch,resume,scenes=BOARDS)


def prepare(stage,spec,cases,goals,world,references,sample):
    actual,config,batch,targets=stage_data(stage,spec,cases,goals,sample)
    if stage=="panel":
        references = select(references,sample)
    return contrast.prepare(actual,config,batch,targets,world,references,scenes=BOARDS)


def grade(stage,mode,name,doc,context):
    if name not in names(stage,mode):
        raise ValueError("Wrong test group")
    return contrast.grade("current" if stage=="panel" else stage,mode,name,doc,context)


def replay(folder=DATA):
    return replay_records(folder,DATA,RECORDS,manifest)


def replay_records(folder,data,records,read_manifest):
    spec,cases,goals=read_manifest()
    root=Path(folder)
    if root.resolve()==data.resolve():
        if not records or DIGEST(root/"records.json")!=records:
            raise ValueError("No verified response archive or changed record list")
        sums=load(root/"records.json")
        if set(sums)!=set(paths()) or any(DIGEST(root/f)!=h for f,h in sums.items()):
            raise ValueError("Changed response archive")
    sample = load(data/"sample.json")
    world = fixtures()
    if load(data/"facts.json")!=cross_verify.ground_truth(cases,goals,world):
        raise ValueError("Independent evidence differs from the original drawings or log")
    results={}
    for stage in STAGES:
        refstage="current" if stage=="panel" else stage
        references=load(root/refstage/"references.json")
        context=prepare(stage,spec,cases,goals,world,references,sample)
        for mode in MODES:
            for tag in names(stage,mode):
                doc=load(root/stage/mode/(tag+".json"))
                results[stage,mode,tag]=grade(stage,mode,tag,doc,context)
    return results


def study_cli(description, data, read_manifest, reader):
    p=argparse.ArgumentParser(description=description)
    actions=p.add_subparsers(dest="action")
    verify=actions.add_parser("verify")
    verify.add_argument("--folder",type=Path,default=data)
    run=actions.add_parser("run")
    run.add_argument("--source",type=Path,required=True)
    run.add_argument("--stage",choices=STAGES,required=True)
    run.add_argument("--mode",choices=MODES,required=True)
    run.add_argument("--name",choices=[*MODELS,"references","index"],required=True)
    run.add_argument("--out",type=Path,required=True)
    run.add_argument("--runner",type=Path)
    run.add_argument("--model",type=Path)
    run.add_argument("--resume-sha256")
    args=p.parse_args()
    if args.action=="run":
        args.out.parent.mkdir(parents=True,exist_ok=True)
        spec,cases,goals=read_manifest()
        capture(args.source,args.stage,args.mode,args.name,args.runner,args.model,args.out,
                spec,cases,goals,load(data/"sample.json"),args.resume_sha256)
    else:
        result=reader(getattr(args,"folder",data))
        for k,row in result.items():
            print(*k,"complete",sum(complete(row)),"/",len(row[0]),"errors",sum(bool(s.error) for s in row[0]))


def main():
    study_cli(__doc__, DATA, manifest, replay)


if __name__=="__main__":
    main()
