"""Synthetic relay-controller adapter in native record syntax. Never for fabrication."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))
from tests import support

HOME = ROOT / "examples/relay-test"
OPTIONS = dict(face="top", skip=["RM12.5"], isolation=4)

# Local centre in mil, then layer (12 = plated through). The two channel
# connectors share one footprint but point in opposite directions.
FOOTPRINTS = {
    "control": [(0, 0, 12), (90, 0, 1), (190, 0, 1), (300, 0, 12),
                (20, 170, 2), (130, 170, 1), (260, 170, 1), (400, 170, 1)],
    "channel": [(0, 0, 12), (125, 0, 12), (250, 0, 1), (375, 0, 1)],
    "monitor": [(0, 0, 12), (160, 0, 1), (320, 0, 2),
                (0, 180, 1), (160, 180, 1), (320, 180, 1)],
    "service": [(-255, 0, 1), (-120, 0, 12), (0, 0, 1), (155, 0, 1), (340, 0, 2)],
}


def stream(revision):
    if revision not in ("U", "V"):
        raise ValueError("Expected relay revision U or V")
    rows = []
    for name, centres in FOOTPRINTS.items():
        rows.append(support.header("FOOTPRINT", name))
        for n, (x, y, layer) in enumerate(centres, 1):
            hole = dict(hole={"width": 28}, plated=True) if layer == 12 else {}
            rows.append(support.pad(str(n), f"p{n}", centerX=x, centerY=y, layerId=layer, **hole))
    rows.extend([support.header(uid="relay-" + revision),
                 support.row("META", "META", {"title": "Synthetic-Relay-" + revision})])
    first, second = ("DRIVE_A", "DRIVE_B") if revision == "U" else ("DRIVE_B", "DRIVE_A")
    connectors = [
        ("RC2", "control", 400, 400, 0,
         ("GND", "DRIVE_A", "SENSE_A", "VREF", "GUARD", "DRIVE_B", "SENSE_B", "ENABLE")),
        ("RA5", "channel", 240, 150, 90, ("GND", "DRIVE_A", "SENSE_A", "ENABLE")),
        ("RB9", "channel", 230, 1150, 270, ("GND", "DRIVE_B", "SENSE_B", "ENABLE")),
        ("RM12", "monitor", 1410, 720, 180, ("GND", first, "GUARD", second, "VREF", "ENABLE")),
        ("TX20", "service", 790, 1210, 0 if revision == "U" else 180,
         ("SENSE_A", "GND", "ENABLE", "", "SENSE_B")),
    ]
    for ref, footprint, x, y, angle, nets in connectors:
        owner = ref.lower()
        rows.extend((support.component(owner, x=x, y=y, angle=angle),
                     support.attr("Footprint", footprint, owner),
                     support.attr("Designator", ref, owner)))
        rows.extend(support.mapping(net, str(n), owner, f"p{n}") for n, net in enumerate(nets, 1))
    return support.stream(rows) + b"\n"


def verify():
    for revision in ("U", "V"):
        if stream(revision) != (HOME / (revision + ".epcb2")).read_bytes():
            raise ValueError("Relay fixture changed " + revision)
    print("Both synthetic relay fixtures reproduced byte for byte.")


if __name__ == "__main__":
    verify()
