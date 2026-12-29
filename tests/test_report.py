"""Run: uv run --with pytest --with requests --with beautifulsoup4 --with lxml --with pillow pytest tests"""
import io
import json
import re
import sys
from pathlib import Path

import pytest
from PIL import Image
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import media
import report


def post(post_id, author="ana", text="Tekst objave.", likes=3, date="2026-12-24T12:05:00"):
    return {"id": post_id, "author": author, "date": date, "likes": likes, "own_text": text,
            "quoted": [], "quoted_text": "", "link": f"https://www.zonadinamo.com/discussion/comment/{post_id}",
            "first": False}


def theme(theme_id, title, *posts):
    return {"id": theme_id, "title": title, "url": f"https://www.zonadinamo.com/discussion/{theme_id}/x",
            "count": len(posts), "posts": list(posts)}


THEMES = [theme(38, "Transferi", post(1, "dado", "Leko je  potvrdio\nda ide na pripreme."), post(2, "fan")),
          theme(34, "Shop", post(3, "ivo")),
          theme(93, "Glazba", post(4))]


def write_run(tmp_path, themes=THEMES, failed=(), analysis=None, **extra):
    runs = tmp_path / "runs"
    runs.mkdir(exist_ok=True)
    path = runs / "2026-12-24_1800.json"
    path.write_text(json.dumps({
        "since": "2026-12-23T18:00:00", "until": "2026-12-24T18:00:00",
        "post_count": sum(t["count"] for t in themes), "failed": list(failed),
        "report_path": str(tmp_path / "reports" / "r.html"), "themes": themes, **extra}), "utf8")
    path.with_suffix(".analysis.json").write_text(json.dumps(analysis or {}), "utf8")
    return path


def page(tmp_path, **kwargs):
    return BeautifulSoup(report.build(write_run(tmp_path, **kwargs)).read_text("utf8"), "lxml")


def headings(soup):
    return [h.get_text(strip=True) for h in soup.select("h2")]


def section(soup, heading):
    return next(h for h in soup.select("h2") if h.get_text(strip=True) == heading).parent


FULL = {"must_know": [{"title": "Almena ostaje", "text": "Ide na pripreme.", "ids": [1]}],
        "transfers": [{"name": "Baturina", "direction": "odlazi", "text": "fan tvrdi da odlazi.", "ids": [2]}],
        "themes": [{"theme": 34, "text": "Dresovi rasprodani.", "ids": [3]}],
        "best": [{"id": 1, "text": "Leko je potvrdio da ide"}]}


def test_sections_show_what_the_analysis_says_with_post_links(tmp_path):
    soup = page(tmp_path, analysis=FULL)
    assert headings(soup) == ["Morate znati", "Transferi", "Ostale teme", "Najbolje objave", "Mirno"]
    must = section(soup, "Morate znati")
    assert "Almena ostaje" in must.text and "Ide na pripreme." in must.text
    assert [(a.text, a["href"]) for a in must.select("a")] == [
        ("dado", "https://www.zonadinamo.com/discussion/comment/1")]
    moves = section(soup, "Transferi").text
    assert "Baturina" in moves and "odlazi" in moves and "fan tvrdi" in moves
    themes = section(soup, "Ostale teme").text
    assert "Shop" in themes and "Dresovi rasprodani." in themes
    best = section(soup, "Najbolje objave").text
    assert all(part in best for part in ("Leko je potvrdio da ide", "dado", "24.12. 12:05", "3"))


@pytest.mark.parametrize("menu", ["nav .links a", ".side > ul > li > a"])
def test_navigation_links_every_shown_section_and_no_other(tmp_path, menu):
    soup = page(tmp_path, analysis={"must_know": FULL["must_know"], "best": FULL["best"]})
    links = soup.select(menu)
    assert [a.contents[0] for a in links] == headings(soup) == ["Morate znati", "Najbolje objave", "Mirno"]
    for a in links:
        assert soup.select_one(a["href"]).select_one("h2").text == a.contents[0]


