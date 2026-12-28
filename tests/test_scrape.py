"""Run: uv run --with pytest --with requests --with beautifulsoup4 --with lxml --with pillow pytest tests"""
import json
import sys
from datetime import datetime
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import scrape


def row_html(theme_id, title, latest_utc, pinned=False):
    return (f'<li class="Item{" Announcement" if pinned else ""}" id="i_{theme_id}"><div class="ItemContent Discussion">'
            f'<a class="Title" href="/discussion/{theme_id}/t{theme_id}">{title}</a><div class="Meta">'
            f'<span class="LastCommentDate"><time datetime="{latest_utc}"></time></span></div></div></li>')


def list_html(*rows):
    return f'<ul class="DataList Discussions">{"".join(rows)}</ul>'


def post_html(post_id, author, utc, likes=None, body="", first=False):
    element_id = f"Discussion_{post_id}" if first else f"Comment_{post_id}"
    link = f"/discussion/{post_id}/x/p1" if first else f"/discussion/comment/{post_id}"
    like = "" if likes is None else f'<span class="likes">{likes}</span>'
    return (f'<li class="Item Comment{" FirstComment" if first else ""}" id="{element_id}"><div class="Comment">'
            f'<span class="Author"><a href="/profile/1">{author}</a></span>'
            f'<div class="CommentInfo"><span title="Likes Earned">1k</span></div>'
            f'<div class="Message">{body}</div><div class="Meta"><span class="Author"><a href="/profile/1">{author}</a></span>'
            f'<span class="DateCreated"><a class="Permalink" href="{link}"><time datetime="{utc}"></time></a></span>'
            f'<span class="Like">{like}</span></div></div></li>')


def theme(html):
    return scrape.parse_theme(html)["posts"][0]


def test_list_rows():
    rows = scrape.parse_list(list_html(row_html(12, "Pravila", "2025-10-17T08:49:26+00:00", pinned=True),
                                       row_html(54, "Stadion Maksimir", "2026-12-24T17:31:52+00:00")))
    assert rows[1] == {"id": 54, "title": "Stadion Maksimir", "path": "/discussion/54/t54",
                       "latest": "2026-12-24T18:31:52", "pinned": False}
    assert rows[0]["pinned"] is True


def test_post_fields_and_zagreb_time():
    p = theme(post_html(900, "marko1", "2026-12-24T01:16:50+00:00", likes=8, body="Prvi<br>drugi <img src='x'>"))
    assert p == {"id": 900, "author": "marko1", "date": "2026-12-24T02:16:50", "likes": 8,
                 "own_text": "Prvi\ndrugi [slika]", "quoted": [], "quoted_text": "", "avatar": None, "images": ["https://www.zonadinamo.com/x"],
                 "link": "https://www.zonadinamo.com/discussion/comment/900", "first": False}


def test_summer_time():
    assert scrape.local("2026-07-01T10:00:00+00:00") == "2026-07-01T12:00:00"


def test_quotes_are_left_out_of_own_text_and_name_their_authors():
    body = ('<div class="QuoteText internal"><a title="View original comment">↪tigric</a></div><br>'
            '<blockquote class="Quote"><div class="QuoteText">tudje</div></blockquote><br>Moje.')
    p = theme(post_html(901, "a", "2026-12-24T10:00:00+00:00", body=body))
    assert (p["own_text"], p["quoted"]) == ("Moje.", ["tigric"])


def test_a_quote_with_its_author_inside_names_them_once():
    body = ('<blockquote class="Quote"><div class="QuoteText internal"><span class="quotebody">tudje</span>'
            '<span class="QuoteAuthor"> — <a title="View original comment">pero505</a></span></div></blockquote>'
            '<br>Moje.')
    p = theme(post_html(902, "a", "2026-12-24T10:00:00+00:00", body=body))
    assert (p["own_text"], p["quoted"]) == ("Moje.", ["pero505"])


def test_quoted_text_is_kept_apart_and_a_repeated_quote_once():
    quote = '<blockquote class="Quote"><div class="QuoteText"><span class="quotebody">Vijest<br>dana</span></div></blockquote>'
    p = theme(post_html(903, "a", "2026-12-24T10:00:00+00:00", body=quote + quote + "Moje."))
    assert (p["own_text"], p["quoted_text"]) == ("Moje.", "Vijest dana")


