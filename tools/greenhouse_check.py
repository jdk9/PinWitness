"""Independent contact, plan and synthetic log checks for the greenhouse adapter."""
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from pinwitness import analysis, native
from tools import greenhouse_fixture as fixture

BASE = fixture.HOME / "Mist-23" / "Mist-23.eprj3"
CURRENT = fixture.HOME / "Mist-26" / "Mist-26.eprj3"
READINGS = fixture.HOME / "readings.json"
PLAN = "fe4d81d0a8c76d1eb0873d8cb7aeef01b05f091aeadd6c724aa0bed1570967cd"

# Absolute centres in mil after rotation. The first two numbers are the
# component and first pad lines. X = both sides, B = bottom, T = top.
SITES = {
    "CN31": (39, 2, "XXBBBBBBXT", [(760, 1345), (760, 1175), (910, 1345), (1210, 1345),
                                  (1060, 1345), (910, 1175), (1210, 1175), (1060, 1175),
                                  (1360, 1345), (1360, 1175)]),
    "SD2": (52, 13, "XXBXTT", [(155, y) for y in (440, 552, 694, 850, 988, 1140)]),
    "SD14": (61, 13, "XXBXTT", [(1910, y) for y in (1270, 1158, 1016, 860, 722, 570)]),
    "KM8": (70, 20, "XBBBBB", [(x, 160) for x in (695, 825, 960, 1105, 1230, 1382)]),
    "VB5": (79, 27, "XXBB", [(473, 753), (595, 753), (473, 653), (595, 653)]),
    "RD20": (86, 32, "BBXX", [(1510, y) for y in (440, 528, 620, 727)]),
}
MEMBERS = {
    "3V3": "CN31.2 RD20.4 SD2.2 SD14.2 VB5.1",
    "CANOPY_DQ": "CN31.3 KM8.4 SD14.4",
    "CANOPY_RDY": "CN31.7 RD20.2 SD14.5",
    "DRAIN": "CN31.10 SD2.6 SD14.6",
    "GND": "CN31.1 KM8.1 RD20.3 SD2.1 SD14.1 VB5.2",
    "HOLD_N": "CN31.9 KM8.5 VB5.4",
    "PROBE_CLK": "CN31.5 KM8.3 SD2.3 SD14.3",
    "PWR_OK": "CN31.8 VB5.3",
    "ROOT_DQ": "CN31.4 KM8.2 SD2.4",
    "ROOT_RDY": "CN31.6 RD20.1 SD2.5",
}
OUTLINE = [[[0, 0], [52.832, 0], [52.832, 37.338], [48.514, 41.656], [0, 41.656], [0, 0]]]

# P001 through P019 are within-net edges. The five ordinary isolations
# have lengths of 88, 92, 100, 107 and 125 mil. The last two are supplemental.
PAIRS = [
    ("CN31.2", "VB5.1"), ("VB5.1", "SD2.2"), ("CN31.2", "RD20.4"), ("RD20.4", "SD14.2"),
    ("CN31.3", "SD14.4"), ("SD14.4", "KM8.4"), ("CN31.7", "RD20.2"),
    ("CN31.1", "VB5.2"), ("VB5.2", "SD2.1"), ("VB5.2", "KM8.1"), ("VB5.2", "RD20.3"),
    ("RD20.3", "SD14.1"), ("CN31.9", "VB5.4"), ("VB5.4", "KM8.5"),
    ("CN31.5", "SD14.3"), ("CN31.5", "SD2.3"), ("CN31.4", "SD2.4"),
    ("SD2.4", "KM8.2"), ("CN31.6", "RD20.1"),
    ("RD20.2", "RD20.1"), ("RD20.2", "RD20.3"), ("VB5.2", "VB5.4"),
    ("RD20.4", "RD20.3"), ("KM8.4", "KM8.5"),
    ("CN31.3", "SD2.4"), ("CN31.4", "SD14.4"),
]
DIAGNOSIS = {
    "CN31.3": dict(current="P005", previous="W001", anchors=["SD14.4", "SD2.4"],
                   nets=["CANOPY_DQ", "ROOT_DQ"]),
    "CN31.4": dict(current="P017", previous="W002", anchors=["SD2.4", "SD14.4"],
                   nets=["ROOT_DQ", "CANOPY_DQ"]),
}


