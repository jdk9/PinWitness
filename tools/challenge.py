"""Run one model on both scenarios, or verify the two-version records without inference."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from tools import paired_run as run, paired_verify as verify, model_check as fixtures, holdout
from pinwitness import intent, lookup, query, analysis, native
from pinwitness.__main__ import audit_readings

DATA = ROOT / "docs/evidence/challenge"
RECORDS = "3d2d0d40c39cf263e1cc062cb3f219bb0a6ca7fd2e81cfba78792c6f35ad3f6e"
SUGGESTIONS = "86db5ceea1f9d2c6b4600464e69eb359624b4a35122ed64376238fffee743468"
RETURN_LOG = "examples/simulated-return.json"
FORWARD = (run.B, "--base", run.A, "--log", run.LOG)
RETURN = (run.A, "--base", run.B, "--net", "SDA", "--net", "SCL", "--skip", "J1.3",
          "--face", "bottom", "--log", str(ROOT / RETURN_LOG))
BOARDS = {"forward": FORWARD, "return": RETURN}
PLAN = "bd2c23d890e400cb58c82ac87a47c5e882c0c84ecba81fff0310170b305550b5"


def sources(root, version):
    files = run.sources(root, version)
    if version == "after":
        files["pinwitness/lookup.py"] = run.digest(root/"pinwitness/lookup.py")
    return files


def inputs():
    manifest = json.loads((DATA/"manifest.json").read_bytes())
    path = DATA/"questions.json"
    if (run.digest(path) != manifest["questions"] or run.digest(ROOT/"tools/models.json") != manifest["models"]
            or run.digest(ROOT/RETURN_LOG) != manifest["return_log"]
            or manifest["before"] != run.questions()[0]["before"]):
        raise ValueError("Wrong cases, engine, models or second log")
    cases = json.loads(path.read_bytes())
    required = {(s, lang, t): 5 for s in BOARDS for lang in ("zh", "en") for t in run.LABELS}
    seen = {verify.normalized(q) for q, _, _ in intent.samples()}
    for group in (holdout.inputs()[0], fixtures.CASES, run.questions()[1]):
        seen.update(verify.normalized(q) for _, q, _ in group)
    fresh = {verify.normalized(intent.validate(q)) for _, _, q, _ in cases}
    if (len(cases) != 100 or len(fresh) != 100 or seen & fresh
            or Counter((s, lang, t) for s, lang, _, t in cases) != required):
        raise ValueError("Expected distinct, balanced questions without reuse")
    return manifest, cases


def valid_return(topic, code, reply):
    """Independent expectations for a replacement A board with B as the baseline."""
    if topic == "other":
        return fixtures.valid(topic, code, reply)
    if (code or reply["topic"] != topic or reply["raw"].strip() != topic
            or reply["plan"] != PLAN or reply["status"] != "blocked"):
        return False
    e = reply["evidence"]
    if topic == "changes":
        return [(x["kind"], x["key"], x["old"]["net"], x["new"]["net"],
                 x["old"]["evidence"]["mapping"], x["new"]["evidence"]["mapping"]) for x in e] == [
            ("swap","J5.3","SCL","SDA",249,249), ("swap","J5.4","SDA","SCL",250,250)]
    if topic == "probes":
        return e == {"J5.3": dict(anchors=["J4.3","J4.4"], current="P007", previous="W001", nets=["SDA","SCL"]),
                     "J5.4": dict(anchors=["J4.4","J4.3"], current="P004", previous="W002", nets=["SCL","SDA"])}
    if topic == "coverage":
        return e == dict(total=20, accessible=9, hidden=["J1.3"], unassigned=0, selected=["SCL","SDA"], singles=[],
                         joins=7, naive=16, isolate=1, possible=1, totalNets=4, extra=2)
    if topic == "log":
        return e == dict(status="failed", tested=6, pending=["P002","P003","P005","P006"], failed=["W001"],
                         mismatches=[dict(id="W001", a="J4.4", b="J5.3", expected="open", recorded="closed")],
                         conflicts=dict(open=["W002"], path=["P007","W001","P004"]))
    return False


def reference(scenario):
    """Rebuild full topic views, every step, and the log from the actual source files."""
    context = BOARDS[scenario]
    valid = fixtures.valid if scenario == "forward" else valid_return
    current, old = (native.load(ROOT/context[i]) for i in (0, 2))
    options = {} if scenario == "forward" else dict(face="bottom", nets=["SDA","SCL"], skip=["J1.3"])
    report = analysis.report(current, analysis.freeze(old), diagnose=True, **options)
    data = json.loads((ROOT/context[-1]).read_bytes())
    readings = audit_readings(report["plan"], data, True)
    steps = report["plan"]["steps"]
    cards = lookup.cards(report, [s["id"] for s in steps], readings, data["results"])
    indexed = {}
    for card, step in zip(cards, steps):
        n = step["id"]
        event = data["results"].get(n)
        kind = ("pending" if event is None else "skip" if event == "skip" else
                "mismatch" if n in readings["failed"] else "match")
        pins = [dict(key=step[k], net=current.pads[step[k]].net, source=current.source,
                     line=current.pads[step[k]].evidence["mapping"]) for k in ("a", "b")]
        conflict = scenario == "return" and n in {"W002","P007","P004","W001"}
        if (card != dict(id=n, pins=pins, recorded=event, result=kind, conflict=conflict,
                         expected="closed" if pins[0]["net"] == pins[1]["net"] else "open")):
            raise ValueError("Unexpected step evidence: " + n)
        indexed[n] = card
    if len(indexed) != (24 if scenario == "forward" else 10):
        raise ValueError("Incomplete plan")
    views = {"other": (2, dict(topic="other", evidence=None))}
    for topic in query.TOPICS:
        cmd = [sys.executable, "-B", "-X", "utf8", "-m", "pinwitness", "ask", *context,
               "--topic", topic, "--json"]
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=30, check=True)
        reply = json.loads(result.stdout)
        if not valid(topic, 0, dict(reply, raw=topic)) or reply["board"] != current.digest:
            raise ValueError(f"Fixture changed: {scenario} {topic}")
        views[topic] = (0, reply)
    return report, views, indexed, valid


def contexts(cases):
    src = {s: reference(s) for s in BOARDS}
    out = []
    for scenario, _, q, _ in cases:
        report, views, indexed, valid = src[scenario]
        # An unknown ID/pair can only produce an execution failure in a lookup topic.
        try:
            ids = lookup.requested(q, report, aliases=False)
            detail = [indexed[n] for n in ids]
        except (native.BoardError, KeyError):
            detail = None
        out.append((views, dict(guide_fn=query.details, validate=valid, details=detail)))
    return out


def check(folder=DATA):
    manifest, cases = inputs()
    if (run.digest(DATA/"records.json") != RECORDS or
            run.digest(DATA/"suggestions.json") != SUGGESTIONS):
        raise ValueError("Historical record index changed")
    records = json.loads((DATA/"records.json").read_bytes())
    names = {f"{v}-{m}.json" for v in run.VERSIONS for m in run.MODELS} | {"after-index.json","manifest.json"}
    if set(records) != names or any(run.digest(DATA/f) != sha for f,sha in records.items()):
        raise ValueError("Changed first-run archive")
    refs = contexts(cases)
    triples = [(lang, q, expected) for _, lang, q, expected in cases]
    # Two lookups had no stdout. Keep the frozen classifier suggestions for
    # those as well, without awarding a point for a missing response.
    local = json.loads((DATA/"suggestions.json").read_bytes())
    if len(local) != len(cases) or set(local)-set(run.LABELS):
        raise ValueError("Missing second-round suggestions")
    if (sources(ROOT, "after") == manifest["after"]["inputs"] and
            local != [intent.classify(q).topic for _,q,_ in triples]):
        raise ValueError("Classifier suggestions differ")
    environment, times = set(), {}
    def read(version, name):
        key = f"{version}-{name}"
        doc = json.loads((folder/f"{key}.json").read_bytes())
        environment.add(tuple(doc[k] for k in ("system","python","machine")))
        times[key] = [row["elapsed_ms"] for row in doc["runs"]]
        if any(not math.isfinite(x) or x < 0 for x in times[key]):
            raise ValueError("Invalid measurement duration")
        rows = verify.verify_document(name, version, doc, manifest, triples, None, local, refs)
        for (_, options), row in zip(refs, rows):
            if version == "after" and row.selected in ("log", "probes") and options["details"] is None:
                raise ValueError("Returned an unrelated answer for an unresolved reference")
        return rows
    index = read("after","index")
    paired = {name: list(zip(read("before",name), read("after",name))) for name in run.MODELS}
    if len(environment) != 1:
        raise ValueError("Mixed hosts or Python versions")
    return cases, index, paired, times, refs


def scores(cases, paired):
    totals = verify.aggregate([tuple(q[1:]) for q in cases], paired)
    for scenario in BOARDS:
        ix = [i for i, row in enumerate(cases) if row[0] == scenario]
        totals[scenario] = verify.aggregate([tuple(cases[i][1:]) for i in ix],
                                           {k:[rows[i] for i in ix] for k,rows in paired.items()})["all"]
    return totals


def show(folder, misses):
    cases, index, paired, times, refs = check(folder)
    groups = scores(cases, paired)
    print("Built-in", sum(r.passed for r in index), "/", len(cases))
    print("Group        N   before   after  fixed  lost  both  neither  errors(old/new)  guard")
    for label,g in groups.items():
        print(f"{label:10} {g['n']:3}     {g['before']:3}    {g['after']:3}    {g['fixed']:3}   {g['lost']:3}"
              f"   {g['both']:3}     {g['neither']:4}         {g['before_error']}/{g['after_error']}"
              f"        {g['blocked']:3}")
    ix = [i for i,x in enumerate(cases) if x[3] in ("log","probes") and refs[i][1]["details"]]
    print("Explicit lookups", sum(index[i].passed for i in ix), "/", len(ix), "built-in,",
          sum(rows[i][1].passed for i in ix for rows in paired.values()), "/", len(ix)*len(paired), "external")
    print("Median elapsed ms (includes process startup)", {k:round(median(v),1) for k,v in times.items()})
    if misses:
        for i, (s, lang, q, target) in enumerate(cases):
            choices = {"index": index[i], **{k:v[i][1] for k,v in paired.items()}}
            bad = {k:x.error or x.raw+("→"+x.selected if x.blocked else "") for k,x in choices.items() if not x.passed}
            if bad:
                print(i+1,s,lang,target,q,bad)
    print("Complete board and log evidence verified offline. No GGUF inference.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--name", choices=[*run.MODELS, "index"])
    p.add_argument("--version", choices=run.VERSIONS)
    p.add_argument("--source", type=Path, default=ROOT)
    p.add_argument("--model", type=Path)
    p.add_argument("--runner", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--folder", type=Path, default=DATA)
    p.add_argument("--misses", action="store_true")
    args = p.parse_args()
    if args.verify:
        if args.version or args.model or args.runner or args.out:
            p.error("Verification takes no model, version or output")
        show(args.folder, args.misses)
        return
    if not args.version or not args.out or args.out.exists() or args.out.suffix != ".json":
        p.error("Specify --version and a fresh --out JSON path")
    manifest, cases = inputs()
    root = args.source.resolve()
    if sources(root, args.version) != manifest[args.version]["inputs"]:
        p.error("Wrong source snapshot")
    requests = [(BOARDS[scenario], q) for scenario, _, q, _ in cases]
    run.capture(root, args.version, args.name, args.runner and args.runner.absolute(),
                args.model and args.model.absolute(), args.out, manifest, requests, timed=True)


if __name__ == "__main__":
    main()