def test_the_left_side_lists_the_headline_of_every_story(tmp_path):
    analysis = {**FULL, "themes": [{**FULL["themes"][0], "title": "Dresovi <b>"}], "featured": FEATURED}
    soup = page(tmp_path, analysis=analysis)
    links = soup.select(".side ul ul a")
    assert [a.contents[0] for a in links] == ["Almena ostaje", "Baturina", "Dresovi <b>"]
    for a in links:
        assert a.contents[0] in soup.select_one(f'article{a["href"]} h3').text
    assert [a.span.text for a in soup.select(".side > ul > li > a")] == ["1", "1", "1", "1", "1"]
    assert page(tmp_path, analysis=story("themes")).select_one(".side ul ul a").text == "Transferi"


def test_the_left_side_says_which_way_a_transfer_goes(tmp_path):
    link = page(tmp_path, analysis=story("transfers", direction="odlazi")).select_one('.side a[href="#transferi-1"]')
    assert [*link.stripped_strings] == ["Almena", "odlazi"]


def test_phone_menu_lists_every_shown_section_with_its_count(tmp_path):
    soup = page(tmp_path, analysis=FULL)
    assert [(a["href"], a.b.text, a.span.text) for a in soup.select(".dock a")] == [
        ("#morate-znati", "Morate znati", "1"), ("#transferi", "Transferi", "1"), ("#teme", "Ostale teme", "1"),
        ("#najbolje", "Najbolje objave", "1"), ("#mirno", "Mirno", "1")]
    assert soup.select_one(".dock button")["aria-expanded"] == "false"


def test_phone_menu_leaves_out_empty_sections(tmp_path):
    soup = page(tmp_path, analysis={"best": FULL["best"]})
    assert [a["href"] for a in soup.select(".dock a")] == ["#najbolje", "#mirno"]


def test_navigation_starts_with_the_zona_dinamo_logo_and_the_header_has_the_crest(tmp_path):
    first = page(tmp_path).select_one("nav .wrap").find(True)
    logo = first.select_one("img")
    assert logo["alt"] == "Zona Dinamo"
    assert logo["src"].startswith("data:image/png;base64,")
    assert 'url("data:image/svg+xml;base64,' in report.build(write_run(tmp_path)).read_text("utf8")


def test_best_without_text_quotes_the_whole_post(tmp_path):
    assert "Tekst objave." in section(page(tmp_path, analysis={"best": [{"id": 2}]}), "Najbolje objave").text


def test_the_browser_tab_has_the_zona_dinamo_icon(tmp_path):
    assert page(tmp_path).select_one('link[rel="icon"]')["href"].startswith("data:image/png;base64,")


def test_page_is_called_kaj_ima_na_zoni(tmp_path):
    soup = page(tmp_path)
    assert soup.h1.text == "Kaj ima na zoni"
    assert soup.title.text.startswith("Kaj ima na zoni, ")


def test_header_counts_and_period(tmp_path):
    header = page(tmp_path).select_one("header").text
    assert "23.12. 18:00 do 24.12. 18:00" in header
    assert "4 objave u 3 teme" in header


def test_croatian_plurals(tmp_path):
    assert "1 objava u 1 temi" in page(tmp_path, themes=[theme(1, "A", post(1))]).select_one("header").text
    many = [theme(t, "A", post(t)) for t in range(5)]
    assert "5 objava u 5 tema" in page(tmp_path, themes=many).select_one("header").text


def test_themes_without_cited_posts_are_listed_as_quiet(tmp_path):
    quiet = section(page(tmp_path, analysis=FULL), "Mirno").text
    assert "Glazba" in quiet and "Shop" not in quiet and "Transferi" not in quiet


def test_empty_sections_are_left_out(tmp_path):
    assert headings(page(tmp_path)) == ["Mirno"]


