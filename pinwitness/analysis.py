"""Partition-based change detection, minimum spanning tree tests and risk sampling."""
from __future__ import annotations
from collections import defaultdict, deque
from dataclasses import asdict
from itertools import combinations
import hashlib
import json
import math
import re

from .native import BoardError, natural

LOCK = "pinwitness/lock-1"
LOG = "pinwitness/log-1"
REPORT = "pinwitness/report-1"


def _hash(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def partition(pads):
    groups = defaultdict(list)
    for key, pad in pads.items():
        if pad.net:
            groups[pad.net].append(key)
    return {k: sorted(v, key=natural) for k, v in sorted(groups.items(), key=lambda kv:natural(kv[0]))}


def freeze(board, refs=()):
    """A reviewed interface specification. Preserve full net membership for rename detection."""
    refs = sorted(set(refs), key=natural)
    missing = set(refs) - {p.ref for p in board.pads.values()}
    if missing:
        raise BoardError("未找到位号 " + ", ".join(sorted(missing)))
    pins = {key: asdict(p) for key, p in board.pads.items() if not refs or p.ref in refs}
    members = partition(board.pads)
    lock = dict(schema=LOCK, name=board.name, source=board.source, digest=board.digest,
                refs=refs, pins=pins,
                members={p["net"]: members[p["net"]] for p in pins.values() if p["net"]})
    if refs:
        # Detect reuse of a name outside the scope without copying unrelated pin lists.
        lock["netNameDigests"] = sorted(_hash(name) for name in members)
        # "J1.A.1" alone cannot distinguish J1 / A.1 from J1.A / 1.
        dotted = {k: board.pads[k].ref for group in lock["members"].values() for k in group
                  if k not in pins and k.count(".") > 1}
        if dotted:
            lock["dottedPeerRefs"] = dotted
    return lock


def _valid_lock(lock):
    if not isinstance(lock, dict) or lock.get("schema") != LOCK:
        raise BoardError("基准文件需要 pinwitness/lock-1 格式")
    pins, refs, members = (lock.get(k) for k in ("pins", "refs", "members"))
    if not (isinstance(pins, dict) and pins and isinstance(refs, list) and isinstance(members, dict)
            and all(isinstance(s, str) and s for s in refs)):
        raise BoardError("基准文件没有有效的引脚范围")
    if (not all(isinstance(lock.get(k), str) and lock[k].strip() for k in ("name", "digest", "source"))
            or not re.fullmatch("[a-f0-9]{64}", lock["digest"])
            or len(set(refs)) != len(refs)):
        raise BoardError("基准工程名称、来源、指纹或位号范围无效")
    dotted = lock.get("dottedPeerRefs", {})
    if not isinstance(dotted, dict):
        raise BoardError("基准远端焊盘位号无效")
    owner = {}
    for net, group in members.items():
        if (not isinstance(net, str) or not net.strip() or not isinstance(group, list) or not group
                or not all(isinstance(s, str) and s.strip() for s in group)):
            raise BoardError(f"基准网络 {net} 成员无效")
        for key in group:
            if key in owner:
                raise BoardError(f"基准焊盘 {key} 在网络成员中重复")
            if "." not in key[1:-1] or (key not in pins and key not in dotted and any(
                    key.startswith(ref+".") and "." not in key[len(ref)+1:] for ref in refs)):
                raise BoardError(f"基准网络中的成员 {key} 缺少引脚或名称不完整")
            owner[key] = net
    for k, v in pins.items():
        if (not isinstance(v, dict) or k != v.get("key") or not isinstance(v.get("net"), str)
                or not all(isinstance(v.get(f), str) and v[f].strip() for f in ("ref","num"))
                or k != v["ref"] + "." + v["num"]
                or v.get("face") not in ("top", "bottom", "both")
                or (refs and v.get("ref") not in refs)
                or owner.get(k, "") != v["net"]
                or not isinstance(v.get("evidence"), dict)
                or any(type(v["evidence"].get(f)) is not int or v["evidence"][f] < 1
                       for f in ("mapping","component","pad","designator","footprint"))
                or not all(type(v.get(f)) in (int,float) and -1e8 < v[f] < 1e8
                           for f in ("x", "y", "diameter", "hole"))
                or not 0 <= v["hole"] < v["diameter"]
                or (v["face"] == "both") != (v["hole"] > 0)):
            raise BoardError(f"基准引脚 {k} 的数据不完整或不一致")
    if ((refs and set(refs) != {v["ref"] for v in pins.values()})
            or set(members) != {v["net"] for v in pins.values() if v["net"]}
            or (not refs and not set(owner).issubset(pins))):
        raise BoardError("基准所列范围与引脚清单不符")
    if "netNameDigests" in lock:
        digests = lock["netNameDigests"]
        if (not refs or not isinstance(digests, list)
                or not all(isinstance(d, str) and re.fullmatch("[a-f0-9]{64}", d) for d in digests)
                or len(set(digests)) != len(digests)
                or not {_hash(n) for n in members}.issubset(digests)):
            raise BoardError("基准网络名称摘要无效或缺少已锁定的网络")
    if "dottedPeerRefs" in lock:
        if (set(dotted) != {k for k in owner if k not in pins and k.count(".") > 1}
                or any(not isinstance(ref, str) or not ref.strip() or ref in refs
                       or not key.startswith(ref + ".") or not key[len(ref)+1:].strip()
                       for key, ref in dotted.items())):
            raise BoardError("基准远端焊盘位号与脚号组合无效")


def _threshold(tolerance):
    if type(tolerance) not in (int,float) or not math.isfinite(tolerance) or tolerance < 0:
        raise BoardError("位移阈值必须是非负有限值")


def compare(board, lock, tolerance=0.05):
    """Match physical identity first; consider a rename only with full set equality."""
    _valid_lock(lock)
    _threshold(tolerance)
    refs = set(lock["refs"])
    before = lock["pins"]
    # Match identities before filtering by reference. A key that moved outside the
    # scope could otherwise be reported as missing and reused as a stable anchor.
    for key, prior in before.items():
        current = board.pads.get(key)
        if current and (prior["ref"] != current.ref or prior["num"] != current.num):
            raise BoardError(f"{key} · 位号与脚号组合前后有歧义，不能按同一物理脚比较")
    dotted = lock.get("dottedPeerRefs", {})
    for group in lock["members"].values():
        for key in group:
            if key in before or key not in board.pads or key.count(".") < 2:
                continue
            if key not in dotted:
                raise BoardError(f"{key} · 旧基准缺少远端位号，请用原工程重新生成局部锁")
            if board.pads[key].ref != dotted[key]:
                raise BoardError(f"{key} · 远端位号与脚号组合前后有歧义，不能按同一物理脚比较")
    now = {k:asdict(v) for k,v in board.pads.items() if not refs or v.ref in refs}
    groups = partition(board.pads)
    occupied = set(lock.get("netNameDigests", ()))
    # A legacy scoped lock cannot rule out an existing destination outside its scope.
    fresh = {n for n in groups if n not in lock["members"]
             and (not refs or (occupied and _hash(n) not in occupied))}
    prior_sets = {n: set(keys) for n, keys in lock["members"].items()}
    current_sets = {n: set(keys) for n, keys in groups.items()}
    issues = []
    peer_checked = set()
    for k in sorted(set(before) | set(now), key=natural):
        a, b = before.get(k), now.get(k)
        def emit(kind, severity, **context):
            issues.append(dict(kind=kind, severity=severity, key=k, old=a, new=b, **context))
        if not a:
            emit("added", "review")
            continue
        if not b:
            emit("missing", "block")
            continue
        old, new = a["net"], b["net"]
        if old != new:
            if not new:
                emit("disconnected", "block")
            elif not old:
                emit("connected", "block")
            elif new in fresh and old not in groups and prior_sets[old] == current_sets[new]:
                emit("renamed", "review")
            else:
                emit("rerouted", "block")
        elif refs and old and old not in peer_checked:
            # The connector can keep its pin labels while a remote contact disappears.
            peer_checked.add(old)
            lost = (prior_sets[old] - current_sets[old]).difference(before)
            gained = (current_sets[old] - prior_sets[old]).difference(now)
            if lost or gained:
                emit("peers", "review", removed=sorted(lost, key=natural),
                     added=sorted(gained, key=natural))
        if a["face"] != b["face"]:
            emit("side", "block")
        delta = math.hypot(a["x"]-b["x"], a["y"]-b["y"])
        if delta > tolerance + 1e-8:
            emit("moved", "review", mm=round(delta, 5))
        if any(abs(a[f]-b[f]) > .01 + 1e-8 for f in ("diameter", "hole")):
            emit("size", "review")
    swaps = defaultdict(list)
    for x in issues:
        if x["kind"] == "rerouted":
            swaps[(x["old"]["ref"], x["old"]["net"], x["new"]["net"])].append(x)
    for (ref, a, b), rows in swaps.items():
        back = swaps.get((ref,b,a), [])
        if len(rows) == len(back) == 1:
            rows[0].update(kind="swap", partner=back[0]["key"])
    return issues


def _d2(a, b):
    return (a.x-b.x)**2 + (a.y-b.y)**2


def _mst(pts):
    """Dense Prim: O(n²) comparisons, O(n) extra space, stable ties."""
    if len(pts) < 2:
        return
    best = {i:(_d2(p, pts[0]),0) for i,p in enumerate(pts) if i}
    while best:
        j = min(best, key=lambda k: (best[k], k))
        _, parent = best.pop(j)
        yield pts[parent], pts[j]
        for i, prior in best.items():
            best[i] = min(prior, (_d2(pts[i],pts[j]), j))


def make_plan(board, face="top", isolation=12, skip=(), nets=()):
    """All selected accessible points in each net, then one close pair per net pair."""
    if face not in ("top","bottom") or type(isolation) is not int or isolation < -1:
        raise BoardError("表面须为 top 或 bottom，隔离检查数须为非负整数或 -1")
    skip = set(skip)
    bad = skip - set(board.pads)
    if bad:
        raise BoardError("找不到排除点 " + "、".join(sorted(bad)))
    grouped = partition(board.pads)
    unknown = set(nets) - set(grouped)
    if unknown:
        raise BoardError("未找到网络 " + "、".join(sorted(unknown)))
    selected = {n:members for n,members in grouped.items() if not nets or n in nets}
    accessible, hidden, singles, steps = {}, [], [], []
    naive = 0
    def push(method, a, b):
        steps.append(dict(id=f"P{len(steps)+1:03d}", kind=method, a=a.key, b=b.key,
                          nets=[a.net,b.net], distance=round(math.sqrt(_d2(a,b)), 3)))
    for n, keys in selected.items():
        pts = []
        for k in keys:
            p = board.pads[k]
            if k in skip or p.face not in ("both",face):
                hidden.append(k)
            else:
                pts.append(p)
        if pts:
            accessible[n] = pts
        if len(pts) < 2:
            singles.append(n)
        naive += math.comb(len(pts), 2)
        for a,b in _mst(pts):
            push("join",a,b)
    join_count = len(steps)
    if not accessible:
        raise BoardError("当前表面与排除条件下没有可用测点")
    def candidates():
        for name1,name2 in combinations(accessible, 2):
            # Stable choice by distance, then the natural order of source pins.
            a,b = min(((a,b) for a in accessible[name1] for b in accessible[name2]),
                      key=lambda pair:_d2(*pair))
            yield (_d2(a,b),a.key,b.key)
    import heapq
    size = math.comb(len(accessible), 2)
    cap = min(size,isolation) if isolation != -1 else size
    if cap > 20000:
        raise BoardError("全量隔离超过 20000 组，请选定 --net 或设置 --isolation")
    if cap:
        for _,k1,k2 in heapq.nsmallest(cap, candidates()):
            push("isolate",board.pads[k1],board.pads[k2])
    summary = dict(total=len(board.pads), unassigned=sum(not p.net for p in board.pads.values()),
                   accessible=sum(map(len, accessible.values())), hidden=hidden, singles=singles,
                   selected=list(selected), joins=join_count, naive=naive,
                   isolate=cap, possible=math.comb(len(selected),2), totalNets=len(grouped))
    plan = dict(face=face, summary=summary, steps=steps)
    plan["id"] = _hash([board.digest, plan])
    return plan


def _diagnose(board, lock, issues, plan):
    """Distinguish two revisions using one fixed probe and two stable anchors.

    A reachable anchor must retain both its physical identity and its assigned net.
    Baseline and regular isolation coverage stay intact. Reuse identical steps.
    """
    steps, summary = plan["steps"], plan["summary"]
    pairs = {frozenset([s["a"], s["b"]]):s for s in steps}
    nets, hidden = set(summary["selected"]), set(summary["hidden"])
    current = partition(board.pads)
    result, extra = {}, 0
    for item in issues:
        if item["kind"] not in ("swap", "rerouted"):
            continue
        key = item["key"]
        target = board.pads[key]
        old, new = item["old"]["net"], target.net
        if key in hidden or not {old,new} <= nets:
            continue
        chosen = []
        for name in (new,old):
            stable = (set(lock["members"].get(name, ())) & set(current.get(name, ()))) - hidden
            if not stable:
                break
            chosen.append(min((board.pads[k] for k in sorted(stable)),
                              key=lambda p: (_d2(target,p), natural(p.key))))
        if len(chosen) != 2:
            continue
        ids = []
        # Retain the side of the fixed probe when adding a missing observation
        # next to an existing normal step. Never renumber the regular checklist.
        existing = [pairs.get(frozenset((key,anchor.key))) for anchor in chosen]
        fixed_first = next((s["a"] == key for s in existing if s is not None), True)
        for method, anchor in zip(("join","isolate"), chosen):
            pair = frozenset((target.key,anchor.key))
            if pair not in pairs:
                extra += 1
                first, second = (target,anchor) if fixed_first else (anchor,target)
                step = dict(id=f"W{extra:03d}", kind=method, a=first.key, b=second.key,
                            nets=[first.net,second.net], distance=round(math.sqrt(_d2(target,anchor)),3),
                            supplemental=True)
                pairs[pair] = step
                steps.append(step)
            ids.append(pairs[pair]["id"])
        result[key] = dict(current=ids[0], previous=ids[1],
                           anchors=[a.key for a in chosen], nets=[new,old])
    plan["diagnosis"] = result
    summary["extra"] = extra
    plan.pop("id")
    plan["id"] = _hash([board.digest, plan])


def report(board, lock=None, tolerance=.05, diagnose=False, **options):
    _threshold(tolerance)
    if diagnose and lock is None:
        raise BoardError("--diagnose 需要 --base 或 --lock 来判定稳定参照点")
    issues = compare(board, lock, tolerance) if lock is not None else []
    status = ("uncompared" if lock is None else "blocked" if any(i["severity"]=="block" for i in issues)
              else "review" if issues else "compatible")
    plan = make_plan(board, **options)
    if diagnose:
        _diagnose(board, lock, issues, plan)
    return dict(schema=REPORT, name=board.name, source=board.source, digest=board.digest,
                baseline=None if lock is None else {k:lock.get(k) for k in ("name","digest","refs","source")},
                status=status, tolerance=tolerance, issues=issues, notes=board.notes,
                pads={k:asdict(v) for k,v in board.pads.items()}, outlines=board.outlines,
                traces=board.traces, holes=board.holes, plan=plan)


def _readout_conflicts(steps, results):
    """Find opens contradicted by measured continuity, independent of the design.

    Tag components once, then give a shortest retest path for the first conflict
    in plan order. This keeps work and output linear even on a badly mixed log.
    """
    links = defaultdict(list)
    for step in steps:
        if results.get(step["id"]) == "closed":
            a, b = step["a"], step["b"]
            links[a].append((b, step["id"]))
            links[b].append((a, step["id"]))
    component = {}
    for root in links:
        if root in component:
            continue
        component[root] = root
        stack = [root]
        while stack:
            for other, _ in links[stack.pop()]:
                if other not in component:
                    component[other] = root
                    stack.append(other)
    conflicts = [s for s in steps if results.get(s["id"]) == "open"
                 and s["a"] in component and component[s["a"]] == component.get(s["b"])]
    if not conflicts:
        return None
    start, end = conflicts[0]["a"], conflicts[0]["b"]
    parent, queue = {start: None}, deque([start])
    while end not in parent:
        current = queue.popleft()
        for other, ident in links[current]:
            if other not in parent:
                parent[other] = (current, ident)
                queue.append(other)
    path = []
    while end != start:
        end, ident = parent[end]
        path.append(ident)
    return dict(open=[s["id"] for s in conflicts], path=path[::-1])


def _checked_ids(steps):
    """One reading must identify one unambiguous point pair and prediction."""
    if not isinstance(steps, list):
        raise BoardError("测量步骤须为列表")
    ids, pairs, assigned = set(), set(), {}
    for s in steps:
        if (not isinstance(s, dict) or not all(isinstance(s.get(k), str) and s[k].strip()
                                               for k in ("id", "a", "b"))
                or s["id"] in ids or s["a"] == s["b"]
                or not isinstance(s.get("nets"), list) or len(s["nets"]) != 2
                or not all(isinstance(n, str) and n.strip() for n in s["nets"])
                or s.get("kind") != ("join" if s["nets"][0] == s["nets"][1] else "isolate")):
            raise BoardError("测量步骤的编号、焊盘、网络或通断预期无效")
        pair = frozenset((s["a"], s["b"]))
        if pair in pairs:
            raise BoardError("测量步骤的焊盘对重复")
        pairs.add(pair)
        ids.add(s["id"])
        for pad, net in zip((s["a"], s["b"]), s["nets"]):
            if assigned.setdefault(pad, net) != net:
                raise BoardError(f"测量计划中 {pad} 的网络不一致")
    return ids


def audit(plan, log):
    """Never accept unchecked defaults, out-of-range IDs or results from a different plan."""
    if (not isinstance(plan, dict) or not isinstance(plan.get("id"), str)
            or not re.fullmatch("[a-f0-9]{64}", plan["id"])
            or not isinstance(log,dict) or log.get("schema") != LOG or log.get("plan") != plan["id"]):
        raise BoardError("记录版本或计划指纹不匹配，不能跨版回填")
    results = log.get("results")
    ids = _checked_ids(plan.get("steps"))
    if (not isinstance(results,dict) or not set(results) <= ids or
            any(x not in ("open","closed","skip") for x in results.values())):
        raise BoardError("记录包含未知步骤或非法测量值")
    failed, missing = [], []
    for step in plan["steps"]:
        value = results.get(step["id"])
        if not value or value == "skip":
            missing.append(step["id"])
        elif (value=="closed") != (step["kind"]=="join"):
            failed.append(step["id"])
    verdict = "failed" if failed else "incomplete" if missing or not ids else "observed"
    result = dict(status=verdict, failed=failed, pending=missing, tested=len(ids)-len(missing))
    if failed:
        conflicts = _readout_conflicts(plan["steps"], results)
        if conflicts:
            result["conflicts"] = conflicts
    return result
