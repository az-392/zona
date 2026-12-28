#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# ///
"""Add a report to the site: publish.py <report.html> <state.json> <site folder>."""
import shutil
import sys
from datetime import datetime
from pathlib import Path

KEEP = 30


def earlier_html(reports):
    if not reports:
        return ""
    links = "".join(f'<li><a href="{p.name}">{datetime.strptime(p.stem, "%Y-%m-%d_%H%M"):%d.%m.%Y. %H:%M}</a></li>' for p in reports)
    return f'<section class="earlier"><h2>Raniji izvještaji</h2><ul style="list-style:none;line-height:2.5">{links}</ul></section>'


def publish(report, state, site, keep=KEEP):
    """The site's address shows the newest report, with links to the earlier ones under it."""
    html = report.read_text("utf8")
    # Claude reads strangers' posts next to its own token, so make sure none of them talked it into printing it.
    if "sk-ant-" in html:
        raise ValueError("The page contains a Claude token")
    site.mkdir(parents=True, exist_ok=True)
    shutil.copy(report, site / report.name)
    shutil.copy(state, site / "state.json")
    reports = sorted(site.glob("2*.html"), reverse=True)
    for old in reports[keep:]:
        old.unlink()
    before, end, after = reports[0].read_text("utf8").rpartition("</main>")
    (site / "index.html").write_text(before + earlier_html(reports[1:keep]) + end + after, "utf8")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    publish(*map(Path, sys.argv[1:]))
