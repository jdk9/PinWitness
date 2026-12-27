"""Build an offline hardware revision lab from the checked-in native boards."""
import json
import sys
import subprocess
import tempfile
from pathlib import Path
from html.parser import HTMLParser
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import build, pack, OUT
from model_gallery import build_gallery
from ask_lab import build_ask
from study_gallery import build_study
from tools.transfer_gallery import build_transfer
from tools import challenge
from verify_sources import MANIFEST, SOURCES, verify
from pinwitness.analysis import audit

CONFLICT = "examples/simulated-conflict.json"
SERIAL = "examples/serial-test/"
SERIAL_ARGS = (SERIAL+"S.epcb2", "--base", SERIAL+"R.epcb2",
               "--skip", "CN1.1", "--skip", "CN2.4", "--isolation", "3")
BUS = "examples/bus-test/"
BUS_ARGS = (BUS+"E.epcb2", "--base", BUS+"D.epcb2", "--face", "bottom",
            "--skip", "X2.5", "--skip", "X1.7", "--isolation", "4")
RIBBON = "examples/ribbon-test/"
RIBBON_ARGS = (RIBBON+"G.epcb2", "--base", RIBBON+"F.epcb2", "--skip", "K11.6",
               "--skip", "K33.3", "--skip", "K44.7", "--isolation", "5")
MOTION = "examples/motion-test/"
RELAY = "examples/relay-test/"
RELAY_ARGS = (RELAY+"V.epcb2", "--base", RELAY+"U.epcb2", "--face", "top",
              "--skip","RM12.5","--isolation","4")
MOTION_ARGS = (MOTION+"N.epcb2", "--base", MOTION+"M.epcb2", "--face", "bottom",
               "--skip","EX7.6","--skip","EX10.7","--skip","EX13.8","--isolation","4")
EXAMPLES = ["examples/README.md", "examples/LICENSE-CERN-OHL-P-2.0.txt",
            "examples/simulated-old.json", CONFLICT, challenge.RETURN_LOG,
            *(BUS+name for name in ("README.md","D.epcb2","E.epcb2","readings.json")),
            *(RIBBON+name for name in ("README.md","F.epcb2","G.epcb2","readings.json")),
            *(MOTION+name for name in ("README.md","M.epcb2","N.epcb2","readings.json")),
            *(RELAY+name for name in ("README.md","U.epcb2","V.epcb2","readings.json")),
            *(SERIAL+name for name in ("README.md","R.epcb2","S.epcb2","readings.json"))]
PROOFS = ["LICENSE", "docs/evidence/console.json", "docs/evidence/walkthrough.json",
          MANIFEST, *SOURCES, "tools/verify_sources.py",
          "docs/cards/R001.svg", "docs/cards/P012.svg", "docs/cards/W001.svg"]
A, B = ("examples/LineCheck-" + rev for rev in "AB")


class Links(HTMLParser):
    def __init__(self, names):
        super().__init__()
        self.names = names
        self.ids = set()
        self.fragments = set()

    def handle_starttag(self, tag, attrs):
        for arg, path in attrs:
            if arg == "id" and path:
                self.ids.add(path)
            if arg not in ("href", "src"):
                continue
            if arg == "href" and path and path.startswith("#"):
                self.fragments.add(path[1:])
            elif not path or path.split("#", 1)[0] not in self.names:
                raise ValueError("Offline link is missing: " + str(path))

    def validate(self, page):
        self.feed(page)
        self.close()
        if self.fragments - self.ids:
            raise ValueError("Unknown section: " + str(sorted(self.fragments - self.ids)))


def replay(plan, log):
    """Precompute independent changes to the published log with the actual auditor."""
    cases = {}
    for name, edits in (("original", {}), ("skip", {"P012": "skip"}), ("retest", {"W001": "open"})):
        readings = {**log["results"], **edits}
        cases[name] = dict(readings=readings, audit=audit(plan, dict(log, results=readings)))
    original = cases["original"]["audit"]
    conflict = original.get("conflicts")
    if (conflict != {"open": ["W002"], "path": ["P012", "W001", "P016"]}
            or original["failed"] != ["W001"] or len(log["results"]) != 4
            or cases["skip"]["audit"]["failed"] != ["W001"]
            or cases["retest"]["audit"]["failed"]
            or any("conflicts" in cases[key]["audit"] for key in ("skip", "retest"))):
        raise ValueError("Audit no longer matches the four-step example")
    index = {s["id"]: s for s in plan["steps"]}
    direct = index[conflict["open"][0]]
    pins = [direct["a"]]
    for key in conflict["path"]:
        step = index[key]
        other, = {step["a"], step["b"]} - {pins[-1]}
        pins.append(other)
    if pins[-1] != direct["b"]:
        raise ValueError("Conflict path does not join the measured endpoints")
    return dict(pins=pins, order=conflict["path"] + conflict["open"], cases=cases)


