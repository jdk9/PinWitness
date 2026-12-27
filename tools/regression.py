"""Regrade the original 10 and 20 questions. These are regression cases, never new trials."""
import argparse
from collections import Counter
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from tools import holdout, model_check, paired_verify

DATA = ROOT / "docs/evidence/regression"
RECORDS = "0b53f2b2491064e8896948467d6ab2779c5a4ba6eabc8f37a4b43abe8e586b86"
REPLAY = "66e08aa348dc4b83eef57961d390cf71ca61f4587c9ea7cdba5baa51cf29d441"


def check_records():
    table = DATA / "records.json"
    if model_check.sha(table) != RECORDS:
        raise ValueError("Original regression file list changed")
    items = json.loads(table.read_bytes())
    required = {f"{group}/{name}.json" for name in model_check.MODELS
                for group in ("hints","regression/ten","regression/twenty")}
    if set(items) != required or any(model_check.sha(DATA.parent/p) != d for p,d in items.items()):
        raise ValueError("An original answer or control run changed")


def archived():
    """v1.3 suggested labels and exact control prompts, captured before the next refit."""
    check_records()
    path = DATA / "replay.json"
    if model_check.sha(path) != REPLAY:
        raise ValueError("The 1.3 reproduction inputs changed")
    doc = json.loads(path.read_bytes())
    cases, _ = holdout.inputs()
    if (doc["inputs"]["questions.json"] != holdout.FROZEN or len(cases) != len(doc["prompts"])
            or len(doc["suggestions"]["ten"]) != len(model_check.CASES)
            or len(doc["suggestions"]["twenty"]) != len(cases)):
        raise ValueError("Wrong regression questions or count")
    for path, digest in doc["inputs"].items():
        # Keep verifying the original runner after adding historical source
        # checks to the live copy. The recorded digest remains unchanged.
        source = DATA / "model_check.py.txt" if path == "tools/model_check.py" else ROOT / path
        if path.startswith(("examples/", "tools/")) and model_check.sha(source) != digest:
            raise ValueError(f"A regression fixture changed: {path}")
    return doc


def check(folder=DATA):
    saved = archived() if folder.resolve() == DATA.resolve() else None
    cases, current = holdout.inputs(archived=False)
    if saved:
        current = saved["inputs"]
    _, historic = holdout.inputs()
    views = holdout.direct_views()
    tables = {}
    env = set()
    for key, records, old in (("twenty",cases,"holdout"), ("ten",model_check.CASES,"models")):
        tally = {}
        for model in model_check.MODELS:
            docs = [json.loads((path / (model+".json")).read_bytes())
                    for path in (DATA.parent / old,folder / key)]
            for doc, hashes in zip(docs, (historic, current)):
                if doc["runtime"] != paired_verify.RUNTIME:
                    raise ValueError(f"{model}: different runtime")
                env.add(tuple(doc[s] for s in ("system","machine","python")))
                expect = hashes.copy()
                if key == "ten":
                    del expect["questions.json"]
                hints = saved["suggestions"][key] if saved and hashes is current else None
                holdout.verify(model, doc, records, expect, views, suggestions=hints)
            counts = Counter()
            for i, (before,after) in enumerate(zip(*(d["results"] for d in docs))):
                a,b = before["passed"],after["passed"]
                counts.update(n=1,before=a,after=b,fixed=b and not a,lost=a and not b)
                lang, _, topic = records[i]
                for group in (lang,topic):
                    counts["before_"+group] += a
                    counts["after_"+group] += b
            tally[model] = counts
        total = Counter()
        for value in tally.values():
            total.update(value)
        tally["all"] = total
        tables[key] = tally
    if len(env) != 1:
        raise ValueError("Host or Python version changed")
    return tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder",type=Path,default=DATA)
    args = parser.parse_args()
    for label,counts in check(args.folder).items():
        print(label, "   n   old   new   fixed   lost")
        for name,c in counts.items():
            print(f"{name:8} {c['n']:3} {c['before']:4} {c['after']:5} {c['fixed']:6} {c['lost']:5}")
        print("New (ZH / EN)",counts["all"]["after_zh"],counts["all"]["after_en"])
    print("Verified records on known questions. No inference.")


if __name__ == "__main__":
    main()
