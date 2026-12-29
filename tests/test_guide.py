"""The PDF guide: charts without overlaps, real numbers, nothing private."""

import json
import re
from pathlib import Path

from scripts import make_guide

ROOT = Path(__file__).parent.parent


def test_charts_have_no_overlaps_and_every_file_exists(monkeypatch):
    monkeypatch.chdir(ROOT)
    make_guide.charts.clear()
    page = make_guide.build()
    assert len(make_guide.charts) >= 14
    assert [problem for chart in make_guide.charts for problem in chart.problems()] == []
    linked = re.findall(rf'{make_guide.REPO}/blob/main/([^"]+)"', page)
    assert linked and all((ROOT / path).exists() for path in linked)


def test_numbers_match_the_recorded_benchmark(monkeypatch):
    monkeypatch.chdir(ROOT)
    summary = json.loads((ROOT / "bench/results/gpt-oss-120b/summary.json").read_text("utf-8"))
    page = make_guide.build()
    assert f"{summary['solved']} of {summary['tasks_run']}" in page
    assert f"{summary['false_fixes']} project" in page
    assert page.count('class="bad"') == summary["false_fixes"] + summary["not_fixed"]


def test_the_guide_holds_nothing_private(monkeypatch):
    monkeypatch.chdir(ROOT)
    page = make_guide.build()
    assert not re.search(r"gsk_|[A-Z]:\\|/Users/|[\w.]+@[\w-]+\.[a-z]{2,}", page)
    assert b"Users" not in (ROOT / "docs/ProofPatch-Guide.pdf").read_bytes()
