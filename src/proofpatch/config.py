"""Where ProofPatch keeps its files and finds the user's key."""

from __future__ import annotations

import os
from pathlib import Path


class ConfigError(Exception):
    pass


def home() -> Path:
    return Path(os.environ.get("PROOFPATCH_HOME") or Path.home() / ".proofpatch")


def read_gemini_key(env_file: Path | None = None) -> str | None:
    """Look in the environment, then in a key file the user chose.

    A `.env` in the project being repaired is never read: that project is untrusted.
    """
    if key := os.environ.get("GEMINI_API_KEY", "").strip():
        return key
    path = env_file or home() / ".env"
    if not path.is_file():
        if env_file:
            raise ConfigError(f"key file '{env_file}' does not exist")
        return None
    for line in path.read_text("utf-8-sig").splitlines():
        name, separator, value = line.strip().partition("=")
        if separator and name.strip() == "GEMINI_API_KEY":
            return value.strip().strip("\"'") or None
    return None