def fixture(a, b, log=None):
    # The visual exercise always uses the actual plans and net assignments.
    if a["status"] != "compatible" or b["status"] != "blocked":
        raise RuntimeError("The two reference boards are inconsistent")
    boards = {name: {k: v["net"] for k, v in report["pads"].items() if v["ref"] in ("J4","J5")}
              for name, report in (("A", a), ("B", b))}
    expected = {"GND", "3V3", "SDA", "SCL"}
    for board in boards.values():
        for ref in ("J4", "J5"):
            if {board[ref + "." + str(n)] for n in range(1, 5)} != expected:
                raise ValueError("Unexpected signals in fixture")
    plan = b["plan"]
    index = {v["id"]: v for v in plan["steps"]}
    steps = []
    for key in ("J5.3", "J5.4"):
        pair = plan["diagnosis"][key]
        for anchor, num in zip(pair["anchors"], (pair["current"], pair["previous"])):
            step = index[num]
            if {step["a"],step["b"]} != {key,anchor} or not anchor.startswith("J4."):
                raise ValueError("Unexpected partner")
            expect = step["kind"] == "join"
            for name, nets in boards.items():
                if (nets[key] == nets[anchor]) != (expect if name == "B" else not expect):
                    raise ValueError("Probe outcome disagrees with source")
            steps.append(dict(target=key, anchor=anchor, id=num, expected=expect))
    if [v["id"] for v in steps] != ["P012","W001","P016","W002"]:
        raise ValueError("The four reference steps changed")
    if log is None:
        log = json.loads((ROOT / CONFLICT).read_bytes())
    return {"boards": boards, "steps": steps, "replay": replay(plan, log)}


def run(workspace, code, *args):
    result = subprocess.run([sys.executable,"-I","-X","utf8","pinwitness.pyz",*args],
                            cwd=workspace, encoding="utf-8", capture_output=True)
    if result.returncode != code:
        raise ValueError(f"Expected {code}, got {result.returncode}: {result.stderr}")
    return result.stdout


def verify_private(page, report, foreign_pad):
    # Public training examples can contain a pin name used on another board.
    # Check the only scene, ordered plan and complete active inventory separately.
    marker = '<script id="data" type="application/json">'
    if page.count(marker) != 1 or " href=" in page:
        raise ValueError("Private desk must have one embedded document and no links")
    snapshot = json.loads(page.split(marker,1)[1].split("</script>",1)[0])
    if snapshot["public"] or set(snapshot["scenes"]) != {"local"}:
        raise ValueError("Unexpected scene in private desk")
    board = snapshot["scenes"]["local"]
    if (board["plan"] != report["plan"]["id"] or board["current"] != report["name"]
            or sorted(board["allPads"]) != sorted(report["pads"]) or foreign_pad in json.dumps(board)
            or [c["id"] for c in board["cards"]] != [s["id"] for s in report["plan"]["steps"]]):
        raise ValueError("Wrong board, inventory or plan in private desk")


