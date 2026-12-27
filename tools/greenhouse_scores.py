"""Predeclared first-answer scoring for a separate, unfamiliar engineering fixture."""
from collections import Counter
import json

from tools import cross_verify, greenhouse_check as board

LABELS = ("changes","probes","log","coverage","other")
GROUPS = ("short","combined")


def validate(questions, goals, world):
    if (len(questions)!=60 or len(goals)!=60 or
            len({q[2] for q in questions})!=60 or
            Counter((a,b,t) for a,b,q,t in questions)!=Counter(
                {(a,b,t):3 for a in GROUPS for b in ("zh","en") for t in LABELS})):
        raise ValueError("Expected two independent, balanced 30-question papers")
    marked = facts = 0
    for (_,lang,q,topic),g in zip(questions,goals):
        if not isinstance(q,str) or not q.strip() or q!=q.strip() or "\n" in q:
            raise ValueError("Invalid question")
        ids = g["items"]
        pool = world["steps"] if topic in ("log","probes") else world["pads"]
        if len(set(ids))!=len(ids) or not set(ids)<=set(pool):
            raise ValueError("Unknown or repeated object")
        marked+=int(bool(ids))
        facts+=int(bool(g["fact"]))
        if g["fact"] and (g["fact"] not in world["facts"] or (g["fact"].startswith(("visits@", "design@"))
                             and ids!=[g["fact"].split("@")[1]])):
            raise ValueError("Missing reference fact")
        if g["need"] not in ("","access","joint","powered","assembled","outside"):
            raise ValueError("Invalid condition")
        if topic=="other":
            if ids or g["fact"] or g["need"] not in ("powered","assembled","outside"):
                raise ValueError("Expected one specific reason for declining")
        elif g["need"] in ("powered","assembled","outside") or (not ids and not g["fact"]):
            raise ValueError("No measurable goal")
        if g["need"]=="joint":
            contacts = set.intersection(*(set(pool[x]["pads"]) for x in ids))
            if len(ids)<2 or len(contacts)!=1 or topic!="probes":
                raise ValueError("Invalid shared probe endpoint")
    if marked<36 or facts<12:
        raise ValueError("Insufficient objects or facts")
    return marked, facts


def trace(record):
    try:
        first=json.loads(record["stderr"].splitlines()[0])
        if first["schema"]!="pinwitness/choice-1" or first["index"] not in LABELS:
            return {}
        return first
    except (ValueError, IndexError, TypeError, KeyError):
        return {}


def reply(record):
    try:
        body=json.loads(record["stdout"])
        return body if type(body) is dict else {}
    except (ValueError, TypeError):
        return {}


def pins_correct(rows, world):
    before, now = board.contacts(True), board.contacts(False)
    for item in rows:
        key = item["key"]
        pad = world["pads"][key]
        if any(item[a] != pad[b] for a,b in [
                ("onFace","surface"),("access","access"),("excluded","excluded"),("wrongFace","wrongFace")]):
            return False
        for side,bank in [("prior",before),("current",now)]:
            if (item[side]["net"]!=bank[key]["net"] or
                    item[side]["line"]!=bank[key]["evidence"]["mapping"]):
                return False
    return True


def steps_correct(rows, world):
    now = board.contacts(False)
    for item in rows:
        ref = world["steps"][item["id"]]
        expected = {"blank":"pending","skipped":"skip"}.get(ref["outcome"],ref["outcome"])
        if (item["expected"]!=ref["expected"] or item["recorded"]!=ref["actual"] or
                item["result"]!=expected or [p["key"] for p in item["pins"]]!=ref["pads"]):
            return False
        for p in item["pins"]:
            point=now[p["key"]]
            if p["net"]!=point["net"] or p["line"]!=point["evidence"]["mapping"]:
                return False
    return True


def grade(record, case, goal, world):
    wanted = case[3]
    first, view = trace(record), reply(record)
    category = first.get("index")
    selected = category==wanted
    valid = (selected and view.get("topic")==wanted and record["exit"]==(2 if wanted=="other" else 0))
    exact = reason = False
    extra = None if not goal["fact"] else False
    kind = wanted in ("probes","log")
    ids = []
    try:
        if valid and wanted=="other":
            required = {"outside":"out-of-scope","powered":"powered","assembled":"assembled"}[goal["need"]]
            exact = view["evidence"] is None and not any(
                view.get(k) for k in ("text","pins","detail","summary","guide","steps"))
            reason = first.get("reason")==required
            if required in ("powered","assembled"):
                word="带电" if required=="powered" else "装配"
                reason = reason and word in record["stderr"] and "裸板" in record["stderr"]
        elif valid:
            valid = (view.get("plan")==world["plan"] and view.get("status")=="blocked" and
                     view.get("evidence") is not None)
            rows = view.get("detail" if kind else "pins",[])
            ids = [r["id" if kind else "key"] for r in rows]
            exact = valid
            if goal["items"]:
                exact = (valid and sorted(ids)==sorted(goal["items"]) and
                         (steps_correct(rows,world) if kind else pins_correct(rows,world)))
            reason = valid
            if goal["need"]=="joint":
                common, = set.intersection(*(set(world["steps"][s]["pads"]) for s in goal["items"]))
                reason = reason and view["joint"]["fixed"]==common
            if goal["fact"]:
                f=goal["fact"]
                extra = bool(cross_verify.found(f,world["facts"][f],view))
    except (KeyError,TypeError,ValueError,IndexError,AttributeError):
        exact = False
    return dict(first=category, selected=selected, executed=valid, ids=ids, exact=exact,
                reason=reason, fact=extra, complete=bool(valid and exact and reason and extra is not False))


def parity(record, browser, config):
    """Compare the operationally visible parts. Agreement alone is not a correct answer."""
    body=reply(record)
    try:
        topic=body.get("topic")
        if (browser["topic"]!=config["label"].get(topic,"未定位") or
                browser["proofHidden"]!=bool(record["exit"]) or browser["linksHidden"]!=bool(record["exit"])):
            return False
        raw=browser["raw"]
        if record["exit"]:
            if raw:
                return False
            if not body:
                return bool(browser["notice"]) and bool(record["stderr"])
            return all(term not in record["stderr"] or term in browser["headline"] for term in ("带电","装配"))
        b=config["scenes"]["mist"]
        if not raw.endswith(b["plan"]):
            return False
        for prefix, attr, key, tokens in [("--pin ","pins","key","pointTexts"),("--step ","detail","id","stepTexts")]:
            ids=[x[key] for x in body.get(attr,[])]
            if [s[len(prefix):] for s in raw.splitlines() if s.startswith(prefix)]!=ids:
                return False
            if any(b[tokens][ident] not in raw for ident in ids):
                return False
        fixed=(body.get("joint") or {}).get("fixed")
        if fixed and "公共焊盘 "+fixed not in browser["answer"]:
            return False
        return all(b["reasons"][pin["key"]]in browser["answer"] for pin in body.get("pins",[]))
    except (KeyError, ValueError, TypeError, AttributeError):
        return False
