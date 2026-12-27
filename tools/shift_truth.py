"""Reconstruct seven plans from the checked pin maps. No question is used here."""
import json
from pathlib import Path

from pinwitness import native
from tools import cross_verify, greenhouse_check as mist, greenhouse_scene, greenhouse_truth, practical

ROOT = Path(__file__).resolve().parents[1]
BOARDS = {**practical.BOARDS, "mist":greenhouse_scene.arguments()}


def arguments():
    result = {}
    for scene, args in BOARDS.items():
        result[scene] = [Path(a).relative_to(ROOT).as_posix() if Path(a).is_absolute() else a for a in args]
    return result


def load(file):
    return json.loads(file.read_bytes())


def contact(doc, key):
    p = doc.pads[key]
    return dict(net=p.net, source=doc.source, line=p.evidence["mapping"])


def assemble():
    """Recheck the six hand-audited scenes and the separately constructed seventh one."""
    world = practical.fixtures()
    mist.verify()
    extra = greenhouse_truth.build()
    out = {}
    for scene, args in arguments().items():
        current, base = [native.load(ROOT / args[i]) for i in (0,2)]
        if scene == "mist":
            plan, pads, steps, facts = [extra[k] for k in ("plan","pads","steps","facts")]
        else:
            _, report, _, cards, _, _ = world[0][scene]
            plan = report["plan"]["id"]
            pads = {k:dict(old=p["prior"]["net"], current=p["current"]["net"], surface=p["onFace"],
                           access=p["access"], excluded=p["excluded"], wrongFace=p["wrongFace"], steps=p["steps"])
                    for k,p in world[1][scene].items()}
            facts = cross_verify.facts(scene, world)
            steps = {k:dict(pads=[p["key"] for p in v["pins"]], prior=facts["design@"+k]["prior"],
                            expected=v["expected"], actual=v["recorded"], outcome=v["result"],
                            supplemental=k.startswith("W")) for k,v in cards.items()}
        trace = {k:dict(prior=contact(base,k), current=contact(current,k)) for k in pads}
        for k, row in pads.items():
            if (trace[k]["prior"]["net"]!=row["old"] or trace[k]["current"]["net"]!=row["current"]
                    or sorted(row["steps"])!=sorted(n for n,s in steps.items() if k in s["pads"])):
                raise ValueError("Inconsistent native mapping "+scene+" "+k)
        log = load(ROOT / args[-1])
        if log["plan"] != plan or not set(log["results"])<=set(steps):
            raise ValueError("Inconsistent reading sheet "+scene)
        for k, row in steps.items():
            a,b = row["pads"]
            actual = log["results"].get(k)
            closed = pads[a]["current"] == pads[b]["current"]
            result = ("pending" if actual is None else "skip" if actual=="skip" else
                      "match" if actual==row["expected"] else "mismatch")
            if (row["expected"]!=("closed" if closed else "open") or actual!=row["actual"] or
                    {"blank":"pending","skipped":"skip"}.get(row["outcome"],row["outcome"])!=result):
                raise ValueError("Contradictory state "+scene+" "+k)
            row["outcome"] = result
        face = args[args.index("--face")+1] if "--face" in args else "top"
        out[scene] = dict(plan=plan,face=face,current=Path(args[0]).stem,baseline=Path(args[2]).stem,
                          pads=pads,steps=steps,trace=trace,facts=facts)
    return out
