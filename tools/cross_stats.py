"""Inspect individual decisions or group totals after verifying the frozen first answers."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from tools import cross_run as suite, cross_verify as verify, transfer_verify as common


@dataclass(frozen=True)
class Answer:
    stage: str
    mode: str
    model: str
    number: int
    scene: str
    lang: str
    topic: str
    goal: str
    raw: str
    page: str
    ok: bool
    strict: bool
    fact: bool | None
    hint: str
    blocked: bool
    error: str

    @property
    def key(self):
        return self.model, self.number

    @property
    def group(self):
        return self.stage, self.mode, self.model


def decision(stage, mode, name, number, case, mark, record, ref, output, score, exact, extra):
    """Count labels from the pre-lookup trace even if a later pin lookup failed."""
    scene, lang, _, topic = case
    raw, hint = "", ""
    if "interruption" not in record:
        note, _ = common.trace(mode, name, record, ref, output)
        if note:
            raw = note["index"] if name == "index" else note["raw"].strip()
            if note["hint"] is not None:
                hint = note["index"]
    if score.passed and raw != topic:
        raise ValueError("A corrected label cannot be credited")
    if exact and not score.passed or extra is True and not exact:
        raise ValueError("Scoring levels are not nested")
    name_goal = mark["need"] or ("items" if mark["items"] else "")
    return Answer(stage, mode, name, number, scene, lang, topic, name_goal, raw,
                  score.selected, score.passed, exact, extra, hint, score.blocked,
                  record.get("interruption", score.error))


def read(folder=suite.DATA):
    cases, targets, results = verify.check(folder)
    controls = suite.known()
    rows = []
    for stage in suite.STAGES:
        root = folder/stage
        refs = json.loads((root/"references.json").read_bytes())
        tasks = controls if stage == "known" else cases
        marks = ([dict(items=[], need="") for _ in controls] if stage == "known" else targets)
        for mode in suite.MODES:
            for name in suite.names(stage, mode):
                info = json.loads((root/mode/(name+".json")).read_bytes())
                scores, strict, checks = results[stage, mode, name]
                for i, record in enumerate(info["runs"]):
                    out = info["responses"][record["sha256"]]
                    rows.append(decision(stage, mode, name, i+1, tasks[i], marks[i], record, refs[i],
                                         out, scores[i], strict[i], checks[i]))
    if len(rows) != len({(r.group, r.number) for r in rows}):
        raise ValueError("Repeated first answer")
    return rows


def summarize(rows):
    """Only observed traces count in hint-following and correction denominators."""
    counts = Counter()
    for r in rows:
        counts["n"] += 1
        counts["traced"] += bool(r.raw)
        counts["raw"] += r.raw == r.topic
        counts["ok"] += r.ok
        counts["strict"] += r.strict
        counts["errors"] += bool(r.error)
        counts["blocked"] += r.blocked
        counts["facts"] += r.fact is not None
        counts["found"] += r.fact is True
        if r.raw and r.hint:
            counts["suggestions"] += 1
            counts["adopted"] += r.raw == r.hint
            counts["wrong"] += r.hint != r.topic
            counts["recovered"] += r.hint != r.topic and r.raw == r.topic
    return counts


def paired(left, right):
    """Match the same question and weight exactly once. Never pair known and fresh rows."""
    def index(group):
        result = {}
        for row in group:
            key = (row.stage == "known", row.scene, row.lang, row.topic, row.key)
            if key in result:
                raise ValueError("Unspecified model, stage or mode")
            result[key] = row.strict
        return result

    a, b = index(left), index(right)
    if not a or a.keys() != b.keys():
        raise ValueError("Unmatched questions or weights")
    order = {(True, True):"both", (False, True):"improved",
             (True, False):"lost", (False, False):"neither"}
    return Counter(order[a[k], b[k]] for k in a)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--by", choices=["scene", "lang", "topic", "goal", "number", "model"])
    args = parser.parse_args()
    answers = read()
    print("First answers. A dash means no measured denominator.")
    def show(label, rows):
        def value(key, of="n"):
            return f"{counts[key]}/{counts[of]}" if counts[of] else "-"
        counts = summarize(rows)
        print(label, "raw", value("raw"), "page", value("ok"), "strict", value("strict"),
              "facts", value("found","facts"), "missing", counts["errors"], "guard", counts["blocked"],
              "follow", value("adopted","suggestions"), "corrected", value("recovered","wrong"))

    for stage in suite.STAGES:
        for mode in suite.MODES:
            selected = [r for r in answers if (r.stage,r.mode) == (stage,mode)]
            external = [r for r in selected if r.model != "index"]
            label = f"{stage} {mode}"
            if mode == "full":
                show(label+" index", [r for r in selected if r.model == "index"])
            show(label+" external", external)
            if stage == "known":
                show(label+" first-5 old-20",
                     [r for r in external if r.number > 10 and r.model in suite.run.MODELS])
            if args.by:
                for group in sorted({getattr(r,args.by) for r in external}):
                    show(label+" "+str(group or "unmarked"),
                         [r for r in external if getattr(r,args.by) == group])
    for mode in suite.MODES:
        common_five = [r for r in answers if r.model in suite.run.MODELS and r.mode == mode]
        before, after = ([r for r in common_five if r.stage == key] for key in ("previous","current"))
        show("current "+mode+" first-5", after)
        print(mode, "1.4 to 1.5", dict(paired(before, after)))
    latest = [r for r in answers if r.stage == "current" and r.model != "index"]
    print("plain to full", dict(paired([r for r in latest if r.mode == "plain"],
                                      [r for r in latest if r.mode == "full"])))


if __name__ == "__main__":
    main()
