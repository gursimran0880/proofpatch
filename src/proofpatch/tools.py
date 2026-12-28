"""The four typed tools. Each validates its arguments with pydantic before doing anything."""

from __future__ import annotations

import os
import shlex
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from proofpatch.guard import protection_reason
from proofpatch.paths import (
    PathError,
    is_link,
    is_secret,
    is_skipped,
    normalize,
    resolve_inside,
)
from proofpatch.textsafe import shorten

MAX_FILE_BYTES = 400_000
MAX_OUTPUT_CHARS = 8_000
SHELL_SYNTAX = frozenset({"|", "||", "&", "&&", ";", ">", ">>", "<", "2>&1", "2>"})


class ToolError(Exception):
    """An expected failure. The text goes back to the model so it can correct itself."""


@dataclass(frozen=True)
class CommandResult:
    exit_code: int
    output: str
    seconds: float
    timed_out: bool = False


class CommandRunner(Protocol):
    def run(self, workspace: Path, argv: list[str]) -> CommandResult: ...


class _Args(BaseModel):
    # strict: a list or number where text belongs is an error, not something to guess at.
    model_config = ConfigDict(extra="forbid", strict=True)


class ReadFileArgs(_Args):
    path: str = Field(description="File path relative to the project root, like 'pkg/mod.py'.")
    start_line: int = Field(default=1, ge=1, description="First line to return, from 1.")
    max_lines: int = Field(default=250, ge=1, le=600, description="How many lines to return.")


class SearchArgs(_Args):
    text: str = Field(min_length=1, max_length=200, description="Exact text to find.")
    path: str = Field(default=".", description="Folder or file to search in.")


class EditFileArgs(_Args):
    path: str = Field(description="File path relative to the project root.")
    old_text: str = Field(
        description="Exact text to replace, with its indentation. It must occur exactly once. "
        "Leave empty only to create a new file."
    )
    new_text: str = Field(description="The text to put in its place.")


class RunCommandArgs(_Args):
    command: str = Field(
        min_length=1,
        max_length=4_000,
        description="One program with its arguments, like 'python -m pytest tests/test_a.py'. "
        "Pipes, redirects and '&&' are not supported.",
    )


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    arguments: type[BaseModel]

    def json_schema(self) -> dict[str, Any]:
        schema = self.arguments.model_json_schema()
        schema.pop("title", None)
        for prop in schema.get("properties", {}).values():
            prop.pop("title", None)
        return schema


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec("read_file", "Read a text file from the project.", ReadFileArgs),
    ToolSpec("search", "Find exact text in the project's files.", SearchArgs),
    ToolSpec(
        "edit_file",
        "Replace one exact piece of text in a source file. Test files cannot be edited.",
        EditFileArgs,
    ),
    ToolSpec(
        "run_command",
        "Run one command in a sandbox with no network. File changes made by a command are "
        "thrown away; use edit_file to change code.",
        RunCommandArgs,
    ),
)
_BY_NAME = {tool.name: tool for tool in TOOLS}


def iter_files(root: Path, start: str = ".") -> Iterator[tuple[str, Path]]:
    """Yield regular project files in a stable order, never following a link."""
    real_root = root.resolve(strict=True)
    base = resolve_inside(real_root, start)
    if base.is_file():
        yield base.relative_to(real_root).as_posix(), base
        return
    for folder, dirs, files in os.walk(base, followlinks=False):
        here = Path(folder)
        dirs[:] = sorted(
            d
            for d in dirs
            if not is_link(here / d)
            and not is_skipped((here / d).relative_to(real_root).as_posix())
        )
        for name in sorted(files):
            path = here / name
            relative = path.relative_to(real_root).as_posix()
            if not is_link(path) and path.is_file() and not is_secret(relative):
                yield relative, path


def _read_text(path: Path, shown: str) -> str:
    if not path.is_file():
        raise ToolError(f"'{shown}' is not a file")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ToolError(f"'{shown}' is larger than {MAX_FILE_BYTES} bytes")
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as error:
        raise ToolError(f"'{shown}' is not UTF-8 text") from error


