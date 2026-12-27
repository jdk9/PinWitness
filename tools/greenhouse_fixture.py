"""Deterministic synthetic projects for a two-probe greenhouse adapter.

These are parser fixtures, without copper routing or any claim of EDA validation.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from tests import support

HOME = ROOT / "examples" / "greenhouse-test"
REVISIONS = ("23", "26")
OPTIONS = dict(face="bottom", skip=["KM8.3", "VB5.3"], isolation=5)

# Local pad centres in mil. 1 and 2 are single-sided pads, 12 is plated through.
# Pin numbers follow the electrical assignment, not a coordinate sort.
FOOTPRINTS = {
    "console": [(-300, 85, 12), (-300, -85, 12), (-150, 85, 2), (150, 85, 2),
                (0, 85, 2), (-150, -85, 2), (150, -85, 2), (0, -85, 2),
                (300, 85, 12), (300, -85, 1)],
    "probe": [(0, 0, 12), (112, 0, 12), (254, 0, 2), (410, 0, 12),
              (548, 0, 1), (700, 0, 1)],
    "monitor": [(-335, 0, 12), (-205, 0, 2), (-70, 0, 2),
                (75, 0, 2), (200, 0, 2), (352, 0, 2)],
    "supply": [(-61, 50, 12), (61, 50, 12), (-61, -50, 2), (61, -50, 2)],
    "ready": [(-180, 0, 2), (-92, 0, 2), (0, 0, 12), (107, 0, 12)],
}


def stream(revision):
    if revision not in REVISIONS:
        raise ValueError("Unknown synthetic Mist revision")
    rows = []
    for name, pads in FOOTPRINTS.items():
        rows.append(support.header("FOOTPRINT", name))
        for i, (x, y, layer) in enumerate(pads, 1):
            hole = {"width": 26} if layer == 12 else None
            rows.append(support.pad(str(i), f"site{i}", centerX=x, centerY=y, layerId=layer,
                                    plated=bool(hole), hole=hole))
    rows.extend([
        support.header(uid="synthetic-mist-" + revision),
        support.row("META", "META", {"title": "Dewlink-" + revision}),
        support.row("POLY", "outline", {"layerId": 11, "path": [
            0, 0, "L", 2080, 0, "L", 2080, 1470, "L", 1910, 1640,
            "L", 0, 1640, "L", 0, 0]}),
    ])
    first, second = ("ROOT_DQ", "CANOPY_DQ") if revision == "23" else ("CANOPY_DQ", "ROOT_DQ")
    clock = "SAMPLE_CLK" if revision == "23" else "PROBE_CLK"
    power_x, power_y = (570, 655) if revision == "23" else (534, 703)
    connectors = [
        ("CN31", "console", 1060, 1260, 0,
         ("GND", "3V3", first, second, clock, "ROOT_RDY", "CANOPY_RDY", "PWR_OK", "HOLD_N", "DRAIN")),
        ("SD2", "probe", 155, 440, 90, ("GND", "3V3", clock, "ROOT_DQ", "ROOT_RDY", "DRAIN")),
        ("SD14", "probe", 1910, 1270, 270, ("GND", "3V3", clock, "CANOPY_DQ", "CANOPY_RDY", "DRAIN")),
        ("KM8", "monitor", 1030, 160, 0, ("GND", "ROOT_DQ", clock, "CANOPY_DQ", "HOLD_N", "")),
        ("VB5", "supply", power_x, power_y, 0, ("3V3", "GND", "PWR_OK", "HOLD_N")),
        ("RD20", "ready", 1510, 620, 90, ("ROOT_RDY", "CANOPY_RDY", "GND", "3V3")),
    ]
    for ref, name, x, y, angle, nets in connectors:
        if len(nets) != len(FOOTPRINTS[name]):
            raise ValueError("Missing pad assignment for " + ref)
        owner = ref.lower()
        rows.extend((support.component(owner, x=x, y=y, angle=angle),
                     support.attr("Designator", ref, owner),
                     support.attr("Footprint", name, owner)))
        rows.extend(support.mapping(net, str(i), owner, f"site{i}") for i, net in enumerate(nets, 1))
    return support.stream(rows) + b"\n"


def projects():
    for revision in REVISIONS:
        folder = Path("Mist-" + revision)
        uid = "synthetic-mist-" + revision
        title = "Dewlink-" + revision
        index = {"profile": {"pcbs": {uid: {"uuid": uid, "title": title}}}}
        yield folder / (folder.name + ".eprj3"), (json.dumps(index, indent=2) + "\n").encode("utf-8")
        yield folder / "pcb" / (title + ".epcb2"), stream(revision)


def verify():
    for name, data in projects():
        if (HOME / name).read_bytes() != data:
            raise ValueError(f"Synthetic project differs from generator: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="Create both synthetic projects in a NEW directory")
    args = parser.parse_args()
    if args.export is None:
        verify()
        print("Both synthetic greenhouse projects reproduced byte for byte.")
        return
    args.export.mkdir()
    for name, data in projects():
        path = args.export / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


if __name__ == "__main__":
    main()
