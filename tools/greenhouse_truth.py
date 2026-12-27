"""Derive study annotations from the independent Mist fixture, without an intent model or its answers."""
from collections import Counter
from itertools import combinations
import json

from tools import greenhouse_check as check


def build():
    old, now = check.contacts(True), check.contacts(False)
    plan = check.expected_plan(now)
    reading = json.loads(check.READINGS.read_bytes())
    if reading["plan"] != plan["id"]:
        raise ValueError("Wrong log fingerprint")
    records = reading["results"]
    selected = plan["summary"]["selected"]
    exclusions = set(check.fixture.OPTIONS["skip"])
    face = plan["face"]
    pads = {}
    for key, point in now.items():
        wrong = point["face"] not in ("both", face)
        excluded = key in exclusions
        state = ("unassigned" if not point["net"] else
                 "hidden" if excluded or wrong else "accessible")
        pads[key] = dict(old=old[key]["net"], current=point["net"], surface=point["face"], access=state,
                         excluded=excluded, wrongFace=wrong, steps=[],
                         oldXY=[old[key]["x"], old[key]["y"]], newXY=[point["x"], point["y"]])
    facts, steps = {}, {}
    connected = {}
    for step in plan["steps"]:
        a, b, name = step["a"], step["b"], step["id"]
        for k in (a,b):
            pads[k]["steps"].append(name)
        def expected(mapping):
            one, two = mapping[a]["net"], mapping[b]["net"]
            if not one or not two:
                raise ValueError("A paired test needs two assigned pins")
            return "closed" if one == two else "open"
        prior, current = expected(old), expected(now)
        facts["design@" + name] = dict(keys=[a, b], prior=prior, current=current)
        value = records.get(name)
        outcome = ("blank" if value is None else "skipped" if value == "skip" else
                   "match" if value == current else "mismatch")
        steps[name] = dict(pads=[a,b], prior=prior, expected=current, actual=value,
                           outcome=outcome, supplemental=name.startswith("W"))
        if value == "closed":
            connected.setdefault(a,set()).add(b)
            connected.setdefault(b,set()).add(a)
    def path(a, b):
        seen, todo = set(), [a]
        while todo:
            here = todo.pop()
            if here == b:
                return True
            if here not in seen:
                seen.add(here)
                todo.extend(connected.get(here,()))
        return False
    contradicted = [n for n, step in steps.items() if step["actual"] == "open" and path(*step["pads"])]
    facts["consistency"] = bool(contradicted)
    groups = {k:[n for n, step in steps.items() if step["outcome"] == k]
              for k in ("match","mismatch","blank","skipped")}
    facts["progress"] = dict(total=len(steps), tested=len(groups["match"])+len(groups["mismatch"]),
                             matched=len(groups["match"]), skipped=groups["skipped"], blank=groups["blank"])
    accessible = [p for p in pads.values() if p["access"] == "accessible"]
    counts = Counter(p["current"] for p in accessible)
    facts["both"] = sum(p["surface"] == "both" for p in accessible)
    facts["saved"] = (sum(n*(n-1)//2 for n in counts.values()) -
                      sum(s["expected"]=="closed" and not s["supplemental"] for s in steps.values()))
    facts["unplanned"] = 0
    for a,b in combinations(sorted(selected),2):
        names = [name for name, step in steps.items() if {pads[k]["current"] for k in step["pads"]} == {a,b}]
        unreachable = [net for net in (a,b) if not counts[net]]
        state = "planned" if names else "unreachable" if unreachable else "unplanned"
        facts["unplanned"] += int(state=="unplanned")
        facts["pair@"+a+"@"+b] = dict(nets=[a,b], state=state, steps=names, unreachable=unreachable)
    for key, p in pads.items():
        ids = p["steps"]
        facts["visits@"+key] = dict(join=sum(i.startswith("P") and steps[i]["expected"]=="closed" for i in ids),
                                   isolate=sum(i.startswith("P") and steps[i]["expected"]=="open" for i in ids),
                                   extra=sum(i.startswith("W") for i in ids))
    if (contradicted!=["P005"] or groups["mismatch"]!=["P005","W001","W002"] or
            len(accessible)!=28 or len(pads)!=36 or facts["progress"]["tested"]!=21 or facts["saved"]!=20):
        raise ValueError("Changed greenhouse study reference")
    return dict(baseline="Mist-23", current="Mist-26", face=face, skip=sorted(exclusions),
                isolation=5, plan=plan["id"], pads=pads, steps=steps, facts=facts, contradicted=contradicted)
