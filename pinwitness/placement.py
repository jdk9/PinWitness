"""Read-only pad centres in each PCB's own drawing frame, in millimetres."""
from __future__ import annotations

import math
import re

from . import analysis, lookup
from .native import BoardError


NOTE = ("各版均用原图的 PCB 设计坐标（mm），底面不镜像。差值为当前减基准，"
        "请先核对两图的原点和轴向。未自动对齐或标定夹具，不能据此确定实物位置。")
_FACES = {"top": "顶面", "bottom": "底面", "both": "双面"}
_CHANGES = dict(swap="换脚", disconnected="取消连接", connected="新增连接",
                rerouted="换网", moved="位置变化", side="面别变化", size="焊盘尺寸变化",
                missing="缺脚", added="新增脚", renamed="网络整体改名", peers="远端成员变化")
_ABSENT = dict(added="基准无此脚", uncompared="无基准", outside="超出基准锁定范围",
               unavailable="报告未附该脚的基准坐标，请提供配套基准锁")
_LINES = ("component", "designator", "footprint", "pad", "mapping")


def _owner(source):
    if (not all(isinstance(source[k], str) and source[k].strip() for k in ("name", "source"))
            or not re.fullmatch(r"[a-f0-9]{64}", source["digest"])):
        raise BoardError("坐标来源缺少工程名称、文件名或有效指纹")


def _side(owner, key, pad):
    if pad is None:
        return None
    if (key != pad["key"] or not all(isinstance(pad[k], str) and pad[k].strip()
                                     for k in ("ref", "num"))
            or key != pad["ref"] + "." + pad["num"] or not isinstance(pad["net"], str)
            or pad["face"] not in _FACES
            or any(type(pad[k]) not in (int, float) or not -1e8 < pad[k] < 1e8 for k in ("x", "y"))
            or any(type(pad["evidence"][k]) is not int or pad["evidence"][k] < 1 for k in _LINES)):
        raise BoardError(f"{key} 的身份、坐标、面别或来源行号无效")
    return dict(name=owner["name"], source=owner["source"], digest=owner["digest"],
                x=pad["x"], y=pad["y"], face=pad["face"], net=pad["net"],
                evidence={k: pad["evidence"][k] for k in _LINES})


def _evidence(doc, baseline):
    """A report carries old coordinates on individual changes, not on every pad."""
    if doc["schema"] != analysis.REPORT or not isinstance(doc["pads"], dict) or not doc["pads"]:
        raise BoardError("需要含焊盘的板证分析报告")
    _owner(doc)
    if doc["plan"]["face"] not in ("top", "bottom"):
        raise BoardError("报告中的检查面无效")
    analysis._threshold(doc["tolerance"])
    meta = doc["baseline"]
    if meta is not None:
        _owner(meta)
        refs = meta["refs"]
        if (not isinstance(refs, list) or not all(isinstance(r, str) and r.strip() for r in refs)
                or len(set(refs)) != len(refs)):
            raise BoardError("报告的基准范围无效")
    if baseline is not None:
        analysis._valid_lock(baseline)
        if meta is None or any(meta[k] != baseline[k] for k in ("digest", "name", "source", "refs")):
            raise BoardError("基准锁与报告的版本、来源或锁定范围不一致")
    pins = {} if baseline is None else dict(baseline["pins"])
    partners = {}
    for issue in doc["issues"]:
        key, kind, old, new = (issue[k] for k in ("key", "kind", "old", "new"))
        if (meta is None or kind not in _CHANGES or new != doc["pads"].get(key)
                or (old is None) != (kind == "added") or (new is None) != (kind == "missing")
                or ((baseline is not None or key in pins) and pins.get(key) != old)):
            raise BoardError(f"{key} 的变化记录与焊盘证据不符")
        if old is not None:
            pins[key] = old
        if kind == "swap":
            partners[key] = issue["partner"]
    if any(k == v or partners.get(v) != k for k, v in partners.items()):
        raise BoardError("报告中的互换脚无法双向核对")
    return (dict(meta, pins=pins) if meta is not None else None), partners


