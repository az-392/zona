#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["requests", "pillow"]
# ///
"""Build the catch-up page from a Run's JSON and the analysis next to it."""
import base64
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

import media

ASSETS = Path(__file__).resolve().parent.parent / "assets"
TEMPLATE = ASSETS / "report.html"
DIRECTIONS = ("dolazi", "odlazi", "ostaje", "spominje se", "postotak")
MAX_MUST_KNOW = 5
TRACKING = re.compile("utm_|fbclid|index_ref")
PICTURE = "[slika]"  # what the scraper leaves in place of an image


def data_uri(path, mime):
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def plural(count, one, few, many):
    if count % 10 == 1 and count % 100 != 11:
        return f"{count} {one}"
    if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        return f"{count} {few}"
    return f"{count} {many}"


def short(moment):
    return f"{datetime.fromisoformat(moment):%d.%m. %H:%M}"


def sourced(analysis):
    """Everything that has to name its posts."""
    for section in ("match", "must_know", "transfers", "themes", "brief"):
        yield from analysis.get(section, [])


def shown(analysis):
    """The posts that are shown themselves: in the stories, the best ones and the featured one."""
    stories = [post for item in sourced(analysis) for post in item.get("posts", []) + item.get("more", [])]
    return stories + analysis.get("best", []) + ([analysis["featured"]] if "featured" in analysis else [])


def answered(analysis):
    return [item["to"] for item in shown(analysis) if "to" in item]


def article_url(post):
    """The first link in a post, without what only tracks the reader."""
    found = re.search(r"https?://\S+", post["own_text"])
    if not found:
        return None
    url = urlsplit(found[0])
    query = urlencode([(k, v) for k, v in parse_qsl(url.query) if not TRACKING.match(k)])
    return url._replace(query=query).geturl()


def check(analysis, posts, theme_ids):
    """Refuse anything that the Run can't back up."""
    if len(analysis.get("must_know", [])) > MAX_MUST_KNOW:
        raise ValueError(f"must_know has more than {MAX_MUST_KNOW} items")
    for item in sourced(analysis):
        if not item["ids"]:
            raise ValueError(f"No post ids for {item.get('title') or item.get('name') or item.get('theme') or item['text']}")
        for post_id in item["ids"]:
            if post_id not in posts:
                raise ValueError(f"Post {post_id} is not in the run")
        for article in item.get("articles", []):
            if article["id"] not in item["ids"]:
                raise ValueError(f"Article in post {article['id']}, which is not a source")
            if not article_url(posts[article["id"]]):
                raise ValueError(f"Post {article['id']} has no article")
            if not re.search(rf"(?<!\w){re.escape(article['text'])}(?!\w)", item["text"]):
                raise ValueError(f"No word for the article: {article['text']}")
    if "featured" in analysis and not analysis.get("must_know"):
        raise ValueError("featured needs a must_know to stand beside")
    for item in analysis.get("transfers", []):
        if item["direction"] not in DIRECTIONS:
            raise ValueError(f"Unknown direction: {item['direction']}")
    for item in analysis.get("themes", []) + analysis.get("brief", []):
        if item["theme"] not in theme_ids:
            raise ValueError(f"Theme {item['theme']} is not in the run")
    for item in shown(analysis) + answered(analysis):
        if item["id"] not in posts:
            raise ValueError(f"Post {item['id']} is not in the run")
        post = posts[item["id"]]
        text = item.get("text", post["own_text"])
        if not text.strip() and not item.get("pictures"):
            raise ValueError(f"Empty quote from post {item['id']}")
        if " ".join(text.split()) not in " ".join(post["own_text"].split()):
            raise ValueError(f"Not in post {item['id']}: {text}")
        for number in item.get("pictures", []):
            if number not in range(len(post.get("images", []))):
                raise ValueError(f"Post {item['id']} has no picture {number}")


def link(url, text, name=""):
    """A link that leaves the page, in a new tab."""
    kind = f' class="{name}"' if name else ""
    return f'<a{kind} href="{escape(url)}" target="_blank" rel="noopener">{escape(text)}</a>'


def author(post):
    return link(post["link"], post["author"])


def section(anchor, heading, content, count, nav, headlines=()):
    """A section with something in it also gets a link in every navigation, and its headlines one on the left side."""
    if not content:
        return ""
    nav.append((anchor, heading, count, headlines))
    return f'<section id="{anchor}"><h2>{heading}</h2>{content}</section>'


