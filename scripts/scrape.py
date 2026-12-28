#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["requests", "beautifulsoup4", "lxml"]
# ///
"""Scrape new posts from the Zona Dinamo forum."""
import argparse
import json
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

SITE = "https://www.zonadinamo.com"
ZAGREB = ZoneInfo("Europe/Zagreb")
DATA_ROOT = Path(__file__).resolve().parent.parent / "data"
USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")
MAX_POSTS = 1500
RETRIES = 3


class UserError(Exception):
    """A problem the user can act on; shown without a traceback."""


class NothingNew(UserError):
    """A quiet day. It has its own exit code, so a scheduled run can tell it from a failure."""


# --- Parsing ---

def local(utc_iso):
    """The forum's UTC time as Zagreb time without a zone."""
    moment = datetime.fromisoformat(utc_iso).astimezone(ZAGREB)
    return moment.replace(tzinfo=None).isoformat(timespec="seconds")


def parse_list(html):
    return [{"id": int(row["id"].removeprefix("i_")),
             "title": row.select_one("a.Title").get_text(strip=True),
             "path": row.select_one("a.Title")["href"],
             "latest": local(row.select_one(".LastCommentDate time")["datetime"]),
             "pinned": "Announcement" in row["class"]}
            for row in BeautifulSoup(html, "lxml").select("li.Item[id^=i_]")]


def parse_post(item):
    first = "FirstComment" in item["class"]
    number = int(item["id"].rsplit("_", 1)[1])
    body = item.select_one(".Message")
    # A quote names its author above the block or inside it, so read the names before cutting.
    quoted = [a.get_text(strip=True).lstrip("↪").strip() for a in body.select('a[title="View original comment"]')]
    quoted_text = dict.fromkeys(" ".join(q.get_text(" ").split()) for q in body.select("blockquote.Quote"))
    for foreign in body.select("blockquote.Quote, div.QuoteText"):
        foreign.extract()
    images = body.select("img")
    for image in images:
        image.replace_with("[slika]")
    avatar = item.select_one(".PhotoWrap img, img.ProfilePhoto, .Author img")
    for el in body.select("br, p"):
        el.append("\n") if el.name == "p" else el.replace_with("\n")
    lines = (re.sub(r"\s+", " ", line).strip() for line in body.get_text().split("\n"))
    link = item.select_one(".Meta a.Permalink")
    likes = item.select_one(".Like .likes")
    return {
        # The opening post is numbered like its theme, so negate it to keep it apart from comments.
        "id": -number if first else number,
        "author": item.select_one(".Meta .Author a").get_text(strip=True),
        "date": local(link.select_one("time")["datetime"]),
        "likes": int(likes.get_text(strip=True)) if likes else 0,
        "own_text": "\n".join(line for line in lines if line),
        "quoted": list(dict.fromkeys(quoted)),
        "quoted_text": "\n".join(quoted_text),
        "avatar": urljoin(SITE, avatar["src"]) if avatar else None,
        "images": [urljoin(SITE, image.get("src", "")) for image in images],  # One for each [slika], in the same order.
        "link": SITE + link["href"],
        "first": first,
    }


def parse_theme(html):
    soup = BeautifulSoup(html, "lxml")
    pages = [int(found[1]) for a in soup.select(".Pager a[href]") if (found := re.search(r"/p(\d+)$", a["href"]))]
    return {"last_page": max(pages, default=1), "posts": [parse_post(item) for item in soup.select("li.Item.Comment")]}


# --- Run ---

def iso(moment):
    return moment.isoformat(timespec="seconds")


def short(text):
    return f"{datetime.fromisoformat(text):%d.%m. %H:%M}"


def fetch(url):
    for attempt in range(RETRIES + 1):
        time.sleep(1)
        try:
            response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=60)
            if response.status_code < 500 or attempt == RETRIES:
                response.raise_for_status()
                return response.text
        except (requests.ConnectionError, requests.Timeout):
            if attempt == RETRIES:
                raise
        time.sleep(2 ** (attempt + 1))


def markup_error(what):
    return UserError(f"No {what} found. The site's markup may have changed.")


