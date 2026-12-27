"""Verify the 100 supplementary topic-only controls, independently of board or model calls."""
from __future__ import annotations
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def predict(source):
    sys.path.insert(0,str(source))
    from pinwitness import intent
    rows = []
    for text in json.load(sys.stdin):
        choice = intent.classify(text)
        rows.append([choice.topic,choice.reason,[list(v) for v in choice.scores]])
    print(json.dumps(rows,ensure_ascii=False))


def evaluate(source, questions):
    result = subprocess.run([sys.executable, "-B", "-I", "-X", "utf8", str(Path(__file__).resolve()),
                             "--predict", str(source.resolve())],input=json.dumps(questions),
                            text=True,encoding="utf8",capture_output=True,check=True,timeout=180)
    return json.loads(result.stdout)


def report(cases, answers):
    if len(answers)!=len(cases):
        raise ValueError("Missing responses")
    counts = Counter()
    for (goal,language,q),(answer,reason,ranking) in zip(cases,answers):
        if answer == goal:
            counts["correct"] += 1
            counts[language] += 1
            counts[goal] += 1
        elif goal == "other":
            counts["false_accept"] += 1
        elif answer == "other":
            counts["false_reject"] += 1
        else:
            counts["wrong_topic"] += 1
    return dict(sorted(counts.items()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--predict",type=Path,help=argparse.SUPPRESS)
    p.add_argument("--previous",type=Path,help="Optional frozen previous checkout")
    args = p.parse_args()
    if args.predict:
        return predict(args.predict)
    sys.path.insert(0, str(ROOT))
    from tools import contrast as t
    spec,_,_ = t.manifest()
    cases = t.load(t.DATA/"control.json")
    results = t.load(t.DATA/"control-scores.json")
    ids = [t.shape(q) for _,_,q in cases]
    seen = {t.shape(q) for q in t.base.seen_questions()}
    seen.update(t.shape(q) for _,_,q,_ in t.base.manifest()[1])
    if (len(set(ids))!=100 or set(ids)&seen or
            Counter((topic,lang) for topic,lang,_ in cases) !=
            {(t,l):10 for t in t.LABELS for l in ("zh","en")}):
        raise ValueError("Unexpected overlap or balance")
    for stage,source in (("previous",args.previous),("current",ROOT)):
        rows = results[stage]
        if source:
            if t.trial.sources(source,"full")!=spec[stage]["inputs"]:
                raise ValueError("Use the frozen source for "+stage)
            if rows != evaluate(source,[q for _,_,q in cases]):
                raise ValueError("Unreproducible choices for "+stage)
        where = "replayed" if source else "archive"
        print(stage,where,report(cases,rows))


if __name__=="__main__":
    main()