def contacts(prior):
    routing = {key: net for net, keys in MEMBERS.items() for key in keys.split()}
    routing["KM8.6"] = ""
    if prior:
        routing.update({"CN31.3": "ROOT_DQ", "CN31.4": "CANOPY_DQ"})
        routing.update(dict.fromkeys(MEMBERS["PROBE_CLK"].split(), "SAMPLE_CLK"))
    expected = {}
    for ref, (component, pad, faces, positions) in SITES.items():
        if prior and ref == "VB5":
            positions = [(509, 705), (631, 705), (509, 605), (631, 605)]
        for i, (x, y) in enumerate(positions):
            key = f"{ref}.{i + 1}"
            face = {"X": "both", "T": "top", "B": "bottom"}[faces[i]]
            expected[key] = dict(
                key=key, ref=ref, num=str(i + 1), net=routing[key], face=face,
                x=round(x * .0254, 5), y=round(y * .0254, 5),
                diameter=1.2192, hole=.6604 if face == "both" else 0.0,
                evidence=dict(component=component, designator=component + 1, footprint=component + 2,
                              pad=pad + i, mapping=component + 3 + i))
    return expected


def expected_plan(pads):
    steps = []
    for n, (a, b) in enumerate(PAIRS, 1):
        left, right = pads[a], pads[b]
        mm = math.hypot(left["x"] - right["x"], left["y"] - right["y"])
        step = dict(id=f"P{n:03d}", a=a, b=b, nets=[left["net"], right["net"]],
                    kind="join" if n <= 19 else "isolate", distance=round(mm, 3))
        if n > 24:
            step.update(id=f"W{n - 24:03d}", supplemental=True)
        steps.append(step)
    summary = dict(total=36, unassigned=1, accessible=28, selected=list(MEMBERS),
                   hidden=["SD14.5", "CN31.10", "SD2.6", "SD14.6", "KM8.3", "VB5.3", "SD2.5"],
                   singles=["DRAIN", "PWR_OK"], joins=19, naive=39, isolate=5,
                   possible=45, totalNets=10, extra=2)
    return dict(id=PLAN, face="bottom", steps=steps, summary=summary, diagnosis=DIAGNOSIS)


def verify():
    fixture.verify()
    baseline, board = native.load(BASE), native.load(CURRENT)
    for path, item in ((BASE, baseline), (CURRENT, board)):
        if item != native.load(path.parent) or item.outlines != OUTLINE or item.notes or item.traces or item.holes:
            raise ValueError(f"Unexpected project index, outline or extra geometry: {path.name}")
    lock = analysis.freeze(baseline)
    report = analysis.report(board, lock, diagnose=True, **fixture.OPTIONS)
    old, new = contacts(True), contacts(False)
    if lock["pins"] != old or report["pads"] != new:
        raise ValueError("Greenhouse contact map, pad geometry, side or source line changed")
    changes = []
    for key, partner in (("CN31.3", "CN31.4"), ("CN31.4", "CN31.3")):
        changes.append(dict(key=key, old=old[key], new=new[key], partner=partner, kind="swap", severity="block"))
    for key in MEMBERS["PROBE_CLK"].split():
        changes.append(dict(key=key, old=old[key], new=new[key], kind="renamed", severity="review"))
    for key in ("VB5.1", "VB5.2", "VB5.3", "VB5.4"):
        changes.append(dict(key=key, old=old[key], new=new[key], kind="moved", severity="review", mm=1.524))
    if report["status"] != "blocked" or report["issues"] != changes:
        raise ValueError("Greenhouse revision differences changed")
    if report["plan"] != expected_plan(new):
        raise ValueError("Greenhouse plan, visibility, anchor, endpoint or distance changed")
    log = json.loads(READINGS.read_bytes())
    record = {f"P{i:03d}": "closed" for i in range(1, 20) if i != 8}
    record.update(P004="skip", P005="open", P019="skip", P020="open", P021="open",
                  P022="skip", P024="open", W001="closed", W002="closed")
    if log != dict(schema="pinwitness/log-1", plan=PLAN, results=record):
        raise ValueError("Greenhouse simulated readings changed")
    audit = analysis.audit(report["plan"], log)
    expected = dict(status="failed", tested=21, failed=["P005", "W001", "W002"],
                    pending=["P004", "P008", "P019", "P022", "P023"],
                    conflicts=dict(open=["P005"], path=["W001", "P017", "W002"]))
    if audit != expected:
        raise ValueError("Greenhouse simulated audit or contradiction path changed")


if __name__ == "__main__":
    verify()
    print("Verified both greenhouse maps, revision differences, plan and simulated log including its conflict.")
