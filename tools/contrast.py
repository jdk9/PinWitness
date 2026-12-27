"""Paired changes of intent. Each question runs alone and first attempts are immutable."""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from tools import cross_run as base, cross_verify as verify, transfer_verify as common
from tools.cross_run import BOARDS, KNOWN, STAGES, MODES, MODELS, trial, run, known, shape
from tools.cross_verify import fixtures, ground_truth, found

DATA = ROOT / "docs/evidence/contrast"
SEED = "PinWitness-1.6-contrast"
FILES = ("questions", "targets", "pairs", "known", "facts")
LABELS = run.LABELS
DIGEST = run.digest


def load(path):
    return json.loads(path.read_bytes())


def validate(cases, goals, pairs):
    """Require one changing objective per pair and balanced topic contrasts."""
    seen = [q for _, _, q, _ in base.manifest()[1]]
    for path in ("board-conditions.tsv", "bench-conditions.tsv", "context-conditions.tsv", "isolation-conditions.tsv"):
        seen += [line.split("\t")[1] for line in (ROOT/"tests"/path).read_text(encoding="utf8").splitlines()]
    seen += [q for _, _, q in load(DATA/"control.json")]
    counts = base.validate(cases, goals, each=6, excluded=seen)
    if (len(pairs) != 120 or any(not isinstance(p, list) or len(p) != 2 or
            any(type(i) is not int for i in p) for p in pairs) or
            sorted(i for pair in pairs for i in pair) != list(range(1, 241))):
        raise ValueError("Each question must occur in exactly one pair")
    contrasts = Counter()
    for a, b in pairs:
        s, lang, q, first = cases[a-1]
        board, other_lang, other, second = cases[b-1]
        shared = 0
        for left, right in zip(q, other):
            if left != right:
                break
            shared += 1
        if ((s, lang) != (board, other_lang) or first == second or
                len(base.verify.normalized(q[:shared])) < (4 if lang == "zh" else 10)):
            raise ValueError(f"Missing shared context or different objective at {a} and {b}")
        contrasts[tuple(sorted((first, second)))] += 1
    if contrasts != Counter({pair:12 for pair in combinations(sorted(LABELS), 2)}):
        raise ValueError("Each unordered topic combination must occur twelve times")
    minimum = dict(marked=128, changes=24, probes=32, log=26, coverage=20, facts=40,
                   joint=8, access=8, powered=10, assembled=10)
    if any(counts[k] < n for k, n in minimum.items()) or any(counts[s]<26 for s in BOARDS):
        raise ValueError(f"Insufficient independent annotations {counts}")
    return counts


def manifest():
    spec = load(DATA/"manifest.json")
    previous = base.manifest()[0]["current"]
    if (spec["previous"] != previous or not re.fullmatch("[a-f0-9]{40}", spec["current"]["commit"]) or
            spec["previous"]["commit"] == spec["current"]["commit"] or spec["shuffle"] != SEED or
            spec["models"] != DIGEST(ROOT/"tools/models.json") or spec["additional"] != DIGEST(base.EXTRA) or
            spec["fixtures"] != {f:DIGEST(ROOT/f) for f in base.FILES} or
            any(spec[key] != DIGEST(DATA/(key+".json")) for key in (*FILES, "control", "control-scores")) or
            load(DATA/"known.json") != known()):
        raise ValueError("Changed inputs or program")
    cases, goals, pairs = [load(DATA/(k+".json")) for k in FILES[:3]]
    validate(cases, goals, pairs)
    return spec, cases, goals


def names(stage, mode):
    # Both versions use exactly the same eleven models.
    return base.names("current", mode)


def paths():
    return [p for stage in STAGES for p in [stage+"/references.json", *[
        f"{stage}/{mode}/{key}.json" for mode in MODES for key in names(stage, mode)]]]


def capture(source, stage, mode, name, runner, model, out, spec, cases, resume=None, *, scenes=BOARDS):
    bundle, boards, requests = base.settings(spec, cases, stage, scenes=scenes)
    if (stage not in STAGES or mode not in MODES or
            trial.sources(source,mode) != bundle[mode]["inputs"]):
        raise ValueError("Supply the exact checkout listed in the experiment manifest")
    if name == "references":
        if runner or model or resume or mode != trial.FULL:
            raise ValueError("One reference supplies both prompt styles")
        refs = trial.reference(source,mode,requests,boards=boards,bindings=True)
        with out.open("x",encoding="utf8",newline="\n") as f:
            f.write(json.dumps(refs,ensure_ascii=False,indent=2)+"\n")
    elif name in names(stage, mode):
        trial.capture(source,mode,name,runner,model,out,bundle,requests,resume,boards=boards,models=MODELS)
    else:
        raise ValueError("Unsupported run")


