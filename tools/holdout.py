"""Verify 1.1 archives or run the active CLI on the former 20-question holdout."""
from collections import Counter
import argparse
import json
from pathlib import Path
import subprocess
import sys

if __package__:
    from . import model_check as original
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import model_check as original

ROOT = original.ROOT
DATA = ROOT / "docs/evidence/holdout"
QUESTIONS = DATA / "questions.json"
FROZEN = "fb713f3b891858bc99917c86b8f0265b6606382664ff741f4f9f7e2ef1bfe10a"


def inputs(archived=True):
    cases = [tuple(row) for row in json.loads(QUESTIONS.read_bytes())]
    if (original.sha(QUESTIONS) != FROZEN or len({q for _, q, _ in cases}) != 20
            or {q for _, q, _ in cases} & {q for _, q, _ in original.CASES}
            or Counter((lang, kind) for lang, _, kind in cases)
            != {(lang, kind): 2 for lang, _, kind in original.CASES}):
        raise ValueError("Expected the frozen 20 new questions, two per language and topic")
    hashes = original.archive_inputs() if archived else {f: original.sha(ROOT / f) for f in original.FILES}
    return cases, {**hashes, "questions.json": FROZEN}


def direct_views():
    """Compute the complete answer for each topic without running a model."""
    views = {"other": (2, {"topic": "other", "evidence": None})}
    for topic in ("changes", "probes", "log", "coverage"):
        cmd = [sys.executable, "-B", "-X", "utf8", "-m", "pinwitness", "ask", original.B,
               "--base", original.A, "--log", original.LOG, "--topic", topic, "--json"]
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, check=True, timeout=30)
        views[topic] = (0, json.loads(result.stdout))
    return views


def current_options(views):
    """Provide fresh pin and step checks for a new run, independent of archived 1.3 outputs."""
    from pinwitness import analysis, native, lookup, query
    from pinwitness.__main__ import audit_readings
    from tools import paired_verify
    board = native.load(ROOT / original.B)
    base = analysis.freeze(native.load(ROOT / original.A))
    report = analysis.report(board,base,diagnose=True)
    log = json.loads((ROOT / original.LOG).read_bytes())
    audit = audit_readings(report["plan"],log,True)
    if audit != views["log"][1]["evidence"]:
        raise ValueError("The direct log differs from the supplied record")
    def options(question, selected):
        opts = dict(guide_fn=query.details,progress=lookup.progress(audit,log["results"]),
                    extras=paired_verify.current_extras(question,report,base,audit,log["results"]),
                    scope=lookup.coverage(report),access_groups=lookup.access_groups(report))
        if selected in ("probes","log"):
            subject = query.log_request(question) if selected=="log" else question
            ids = lookup.requested(subject, report, prior=base)
            if selected=="log" and query.list_kind(subject):
                opts.update(paired_verify.checked_list(query.list_kind(subject),report,audit,log["results"],ids))
            details = lookup.cards(report,ids,audit,log["results"])
            opts.update(details=details,joint=lookup.shared_contact(details))
        elif selected == "changes":
            keys = lookup.change_pads(question,report["pads"],base,report["name"],report["issues"])
            opts.update(pins=lookup.points(report,base,keys or ()),scoped_change=keys is not None)
        elif selected == "coverage":
            keys = lookup.mentioned(question,report["pads"],networks=True,prior=base,current=report["name"])
            opts.update(pins=lookup.points(report,base,keys))
            if selected == "coverage":
                opts["cover_pins"] = opts["pins"]
        return opts
    return options


