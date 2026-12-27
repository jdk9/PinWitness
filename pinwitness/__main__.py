"""Command line entry point. Exit status is suitable for a review gate."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys

from . import __version__
from .analysis import LOG, audit, freeze, report, _hash
from .native import BoardError, _read, _decode, load, revision_labels

NAMES = dict(swap="换脚", disconnect="漏接", disconnected="漏接", connected="新增连接",
             rerouted="换网", moved="位置变化", side="面别变化", size="焊盘尺寸变化",
             missing="缺脚", added="新增脚", renamed="网络整体改名", peers="远端成员变化")
VERDICT = dict(uncompared="未指定基线", blocked="接口不兼容", review="请人工复核", compatible="锁定项一致")


def utf8_output():
    """Keep redirected CLI output readable even on legacy Windows code pages."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and stream.encoding != "utf-8":
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")


def jsonfile(path):
    return _decode(_read(Path(path)), Path(path).name)


def save(path, data):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.is_symlink() or path.suffix not in (".json", ".html", ".csv"):
        raise BoardError("请使用独立的 JSON、HTML 或 CSV 输出文件，拒绝符号链接")
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    # csv.writer has already emitted CRLF. Text mode would add a second CR on Windows.
    path.write_bytes(text.encode("utf-8"))


def parser():
    ap = argparse.ArgumentParser(prog="pinwitness", description="板证 · 嘉立创 EDA 换版复核与裸板双表笔计划")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    def takes_project(cmd, desc):
        p = sub.add_parser(cmd, help=desc)
        p.add_argument("project", type=Path, help="工程目录、.eprj3、.epcb2 或 .epro2")
        p.add_argument("--board", help="多板工程的 PCB 名称或 UUID")
        return p
    lock = takes_project("lock","冻结基准脚位")
    lock.add_argument("--ref", dest="refs", action="append", default=[], help="可重复，如 --ref J1 --ref J5；默认全板")
    lock.add_argument("-o", "--out", required=True, type=Path)
    scan = takes_project("check","分析设计、与基线比对并生成探针图")
    ask = takes_project("ask", "只读查询换版、表笔、日志或覆盖证据")
    desk = takes_project("desk", "生成此工程的单文件离线问答快照")
    desk.add_argument("--log", type=Path, help="同一计划的测量记录，可选")
    desk.add_argument("--no-diagnose", dest="diagnose", action="store_false", help="计划未启用双参照")
    desk.add_argument("-o", "--out", required=True, type=Path, help="输出至新的 .html 文件")
    for cmd in (scan, ask, desk):
        base = cmd.add_mutually_exclusive_group()
        base.add_argument("--base", type=Path, help="上一版工程")
        base.add_argument("--lock", type=Path, help="已审核的 lock JSON")
        cmd.add_argument("--base-board", help="基准多板选择器")
        cmd.add_argument("--tolerance", type=float, default=.05, help="位移复核阈值，单位 mm，默认 0.05")
        cmd.add_argument("--face", choices=["top","bottom"], default="top")
        cmd.add_argument("--skip", action="append", default=[], help="显式排除不可接触点，可重复，如 --skip J1.2")
        cmd.add_argument("--net", action="append", default=[], help="只规划指定网名，可重复")
        cmd.add_argument("--isolation", type=int, default=12, help="隔离抽查网对数，默认 12，-1 全部，0 跳过")
    route = ask.add_mutually_exclusive_group(required=True)
    route.add_argument("--topic", choices=("changes", "probes", "log", "coverage"), help="直接指定主题，无需模型")
    route.add_argument("--pin", action="append", help="按焊盘查基准和当前网名、计划范围、涉及的步骤，如 --pin J5.3")
    route.add_argument("--net-pair", nargs=2, metavar=("NET1","NET2"), help="查询所选网对是否有隔离检查，例如 --net-pair CLK GND")
    route.add_argument("--design-pair", nargs=2, metavar=("PAD1","PAD2"), help="按两版网名核对任意两焊盘的设计通断，不读取其他点对的结果")
    route.add_argument("--step", action="append", help="按检查编号查点对、预期和填报，可重复，如 --step P012")
    route.add_argument("--question", help="内置分类器可直接提问，另可同时指定 --runner 和 --model")
    ask.add_argument("--runner", type=Path, help="受信任的本地 llama-completion 可执行文件")
    ask.add_argument("--model", type=Path, help="本地 GGUF 文件")
    ask.add_argument("--no-hint", action="store_true",
                     help="外部模型只看问题和按相似度检索的例句，不告知内置分类器的选择")
    ask.add_argument("--trace-choice", action="store_true",
                     help="按自然语言选题后，在查询具体证据前将选题记录写入标准错误流")
    ask.add_argument("--log", type=Path, help="同一计划导出的测量记录")
    ask.add_argument("--explain", action="store_true", help="附加待测编号、网名或内置分类器选择依据")
    ask.add_argument("--xy", action="store_true", help="附上选中焊盘或步骤两端的原图毫米坐标、位移和来源行")
    ask.add_argument("--json", action="store_true", help="以 JSON 输出主题和证据")
    ask.add_argument("--no-diagnose", dest="diagnose", action="store_false", help="对照未启用双参照的计划")
    scan.add_argument("--strict", action="store_true", help="将需复核项也作为失败处理")
    scan.add_argument("--diagnose", action="store_true", help="找两个未换网参照脚，补充区分新旧线序的对照检查")
    scan.add_argument("--explain", action="store_true", help="逐条列出基准和新版的 PAD_NET 行号")
    scan.add_argument("-o", "--out", type=Path, default=Path("reports/local"), help="报告目录")
    auditp = sub.add_parser("audit", help="对照原计划复核手工测量记录")
    auditp.add_argument("report", type=Path)
    auditp.add_argument("log", type=Path)
    auditp.add_argument("--explain", action="store_true", help="附加异常点对、预期通断和实际填报值")
    return ap


