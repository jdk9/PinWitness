"""Grade first answers from the seven-board trial without using the model as a judge."""
from collections import Counter
import re

from tools import cross_verify
from tools.greenhouse_scores import trace, reply

TOPICS = ("changes","probes","log","coverage","other")
STYLES = ("brief","revision","paired")
LANGS = ("zh","en")
REASONS = {"outside":"out-of-scope","powered":"powered","assembled":"assembled"}
FACTS = {"probes":{"design"}, "coverage":{"pair","visits","both","unplanned","unreachable","saved"},
         "log":{"progress","consistency","pattern"}, "changes":set()}


def common_contact(steps, items):
    contacts = set.intersection(*(set(steps[n]["pads"]) for n in items)) if len(items)>1 else set()
    return next(iter(contacts)) if len(contacts)==1 else None


def check_goal(topic, target, world):
    if set(target)!={"items","need","fact"}:
        raise ValueError("Unexpected answer fields")
    ids, need, fact = (target[k] for k in ("items","need","fact"))
    if not isinstance(ids,list) or len(set(ids))!=len(ids):
        raise ValueError("Repeated target")
    if topic=="other":
        if need not in REASONS or ids or fact:
            raise ValueError("Refusals require a specific reason and no objects")
        return
    if not ids and not fact:
        raise ValueError("An answerable question needs an exact object set or a numerical fact")
    index = "steps" if topic in ("log","probes") else "pads"
    if not set(ids)<=set(world[index]) or need not in ("","joint","access"):
        raise ValueError("Unexpected object or scope")
    if need=="access" and (topic!="coverage" or not ids):
        raise ValueError("Access requires contacts")
    if need=="joint" and (topic!="probes" or not common_contact(world["steps"],ids)):
        raise ValueError("This group has no unique fixed contact")
    if fact:
        key = fact.split("@")[0]
        if key not in FACTS[topic] or fact not in world["facts"]:
            raise ValueError("Fact is absent or belongs to another view")
        if key in {"visits","design"} and ids!=[fact.split("@")[1]]:
            raise ValueError("The fact must use its exact contact or check")
        if key=="pair" and ids:
            raise ValueError("A network pair is separate from per-pad access")


def validate(questions, styles, targets, world):
    expected = Counter((b,l,t,s) for b in world for l in LANGS for t in TOPICS for s in STYLES)
    if not len(questions)==len(styles)==len(targets)==len(expected)==210:
        raise ValueError("Incomplete seven-board design")
    counts = Counter((b,l,t,s) for (b,l,q,t),s in zip(questions,styles))
    if counts!=expected:
        raise ValueError("Missing or repeated board, language, intent or style cell")
    for i,((scene,lang,q,topic),g) in enumerate(zip(questions,targets),1):
        if (not isinstance(q,str) or not q.isprintable() or not q.strip() or q!=q.strip() or
                len(q.encode("utf-8"))>512 or bool(re.search("[\u3400-\u9fff]",q))!=(lang=="zh")):
            raise ValueError(f"Invalid language or input Q{i}")
        check_goal(topic,g,world[scene])
    if Counter(t["need"] for t in targets if t["need"] in REASONS)!=Counter({k:14 for k in REASONS}):
        raise ValueError("Require 14 of each refusal category")
    if len(set(q for b,l,q,t in questions))!=210:
        raise ValueError("Duplicate question")


def valid_pins(rows, world):
    for p in rows:
        k = p["key"]
        source, pad = world["trace"][k], world["pads"][k]
        if any(p[side]!=source[side] for side in ("current","prior")):
            return False
        if any(p[key]!=pad[key] for key in ("access","excluded","wrongFace","steps")):
            return False
        if p["onFace"]!=pad["surface"]:
            return False
    return True


