import json
import runpy
from pathlib import Path

import pytest

from scripts import export_site, update_results

SUMMARY = {
    "name": "s", "model": "groq:m", "docker": "1", "max_steps": 25, "tasks_total": 2, "tasks_run": 1,
    "solved": 0, "false_fixes": 1, "not_fixed": 0, "solve_rate": 0.0, "median_steps": 3,
    "median_seconds": 9.0, "total_tokens": 1234,
    "tasks": [{"task": "t1", "kind": "k", "outcome": "false_fix", "steps": 3, "seconds": 9.0}],
}  # fmt: skip


@pytest.fixture
def results(tmp_path, monkeypatch):
    (tmp_path / "results/s/t1").mkdir(parents=True)
    (tmp_path / "results/s/summary.json").write_text(json.dumps(SUMMARY))
    monkeypatch.setattr(export_site, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(export_site, "DATA", tmp_path / "data")
    monkeypatch.setattr("sys.argv", ["export_site.py"])

    def log(text):
        (tmp_path / "results/s/t1/session.jsonl").write_text(json.dumps({"output": text}) + "\n")

    return tmp_path, log


def test_export_copies_runs_unchanged(results):
    folder, log = results
    log("1 failed <b>x</b>")
    export_site.main()
    assert json.loads((folder / "data/s--t1.json").read_text()) == [{"output": "1 failed <b>x</b>"}]
    assert json.loads((folder / "data/index.json").read_text())["sets"][0]["false_fixes"] == 1


@pytest.mark.parametrize(
    "text", ["gsk_" + "a" * 40, "C:\\Users\\someone\\x.py", "/home/someone/x.py"]
)
def test_export_stops_at_keys_and_local_paths(results, text):
    folder, log = results
    log(text)
    with pytest.raises(SystemExit, match="stopped"):
        export_site.main()
    assert not (folder / "data/index.json").exists()


def test_readme_section_shows_failures_and_missing_runs():
    text = update_results.section(SUMMARY)
    assert "**0%**" in text
    assert "| t1 | k | **false fix** | 3 | 9s |" in text
    assert "1 of 2 projects" in text and "1 not run yet" in text


def test_page_never_builds_html_from_recorded_text():
    script = Path("site/app.js").read_text("utf-8")
    for risky in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert risky not in script


def test_generated_tasks_match_the_files(tmp_path):
    module = runpy.run_path("bench/make_tasks.py")
    module["main"].__globals__["ROOT"] = tmp_path / "tasks"
    module["main"]()
    made = {
        p.relative_to(tmp_path / "tasks"): p.read_bytes()
        for p in (tmp_path / "tasks").rglob("*")
        if p.is_file()
    }
    real = {
        p.relative_to("bench/tasks"): p.read_bytes()
        for p in Path("bench/tasks").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    assert made == real
