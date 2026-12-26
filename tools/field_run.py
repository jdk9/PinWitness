"""First output only. Replay an exact source snapshot and one local model on both fixtures."""
import argparse
from collections import Counter
from pathlib import Path
import sys
import json
import subprocess

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0,str(ROOT))
from tools import paired_run as run, paired_verify as verify, challenge, holdout, model_check
from pinwitness import intent

DATA = ROOT / "docs/evidence/field"
VERSIONS = ("baseline", "retrieval", "current")
CANDIDATE = "26a282d700e3a23ca5182256ed9166589e0aadcb"
LOG = "examples/simulated-conflict.json"
SERIAL = "examples/serial-test/"
FILES = (LOG, *(SERIAL+n for n in ("R.epcb2","S.epcb2","readings.json")))
BOARDS = {
    "conflict": (run.B, "--base",run.A,"--log",str(ROOT/LOG)),
    "serial": (str(ROOT/(SERIAL+"S.epcb2")), "--base",str(ROOT/(SERIAL+"R.epcb2")),
               "--skip","CN1.1","--skip","CN2.4","--isolation","3","--log",str(ROOT/(SERIAL+"readings.json"))),
}


def sources(root, stage):
    files = challenge.sources(root,"before" if stage=="baseline" else "after")
    if stage == "current":
        for name in ("desk.py", "desk.html", "desk.js", "selector.js", "render.py", "view.html"):
            key = "pinwitness/" + name
            files[key] = run.digest(root / key)
    return files


def inputs():
    manifest = json.loads((DATA/"manifest.json").read_bytes())
    cases = json.loads((DATA/"questions.json").read_bytes())
    if (run.digest(DATA/"questions.json") != manifest["questions"] or
            run.digest(ROOT/"tools/models.json") != manifest["models"] or
            {p:run.digest(ROOT/p) for p in FILES} != manifest["fixtures"]):
        raise ValueError("Questions, models or test fixture changed")
    points = DATA/"targets.json"
    if run.digest(points) != manifest["targets"]:
        raise ValueError("Changed manual spot checks")
    earlier, previous = challenge.inputs()
    if (manifest["baseline"] != earlier["before"] or manifest["retrieval"] != earlier["after"]
            or manifest["current"]["commit"] != CANDIDATE):
        raise ValueError("Different frozen program")
    seen={verify.normalized(q) for q, _, _ in intent.samples()}
    for group in (holdout.inputs()[0], model_check.CASES, run.questions()[1], previous):
        seen.update(verify.normalized(row[-2]) for row in group)
    expected = {(board,lang,topic):5 for board in BOARDS for lang in ("zh","en") for topic in run.LABELS}
    fresh={verify.normalized(intent.validate(q)) for _,_,q,_ in cases}
    if (len(cases)!=100 or len(fresh)!=100 or seen & fresh or
            Counter((s,lang,t) for s,lang,_,t in cases)!=expected):
        raise ValueError("Expected 100 distinct, balanced, non-overlapping questions")
    targets = json.loads(points.read_bytes())
    if (not isinstance(targets,dict) or len(targets) < 40 or
            any(not i.isdecimal() or i!=str(int(i)) or not 1<=int(i)<=len(cases) or
                cases[int(i)-1][-1]=="other" or
                not isinstance(group,list) or not group or not all(isinstance(x,str) and x for x in group)
                or len(group)!=len(set(group))
                for i,group in targets.items())):
        raise ValueError("Invalid expected steps or pins")
    marked = Counter(cases[int(i)-1][-1] for i in targets)
    if any(marked[k] < 6 for k in ("changes", "probes", "coverage", "log")):
        raise ValueError("Too few manual references for one or more tasks")
    return manifest, cases


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--edition", choices=VERSIONS, required=True)
    ap.add_argument("--name", choices=[*run.MODELS, "index"], required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model", type=Path)
    ap.add_argument("--runner", type=Path)
    args=ap.parse_args()
    if args.out.suffix != ".json" or args.out.exists() or args.out.is_symlink():
        ap.error("Choose a new *.json file")
    if args.name == "index" and (args.edition == "baseline" or args.model or args.runner):
        ap.error("Use index without an external model on retrieval or current only")
    root = args.source.resolve()
    manifest, cases = inputs()
    stage=args.edition
    if sources(root,stage) != manifest[stage]["inputs"]:
        ap.error("Wrong engine or source data for " + stage)
    version = "before" if stage=="baseline" else "after"
    snapshot = {version:manifest[stage],"questions":manifest["questions"]}
    requests = [(BOARDS[scene], question) for scene,_,question,_ in cases]
    if args.name == "index" and version=="after":
        # Preserve a suggestion even when resolving a nonexistent pair produces no JSON.
        path=args.out.with_name("suggestions.json")
        if path.exists():
            ap.error("Choose a fresh directory for the classifier record")
        script = ("import json,sys; from pinwitness.intent import classify; "
                  "print(json.dumps([classify(q).topic for q in json.load(sys.stdin)]))")
        trial=subprocess.run([sys.executable,"-B","-X","utf8","-c",script],cwd=root,
                             input=json.dumps([q for _,q in requests]),capture_output=True,
                             encoding="utf-8",check=True,timeout=90)
        with path.open("x",encoding="utf8",newline="\n") as f:
            f.write(trial.stdout)
    runner=args.runner.resolve() if args.runner else None
    model=args.model.resolve() if args.model else None
    run.capture(root,version,args.name,runner,model,args.out,snapshot,requests,timed=True)


if __name__ == "__main__":
    main()
