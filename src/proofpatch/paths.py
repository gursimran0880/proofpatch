"""Path safety. Every file the agent names goes through `resolve_inside`."""

from __future__ import annotations

import fnmatch
import os
import re
import stat
from pathlib import Path, PurePosixPath


class PathError(ValueError):
    """The path is not one the agent may use."""


_WINDOWS_RESERVED = re.compile(r"^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?$", re.IGNORECASE)

SKIPPED_DIRS = frozenset(
    {
        ".git", ".hg", ".svn", ".venv", "venv", "node_modules", "__pycache__",
        ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".nox", ".idea", ".vscode",
        ".ssh", ".aws", ".gnupg", ".docker", ".kube",
    }
)  # fmt: skip

SECRET_PATTERNS = (
    ".env", ".env.*", "*.env", "*.pem", "*.key", "*.p12", "*.pfx", "*.keystore", "*.kdbx",
    "id_rsa*", "id_dsa*", "id_ecdsa*", "id_ed25519*", ".netrc", "_netrc", ".pypirc", ".npmrc",
    ".git-credentials", "credentials", "credentials.json", "service-account*.json",
    "secrets.json", "secrets.yaml", "secrets.yml", "secrets.toml",
)  # fmt: skip


def is_link(path: Path) -> bool:
    """True for symlinks and for Windows junctions and other reparse points."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(info.st_mode):
        return True
    attributes = getattr(info, "st_file_attributes", 0)
    return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def is_secret(relative: str) -> bool:
    name = PurePosixPath(relative).name.lower()
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in SECRET_PATTERNS)


def is_skipped(relative: str) -> bool:
    return any(part.lower() in SKIPPED_DIRS for part in PurePosixPath(relative).parts)


def normalize(raw: str) -> str:
    """Turn a model-supplied path into a clean project-relative POSIX path, or raise."""
    if not isinstance(raw, str) or not raw.strip():
        raise PathError("path is empty")
    if any(ord(char) < 32 for char in raw):
        raise PathError("path contains control characters")
    text = raw.strip().replace("\\", "/")
    if text.startswith("/") or text.startswith("~"):
        raise PathError("use a path relative to the project root")
    # A colon covers drive letters (C:x) and NTFS alternate data streams (a.py:hidden).
    if ":" in text:
        raise PathError("path may not contain ':'")
    parts = [part for part in text.split("/") if part not in ("", ".")]
    for part in parts:
        if part == "..":
            raise PathError("path may not contain '..'")
        # Windows ignores trailing dots and spaces, so "tests./x" would mean "tests/x".
        if part != part.rstrip(". "):
            raise PathError("path parts may not end with a dot or a space")
        if _WINDOWS_RESERVED.match(part):
            raise PathError("path uses a reserved device name")
        # 8.3 short names (TESTS~1) can alias a protected name.
        if re.search(r"~\d", part):
            raise PathError("path may not use short-name aliases")
    return "/".join(parts) or "."


def resolve_inside(root: Path, raw: str) -> Path:
    """Resolve `raw` under `root`, refusing any link on the way, even one pointing inside."""
    relative = normalize(raw)
    real_root = root.resolve(strict=True)
    current = real_root
    for part in PurePosixPath(relative).parts:
        current = current / part
        if is_link(current):
            raise PathError(f"'{relative}' goes through a link, which is not allowed")
    # Second, independent check on the final location.
    if not current.resolve().is_relative_to(real_root):
        raise PathError("path is outside the project")
    return current