@pytest.mark.parametrize("analysis, named", [
    ({"must_know": [{"title": "x", "text": "y", "ids": [999]}]}, "999"),
    ({"themes": [{"theme": 555, "text": "y", "ids": [1]}]}, "555"),
    ({"best": [{"id": 998}]}, "998"),
    ({"transfers": [{"name": "Baturina", "direction": "mozda", "text": "y", "ids": [1]}]}, "mozda"),
    ({"must_know": [{"title": "Bez izvora", "text": "y", "ids": []}]}, "Bez izvora"),
])
def test_unknown_post_theme_direction_or_missing_source_is_refused(tmp_path, analysis, named):
    with pytest.raises(ValueError, match=named):
        report.build(write_run(tmp_path, analysis=analysis))


def test_changed_quote_is_refused(tmp_path):
    with pytest.raises(ValueError, match="Leko je rekao"):
        report.build(write_run(tmp_path, analysis={"best": [{"id": 1, "text": "Leko je rekao"}]}))


def test_six_must_knows_are_refused(tmp_path):
    items = [{"title": "x", "text": "y", "ids": [1]}] * 6
    with pytest.raises(ValueError, match="5"):
        report.build(write_run(tmp_path, analysis={"must_know": items}))


def test_forum_text_and_titles_are_escaped(tmp_path):
    bad = "<script>x</script> {{must_know}}"
    themes = [theme(1, bad, post(1, bad, bad)), theme(2, bad, post(2))]
    html = report.build(write_run(tmp_path, themes=themes, failed=[bad], analysis={
        "best": [{"id": 1}], "must_know": [{"title": bad, "text": bad, "ids": [1]}]})).read_text("utf8")
    assert "<script>x</script>" not in html
    assert "&lt;script&gt;x&lt;/script&gt; {{must_know}}" in html


def test_page_asks_for_nothing_outside(tmp_path):
    soup = page(tmp_path, analysis=FULL)
    assert soup.select_one('meta[http-equiv="Content-Security-Policy"]')["content"].startswith("default-src 'none'")
    assert all(el["src"].startswith("data:") for el in soup.select("[src]"))
    assert all(el["href"].startswith("data:") for el in soup.select("link[href]"))


def test_page_has_a_dark_mode_toggle(tmp_path):
    html = report.build(write_run(tmp_path)).read_text("utf8")
    assert BeautifulSoup(html, "lxml").select_one("nav button#mode")
    assert "prefers-color-scheme" in html and "localStorage" in html


def test_building_moves_the_last_report_forward_only(tmp_path):
    report.build(write_run(tmp_path))
    state = tmp_path / "state.json"
    assert json.loads(state.read_text())["last_report"] == "2026-12-24T18:00:00"
    state.write_text('{"last_report": "2026-12-30T00:00:00"}')
    report.build(write_run(tmp_path))
    assert json.loads(state.read_text())["last_report"] == "2026-12-30T00:00:00"


def test_failed_theme_is_named_and_last_report_stays(tmp_path):
    soup = page(tmp_path, failed=["Tribine", "Panini"])
    assert "Nisu pročitane: Tribine, Panini" in soup.text
    assert not (tmp_path / "state.json").exists()


def test_a_refused_analysis_leaves_the_last_report_alone(tmp_path):
    with pytest.raises(ValueError):
        report.build(write_run(tmp_path, analysis={"best": [{"id": 998}]}))
    assert not (tmp_path / "state.json").exists()


def test_header_crest_is_its_own_element_so_it_can_roll(tmp_path):
    crest = page(tmp_path).select_one("header .crest")
    assert crest["aria-hidden"] == "true"


def test_motion_follows_the_animation_rules():
    """docs/animation-rules.md: only the listed curves, no blanket transitions, a reduced motion version."""
    root = Path(__file__).parent.parent
    template = (root / "assets/report.html").read_text("utf8")
    rules = (root / "docs/animation-rules.md").read_text("utf8")
    curves = set(re.findall(r"cubic-bezier\([^)]+\)", template))
    assert curves and all(f"`{curve}`" in rules for curve in curves)
    assert "transition:all" not in template and "@keyframes" not in template and "scale(0)" not in template
    assert "prefers-reduced-motion:reduce" in template and "const calm = matchMedia(" in template
    with_mouse = "".join(re.findall(r"@media \(hover:hover\)\{\n(.*?)\n\}", template, re.S))
    assert template.count(":hover{") == with_mouse.count(":hover{") > 0


