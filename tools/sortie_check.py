"""Offline reference for Sortie's two keypad maps, plan and fictitious work order.

The tables below are a separate transcription of the drawer wiring schedule
and dimensioned contact layout. They are not generated from the fixture, a
PinWitness report, or a model. Production imports are confined to verify().
"""
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

HOME = ROOT / "examples" / "sortie-test"
BASE = HOME / "Sortie-A" / "Sortie-A.eprj3"
CURRENT = HOME / "Sortie-B" / "Sortie-B.eprj3"
READINGS = HOME / "readings.json"
PLAN = "d53657067baf5698f7d0d0105de4f6b8b2693d184a3bfbe64e611834e10f8f0f"
DIGESTS = (
    "4ea4bf2152c0297ec78f438c2ecda9ad0c311936886396781f6c40e51a842e1e",
    "a73527ec461ce146e44bc0581e2d197cc3eb9a0fe92a38766442ec27f72c7b14",
)

# Component line, first pad line, access faces and absolute centres in mil.
# The front view is used for both banks. X is through, T top, B bottom.
SITES = {
    "PJ11": (26, 2, "XXXX", [(130, 1000), (230, 1000), (330, 1000), (430, 1000)]),
    "PJ12": (33, 2, "XXXX", [(750, 1000), (850, 1000), (950, 1000), (1050, 1000)]),
    "PJ13": (40, 2, "XXXX", [(1370, 1000), (1470, 1000), (1570, 1000), (1670, 1000)]),
    "HR7": (47, 2, "XXXX", [(230, 315), (330, 315), (430, 315), (530, 315)]),
    "HC8": (54, 7, "TTT", [(1300, 220), (1400, 220), (1500, 220)]),
    "TS3": (60, 11, "TTTTT", [(760, 917), (850, 917), (934, 875), (1020, 875), (1100, 875)]),
    "TB4": (68, 17, "BBBBBB", [(1170, 580), (1070, 580), (970, 580),
                                (870, 580), (770, 580), (670, 580)]),
}
ORIGINAL_ROW = [(380, 165), (380, 265), (380, 365), (380, 465)]
MEMBERS = {
    "COL_1": "HC8.1 PJ11.2 PJ12.4 PJ13.2 TB4.4 TS3.2",
    "COL_2": "HC8.2 PJ11.3 PJ12.2 PJ13.3 TB4.5 TS3.3",
    "COL_3": "HC8.3 PJ11.4 PJ12.3 PJ13.4 TB4.6 TS3.4",
    "ROW_A": "HR7.1 PJ11.1 TB4.1 TS3.1",
    "ROW_B": "HR7.2 PJ12.1 TB4.2 TS3.5",
    "ROW_C": "HR7.3 PJ13.1 TB4.3",
}
OUTLINE = [[[0, 0], [20.828, 0], [20.828, 1.778], [25.908, 1.778], [25.908, 0],
            [46.736, 0], [46.736, 31.496], [0, 31.496], [0, 0]]]

# Ordered by column and row, followed by four nearest cross-net pairs
# (80, 83, sqrt(6989), 86 mil), then two old-column witnesses.
PAIRS = [
    ("HC8.1", "PJ13.2"), ("PJ13.2", "PJ12.4"), ("PJ12.4", "TS3.2"), ("TS3.2", "PJ11.2"),
    ("PJ11.3", "PJ12.2"), ("PJ12.2", "TS3.3"), ("TS3.3", "PJ13.3"),
    ("HC8.3", "PJ13.4"), ("PJ13.4", "TS3.4"), ("TS3.4", "PJ12.3"), ("PJ12.3", "PJ11.4"),
    ("HR7.1", "PJ11.1"), ("PJ11.1", "TS3.1"), ("HR7.2", "PJ12.1"), ("PJ12.1", "TS3.5"),
    ("TS3.4", "TS3.5"), ("TS3.2", "PJ12.2"), ("TS3.1", "PJ12.1"), ("TS3.3", "TS3.4"),
    ("TS3.3", "PJ12.3"), ("PJ12.4", "TS3.4"),
]
DIAGNOSIS = {
    "PJ12.2": dict(current="P006", previous="P017", anchors=["TS3.3", "TS3.2"],
                   nets=["COL_2", "COL_1"]),
    "PJ12.3": dict(current="P010", previous="W001", anchors=["TS3.4", "TS3.3"],
                   nets=["COL_3", "COL_2"]),
    "PJ12.4": dict(current="P003", previous="W002", anchors=["TS3.2", "TS3.4"],
                   nets=["COL_1", "COL_3"]),
}
RESULTS = {
    "P001": "closed", "P002": "skip", "P003": "closed", "P004": "closed",
    "P006": "closed", "P007": "closed", "P008": "closed", "P009": "open",
    "P010": "closed", "P011": "closed", "P012": "closed", "P013": "closed",
    "P014": "skip", "P016": "open", "P017": "closed", "P018": "open",
    "P019": "skip", "W001": "closed", "W002": "open",
}
AUDIT = dict(status="failed", tested=16, failed=["P009", "P017", "W001"],
             pending=["P002", "P005", "P014", "P015", "P019"],
             conflicts=dict(open=["W002"], path=["P003", "P017", "P006", "W001", "P010"]))


