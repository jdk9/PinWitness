"""Run seven reproducible console cases. All measurements here are simulations."""
from __future__ import annotations
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
A, B = "examples/LineCheck-A", "examples/LineCheck-B"
EP = A + "/pcb/PCB1.epcb2"
SIM = "examples/simulated-old.json"


def run(label, code, *args):
    print("\n" + label + "\n$ python3 -m pinwitness " + " ".join(args), flush=True)
    proc = subprocess.run([sys.executable, "-X", "utf8", "-B", "-m", "pinwitness", *args],
                          cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          encoding="utf-8")
    print(proc.stdout.strip())
    if proc.returncode != code:
        raise SystemExit(f"失败，期望返回 {code}，实际为 {proc.returncode}")
    print(f"✓ exit {code}")
    return proc.stdout


def report(path, status, counts):
    d = json.loads((ROOT / path / "report.json").read_text(encoding="utf-8"))
    s = d["plan"]["summary"]
    actual = tuple(s[k] for k in ("total", "naive", "joins", "isolate", "possible"))
    if d["status"] != status or actual != counts:
        raise SystemExit(f"报告未达到预期 {path} {actual}")
    return d


def main():
    print("板证 · 7 个离线案例 · 记录为测试输入，无实物结论")
    run("01  同版比对", 0, "check", A, "--base", A, "-o", "reports/ok")
    report("reports/ok", "compatible", (20,40,16,6,6))
    run("02  两脚互换", 1, "check", B, "--base", A, "-o", "reports/swap")
    diff = report("reports/swap", "blocked", (20,40,16,6,6))
    if {(i["key"],i["kind"]) for i in diff["issues"]} != {("J5.3","swap"),("J5.4","swap")}:
        raise SystemExit("未正确捕捉 J5 互换")
    run("03  只测两条信号，改为底面并排除 J1.3", 0, "check", EP,
        "--face", "bottom", "--skip", "J1.3", "--net", "SDA", "--net", "SCL",
        "--isolation", "-1", "-o", "reports/partial")
    part = report("reports/partial","uncompared",(20,16,7,1,1))["plan"]
    if part["summary"]["hidden"] != ["J1.3"] or part["face"] != "bottom":
        raise SystemExit("不可测点或底面选择不符")
    run("04  双参照线序诊断", 1, "check", B, "--base", A, "--diagnose", "-o", "reports/diagnose")
    plan = report("reports/diagnose","blocked",(20,40,16,6,6))["plan"]
    if plan["diagnosis"]["J5.3"]["anchors"] != ["J4.4","J4.3"] or len(plan["steps"]) != 24:
        raise SystemExit("参照脚或步骤数量不符")
    out = run("05  网页模拟旧线序，预期发现两项异常", 4, "audit", "reports/diagnose/report.json", SIM)
    if json.loads(out)["failed"] != ["P012","W001"]:
        raise SystemExit("错报或漏报模拟异常")
    run("06  拒绝把记录填回另一版", 2, "audit", "reports/ok/report.json", SIM)
    with tempfile.TemporaryDirectory(prefix="pw-spec-", dir=ROOT/"reports") as tmp:
        spec = (Path(tmp)/"J5.json").relative_to(ROOT).as_posix()
        run("07a  只冻结原版 J5", 0, "lock", A, "--ref", "J5", "-o", spec)
        run("07b  用规格独立复核", 1, "check", B, "--lock", spec, "--diagnose", "-o", "reports/connector")
        locked = report("reports/connector","blocked",(20,40,16,6,6))
        if locked["baseline"]["refs"] != ["J5"] or locked["plan"]["id"] != plan["id"]:
            raise SystemExit("锁定复核或实际测试点集不同")
    print("\n7/7 符合预期。打开 reports/diagnose/index.html 查看线序诊断。")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    from pinwitness.__main__ import utf8_output
    utf8_output()
    main()