def rule(selector):
    """The declarations of one CSS rule in the template."""
    template = (Path(__file__).parent.parent / "assets/report.html").read_text("utf8")
    return re.search(r"^" + re.escape(selector) + r"\{([^}]*)\}", template, re.M)[1]


def test_the_plus_belongs_only_to_the_button_for_more_posts():
    assert 'content:"+"' in rule(".rest>summary::before")


def test_buttons_that_open_something_react_on_press_and_their_ring_does_not_cut_the_text():
    assert "scale(.96)" in rule("summary:active") and "transform .1s ease-out" in rule("summary")
    assert "width:fit-content" in rule("summary") and "padding-inline:10px" in rule("summary")


def test_only_the_button_for_more_posts_changes_height():
    """The one written exception in docs/animation-rules.md, section 3."""
    template = (Path(__file__).parent.parent / "assets/report.html").read_text("utf8")
    assert re.findall(r"(\w+)\.animate\(\{height", template) == ["fold"]
    assert not re.search(r"transition:[^;}]*height", template)


def test_menu_links_start_inside_the_card_so_no_scrollbar_flashes():
    start = int(re.search(r"translateY\((\d+)px\)", rule(".dock a"))[1])
    padding = int(re.search(r"padding:(\d+)px", rule(".list"))[1])
    assert start <= padding


def test_menu_links_stay_until_the_card_has_closed():
    closing = re.search(r"visibility 0s (\.\d+s)", rule(".list"))[1]
    assert f"transition:opacity 0s {closing},transform 0s {closing}" in rule(".dock a")


def test_menu_links_are_there_before_the_card_stops():
    card = float(re.search(r"clip-path (\.\d+)s", rule(".open .list"))[1]) * 1000
    fade, step = map(int, re.search(r"opacity (\d+)ms.*var\(--i\)\*(\d+)ms", rule(".open .dock a")).groups())
    assert 4 * step + fade <= card * .7


MORE = {"themes": [{"theme": 38, "text": "Leko je govorio.", "ids": [1],
                      "more": [{"id": 2, "text": "Tekst"}]},
                     {"theme": 34, "text": "Dresovi rasprodani.", "ids": [3]}]}


def test_more_posts_of_a_theme_are_folded_and_look_like_the_others(tmp_path):
    big, small = section(page(tmp_path, analysis=MORE), "Ostale teme").select("article")
    assert big.select_one(".rest summary").text == "Još 1 objava"
    assert not big.select_one(".rest").has_attr("open")
    assert big.select_one(".rest .post .say").text == "Tekst" and big.select_one(".rest .post .face")
    assert big.select_one(".rest a")["href"] == "https://www.zonadinamo.com/discussion/comment/2"
    assert small.select_one(".rest") is None


def test_theme_title_opens_the_thread_and_says_how_many_posts_it_had(tmp_path):
    title = page(tmp_path, analysis=MORE).select_one("#teme h3")
    assert title.a.text == "Transferi" and title.a["href"] == "https://www.zonadinamo.com/discussion/38/x"
    assert title.small.text == "2 objave"


@pytest.mark.parametrize("shown, named", [({"id": 1, "text": "Leko je rekao"}, "Leko je rekao"), ({"id": 999}, "999")])
def test_more_posts_are_checked_like_the_others(tmp_path, shown, named):
    with pytest.raises(ValueError, match=named):
        report.build(write_run(tmp_path, analysis=story("themes", more=[shown])))


def test_a_theme_shown_only_in_another_one_is_not_quiet(tmp_path):
    analysis = {"themes": [{"theme": 38, "text": "x", "ids": [1], "more": [{"id": 4}]}]}
    assert "Glazba" not in section(page(tmp_path, analysis=analysis), "Mirno").text


