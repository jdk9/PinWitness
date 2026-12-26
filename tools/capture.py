"""Capture real console inputs/outputs for the demo. Works without an EDA session."""
from pathlib import Path
import json
import subprocess
import sys
import argparse
from hashlib import sha256

ROOT = Path(__file__).resolve().parent.parent
A,B = ("examples/LineCheck-"+s for s in "AB")
J = "examples/simulated-old.json"
CASES = [
    (0, ["check", A, "--base", A, "-o", "reports/ok"]),
    (1, ["check", B, "--base", A, "--diagnose", "-o", "reports/diagnose"]),
    (0, ["check", A+"/pcb/PCB1.epcb2", "--face", "bottom", "--skip", "J1.3",
         "--net", "SDA", "--net", "SCL", "--isolation", "-1", "-o", "reports/partial"]),
    (4, ["audit", "reports/diagnose/report.json", J]),
    (2, ["audit", "reports/ok/report.json", J]),
]


def capture():
    runs = []
    for code, args in CASES:
        run = subprocess.run([sys.executable,"-B","-X","utf8","-m","pinwitness",*args],
                             cwd=ROOT, capture_output=True, encoding="utf-8")
        if run.returncode != code:
            raise SystemExit(f"Unexpected result for {args} {run.returncode} {run.stderr}")
        runs.append(dict(argv=["python3","-m","pinwitness"]+args,
                         exit=code, stdout=run.stdout.splitlines(), stderr=run.stderr.splitlines()))
    paths = [f"{folder}/pcb/PCB1.epcb2" for folder in (A,B)] + [J]
    return dict(inputs={p:sha256((ROOT/p).read_bytes()).hexdigest() for p in paths},
                note="网页记录来自手工注入的两条模拟输入。命令按通用 python3 名称记录。",
                cases=runs)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    from pinwitness.__main__ import utf8_output
    utf8_output()
    parser=argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true", help="Compare to archived console evidence")
    args=parser.parse_args()
    result=capture()
    if args.verify:
        archived=json.loads((ROOT/"docs"/"evidence"/"console.json").read_text("utf-8"))
        # argparse paths in the labels use the platform's separator.
        for r in result["cases"]:
            r["stdout"]=[line.replace("\\","/") if line.startswith("打开 ") else line for line in r["stdout"]]
        if result!=archived:
            sys.exit("录制输入或结果不一致，请核对版本、文件换行及逐项输出。")
        print("5/5  输入文件摘要、退出码、标准输出与错误输出均与录像依据相同。")
    else:
        print(json.dumps(result,indent=2,ensure_ascii=False))
