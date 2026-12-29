"""Run: uv run --with pytest --with requests --with beautifulsoup4 --with lxml --with pillow pytest tests"""
import json
import sys
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import publish


def put(tmp_path, stem, text="Sadržaj"):
    site = tmp_path / "site"
    report = tmp_path / f"{stem}.html"
    report.write_text(f'<html><body><header><div class="wrap">Naslov</div></header><main class="wrap">{text}</main></body></html>', "utf8")
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"last_report": stem}))
    publish.publish(report, state, site)
    return site


def put_all(tmp_path, *stems):
    for stem in stems:
        site = put(tmp_path, stem, stem)
    return site


def page(site, name):
    return BeautifulSoup((site / name).read_text("utf8"), "lxml")


def arrows(soup, place="header"):
    """Where the arrows lead, None for one that leads nowhere, and the date between them."""
    back, date, forward = soup.select_one(f"{place} .days").find_all(recursive=False)
    return back.get("href"), date.get_text(" ", strip=True), forward.get("href")


def test_a_single_report_has_nothing_to_change_to(tmp_path):
    site = put(tmp_path, "2026-12-27_2307")
    assert "Sadržaj" in (site / "index.html").read_text("utf8")
    assert not page(site, "index.html").select(".days, #dates")


def test_arrows_lead_one_report_back_and_forward(tmp_path):
    site = put_all(tmp_path, "2026-12-26_2307", "2026-12-27_2307", "2026-12-28_2307")
    middle = page(site, "2026-12-27_2307.html")
    assert arrows(middle) == arrows(middle, "main") == ("2026-12-26_2307.html", "27.12.", "2026-12-28_2307.html")
    assert arrows(page(site, "2026-12-26_2307.html")) == (None, "26.12.", "2026-12-27_2307.html")


def test_the_address_opens_the_newest(tmp_path):
    site = put_all(tmp_path, "2026-12-27_2307", "2026-12-28_2307")
    index = page(site, "index.html")
    assert "2026-12-28_2307" in index.main.text
    assert arrows(index) == ("2026-12-27_2307.html", "28.12.", None)
    assert json.loads((site / "state.json").read_text()) == {"last_report": "2026-12-28_2307"}


def test_every_page_lists_all_reports_by_month_and_marks_its_own(tmp_path):
    days = [f"2026-11-{d:02}_2307" for d in range(1, 31)] + ["2026-12-01_2307", "2027-01-05_2307"]
    site = put_all(tmp_path, *days)
    for name in ("index.html", "2026-11-01_2307.html"):
        dates = page(site, name).select_one("#dates")
        assert [h.text for h in dates.select("h2")] == ["siječanj 2027.", "prosinac 2026.", "studeni 2026."]
        assert [a["href"] for a in dates.select("ul a")] == [f"{d}.html" for d in reversed(days)]
    assert [a["href"] for a in dates.select("[aria-current]")] == ["2026-11-01_2307.html"]


def test_an_older_report_has_a_shortcut_to_the_newest_one(tmp_path):
    site = put_all(tmp_path, "2026-12-26_2307", "2026-12-27_2307", "2026-12-28_2307")
    first = page(site, "2026-12-26_2307.html").select_one("#dates").find()
    assert (first.text, first["href"]) == ("Zadnji", "2026-12-28_2307.html")
    assert "Zadnji" not in page(site, "index.html").select_one("#dates").text


def test_two_reports_on_one_day_show_the_time(tmp_path):
    site = put_all(tmp_path, "2026-12-27_2307", "2026-12-28_0228", "2026-12-28_2307")
    assert [a.get_text(" ", strip=True) for a in page(site, "index.html").select("#dates a")] == ["28.12. 23:07", "28.12. 02:28", "27.12."]
    assert arrows(page(site, "2026-12-28_0228.html"))[1] == "28.12. 02:28"


def test_the_same_report_twice_is_listed_once(tmp_path):
    site = put_all(tmp_path, "2026-12-27_2307", "2026-12-28_2307", "2026-12-28_2307")
    index = page(site, "index.html")
    assert len(index.select("#dates")) == 1 and len(index.select("#dates a")) == 2
    assert len(index.select(".days")) == 2


def test_a_page_with_a_claude_token_is_refused(tmp_path):
    with pytest.raises(ValueError, match="token"):
        put(tmp_path, "2026-12-28_2307", "sk-ant-oat01-abc")
    assert not (tmp_path / "site").exists()
