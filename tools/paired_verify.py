"""Rescore the paired experiment against freshly computed board evidence, offline."""
import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))
from tools import paired_run as run, model_check as fixtures, holdout
from pinwitness import intent, query

MANIFEST = "102ddc1eaf6404abf214d13ea6c8e7345ce8d9acf6869c55eada1fd17b947519"
ARCHIVE = "a5e0682245f1fbbac29ebe935a536a3f305e3a570dd5b761d1c53461e15a8449"
RUNTIME = "version: 1.2.0-dev (build 13723, commit a08d6ab72)"

# Keep exact wording checks for the old snapshots, including the erroneous
# suggestion about an unfinished plan. Current reports use a neutral reminder.
OLD_GUIDE_COMMITS = {
    "69825ca6f6f5b8dcd1f3b6a31155ad25aeff7696",
    "1f92c433bb6bde916c4a65bc1148786817116d04",
    "26a282d700e3a23ca5182256ed9166589e0aadcb",
    "6dfc30df52ef85796e438e4d1bb1219339bc0326",
}


def archived_guide(fn):
    def frozen(topic, evidence):
        lines = fn(topic, evidence)
        if topic == "coverage":
            lines[0] = "计划步数含未测项目。要看还剩哪些，请用 --topic log 和同计划的 --log 文件。"
        return lines
    return frozen


@dataclass(frozen=True)
class Result:
    raw: str
    selected: str
    passed: bool
    error: str = ""

    @property
    def blocked(self):
        return not self.error and self.selected != self.raw