def main():
    data = {name: (ROOT/name).read_bytes() for name in EXAMPLES + PROOFS}
    sheets = verify(data)
    build()
    data["pinwitness.pyz"] = (OUT/"pinwitness.pyz").read_bytes()
    with tempfile.TemporaryDirectory(prefix="pw-lab-") as tmp:
        d = Path(tmp)/"离线检查台 1.8"
        for name, value in data.items():
            out = d / name
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(value)
        reports = {}
        for case, code, command in (
            ("ok", 0, [A, "--base", A]),
            ("diagnose", 1, [B, "--base", A, "--diagnose"]),
            ("return", 1, [A,"--base",B,"--net","SDA","--net","SCL","--skip","J1.3",
                           "--face","bottom","--diagnose"]),
            ("serial", 1, [*SERIAL_ARGS, "--diagnose"]),
            ("bus", 1, [*BUS_ARGS, "--diagnose"]),
            ("ribbon", 1, [*RIBBON_ARGS, "--diagnose"]),
            ("motion", 1, [*MOTION_ARGS, "--diagnose"]),
            ("relay", 1, [*RELAY_ARGS, "--diagnose"]),
            ("partial", 0, [A+"/pcb/PCB1.epcb2", "--face","bottom","--skip","J1.3",
                            "--net","SDA","--net","SCL","--isolation","-1"])):
            folder = "reports/" + case
            run(d, code, "check", *command, "-o", folder)
            for filename in ("report.json", "probes.csv", "index.html"):
                key = folder + "/" + filename
                data[key] = (d / key).read_bytes()
            reports[case] = json.loads(data[folder + "/report.json"])
        if reports["partial"]["plan"]["summary"]["accessible"] != 9:
            raise ValueError("Incorrect bottom preview")
        if reports["return"]["plan"]["id"] != challenge.PLAN:
            raise ValueError("Wrong replacement board plan")
        for rev, case in (("A", "ok"), ("B", "diagnose")):
            nets = {key: p["net"] for key, p in reports[case]["pads"].items()}
            if nets != {key: net for key, (net, _) in sheets[rev].items()}:
                raise ValueError(f"LineCheck-{rev} · 程序生成的 PCB 引脚表与原理图不一致")
        sample = json.loads(data[CONFLICT])
        values = fixture(reports["ok"], reports["diagnose"], sample)
        template = (ROOT/"lab"/"index.html").read_text("utf-8")
        token = '<script id="fixture" type="application/json">{}</script>'
        if template.count(token) != 1:
            raise ValueError("Missing fixture position")
        stub = json.dumps(values,ensure_ascii=True,sort_keys=True).replace("<","\\u003c")
        page = template.replace(token,token.replace("{}",stub))
        data["models/index.html"] = build_gallery()
        data["ask/index.html"] = build_ask()
        data["models/paired.html"] = build_study(False)
        data["models/challenge.html"] = build_study(True)
        data["models/field.html"] = build_study("field")
        data["models/transfer.html"] = build_transfer()
        Links(data).validate(page)
        data["index.html"] = page.encode("utf-8")
        for path in ("ask/index.html","models/paired.html","models/challenge.html",
                     "models/field.html","models/transfer.html"):
            links = {"../"+key for key in data}
            links.update(key.split("/",1)[1] for key in data if key.startswith(path.split("/",1)[0]+"/"))
            Links(links).validate(data[path].decode("utf-8"))
        target = OUT / "PinWitness-lab.zip"
        pack(target, data)
        test = Path(tmp)/"二次解压"
        with ZipFile(target) as z:
            if z.testzip() or sorted(data) != sorted(z.namelist()):
                raise ValueError("Lab ZIP validation failed")
            z.extractall(test)
        log = "examples/simulated-old.json"
        result = json.loads(run(test, 4, "audit", "reports/diagnose/report.json", log))
        if result["failed"] != ["P012","W001"] or len(result["pending"]) != 22:
            raise ValueError("Wrong replay outcome")
        run(test, 2, "audit", "reports/ok/report.json", log)
        for name, case in values["replay"]["cases"].items():
            path = CONFLICT
            if name != "original":
                path = name + ".json"
                (test / path).write_text(json.dumps(dict(sample, results=case["readings"])), "utf-8")
            code = 3 if name == "retest" else 4
            check = json.loads(run(test, code, "audit", "reports/diagnose/report.json", path))
            if check != case["audit"]:
                raise ValueError("Offline audit differs from interactive example: " + name)
        reply = json.loads(run(test, 0, "ask", B, "--base", A, "--log", CONFLICT, "--topic", "log", "--json"))
        if reply["evidence"]["conflicts"] != values["replay"]["cases"]["original"]["audit"]["conflicts"]:
            raise ValueError("Conflicting readings did not survive packaging")
        direct = json.loads(run(test,0,"ask",*challenge.RETURN[:-1],challenge.RETURN_LOG,
                                "--step","P002","--step","W002","--json"))
        skipped, disputed = direct["evidence"]
        if (direct["plan"] != challenge.PLAN or skipped["result"] != "skip" or
                disputed["result"] != "match" or not disputed["conflict"]):
            raise ValueError("Incorrect skipped or disputed reading")
        detail = json.loads(run(test,0,"ask",B,"--base",A,"--log",log,
                                "--question","P012 测对了吗？","--explain","--json"))
        if (detail["route"]["choice"]!="log" or detail["detail"][0]["result"]!="mismatch"
                or detail["detail"][0]["id"]!="P012"):
            raise ValueError("Offline question did not resolve to the correct reading")
        records = SERIAL+"readings.json"
        result = json.loads(run(test, 3, "audit", "reports/serial/report.json", records))
        if (result["tested"] != 13 or result["failed"]
                or result["pending"] != ["P004","P005","P010","P012","P015"]):
            raise ValueError("Inaccurate simulated serial test")
        board = (*SERIAL_ARGS, "--log", records)
        changed, omitted = json.loads(run(test, 0, "ask", *board, "--pin", "CN4.2",
                                          "--pin", "CN1.1", "--json"))["evidence"]
        if ([changed[k]["net"] for k in ("prior","current")] != ["UART_RX","UART_TX"]
                or omitted["access"] != "hidden" or omitted["steps"]):
            raise ValueError("Serial pin lookup failed")
        run(test, 0, "desk", *board, "-o", "问答页.html")
        private = (test/"问答页.html").read_text("utf-8")
        verify_private(private,reports["serial"],"J5.3")
        records = BUS+"readings.json"
        result = json.loads(run(test, 4, "audit", "reports/bus/report.json", records))
        if result["tested"]!=22 or result["failed"]!=["P004","W002"] or result["pending"]:
            raise ValueError("Inaccurate simulated bus test")
        board = (*BUS_ARGS, "--log", records)
        items = json.loads(run(test, 0, "ask", *board, "--pin", "X2.5", "--pin", "X3.6",
                               "--pin", "X1.5", "--pin", "X2.1", "--json"))["evidence"]
        if (not items[0]["excluded"] or items[0]["wrongFace"] or not items[1]["wrongFace"]
                or items[1]["excluded"] or items[2]["access"]!="unassigned" or items[3]["onFace"]!="both"):
            raise ValueError("Incorrect access reasons")
        fixed = json.loads(run(test, 0, "ask", *board, "--question",
                               "P004 和 W002 哪一支表笔可以不动？", "--json"))
        if fixed["joint"]["fixed"]!="X4.3" or [r["id"] for r in fixed["detail"]]!=["P004","W002"]:
            raise ValueError("Incorrect common contact")
        run(test, 0, "desk", *board, "-o", "总线问答.html")
        page = (test/"总线问答.html").read_text("utf-8")
        verify_private(page,reports["bus"],"CN4.2")
        records = RIBBON+"readings.json"
        result = json.loads(run(test, 4, "audit", "reports/ribbon/report.json", records))
        if result["tested"]!=32 or result["failed"]!=["P022","P025","W001","W002"] or len(result["pending"])!=6:
            raise ValueError("Inaccurate simulated ribbon test")
        ribbon = (*RIBBON_ARGS,"--log",records)
        view = json.loads(run(test,0,"ask",*ribbon,"--net-pair","SYNC_N","SYNC_P","--json"))
        if view["evidence"]["steps"]!=["W001","W002"] or view["plan"]!=reports["ribbon"]["plan"]["id"]:
            raise ValueError("Supplemental steps should add one distinct isolation pair")
        question = "K11.6 被排除了吗？"
        info = json.loads(run(test,0,"ask",*ribbon,"--question",question,"--explain","--json"))
        pin, = info["pins"]
        if (info["plan"]!=reports["ribbon"]["plan"]["id"] or pin["key"]!="K11.6"
                or not pin["wrongFace"] or not pin["excluded"] or info["workload"]["unplanned"]!=39):
            raise ValueError("Lost an exclusion reason or counted it twice")
        encoder = (*MOTION_ARGS,"--log",MOTION+"readings.json")
        relay = (*RELAY_ARGS,"--log",RELAY+"readings.json")
        checked = json.loads(run(test,4,"audit","reports/relay/report.json",relay[-1]))
        if (checked["tested"]!=17 or checked["failed"]!=["P002","W002"]
                or sorted(checked["pending"])!=["P008","P011","P016","P018"]):
            raise ValueError("Relay fixture lost the difference between wrong and unmeasured")
        query = "Which entries on the measurement sheet are still blank?"
        found = json.loads(run(test,0,"ask",*relay,"--question",query,"--json"))
        if (found["plan"]!=reports["relay"]["plan"]["id"] or found["logFilter"]["count"]!=2
                or [s["id"] for s in found["detail"]]!=["P011","P018"]):
            raise ValueError("Incorrect blank rows for the synthetic relay connector")
        result = json.loads(run(test,4,"audit","reports/motion/report.json",encoder[-1]))
        if result["tested"]!=21 or result["failed"]!=["P007","W001"] or len(result["pending"])!=6:
            raise ValueError("Inaccurate simulated encoder test")
        view = json.loads(run(test,0,"ask",*encoder,"--pin","EX10.2","--pin","EX13.3","--xy","--json"))
        shifted, reassigned = view["positions"]
        if (view["plan"]!=reports["motion"]["plan"]["id"] or shifted["delta"]["dx"]!=.635
                or shifted["delta"]["dy"]!=-.254 or reassigned["delta"]["distance"]!=0
                or reassigned["prior"]["net"]!="ENC_A" or reassigned["current"]["net"]!="ENC_B"):
            raise ValueError("Wrong movement or pin assignment")
        # A valid pin from a different board must not yield a generic report.
        if (run(test,2,"ask",*encoder,"--question",question,"--explain","--json").strip()
                or run(test,2,"ask",*ribbon,"--pin","EX10.2","--xy","--json").strip()):
            raise ValueError("A cross-board lookup returned evidence")
        print(f"OK  {len(data)} files, {len(reports)} reports, 4 paired steps, 3 conflict trials and offline Q&A")


if __name__ == "__main__":
    main()