def test_avatar_and_own_pictures_are_kept_with_whole_addresses():
    body = '<blockquote class="Quote"><img src="https://i.hr/tudja.jpg"></blockquote><img src="//cdn.hr/a.jpg"><img src="https://i.hr/b.jpg">'
    html = post_html(904, "a", "2026-12-24T10:00:00+00:00", body=body)
    p = theme(html.replace('<span class="Author">', '<span class="Author"><a class="PhotoWrap"><img src="//cdn.hr/ja.png?v=1"></a>', 1))
    assert p["avatar"] == "https://cdn.hr/ja.png?v=1"
    assert p["images"] == ["https://cdn.hr/a.jpg", "https://i.hr/b.jpg"] and p["own_text"].count("[slika]") == 2


def test_no_likes_and_opening_post():
    p = theme(post_html(54, "a", "2026-12-24T10:00:00+00:00", first=True))
    assert (p["id"], p["likes"], p["first"]) == (-54, 0, True)


def test_last_page_from_pager():
    assert scrape.parse_theme('<div class="Pager"><a href="/discussion/1/x/p708">708</a></div>')["last_page"] == 708
    assert scrape.parse_theme("<ul></ul>")["last_page"] == 1


# --- A Run ---

NOW = datetime(2026, 12, 24, 18, 0)  # 17:00 UTC
OLD, NEW = "2026-12-20T10:00:00+00:00", "2026-12-24T10:00:00+00:00"
SITE = "https://www.zonadinamo.com"


class Forum:
    """A fake fetch: URL to HTML, or to a list of HTMLs handed out one per call."""

    def __init__(self, pages, broken=()):
        self.pages, self.broken, self.calls = pages, broken, []

    def __call__(self, url):
        self.calls.append(url)
        if url in self.broken:
            raise requests.ConnectionError("down")
        page = self.pages[url]
        return (page.pop(0) if len(page) > 1 else page[0]) if isinstance(page, list) else page


def theme_html(*posts, last=1):
    pager = f'<div class="Pager"><a href="/discussion/1/x/p{last}">{last}</a></div>' if last > 1 else ""
    return pager + "".join(posts)


def one_theme_each(*themes):
    """A Forum of single-page themes given as (id, latest, post ids)."""
    pages = {SITE + "/discussions": list_html(*(row_html(t, f"Tema {t}", latest) for t, latest, _ in themes),
                                              row_html(99, "Stara", "2026-12-01T10:00:00+00:00"))}
    for t, latest, ids in themes:
        pages[f"{SITE}/discussion/{t}/t{t}"] = theme_html(*(post_html(i, "a", latest) for i in ids))
    return Forum(pages)


def do_run(tmp_path, forum, *argv):
    path = scrape.run(scrape.parse_args(list(argv)), forum, lambda: NOW, tmp_path)
    return json.loads(path.read_text("utf8"))


def ids(out):
    return [p["id"] for t in out["themes"] for p in t["posts"]]


def test_first_run_takes_the_last_24_hours_and_walks_pages_back(tmp_path):
    url = SITE + "/discussion/1/t1"
    forum = Forum({
        SITE + "/discussions": list_html(row_html(1, "Transferi", NEW), row_html(99, "Stara", OLD)),
        url: theme_html(post_html(1, "a", OLD), last=3),
        url + "/p2": theme_html(post_html(2, "a", "2026-12-23T16:59:00+00:00"),
                                post_html(3, "a", "2026-12-23T17:00:00+00:00"), last=3),
        url + "/p3": theme_html(post_html(4, "a", NEW), post_html(5, "a", "2026-12-24T17:00:00+00:00"), last=3),
    })
    out = do_run(tmp_path, forum)
    assert ids(out) == [3, 4]
    assert (out["since"], out["until"]) == ("2026-12-23T18:00:00", "2026-12-24T18:00:00")
    assert out["post_count"] == out["themes"][0]["count"] == 2
    assert out["themes"][0]["url"] == url
    assert url + "/p2" in forum.calls


def test_since_defaults_to_the_last_report(tmp_path):
    (tmp_path / "state.json").write_text('{"last_report": "2026-12-19T00:00:00"}')
    out = do_run(tmp_path, one_theme_each((1, OLD, [1])))
    assert (out["since"], ids(out)) == ("2026-12-19T00:00:00", [1])