def claim_html(item, posts):
    """The text with links on the usernames of its sources and on its articles, and the sources it doesn't name under it, folded if there are more."""
    left = {}
    for post_id in item["ids"]:
        left.setdefault(posts[post_id]["author"], post_id)
    articles = {a["text"]: article_url(posts[a["id"]]) for a in item.get("articles", [])}
    words = "|".join(re.escape(word) for word in sorted({*left, *articles}, key=len, reverse=True))
    seen, linked, html = set(), set(), ""
    for n, part in enumerate(re.split(rf"(?<!\w)({words})(?!\w)", item["text"])):
        if n % 2 == 0 or part in seen:
            html += escape(part)
        elif part in left:
            linked.add(left[part])
            html += link(posts[left[part]]["link"], part, "nick")
        else:
            html += link(articles[part], part)
        if n % 2:
            seen.add(part)
    others = [i for i in item["ids"] if i not in linked]
    names = "".join(author(posts[i]) for i in others)
    if len(others) == 1:
        named = {posts[i]["author"] for i in linked}
        names = f'<div class="one">{"Još jedna objava" if posts[others[0]]["author"] in named else "Izvor"}: {names}</div>'
    elif others:
        names = f'<details class="src"><summary>{plural(len(others), "izvor", "izvora", "izvora")}</summary>{names}</details>'
    return f"<p>{html}</p>{names}"


def new_tag(item, fresh):
    return '<span class="new">novo</span>' if fresh & set(item["ids"]) else ""


def more_html(items, posts, fresh, files):
    """The posts that open under a story, the same as the ones above."""
    if not items:
        return ""
    new = len(fresh & {item["id"] for item in items})
    count = f'<span class="new">{new} novo</span>' if new else ""
    rows = "".join(post_html(item, posts, fresh, files) for item in items)
    return f'<details class="rest"><summary>Još {plural(len(items), "objava", "objave", "objava")}{count}</summary><div>{rows}</div></details>'


def story_html(anchor, heading, item, posts, fresh, files):
    """Heading, a sentence or two, the people talking, and more of them behind a button."""
    talk = "".join(post_html(p, posts, fresh, files) for p in item.get("posts", []))
    return (f'<article id="{anchor}"><h3>{heading}{new_tag(item, fresh)}</h3>{claim_html(item, posts)}'
            f'{talk}{more_html(item.get("more"), posts, fresh, files)}</article>')


def transfer_heading(item):
    return f'<span class="tag {item["direction"]}">{item["direction"]}</span>{escape(item["name"])}'


def theme_heading(item, theme):
    count = plural(theme["count"], "objava", "objave", "objava")
    if "title" in item:
        return f'{link(theme["url"], item["title"])} <small class="where">{escape(theme["title"])}, {count}</small>'
    return f'{link(theme["url"], theme["title"])} <small>{count}</small>'


def match_html(items, posts):
    claims = []
    for item in items:
        title = f'<b>{escape(item["title"])}</b> ' if "title" in item else ""
        names = ", ".join(author(posts[i]) for i in item["ids"])
        claims.append(f'{title}{escape(item["text"].rstrip("."))} ({names}).')
    return f'<p class="match">{" ".join(claims)}</p>' if claims else ""


def brief_html(items, themes, posts, fresh):
    rows = "".join(f'<li><b>{link(themes[i["theme"]]["url"], themes[i["theme"]]["title"])}</b>{new_tag(i, fresh)}'
                   f'{claim_html(i, posts)}</li>' for i in items)
    return f'<ul class="brief">{rows}</ul>' if rows else ""


def needed(analysis, posts):
    """The address and kind of every image on the page."""
    for item in shown(analysis):
        post = posts[item["id"]]
        if post.get("avatar"):
            yield post["avatar"], "avatar"
        for number in item.get("pictures", []):
            yield post["images"][number], "picture"


def post_html(item, posts, fresh, files):
    """One post as on the forum: face, name, time and likes, the line it answers, its text and its chosen pictures."""
    post, to = posts[item["id"]], ""
    face = files.get((post.get("avatar"), "avatar"))
    face = (f'<img class="face" alt="" src="{data_uri(face, "image/webp")}">' if face
            else f'<span class="face letter" aria-hidden="true">{escape(post["author"][0].upper())}</span>')
    likes = f' · {post["likes"]} ♥' if post["likes"] else ""
    if "to" in item:
        by = f'{escape(item["to"]["by"])}, prenosi ' if "by" in item["to"] else ""
        to = f'<blockquote class="cited"><span class="words">{escape(item["to"]["text"])}</span><b>{by}{author(posts[item["to"]["id"]])}</b></blockquote>'
    text = re.sub(rf"\s*{re.escape(PICTURE)}\s*", "\n", item.get("text", post["own_text"])).strip()
    text = f'<p class="say">{escape(text)}</p>' if text else ""
    pictures = [files.get((post["images"][n], "picture")) for n in item.get("pictures", [])]
    pictures = [f'<a href="{escape(post["link"])}" target="_blank" rel="noopener"><img alt="Slika iz objave, {escape(post["author"])}" '
                f'src="{data_uri(p, "image/webp")}"></a>' for p in pictures if p]
    left = post["own_text"].count(PICTURE) - len(pictures)
    more = link(post["link"], ("Još " if pictures else "") + plural(left, "slika", "slike", "slika") + " na forumu", "more") if left else ""
    pictures = f'<div class="pics">{"".join(pictures)}</div>' if pictures else ""
    return (f'<div class="post">{face}<div><div class="by">{author(post)}<span>{short(post["date"])}{likes}</span>'
            f'{new_tag({"ids": [post["id"]]}, fresh)}</div>{to}{text}{pictures}{more}</div></div>')