def normalized(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def inputs():
    if run.digest(run.DATA / "manifest.json") != MANIFEST:
        raise ValueError("Frozen manifest changed")
    manifest, cases = run.questions()
    old = fixtures.archive_inputs()
    for f, h in manifest["before"]["inputs"].items():
        if ((f in old and old[f] != h) or (f.startswith("examples/") and run.digest(ROOT/f) != h)
                or (f.startswith("pinwitness/") and f not in old)):
            raise ValueError("Unexpected baseline file " + f)
    seen = {normalized(s) for s, _, _ in intent.samples()}
    seen.update(normalized(q) for _, q, _ in fixtures.CASES + holdout.inputs()[0])
    unique = {normalized(q) for _, q, _ in cases}
    if len(unique) != len(cases) or seen.intersection(unique):
        raise ValueError("Duplicate question or overlap with training or earlier runs")
    return manifest, cases


def current_extras(question, report, base, audit, recorded, binding=None):
    """Compare complete structured summaries only for programs that produce them."""
    def expected(topic, rows, pins):
        extra = query.supplement(question if binding is None else None, topic, report, audit, recorded, base,
                                 rows if topic in ("probes","log") and rows else [],
                                 pins if topic in ("coverage","changes") else None)
        if binding is not None and topic == "coverage":
            from pinwitness import lookup
            if binding["isolation"]:
                pair = lookup.isolation_pair(extra["workload"],*binding["isolation"])
                extra["netPair"] = pair
                extra["summary"].insert(0,lookup.pair_text(pair))
            elif binding["warning"]:
                extra["pairWarning"] = binding["warning"]
                extra["summary"].insert(0,binding["warning"])
        return extra
    return expected


def checked_list(kind, report, audit, recorded, within=None):
    """Recompute a filtered list directly from step kinds and the original record."""
    from pinwitness import lookup
    # The verifier sees only the recorded cell and the join/isolation
    # requirement. Do not reuse the application's result filter.
    raw = {"open": ("open", None), "closed": ("closed", None),
           "openMismatch": ("open", "mismatch"), "closedMismatch": ("closed", "mismatch"),
           "openMatch": ("open", "match"), "closedMatch": ("closed", "match")}
    if kind not in raw and kind not in (
            "mismatch","skip","pending","match","measured","notSkipped","notBlank","notMismatch",
            "notMatch","unmeasured","notOpen","notClosed"):
        raise ValueError("Unsupported list type")
    matches = []
    for step in report["plan"]["steps"]:
        key = step["id"]
        actual = recorded.get(key)
        if key not in recorded:
            state = "pending"
        elif actual == "skip":
            state = "skip"
        elif actual in ("closed","open"):
            state = "match" if (step["kind"]=="join") == (actual=="closed") else "mismatch"
        else:
            raise ValueError("Invalid original log")
        if (state == kind or (kind=="measured" and state in ("match","mismatch"))
                or (kind=="notSkipped" and state!="skip") or (kind=="notBlank" and state!="pending")
                or (kind=="notMismatch" and state!="mismatch")
                or (kind=="notMatch" and state!="match")
                or (kind=="unmeasured" and state in ("skip","pending"))
                or (kind=="notOpen" and actual!="open") or (kind=="notClosed" and actual!="closed")
                or (kind in raw and actual==raw[kind][0] and raw[kind][1] in (None,state))):
            matches.append(key)
    selection = dict(state=kind,count=len(matches),label=query.LOG_LABELS[kind])
    if within:
        allowed = {s["id"] for s in report["plan"]["steps"]}
        if len(within)!=len(set(within)) or not set(within) <= allowed:
            raise ValueError("Unknown or repeated member of a scoped request")
        keep = set(matches)
        matches = [key for key in within if key in keep]
        selection.update(within=list(within),count=len(matches))
    return dict(log_details=lookup.cards(report,matches,audit,recorded),list_filter=selection)


def augment(cases, contexts, boards, world, bindings=None):
    """Add current-version checks without changing any archived grading inputs."""
    from pinwitness import native,analysis,lookup
    from pinwitness.__main__ import audit_readings
    if len(cases) != len(contexts):
        raise ValueError("Missing question evidence")
    cache, result = {}, []
    for (scene,_,question,_), (view,options) in zip(cases,contexts):
        if scene not in cache:
            args = boards[scene]
            report = world[scene][1]
            base = analysis.freeze(native.load(ROOT/args[2]))
            log = json.loads((ROOT/args[-1]).read_bytes())
            audit = audit_readings(report["plan"],log,True)
            cache[scene] = report,base,audit,log["results"]
        report,base,_,_ = cache[scene]
        binding = None if bindings is None else bindings[len(result)]
        extra = dict(options, extras=current_extras(question,*cache[scene],binding=binding))
        if binding is not None and "logSteps" in binding:
            if "scopedChange" in binding:
                if (type(binding["scopedChange"]) is not bool
                        or not isinstance(binding["changePins"],list)
                        or (not binding["scopedChange"] and binding["changePins"])):
                    raise ValueError("Inconsistent scope for a revision comparison")
                extra["scoped_change"] = binding["scopedChange"]
            _,_,audit,recorded = cache[scene]
            ids,kind = binding["logSteps"],binding["listKind"]
            if ids is not None and (not isinstance(ids,list) or len(ids)!=len(set(ids))):
                raise ValueError("Invalid log row selection")
            if kind is not None:
                if ids is None or (ids and binding.get("scopedFilter") is not True):
                    raise ValueError("Invalid scope for filtered readings")
                extra.update(checked_list(kind,report,audit,recorded,ids))
            else:
                # [] is a valid whole-log request. None means the named row
                # could not be resolved, even if the probe locator succeeded.
                extra["log_details"] = None if ids is None else [world[scene][3][i] for i in ids]
            if binding["pairedLabels"]:
                if len(binding["changePins"])!=2:
                    raise ValueError("Require a unique pair of complementary net labels")
                extra["candidate_note"] = lookup.DIRECTION_LIMIT
        try:
            keys = (lookup.unplanned_design(question,report,base) if binding is None else binding["drawing"])
        except native.BoardError:
            keys = []
        if keys:
            drawing = query.design_answer(report,base,keys,unplanned=True)
            # Recompute membership from the fixture's physical pin table. A
            # missing or unnamed endpoint cannot imply either continuity state.
            pins = world[scene][2]
            for side in ("prior","current"):
                points = [pins[k][side] for k in keys]
                nets = [p and p["net"] for p in points]
                wanted = None if not all(nets) else "closed" if nets[0]==nets[1] else "open"
                group = drawing["evidence"][side]
                if group["pins"]!=points or group["expected"]!=wanted:
                    raise ValueError("Unplanned pair differs from the design evidence")
            extra["drawing"] = drawing
        result.append((view,extra))
    return result


def verify_answer(who, expected, row, output, views, local=None, builtin=False, *,
                  validate=fixtures.valid, guide_fn=query.guide, details=None, progress=None, pins=(), scope=None,
                  cover_pins=(), joint=None, access_groups=None, extras=None, drawing=None,
                  log_details=None, list_filter=None, candidate_note=None, scoped_change=False):
    """Grade the literal selection. Never credit a wrong raw answer caught by the guard."""
    error = row["error"]
    if error:
        if error not in ("timeout", "no output", "invalid json", "missing topic"):
            raise ValueError(f"{who}: unknown error")
        if error == "timeout" and (row["exit"] != -1 or output):
            raise ValueError(f"{who}: inconsistent timeout")
        if error == "no output" and output.strip():
            raise ValueError(f"{who}: nonempty output")
        if error in ("invalid json", "missing topic"):
            try:
                bad = json.loads(output)
            except ValueError:
                if error != "invalid json":
                    raise
            else:
                if error != "missing topic" or (isinstance(bad, dict) and isinstance(bad.get("topic"), str)):
                    raise ValueError(f"{who}: spurious error")
        return Result("", "", False, error)
    answer = json.loads(output)
    reply = answer.copy()
    chosen = reply["topic"] if builtin else reply.pop("raw").strip()
    if chosen not in views or (builtin and local is not None and chosen != local):
        raise ValueError(f"{who}: unknown or inconsistent selection")
    selected = "other" if local == "other" else chosen
    if drawing is not None and local==chosen=="probes":
        if row["exit"]!=0 or reply!=drawing or "recorded" in reply["evidence"]:
            raise ValueError(f"{who}: changed design or invented reading for an unscheduled pair")
        return Result(chosen,selected,expected==chosen)
    if local is not None or builtin:
        conflict = local is not None and chosen != local
        if conflict and reply.pop("disagreement", None) != dict(index=local, model=chosen):
            raise ValueError(f"{who}: incorrect disagreement")
        if selected != "other":
            guide = guide_fn(selected, views[selected][1]["evidence"])
            if selected=="log" and log_details is not None:
                details = log_details
            if progress is not None and selected == "log":
                from pinwitness import lookup
                if reply.pop("progress", None) != progress:
                    raise ValueError(f"{who}: wrong progress or blanks")
                guide.insert(0,lookup.describe_progress(progress))
            if scope is not None and selected == "coverage":
                from pinwitness import lookup
                if reply.pop("scope", None) != scope:
                    raise ValueError(f"{who}: wrong isolation scope or missing pairs")
                guide.insert(0,lookup.describe_coverage(scope))
                if access_groups is not None:
                    if reply.pop("accessGroups",None)!=access_groups:
                        raise ValueError(f"{who}: wrong exclusion reasons")
                    guide = lookup.describe_access(access_groups) + guide
            if selected == "coverage" and (cover_pins or (extras is not None and cover_pins is not None)):
                pins = cover_pins
            if extras is not None:
                for key,value in extras(selected,details,pins).items():
                    if key not in reply or reply.pop(key) != value:
                        raise ValueError(f"{who}: changed or missing {key}")
            if selected in ("changes", "coverage") and (pins or (selected=="changes" and scoped_change)):
                from pinwitness import lookup
                if pins is None or reply.pop("pins", None) != pins:
                    raise ValueError(f"{who}: wrong old or new pin facts")
                guide = [*map(lookup.describe_point,pins), *guide]
            if details and selected in ("probes", "log"):
                if reply.pop("detail", None) != details:
                    raise ValueError(f"{who}: wrong point pair or reading")
                from pinwitness import lookup
                if joint is not None and selected=="probes":
                    if reply.pop("joint",None)!=joint:
                        raise ValueError(f"{who}: wrong shared contact")
                    guide.insert(0,lookup.describe_shared(joint))
                guide = [lookup.LIMIT, *map(lookup.describe, details), *guide]
            if selected=="log" and list_filter is not None:
                if reply.pop("logFilter",None) != list_filter:
                    raise ValueError(f"{who}: incorrect list type or count")
                within = list_filter.get("within")
                where = f"指定的 {len(within)} 步中" if within else "整份记录中"
                guide.insert(0, f"{where}{list_filter['label']}的有 {list_filter['count']} 步。")
            if selected=="changes" and candidate_note is not None:
                if reply.pop("candidateNote",None) != candidate_note:
                    raise ValueError(f"{who}: missing qualifications for a pair of net labels")
                guide.insert(0,candidate_note)
            if conflict:
                guide.insert(0, f"选题有分歧。模型选择 {chosen}，内置分类器建议 {local}。请核对主题。")
            if guide and reply.pop("guide", None) != guide:
                raise ValueError(f"{who}: incorrect guidance")
    if (row["exit"], reply) != views[selected]:
        raise ValueError(f"{who}: exit code or full evidence differs from direct lookup")
    # The reference validator checks pin mappings, log values and plan independently.
    checked = dict(answer, raw=chosen) if builtin else answer
    passed = validate(expected, row["exit"], checked)
    if passed != (chosen == selected == expected):
        raise ValueError(f"{who}: label and evidence disagree")
    return Result(chosen, selected, passed)


def verify_document(name, version, doc, manifest, cases, views, local, contexts=None, *, models=None):
    who = f"{version}-{name}"
    rows, outputs = doc["runs"], doc["responses"]
    builtin = name == "index"
    models = run.MODELS if models is None else models
    if (name not in models and not builtin or builtin and version != "after"
            or doc["model"] != models.get(name) or doc["questions"] != manifest["questions"]
            or doc["commit"] != manifest[version]["commit"] or len(rows) != len(cases)
            or doc["runtime"] != (None if builtin else RUNTIME)
            or [r["id"] for r in rows] != list(range(1, len(cases)+1))
            or set(outputs) != {r["sha256"] for r in rows}):
        raise ValueError(f"{who}: wrong model, runtime, source, questions or run order")
    for key, value in outputs.items():
        if hashlib.sha256(value.encode("utf-8")).hexdigest() != key:
            raise ValueError(f"{who}: changed CLI output")
    results = []
    for i, (row, (_, _, expected)) in enumerate(zip(rows, cases)):
        index = local[i] if version == "after" and local else None
        ref, options = contexts[i] if contexts else (views, {})
        if version == "after" and doc["commit"] in OLD_GUIDE_COMMITS:
            options = dict(options, guide_fn=archived_guide(options.get("guide_fn", query.guide)))
        results.append(verify_answer(f"{who} Q{i+1}", expected, row, outputs[row["sha256"]],
                                     ref, index, builtin, **options))
    return results


def check(folder=run.DATA):
    manifest, cases = inputs()
    views = holdout.direct_views()
    environment = set()
    def read(version, name, local):
        doc = json.loads((folder / f"{version}-{name}.json").read_bytes())
        environment.add(tuple(doc[k] for k in ("python", "system", "machine")))
        return verify_document(name, version, doc, manifest, cases, views, local)

    # The release can evolve. Historical scores stay tied to the exact first run.
    baseline = run.DATA / "records.json"
    if run.digest(baseline) != ARCHIVE:
        raise ValueError("Historical record list changed")
    for relative, sha in json.loads(baseline.read_bytes()).items():
        if run.digest(run.DATA / relative) != sha:
            raise ValueError("Historical record changed: " + relative)
    same_engine = run.sources(ROOT, "after") == manifest["after"]["inputs"]
    local = [intent.classify(q).topic for _, q, _ in cases] if same_engine else None
    index = read("after", "index", local)
    if any(item.error for item in index):
        raise ValueError("Missing built-in choices")
    if not same_engine:
        # Validate an independent repeat against the frozen built-in responses.
        saved = json.loads((run.DATA / "after-index.json").read_bytes())
        local = [r.raw for r in verify_document("index", "after", saved, manifest, cases, views, None)]
        if [r.raw for r in index] != local:
            raise ValueError("Unexpected built-in choices for the historical engine")
    paired = {name: list(zip(read("before", name, None), read("after", name, local)))
              for name in run.MODELS}
    if len(environment) != 1:
        raise ValueError("Different hosts or Python versions")
    return cases, index, paired


def aggregate(cases, paired):
    """A paired row is one model on one question, never a new independent question."""
    groups = {"all": Counter(), **{t: Counter() for t in (*paired, "zh", "en", *run.LABELS)}}
    for name, pairs in paired.items():
        if len(pairs) != len(cases):
            raise ValueError("Incomplete paired records")
        for (lang, _, goal), (a, b) in zip(cases, pairs):
            transition = { (False, False): "neither", (False, True): "fixed",
                           (True, False): "lost", (True, True): "both"}[a.passed, b.passed]
            for g in ("all", name, lang, goal):
                tally = groups[g]
                tally.update(["n", transition])
                for stage, item in (("before", a), ("after", b)):
                    tally[stage] += item.passed
                    tally[stage + "_error"] += bool(item.error)
                    tally[stage + "_overreach"] += goal == "other" and item.selected not in ("", "other")
                    tally[stage + "_refused"] += goal != "other" and item.selected == "other"
                tally["blocked"] += b.blocked
    return groups


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=run.DATA, help="Record directory for an independent repeat")
    p.add_argument("--misses", action="store_true")
    args = p.parse_args()
    cases, index, paired = check(args.folder)
    print("Built-in", sum(i.passed for i in index), "/", len(cases))
    print("             N  old  new  fixed  lost  both  neither  errors(old/new)  guard")
    for k, t in aggregate(cases, paired).items():
        print(f"{k:10} {t['n']:3}  {t['before']:3}  {t['after']:3}   {t['fixed']:3}   {t['lost']:3}"
              f"  {t['both']:4}    {t['neither']:4}        {t['before_error']}/{t['after_error']}"
              f"         {t['blocked']:3}")
    if args.misses:
        for i, (lang, question, goal) in enumerate(cases):
            selections = {"index": index[i], **{k: v[i][1] for k, v in paired.items()}}
            misses = {k: x.error or (x.raw + ("→" + x.selected if x.blocked else ""))
                      for k, x in selections.items() if not x.passed}
            if misses:
                print(i + 1, lang, goal, question, misses)
    print("Compared complete evidence to the sample boards and log. No external model was run.")


if __name__ == "__main__":
    main()
