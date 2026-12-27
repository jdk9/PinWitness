"""Serve the same offline application in the public demo and in private local reports."""
from pathlib import Path
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from pinwitness import analysis, native, desk
from pinwitness.__main__ import NAMES, VERDICT, audit_readings

selector = desk.selector
SCENES = (
    ("forward", "B 对 A · 旧线序读数", "LineCheck-B", "LineCheck-A",
     "simulated-old.json", {}, "P012", "diagnose", ["W001","W002","P012","P016"]),
    ("conflict", "B 对 A · 读数矛盾", "LineCheck-B", "LineCheck-A",
     "simulated-conflict.json", {}, "W002", "diagnose", ["W001","W002","P012","P016"]),
    ("return", "A 对 B · 底面两条网", "LineCheck-A", "LineCheck-B",
     "simulated-return.json", dict(face="bottom", nets=["SDA","SCL"], skip=["J1.3"]),
     "P002", "return", ["W001","W002","P002","P004","P007","P008"]),
    ("serial", "串口 · 合成测试数据", "serial-test/S.epcb2", "serial-test/R.epcb2",
     "serial-test/readings.json", dict(skip=["CN1.1","CN2.4"],isolation=3),
     "P010", "serial", ["P013","W001","P010","W002","P004","P012"]),
    ("bus", "总线 · 双面接点与排除原因", "bus-test/E.epcb2", "bus-test/D.epcb2",
     "bus-test/readings.json", dict(face="bottom", skip=["X2.5","X1.7"],isolation=4),
     "P004", "bus", ["P004","W002","P007","W001","P020"]),
    ("ribbon", "12 芯排线 · 两个条件同时排除", "ribbon-test/G.epcb2", "ribbon-test/F.epcb2",
     "ribbon-test/readings.json", dict(skip=["K11.6","K33.3","K44.7"],isolation=5),
     "P022", "ribbon", ["P022","W001","P025","W002","P032","P035"]),
    ("motion", "编码器 · 移位与换网", "motion-test/N.epcb2", "motion-test/M.epcb2",
     "motion-test/readings.json", dict(face="bottom",skip=["EX7.6","EX10.7","EX13.8"],isolation=4),
     "P007", "motion", ["P007","W001","P006","W002","P003","P021"]),
    ("relay", "继电器接口 · 旋转与双参照", "relay-test/V.epcb2", "relay-test/U.epcb2",
     "relay-test/readings.json", dict(face="top",skip=["RM12.5"],isolation=4),
     "P002", "relay", ["P002","W002","P004","W001","P008","P011"]),
)


def scene(name, title, current, old, path, options, start, report_name, shortcuts):
    base = ROOT/"examples"
    now, prior = native.load(base/current),native.load(base/old)
    lock = analysis.freeze(prior)
    report = analysis.report(now, lock, diagnose=True, **options)
    report["excluded"] = sorted(set(options.get("skip", ())))
    log = json.loads((base/path).read_bytes())
    checks = audit_readings(report["plan"], log, True)
    board = desk.snapshot(report, lock, checks, log["results"], NAMES, VERDICT, name=name, start=start)
    board.update(title=title, file=path, report=report_name, shortcuts=shortcuts)
    return board


def data():
    return desk.data([scene(*spec) for spec in SCENES], NAMES, public=True)


def build_ask():
    return desk.page(data()).encode("utf-8")
