"""Build a portable zipapp and an isolated agent skill using the standard library."""
from pathlib import Path
import hashlib
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
ENGINE = ("__init__.py", "__main__.py", "analysis.py", "native.py", "query.py", "lookup.py", "intent.py", "bench.py",
          "pin_groups.py", "signal_groups.py", "check_selection.py", "pad_names.py",
          "subject.py", "plan_query.py", "change_scope.py", "row_scope.py",
          "phrases.tsv", "terms.tsv", "intent.json", "placement.py", "render.py", "view.html", "desk.py", "desk.html", "desk.js", "selector.js")
SKILL = "pinwitness-review"


def pack(target, data):
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as z:
        for name, value in sorted(data.items()):
            info = ZipInfo(name, (2026, 12, 27, 0, 0, 0))  # reproducible package metadata
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, value, compress_type=ZIP_DEFLATED, compresslevel=9)
    print(hashlib.sha256(target.read_bytes()).hexdigest(), target.name)


def build():
    OUT.mkdir(exist_ok=True)
    source = {f"pinwitness/{n}":(ROOT/"pinwitness"/n).read_bytes() for n in ENGINE}
    source["__main__.py"] = b"from pinwitness.__main__ import main\nraise SystemExit(main())\n"
    source["LICENSE"] = (ROOT/"LICENSE").read_bytes()
    target = OUT / "pinwitness.pyz"
    pack(target, source)
    skill = {f"{SKILL}/{p}":(ROOT/"skills"/SKILL/p).read_bytes()
             for p in ("SKILL.md","agents/openai.yaml","scripts/pw.py")}
    skill[f"{SKILL}/scripts/pinwitness.pyz"] = target.read_bytes()
    skill[f"{SKILL}/LICENSE"] = source["LICENSE"]
    archive = OUT / f"{SKILL}.zip"
    pack(archive, skill)
    with tempfile.TemporaryDirectory(prefix="pw-build-") as tmp:
        d = Path(tmp)
        with ZipFile(archive) as z:
            z.extractall(d)
        for i, tool in enumerate((target, d/SKILL/"scripts"/"pw.py")):
            out = d / ("测试报告 " + str(i))
            entry = [sys.executable, "-I", "-X", "utf8", str(tool)]
            cmd = [*entry, "check", str(ROOT/"examples"/"LineCheck-B"),
                   "--base", str(ROOT/"examples"/"LineCheck-A"), "--diagnose", "-o", str(out)]
            run = subprocess.run(cmd, cwd=d, capture_output=True)
            if run.returncode != 1 or not (out/"index.html").is_file():
                raise RuntimeError(run.stderr.decode(errors="replace") or "Expected a swap report")
            audit = subprocess.run([*entry, "audit", str(out/"report.json"),
                                    str(ROOT/"examples"/"simulated-old.json")], cwd=d, capture_output=True)
            if audit.returncode != 4 or b"W001" not in audit.stdout:
                raise RuntimeError("Bundled audit rejected its matching simulated log")
    print("OK  portable CLI + unpacked skill")


if __name__ == "__main__":
    build()
