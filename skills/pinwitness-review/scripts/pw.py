"""Load only the engine that accompanies this skill or its source repository."""
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
container = here / "pinwitness.pyz"
if not container.is_file():
    container = here.parents[2]
    if not (container / "pinwitness" / "native.py").is_file():
        sys.exit("缺少配套引擎。请在原仓库中运行，或完整解压 pinwitness-review.zip。")
sys.path.insert(0, str(container))
from pinwitness.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