STORIES = {"must_know": {"title": "Almena"}, "transfers": {"name": "Almena", "direction": "ostaje"}, "themes": {"theme": 38}}


def story(section_name, **fields):
    return {section_name: [{**STORIES[section_name], "text": "Ide na pripreme.", "ids": [1], **fields}]}


@pytest.mark.parametrize("name", STORIES)
def test_every_story_can_show_posts_and_more_of_them(tmp_path, name):
    soup = page(tmp_path, analysis=story(name, posts=[{"id": 1, "text": "Leko je potvrdio"}, {"id": 2, "to": {"id": 1, "text": "ide na"}}],
                                         more=[{"id": 3}, {"id": 4}]))
    first, second = soup.select("main section article > .post")
    assert first.select_one(".say").text == "Leko je potvrdio"
    assert first.a.text == "dado" and first.a["href"].endswith("/comment/1")
    assert first.select_one(".by span").text == "24.12. 12:05 · 3 ♥"
    assert second.select_one(".say").text == "Tekst objave." and second.select_one(".cited").text == "ide nadado"
    assert soup.select_one(".rest summary").text == "Još 2 objave"
    assert [p.a["href"][-2:] for p in soup.select(".rest .post")] == ["/3", "/4"]


def test_a_post_without_likes_does_not_say_zero(tmp_path):
    themes = [theme(1, "A", post(1, likes=0))]
    assert "♥" not in page(tmp_path, themes=themes, analysis={"best": [{"id": 1}]}).select_one(".post").text


@pytest.mark.parametrize("name", STORIES)
@pytest.mark.parametrize("shown, named", [
    ({"id": 1, "text": "Leko je rekao"}, "Leko je rekao"), ({"id": 999, "text": "Leko"}, "999"),
    ({"id": 1, "text": " "}, "Empty quote"), ({"id": 2, "to": {"id": 1, "text": "Izmišljeno"}}, "Izmišljeno")])
def test_a_shown_post_that_is_not_word_for_word_is_refused(tmp_path, name, shown, named):
    with pytest.raises(ValueError, match=named):
        report.build(write_run(tmp_path, analysis=story(name, posts=[shown])))


@pytest.mark.parametrize("tag", ["spominje se", "postotak"])
def test_transfers_can_be_a_mention_or_a_percentage(tmp_path, tag):
    assert page(tmp_path, analysis=story("transfers", direction=tag)).select_one("#transferi .tag").text == tag


def test_usernames_in_the_text_are_the_links_and_the_other_source_is_named_below(tmp_path):
    soup = page(tmp_path, analysis=story("must_know", text="dado javlja, fanovi čekaju, a dado potvrđuje.", ids=[1, 2]))
    card = soup.select_one("#morate-znati article")
    assert card.p.text == "dado javlja, fanovi čekaju, a dado potvrđuje."
    assert [(a.text, a["href"][-2:]) for a in card.p.select("a")] == [("dado", "/1")]
    assert card.select_one(".one").text == "Izvor: fan" and not card.select("details")


def test_two_or_more_other_sources_are_behind_a_button(tmp_path):
    card = page(tmp_path, analysis=story("must_know", text="Ide.", ids=[1, 2])).select_one("#morate-znati article")
    assert card.select_one(".src summary").text == "2 izvora" and not card.select_one(".src").has_attr("open")
    assert [a.text for a in card.select(".src a")] == ["dado", "fan"]


def test_a_second_post_by_a_linked_author_still_has_its_link(tmp_path):
    themes = [theme(1, "A", post(1, "dado"), post(2, "dado"))]
    soup = page(tmp_path, themes=themes, analysis=story("must_know", text="dado javlja.", ids=[1, 2]))
    assert [a["href"][-2:] for a in soup.select("#morate-znati article a")] == ["/1", "/2"]
    assert soup.select_one("#morate-znati .one").text == "Još jedna objava: dado"


