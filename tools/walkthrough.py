"""Replay the bilingual demonstration with the same standard-library CLI as the offline kit."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT/"docs/evidence/walkthrough.json"
LINE = ("examples/LineCheck-B", "--base", "examples/LineCheck-A", "--log")
RIBBON = ("examples/ribbon-test/G.epcb2", "--base", "examples/ribbon-test/F.epcb2",
          "--skip", "K11.6", "--skip", "K33.3", "--skip", "K44.7", "--isolation", "5",
          "--log", "examples/ribbon-test/readings.json")
BOARDS = {"forward": (*LINE, "examples/simulated-old.json"),
          "conflict": (*LINE, "examples/simulated-conflict.json"), "ribbon": RIBBON}
CASES = (
    ("forward", "P012 应该响吗？", "probes"),
    ("forward", "P012 实测响了吗？", "log"),
    ("conflict", "W002 的填报有没有矛盾？", "log"),
    ("ribbon", "F 版 K44@SYNC_P 和 K33.10 应该导通吗？", "probes"),
    ("ribbon", "W001 和 P022 哪支表笔可以不动？", "probes"),
    ("ribbon", "K11.6 为什么碰不到？", "coverage"),
    ("ribbon", "How many planned checks use the SYNC_P pin on K44 from rev F?", "coverage"),
    ("ribbon", "排线还接着，能直接量 P022 吗？", "other"),
)


def validate(runs):
    expected, observed, contradictory, old, pair, access, count, stop = [r["reply"] for r in runs]
    same, = expected["detail"]
    issue, = contradictory["detail"]
    change, = old["designs"]
    point, = access["pins"]
    queried, = count["pins"]
    if not (same == observed["detail"][0] and same["id"] == "P012" and
            (same["expected"], same["recorded"]) == ("closed","open") and
            issue["id"] == "W002" and issue["result"] == "match" and issue["conflict"] and
            contradictory["evidence"]["conflicts"] == dict(open=["W002"], path=["P012","W001","P016"]) and
            change["step"] == "W001" and change["keys"] == ["K33.10","K44.10"] and
            (change["prior"]["expected"], change["current"]["expected"]) == ("closed","open") and
            pair["joint"]["fixed"] == "K44.10" and pair["patterns"][0]["pattern"] == "baseline" and
            point["key"] == "K11.6" and point["excluded"] and point["wrongFace"] and not point["steps"] and
            queried["key"] == "K44.10" and queried["steps"] and
            stop == dict(topic="other", evidence=None) and "裸板" in runs[-1]["stderr"]):
        raise ValueError("Unexpected step, evidence, exclusion or refusal in the demonstration")


def capture(archive=None):
    rows = []
    for scene, question, topic in CASES:
        tail = ["ask", *BOARDS[scene], "--question", question, "--json"]
        command = ["-m","pinwitness"] if archive is None else [str(archive)]
        job = subprocess.run([sys.executable, "-B", "-X", "utf8", *command, *tail],
                             cwd=ROOT, capture_output=True, encoding="utf-8", timeout=30)
        reply = json.loads(job.stdout)
        if (job.returncode != (2 if topic == "other" else 0) or reply.get("topic") != topic
                or bool(job.stderr) != (topic == "other")):
            raise ValueError("Unexpected result for "+question)
        rows.append(dict(scene=scene, argv=["python3","-m","pinwitness",*tail],
                         reply=reply, stderr=job.stderr, exit=job.returncode))
    validate(rows)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pyz", type=Path, help="Verify an existing offline CLI against the same answers")
    option = parser.add_mutually_exclusive_group(required=True)
    option.add_argument("--out", type=Path, help="Write a new JSON file")
    option.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    rows = capture(args.pyz.resolve() if args.pyz else None)
    if args.verify:
        if json.loads(ARCHIVE.read_bytes()) != rows:
            raise ValueError("The archived demonstration differs from the current CLI")
    else:
        with args.out.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(rows, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    for row in rows:
        print(row["reply"]["topic"], row["exit"], row["argv"][-2])


if __name__ == "__main__":
    main()