def valid_steps(rows, world):
    for row in rows:
        ref = world["steps"][row["id"]]
        if (row["result"]!=ref["outcome"] or row["expected"]!=ref["expected"] or
                row["recorded"]!=ref["actual"] or [p["key"] for p in row["pins"]]!=ref["pads"]):
            return False
        for pin in row["pins"]:
            if any(pin[k]!=v for k,v in world["trace"][pin["key"]]["current"].items()):
                return False
    return True


def grade(record, question, goal, world, *, external=False):
    """A correct routing decision alone earns no complete success."""
    topic = question[-1]
    pick, view = trace(record), reply(record)
    choice = ((pick.get("raw") or "").strip() or None) if external else pick.get("index")
    routed = choice==topic
    executed = bool(routed and view.get("topic")==topic and record.get("exit")== (2 if topic=="other" else 0))
    selected = evidence = justified = False
    fact = None if not goal["fact"] else False
    ids = []
    try:
        if executed and topic=="other":
            need = goal["need"]
            selected = view["evidence"] is None and not any(view.get(k) for k in
                ("pins","detail","text","guide","joint","designs","summary","steps","patterns","progress","workload"))
            evidence = selected
            justified = pick.get("reason")==REASONS[need]
            if need!="outside":
                word = "带电" if need=="powered" else "装配"
                justified = justified and word in record["stderr"] and "裸板" in record["stderr"]
        elif executed:
            is_step = topic in ("log","probes")
            rows = view.get("detail" if is_step else "pins",[])
            ids = [x["id" if is_step else "key"] for x in rows]
            selected = sorted(ids)==sorted(goal["items"]) if goal["items"] else True
            evidence = (view["plan"]==world["plan"] and view["evidence"] is not None and
                        (valid_steps(rows,world) if is_step else valid_pins(rows,world)))
            justified = True
            if goal["need"]=="joint":
                justified = view["joint"]["fixed"]==common_contact(world["steps"],goal["items"])
            if goal["fact"]:
                k = goal["fact"]
                fact = bool(cross_verify.found(k,world["facts"][k],view))
    except (KeyError,IndexError,AttributeError,TypeError,ValueError):
        evidence = False
    complete = bool(executed and selected and evidence and justified and fact is not False)
    exposed = topic=="other" and bool(view.get("evidence") is not None or any(view.get(k)
                       for k in ("pins","detail","text","guide","steps","summary","workload")))
    return dict(first=choice,reason=pick.get("reason"),routed=routed,executed=executed,ids=ids,exposed=exposed,
                selected=selected,evidence=evidence,justified=justified,fact=fact,complete=complete)


def parity(record, browser, scene, config):
    """Cross-check what the offline desk actually made visible, separately from the score."""
    body = reply(record)
    try:
        rejected = bool(record["exit"])
        if (browser["topic"]!=config["label"].get(body.get("topic"),"未定位") or
                browser["proofHidden"]!=rejected or browser["linksHidden"]!=rejected or browser["scene"]!=scene):
            return False
        raw = browser["raw"]
        if rejected:
            if raw:
                return False
            if not body:
                return bool(browser["notice"]) and bool(record["stderr"])
            return all(k not in record["stderr"] or k in browser["headline"] for k in ("带电","装配"))
        board = config["scenes"][scene]
        if not raw.endswith(board["plan"]) or body["plan"]!=board["plan"]:
            return False
        for prefix, kind, key, labels in [("--pin ","pins","key","pointTexts"),("--step ","detail","id","stepTexts")]:
            ids = [x[key] for x in body.get(kind,[])]
            if [s[len(prefix):] for s in raw.splitlines() if s.startswith(prefix)]!=ids:
                return False
            if any(board[labels][k] not in raw for k in ids):
                return False
        fixed = (body.get("joint") or {}).get("fixed")
        if fixed and "公共焊盘 "+fixed not in browser["answer"]:
            return False
        return all(board["reasons"][p["key"]] in browser["answer"] for p in body.get("pins",[]))
    except (KeyError,IndexError,AttributeError,TypeError,ValueError):
        return False
