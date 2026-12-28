"""Run: uv run --with pytest --with requests --with beautifulsoup4 --with lxml --with pillow pytest tests"""
import json
import sys
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import publish


def put(tmp_path, stem, text="Sadržaj", **kwargs):
    site = tmp_path / "site"
    report = tmp_path / f"{stem}.html"
    report.write_text(f"<html><body><main class=\"wrap\">{text}</main></body></html>", "utf8")
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"last_report": stem}))
    publish.publish(report, state, site, **kwargs)
    return site


def earlier(site):
    page = BeautifulSoup((site / "index.html").read_text("utf8"), "lxml")
    return [(a["href"], a.get_text(strip=True)) for a in page.select(".earlier a")]


def test_the_first_report_has_no_list_of_earlier_ones(tmp_path):
    site = put(tmp_path, "2026-12-27_2307")
    assert "Sadržaj" in (site / "index.html").read_text("utf8")
    assert earlier(site) == []


def test_the_address_opens_the_newest_and_links_to_the_earlier_ones(tmp_path):
    for day in ("26", "27"):
        put(tmp_path, f"2026-12-{day}_2307", f"Dan {day}")
    site = put(tmp_path, "2026-12-28_2307", "Dan 28")
    assert "Dan 28" in (site / "index.html").read_text("utf8")
    assert earlier(site) == [("2026-12-27_2307.html", "27.12.2026. 23:07"), ("2026-12-26_2307.html", "26.12.2026. 23:07")]
    assert json.loads((site / "state.json").read_text()) == {"last_report": "2026-12-28_2307"}


def test_only_the_last_30_are_kept(tmp_path):
    for day in range(1, 32):
        site = put(tmp_path, f"2026-12-{day:02}_2307")
    kept = sorted(p.name for p in site.glob("2*.html"))
    assert len(kept) == 30 and kept[0] == "2026-12-02_2307.html"
    assert len(earlier(site)) == 29


def test_the_same_report_twice_is_listed_once(tmp_path):
    put(tmp_path, "2026-12-27_2307")
    put(tmp_path, "2026-12-28_2307")
    assert len(earlier(put(tmp_path, "2026-12-28_2307"))) == 1


def test_a_page_with_a_claude_token_is_refused(tmp_path):
    with pytest.raises(ValueError, match="token"):
        put(tmp_path, "2026-12-28_2307", "sk-ant-oat01-abc")
    assert not (tmp_path / "site").exists()
