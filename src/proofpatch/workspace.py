"""Copy a project, compare copies, and write approved changes back."""

from __future__ import annotations

import base64
import binascii
import contextlib
import difflib
import hashlib
import os
import shutil
import uuid
from pathlib import Path

from pydantic import BaseModel

from proofpatch.guard import protection_reason
from proofpatch.paths import PathError, is_link, is_secret, is_skipped, resolve_inside
from proofpatch.tools import iter_files

MAX_FILES = 5_000
MAX_TOTAL_BYTES = 50_000_000


class WorkspaceError(Exception):
    pass


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Change(BaseModel):
    """One changed file. Bytes are base64 so nothing is lost in JSON."""

    path: str
    before_sha: str | None  # None means the file is new.
    after_b64: str

    @property
    def after(self) -> bytes:
        return base64.b64decode(self.after_b64, validate=True)


def left_out(project: Path) -> list[str]:
    """Links and secret files that are not copied. Reported so nobody is surprised."""
    root = project.resolve(strict=True)
    found: list[str] = []
    for folder, dirs, files in os.walk(root, followlinks=False):
        here = Path(folder)
        for name in list(dirs):
            relative = (here / name).relative_to(root).as_posix()
            if is_link(here / name):
                found.append(f"{relative} (link)")
                dirs.remove(name)
            elif is_skipped(relative):
                dirs.remove(name)
        for name in files:
            relative = (here / name).relative_to(root).as_posix()
            if is_link(here / name):
                found.append(f"{relative} (link)")
            elif is_secret(relative):
                found.append(f"{relative} (may hold secrets)")
    return sorted(found)


def snapshot(project: Path, destination: Path) -> dict[str, str]:
    """Copy regular, non-secret files. Returns path -> SHA-256."""
    if not project.is_dir():
        raise WorkspaceError(f"'{project}' is not a folder")
    destination.mkdir(parents=True)
    manifest: dict[str, str] = {}
    total = 0
    for relative, source in iter_files(project):
        total += source.stat().st_size
        if len(manifest) >= MAX_FILES or total > MAX_TOTAL_BYTES:
            raise WorkspaceError(
                f"the project is too large (limit: {MAX_FILES} files, "
                f"{MAX_TOTAL_BYTES // 1_000_000} MB). Point to a smaller folder"
            )
        data = source.read_bytes()
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        manifest[relative] = digest(data)
    return manifest


def find_changes(base: Path, work: Path) -> list[Change]:
    before = {relative: path.read_bytes() for relative, path in iter_files(base)}
    after = {relative: path.read_bytes() for relative, path in iter_files(work)}
    missing = sorted(before.keys() - after.keys())
    if missing:  # No tool can delete, so this means something is badly wrong.
        raise WorkspaceError(f"files disappeared from the sandbox copy: {', '.join(missing[:5])}")
    return [
        Change(
            path=relative,
            before_sha=digest(before[relative]) if relative in before else None,
            after_b64=base64.b64encode(data).decode("ascii"),
        )
        for relative, data in sorted(after.items())
        if before.get(relative) != data
    ]


def protected_changes(changes: list[Change]) -> list[str]:
    return [c.path for c in changes if protection_reason(c.path) or is_secret(c.path)]


def make_diff(base: Path, changes: list[Change]) -> str:
    chunks: list[str] = []
    for change in changes:
        old = ""
        if change.before_sha is not None:
            old = (base / change.path).read_bytes().decode("utf-8", "replace")
        new = change.after.decode("utf-8", "replace")
        lines = difflib.unified_diff(
            old.replace("\r\n", "\n").splitlines(),
            new.replace("\r\n", "\n").splitlines(),
            fromfile=f"a/{change.path}" if change.before_sha else "/dev/null",
            tofile=f"b/{change.path}",
            lineterm="",
        )
        chunks.append("\n".join(lines))
    return "\n".join(chunks)


def overlay(base: Path, changes: list[Change], destination: Path) -> None:
    """Build a clean tree: the original files plus the source changes, and nothing else."""
    shutil.copytree(base, destination)
    for change in changes:
        target = resolve_inside(destination, change.path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(change.after)


def apply_changes(project: Path, changes: list[Change]) -> None:
    """Write approved changes to the real project: all of them, or none.

    Every rule is checked again here. The patch file on disk may have been altered, and the
    project may have changed since the run.
    """
    if not changes:
        raise WorkspaceError("there is nothing to apply")
    ready: list[tuple[Path, bytes, bytes | None]] = []
    for change in changes:
        try:
            target = resolve_inside(project, change.path)
            after = change.after
        except (PathError, binascii.Error) as error:
            raise WorkspaceError(f"unsafe change to '{change.path}': {error}") from error
        reason = protection_reason(change.path)
        if reason or is_secret(change.path) or is_skipped(change.path):
            raise WorkspaceError(f"refusing to change '{change.path}': {reason or 'secret file'}")
        before = target.read_bytes() if target.is_file() else None
        if (digest(before) if before is not None else None) != change.before_sha:
            raise WorkspaceError(f"'{change.path}' changed since the run. Run fix-tests again")
        ready.append((target, after, before))

    done: list[tuple[Path, bytes | None]] = []
    try:
        for target, after, before in ready:
            target.parent.mkdir(parents=True, exist_ok=True)
            _replace(target, after)
            done.append((target, before))
    except OSError as error:
        for target, before in reversed(done):
            with contextlib.suppress(OSError):
                if before is None:
                    target.unlink()
                else:
                    _replace(target, before)
        raise WorkspaceError(f"could not write the change, so it was undone: {error}") from error


def _replace(target: Path, data: bytes) -> None:
    """Swap the file in one step. This also breaks a hard link instead of writing through it."""
    temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        temporary.write_bytes(data)
        if target.exists():
            shutil.copymode(target, temporary)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
