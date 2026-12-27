"""One public sample, read from the native two-revision fixture and its simulated log."""
from tools import greenhouse_fixture

SCENE = ("mist", "温室双探头 · 换脚和记录矛盾",
         "greenhouse-test/Mist-26", "greenhouse-test/Mist-23", "greenhouse-test/readings.json",
         greenhouse_fixture.OPTIONS, "P005", "mist", ["P005","W001","P017","W002"])


def arguments():
    _, _, current, prior, log, options, *_ = SCENE
    args = ["examples/"+current, "--base", "examples/"+prior, "--face", options["face"]]
    for key in options["skip"]:
        args += ["--skip", key]
    return args + ["--isolation", str(options["isolation"]), "--log", "examples/"+log]