def side_html(nav):
    """The left side on desktop: every section with the headlines of its stories, each a title and maybe a note."""
    rows = ""
    for anchor, heading, count, headlines in nav:
        under = "".join(f'<li><a href="#{anchor}-{n}">{escape(title)}{f"<span>{escape(note)}</span>" if note else ""}</a></li>'
                        for n, (title, note) in enumerate(headlines, 1))
        rows += f'<li><a href="#{anchor}">{heading}<span>{count}</span></a>{f"<ul>{under}</ul>" if under else ""}</li>'
    return f"<ul>{rows}</ul>"


def build(run_path, get=media.download):
    run = json.loads(run_path.read_text("utf8"))
    analysis = json.loads(run_path.with_suffix(".analysis.json").read_text("utf8"))
    themes = {t["id"]: t for t in run["themes"]}
    posts = {p["id"]: p for t in run["themes"] for p in t["posts"]}
    check(analysis, posts, themes)

    cited = {i for item in sourced(analysis) for i in item["ids"]}
    cited.update(item["id"] for item in shown(analysis) + answered(analysis))
    quiet = [link(t["url"], t["title"]) for t in run["themes"] if not cited & {p["id"] for p in t["posts"]}]
    # A report normally starts where the last one ended, so all of it is new. Only one that reaches further back marks it.
    last_report = run.get("last_report") or run["since"]
    fresh = {p["id"] for p in posts.values() if p["date"] >= last_report} if run["since"] < last_report else set()
    images = list(dict.fromkeys(needed(analysis, posts)))
    with ThreadPoolExecutor(4) as pool:
        files = dict(zip(images, pool.map(lambda image: media.saved(*image, run_path.parent.parent / "media", get), images)))
    must_know, transfers, topics, best, brief = (analysis.get(name, []) for name in ("must_know", "transfers", "themes", "best", "brief"))
    alone = lambda item: f'<article class="alone">{post_html(item, posts, fresh, files)}</article>'

    def stories(anchor, items, heading):
        return [story_html(f"{anchor}-{n}", heading(i), i, posts, fresh, files) for n, i in enumerate(items, 1)]

    leads = stories("morate-znati", must_know, lambda i: escape(i["title"]))
    if "featured" in analysis:
        leads.insert(1, alone(analysis["featured"]))
    failed = ", ".join(map(escape, run["failed"]))
    count = run["post_count"]
    nav = []
    sections = match_html(analysis.get("match", []), posts) + section(
        "morate-znati", "Morate znati", "".join(leads), len(must_know), nav, [(i["title"], "") for i in must_know]) + section(
        "transferi", "Transferi", "".join(stories("transferi", transfers, transfer_heading)), len(transfers), nav,
        [(i["name"], i["direction"]) for i in transfers]) + section(
        "teme", "Ostale teme", "".join(stories("teme", topics, lambda i: theme_heading(i, themes[i["theme"]]))), len(topics), nav,
        [(i.get("title") or themes[i["theme"]]["title"], "") for i in topics]) + section(
        "najbolje", "Najbolje objave", "".join(map(alone, best)), len(best), nav)
    sections += section("mirno", "Mirno", brief_html(brief, themes, posts, fresh) + (f'<p class="quiet">Ništa veliko: {", ".join(quiet)}.</p>' if quiet else ""),
                        len(brief) + len(quiet), nav)
    parts = {
        "period": f'{short(run["since"])} do {short(run["until"])}',
        # "u" takes the locative: u 1 temi, u 3 teme, u 5 tema.
        "counts": f'{plural(count, "objava", "objave", "objava")} u {plural(len(themes), "temi", "teme", "tema")}'
                  + (f", {len(fresh)} od zadnjeg izvještaja" if fresh else ""),
        "failed": f'<p class="failed">Nisu pročitane: {failed}</p>' if failed else "",
        "nav": "".join(f'<a href="#{anchor}">{heading}</a>' for anchor, heading, *_ in nav),
        "menu": "".join(f'<a href="#{anchor}"><b>{heading}</b><span>{count}</span></a>' for anchor, heading, count, _ in nav),
        "side": side_html(nav),
        "logo": data_uri(ASSETS / "zona.png", "image/png"),
        "icon": data_uri(ASSETS / "zona-icon.png", "image/png"),
        "crest": data_uri(ASSETS / "dinamo.svg", "image/svg+xml"),
        "sections": sections,
    }
    # One pass, so braces in forum text are never filled in again.
    html = re.sub(r"\{\{(\w+)\}\}", lambda m: parts[m[1]], TEMPLATE.read_text("utf8"))
    out = Path(run["report_path"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, "utf8")

    # A failed theme keeps the old time, so the next run reads this period again.
    if not run["failed"]:
        state = run_path.parent.parent / "state.json"
        last = json.loads(state.read_text())["last_report"] if state.exists() else ""
        state.write_text(json.dumps({"last_report": max(last, run["until"])}))
    return out


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: report.py <run.json>")
    try:
        print(build(Path(sys.argv[1])))
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f"Error: {error!r}")


if __name__ == "__main__":
    main()