def prepare(stage, spec, cases, goals, world, refs, *, scenes=BOARDS):
    bundle, boards, requests = base.settings(spec, cases, stage, scenes=scenes)
    if stage == "known":
        cases = known()
        goals = [dict(items=[],need="",fact="") for _ in cases]
    common.validate_refs(trial.FULL,refs,cases)
    if trial.sources(ROOT,trial.FULL) == bundle[trial.FULL]["inputs"]:
        if trial.reference(ROOT,trial.FULL,requests,boards=boards,bindings=True) != refs:
            raise ValueError("References differ from the matching program")
    for ref in refs:
        for key in ("drawing","isolation"):
            values = ref[key]
            if (not isinstance(values, list) or len(values) not in (0,2) or
                    any(not isinstance(k,str) or not k for k in values) or len(values)!=len(set(values))):
                raise ValueError("Invalid reference pair")
        if ref["warning"] is not None and (ref["isolation"] or not isinstance(ref["warning"],str)):
            raise ValueError("Invalid warning")
    expected = ground_truth(cases,goals,world)
    options = common.contexts(cases,world,trial.FULL,refs)
    options = base.verify.augment(cases,options,boards,world[0],bindings=refs)
    return bundle,cases,goals,expected,refs,options


def grade(stage, mode, name, doc, context):
    bundle,cases,goals,expected,refs,options = context
    if name not in names(stage, mode):
        raise ValueError("Unknown model")
    scores,strict = common.grade(name,mode,doc,bundle,cases,goals,refs,options,models=MODELS)
    checks = []
    for i,(record,goal) in enumerate(zip(doc["runs"],goals)):
        fact = goal["fact"]
        if not fact:
            checks.append(None)
            continue
        checks.append(strict[i] and found(fact,expected[i],json.loads(doc["responses"][record["sha256"]])))
    return scores,strict,checks


def complete(result):
    """Count every required numerical or state check in the primary score."""
    scores,strict,facts = result
    if len(scores) != len(strict) or len(facts) != len(strict):
        raise ValueError("Truncated grades")
    return [ok and fact is not False for ok,fact in zip(strict,facts)]


def paired(result, pairs):
    flags = complete(result)
    return [flags[i-1] and flags[j-1] for i,j in pairs]


def check(folder=DATA):
    spec, cases, goals = manifest()
    if folder.resolve() == DATA.resolve():
        sums = load(folder/"records.json")
        if (set(sums) != set(paths()+["manifest.json", "facts.json"]) or
                any(DIGEST(folder/f) != sha for f,sha in sums.items())):
            raise ValueError("Changed first responses or question bindings")
    verify.ribbon_fixture.verify()
    verify.field.serial_fixture.verify()
    common.bus_fixture.verify()
    world = fixtures()
    if load(DATA/"facts.json") != ground_truth(cases,goals,world):
        raise ValueError("Changed independent evidence")
    return replay(folder, spec, cases, goals, world)


def replay(folder, spec, cases, goals, world, *, scenes=BOARDS):
    results, environments = {}, set()
    for stage in STAGES:
        refs = load(folder/stage/"references.json")
        context = prepare(stage,spec,cases,goals,world,refs,scenes=scenes)
        for mode in MODES:
            for name in names(stage,mode):
                doc = load(folder/stage/mode/(name+".json"))
                environments.add(tuple(doc[k] for k in ("python","system","machine")))
                results[stage,mode,name] = grade(stage,mode,name,doc,context)
    if len(environments) != 1:
        raise ValueError("Mixed execution environments")
    return cases, goals, results


def main(*, description=__doc__, dataset=DATA, load_manifest=manifest,
         capture_group=capture, verify_groups=check):
    p = argparse.ArgumentParser(description=description)
    actions = p.add_subparsers(dest="action",required=True)
    start = actions.add_parser("run")
    start.add_argument("--source",type=Path,required=True)
    start.add_argument("--stage",choices=STAGES,required=True)
    start.add_argument("--mode",choices=MODES,required=True)
    start.add_argument("--name",choices=[*MODELS,"references","index"],required=True)
    start.add_argument("--out",type=Path,required=True)
    start.add_argument("--runner",type=Path)
    start.add_argument("--model",type=Path)
    start.add_argument("--resume-sha256",help="After a recorded interruption only. Never repeat the interrupted row.")
    review = actions.add_parser("verify")
    review.add_argument("--misses",action="store_true")
    args = p.parse_args()
    if args.action == "run":
        if args.out.suffix != ".json" or (ROOT/"docs/evidence").resolve() in args.out.resolve().parents:
            p.error("Use a new JSON file outside the archive")
        args.out.parent.mkdir(exist_ok=True,parents=True)
        spec,cases,_ = load_manifest()
        capture_group(args.source.resolve(),args.stage,args.mode,args.name,args.runner,args.model,
                      args.out,spec,cases,args.resume_sha256)
        return
    cases,goals,results = verify_groups()
    pairs = load(dataset/"pairs.json")
    for (stage,mode,name),result in results.items():
        flags = complete(result)
        extra = "" if stage == "known" else f"both {sum(paired(result,pairs))}/{len(pairs)}"
        print(stage,mode,name,f"{sum(flags)}/{len(flags)}",extra,"errors",sum(bool(x.error) for x in result[0]))
        if args.misses:
            for i,(ok,row) in enumerate(zip(flags,known() if stage=="known" else cases),1):
                if not ok:
                    print(" ",i,row[-1],row[-2])


if __name__=="__main__":
    main()