def test_usernames_do_not_break_escaped_text(tmp_path):
    themes = [theme(1, "A", post(1, "amp"), post(2, "a<b"))]
    card = page(tmp_path, themes=themes, analysis=story("must_know", text="Tko & amp i a<b.", ids=[1, 2])).article
    assert card.p.text == "Tko & amp i a<b." and [a.text for a in card.select("a")] == ["amp", "a<b"]


OLD_AND_NEW = [theme(38, "Transferi", post(1, date="2026-12-24T09:00:00"), post(2, date="2026-12-24T10:00:00")),
               theme(34, "Shop", post(3, date="2026-12-24T08:00:00"))]
MIXED = {"must_know": [{"title": "Staro", "text": "x", "ids": [1], "more": [{"id": 1}, {"id": 2}]},
                       {"title": "Svježe", "text": "x", "ids": [1, 2]}],
         "brief": [{"theme": 34, "text": "x", "ids": [3]}]}


def test_novo_marks_what_came_after_the_last_report(tmp_path):
    soup = page(tmp_path, themes=OLD_AND_NEW, analysis=MIXED, last_report="2026-12-24T10:00:00")
    old, new = soup.select("#morate-znati article")
    assert old.h3.text == "Staro" and new.select_one("h3 .new").text == "novo"
    assert old.select_one(".rest summary .new").text == "1 novo"
    assert [bool(p.select_one(".new")) for p in old.select(".rest .post")] == [False, True]
    assert not soup.select("#mirno .new")
    best = page(tmp_path, themes=OLD_AND_NEW, analysis={"best": [{"id": 1}, {"id": 2}]}, last_report="2026-12-24T10:00:00").select(".post")
    assert [bool(p.select_one(".by .new")) for p in best] == [False, True]
    assert "3 objave u 2 teme, 1 od zadnjeg izvještaja" in soup.header.text


@pytest.mark.parametrize("extra", [{}, {"last_report": None}, {"last_report": "2026-12-23T18:00:00"},
                                   {"last_report": "2026-12-22T18:00:00"}])
def test_no_novo_when_everything_is_new(tmp_path, extra):
    soup = page(tmp_path, themes=OLD_AND_NEW, analysis=MIXED, **extra)
    assert not soup.select(".new") and "izvještaja" not in soup.header.text


MATCH = {"match": [{"title": "Europska liga", "text": "još 27 dana do utakmice", "ids": [1]},
                   {"text": "Ulaznice se očekuju kasnije.", "ids": [2, 3]}]}


def test_match_line_comes_first_and_every_claim_has_its_own_source(tmp_path):
    soup = page(tmp_path, analysis=MATCH)
    line = soup.main.find(True)
    assert line["class"] == ["match"] and line.b.text == "Europska liga"
    assert line.text == "Europska liga još 27 dana do utakmice (dado). Ulaznice se očekuju kasnije (fan, ivo)."
    assert [a["href"][-2:] for a in line.select("a")] == ["/1", "/2", "/3"]
    assert headings(soup) == ["Mirno"] and [a.text for a in soup.select(".quiet a")] == ["Glazba"]


BRIEF = {"brief": [{"theme": 93, "text": "ana dijeli pjesmu.", "ids": [4]}]}


def test_small_themes_are_short_lines_under_mirno(tmp_path):
    soup = page(tmp_path, analysis=BRIEF)
    line = soup.select_one("#mirno .brief li")
    assert line.a.text == "Glazba" and line.a["href"] == "https://www.zonadinamo.com/discussion/93/x"
    assert line.p.text == "ana dijeli pjesmu." and line.p.a["href"].endswith("/comment/4")
    assert [a.text for a in soup.select(".quiet a")] == ["Transferi", "Shop"]
    assert soup.select_one(".dock a span").text == "3"


@pytest.mark.parametrize("analysis, named", [
    ({"match": [{"text": "x", "ids": [999]}]}, "999"), ({"match": [{"text": "Bez izvora", "ids": []}]}, "Bez izvora"),
    ({"brief": [{"theme": 93, "text": "x", "ids": [999]}]}, "999"), ({"brief": [{"theme": 555, "text": "x", "ids": [1]}]}, "555"),
    ({"best": [{"id": 1, "pictures": [0]}]}, "no picture 0")])
