"""Generate self-contained, network-free reports."""
import csv
from io import StringIO
import json
from importlib.resources import files


def _literal(v):
    # A net label can begin with '+'. Protect spreadsheets from formula execution.
    return "'"+v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "@", "-", "\t", "\r")) else v


def table(doc):
    f = StringIO(newline="")
    f.write("\ufeff")
    w = csv.writer(f)
    w.writerow(["步骤","预期","测点 A","网络 A","X A (mm)","Y A (mm)","测点 B","网络 B","X B (mm)","Y B (mm)","间距 (mm)","人工记录","线序固定点","配对步骤","参照网络","计划指纹"])
    paired = {}
    for pin, match in doc["plan"].get("diagnosis", {}).items():
        now, before = match["current"], match["previous"]
        paired[now] = (pin,before,"新版")
        paired[before] = (pin,now,"旧版")
    for s in doc["plan"]["steps"]:
        row = [s["id"],"通" if s["kind"]=="join" else "断"]
        for key in (s["a"],s["b"]):
            p = doc["pads"][key]
            row.extend((key,p["net"],p["x"],p["y"]))
        row.extend((s["distance"],"",*paired.get(s["id"], ("","","")),doc["plan"]["id"]))
        w.writerow([_literal(v) for v in row])
    return f.getvalue()


def html(doc):
    raw = json.dumps(doc, ensure_ascii=False, separators=(",",":"), allow_nan=False)
    safe = raw.replace("&", "\\u0026").replace("<","\\u003c").replace(">","\\u003e")
    template = files("pinwitness").joinpath('view.html').read_text(encoding="utf-8")
    return template.replace("/*DATA*/", safe, 1)
