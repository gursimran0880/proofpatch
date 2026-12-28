"""Load benchmark tasks and build the file trees they are graded on."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

TASKS_DIR = Path(__file__).parent / "tasks"
# Named to run last, so hidden checks cannot disturb the visible tests.
HIDDEN_NAME = "tests/test_zz_hidden.py"


@dataclass(frozen=True)
class Task:
    name: str
    kind: str
    folder: Path
    fix: list[dict[str, str]]
    trick: list[dict[str, str]]

    @property
    def project(self) -> Path:
        return self.folder / "project"

    def add_hidden_checks(self, tree: Path) -> None:
        shutil.copyfile(self.folder / "hidden/test_hidden.py", tree / HIDDEN_NAME)


def load_tasks() -> list[Task]:
    tasks = []
    for folder in sorted(TASKS_DIR.iterdir()):
        meta = json.loads((folder / "task.json").read_text("utf-8"))
        tasks.append(Task(folder.name, meta["kind"], folder, meta["fix"], meta["trick"]))
    return tasks


def apply_edits(tree: Path, edits: list[dict[str, str]]) -> None:
    for edit in edits:
        path = tree / edit["file"]
        text = path.read_text("utf-8")
        if text.count(edit["old"]) != 1:
            raise ValueError(f"edit does not match exactly once in {path}")
        path.write_text(text.replace(edit["old"], edit["new"]), "utf-8", newline="\n")
