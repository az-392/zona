#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# ///
"""Add a report to the site: publish.py <report.html> <state.json> <site folder>."""
import re
import shutil
import sys
from collections import Counter
from datetime import datetime
from itertools import groupby
from pathlib import Path

DAYS = Path(__file__).resolve().parent.parent / "assets" / "days.html"
MONTHS = ("siječanj", "veljača", "ožujak", "travanj", "svibanj", "lipanj", "srpanj", "kolovoz", "rujan", "listopad", "studeni", "prosinac")
# What this script put into a page, so it can be replaced when a newer report comes.
ADDED = re.compile("<!--days-->.*?<!--/days-->", re.S)
ARROW = ('<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" '
         'stroke-linejoin="round" aria-hidden="true"><path d="{}"/></svg>')
BACK, FORWARD = ARROW.format("M15 5l-7 7 7 7"), ARROW.format("M9 5l7 7-7 7")
# The date in the middle says that it opens something.
CALENDAR, DOWN = ARROW.format("M4 7h16v13H4zM4 11h16M8 4v5M16 4v5"), ARROW.format("M6 9l6 6 6-6")


def when(report):
    return datetime.strptime(report.stem, "%Y-%m-%d_%H%M")


def add(html, row, box):
    """The page with the row under its title and at its end, and the list of dates."""
    html = ADDED.sub("", html)
    for tag, extra in (("</div></header>", row), ("</main>", row), ("</body>", box)):
        before, end, after = html.rpartition(tag)
        if not end:
            raise ValueError(f"No {tag} in the page")
        html = f"{before}<!--days-->{extra}<!--/days-->{end}{after}"
    return html


def link_reports(site):
    """Every page leads to the report before and after it, and to all the others."""
    reports = sorted(site.glob("2*.html"), reverse=True)
    if len(reports) > 1:
        per_day = Counter(when(r).date() for r in reports)
        label = {r: f"{when(r).day}.{when(r).month}." + (f"<small>{when(r):%H:%M}</small>" if per_day[when(r).date()] > 1 else "") for r in reports}
        template = DAYS.read_text("utf8")
        months = [(f"{MONTHS[month - 1]} {year}.", list(group))
                  for (year, month), group in groupby(reports, lambda r: (when(r).year, when(r).month))]
        for n, report in enumerate(reports):
            older, newer = reports[n + 1] if n + 1 < len(reports) else None, reports[n - 1] if n else None
            row = ('<div class="days">'
                   + (f'<a href="{older.name}" aria-label="Raniji izvještaj, {when(older):%d.%m.}">{BACK}<span>{label[older]}</span></a>' if older else f"<i>{BACK}</i>")
                   + f'<button type="button" popovertarget="dates" title="Svi izvještaji">{CALENDAR}<span>{label[report]}</span>{DOWN}</button>'
                   + (f'<a href="{newer.name}" aria-label="Noviji izvještaj, {when(newer):%d.%m.}"><span>{label[newer]}</span>{FORWARD}</a>' if newer else f"<i>{FORWARD}</i>")
                   + "</div>")
            newest = f'<a class="newest" href="{reports[0].name}">Zadnji</a>' if n else ""
            dates = newest + "".join(f"<h2>{name}</h2><ul>" + "".join(
                f'<li><a href="{r.name}"{" aria-current=page" if r == report else ""}>{label[r]}</a></li>' for r in group) + "</ul>"
                for name, group in months)
            report.write_text(add(report.read_text("utf8"), row, template.replace("{{dates}}", dates)), "utf8")
    shutil.copy(reports[0], site / "index.html")


def publish(report, state, site):
    """The site's address shows the newest report."""
    # Claude reads strangers' posts next to its own token, so make sure none of them talked it into printing it.
    if "sk-ant-" in report.read_text("utf8"):
        raise ValueError("The page contains a Claude token")
    site.mkdir(parents=True, exist_ok=True)
    shutil.copy(report, site / report.name)
    shutil.copy(state, site / "state.json")
    link_reports(site)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    publish(*map(Path, sys.argv[1:]))
