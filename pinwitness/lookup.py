"""Point a question at named steps on this exact plan. No generated pad names."""
from __future__ import annotations
import re
import unicodedata

from .native import BoardError


STEP = re.compile(r"(?<![A-Za-z0-9_])([PW][0-9]{3,})(?![A-Za-z0-9_]|\.[A-Za-z0-9])", re.I | re.ASCII)
PAD = re.compile(r"(?<![A-Za-z0-9_])([A-Za-z]+[0-9]+\.[A-Za-z0-9]+)(?![A-Za-z0-9_])")
VALUE = {"closed": "通", "open": "断"}
STATUS = {"no-log": "未提供记录", "pending": "待测，未填写", "skip": "已跳过，仍待测",
          "match": "填报与预期一致", "mismatch": "填报与预期不符"}
LIMIT = "仅限断电、未装元件、无外接线的独立裸板。通断预期来自设计，填报来自所给记录。"


def requested(text, doc):
    """Resolve explicit steps, one pad or a unique pair of numbered pads in either order."""
    words = unicodedata.normalize("NFKC", text)
    steps = list(dict.fromkeys(x.upper() for x in STEP.findall(words)))
    pads = []
    for hit in PAD.findall(words):
        if re.fullmatch(r"[vV][0-9]+\.[0-9]+", hit) and hit not in doc["pads"]:
            continue  # V1.2 is usually a revision.
        if hit not in doc["pads"]:
            matches = [k for k in doc["pads"] if k.casefold() == hit.casefold()]
            if len(matches) != 1:
                raise BoardError(f"本版找不到唯一焊盘 {hit}，请核对位号和脚号")
            hit = matches[0]
        if hit not in pads:
            pads.append(hit)
    if len(pads) == 1 and not steps:
        related = [s["id"] for s in doc["plan"]["steps"] if pads[0] in (s["a"], s["b"])]
        if not related:
            raise BoardError("该焊盘不在当前计划的任何测量点对中，请核对表面和筛选条件")
        return related
    if len(pads) == 2 and not steps:
        pairs = [s["id"] for s in doc["plan"]["steps"] if {s["a"], s["b"]} == set(pads)]
        if len(pairs) != 1:
            diagnosis = doc["plan"].get("diagnosis", {})
            if all(p in diagnosis for p in pads) and re.search(
                    r"各自|分别|参考脚|参照|两组|each|respective|anchors", words, re.I):
                return list(dict.fromkeys(diagnosis[p][k] for p in pads for k in ("current", "previous")))
            raise BoardError("当前计划未单独测这一对焊盘，不能用其他点对的读数代替")
        return pairs
    if len(pads) > 2 and not steps:
        raise BoardError("一次请指定一对焊盘，或直接列出步骤编号")
    if steps and pads:
        keys = {s[p] for s in doc["plan"]["steps"] if s["id"] in steps for p in ("a", "b")}
        if not set(pads) <= keys:
            raise BoardError("问题中的焊盘和步骤不对应，请核对编号")
    return steps


def cards(doc, ids, readings, recorded):
    """The caller passes only log values already checked against the plan by audit()."""
    pool = {s["id"]: s for s in doc["plan"]["steps"]}
    conflicts = (readings or {}).get("conflicts", {})
    group = set(conflicts.get("open", ())) | set(conflicts.get("path", ()))
    result = []
    for ident in dict.fromkeys(ids):
        if ident not in pool:
            raise BoardError(f"当前计划没有步骤 {ident}，请核对计划指纹、表面和筛选条件")
        step = pool[ident]
        expected = "closed" if step["kind"] == "join" else "open"
        observed = None if recorded is None else recorded.get(ident)
        if recorded is None:
            status = "no-log"
        elif observed is None:
            status = "pending"
        elif observed == "skip":
            status = "skip"
        else:
            status = "match" if observed == expected else "mismatch"
        pins = []
        for key, net in zip((step["a"], step["b"]), step["nets"]):
            pad = doc["pads"][key]
            if net != pad["net"]:
                raise BoardError("步骤与焊盘网名不一致")
            pins.append(dict(key=key, net=net, source=doc["source"], line=pad["evidence"]["mapping"]))
        result.append(dict(id=ident, pins=pins, expected=expected, recorded=observed,
                           result=status, conflict=ident in group))
    return result


def describe(card):
    pair = " ↔ ".join(f"{p['key']} {p['net']} [{p['source']}:{p['line']}]" for p in card["pins"])
    read = "，填报" + VALUE[card["recorded"]] if card["recorded"] in VALUE else ""
    warn = " · 涉及矛盾读数，请保留原记录并整组复测" if card["conflict"] else ""
    return (f"{card['id']}  {pair}  预期{VALUE[card['expected']]}{read} · "
            f"{STATUS[card['result']]}{warn}")


def exact(doc, rows):
    lines = [f"{doc['name']} · {doc['plan']['face']} · 计划 {doc['plan']['id'][:12]}", LIMIT]
    lines.extend(map(describe, rows))
    lines.extend("提示  " + n for n in doc["notes"])
    lines.append("单步查询不能代替整份记录的审核，不能证明实板质量。")
    return dict(topic="step", status=doc["status"], plan=doc["plan"]["id"], board=doc["digest"],
                baseline=doc["baseline"], evidence=rows, text="\n".join(lines))