def verify(name, doc, cases, hashes, views, *, suggestions=None):
    current = "pinwitness/intent.json" in hashes
    if current:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from pinwitness import intent, query
        from tools import paired_verify
        if suggestions is None:
            fresh = current_options(views)
    rows = doc["results"]
    if doc["inputs"] != hashes or doc["model"] != original.MODELS[name] or len(rows) != len(cases):
        raise ValueError(f"{name}: mismatched source, model or count")
    counts = Counter()
    for i, (case, row) in enumerate(zip(cases, rows), 1):
        lang, _, expected = case
        output = row.get("reply")
        if not isinstance(output, dict) or not isinstance(output.get("raw"), str):
            raise ValueError(f"{name} Q{i}: no model selection (exit {row.get('exit')})")
        reply = output.copy()
        chosen = reply.pop("raw").strip()
        if chosen not in views:
            raise ValueError(f"{name} Q{i}: invalid model selection (exit {row.get('exit')})")
        # Check the actual returned view even when the selection was wrong.
        selected = chosen
        if current:
            index = intent.classify(case[1]).topic if suggestions is None else suggestions[i-1]
            conflict = index != chosen
            if index == "other":
                selected = "other"
            if suggestions is None:
                result = paired_verify.verify_answer(f"{name} Q{i}", expected, dict(exit=row["exit"],error=None),
                    json.dumps(output), views, index, **fresh(case[1],selected))
                if result.passed is not row["passed"] or original.score(case,row) is not result.passed:
                    raise ValueError(f"{name} Q{i}: score mismatch")
                if result.passed:
                    counts.update([lang,expected,"total"])
                continue
            disagreement = dict(index=index, model=chosen) if conflict else None
            if reply.pop("disagreement", None) != disagreement:
                raise ValueError(f"{name} Q{i}: disagreement differs")
            expected_guide = None
            if selected != "other":
                expected_guide = paired_verify.archived_guide(query.details)(selected, views[selected][1]["evidence"])
                if selected == "log":
                    from pinwitness import lookup
                    recorded = json.loads((ROOT/original.LOG).read_bytes())["results"]
                    state = lookup.progress(views["log"][1]["evidence"], recorded)
                    if reply.pop("progress", None) != state:
                        raise ValueError(f"{name} Q{i}: different skipped or blank rows")
                    expected_guide.insert(0, lookup.describe_progress(state))
                if selected == "coverage":
                    from pinwitness import lookup
                    scope = dict(excluded=[], unreachable=[], regular=6, additional=[],
                                 planned=6, reachable=6, possible=6, missing=0, preview=[])
                    if reply.pop("scope", None) != scope:
                        raise ValueError(f"{name} Q{i}: different isolation coverage")
                    expected_guide.insert(0,lookup.describe_coverage(scope))
                if conflict:
                    expected_guide.insert(0, f"选题有分歧。模型选择 {chosen}，内置分类器建议 {index}。请核对主题。")
            if reply.pop("guide", None) != (expected_guide or None):
                raise ValueError(f"{name} Q{i}: guide differs")
        if views.get(selected) != (row["exit"], reply):
            raise ValueError(f"{name} Q{i}: answer differs from the selected evidence")
        passed = original.score(case, row)
        if row["passed"] is not passed or passed != (chosen == selected == expected):
            raise ValueError(f"{name} Q{i}: score mismatch")
        if passed:
            counts.update([lang, expected, "total"])
    return counts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--verify", action="store_true", help="No inference. Rebuild and rescore all archived answers")
    group.add_argument("--name", choices=original.MODELS, help="Rerun one model on all 20 questions")
    for arg in ("runner", "model", "out"):
        p.add_argument("--" + arg, type=Path)
    args = p.parse_args()
    cases, hashes = inputs(args.verify)
    views = direct_views()
    if args.verify:
        if any((args.runner, args.model, args.out)):
            p.error("--verify takes no model or output arguments")
        overall = Counter()
        for name in original.MODELS:
            doc = json.loads((DATA / f"{name}.json").read_bytes())
            counts = verify(name, doc, cases, hashes, views)
            print(f"{name}  ZH {counts['zh']}/10  EN {counts['en']}/10  {counts['total']}/20")
            overall.update(counts)
        print("Verified archived runs. No inference.", dict(overall))
        return 0
    if not (args.runner and args.runner.name in ("llama-completion", "llama-completion.exe")
            and args.model and args.out and args.out.suffix == ".json" and not args.out.exists()):
        p.error("Specify --runner llama-completion, --model GGUF and a new --out *.json")
    # Only switch the question set for this explicit run.
    previous = original.CASES
    try:
        original.CASES = cases
        doc = original.evaluate(args.name, hashes, args.runner.absolute(), args.model.absolute())
    finally:
        original.CASES = previous
    with args.out.open("x", encoding="utf8", newline="\n") as out:
        json.dump(doc, out, ensure_ascii=False, indent=2)
        out.write("\n")
    counts = verify(args.name, doc, cases, hashes, views)
    print(args.name, counts["total"], "/", len(cases))
    return 0 if counts["total"] == len(cases) else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc))