def test_match_brief_and_pictures_are_checked_too(tmp_path, analysis, named):
    with pytest.raises(ValueError, match=named):
        report.build(write_run(tmp_path, analysis=analysis))


def image(size=(1200, 600), kind="PNG"):
    out = io.BytesIO()
    Image.new("RGB", size, "navy").save(out, kind)
    return out.getvalue()


PICTURES = [theme(1, "A", {**post(1, "dado", "Gle ovo:\n[slika]\n[slika]\n[slika]"), "avatar": "https://z.hr/dado.png",
                           "images": [f"https://z.hr/{n}.jpg" for n in range(3)]},
                  {**post(2, "fan", "[slika]"), "images": ["https://z.hr/3.jpg"]})]


def pictures_page(tmp_path, get, *best):
    path = write_run(tmp_path, themes=PICTURES, analysis={"best": list(best)})
    return BeautifulSoup(report.build(path, get).read_text("utf8"), "lxml").select("#najbolje article")


def test_faces_and_chosen_pictures_are_in_the_page_and_the_rest_is_a_link(tmp_path):
    asked = []
    card, = pictures_page(tmp_path, lambda url: asked.append(url) or image(), {"id": 1, "pictures": [0, 2]})
    assert sorted(asked) == ["https://z.hr/0.jpg", "https://z.hr/2.jpg", "https://z.hr/dado.png"]
    assert card.select_one("img.face")["src"].startswith("data:image/webp;base64,") and card.select_one("img.face")["alt"] == ""
    assert card.select_one(".say").text == "Gle ovo:"
    assert [(a["href"][-2:], a.img["src"][:15], a.img["alt"]) for a in card.select(".pics a")] == [("/1", "data:image/webp", "Slika iz objave, dado")] * 2
    assert card.select_one(".more").text == "Još 1 slika na forumu" and card.select_one(".more")["href"].endswith("/comment/1")


def test_pictures_are_fetched_once(tmp_path):
    pictures_page(tmp_path, lambda url: image(), {"id": 1, "pictures": [0]})
    again, = pictures_page(tmp_path, lambda url: pytest.fail(url), {"id": 1, "pictures": [0]})
    assert again.select(".pics img") and again.select("img.face")


def test_a_picture_that_cannot_be_read_becomes_a_link_and_a_face_becomes_a_letter(tmp_path, capsys):
    def broken(url):
        if url.endswith("0.jpg"):
            return b"<html>not a picture"
        raise OSError("down")
    first, second = pictures_page(tmp_path, broken, {"id": 1, "pictures": [0]}, {"id": 2})
    assert not first.select("img") and first.select_one(".more").text == "3 slike na forumu"
    assert first.select_one(".face.letter").text == "D" and first.select_one(".face")["aria-hidden"] == "true"
    assert second.select_one(".say") is None and second.select_one(".more").text == "1 slika na forumu"
    assert "https://z.hr/0.jpg" in capsys.readouterr().err


def test_pictures_are_made_small(tmp_path):
    for kind, size in (("avatar", (88, 88)), ("picture", (900, 450))):
        path = media.saved("https://z.hr/x", kind, tmp_path, lambda url: image())
        assert Image.open(path).size == size and Image.open(path).format == "WEBP"


def test_a_post_can_show_only_its_pictures(tmp_path):
    card, = pictures_page(tmp_path, lambda url: image(), {"id": 1, "text": "", "pictures": [1]})
    assert card.select_one(".say") is None and len(card.select(".pics img")) == 1


def test_forum_links_open_in_a_new_tab_and_page_links_do_not(tmp_path):
    soup = page(tmp_path, analysis={**FULL, **MATCH, **BRIEF})
    for a in soup.select("a"):
        outside = a["href"].startswith("https://")
        assert (a.get("target") == "_blank" and "noopener" in a.get("rel", [])) == outside


