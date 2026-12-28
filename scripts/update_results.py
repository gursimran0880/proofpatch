"""Write the measured results from bench/results into README.md, so no number is typed by hand."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABELS = {"solved": "solved", "false_fix": "**false fix**", "not_fixed": "**not fixed**"}


def section(summary: dict) -> str:
    rate = f"{summary['solve_rate']:.0%}" if summary["tasks_run"] else "none"
    missing = summary["tasks_total"] - summary["tasks_run"]
    lines = [
        f"`{summary['model']}` on {summary['tasks_run']} of {summary['tasks_total']} projects, "
        f"one counted attempt each, at most {summary['max_steps']} steps, "
        f"in Docker {summary['docker']}." + (f" {missing} not run yet." if missing else ""),
        "",
        "| Solve rate | Solved | False fixes | Not fixed | Median steps | Median time | Tokens |",
        "|---|---|---|---|---|---|---|",
        f"| **{rate}** | {summary['solved']} | {summary['false_fixes']} | {summary['not_fixed']} "
        f"| {summary['median_steps']:g} | {summary['median_seconds']:.0f}s "
        f"| {summary['total_tokens']:,} |",
        "",
        "<details><summary>Every project</summary>",
        "",
        "| Project | Bug | Result | Steps | Time |",
        "|---|---|---|---|---|",
        *[
            f"| {t['task']} | {t['kind']} | {LABELS.get(t['outcome'], t['outcome'])} "
            f"| {t['steps']} | {t['seconds']:.0f}s |"
            for t in summary["tasks"]
        ],
        "",
        "</details>",
    ]
    return "\n".join(lines)


def main() -> None:
    summaries = [
        json.loads(path.read_text("utf-8"))
        for path in sorted((ROOT / "bench/results").glob("*/summary.json"))
    ]
    body = "\n\n".join(section(summary) for summary in summaries) or "No results yet."
    readme = ROOT / "README.md"
    text, count = re.subn(
        r"(<!-- results:start -->\n).*?(\n<!-- results:end -->)",
        lambda match: match[1] + body + match[2],
        readme.read_text("utf-8"),
        flags=re.DOTALL,
    )
    if count != 1:
        raise SystemExit("README.md has no results markers")
    readme.write_text(text, "utf-8", newline="\n")
    print(f"wrote {len(summaries)} result set(s)")


if __name__ == "__main__":
    main()
