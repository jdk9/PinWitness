"""Read folder projects and native PCB record streams. All public coordinates are in mm."""
from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple
import hashlib
import json
import lzma
import math
import re
import zipfile
import zlib

MIL = 0.0254
MAX_BYTES = 64 * 1024 * 1024


class BoardError(ValueError):
    """A diagnostic which can be shown to a board designer."""


class Atom(NamedTuple):
    line: int
    key: str
    data: dict


@dataclass(frozen=True)
class Pad:
    key: str
    ref: str
    num: str
    net: str
    x: float
    y: float
    face: str
    diameter: float
    hole: float
    evidence: dict


@dataclass
class Board:
    name: str
    source: str
    digest: str
    pads: dict
    outlines: list
    traces: list
    holes: list
    notes: list


def natural(s):
    return (tuple((0, int(x)) if x.isdecimal() else (1, x.casefold())
                  for x in re.split(r"(\d+)", s)), s)


def _decoder(where):
    def unique(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                raise BoardError(f"{where} · 重复字段 {k}")
            out[k] = v
        return out
    def not_number(value):
        raise BoardError(f"{where} · 无效 JSON 数字 {value}")
    return json.JSONDecoder(object_pairs_hook=unique, parse_constant=not_number)


def _decode(blob, where):
    try:
        raw = blob.decode("utf-8-sig") if isinstance(blob,bytes) else blob
        return _decoder(where).decode(raw)
    except (ValueError, RecursionError) as ex:
        if isinstance(ex, BoardError):
            raise
        raise BoardError(f"{where} · JSON 解析失败") from ex


def _text(value, where, empty=False):
    if not isinstance(value, str) or (not empty and not value.strip()):
        raise BoardError(f"{where} · 必须是有效字符串")
    if len(value) > 512 or any(ord(c) < 32 or 0xd800 <= ord(c) <= 0xdfff for c in value):
        raise BoardError(f"{where} · 字段超长或含控制字符")
    return value


def _float(d, key, loc):
    if not isinstance(d, dict):
        raise BoardError(f"{loc} · {key} 缺少对应图元对象")
    n = d.get(key)
    if type(n) not in (int, float) or not -1e8 <= n <= 1e8:
        raise BoardError(f"{loc} · {key} 缺失或非有限坐标")
    return n


def _read(path):
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise BoardError(f"{path.name} · 文件不存在或超过 64 MiB")
    return path.read_bytes()


def _label(value):
    # A PCB title comes from the input stream, not from a trusted file picker.
    if (isinstance(value, str) and value.isprintable() and value.strip()
            and len(value) <= 128 and not any(x in value for x in ("/", "\\", ":"))):
        return value
    return ""


def _selection_error(option, available, count):
    choices = []
    for uid, title in available[:20]:
        title, uid = _label(title), _label(uid)
        if title or uid:
            choices.append(f"{title}（{uid}）" if title and uid else title or uid)
    note = "。可选 " + " / ".join(choices) if choices else ""
    if len(available) > 20:
        note += f"（仅列前 20 块，共 {len(available)} 块）"
    return BoardError(f"找到 {count} 个匹配的 PCB，请用 {option} 指定唯一的 PCB 名称或 UUID{note}")


def _project_name(project, available, uid):
    """Include the selected board when an index or a stream contains several."""
    if len(available) > 1:
        title = next(t for k, t in available if k == uid)
        unique = _label(title) and sum(t == title for _, t in available) == 1
        part = title if unique else _label(uid)
        if part:
            return f"{project} · {part}"
    return project


def revision_labels(doc):
    """Disambiguate identical filenames only for presentation, never for matching."""
    base = doc.get("baseline")
    old, new = base["name"] if base else None, doc["name"]
    if base and old == new and base["digest"] != doc["digest"]:
        old += "〔" + base["digest"][:12] + "〕"
        new += "〔" + doc["digest"][:12] + "〕"
    return old, new


def _source(path, selector, option="--board"):
    """Resolve via the official profile.pcbs index. Never guess among several boards."""
    if path.is_dir():
        indexes = list(path.glob("*.eprj3"))
        if len(indexes) != 1:
            raise BoardError("目录中应有且仅有一个 .eprj3 索引")
        path = indexes[0]
    suffix = path.suffix.lower()
    if suffix == ".eprj3":
        data = _decode(_read(path), path.name)
        profile = data.get("profile") if isinstance(data, dict) else None
        pcbs = profile.get("pcbs") if isinstance(profile, dict) else None
        if not isinstance(pcbs, dict) or not pcbs or not all(isinstance(v, dict) for v in pcbs.values()):
            raise BoardError("索引缺少 profile.pcbs，无法定位电路板")
        available = [(k, v.get("title")) for k, v in pcbs.items()]
        selected = [(k, v) for k, v in pcbs.items() if selector is None or selector in (k, v.get("title"))]
        if len(selected) != 1:
            raise _selection_error(option, available, len(selected))
        uid, spec = selected[0]
        title = _text(spec.get("title"), "PCB.title")
        if any(s in title for s in ("\\", "/", ":", "\0")) or title in (".", ".."):
            raise BoardError("不合法的 PCB 文件名")
        if spec.get("uuid", uid) != uid:
            raise BoardError("索引的 PCB UUID 自相矛盾")
        child = path.parent / "pcb" / (title + ".epcb2")
        if child.resolve().parent != path.parent.resolve() / "pcb":
            raise BoardError("PCB 文件须在本工程 pcb 目录内")
        return _read(child), child.name, uid, _project_name(path.stem, available, uid)
    if suffix == ".epcb2":
        return _read(path), path.name, selector, path.stem
    if suffix == ".epro2":
        try:
            with zipfile.ZipFile(path) as archive:
                items = [e for e in archive.infolist() if e.filename.lower().endswith(".epru")]
                if len(items) != 1 or items[0].file_size > MAX_BYTES:
                    raise BoardError("epro2 应含唯一且不超过 64 MiB 的 .epru")
                with archive.open(items[0]) as reader:
                    blob = reader.read(MAX_BYTES + 1)
                if len(blob) > MAX_BYTES:
                    raise BoardError("epru 超过 64 MiB")
                # An archive produced on Windows may carry backslashes even when read on Unix.
                filename = Path(items[0].filename.replace("\\", "/")).name
                return blob, filename, selector, path.stem
        except (RuntimeError, zipfile.BadZipFile, NotImplementedError, EOFError,
                zlib.error, lzma.LZMAError, OSError) as ex:
            raise BoardError("无法读取 epro2 归档") from ex
    raise BoardError("请选择 .eprj3、工程目录、.epcb2 或 .epro2")


def documents(blob, filename):
    """Replay by document-local atom key. Empty payloads are editor tombstones."""
    docs = {}
    current = None
    selected = {"COMPONENT", "ATTR", "PAD", "PAD_NET", "META", "POLY", "LINE", "NET"}
    try:
        text = blob.decode("utf-8-sig")
    except UnicodeError as ex:
        raise BoardError(f"{filename} · 记录流必须是 UTF-8") from ex
    for line, raw in enumerate(text.split("\n"), 1):
        raw = raw.strip()
        if not raw:
            continue
        where = f"{filename}:{line}"
        try:
            header, end = _decoder(where).raw_decode(raw)
        except BoardError:
            raise
        except (ValueError, RecursionError) as ex:
            raise BoardError(f"{where} · 无法解析记录头") from ex
        if not isinstance(header, dict) or raw[end:end+2] != "||":
            raise BoardError(f"{where} · 缺少记录分隔符 ||")
        kind = _text(header.get("type"), where)
        payload = raw[end+2:].removesuffix("|")
        obj = _decode(payload, where) if payload else None
        if kind == "DOCHEAD":
            if not isinstance(obj, dict):
                raise BoardError(f"{where} · 无效 DOCHEAD")
            current = (_text(obj.get("docType"), where), _text(obj.get("uuid"), where))
            if current[0] in ("FOOTPRINT", "PCB") and current in docs:
                raise BoardError(f"{where} · 文档 UUID 重复，拒绝猜测")
            docs[current] = {}
            continue
        if not current:
            raise BoardError(f"{where} · 记录不在 DOCHEAD 内")
        if current[0] not in ("FOOTPRINT", "PCB") or kind not in selected:
            continue
        ident = _text(header.get("id"), where)
        bucket = docs[current]
        if not payload:
            bucket.pop((kind, ident), None)
        elif isinstance(obj, dict):
            bucket[kind, ident] = Atom(line, ident, obj)
        else:
            raise BoardError(f"{where} · {kind} 数据应为对象")
    return docs


def _atoms(doc, name):
    return [atom for (kind, _), atom in doc.items() if kind == name]


def _mm(n):
    return round(n * MIL, 5)


def _pair(data, x, y, loc):
    return [_mm(_float(data, k, loc)) for k in (x, y)]


def _drawing(doc, notes):
    outlines, traces, holes = [], [], []
    for a in _atoms(doc, "LINE"):
        v = a.data
        if v.get("layerId") in (1, 2, 11):
            points = [_pair(v, "startX", "startY", a.line), _pair(v, "endX", "endY", a.line)]
            if v["layerId"] == 11:
                outlines.append(points)
            else:
                traces.append(dict(pts=points, layer=v["layerId"], net=v.get("netName", "")))
    for a in _atoms(doc, "POLY"):
        if a.data.get("layerId") != 11:
            continue
        path = a.data.get("path")
        if not isinstance(path, list):
            continue
        xy = [v for v in path if v != "L"]
        if len(xy) < 4 or len(xy) % 2 or any(type(v) not in (int, float) or not -1e8 < v < 1e8 for v in xy):
            notes.append(f"第 {a.line} 行含非折线轮廓，未描绘该段")
            continue
        outlines.append([[_mm(x), _mm(y)] for x, y in zip(xy[::2], xy[1::2])])
    for a in _atoms(doc, "PAD"):
        v = a.data
        if v.get("netName") or v.get("plated") is not False or not v.get("hole"):
            raise BoardError(f"第 {a.line} 行 · 存在游离电气焊盘，请先归入封装")
        width = _mm(_float(v["hole"], "width", a.line))
        if width <= 0:
            raise BoardError(f"第 {a.line} 行 · 非金属化孔径无效")
        holes.append(_pair(v, "centerX", "centerY", a.line) + [width])
    if not outlines:
        notes.append("未识别折线板框，仅显示焊盘定位图")
    return outlines, traces, holes


def _check_sites(pads, filename):
    """Compare final probe coordinates on each face. This is not a clearance check."""
    occupied = {}
    for pad in pads.values():
        if not pad.net:
            continue
        faces = ("top", "bottom") if pad.face == "both" else (pad.face,)
        for face in faces:
            first = occupied.setdefault((face, pad.x, pad.y), pad)
            if first.net != pad.net:
                side = "顶面" if face == "top" else "底面"
                raise BoardError(f"{filename}:{pad.evidence['mapping']} · {pad.key} 与 {first.key}"
                                 f"（第 {first.evidence['mapping']} 行）分属不同网络，{side}中心重合，无法分别落针")


def load(path, board=None, *, baseline=False):
    """Map component attributes and PAD_NET tuples irrespective of record order."""
    path = Path(path)
    from_index = path.is_dir() or path.suffix.lower() == ".eprj3"
    option = "--base-board" if baseline else "--board"
    blob, filename, selector, project = _source(path, board, option)
    docs = documents(blob, filename)
    choices, available = [], []
    for (kind, uid), doc in docs.items():
        if kind == "PCB":
            title = next((a.data.get("title") for a in _atoms(doc, "META")), None)
            available.append((uid, title))
            if selector is None or selector == uid or (not from_index and selector == title):
                choices.append((uid, doc))
    if len(choices) != 1:
        if from_index:
            raise BoardError(f"{filename} · PCB UUID 与工程索引不符，请核对原工程")
        if not available:
            raise BoardError(f"{filename} · 文件中没有 PCB 文档")
        raise _selection_error(option, available, len(choices))
    uid, doc = choices[0]
    if not from_index:
        project = _project_name(project, available, uid)
    notes = []
    attr = defaultdict(dict)
    for a in _atoms(doc, "ATTR"):
        key, pid = a.data.get("key"), a.data.get("parentId")
        if key not in ("Footprint", "Designator"):
            continue
        pid = _text(pid, f"{filename}:{a.line}")
        if key in attr[pid]:
            raise BoardError(f"{filename}:{a.line} · {key} 属性重复")
        attr[pid][key] = a
    mapped = {}
    for a in _atoms(doc, "PAD_NET"):
        w = f"{filename}:{a.line}"
        k = _decode(a.key, w)
        if not isinstance(k, list) or len(k) != 4 or k[0] != "PAD_NET" or not all(isinstance(t,str) for t in k):
            raise BoardError(f"{w} · 无效 PAD_NET 组合键")
        key = tuple(k[1:])
        if key in mapped:
            raise BoardError(f"{w} · 重复 PAD_NET")
        mapped[key] = a
    refs = set()
    pads = {}
    for c in _atoms(doc, "COMPONENT"):
        loc = f"{filename}:{c.line}"
        props = attr.pop(c.key, {})
        if not {"Footprint", "Designator"}.issubset(props):
            raise BoardError(f"{loc} · 元件缺少位号或封装属性")
        ref = _text(props["Designator"].data.get("value"), loc)
        if ref.casefold() in refs or "?" in ref:
            raise BoardError(f"{loc} · 重复或未分配位号 {ref}")
        refs.add(ref.casefold())
        fp_id = _text(props["Footprint"].data.get("value"), loc)
        fp = docs.get(("FOOTPRINT", fp_id))
        if not fp or not _atoms(fp, "PAD"):
            raise BoardError(f"{loc} · {ref} 缺失封装或无焊盘 {fp_id}")
        if type(c.data.get("layerId")) is not int or c.data["layerId"] != 1 or c.data.get("layerIdReplacements"):
            raise BoardError(f"{loc} · {ref} 位于底面或有层替换，当前版本不猜测镜像")
        cx, cy = [_float(c.data, s, loc) for s in ("x", "y")]
        angle = math.radians(_float(c.data, "angle", loc))
        co, si = math.cos(angle), math.sin(angle)
        for p in _atoms(fp, "PAD"):
            v = p.data
            ploc = f"{filename}:{p.line}"
            if type(v.get("layerId")) is not int or ("plated" in v and type(v["plated"]) is not bool):
                raise BoardError(f"{ploc} · 焊盘层或金属化字段无效")
            hole = _float(v["hole"], "width", ploc) if v.get("hole") is not None else 0
            if hole > 0 and v.get("plated") is False and not v.get("num"):
                if _mm(hole) <= 0:
                    raise BoardError(f"{ploc} · 非金属化孔径无效")
                continue
            num = _text(v.get("num"), ploc)
            name = f"{ref}.{num}"
            if name in pads:
                raise BoardError(f"{ploc} · 重复物理脚 {name}，请给多焊盘脚独立编号")
            a = mapped.pop((c.key, num, p.key), None) or mapped.pop((c.key, num, ""), None)
            if not a:
                raise BoardError(f"{loc} · {name} 无相符 PAD_NET 记录，不能视作未接")
            net = _text(a.data.get("padNet"), f"{filename}:{a.line} · {name}", empty=True)
            if net and not net.strip():
                raise BoardError(f"{filename}:{a.line} · {name} 网络名称仅含空格")
            x, y = [_float(v, s, ploc) for s in ("centerX", "centerY")]
            face = {1:"top", 2:"bottom", 12:"both"}.get(v.get("layerId"))
            if not face or (hole and v.get("plated") is not True):
                raise BoardError(f"{ploc} · {name} 层或孔类型不支持")
            shape = v.get("defaultPad")
            if not isinstance(shape, dict):
                raise BoardError(f"{ploc} · {name} 无可判定铜面")
            diameter = min(_float(shape, "width", ploc), _float(shape, "height", ploc))
            # Native single-layer SMD pads can carry a ROUND placeholder of width 0.
            if (_mm(diameter) <= 0 or hole < 0 or (face == "both" and _mm(hole) <= 0)
                    or (face != "both" and hole > 0)):
                raise BoardError(f"{ploc} · {name} 焊盘尺寸或孔径无效")
            if face == "both" and _mm(hole) >= _mm(diameter):
                raise BoardError(f"{ploc} · {name} 孔宽不小于焊盘短边，无法按圆孔确认可接触的铜环")
            evidence = dict(component=c.line, designator=props["Designator"].line,
                            footprint=props["Footprint"].line, pad=p.line, mapping=a.line)
            pads[name] = Pad(name, ref, num, net, _mm(cx + co*x - si*y),
                             _mm(cy + si*x + co*y), face, _mm(diameter), _mm(hole), evidence)
    if mapped:
        raise BoardError(f"{filename}:{next(iter(mapped.values())).line} · 存在孤立 PAD_NET")
    if attr:
        raise BoardError(f"{filename} · 存在未关联的位号或封装")
    if not pads or not any(p.net for p in pads.values()):
        raise BoardError(f"{filename} · 不含有效电气网络，拒绝输出空白通过报告")
    _check_sites(pads, filename)
    outlines, traces, holes = _drawing(doc, notes)
    digest = hashlib.sha256(blob + b"\x00" + uid.encode()).hexdigest()
    return Board(project, filename, digest, dict(sorted(pads.items(), key=lambda x:natural(x[0]))),
                 outlines, traces, holes, notes)
