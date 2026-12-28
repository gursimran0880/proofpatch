"""The command line."""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import sys
from collections.abc import Sequence
from datetime import datetime
from importlib.resources import as_file, files
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from proofpatch import __version__
from proofpatch.config import ConfigError, home, read_gemini_key
from proofpatch.evidence import run_tests
from proofpatch.fixtests import FixOptions, Patch, run_fix
from proofpatch.loop import Limits
from proofpatch.models import DEFAULT_MODEL, ModelError, build_model
from proofpatch.paths import PathError, normalize
from proofpatch.permissions import Policy, Verdict
from proofpatch.report import summary_lines, write_report
from proofpatch.sandbox import IMAGE, DockerSandbox, SandboxError, SandboxLimits
from proofpatch.session import SessionLog
from proofpatch.textsafe import Redactor, visible
from proofpatch.workspace import WorkspaceError, apply_changes, make_diff, snapshot

EXIT_OK, EXIT_NOT_FIXED, EXIT_ERROR = 0, 1, 2


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="proofpatch", description="Repair failing tests in a sandbox and show the evidence."
    )
    parser.add_argument("--version", action="version", version=f"proofpatch {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    fix = commands.add_parser("fix-tests", help="find and fix the cause of failing tests")
    fix.add_argument("project", type=Path, help="folder of a Python project that uses pytest")
    fix.add_argument(
        "--model",
        default=os.environ.get("PROOFPATCH_MODEL", DEFAULT_MODEL),
        help="gemini:<name> or ollama:<name> (default: %(default)s)",
    )
    fix.add_argument("--env-file", type=Path, help="file that holds GEMINI_API_KEY")
    fix.add_argument("--image", default=IMAGE, help="your own Docker image with Python and pytest")
    fix.add_argument("--max-steps", type=_positive, default=25, help="requests to the model")
    fix.add_argument("--max-minutes", type=_positive, default=15)
    fix.add_argument("--test-seconds", type=_positive, default=60, help="limit per command")
    fix.add_argument("--memory", default="512m", help="sandbox memory limit")
    fix.add_argument("--ask", action="store_true", help="confirm every edit and command")
    fix.add_argument(
        "--allow-command", action="append", default=[], metavar="NAME",
        help="let the agent run this program in the sandbox without asking",
    )  # fmt: skip

    apply = commands.add_parser("apply", help="apply a fix from an earlier run")
    apply.add_argument("run_id")

    setup = commands.add_parser("setup", help="build the sandbox image (uses the network once)")
    setup.add_argument("--image", default=IMAGE, help=argparse.SUPPRESS)
    commands.add_parser("doctor", help="check Docker, the sandbox image and the model key")
    demo = commands.add_parser("demo", help="create a small broken project to try")
    demo.add_argument("folder", type=Path)
    return parser


def _confirm(question: str) -> bool:
    if not sys.stdin.isatty():
        return False
    try:
        return input(f"{question} Type yes to continue: ").strip().lower() == "yes"
    except EOFError:
        return False


def _ask_about_tool(tool: str, arguments: dict, verdict: Verdict) -> bool:
    print(f"\nThe agent wants to use {tool} ({verdict.reason}):")
    for name, value in arguments.items():
        print(f"  {name}: {visible(str(value))}")
    return _confirm("Allow this in the sandbox?")


def _show_event(event: dict[str, Any]) -> None:
    match event["type"]:
        case "tests":
            print(f"  tests {event['phase']}: {event['passed']} passed, "
                  f"{len(event['broken'])} failing")  # fmt: skip
        case "tool":
            args = event["arguments"] if isinstance(event["arguments"], dict) else {}
            target = args.get("command") or args.get("path") or args.get("text") or ""
            first = str(event["result"]).split("\n", 1)[0]
            target, first = visible(str(target))[:70], visible(first)[:90]
            print(f"  step {event['step']}: {event['name']} {target} [{event['decision']}] {first}")
        case "wait":
            print(f"  waiting {event['seconds']:.0f}s: {event['why']}")


def _show_diff(diff: str) -> None:
    print("\n" + visible(diff) + "\n")


def _apply(patch: Patch, sandbox: DockerSandbox | None, pytest_args: tuple[str, ...] = ()) -> int:
    project = Path(patch.project)
    apply_changes(project, patch.changes)
    print(f"Applied to {project}")
    if sandbox is None:
        return EXIT_OK
    # Prove it on the real files, copied fresh into the sandbox.
    check_dir = home() / "check" / secrets.token_hex(4)
    try:
        snapshot(project, check_dir)
        result = run_tests(sandbox, check_dir, pytest_args)
    finally:
        shutil.rmtree(check_dir, ignore_errors=True)
    print(f"Tests on your project now: {len(result.having('passed'))} passed, "
          f"{len(result.broken)} failing")  # fmt: skip
    return EXIT_OK if result.green else EXIT_NOT_FIXED


def fix_tests(args: argparse.Namespace) -> int:
    project = args.project.resolve()
    if not project.is_dir():
        raise WorkspaceError(f"'{args.project}' is not a folder")
    runs = home().resolve() / "runs"
    if runs.is_relative_to(project):
        raise WorkspaceError("PROOFPATCH_HOME may not be inside the project being repaired")
    sandbox = DockerSandbox(args.image, SandboxLimits(args.test_seconds, args.memory))
    sandbox.check()
    key = read_gemini_key(args.env_file) if args.model.startswith("gemini:") else None
    redactor = Redactor([key] if key else [])

    run_id = f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
    run_dir = runs / run_id
    run_dir.mkdir(parents=True)
    with SessionLog(run_dir / "session.jsonl", redactor, _show_event) as log:
        model = build_model(
            args.model,
            key,
            on_wait=lambda seconds, why: log.write("wait", seconds=seconds, why=why),
        )
        print(f"Run {run_id} with {model.name}. Your files are not changed until you approve.")
        report, patch = run_fix(
            project, model, sandbox, run_dir, log,
            policy=Policy(args.ask, frozenset(args.allow_command)),
            approver=_ask_about_tool,
            options=FixOptions(
                Limits(max_steps=args.max_steps, max_seconds=args.max_minutes * 60)
            ),
            redactor=redactor,
        )  # fmt: skip
    write_report(run_dir, report, patch)

    print("\n" + "\n".join(summary_lines(report)))
    if report.explanation:
        print(f"\nThe model says:\n{visible(report.explanation)}")
    if report.diff:
        _show_diff(report.diff)
    print(f"Report: {run_dir / 'report.html'}")
    if report.status == "nothing_to_fix":
        return EXIT_OK
    if report.status != "fixed":
        print("Your project was not changed.")
        return EXIT_NOT_FIXED
    if not _confirm(f"Apply this fix to {project}?"):
        print(f"Not applied. To apply it later: proofpatch apply {run_id}")
        return EXIT_OK
    return _apply(patch, sandbox)


def apply_command(args: argparse.Namespace) -> int:
    run_id = normalize(args.run_id)
    if "/" in run_id or run_id == ".":
        raise WorkspaceError("that is not a run id")
    path = home() / "runs" / run_id / "patch.json"
    if not path.is_file():
        raise WorkspaceError(f"run '{run_id}' has no fix to apply")
    try:
        patch = Patch.model_validate_json(path.read_bytes())
    except ValidationError as error:
        raise WorkspaceError("the saved patch is damaged") from error
    if patch.status != "fixed":
        raise WorkspaceError("that run did not produce a proven fix")
    project = Path(patch.project)
    # Show what will really be written, not the diff file, which may have been altered.
    preview = home() / "check" / secrets.token_hex(4)
    try:
        snapshot(project, preview)
        _show_diff(make_diff(preview, patch.changes))
    finally:
        shutil.rmtree(preview, ignore_errors=True)
    if not _confirm(f"Apply this fix to {project}?"):
        print("Not applied.")
        return EXIT_NOT_FIXED
    try:
        sandbox = DockerSandbox()
        sandbox.check()
    except SandboxError:
        sandbox = None
        print("Docker is not available, so the tests will not be run again.")
    return _apply(patch, sandbox)


def setup_command(args: argparse.Namespace) -> int:
    print("Building the sandbox image. This downloads Python and pytest once.")
    sandbox = DockerSandbox(args.image)
    sandbox.build_image()
    print(f"Ready: {args.image} on Docker {sandbox.check()}")
    return EXIT_OK


def doctor_command(_: argparse.Namespace) -> int:
    good = True
    try:
        print(f"ok       Docker {DockerSandbox().check()} with the sandbox image")
    except SandboxError as error:
        good = False
        print(f"problem  {error}")
    found = read_gemini_key() is not None
    print("ok       a Gemini key was found" if found else
          "note     no Gemini key was found; needed only for gemini models")  # fmt: skip
    return EXIT_OK if good else EXIT_ERROR


def demo_command(args: argparse.Namespace) -> int:
    if args.folder.exists():
        raise WorkspaceError(f"'{args.folder}' already exists")
    with as_file(files("proofpatch") / "demo_project") as source:
        ignore = shutil.ignore_patterns("__pycache__")
        shutil.copytree(source, args.folder, ignore=ignore)
    print(f"Created {args.folder}. Now run: proofpatch fix-tests {args.folder}")
    return EXIT_OK


COMMANDS = {
    "fix-tests": fix_tests,
    "apply": apply_command,
    "setup": setup_command,
    "doctor": doctor_command,
    "demo": demo_command,
}


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        return COMMANDS[args.command](args)
    except (ConfigError, ModelError, PathError, SandboxError, WorkspaceError) as error:
        print(f"error: {visible(str(error))}", file=sys.stderr)
        return EXIT_ERROR
    except KeyboardInterrupt:
        print("\nStopped. Your project was not changed.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