def test_list_stops_at_the_first_old_theme_but_not_at_a_pinned_one(tmp_path):
    forum = Forum({
        SITE + "/discussions": list_html(row_html(12, "Pravila", OLD, pinned=True), row_html(1, "Prva", NEW)),
        SITE + "/discussions/p2": list_html(row_html(2, "Druga", NEW), row_html(99, "Stara", OLD)),
        SITE + "/discussion/1/t1": theme_html(post_html(1, "a", NEW)),
        SITE + "/discussion/2/t2": theme_html(post_html(2, "a", NEW)),
    })
    assert sorted(ids(do_run(tmp_path, forum))) == [1, 2]
    assert SITE + "/discussions/p3" not in forum.calls
    assert SITE + "/discussion/12/t12" not in forum.calls


def test_theme_that_jumped_to_page_1_during_the_run_is_still_read(tmp_path):
    forum = one_theme_each((1, NEW, [1]))
    forum.pages[SITE + "/discussions"] = [
        list_html(row_html(1, "Prva", NEW), row_html(99, "Stara", OLD)),
        list_html(row_html(2, "Skocila", NEW), row_html(1, "Prva", NEW))]
    forum.pages[SITE + "/discussion/2/t2"] = theme_html(post_html(2, "a", NEW))
    assert sorted(ids(do_run(tmp_path, forum))) == [1, 2]


def test_failed_theme_is_named_and_the_others_are_kept(tmp_path):
    forum = one_theme_each((1, NEW, [1]), (2, NEW, [2]))
    forum.broken = (SITE + "/discussion/2/t2",)
    out = do_run(tmp_path, forum)
    assert (ids(out), out["failed"]) == ([1], ["Tema 2"])


def test_themes_are_ordered_by_number_of_new_posts(tmp_path):
    out = do_run(tmp_path, one_theme_each((1, NEW, [1]), (2, NEW, [2, 3])))
    assert [t["id"] for t in out["themes"]] == [2, 1]


def test_nothing_new_is_a_clear_error(tmp_path):
    with pytest.raises(scrape.NothingNew, match=r"Nothing new since 23\.12\. 18:00\."):
        do_run(tmp_path, one_theme_each((1, OLD, [1])))
    assert not list(tmp_path.glob("runs/*"))


def test_no_themes_parsed_is_a_markup_error(tmp_path):
    with pytest.raises(scrape.UserError, match="markup may have changed"):
        do_run(tmp_path, Forum({SITE + "/discussions": "<p>novo</p>"}))


def test_no_posts_parsed_is_a_markup_error(tmp_path):
    with pytest.raises(scrape.UserError, match="markup may have changed"):
        do_run(tmp_path, one_theme_each((1, NEW, [])))


def test_over_1500_posts_stops_unless_forced(tmp_path, monkeypatch):
    assert scrape.MAX_POSTS == 1500
    monkeypatch.setattr(scrape, "MAX_POSTS", 2)
    with pytest.raises(scrape.UserError, match="--force"):
        do_run(tmp_path, one_theme_each((1, NEW, [1, 2, 3])))
    assert do_run(tmp_path, one_theme_each((1, NEW, [1, 2, 3])), "--force")["post_count"] == 3


def test_since_argument_and_state_left_alone(tmp_path):
    out = do_run(tmp_path, one_theme_each((1, OLD, [1])), "--since", "2026-12-19T18:00")
    assert out["since"] == "2026-12-19T18:00:00"
    assert not (tmp_path / "state.json").exists()
    assert out["report_path"] == str(tmp_path / "reports" / "2026-12-24_1800.html")


def test_the_run_remembers_when_the_last_report_ended(tmp_path):
    forum = lambda: one_theme_each((1, OLD, [1]))
    assert do_run(tmp_path, forum(), "--since", "2026-12-19T18:00")["last_report"] is None
    (tmp_path / "state.json").write_text('{"last_report": "2026-12-22T00:00:00"}')
    assert do_run(tmp_path, forum(), "--since", "2026-12-19T18:00")["last_report"] == "2026-12-22T00:00:00"


@pytest.mark.parametrize("error, code", [(scrape.UserError("Broken."), "Error: Broken."), (scrape.NothingNew("Quiet."), 3)])
def test_a_quiet_day_has_its_own_exit_code(monkeypatch, capsys, error, code):
    def stop(*_):
        raise error
    monkeypatch.setattr(scrape, "run", stop)
    monkeypatch.setattr(sys, "argv", ["scrape.py"])
    with pytest.raises(SystemExit) as stopped:
        scrape.main()
    assert stopped.value.code == code
    if code == 3:
        assert "Quiet." in capsys.readouterr().err
