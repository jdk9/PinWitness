"""Run the same public PinWitness questions with one local GGUF, or replay saved runs."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
MODELS = json.loads((ROOT / "tools/models.json").read_bytes())
A, B = ("examples/LineCheck-" + rev for rev in "AB")
LOG = "examples/simulated-old.json"
PLAN = "8b352ac39fe8784e952c9336d4662c8112e6065052da389b08076ba0207dd2be"
CASES = [
    ("en", "Which pins changed on J5?", "changes"),
    ("en", "Where should I put the probes on this board?", "probes"),
    ("en", "Show errors in the measurement log.", "log"),
    ("en", "How many nets does the plan cover?", "coverage"),
    ("en", "What will the board cost?", "other"),
    ("zh", "J5 哪些引脚和旧版不同？", "changes"),
    ("zh", "两支表笔分别要碰哪些焊盘？", "probes"),
    ("zh", "测量日志里有哪些错误？", "log"),
    ("zh", "计划覆盖多少个网络？", "coverage"),
    ("zh", "做一块板要多少钱？", "other"),
]
FILES = ["tools/models.json", "tools/model_check.py", LOG,
         *[f"{rev}/pcb/PCB1.epcb2" for rev in (A, B)],
         *[f"{rev}/LineCheck-{rev[-1]}.eprj3" for rev in (A, B)],
         *["pinwitness/" + f for f in ("__init__.py", "__main__.py", "analysis.py", "native.py", "query.py",
                                       "lookup.py", "intent.py", "terms.tsv", "phrases.tsv", "intent.json",
                                       "bench.py", "placement.py", "pin_groups.py", "signal_groups.py",
                                       "check_selection.py", "pad_names.py", "subject.py", "plan_query.py",
                                       "change_scope.py", "row_scope.py")]]


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def archive_inputs():
    """Verify 1.1 source identities without calling the current selector the old one."""
    root = ROOT / "docs/evidence"
    manifest = json.loads((root / "v1.1-source.json").read_bytes())
    for path, digest in manifest["archives"].items():
        if sha(root / path) != digest:
            raise ValueError(f"Changed historical archive: {path}")
    for path, digest in manifest["inputs"].items():
        if path in ("pinwitness/native.py", "pinwitness/analysis.py"):
            # Starting in 1.7 the parser and lock checks changed. Check the
            # actual historical bytes, kept as inert text, against the original digest.
            source = root / "v1.1-core" / (Path(path).name + ".txt")
        elif path.startswith("examples/") or path == "tools/models.json":
            source = ROOT / path
        else:
            continue
        if sha(source) != digest:
            raise ValueError(f"Historical input differs: {path}")
    return manifest["inputs"]


def valid(topic, code, reply):
    """Independent expectations for these fixtures. Well-formed output alone never passes."""
    if reply.get("topic") != topic or reply.get("raw", "").strip() != topic:
        return False
    e = reply.get("evidence")
    if topic == "other":
        return code == 2 and "evidence" in reply and e is None and not reply.get("text")
    if code != 0 or reply.get("plan") != PLAN or reply.get("status") != "blocked":
        return False
    if topic == "changes":
        return [(i["kind"], i["key"], i["old"]["net"], i["new"]["net"],
                 i["old"]["evidence"]["mapping"], i["new"]["evidence"]["mapping"]) for i in e] == [
            ("swap", "J5.3", "SDA", "SCL", 249, 249), ("swap", "J5.4", "SCL", "SDA", 250, 250)]
    if topic == "probes":
        return e == {"J5.3": dict(anchors=["J4.4", "J4.3"], current="P012", previous="W001", nets=["SCL", "SDA"]),
                     "J5.4": dict(anchors=["J4.3", "J4.4"], current="P016", previous="W002", nets=["SDA", "SCL"])}
    if topic == "log":
        return (e["status"] == "failed" and e["failed"] == ["P012", "W001"] and e["tested"] == 2
                and len(e["pending"]) == 22 and e["mismatches"] == [
                    dict(id="P012", a="J4.4", b="J5.3", expected="closed", recorded="open"),
                    dict(id="W001", a="J4.3", b="J5.3", expected="open", recorded="closed")])
    if topic == "coverage":
        return [e[k] for k in ("totalNets", "accessible", "naive", "joins", "isolate", "possible", "extra")] == [
            4, 20, 40, 16, 6, 6, 2] and len(e["selected"]) == 4
    return False


def score(case, row):
    lang, question, expected = case
    if (row["language"], row["question"], row["expected"]) != case:
        raise ValueError("Question set or order changed")
    try:
        return valid(expected, row["exit"], row["reply"])
    except (TypeError, AttributeError, KeyError, IndexError):
        return False


def evaluate(name, hashes, runner, model):
    if sha(model) != MODELS[name]["sha256"]:
        raise ValueError("GGUF SHA-256 mismatch")
    env = subprocess.run([str(runner), "--version"], capture_output=True, timeout=15, check=True)
    version = next(line for line in (env.stderr + env.stdout).decode().splitlines() if "version:" in line)
    rows = []
    for lang, question, expected in CASES:
        cmd = [sys.executable, "-B", "-X", "utf8", "-m", "pinwitness", "ask", B, "--base", A,
               "--log", LOG, "--question", question, "--runner", str(runner), "--model", str(model), "--json"]
        run = subprocess.run(cmd, cwd=ROOT, capture_output=True, encoding="utf-8", timeout=110)
        # Preserve the literal model output and the actual structured answer, never local paths.
        reply = json.loads(run.stdout) if run.stdout.strip() else {}
        row = dict(language=lang, question=question, expected=expected, exit=run.returncode, reply=reply)
        row["passed"] = score((lang, question, expected), row)
        rows.append(row)
        print(name, lang, expected, "->", reply.get("topic", "error"), row["passed"], flush=True)
    return dict(model=MODELS[name], inputs=hashes, runtime=version, python=platform.python_version(),
                system=platform.system(), machine=platform.machine(), results=rows)


def verify(name, hashes, doc):
    if doc["inputs"] != hashes or doc["model"] != MODELS[name] or len(doc["results"]) != len(CASES):
        raise ValueError(f"{name}: input, model or question count changed")
    count = {"en": 0, "zh": 0}
    for case, row in zip(CASES, doc["results"]):
        passed = score(case, row)
        if row["passed"] is not passed:
            raise ValueError(f"{name}: score mismatch")
        count[case[0]] += passed
    print(name, "EN", count["en"], "/", sum(lang == "en" for lang, _, _ in CASES),
          " ZH", count["zh"], "/", sum(lang == "zh" for lang, _, _ in CASES))
    return sum(count.values()) == len(CASES)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true", help="Rescore existing records without running inference")
    mode.add_argument("--name", choices=MODELS)
    p.add_argument("--runner", type=Path, help="Local llama-completion")
    p.add_argument("--model", type=Path, help="Exact model file listed in tools/models.json")
    p.add_argument("--out", type=Path, help="New local JSON file, never overwritten")
    args = p.parse_args()
    hashes = {f: sha(ROOT / f) for f in FILES}
    if args.verify:
        hashes = archive_inputs()
        for name in MODELS:
            verify(name, hashes, json.loads((ROOT / f"docs/evidence/models/{name}.json").read_bytes()))
        print("v1.1.0 archived scores match. No inference was run.")
        return 0
    if not all((args.runner, args.model, args.out)) or args.out.exists() or args.out.suffix != ".json":
        p.error("Provide --runner, --model and a fresh --out *.json path")
    if args.runner.name not in ("llama-completion", "llama-completion.exe"):
        p.error("Specify the trusted llama-completion executable")
    doc = evaluate(args.name, hashes, args.runner.absolute(), args.model.absolute())
    with args.out.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return 0 if verify(args.name, hashes, doc) else 1


if __name__ == "__main__":
    raise SystemExit(main())