def _changes(key, new, old, prior, kinds, tolerance):
    if prior is None:
        return "uncompared", None
    if old and new and (old["ref"], old["num"]) != (new["ref"], new["num"]):
        raise BoardError(f"{key} 在两版的位号和脚号拆分不同，不能比较坐标")
    if prior["refs"] and (new or old)["ref"] not in prior["refs"]:
        if kinds or old:
            raise BoardError(f"{key} 的基准证据超出锁定范围")
        return "outside", None
    if not new:
        if "missing" not in kinds:
            raise BoardError(f"{key} 缺少对应的缺脚记录")
        return "missing", None
    if not old:
        return ("added" if "added" in kinds else "unavailable"), None
    dx, dy = new["x"] - old["x"], new["y"] - old["y"]
    distance = math.hypot(dx, dy)
    moved = "moved" in kinds
    # Use analysis.compare's unrounded test. The five-place display can hide
    # a very small excess over the configured threshold.
    if (moved != (distance > tolerance + 1e-8) or ("side" in kinds) != (old["face"] != new["face"])
            or (old["net"] != new["net"]) != bool(set(kinds) & {
                "swap", "rerouted", "connected", "disconnected", "renamed"})):
        raise BoardError(f"{key} 的两版证据与报告的变化标记不符")
    return "matched", dict(dx=round(dx, 5), dy=round(dy, 5),
                           distance=distance, moved=moved)


def positions(doc, baseline=None, ids=None):
    """Return detached JSON rows for one key, a sequence of keys, or all known pads.

    baseline must be the freeze() used to create doc. Without it, only original
    coordinates preserved in doc.issues can be supplied for the prior revision.
    """
    try:
        prior, partners = _evidence(doc, baseline)
        before = prior["pins"] if prior else {}
        if ids is None:
            ids = [*doc["pads"], *before]
        elif isinstance(ids, str):
            ids = [ids]
        elif isinstance(ids, (dict, bytes)):
            raise BoardError("请提供焊盘号或焊盘号列表")
        ids = list(ids)
        if not all(isinstance(k, str) and k.strip() for k in ids):
            raise BoardError("请提供完整的焊盘号")
        rows = []
        for fact in lookup.points(doc, prior, ids):
            key = fact["key"]
            new, old = doc["pads"].get(key), before.get(key)
            current = _side(doc, key, new)
            previous = _side(prior, key, old)
            state, delta = _changes(key, new, old, prior, fact["changes"], doc["tolerance"])
            if state == "unavailable" and baseline is not None:
                raise BoardError(f"{key} 既无锁定坐标也无新增记录，请核对基准")
            row = dict(key=key, ref=(new or old)["ref"], num=(new or old)["num"], state=state,
                       current=current, prior=previous, delta=delta, unit="mm", tolerance=doc["tolerance"],
                       changes=fact["changes"], partner=partners.get(key), access=fact["access"],
                       planFace=doc["plan"]["face"])
            row["text"] = describe(row)
            rows.append(row)
        return rows
    except BoardError:
        raise
    except (KeyError, TypeError, AttributeError, OverflowError, ValueError) as ex:
        raise BoardError("请核对焊盘号、报告和基准文件的完整性") from ex


def _number(value, signed=False):
    return format(value or 0, "+.5f" if signed and value else ".5f").rstrip("0").rstrip(".")


def describe(row):
    """Compact Chinese text for one row. Display NOTE once per set of results."""
    def point(label, p):
        lines = p["evidence"]
        return (f"{label} {p['name']} · X {_number(p['x'])}  Y {_number(p['y'])} · "
                f"{_FACES[p['face']]} · {p['net'] or '未分配网络'} "
                f"[{p['source']} 元件行 {lines['component']} / 焊盘行 {lines['pad']} / 映射行 {lines['mapping']}]")
    tags = [_CHANGES[k] for k in row["changes"]]
    if row["partner"]:
        tags.append("互换脚 " + row["partner"])
    tags.append(lookup.ACCESS[row["access"]])
    lines = [row["key"] + " · 设计坐标（mm） · " + " · ".join(tags)]
    lines.append(point("基准", row["prior"]) if row["prior"] else _ABSENT[row["state"]])
    if row["current"]:
        lines.append(point("当前", row["current"]))
    d = row["delta"]
    if d:
        distance = _number(d["distance"])
        if (float(distance) > row["tolerance"] + 1e-8) != d["moved"]:
            distance = str(round(d["distance"], 9))
            if (float(distance) > row["tolerance"] + 1e-8) != d["moved"]:
                distance = str(d["distance"])
        limit = ("触发" if d["moved"] else "未触发") + f"位移阈值 {row['tolerance']} mm"
        lines.append(f"当前减基准 · ΔX {_number(d['dx'], True)}  ΔY {_number(d['dy'], True)}"
                     f" · 直线距离 {distance} mm" + (" · " + limit if d["distance"] else ""))
    return "\n".join(lines)
