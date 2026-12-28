"""Copy benchmark results into site/data, unchanged, after checking they are safe to publish.

python scripts/export_site.py [--repo https://github.com/you/proofpatch]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from bench.run import RESULTS  # noqa: E402
from proofpatch import __version__  # noqa: E402
from proofpatch.textsafe import Redactor  # noqa: E402

DATA = ROOT / "site" / "data"
LOCAL_PATH = re.compile(r"[A-Za-z]:\\+Users|/home/|/Users/", re.IGNORECASE)


def checked(text: str, source: Path) -> str:
    if Redactor().text(text) != text:
        raise SystemExit(f"stopped: {source} contains something shaped like a key")
    if LOCAL_PATH.search(text) or Path.home().name.lower() in text.lower():
        raise SystemExit(f"stopped: {source} contains a path from this computer")
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default="", help="public repository address, once there is one")
    parser.add_argument("--set", action="append", dest="sets", help="result sets, best known first")
    args = parser.parse_args()
    names = args.sets or sorted(path.parent.name for path in RESULTS.glob("*/summary.json"))
    if not names:
        raise SystemExit("no benchmark results yet")
    DATA.mkdir(parents=True, exist_ok=True)
    for old in DATA.glob("*.json"):
        old.unlink()
    sets = []
    for name in names:
        source = RESULTS / name / "summary.json"
        summary = json.loads(checked(source.read_text("utf-8"), source))
        for task in summary["tasks"]:
            log = RESULTS / name / task["task"] / "session.jsonl"
            events = [
                json.loads(line) for line in checked(log.read_text("utf-8"), log).splitlines()
            ]
            task["file"] = f"{name}--{task['task']}.json"
            (DATA / task["file"]).write_text(json.dumps(events), "utf-8")
        sets.append(summary)
    index = {"version": __version__, "repo": args.repo.rstrip("/"), "sets": sets}
    (DATA / "index.json").write_text(json.dumps(index, indent=1), "utf-8")
    print(f"exported {sum(len(s['tasks']) for s in sets)} runs from {', '.join(names)}")


if __name__ == "__main__":
    main()
