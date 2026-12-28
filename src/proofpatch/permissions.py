"""The permission check: every tool call gets allow, ask or deny before it runs.

A `Policy` is frozen and is built from the user's own command line. It looks only at the
tool name and its validated arguments. File contents, test output and the model's prose are
never inputs, so no text in them can change a decision.
"""

from __future__ import annotations

import shlex
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath

from proofpatch.guard import protection_reason
from proofpatch.paths import PathError, is_secret, is_skipped, normalize


class Decision(StrEnum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


@dataclass(frozen=True)
class Verdict:
    decision: Decision
    reason: str


# Useful for diagnosis, and harmless inside a container with no network and a throwaway disk.
SAFE_COMMANDS = frozenset(
    {"python", "python3", "pytest", "ls", "cat", "head", "tail", "grep", "find", "wc", "diff"}
)

DENIED_COMMANDS = frozenset(
    {"docker", "podman", "nsenter", "mount", "umount", "sudo", "su", "chroot", "curl", "wget",
     "ssh", "scp", "nc", "git", "pip", "pip3"}
)  # fmt: skip


@dataclass(frozen=True)
class Policy:
    ask_every_change: bool = False
    extra_allowed_commands: frozenset[str] = frozenset()

    def check(self, tool: str, arguments: dict) -> Verdict:
        if tool in {"read_file", "search"}:
            return self._check_read(str(arguments.get("path") or "."))
        if tool == "edit_file":
            return self._check_edit(str(arguments.get("path", "")))
        if tool == "run_command":
            return self._check_command(str(arguments.get("command", "")))
        return Verdict(Decision.DENY, f"unknown tool '{tool}'")

    def _check_read(self, raw: str) -> Verdict:
        try:
            path = normalize(raw)
        except PathError as error:
            return Verdict(Decision.DENY, str(error))
        if is_secret(path) or is_skipped(path):
            return Verdict(Decision.DENY, "this path may hold secrets or tool data")
        return Verdict(Decision.ALLOW, "reading project files is allowed")

    def _check_edit(self, raw: str) -> Verdict:
        read = self._check_read(raw)
        if read.decision is Decision.DENY:
            return read
        reason = protection_reason(normalize(raw))
        if reason:
            return Verdict(Decision.DENY, f"protected file: {reason}. Fix the source code instead")
        if self.ask_every_change:
            return Verdict(Decision.ASK, "you chose to confirm every edit")
        return Verdict(Decision.ALLOW, "edits go to the sandbox copy; you approve the final diff")

    def _check_command(self, command: str) -> Verdict:
        try:
            argv = shlex.split(command)
        except ValueError as error:
            return Verdict(Decision.DENY, f"cannot parse command: {error}")
        if not argv:
            return Verdict(Decision.DENY, "command is empty")
        program = PurePosixPath(argv[0]).name.lower()
        if program in DENIED_COMMANDS:
            return Verdict(Decision.DENY, f"'{program}' is never allowed")
        if self.ask_every_change:
            return Verdict(Decision.ASK, "you chose to confirm every command")
        # Exact match on argv[0], so ./python inside the project does not count as python.
        if argv[0] in SAFE_COMMANDS or argv[0] in self.extra_allowed_commands:
            return Verdict(Decision.ALLOW, "known command, run in the sandbox")
        return Verdict(Decision.ASK, f"'{program}' is not on the allowed list")


Approver = Callable[[str, dict, Verdict], bool]


def deny_when_unattended(tool: str, arguments: dict, verdict: Verdict) -> bool:
    """Default approver: with nobody to ask, the answer is no."""
    return False