def contacts(prior):
    nets = {key: net for net, keys in MEMBERS.items() for key in keys.split()}
    nets["HR7.4"] = ""
    if prior:
        nets.update({"PJ12.2": "COL_1", "PJ12.3": "COL_2", "PJ12.4": "COL_3"})
        nets.update(dict.fromkeys(MEMBERS["ROW_C"].split(), "ROW_BACK"))
    expected = {}
    for ref, (component, pad, faces, positions) in SITES.items():
        if prior and ref == "HR7":
            positions = ORIGINAL_ROW
        for i, (x, y) in enumerate(positions):
            key = f"{ref}.{i + 1}"
            face = {"X": "both", "T": "top", "B": "bottom"}[faces[i]]
            width = {"HC8": 1.4732, "TS3": 1.27, "TB4": 1.1176}.get(ref, 1.5748)
            expected[key] = dict(
                key=key, ref=ref, num=str(i + 1), net=nets[key], face=face,
                x=round(x * .0254, 5), y=round(y * .0254, 5),
                diameter=width, hole=.9144 if face == "both" else 0.0,
                evidence=dict(component=component, designator=component + 1, footprint=component + 2,
                              pad=pad + i, mapping=component + 3 + i))
    return expected


def expected_plan(pads):
    steps = []
    for n, (a, b) in enumerate(PAIRS, 1):
        left, right = pads[a], pads[b]
        mm = math.hypot(left["x"] - right["x"], left["y"] - right["y"])
        step = dict(id=f"P{n:03d}", a=a, b=b, nets=[left["net"], right["net"]],
                    kind="join" if n <= 15 else "isolate", distance=round(mm, 3))
        if n > 19:
            step.update(id=f"W{n - 19:03d}", supplemental=True)
        steps.append(step)
    summary = dict(total=30, unassigned=1, accessible=21, selected=list(MEMBERS),
                   hidden=["TB4.4", "HC8.2", "TB4.5", "TB4.6", "TB4.1", "TB4.2", "HR7.3", "TB4.3"],
                   singles=["ROW_C"], joins=15, naive=32, isolate=4, possible=15, totalNets=6, extra=2)
    return dict(id=PLAN, face="top", steps=steps, summary=summary, diagnosis=DIAGNOSIS)


def expected_issues(old, new):
    changes = []
    for i, delta in enumerate((5.38815, 1.79605, 1.79605, 5.38815), 1):
        key = f"HR7.{i}"
        if i == 3:
            changes.append(dict(key=key, old=old[key], new=new[key], kind="renamed", severity="review"))
        changes.append(dict(key=key, old=old[key], new=new[key], kind="moved", severity="review", mm=delta))
    for key in ("PJ12.2", "PJ12.3", "PJ12.4"):
        changes.append(dict(key=key, old=old[key], new=new[key], kind="rerouted", severity="block"))
    for key in ("PJ13.1", "TB4.3"):
        changes.append(dict(key=key, old=old[key], new=new[key], kind="renamed", severity="review"))
    return changes


def verify():
    from pinwitness import analysis, native
    from tools import sortie_fixture as fixture

    fixture.verify()
    old, new = contacts(True), contacts(False)
    plan = expected_plan(new)
    baseline, board = native.load(BASE), native.load(CURRENT)
    for path, item, digest in zip((BASE, CURRENT), (baseline, board), DIGESTS):
        if item.digest != digest or item != native.load(path.parent) or item.outlines != OUTLINE:
            raise ValueError(f"Unexpected index, digest or outline in {path.name}")
        if item.notes or item.traces or item.holes:
            raise ValueError(f"Unexpected warnings or extra geometry in {path.name}")
    lock = analysis.freeze(baseline)
    report = analysis.report(board, lock, diagnose=True, **fixture.OPTIONS)
    if lock["pins"] != old or report["pads"] != new:
        raise ValueError("Sortie contact, geometry, access face or source line changed")
    if report["status"] != "blocked" or report["issues"] != expected_issues(old, new):
        raise ValueError("Sortie version differences changed")
    if report["plan"] != plan:
        raise ValueError("Sortie plan, visibility, anchors or distances changed")
    log = json.loads(READINGS.read_bytes())
    if log != dict(schema="pinwitness/log-1", plan=PLAN, results=RESULTS):
        raise ValueError("Sortie simulated readings changed")
    if analysis.audit(report["plan"], log) != AUDIT:
        raise ValueError("Sortie simulated audit or conflict chain changed")


if __name__ == "__main__":
    verify()
    print("Verified both Sortie maps, revisions, plan and simulated log.")
