"""Look up evidence. Only the topic selector is allowed to see the question."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile

from .native import BoardError

TOPICS = {"changes": "接口变化", "probes": "双表笔步骤", "log": "测量记录", "coverage": "检查范围"}
PROMPT = """Classify each circuit board question as changes (pinout), probes (test points), log (recorded faults), coverage (test counts), or other (unrelated).
Show me the pin changes. -> changes
Show me the failed readings. -> log
How many tests are needed? -> coverage
Where do the multimeter probes go? -> probes
What is the price? -> other
Did the pin assignments change? -> changes
Which pads should I touch? -> probes
What errors are in my measurement log? -> log
How many nets are covered? -> coverage
{q} ->"""
BILINGUAL = """Classify each circuit board question as changes (pinout), probes (test points), log (recorded faults), coverage (test counts), or other (unrelated).
哪些管脚调整过？ -> changes
表笔要先接到哪两个测试点？ -> probes
请检查这份测量记录中的异常项。 -> log
这份计划检查了多少组连接？ -> coverage
怎么买元件？ -> other
What changed on this connector? -> changes
Which recorded steps failed? -> log
How many test pairs are planned? -> coverage
How do I place the probes? -> probes
What is the price? -> other
Did the pin assignments change? -> changes
Which pads should I touch? -> probes
Show the failed readings from my log. -> log
How many networks are included? -> coverage
{q} ->"""
GRAMMAR = r'root ::= " " ("changes" | "probes" | "log" | "coverage" | "other") "\n"'
FLAGS = ("--device", "none", "-ngl", "0", "--no-op-offload", "--no-kv-offload",
         "--offline", "--no-warmup", "-t", "2", "-tb", "2", "--temp", "0",
         "--no-display-prompt", "--simple-io", "--no-escape", "--color", "off",
         "--no-conversation", "-c", "1024", "-n", "7", "-r", "\n", "--grammar", GRAMMAR)


def run_model(question, runner, model):
    """Run one trusted local binary with no report, board, log or shell arguments."""
    if (not question or not question.strip() or not question.isprintable()
            or len(question.encode("utf-8")) > 512):
        raise BoardError("请使用一行非空的简短问题，上限 512 字节")
    if not runner or runner.name not in ("llama-completion", "llama-completion.exe") or not runner.is_file():
        raise BoardError("请用 --runner 指定本地 llama-completion 程序")
    if not model or model.suffix.lower() != ".gguf" or not model.is_file():
        raise BoardError("请用 --model 指定本地 GGUF 模型文件")
    # No inherited LLAMA_ARG_* overrides, proxies, model tokens or user prompt caches.
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "LANG") if k in os.environ}
    with tempfile.TemporaryDirectory(prefix="pw-query-") as folder:
        env.update(HOME=folder, USERPROFILE=folder, TMPDIR=folder, TEMP=folder, TMP=folder)
        prompt = Path(folder) / "question.txt"
        template = BILINGUAL if any("\u3400" <= c <= "\u9fff" for c in question) else PROMPT
        prompt.write_bytes(template.format(q=question.strip()).encode("utf-8"))
        cmd = [str(runner.resolve()), "-m", str(model.resolve()), *FLAGS, "-f", str(prompt)]
        try:
            proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True,
                                  cwd=folder, env=env, timeout=90)
        except subprocess.TimeoutExpired as ex:
            raise BoardError("本地模型超时，未选择主题。可改用 --topic") from ex
    if proc.returncode:
        raise BoardError(f"本地推理失败（{proc.returncode}），检查程序版本和模型文件，或使用 --topic")
    return proc.stdout.decode("utf-8")


def choose(topic, question, runner, model):
    if topic:
        if runner or model:
            raise BoardError("--topic 无需模型。使用模型时改用 --question")
        return topic, None
    raw = run_model(question, runner, model)
    label = raw.strip()
    if label != "other" and label not in TOPICS:
        raise BoardError("未识别到可查的主题。请用 --topic 指定 " + " / ".join(TOPICS))
    return label, raw


def _source(board, pad):
    if not pad:
        return "无该脚"
    return f"{pad['net'] or '未接'} [{board['source']}:{pad['evidence']['mapping']}]"


def answer(topic, doc, readings, names, verdict):
    """Select a view over a freshly computed report. Never interpret model-generated facts."""
    plan, old = doc["plan"], doc["baseline"]
    scope = "、".join(old["refs"]) if old and old["refs"] else "全板"
    lines = [f"{TOPICS[topic]} · {old['name'] + ' → ' if old else ''}{doc['name']} · "
             f"{scope} · {verdict[doc['status']]}"]
    if topic == "changes":
        if not old:
            raise BoardError("没有基准，无法判断换版差异。请给出 --base 或 --lock")
        evidence = doc["issues"]
        if not evidence:
            lines.append("比较范围内没有发现变化。")
        for change in evidence:
            detail = ""
            if "mm" in change:
                detail = f" · 位移 {change['mm']} mm"
            if "partner" in change:
                detail = " · 互换脚 " + change["partner"]
            if change["kind"] == "peers":
                detail = " · 远端移除 " + "、".join(change["removed"]) + " 新增 " + "、".join(change["added"])
            lines.append(f"{change['key']} {names[change['kind']]}  {_source(old, change['old'])}"
                         f" → {_source(doc, change['new'])}{detail}")
    elif topic == "probes":
        evidence = plan.get("diagnosis")
        if not evidence:
            raise BoardError("没有可用的双参照。核对基准、差异和可达范围，常规步骤请查看 check 报告")
        lines.append("仅限断电、未装元件、无外接线的独立裸板。以下为设计预期。")
        for key, pair in evidence.items():
            first, second = pair["anchors"]
            lines.append(f"固定 {key}，先碰 {first} 应通 ({pair['current']})，再碰 {second} 应断 ({pair['previous']})")
    elif topic == "log":
        if readings is None:
            raise BoardError("缺少测量记录，请用 --log 提供与计划配套的记录")
        evidence = readings
        lines.append(f"填报 {readings['tested']} 步，异常 {len(readings['failed'])} 步，"
                     f"待测 {len(readings['pending'])} 步。跳过仍属待测。")
        if not plan["steps"]:
            lines.append("没有可测点对，不能据此判定通过。")
        value = {"closed": "通", "open": "断"}
        for item in readings["mismatches"]:
            lines.append(f"{item['id']} {item['a']} ↔ {item['b']}  "
                         f"预期{value[item['expected']]}，填报{value[item['recorded']]}")
        if "conflicts" in readings:
            conflict = readings["conflicts"]
            lines.append(f"稳定导通假设下，{conflict['open'][0]} 填断，与填通的路径 "
                         + " → ".join(conflict["path"]) + " 矛盾。保留原记录，整组复测。")
    elif topic == "coverage":
        s = evidence = plan["summary"]
        lines.extend([f"选中 {len(s['selected'])}/{s['totalNets']} 网，可达 {s['accessible']} 点。"
                      f"全板未分配 {s['unassigned']} 点，所选范围排除或不可达 {len(s['hidden'])} 点，"
                      f"不足两点的网络 {len(s['singles'])} 个。",
                      f"同网逐对 {s['naive']} → 树检查 {s['joins']}，常规隔离 {s['isolate']}/{s['possible']} 网对，"
                      f"补测 {s.get('extra', 0)}，合计 {len(plan['steps'])} 步。计划次数不代表完成量。"])
    else:
        raise BoardError("没有对应的证据主题")
    lines.extend("提示  " + n for n in doc["notes"])
    lines.append(f"{plan['face']} · 计划 {plan['id'][:12]} · 仅供复核，不能证明实板质量")
    return dict(topic=topic, status=doc["status"], plan=plan["id"], board=doc["digest"],
                baseline=old, evidence=evidence, text="\n".join(lines))
