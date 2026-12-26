"""Check only the two LineCheck fixtures. No EDA, Git or PinWitness import required."""
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "docs/evidence/source-manifest.json"
SHEET = "sch/Schematic1/P1.esch2"
SOURCES = [f"examples/LineCheck-{r}/{path}" for r in "AB" for path in
           (f"LineCheck-{r}.eprj3", "pcb/PCB1.epcb2", SHEET, "sch/Schematic1/Schematic1.ecfg")]
SOURCES += ["docs/evidence/A.json", "docs/evidence/B.json"]


def schematic_groups(protel):
    """Read the net blocks from the editor's Protel export."""
    groups = {}
    for block in re.findall(r"^\(\n(.*?)\n\)$", protel.replace("\r\n", "\n"), re.M | re.S):
        title, *rows = block.splitlines()
        groups[title.strip()] = {r.split()[0].replace("-", ".") for r in rows}
    return groups


def sheet_pins(blob):
    """LineCheck has a single unrotated symbol and one labelled wire per pin."""
    pins, components, attributes, starts, wires = {}, {}, {}, {}, set()
    section = symbol = None
    for number, row in enumerate(blob.decode("utf-8-sig").splitlines(), 1):
        head, payload = row.split("||", 1)
        h, d = json.loads(head), json.loads(payload.removesuffix("|"))
        kind, uid = h["type"], h.get("id")
        if kind == "DOCHEAD":
            section = d["docType"]
            if section == "SYMBOL":
                symbol = d["uuid"]
        elif section == "SYMBOL" and kind == "PIN":
            pins[uid] = d
        elif section == "SCH_PAGE" and kind == "COMPONENT":
            if d["rotation"] != 0 or d["isMirror"] is not False:
                raise ValueError(f"P1.esch2:{number} · 样板校验只支持无旋转、无镜像的插座")
            components[uid] = d
        elif section == "SCH_PAGE" and kind == "WIRE":
            wires.add(uid)
        elif section == "SCH_PAGE" and kind == "LINE":
            point = d["startX"], d["startY"]
            if point in starts:
                raise ValueError(f"P1.esch2:{number} · 样板同一接点出现多条引出线")
            starts[point] = d["lineGroup"]
        elif section in ("SYMBOL", "SCH_PAGE") and kind == "ATTR":
            key = d["parentId"], d["key"]
            if key in attributes:
                raise ValueError(f"P1.esch2:{number} · 样板属性重复 {key}")
            attributes[key] = d["value"], number
    if (len(pins), len(components), len(wires), len(starts)) != (4, 5, 20, 20):
        raise ValueError("样板应有 5 个四针插座、20 条独立引出线")
    result = {}
    for component, part in components.items():
        ref = attributes[component, "Designator"][0]
        if attributes[component, "Symbol"][0] != symbol:
            raise ValueError(f"{ref} · 原理图符号引用不匹配")
        for pin, p in pins.items():
            key = ref + "." + attributes[pin, "Pin Number"][0]
            point = part["x"] + p["x"], part["y"] + p["y"]
            wire = starts.get(point)
            if wire not in wires or key in result or p["partId"] != part["partId"]:
                raise ValueError(f"{key} · 未能匹配唯一的引出线")
            wires.remove(wire)
            result[key] = attributes[wire, "NET"]
    return result


def verify(data):
    """Verify the exact in-memory bytes destined for the offline lab."""
    manifest = json.loads(data[MANIFEST])["sha256"]
    if set(manifest) != set(SOURCES):
        raise ValueError("样板清单须包含两版原生工程及编辑器存档共 10 个文件")
    boards = {}
    for rev in "AB":
        path = f"examples/LineCheck-{rev}/{SHEET}"
        raw = sheet_pins(data[path])
        editor = json.loads(data[f"docs/evidence/{rev}.json"])["editor"]
        pads = {f"{ref}.{num}": net for ref, rows in editor["pads"].items()
                for num, net, _, _ in rows}
        groups = schematic_groups(editor["netlist"])
        if set(raw) != set(pads) or set(groups) != set(pads.values()):
            raise ValueError(f"{path} · 引脚或网络集合与编辑器存档不一致")
        for key, (net, line) in raw.items():
            if pads[key] != net or {n for n, keys in groups.items() if key in keys} != {net}:
                raise ValueError(f"{path}:{line} · {key} 原理图 {net} 与编辑器存档不一致，PCB 为 {pads[key]}")
        boards[rev] = raw
    for name in SOURCES:
        if hashlib.sha256(data[name]).hexdigest() != manifest[name]:
            raise ValueError(f"{name} · SHA-256 与样板快照不一致")
    return boards


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    try:
        result = verify({name: (ROOT / name).read_bytes() for name in [MANIFEST, *SOURCES]})
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        sys.exit(f"样板核对失败 · {exc}")
    print(f"{len(SOURCES)} 份快照摘要一致，40 个原理图引脚与编辑器存档网表、PCB 引脚表逐点一致。")
    for rev, raw in result.items():
        for key in ("J5.3", "J5.4"):
            net, line = raw[key]
            print(f"LineCheck-{rev}  {key}  {net}  P1.esch2:{line}")