class Toolbox:
    """Runs tools against one workspace copy. It never sees the user's real project."""

    def __init__(
        self, workspace: Path, runner: CommandRunner, output_chars: int = MAX_OUTPUT_CHARS
    ) -> None:
        self._output_chars = output_chars
        self.workspace = workspace.resolve(strict=True)
        self._runner = runner
        self.last_command: CommandResult | None = None

    @staticmethod
    def parse(name: str, arguments: Any) -> BaseModel:
        spec = _BY_NAME.get(name)
        if spec is None:
            raise ToolError(f"unknown tool '{name}'. Tools: {', '.join(_BY_NAME)}")
        try:
            return spec.arguments.model_validate(arguments)
        except ValidationError as error:
            problems = "; ".join(
                f"{'.'.join(map(str, item['loc'])) or 'arguments'}: {item['msg']}"
                for item in error.errors(include_url=False, include_input=False)
            )
            raise ToolError(f"bad arguments for {name}: {problems}") from error

    def execute(self, arguments: BaseModel) -> str:
        try:
            match arguments:
                case ReadFileArgs():
                    return self._read_file(arguments)
                case SearchArgs():
                    return self._search(arguments)
                case EditFileArgs():
                    return self._edit_file(arguments)
                case RunCommandArgs():
                    return self._run_command(arguments)
        except PathError as error:
            raise ToolError(str(error)) from error
        except OSError as error:
            raise ToolError(f"file error: {error.strerror or type(error).__name__}") from error
        raise ToolError("unknown tool")

    def _read_file(self, args: ReadFileArgs) -> str:
        shown = normalize(args.path)
        path = resolve_inside(self.workspace, args.path)
        if path.is_dir():
            names = [relative for relative, _ in iter_files(self.workspace, args.path)]
            listing = "\n".join(names[:200])
            return f"'{shown}' is a folder. Files in it:\n{listing or '(none)'}"
        lines = _read_text(path, shown).splitlines()
        first = args.start_line - 1
        chosen = lines[first : first + args.max_lines]
        if not chosen:
            return f"{shown} has {len(lines)} lines; nothing at line {args.start_line}"
        size, kept = 0, 0
        for line in chosen:
            size += len(line) + 1
            if size > self._output_chars and kept:
                break
            kept += 1
        text = shorten("\n".join(chosen[:kept]), self._output_chars)
        header = f"{shown}, lines {first + 1}-{first + kept} of {len(lines)}:"
        more = ""
        if first + kept < len(lines):
            more = f"\n[use start_line={first + kept + 1} to read on]"
        return f"{header}\n{text}{more}"

    def _search(self, args: SearchArgs) -> str:
        # Plain text, not a regular expression: a hostile pattern could hang the harness.
        hits: list[str] = []
        for relative, path in iter_files(self.workspace, args.path):
            try:
                text = _read_text(path, relative)
            except ToolError:
                continue
            for number, line in enumerate(text.splitlines(), start=1):
                if args.text in line:
                    hits.append(f"{relative}:{number}: {line.strip()[:200]}")
                    if len(hits) == 60:
                        return "\n".join(hits) + "\n[more matches not shown]"
        return shorten("\n".join(hits), self._output_chars) or f"no match for {args.text!r}"

    def _edit_file(self, args: EditFileArgs) -> str:
        shown = normalize(args.path)
        # The permission check already refused these. This repeats it at the point of writing.
        reason = protection_reason(shown)
        if reason or is_secret(shown) or is_skipped(shown):
            raise ToolError(f"'{shown}' is protected: {reason or 'it may hold secrets'}")
        path = resolve_inside(self.workspace, args.path)
        if not args.old_text:
            if path.exists():
                raise ToolError(f"'{shown}' exists. Give old_text to change part of it")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(args.new_text.encode("utf-8"))
            return f"created {shown}"
        text = _read_text(path, shown)
        old, new = args.old_text, args.new_text
        if "\r\n" in text:  # Keep the file's own line endings.
            old = old.replace("\r\n", "\n").replace("\n", "\r\n")
            new = new.replace("\r\n", "\n").replace("\n", "\r\n")
        count = text.count(old)
        if count == 0:
            raise ToolError(
                f"old_text was not found in '{shown}'. Read the file and copy it exactly"
            )
        if count > 1:
            raise ToolError(f"old_text occurs {count} times in '{shown}'. Include more lines")
        if old == new:
            raise ToolError("old_text and new_text are the same")
        updated = text.replace(old, new)
        if len(updated.encode("utf-8")) > MAX_FILE_BYTES:
            raise ToolError("the edited file would be too large")
        path.write_bytes(updated.encode("utf-8"))
        return f"edited {shown}"

    def _run_command(self, args: RunCommandArgs) -> str:
        argv = shlex.split(args.command)
        if any(part in SHELL_SYNTAX for part in argv):
            raise ToolError("there is no shell: run one program without pipes, redirects or &&")
        result = self._runner.run(self.workspace, argv)
        self.last_command = result
        status = "timed out" if result.timed_out else f"exit code {result.exit_code}"
        return f"{status} after {result.seconds:.1f}s\n{shorten(result.output, self._output_chars)}"