def test_a_theme_can_have_a_headline_with_its_forum_name_under_it(tmp_path):
    title = page(tmp_path, analysis=story("themes", title="Leko je sve potvrdio")).select_one("#teme h3")
    assert title.a.text == "Leko je sve potvrdio" and title.a["href"].endswith("/discussion/38/x")
    assert title.small.text == "Transferi, 2 objave"


def test_themes_with_nothing_big_are_one_line_of_links(tmp_path):
    line = page(tmp_path, analysis=BRIEF).select_one("#mirno .quiet")
    assert line.text == "Ništa veliko: Transferi, Shop."
    assert line.a["href"] == "https://www.zonadinamo.com/discussion/38/x"


FEATURED = {"id": 2, "text": "Tekst", "to": {"id": 1, "text": "ide na pripreme."}}


def test_the_featured_post_stands_after_the_lead_and_nothing_says_why(tmp_path):
    soup = page(tmp_path, analysis={**FULL, "featured": FEATURED})
    lead, featured = soup.select("#morate-znati > article")
    assert lead.h3 and featured.select_one(".say").text == "Tekst" and not featured.select("h2, h3")
    assert featured.select_one(".cited").text == "ide na pripreme.dado"
    assert [a["href"][-2:] for a in featured.select("a")] == ["/2", "/1"]
    assert soup.select_one(".dock a span").text == "1"


def test_a_post_can_show_the_line_it_answers_and_who_really_said_it(tmp_path):
    best = [{**FEATURED, "to": {**FEATURED["to"], "by": "Leko"}}]
    card = page(tmp_path, analysis={"best": best}).select_one("#najbolje article")
    assert card.select_one(".cited b").text == "Leko, prenosi dado"
    assert card.select_one(".cited .words").text == "ide na pripreme."  # The marks are drawn by CSS, the words stay as written.
    assert card.select_one(".say").text == "Tekst"


@pytest.mark.parametrize("analysis, named", [
    ({**FULL, "featured": {"id": 999}}, "999"),
    ({**FULL, "featured": {"id": 1, "text": "Leko je rekao"}}, "Leko je rekao"),
    ({**FULL, "featured": {**FEATURED, "to": {"id": 1, "text": "Izmišljeno"}}}, "Izmišljeno"),
    ({"best": [{**FEATURED, "to": {"id": 1, "text": ""}}]}, "Empty quote"),
    ({"featured": {"id": 1}}, "needs a must_know")])
def test_featured_posts_and_answered_lines_are_checked(tmp_path, analysis, named):
    with pytest.raises(ValueError, match=named):
        report.build(write_run(tmp_path, analysis=analysis))


SOURCES = [theme(1, "A", post(1, "dado", "Gle https://www.tportal.hr/clanak-1?id=7&utm_source=fb&fbclid=x\nveliko"), post(2, "fan"))]


def test_an_article_opens_from_the_word_that_names_it(tmp_path):
    a = page(tmp_path, themes=SOURCES, analysis=story("must_know", text="dado prenosi tportal.", articles=[{"text": "tportal", "id": 1}])).select("#morate-znati p a")
    assert [(x.text, x["href"]) for x in a] == [("dado", "https://www.zonadinamo.com/discussion/comment/1"),
                                                ("tportal", "https://www.tportal.hr/clanak-1?id=7")]


@pytest.mark.parametrize("fields, named", [
    ({"posts": [{"id": 1, "pictures": [0]}]}, "no picture 0"),
    ({"articles": [{"text": "pripreme", "id": 2}], "ids": [2]}, "no article"),
    ({"articles": [{"text": "Index", "id": 1}]}, "Index"),
    ({"articles": [{"text": "pripreme", "id": 1}], "ids": [2]}, "not a source")])
def test_pictures_and_articles_must_be_in_the_posts(tmp_path, fields, named):
    with pytest.raises(ValueError, match=named):
        report.build(write_run(tmp_path, themes=SOURCES, analysis=story("must_know", **fields)))
