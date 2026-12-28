"""Run the benchmark with a real model in the real Docker sandbox.

    python -m bench.run --name gpt-oss-120b --env-file .env
    python -m bench.run --name gpt-oss-120b --env-file .env      # continues where it stopped

One result file per task is written as soon as the task ends, and a finished task is never
run again under the same name. So a result cannot be quietly replaced by a luckier one.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from bench.tasks import Task, load_tasks
from proofpatch import __version__
from proofpatch.config import read_groq_key
from proofpatch.evidence import run_tests
from proofpatch.fixtests import FixOptions, run_fix
from proofpatch.loop import Limits
from proofpatch.models import DEFAULT_MODEL, build_model
from proofpatch.report import write_report
from proofpatch.sandbox import DockerSandbox, SandboxError
from proofpatch.session import SessionLog
from proofpatch.textsafe import Redactor
from proofpatch.workspace import overlay

RESULTS = Path(__file__).parent / "results"


def run_task(task: Task, model, sandbox, folder: Path, redactor: Redactor, limits: Limits) -> dict:
    folder.mkdir(parents=True)
    with SessionLog(folder / "session.jsonl", redactor) as log:
        report, patch = run_fix(
            task.project, model, sandbox, folder, log,
            options=FixOptions(limits=limits), redactor=redactor,
        )  # fmt: skip
        hidden_passed = None
        if report.status == "fixed":
            graded = folder / "graded"
            overlay(task.project, patch.changes, graded)
            task.add_hidden_checks(graded)
            check = run_tests(sandbox, graded)
            hidden_passed = check.green
            log.write("hidden", passed=hidden_passed, broken=check.broken)
            shutil.rmtree(graded)
    write_report(folder, report, patch)
    (folder / "patch.json").unlink(missing_ok=True)  # Holds local paths; not needed here.
    outcome = report.status
    if report.status == "fixed":
        outcome = "solved" if hidden_passed else "false_fix"
    return {
        "task": task.name, "kind": task.kind, "outcome": outcome,
        "stop_reason": report.stop_reason, "error": report.error, "steps": report.steps,
        "denied": report.denied, "seconds": report.seconds,
        "input_tokens": report.input_tokens, "output_tokens": report.output_tokens,
    }  # fmt: skip


def summarize(name: str, info: dict, rows: list[dict], total: int) -> dict:
    count = len(rows)

    def number(outcome: str) -> int:
        return sum(row["outcome"] == outcome for row in rows)

    return {
        "name": name, **info, "tasks_total": total, "tasks_run": count,
        "solved": number("solved"), "false_fixes": number("false_fix"),
        "not_fixed": count - number("solved") - number("false_fix"),
        "solve_rate": round(number("solved") / count, 3) if count else None,
        "median_steps": statistics.median(row["steps"] for row in rows) if rows else None,
        "median_seconds": statistics.median(row["seconds"] for row in rows) if rows else None,
        "total_tokens": sum(row["input_tokens"] + row["output_tokens"] for row in rows),
        "tasks": rows,
    }  # fmt: skip


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True, help="folder name for this set of results")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--only", action="append", default=[], help="task name; can be repeated")
    parser.add_argument("--max-steps", type=int, default=25)
    args = parser.parse_args()

    sandbox = DockerSandbox()
    docker = sandbox.check()
    key = read_groq_key(args.env_file) if args.model.startswith("groq:") else None
    redactor = Redactor([key] if key else [])
    model = build_model(args.model, key, lambda s, why: print(f"    waiting {s:.0f}s: {why}"))
    limits = Limits(max_steps=args.max_steps)
    output = RESULTS / args.name
    scratch = Path(os.environ.get("PROOFPATCH_HOME", ".runs")).resolve() / "bench" / args.name
    output.mkdir(parents=True, exist_ok=True)

    tasks = load_tasks()
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    for task in tasks:
        target = output / task.name
        if (target / "result.json").exists() or (args.only and task.name not in args.only):
            continue
        working = scratch / task.name
        shutil.rmtree(working, ignore_errors=True)
        try:
            row = run_task(task, model, sandbox, working, redactor, limits)
        except SandboxError as error:
            # The computer failed, not the agent. Keep what is done and leave this task open.
            print(f"{task.name}: not counted, sandbox error: {error}")
            break
        if row["outcome"] == "model_error":
            # The model service failed, not the agent. Leave the task open, and say so.
            print(f"{task.name}: not counted, model error: {row['error']}")
            break
        row |= {
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
            "commit": commit.stdout.strip(),
        }
        shutil.copytree(working, target)
        (target / "result.json").write_text(json.dumps(row, indent=2) + "\n", "utf-8")
        print(
            f"{task.name}: {row['outcome']}, {row['steps']} steps, {row['seconds']:.0f}s",
            flush=True,
        )

    rows = [
        json.loads((output / task.name / "result.json").read_text("utf-8"))
        for task in tasks
        if (output / task.name / "result.json").exists()
    ]
    info = {
        "model": model.name,
        "version": __version__,
        "docker": docker,
        "max_steps": args.max_steps,
    }
    summary = summarize(args.name, info, rows, len(tasks))
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", "utf-8")
    print({key: value for key, value in summary.items() if key != "tasks"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