def list_themes(fetch, since):
    """Themes with a reply since `since`. The list is ordered by latest reply, pinned rows first."""
    themes, page = {}, 1
    while True:
        rows = parse_list(fetch(f"{SITE}/discussions" + (f"/p{page}" if page > 1 else "")))
        if page == 1 and not rows:
            raise markup_error("themes")
        themes.update((row["id"], row) for row in rows)
        if not rows or any(row["latest"] < since and not row["pinned"] for row in rows):
            break
        page += 1
    # A reply during the walk moves its theme to the top, past the pages already read.
    for row in parse_list(fetch(f"{SITE}/discussions")):
        themes.setdefault(row["id"], row)
    return [row for row in themes.values() if row["latest"] >= since]


def theme_posts(fetch, url, since):
    """Posts from the theme's last page back to the first one that reaches before `since`."""
    first = parse_theme(fetch(url))
    for number in range(first["last_page"], 0, -1):
        posts = (first if number == 1 else parse_theme(fetch(f"{url}/p{number}")))["posts"]
        if not posts:
            raise markup_error(f"posts on {url}")
        yield posts
        if min(post["date"] for post in posts) < since:
            return


def run(args, fetch, now, data_root):
    """Do one Run and return the path of its JSON output."""
    started = now()
    state = data_root / "state.json"
    last_report = json.loads(state.read_text())["last_report"] if state.exists() else None
    since = args.since or last_report or iso(started - timedelta(hours=24))
    until = iso(started)
    themes, failed, total = [], [], 0
    for row in list_themes(fetch, since):
        url = SITE + row["path"]
        found = {}
        try:
            for posts in theme_posts(fetch, url, since):
                found.update((p["id"], p) for p in posts if since <= p["date"] < until)
                if total + len(found) > MAX_POSTS and not args.force:
                    raise UserError(f"More than {MAX_POSTS} posts since {short(since)}. "
                                    "Use a later --since or add --force.")
        except requests.RequestException:
            failed.append(row["title"])
            continue
        if found:
            total += len(found)
            themes.append({"id": row["id"], "title": row["title"], "url": url, "count": len(found),
                           "posts": sorted(found.values(), key=lambda p: p["date"])})
    if not themes:
        if failed:
            raise UserError(f"Could not read: {', '.join(failed)}. Try again.")
        raise NothingNew(f"Nothing new since {short(since)}.")
    themes.sort(key=lambda t: t["count"], reverse=True)
    stem = f"{started:%Y-%m-%d_%H%M}"
    for name in ("runs", "reports"):
        (data_root / name).mkdir(parents=True, exist_ok=True)
    path = data_root / "runs" / f"{stem}.json"
    path.write_text(dump({"since": since, "until": until, "post_count": total, "failed": failed,
                          "last_report": last_report,
                          "report_path": str(data_root / "reports" / f"{stem}.html")}, themes), "utf8")
    return path


def dump(summary, themes):
    """JSON with one post per line, so long Runs can be read in chunks."""
    def line(value):
        return json.dumps(value, ensure_ascii=False)

    blocks = []
    for theme in themes:
        head = line({key: value for key, value in theme.items() if key != "posts"}).removesuffix("}")
        blocks.append(head + ', "posts": [\n' + ",\n".join(map(line, theme["posts"])) + "\n]}")
    return line(summary).removesuffix("}") + ',\n "themes": [\n' + ",\n".join(blocks) + "\n]}\n"


def zagreb_datetime(text):
    moment = datetime.fromisoformat(text)
    return iso(moment.astimezone(ZAGREB).replace(tzinfo=None) if moment.tzinfo else moment)


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since", type=zagreb_datetime, metavar="DATETIME",
                        help="ISO datetime, Europe/Zagreb; default is the last report, or 24 h ago")
    parser.add_argument("--force", action="store_true", help=f"allow more than {MAX_POSTS} posts")
    return parser.parse_args(argv)


def main():
    args = parse_args(sys.argv[1:])
    try:
        path = run(args, fetch, lambda: datetime.now(ZAGREB).replace(tzinfo=None), DATA_ROOT)
    except NothingNew as quiet:
        print(quiet, file=sys.stderr)
        sys.exit(3)
    except (UserError, requests.RequestException) as error:
        sys.exit(f"Error: {error}")
    out = json.loads(path.read_text("utf8"))
    print(path)
    print(f"{out['post_count']} posts in {len(out['themes'])} themes, {short(out['since'])} to {short(out['until'])}")
    if out["failed"]:
        print("Not read: " + ", ".join(out["failed"]))


if __name__ == "__main__":
    main()
