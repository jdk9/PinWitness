"""Run one first-response series on local CPU. Never substitute a reference answer or retry an error."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))
from pinwitness import intent
from tools import transfer_run as trial, paired_run as run, paired_verify as verify, model_check, holdout

DATA = ROOT/"docs/evidence/cross"
EXTRA = ROOT/"tools/additional-models.json"
NEW_MODELS = json.loads(EXTRA.read_bytes())
MODELS = {**run.MODELS, **NEW_MODELS}
STAGES = ("previous","current","known")
MODES = (trial.FULL,trial.PLAIN)
RIBBON = "examples/ribbon-test/"
FILES = (*trial.FILES, run.LOG, *(RIBBON+n for n in ("F.epcb2","G.epcb2","readings.json")))
BOARDS = {**trial.BOARDS, "ribbon":(
    str(ROOT/(RIBBON+"G.epcb2")), "--base", str(ROOT/(RIBBON+"F.epcb2")),
    "--skip","K11.6","--skip","K33.3","--skip","K44.7","--isolation","5",
    "--log",str(ROOT/(RIBBON+"readings.json")))}
KNOWN = {"forward":(run.B,"--base",run.A,"--log",str(ROOT/run.LOG))}
FACTS = {"coverage":("visits","pair","saved","unreachable","unplanned","both"),
         "log":("consistency","progress"), "probes":("design","pattern")}


def known():
    return [["forward",lang,q,goal] for lang,q,goal in [*model_check.CASES,*holdout.inputs()[0]]]


def shape(question):
    """A change only to a step, reference or pad number does not make a fresh request."""
    text = unicodedata.normalize("NFKC", question).casefold()
    text = re.sub(r"(?<![a-z0-9_])[a-z]+[0-9]+[.][a-z0-9]+(?![a-z0-9_])"," padref ",text)
    text = re.sub(r"(?<![a-z0-9_])[pw] *#? *[0-9]+(?![a-z0-9_])"," stepref ",text)
    text = re.sub(r"(?<![a-z0-9_])[a-z]+[0-9]+(?![a-z0-9_])"," refdes ",text)
    return verify.normalized(text)


def seen_questions():
    previous = (known(),run.questions()[1],trial.field.challenge.inputs()[1],
                trial.field.inputs()[1],trial.inputs()[1])
    seen = {q for q,_,_ in intent.samples()}
    for group in previous:
        seen.update(row[-2] for row in group)
    return seen


def validate(cases,goals,*,each=5,excluded=(),boards=BOARDS):
    """Freeze quotas, required fields and identifiers before any answers are captured."""
    quota={(s,l,t):each for s in boards for l in ("zh","en") for t in run.LABELS}
    forms={verify.normalized(intent.validate(q)) for _,_,q,_ in cases}
    shapes={shape(q) for _,_,q,_ in cases}
    seen=seen_questions().union(excluded)
    if (len(cases)!=sum(quota.values()) or len(goals)!=len(cases) or len(forms)!=len(cases) or "" in forms
            or len(shapes)!=len(cases) or shapes.intersection(map(shape,seen))
            or forms.intersection(map(verify.normalized,seen)) or Counter((s,l,t) for s,l,_,t in cases)!=quota
            or any(q!=q.strip() or bool(intent.HAN.search(q))!=(l=="zh") for _,l,q,_ in cases)):
        raise ValueError("Questions must be new, printable and balanced by board, language and topic")
    counts=Counter()
    for (s,lang,question,topic),target in zip(cases,goals):
        if set(target)!={"items","need","fact"}:
            raise ValueError("Wrong annotation fields")
        items,need,fact=(target[k] for k in ("items","need","fact"))
        if (not isinstance(items,list) or len(set(items))!=len(items) or
                any(not isinstance(x,str) or not x for x in items) or
                need not in ("",*trial.NEEDS) or not isinstance(fact,str) or
                topic=="other" and items or need=="joint" and (topic!="probes" or len(items)<2) or
                need=="access" and (topic!="coverage" or not items) or
                need in ("powered","assembled") and topic!="other"):
            raise ValueError("Inconsistent annotation for "+question)
        if items:
            counts["marked"]+=1
            counts[s]+=1
            counts[topic]+=1
        if need:
            counts[need]+=1
        if fact:
            kind,*args=fact.split("@")
            if (kind not in FACTS.get(topic,()) or
                    len(args)!={"visits":1,"pair":2,"design":1,"pattern":1}.get(kind,0) or
                    kind in ("visits","design") and args[0] not in items or
                    kind=="pair" and args[0]==args[1]):
                raise ValueError("Inconsistent fact for "+question)
            counts["facts"]+=1
            counts[kind]+=1
    lower=dict(marked=110,changes=20,probes=28,log=22,coverage=16,joint=8,access=8,powered=6,
               assembled=6,facts=32,visits=4,pair=4,design=4,consistency=4,progress=4)
    lower.update({s:20 for s in boards})
    if any(counts[k]<n for k,n in lower.items()):
        raise ValueError("Too few annotations "+str(counts))
    return counts


def manifest(folder=DATA):
    spec=json.loads((folder/"manifest.json").read_bytes())
    old=trial.inputs()[0][trial.FULL]
    cases,targets,controls=[json.loads((folder/(name+".json")).read_bytes())
                            for name in ("questions","targets","known")]
    if (spec["previous"]!=old or not re.fullmatch("[a-f0-9]{40}",spec["current"]["commit"])
            or spec["models"]!=run.digest(ROOT/"tools/models.json") or spec["additional"]!=run.digest(EXTRA)
            or set(NEW_MODELS)&set(run.MODELS) or len(set(m["sha256"] for m in MODELS.values()))!=len(MODELS)
            or spec["fixtures"]!={f:run.digest(ROOT/f) for f in FILES} or controls!=known()
            or any(spec[k]!=run.digest(folder/(k+".json")) for k in ("questions","targets","known","facts"))):
        raise ValueError("Changed program, questions, model or native input")
    validate(cases,targets)
    return spec,cases,targets


def names(stage,mode):
    group = run.MODELS if stage=="previous" else MODELS
    return [*group, *(["index"] if mode==trial.FULL else [])]


def settings(spec,cases,stage,*,scenes=BOARDS):
    use_known=stage=="known"
    source=spec["previous" if stage=="previous" else "current"]
    boards=KNOWN if use_known else scenes
    selected=known() if use_known else cases
    requests=[(scene,q) for scene,_,q,_ in selected]
    return {mode:source for mode in MODES} | {"questions":spec["known" if use_known else "questions"]},boards,requests


def run_series(source,stage,mode,name,runner,model,out,spec,cases,resume=None):
    bundle,boards,requests=settings(spec,cases,stage)
    if stage not in STAGES or mode not in MODES or trial.sources(source,mode)!=bundle[mode]["inputs"]:
        raise ValueError("Use the exact frozen source and stage")
    if name=="references":
        if runner or model or resume or mode!=trial.FULL:
            raise ValueError("A single full reference contains both kinds of prompt")
        refs=trial.reference(source,mode,requests,boards=boards)
        with out.open("x",encoding="utf-8",newline="\n") as f:
            f.write(json.dumps(refs,ensure_ascii=False,indent=2)+"\n")
    else:
        if name not in names(stage,mode):
            raise ValueError("Unsupported model, prompt or version")
        trial.capture(source,mode,name,runner,model,out,bundle,requests,resume,boards=boards,models=MODELS)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--stage",choices=STAGES,required=True)
    p.add_argument("--mode",choices=MODES,required=True)
    p.add_argument("--name",choices=[*MODELS,"references","index"],required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--runner",type=Path)
    p.add_argument("--model",type=Path)
    p.add_argument("--resume-sha256",help="Only after a recorded interruption. Keep that row as a failure.")
    args=p.parse_args()
    if args.out.suffix!=".json" or DATA.resolve() in args.out.resolve().parents:
        p.error("Use a new JSON outside the original evidence folder")
    args.out.parent.mkdir(exist_ok=True,parents=True)
    info,cases,_=manifest()
    run_series(args.source.resolve(),args.stage,args.mode,args.name,args.runner,args.model,
               args.out,info,cases,args.resume_sha256)


if __name__=="__main__":
    main()
