"""Change exactly one design condition per temporary case. Never save a board to examples/."""
import argparse
from pathlib import Path
import json
import tempfile
import subprocess
import sys
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pinwitness import native

BASE = ROOT / "examples" / "LineCheck-A"
SOURCE = BASE / "pcb" / "PCB1.epcb2"
ARCHIVE = ROOT / "docs" / "evidence" / "faults.json"


def variant(source, where, field, before, after):
    lines = source.decode("utf-8").splitlines(keepends=True)
    raw = lines[where-1]
    head, body = raw.rstrip("\r\n").split("||",1)
    data = json.loads(body.removesuffix("|"))
    if data[field] != before:
        raise ValueError(f"Unexpected fixture at line {where}, field {field}")
    data[field] = after
    lines[where-1] = head + "||" + json.dumps(data,ensure_ascii=False,separators=(",",":")) + "|\n"
    return "".join(lines).encode("utf-8")


def capture():
    source = SOURCE.read_bytes()
    pin = native.load(BASE).pads["J5.3"].evidence
    trials = [
        ("disconnect", pin["mapping"], "padNet", "SDA", "", 1, ["disconnected"]),
        ("move", pin["component"], "x", 1800., 1810., 0, ["moved"] * 4),
        ("missing", pin["footprint"], "value", "12d6f26cd88e938a", "not-in-library", 2, []),
    ]
    cases = []
    with tempfile.TemporaryDirectory(prefix="pw-test-") as path:
        for name, line, field, old, new, expected, kinds in trials:
            payload = variant(source, line, field, old, new)
            path_in = Path(path) / (name + ".epcb2")
            path_in.write_bytes(payload)
            folder = Path(path) / name
            cmd = [sys.executable, "-X", "utf8", "-B", "-m", "pinwitness", "check",
                   str(path_in), "--base", str(BASE), "--explain", "-o", str(folder)]
            run = subprocess.run(cmd, cwd=ROOT, capture_output=True, encoding="utf-8")
            if run.returncode != expected:
                raise RuntimeError(f"{name} returned {run.returncode} instead of {expected}")
            if expected == 2:
                if folder.exists() or "封装" not in run.stderr or path_in.name not in run.stderr:
                    raise ValueError("Missing footprint was not rejected at its source")
                doc = {"issues": [], "status": "input-error"}
            else:
                doc = json.loads((folder/"report.json").read_text("utf-8"))
            issues = doc["issues"]
            if [x["kind"] for x in issues] != kinds:
                raise ValueError("Unexpected changes in " + name)
            if name == "disconnect" and not (issues[0]["key"] == "J5.3"
                    and issues[0]["new"]["net"] == "" and doc["status"] == "blocked"):
                raise ValueError("Disconnect was not localized")
            if name == "move" and not (doc["status"] == "review" and all(
                    x["mm"] == .254 and x["key"] == "J5." + str(i)
                    and x["old"]["net"] == x["new"]["net"]
                    for i,x in enumerate(issues,1))):
                raise ValueError("Motion was not distinguished from network assignment")
            cases.append(dict(case=name, change=dict(line=line,field=field,before=old,after=new),
                              file=path_in.name, sha256=sha256(payload).hexdigest(),
                              exit=run.returncode, result=doc["status"], issues=[
                                  {key:x[key] for key in ("key","kind","mm") if key in x}
                                  for x in issues],
                              stdout=run.stdout.replace(str(folder/"index.html"),"<report>/index.html").splitlines(),
                              stderr=run.stderr.splitlines()))
    if SOURCE.read_bytes() != source:
        raise ValueError("Original PCB source changed")
    return {"source": "examples/LineCheck-A/pcb/PCB1.epcb2",
            "sha256": sha256(source).hexdigest(), "cases": cases}


def main():
    parser = argparse.ArgumentParser(description="临时工程故障注入，仅读取原始工程")
    parser.add_argument("--capture",action="store_true",help="输出完整 JSON 记录")
    args = parser.parse_args()
    result = capture()
    if args.capture:
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return
    if result != json.loads(ARCHIVE.read_text("utf-8")):
        raise SystemExit("现场结果与存档不符，请用 --capture 逐项比较。")
    print("临时改动 LineCheck-A，原始文件未写入")
    for case in result["cases"]:
        line = case["change"]["line"]
        intent = {"disconnect":"J5.3 掉网，阻断接线","move":"J5 平移 0.254 mm，4 脚仅提示位移",
                  "missing":"J5 封装缺失，拒绝生成报告"}[case["case"]]
        print(f"第 {line} 行    exit {case['exit']}    {intent}")
    print("3/3  输入摘要、问题类型、行号和程序输出均与存档一致。")


if __name__ == "__main__":
    from pinwitness.__main__ import utf8_output
    utf8_output()
    main()
