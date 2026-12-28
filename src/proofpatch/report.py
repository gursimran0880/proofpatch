"""Turn a FixReport into files a person can read."""

from __future__ import annotations

from html import escape
from pathlib import Path

from proofpatch.fixtests import FixReport, Patch, TestSummary
from proofpatch.textsafe import visible

HEADLINES = {
    "fixed": "Fixed: every failing test now passes and nothing else broke",
    "not_fixed": "Not fixed",
    "rejected": "Rejected: a protected file was changed",
    "nothing_to_fix": "Nothing to fix: all tests already pass",
    "no_tests": "No tests were found",
    "model_error": "Stopped: the model could not answer",
}


def _tests_line(label: str, tests: TestSummary | None) -> str:
    if tests is None:
        return f"{label}: not run"
    end = "timed out" if tests.timed_out else f"exit code {tests.exit_code}"
    return f"{label}: {tests.passed} passed, {len(tests.broken)} failing ({end})"


def summary_lines(report: FixReport) -> list[str]:
    lines = [HEADLINES[report.status], _tests_line("Before", report.before)]
    if report.after:
        lines.append(_tests_line("After", report.after))
    lines.append(
        f"Model: {report.model}, {report.steps} steps, "
        f"{report.input_tokens + report.output_tokens} tokens, {report.seconds:.0f}s"
    )
    if report.error:
        lines.append(f"Error: {report.error}")
    lines += [f"Problem: {problem}" for problem in report.problems]
    if report.left_out:
        lines.append(f"Not copied to the sandbox: {', '.join(report.left_out[:10])}")
    return [visible(line) for line in lines]


def _diff_html(diff: str) -> str:
    rows = []
    for line in visible(diff).split("\n"):
        kind = (
            "file" if line.startswith(("+++", "---"))
            else "add" if line.startswith("+")
            else "del" if line.startswith("-")
            else "hunk" if line.startswith("@@")
            else ""
        )  # fmt: skip
        rows.append(f'<span class="{kind}">{escape(line)}</span>')
    return "\n".join(rows)


_STYLE = """
:root{color-scheme:light dark;--bg:#fbfbf9;--fg:#1d2320;--soft:#5d6762;--line:#d9ded9;--card:#fff;
--add:#1c6b3c;--addbg:#e6f4ea;--del:#a3262a;--delbg:#fbeaea}
@media(prefers-color-scheme:dark){:root{--bg:#141816;--fg:#e6ebe7;--soft:#9aa59f;--line:#2f3733;
--card:#1b211e;--add:#8fd6a8;--addbg:#17301f;--del:#f0a3a3;--delbg:#371c1d}}
body{margin:0 auto;padding:2rem 1rem;max-width:60rem;background:var(--bg);color:var(--fg);
font:16px/1.55 system-ui,sans-serif}h1{font-size:1.5rem;line-height:1.25}h2{font-size:1.1rem;
margin-top:2rem}pre{background:var(--card);border:1px solid var(--line);border-radius:6px;
padding:1rem;overflow-x:auto;font:13px/1.5 ui-monospace,Consolas,monospace}.soft{color:var(--soft)}
pre span{display:inline-block;min-width:100%}.add{color:var(--add);background:var(--addbg)}
.del{color:var(--del);background:var(--delbg)}.hunk,.file{color:var(--soft)}
"""


def to_html(report: FixReport) -> str:
    lines = summary_lines(report)
    # The policy forbids scripts and network access, so a report cannot run anything.
    parts = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" '
        "content=\"default-src 'none'; style-src 'unsafe-inline'\">",
        f"<title>ProofPatch: {escape(visible(report.project))}</title><style>{_STYLE}</style>",
        f"</head><body><h1>{escape(lines[0])}</h1>",
        f'<p class="soft">Project {escape(visible(report.project))}, run '
        f"{escape(report.run_id)}</p><ul>",
        *[f"<li>{escape(line)}</li>" for line in lines[1:]],
        "</ul>",
    ]
    if report.explanation:
        parts.append(
            "<h2>What the model says</h2><p class='soft'>Written by the model. The test results "
            f"are the evidence.</p><pre>{escape(visible(report.explanation))}</pre>"
        )
    if report.diff:
        parts.append(f"<h2>Changes</h2><pre>{_diff_html(report.diff)}</pre>")
    for title, tests in (("Tests after", report.after), ("Tests before", report.before)):
        if tests:
            parts.append(f"<h2>{title}</h2><pre>{escape(visible(tests.output))}</pre>")
    return "\n".join(parts) + "</body></html>\n"


def write_report(run_dir: Path, report: FixReport, patch: Patch) -> None:
    run_dir.joinpath("report.json").write_text(report.model_dump_json(indent=2), "utf-8")
    run_dir.joinpath("report.html").write_text(to_html(report), "utf-8")
    if patch.changes:
        run_dir.joinpath("patch.json").write_text(patch.model_dump_json(indent=2), "utf-8")
        run_dir.joinpath("changes.diff").write_text(report.diff + "\n", "utf-8", newline="\n")
