"""Hand-checked U/V contact maps, inspection sequence and simulated worksheet."""
from itertools import combinations
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from pinwitness import analysis, lookup, native, placement
from tools import field_verify as field, relay_fixture

FILES = ["examples/relay-test/" + name for name in ("U.epcb2", "V.epcb2", "readings.json")]
ARGS = (str(ROOT / FILES[1]), "--base", str(ROOT / FILES[0]), "--face", "top",
        "--skip", "RM12.5", "--isolation", "4", "--log", str(ROOT / FILES[2]))
PLAN = "3cc7dc6cdf206a1cd05faa151053b2f11fd7f725535ce389771ecb9677bfaff4"

# Absolute centres in mil, already rotated. The first two columns identify
# COMPONENT and the first local PAD line. PAD_NET starts three lines after COMPONENT.
CONTACTS = {
    "RA5": (41, 11, [(240, 150), (240, 275), (240, 400), (240, 525)]),
    "RB9": (48, 11, [(230, 1150), (230, 1025), (230, 900), (230, 775)]),
    "RC2": (30, 2, [(400, 400), (490, 400), (590, 400), (700, 400),
                    (420, 570), (530, 570), (660, 570), (800, 570)]),
    "RM12": (55, 16, [(1410, 720), (1250, 720), (1090, 720), (1410, 540), (1250, 540), (1090, 540)]),
    "TX20": (64, 23, [(1045, 1210), (910, 1210), (790, 1210), (635, 1210), (450, 1210)]),
}
MEMBERS = {
    "DRIVE_A": "RA5.2 RC2.2 RM12.4", "DRIVE_B": "RB9.2 RC2.6 RM12.2",
    "ENABLE": "RA5.4 RB9.4 RC2.8 RM12.6 TX20.3", "GND": "RA5.1 RB9.1 RC2.1 RM12.1 TX20.2",
    "GUARD": "RC2.5 RM12.3", "SENSE_A": "RA5.3 RC2.3 TX20.1",
    "SENSE_B": "RB9.3 RC2.7 TX20.5", "VREF": "RC2.4 RM12.5",
}
BOTH = {"RA5.1", "RA5.2", "RB9.1", "RB9.2", "RC2.1", "RC2.4", "RM12.1", "TX20.2"}
BOTTOM = {"RC2.5", "RM12.3", "TX20.5"}
DX = {"TX20.1": 12.954, "TX20.2": 6.096, "TX20.4": -7.874, "TX20.5": -17.272}

# P001–P015 span the six multi-contact networks. P016–P019 have cross-net
# distances 90, 100, 110 and 120 mil. W001 and W002 share one unordered net pair.
PAIRS = [
    ("RA5.2", "RC2.2"), ("RC2.2", "RM12.4"), ("RB9.2", "RC2.6"), ("RC2.6", "RM12.2"),
    ("RA5.4", "RB9.4"), ("RA5.4", "RC2.8"), ("RC2.8", "RM12.6"), ("RC2.8", "TX20.3"),
    ("RA5.1", "RC2.1"), ("RC2.1", "RB9.1"), ("RB9.1", "TX20.2"), ("TX20.2", "RM12.1"),
    ("RA5.3", "RC2.3"), ("RC2.3", "TX20.1"), ("RB9.3", "RC2.7"),
    ("RC2.2", "RC2.1"), ("RC2.2", "RC2.3"), ("RC2.3", "RC2.4"), ("TX20.3", "TX20.2"),
    ("RC2.2", "RM12.2"), ("RC2.6", "RM12.4"),
]


def contacts(prior):
    nets = {key: net for net, keys in MEMBERS.items() for key in keys.split()}
    nets["TX20.4"] = ""
    if prior:
        nets.update({"RM12.2": "DRIVE_A", "RM12.4": "DRIVE_B"})
    pads = {}
    for ref, (component, pad, centres) in CONTACTS.items():
        for i, (x, y) in enumerate(centres):
            num = str(i + 1)
            key = ref + "." + num
            if prior and ref == "TX20":
                x = (535, 670, 790, 945, 1130)[i]
            pads[key] = dict(key=key, ref=ref, num=num, net=nets[key],
                x=round(x * .0254, 5), y=round(y * .0254, 5),
                face="both" if key in BOTH else "bottom" if key in BOTTOM else "top",
                diameter=1.2192, hole=.7112 if key in BOTH else 0.0,
                evidence=dict(component=component, footprint=component + 1, designator=component + 2,
                              pad=pad + i, mapping=component + 3 + i))
    return pads


