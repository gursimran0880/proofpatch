import json
import re
import runpy
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts import export_site, make_brand, update_results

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
    script = "".join(p.read_text("utf-8") for p in Path("site").glob("*.js"))
    for risky in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert risky not in script


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
def test_replay_types_exactly_what_was_recorded():
    done = subprocess.run(["node", "tests/replay_check.js"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "18 runs"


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


def test_every_icon_on_the_website_exists():
    icons = set(make_brand.ICONS)
    pages = "".join(Path("site", name).read_text("utf-8") for name in ("index.html", "design.html"))
    script = Path("site/app.js").read_text("utf-8")
    used = set(re.findall(r"icons\.svg#([a-z-]+)", pages))
    used |= set(re.findall(r'(?:icon\(|pill\()"([a-z-]+)"', script))
    assert used and used <= icons


def test_logo_and_icon_files_match_the_script():
    for name, text in make_brand.files().items():
        assert Path("site", name).read_text("utf-8") == text, name


def contrast(back, text):
    tokens = dict(re.findall(r"--([a-z-]+): (#[0-9a-f]{6});", Path("site/tokens.css").read_text()))

    def light(name):
        parts = [int(tokens[name][i : i + 2], 16) / 255 for i in (1, 3, 5)]
        parts = [p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]

    low, high = sorted((light(back), light(text)))
    return (high + 0.05) / (low + 0.05)


def test_text_colors_are_easy_to_read():
    page = Path("site/design.html").read_text("utf-8")
    pairs = re.findall(
        r"background:var\(--([a-z-]+)\);color:var\(--([a-z-]+)\)\"><b>.*?<span>([\d.]+) to 1", page
    )
    assert len(pairs) == 12
    for back, text, shown in pairs:
        ratio = contrast(back, text)
        assert ratio >= 4.5 and f"{ratio:.1f}" == shown, (text, back)


@pytest.mark.parametrize(
    ("back", "texts"),
    [
        ("mist", "ink slate pine olive"), ("leaf", "ink slate pine olive"),
        ("clay", "ink slate pine olive"), ("night", "fog haze fern ember"), ("moss", "fog haze"),
    ],
)  # fmt: skip
def test_replay_text_is_easy_to_read(back, texts):
    for text in texts.split():
        assert contrast(back, text) >= 4.5, (text, back)