def _desc(p):
    return ("未接" if not p["net"] else p["net"]) if p else "不存在"


def audit_readings(plan, log, explain):
    result = audit(plan, log)
    if explain:
        failed = set(result["failed"])
        result["mismatches"] = [
            dict(id=s["id"], a=s["a"], b=s["b"],
                 expected="closed" if s["kind"] == "join" else "open",
                 recorded=log["results"][s["id"]])
            for s in plan["steps"] if s["id"] in failed]
    return result


def _query_readings(plan, log, other_plan=None):
    """Offer a retry only when the complete log passes the alternative plan's audit."""
    try:
        return audit_readings(plan, log, True)
    except BoardError as error:
        if (other_plan is None or not isinstance(log, dict) or log.get("schema") != LOG
                or not isinstance(log.get("plan"), str) or len(log["plan"]) != 64
                or log["plan"] == plan["id"]):
            raise
        try:
            alternative = other_plan()
            audit(alternative, log)
        except BoardError:
            raise error from None
        action = "移除" if "diagnosis" in alternative else "加上"
        raise BoardError(f"{error}。已核对另一种双参照设置，记录与计划 {alternative['id'][:12]} 匹配。"
                         f"请{action} --no-diagnose 后重试，本次未导入") from None


def execute(args):
    if args.cmd == "audit":
        repro = jsonfile(args.report)
        if not isinstance(repro,dict) or repro.get("schema") != "pinwitness/report-1":
            raise BoardError("请提供完整的 report.json")
        plan = repro["plan"]
        fingerprint = _hash([repro["digest"], {k:v for k,v in plan.items() if k!="id"}])
        if fingerprint != plan["id"]:
            raise BoardError("计划内容与其指纹不一致")
        log = jsonfile(args.log)
        r = audit_readings(plan, log, args.explain)
        print(json.dumps(r, ensure_ascii=False))
        return dict(observed=0, incomplete=3, failed=4)[r["status"]]
    board = load(args.project, args.board)
    if args.cmd == "lock":
        if args.out.suffix != ".json" or args.out.exists():
            raise BoardError("锁定规格必须写入新的 .json 文件，已有文件不会覆盖")
        lock = freeze(board,args.refs)
        save(args.out, lock)
        print(f"锁定 {len(lock['pins'])} 个引脚 → {args.out}")
        return 0
    if args.base_board and not args.base:
        raise BoardError("--base-board 需配合 --base")
    if args.base:
        lock = freeze(load(args.base, args.base_board, baseline=True))
    else:
        lock = jsonfile(args.lock) if args.lock else None
    if args.lock and not isinstance(lock, dict):
        raise BoardError("基准文件无效")
    if args.cmd in ("ask", "desk") and lock is None:
        args.diagnose = False

    def build(diagnose):
        return report(board, lock, args.tolerance, face=args.face, isolation=args.isolation,
                      skip=args.skip, nets=args.net, diagnose=diagnose)

    result = build(args.diagnose)
    old_label, new_label = revision_labels(result)
    if new_label != board.name:
        result["notes"] = [f"同名 PCB · 基准 {old_label} → 当前 {new_label}", *result["notes"]]
    # Keep explicit exclusions outside the plan so existing readings still match.
    if args.skip or args.cmd in ("ask", "desk"):
        result["excluded"] = sorted(set(args.skip))
    if args.cmd in ("ask", "desk"):
        from .query import respond
        log = jsonfile(args.log) if args.log else None
        alternative = (lambda: build(not args.diagnose)["plan"]) if lock is not None else None
        readings = _query_readings(result["plan"], log, alternative) if args.log else None
        recorded = log["results"] if args.log else None
        if args.cmd == "desk":
            from .desk import export
            size = export(args.out, result, lock, readings, recorded, NAMES, VERDICT)
            print(f"已写入 {size} 字节 · 计划 {result['plan']['id'][:12]} · {args.out}")
            print("文件含本版引脚、网名、设计差异及所给读数。请按工程资料保管，分享前核准权限。")
            return 0
        return respond(args, result, readings, NAMES, VERDICT, recorded, lock)
    from .render import html, table
    output = args.out
    if args.lock and args.lock.resolve() in [(output/n).resolve() for n in ("report.json","index.html","probes.csv")]:
        raise BoardError("输出路径与基准文件冲突")
    summary = result["plan"]["summary"]
    print(f"{new_label} · {len(board.pads)} 个焊盘 / {summary['totalNets']} 个网络 · {VERDICT[result['status']]}")
    for it in result["issues"]:
        old, new = it["old"], it["new"]
        e = new or old
        extra = (f"  Δ {it['mm']:.3f} mm" if "mm" in it else
                 f"  ↔ {it['partner']}" if "partner" in it else "")
        if it["kind"] == "peers":
            extra = "  " + " ".join(["−"+k for k in it["removed"]]+["+"+k for k in it["added"]])
        source = board.source if new else lock.get("source","基准")
        print(f"  {NAMES[it['kind']]}  {it['key']}  {_desc(old)} → {_desc(new)}{extra}  [{source}:{e.get('evidence',{}).get('mapping','?')}]")
        if args.explain:
            for label, pin, origin, title in (("基准", old, lock, old_label), ("新版", new, result, new_label)):
                where = (f"{title} / {origin['source']}:{pin['evidence']['mapping']}"
                         if pin else "无该物理脚")
                print(f"    {label}  {where}")
    print(f"同网检查 {summary['naive']} → {summary['joins']} 次 · 跨网隔离 {summary['isolate']}/{summary['possible']} 对 · 实物未测")
    if args.diagnose:
        tests = result["plan"]["diagnosis"]
        print(f"可辨别线序 {len(tests)} 脚 · 复用已有步骤后追加 {summary['extra']} 次")
        for target, pair in tests.items():
            a,b = pair["anchors"]
            print(f"  固定 {target}   对 {a} 应通 ({pair['current']})   对 {b} 应断 ({pair['previous']})")
    for note in result["notes"]:
        print("  提示  "+note)
    rendered = html(result)
    save(output/"report.json",result)
    save(output/"probes.csv",table(result))
    save(output/"index.html",rendered)
    print(f"打开 {output/'index.html'}")
    if result["status"] == "blocked" or (args.strict and result["status"]=="review"):
        return 1
    return 0


def main(argv=None):
    if argv is None:
        utf8_output()
    args = parser().parse_args(argv)
    try:
        return execute(args)
    except (BoardError,OSError,UnicodeError,KeyError,TypeError,AttributeError,OverflowError,ValueError) as exc:
        print(f"输入或输出错误 · {exc}", file=sys.stderr)
        if getattr(exc, "options", None):
            print("只按当前图纸网名查脚，不推断收发方向。确认网名后可改用", file=sys.stderr)
            for label, key in exc.options:
                print(f"  {label}  →  --pin {key}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