def check_plan(report, lock):
    """Check all endpoints, including those never visited in the worksheet."""
    old, new = contacts(True), contacts(False)
    if lock["pins"] != old or report["pads"] != new:
        raise ValueError("Changed relay pad, side, centre, net or source line")
    plan = report["plan"]
    if (plan["id"], plan["face"], report["excluded"]) != (PLAN, "top", ["RM12.5"]):
        raise ValueError("Changed relay plan, inspection face or omitted contact")
    ids = [f"P{i:03d}" for i in range(1, 20)] + ["W001", "W002"]
    expected = []
    for i, (a, b) in zip(ids, PAIRS):
        diff = math.hypot(new[a]["x"] - new[b]["x"], new[a]["y"] - new[b]["y"])
        item = dict(id=i, a=a, b=b, nets=[new[a]["net"], new[b]["net"]], distance=round(diff, 3),
                    kind="join" if new[a]["net"] == new[b]["net"] else "isolate")
        if i.startswith("W"):
            item["supplemental"] = True
        expected.append(item)
    if plan["steps"] != expected:
        raise ValueError("Changed relay step number, physical endpoints or networks")
    for row in placement.positions(report, lock):
        if (row["delta"]["dx"], row["delta"]["dy"]) != (DX.get(row["key"], 0), 0):
            raise ValueError("Unexpected displacement " + row["key"])
    for p in lookup.points(report, lock, new):
        key = p["key"]
        hidden = key in BOTTOM or key == "RM12.5"
        state = "unassigned" if key == "TX20.4" else "hidden" if hidden else "accessible"
        if (p["access"], p["excluded"], p["wrongFace"]) != (state, key == "RM12.5", key in BOTTOM):
            raise ValueError("Unexpected relay access reason " + key)


def context():
    relay_fixture.verify()
    old, new = contacts(True), contacts(False)
    changes = [dict(key=k, kind="swap", partner=partner, severity="block", old=old[k], new=new[k])
               for k, partner in (("RM12.2", "RM12.4"), ("RM12.4", "RM12.2"))]
    changes.extend(dict(key=k, kind="moved", severity="review", mm=abs(dx), old=old[k], new=new[k])
                   for k, dx in DX.items())
    probes = {
        "RM12.2": dict(current="P004", previous="W001", anchors=["RC2.6", "RC2.2"], nets=["DRIVE_B", "DRIVE_A"]),
        "RM12.4": dict(current="P002", previous="W002", anchors=["RC2.2", "RC2.6"], nets=["DRIVE_A", "DRIVE_B"]),
    }
    coverage = dict(total=27, unassigned=1, accessible=22, hidden=["RC2.5", "RM12.3", "TX20.5", "RM12.5"],
                    singles=["GUARD", "VREF"], selected=list(MEMBERS), joins=15, naive=30,
                    isolate=4, possible=28, totalNets=8, extra=2)
    distinct = {("DRIVE_A", "GND"), ("DRIVE_A", "SENSE_A"), ("SENSE_A", "VREF"),
                ("ENABLE", "GND"), ("DRIVE_A", "DRIVE_B")}
    scope = dict(excluded=[], unreachable=["GUARD"], regular=4, additional=[["DRIVE_A", "DRIVE_B"]],
                 planned=5, reachable=21, possible=28, missing=23,
                 preview=[list(p) for p in combinations(MEMBERS, 2) if p not in distinct][:12])
    progress = dict(total=21, tested=17, matched=15, skipped=["P008", "P016"], blank=["P011", "P018"])
    log = dict(status="failed", tested=17, failed=["P002", "W002"],
               pending=["P008", "P011", "P016", "P018"], mismatches=[
                   dict(id="P002", a="RC2.2", b="RM12.4", expected="closed", recorded="open"),
                   dict(id="W002", a="RC2.6", b="RM12.4", expected="open", recorded="closed")])
    record = {f"P{i:03d}": "closed" for i in range(1, 16) if i != 11}
    record.update(P002="open", P008="skip", P016="skip", P017="open", P019="open", W001="open", W002="closed")
    if json.loads(Path(ARGS[-1]).read_bytes()) != dict(schema="pinwitness/log-1", plan=PLAN, results=record):
        raise ValueError("Changed simulated relay readings")

    def valid(topic, code, reply):
        if topic == "other":
            return field.model_check.valid(topic, code, reply)
        return (code == 0 and reply.get("topic") == topic and reply.get("raw", "").strip() == topic
                and reply.get("plan") == PLAN and reply.get("status") == "blocked"
                and reply.get("evidence") == dict(changes=changes, probes=probes, coverage=coverage, log=log)[topic])

    out = field.context("relay", argv=ARGS, expected=(valid, progress), options=relay_fixture.OPTIONS,
                        scope=scope, moved=DX)
    report = out[1]
    report["excluded"] = list(relay_fixture.OPTIONS["skip"])
    check_plan(report, analysis.freeze(native.load(ARGS[2])))
    return out


if __name__ == "__main__":
    context()
    print("Verified both relay maps, access reasons, movements, steps, net pairs and simulated readings.")
