"""Tests for the public /projects page template."""

import json
import re
from datetime import datetime
from html import unescape
from pathlib import Path
from types import SimpleNamespace

from flask import render_template

ARTICLE_RE = re.compile(r"<article.*?</article>", re.S)


def _template_source(app, name="projects.html"):
    return (Path(app.root_path) / "templates" / name).read_text()


def _macros_source(app):
    return _template_source(app, "project_macros.html")


def _both_template_source(app):
    # Macro definitions live in project_macros.html (round67 split);
    # body call sites and JS stay in projects.html. Tests asserting
    # over the whole template system read both files concatenated.
    return _template_source(app) + _macros_source(app)


def make_project(**overrides):
    defaults = {
        "title": "Alpha Project",
        "description": "Alpha description.",
        "image_url": None,
        "technologies": ["Python"],
        "github_link": "https://github.com/example/alpha",
        "live_demo_link": None,
        "is_featured": False,
        "date_added": datetime(2026, 1, 2),
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def render_projects(
    app,
    projects,
    focus_project=None,
    request_path="/projects",
    essay_count=None,
):
    with app.test_request_context(request_path):
        return render_template(
            "projects.html",
            projects=projects,
            focus_project=focus_project,
            essay_count=essay_count,
        )


def _project_data(html):
    match = re.search(
        r'<script type="application/json" id="project-data">(.*?)</script>', html, re.S
    )
    assert match is not None
    return json.loads(match.group(1))


def _entry(html, slug):
    return next(e for e in _project_data(html) if e["slug"] == slug)


def test_projects_hero_and_stats_render(app):
    projects = [
        make_project(
            title="Alpha",
            technologies=[" Python ", "Flask", "Python"],
            is_featured=True,
        ),
        make_project(title="Beta", technologies=["Flask", " Redis"]),
    ]
    html = render_projects(app, projects)

    assert ">Projects<" in html.replace("\n", "") or "\n\t\t\t\t\t\tProjects\n" in html
    assert (
        "Shipped products and experiments — from a CLI with 2,300+ downloads to a classroom inside Telegram."
        in html
    )
    # Stats drop the technology count; year range comes from date_added years.
    assert "2 projects · 1 featured · 2026" in html
    stats = re.search(r'class="text-sm text-gray-600[^"]*"[^>]*>(.*?)</p>', html, re.S)
    assert stats is not None
    assert "technolog" not in stats.group(1)


def test_stats_year_range_and_pluralization(app):
    projects = [
        make_project(title="Old", date_added=datetime(2023, 5, 1)),
        make_project(title="New", date_added=datetime(2026, 5, 1)),
    ]
    html = render_projects(app, projects)
    assert "2 projects · 2023—2026" in html

    single = render_projects(app, [make_project(title="Only")])
    assert "1 project · 2026" in single


def test_featured_badge_only_on_featured_card(app):
    projects = [
        make_project(title="Featured One", is_featured=True),
        make_project(title="Plain One", is_featured=False),
    ]
    html = render_projects(app, projects)
    articles = ARTICLE_RE.findall(html)

    assert len(articles) == 2
    featured_article = next(a for a in articles if "Featured One" in a)
    plain_article = next(a for a in articles if "Plain One" in a)
    assert "Featured" in featured_article
    assert _entry(html, "featured-one")["featured"] is True
    assert _entry(html, "plain-one")["featured"] is False
    assert "Featured" not in plain_article


def test_first_featured_renders_as_wide_hero_card(app):
    projects = [
        make_project(title="Plain First", is_featured=False),
        make_project(title="Hero Featured", is_featured=True),
        make_project(title="Second Featured", is_featured=True),
    ]
    html = render_projects(app, projects)
    articles = ARTICLE_RE.findall(html)

    hero = next(a for a in articles if "Hero Featured" in a)
    assert "md:col-span-2" in hero
    assert "md:aspect-[21/9]" in hero
    assert "text-3xl md:text-4xl" in hero
    assert "project-desc-wide" in hero
    assert "data-index" not in hero
    # Hero renders first in DOM order (titles also appear in head meta).
    assert "Hero Featured" in articles[0]
    assert "Plain First" in articles[1]
    # Later featured projects stay normal width.
    second = next(a for a in articles if "Second Featured" in a)
    assert "md:col-span-2" not in second
    assert "data-index" not in second


def test_more_techs_expand_button_and_hidden_extras(app):
    many = make_project(
        title="Many Techs",
        technologies=[" Python ", "Flask", " Postgres ", "Docker", "Redis"],
    )
    html = render_projects(app, [many])
    assert "+2 more" in html
    assert 'class="tech-more-btn' in html
    assert 'aria-expanded="false"' in html
    assert html.count('class="tech-extra') == 2
    assert "hidden" in html
    assert 'title="Docker, Redis"' not in html

    few = make_project(title="Few Techs", technologies=["Python", "Flask", "Redis"])
    html_few = render_projects(app, [few])
    assert "tech-more-btn" not in html_few.split('id="project-dialog"')[0]


def test_demo_labels_by_host(app):
    npm = make_project(
        title="NpmTool",
        live_demo_link="https://www.npmjs.com/package/aicom",
    )
    html = render_projects(app, [npm])
    assert "npm package" in html
    assert _entry(html, "npmtool")["demo_label"] == "npm package"

    tg = make_project(
        title="TgBot",
        live_demo_link="https://t.me/porlabot",
    )
    html_tg = render_projects(app, [tg])
    assert "Open in Telegram" in html_tg
    assert _entry(html_tg, "tgbot")["demo_label"] == "Open in Telegram"


def test_github_link_labels(app):
    gh = make_project(title="GhProj", github_link="https://github.com/example/gh")
    html = render_projects(app, [gh])
    assert 'aria-label="GitHub repository for GhProj (opens in new tab)"' in html
    assert _entry(html, "ghproj")["github_label"] == "GitHub"

    other = make_project(title="OtherProj", github_link="https://gitlab.com/example/x")
    html_other = render_projects(app, [other])
    assert 'aria-label="Repository for OtherProj (opens in new tab)"' in html_other
    assert _entry(html_other, "otherproj")["github_label"] == "Repository"


def test_single_project_open_trigger_per_card(app):
    projects = [
        make_project(title="One", image_url="https://example.com/a.png"),
        make_project(title="Two", image_url=None),
    ]
    html = render_projects(app, projects)
    articles = ARTICLE_RE.findall(html)
    assert len(articles) == 2
    for article in articles:
        assert article.count("project-open") == 1
        assert 'aria-haspopup="dialog"' in article
        article_tag = re.search(r"<article[^>]*>", article)
        assert article_tag and "relative" in article_tag.group(0)
        button = re.search(r'<button[^>]*class="([^"]*project-open[^"]*)"', article)
        assert button and "absolute inset-0" in button.group(1)


def test_dialog_structure_and_bugs_fixed(app):
    html = render_projects(app, [make_project()])
    assert "<dialog" in html and 'id="project-dialog"' in html
    assert 'id="project-dialog-prev"' in html
    assert 'id="project-dialog-next"' in html
    assert 'id="project-dialog-nav"' in html
    assert 'id="project-dialog-counter" role="status" aria-live="polite"' in html
    assert "body:has(#project-dialog[open])" in html
    assert "overflow: hidden" in html
    wrap = re.search(r'id="project-dialog-image-wrap"[^>]*class="([^"]+)"', html)
    assert wrap and "aspect-[16/10]" in wrap.group(1)
    dialog_tag = re.search(r'<dialog[^>]*id="project-dialog"[^>]*>', html, re.S)
    assert dialog_tag and "max-h-[calc(100dvh-1.5rem)]" in dialog_tag.group(0)
    assert "overflow-y-auto" in dialog_tag.group(0)
    assert "overflow-hidden" not in dialog_tag.group(0)
    counter = re.search(r'id="project-dialog-counter"[^>]*class="([^"]+)"', html)
    assert counter and "dark:text-gray-400" in counter.group(1)


def test_skip_link_and_main_content_id(app):
    html = render_projects(app, [make_project()])
    assert 'href="#main-content"' in html
    assert 'id="main-content"' in html


def test_background_block_not_rendered_on_projects(app):
    html = render_projects(app, [make_project()])
    # projects.html overrides the shared background block empty (no _bg hero art).
    body = html.split("<body", 1)[1]
    assert "hero-visual" not in body.split("<main")[0]


def test_year_group_headings(app):
    # Lead (hero) card is the first curated project; remaining projects are
    # grouped by year, newest first.
    projects = [
        make_project(title="Lead2024", date_added=datetime(2024, 3, 1)),
        make_project(title="Mid2026", date_added=datetime(2026, 3, 1)),
        make_project(title="Old2025", date_added=datetime(2025, 3, 1)),
    ]
    html = render_projects(app, projects)
    assert ">2026<" in html
    assert ">2025<" in html
    assert "Recent work" not in html
    body = html.split('id="main-content"', 1)[1]
    assert body.index("Lead2024") < body.index("Mid2026") < body.index("Old2025")


def test_dialog_cta_and_links_present(app):
    project = make_project(
        title="Linked",
        github_link="https://github.com/example/linked",
        live_demo_link="https://example.com/linked",
    )
    html = render_projects(app, [project])

    assert "<dialog" in html and 'id="project-dialog"' in html
    assert 'id="project-dialog-prev"' in html
    assert 'id="project-dialog-next"' in html
    assert "Have an idea that needs building?" in html
    assert "I take on freelance builds — web apps, bots, and developer tools." in html
    assert 'href="mailto:contact@ollayor.uz"' in html
    assert "Start a project" in html
    assert 'href="https://github.com/example/linked"' in html
    assert 'href="https://example.com/linked"' in html
    assert 'rel="noopener noreferrer"' in html


def test_no_old_modal_or_inline_click_handlers(app):
    html = render_projects(app, [make_project(image_url="https://example.com/x.png")])

    assert "openModal" not in html
    assert "imageModal" not in html
    assert "onclick" not in html


def test_malicious_title_is_escaped(app):
    nasty_title = 'Bad "quoted" <script>alert(1)</script>'
    html = render_projects(app, [make_project(title=nasty_title)])

    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
    # Dialog data is written with textContent, never innerHTML.
    assert "innerHTML" not in html


def test_image_and_no_image_cards_both_render(app):
    projects = [
        make_project(title="With Image", image_url="https://example.com/a.png"),
        make_project(title="Without Image", image_url=None),
        make_project(title="Second Image", image_url="https://example.com/b.png"),
    ]
    html = render_projects(app, projects)

    articles = ARTICLE_RE.findall(html)
    assert len(articles) == 3
    assert "https://example.com/a.png" in html
    # Only the first card image loads eagerly (the base template emits its own).
    assert sum(a.count("fetchpriority") for a in articles) == 1
    assert "Without Image" in html


def test_empty_projects_shows_message_without_cta(app):
    html = render_projects(app, [])

    assert "No projects found." in html
    assert "Have an idea that needs building?" not in html
    assert "mailto:contact@ollayor.uz" not in html


def test_no_featured_first_project_is_hero(app):
    projects = [
        make_project(title="First Curated", is_featured=False),
        make_project(title="Second Curated", is_featured=False),
    ]
    html = render_projects(app, projects)
    articles = ARTICLE_RE.findall(html)
    assert len(articles) == 2
    first = next(a for a in articles if "First Curated" in a)
    assert "md:col-span-2" in first
    assert html.index("First Curated") < html.index("Second Curated")


def test_single_year_recent_work_heading(app):
    projects = [
        make_project(
            title="Hero2026", is_featured=True, date_added=datetime(2026, 3, 1)
        ),
        make_project(title="Second2026", date_added=datetime(2026, 6, 1)),
        make_project(title="UndatedOne", date_added=None),
    ]
    html = render_projects(app, projects)
    assert "Recent work" in html
    assert ">2026<" not in html
    body = html.split('id="main-content"', 1)[1]
    assert (
        body.index("Recent work") < body.index("Second2026") < body.index("UndatedOne")
    )


def test_all_undated_one_grid_no_heading(app):
    projects = [
        make_project(title="UndatedHero", date_added=None),
        make_project(title="UndatedSecond", date_added=None),
    ]
    html = render_projects(app, projects)
    assert "Recent work" not in html
    assert ">202" not in html
    assert html.index("UndatedHero") < html.index("UndatedSecond")


def test_project_data_json_maps_fixture_project(app):
    project = make_project(
        title="Mapped",
        description="Mapped description.",
        technologies=[" Python ", " Flask"],
        github_link="https://github.com/example/mapped",
        live_demo_link="https://www.npmjs.com/package/mapped",
    )
    html = render_projects(app, [project])
    entry = _entry(html, "mapped")
    assert entry["title"] == "Mapped"
    assert entry["description"] == "Mapped description."
    assert entry["techs"] == ["Python", "Flask"]
    assert entry["demo"] == "https://www.npmjs.com/package/mapped"
    assert entry["demo_label"] == "npm package"
    assert entry["github"] == "https://github.com/example/mapped"


def test_project_from_row_aliases_technologies():
    from projects import Project

    row = (
        1,
        "T",
        "D",
        None,
        " typescript , postgreSQL, ,golang,STUN/TURN,Telegram Bot API,unknown-thing,TypeScript",
        None,
        None,
        datetime(2026, 1, 2),
        True,
        False,
        0,
    )
    project = Project._from_row(row)
    assert project.technologies == [
        "TypeScript",
        "PostgreSQL",
        "Go",
        "STUN/TURN",
        "Telegram Bot API",
        "unknown-thing",
        "TypeScript",
    ]


def test_json_ld_collection_page_parses(app):
    projects = [
        make_project(
            title="AlphaProj",
            description="Alpha desc.",
            live_demo_link="https://example.com/alpha",
            github_link="https://github.com/example/alpha",
        ),
        make_project(
            title="BetaProj",
            description="Beta desc.",
            live_demo_link=None,
            github_link="https://github.com/example/beta",
        ),
    ]
    html = render_projects(app, projects)
    scripts = re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', html, re.S
    )
    parsed = [json.loads(s) for s in scripts]
    collections = [p for p in parsed if p.get("@type") == "CollectionPage"]
    assert len(collections) == 1
    main_entity = collections[0]["mainEntity"]
    assert main_entity["@type"] == "ItemList"
    assert main_entity["numberOfItems"] == 2
    items = main_entity["itemListElement"]
    assert [i["name"] for i in items] == ["AlphaProj", "BetaProj"]
    assert [i["position"] for i in items] == [1, 2]
    assert items[0]["url"].endswith("/projects/alphaproj")
    assert items[1]["url"].endswith("/projects/betaproj")
    assert items[0]["url"].startswith("https://ollayor.uz/projects/")
    assert items[1]["url"].startswith("https://ollayor.uz/projects/")
    assert "AlphaProj, BetaProj" in html


def test_og_image_and_hero_variant_for_local_cover(app):
    projects = [
        make_project(
            title="CoverHero",
            image_url="/static/projects/aicom.webp",
            is_featured=True,
        ),
        make_project(title="PlainSecond", image_url=None),
    ]
    html = render_projects(app, projects)
    og = re.search(r'<meta property="og:image" content="([^"]+)"', html)
    assert og and "/static/projects/aicom.webp" in og.group(1)
    assert "?v=" in og.group(1)
    articles = ARTICLE_RE.findall(html)
    hero = next(a for a in articles if "CoverHero" in a)
    assert "/static/projects/aicom-hero.webp" in hero
    assert "/static/projects/aicom-md.webp?v=" in _entry(html, "coverhero")["image"]


def test_hero_local_cover_uses_picture_source_media(app):
    projects = [
        make_project(
            title="PicHero",
            image_url="/static/projects/aicom.webp",
            is_featured=True,
        ),
        make_project(title="PlainSecond", image_url=None),
    ]
    html = render_projects(app, projects)
    articles = ARTICLE_RE.findall(html)
    hero = next(a for a in articles if "PicHero" in a)
    assert "<picture>" in hero
    source = re.search(r"<source[^>]*>", hero)
    assert source and 'media="(min-width: 768px)"' in source.group(0)
    assert "/static/projects/aicom-hero-md.webp?v=" in source.group(0)
    assert " 896w," in source.group(0)
    assert "/static/projects/aicom-hero.webp?v=" in source.group(0)
    assert " 1600w" in source.group(0)
    assert 'sizes="(max-width: 767px) 100vw, 896px"' in source.group(0)
    # img fallback is the standard variant with xs/sm/md srcset candidates.
    for candidate in ("aicom-xs", "aicom-sm", "aicom-md"):
        assert f"/static/projects/{candidate}.webp?v=" in hero
    assert "/static/projects/aicom.webp?v=" in hero


def test_og_dims_and_alt_for_local_cover(app):
    projects = [
        make_project(
            title="OgCoverTitle",
            image_url="/static/projects/porla.webp",
            is_featured=True,
        ),
    ]
    html = render_projects(app, projects)
    assert '<meta property="og:image:width" content="1600" />' in html
    assert '<meta property="og:image:height" content="1000" />' in html
    alt = re.search(r'property="og:image:alt"[^>]*content="([^"]+)"', html, re.S)
    assert alt and "OgCoverTitle project cover" in alt.group(1)
    twitter_alt = re.search(
        r'name="twitter:image:alt"[^>]*content="([^"]+)"', html, re.S
    )
    assert twitter_alt and twitter_alt.group(1) == alt.group(1)


def test_seeded_tech_aliases_render_canonical_chips(app):
    from projects import Project

    row = (
        7,
        "Seeded",
        "Seeded description.",
        None,
        "typescript,postgres,django,cloudflare workers,gemini api,openrouter",
        None,
        None,
        datetime(2026, 1, 2),
        True,
        False,
        0,
    )
    project = Project._from_row(row)
    html = render_projects(app, [project])
    articles = ARTICLE_RE.findall(html)
    assert len(articles) == 1
    chips = [
        text.strip()
        for text in re.findall(
            r'<span[^>]*class="[^"]*rounded-md[^"]*"[^>]*>\s*([^<]+?)\s*</span>',
            articles[0],
            re.S,
        )
    ]
    for canonical in (
        "TypeScript",
        "PostgreSQL",
        "Django",
        "Cloudflare Workers",
        "Gemini API",
        "OpenRouter",
    ):
        assert canonical in chips
    for raw in (
        "typescript",
        "postgres",
        "django",
        "cloudflare workers",
        "gemini api",
        "openrouter",
    ):
        assert raw not in chips


def test_details_cue_touch_visible_classes(app):
    html = render_projects(app, [make_project(title="CueProj")])
    cue = re.search(r'<span class="([^"]*ml-auto[^"]*)"[^>]*>Details', html)
    assert cue
    classes = cue.group(1)
    assert "opacity-100" in classes
    assert "md:opacity-0" in classes
    assert "md:group-hover:opacity-100" in classes
    assert "group-focus-within:opacity-100" in classes


def test_live_status_pill_and_x_demo_absent(app):
    live = make_project(
        title="LiveProj",
        live_demo_link="https://example.com/app",
        github_link="https://github.com/example/live",
    )
    html = render_projects(app, [live])
    article = ARTICLE_RE.findall(html)[0]
    assert "bg-emerald-500 rounded-full w-2 h-2" in article
    assert "Live</span" in article
    assert "Open source" not in article

    x_demo = make_project(
        title="XProj",
        live_demo_link="https://x.com/example/status/1",
        github_link="https://github.com/example/x",
    )
    html_x = render_projects(app, [x_demo])
    article_x = ARTICLE_RE.findall(html_x)[0]
    assert "bg-emerald-500" not in article_x
    assert "Live</span" not in article_x
    assert "Open source" in article_x


def test_local_cover_sm_srcset(app):
    projects = [
        make_project(title="HeroFirst", is_featured=True, image_url=None),
        make_project(
            title="SmCard",
            image_url="/static/projects/aicom.webp",
            date_added=datetime(2026, 3, 1),
        ),
    ]
    html = render_projects(app, projects)
    articles = ARTICLE_RE.findall(html)
    card = next(a for a in articles if "SmCard" in a)
    for candidate in ("aicom-xs", "aicom-sm", "aicom-md"):
        assert f"/static/projects/{candidate}.webp?v=" in card
    assert "/static/projects/aicom.webp?v=" in card
    assert 'sizes="(max-width: 767px) 100vw, (max-width: 1023px) 50vw, 448px"' in card
    # Non-wide local cover: picture wrapper, no hero source, one img.
    assert "<picture>" in card
    assert "<source" not in card
    assert card.count("<img") == 1
    # Date line renders on non-hero cards too.
    assert "Shipped Mar 2026" in card
    # Single-year heading carries the non-hero project count ("more"
    # because the hero card sits above the grid).
    assert "Recent work" in html
    assert "1 more project" in html


def test_dialog_close_and_theme_toggle_targets(app):
    html = render_projects(app, [make_project()])
    close = re.search(r'id="project-dialog-close"[^>]*class="([^"]+)"', html, re.S)
    assert close and "h-11 w-11" in close.group(1)
    toggle = re.search(r'id="theme-toggle"[^>]*class="([^"]+)"', html, re.S)
    assert toggle and "w-11 h-11" in toggle.group(1)
    assert "min-h-11" in toggle.group(1)
    assert "min-w-11" in toggle.group(1)


def test_status_pill_per_demo_host(app):
    def render_article(**overrides):
        html = render_projects(app, [make_project(**overrides)])
        return ARTICLE_RE.findall(html)[0]

    npm = render_article(
        title="NpmPill",
        live_demo_link="https://www.npmjs.com/package/tool",
        github_link="https://github.com/example/tool",
    )
    # npm demos get no live pill; with a GitHub link they fall through
    # to the "Open source" pill.
    assert "bg-emerald-500" not in npm
    assert "On npm" not in npm
    assert "Open source" in npm

    tg = render_article(
        title="TgPill", live_demo_link="https://t.me/somebot", github_link=None
    )
    assert "bg-emerald-500" in tg
    assert "Live bot</span" in tg

    subdomain = render_article(
        title="SubPill", live_demo_link="https://blog.ollayor.uz/post", github_link=None
    )
    assert "Live</span" in subdomain

    other = render_article(
        title="OtherPill", live_demo_link="https://example.com/app", github_link=None
    )
    assert "Live</span" in other

    x_no_github = render_article(
        title="XNoGh",
        live_demo_link="https://x.com/example/status/1",
        github_link=None,
    )
    assert "bg-emerald-500" not in x_no_github
    assert "Open source" not in x_no_github


def test_hero_variant_guard_missing_local_file(app):
    projects = [
        make_project(
            title="MissingHero",
            image_url="/static/projects/does-not-exist.webp",
            is_featured=True,
        ),
        make_project(title="PlainSecond", image_url=None),
    ]
    html = render_projects(app, projects)
    articles = ARTICLE_RE.findall(html)
    hero = next(a for a in articles if "MissingHero" in a)
    assert "<source" not in hero
    assert "-hero.webp" not in hero
    # static_versioned adds no ?v= for files that do not exist.
    assert (
        _entry(html, "missinghero")["image"]
        == "/static/projects/does-not-exist-md.webp"
    )
    assert "does-not-exist.webp?v=" not in hero
    # cover_srcset omits unparseable candidates; std unparseable -> ''
    # and the single img omits srcset/sizes attrs entirely.
    assert 'srcset=""' not in hero
    hero_img = re.search(r"<img[^>]*>", hero, re.S)
    assert hero_img is not None and "srcset=" not in hero_img.group(0)
    assert "does-not-exist-xs.webp?v=" not in hero
    assert "does-not-exist-sm.webp?v=" not in hero
    assert "does-not-exist-md.webp?v=" not in hero
    # Local covers always render one picture with one img.
    assert "<picture>" in hero
    assert hero.count("<img") == 1


def test_hero_variant_guard_real_file_has_source(app):
    projects = [
        make_project(
            title="RealHero",
            image_url="/static/projects/aicom.webp",
            is_featured=True,
        ),
    ]
    html = render_projects(app, projects)
    hero = ARTICLE_RE.findall(html)[0]
    assert "<source" in hero
    assert "/static/projects/aicom-hero-md.webp?v=" in hero
    assert " 896w" in hero
    assert "/static/projects/aicom-hero.webp?v=" in hero
    assert " 1600w" in hero


def test_title_icon_arrow_and_chip_pointer_events(app):
    project = make_project(
        title="CueArrow",
        technologies=["Python", "Flask", "Redis", "Docker"],
    )
    html = render_projects(app, [project])
    article = ARTICLE_RE.findall(html)[0]
    # Arrow-right glyph (horizontal line) in the title, slides right on hover.
    assert '<line x1="5" y1="12" x2="19" y2="12"></line>' in article
    assert "group-hover:translate-x-0.5" in article
    assert "group-hover:-translate-y-0.5" not in article
    chips = re.search(r'<div class="([^"]*flex flex-wrap gap-2 mt-3[^"]*)"', article)
    assert chips and "pointer-events-none" in chips.group(1)
    more = re.search(r'class="([^"]*tech-more-btn[^"]*)"', article)
    assert more and "pointer-events-auto" in more.group(1)


def test_aiogram_alias_lowercase_chip(app):
    from projects import Project

    row = (
        9,
        "BotProj",
        "Bot description.",
        None,
        "aiogram, Python",
        None,
        None,
        datetime(2026, 1, 2),
        True,
        False,
        0,
    )
    project = Project._from_row(row)
    assert project.technologies == ["aiogram", "Python"]
    html = render_projects(app, [project])
    article = ARTICLE_RE.findall(html)[0]
    assert "aiogram" in article
    assert "Aiogram" not in article


def test_data_slug_attributes_no_auto_open_hook(app):
    projects = [
        make_project(title="xCall Pro!", is_featured=True),
        make_project(title="Alpha Project"),
    ]
    html = render_projects(app, projects)
    assert 'data-slug="xcall-pro"' in html
    assert 'data-slug="alpha-project"' in html
    assert "data-initial-slug" not in html

    html_detail = render_projects(app, projects)
    assert "data-initial-slug" not in html_detail


def test_description_outside_open_overlay(app):
    # The stretched .project-open button covers only image+title (top wrapper);
    # description/date/tech rows below stay selectable (no overlay over them).
    project = make_project(
        title="Selectable",
        description="Selectable description text.",
        image_url="/static/projects/aicom.webp",
    )
    html = render_projects(app, [project])
    article = ARTICLE_RE.findall(html)[0]
    assert article.count("project-open") == 1
    button = re.search(r'<button[^>]*class="([^"]*project-open[^"]*)"', article)
    assert button and "absolute inset-0" in button.group(1)
    # Order: title row, then the open button, then the description paragraph.
    # (The description also appears earlier in data-description; use the
    # paragraph element position, not the raw text position.)
    desc_para = re.search(r'class="project-desc', article)
    assert desc_para is not None
    heading = re.search(r"<h[23][\s>]", article)
    assert heading is not None
    assert heading.start() < article.index("project-open")
    assert article.index("project-open") < desc_para.start()
    assert "Selectable description text." in article[desc_para.start() :]


def test_focus_project_identity_meta_and_graph_ld(app):
    focus = make_project(
        title="Alpha Project",
        description="Alpha makes things fast. It also does more.",
        image_url="/static/projects/aicom.webp",
        is_featured=True,
    )
    other = make_project(title="Beta Project", image_url="/static/projects/porla.webp")
    html = render_projects(
        app,
        [other, focus],
        focus_project=focus,
        request_path="/projects/alpha-project",
    )
    # Per-slug identity: title is "<title> — <first sentence> · Ollayor",
    # description and og:image come from the focus project, not the first.
    assert "<title>Alpha Project — Alpha makes things fast · Ollayor</title>" in html
    assert (
        '<meta name="description" content="Alpha makes things fast. '
        'It also does more." />' in html
    )
    assert (
        '<meta property="og:title" content="Alpha Project — '
        'Alpha makes things fast · Ollayor" />' in html
    )
    og = re.search(r'<meta property="og:image" content="([^"]+)"', html)
    assert og and "/static/projects/aicom.webp?v=" in og.group(1)
    assert og.group(1).startswith("https://ollayor.uz/static/projects/")
    assert "/static/projects/porla.webp" not in og.group(1)
    assert '<meta property="og:image:width" content="1600" />' in html

    # Slug routes emit one @graph script and no CollectionPage node. Alpha is
    # not in project_details, so title/description keep the fallback logic.
    scripts = re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', html, re.S
    )
    assert len(scripts) == 1
    parsed = json.loads(scripts[0])
    assert "CollectionPage" not in html
    graph = parsed["@graph"]
    assert [node["@type"] for node in graph] == ["WebPage", "SoftwareApplication"]
    assert graph[0]["name"] == "Alpha Project — Alpha makes things fast · Ollayor"
    assert graph[0]["url"] == "https://ollayor.uz/projects/alpha-project"
    app_ld = graph[1]
    assert app_ld["name"] == "Alpha Project"
    assert app_ld["description"] == "Alpha makes things fast. It also does more."
    assert app_ld["url"].endswith("/projects/alpha-project")
    assert app_ld["url"].startswith("https://ollayor.uz/projects/")
    assert app_ld["applicationCategory"] == "DeveloperApplication"
    assert app_ld["operatingSystem"] == "Web"
    assert app_ld["author"]["@type"] == "Person"
    assert app_ld["author"]["url"] == "https://ollayor.uz/"

    # Without a focus project the index identity is unchanged.
    plain = render_projects(app, [other, focus])
    assert "<title>Projects - Ollayor Maxammadnabiyev</title>" in plain
    assert "SoftwareApplication" not in plain


def test_sitemap_contains_project_slug_urls(app):
    from sitemap_generator import generate_sitemap

    titles = ["Alpha Project", "Beta Tool", "Gamma Bot", "Delta Lab", "Epsilon-X!"]
    projects = [make_project(title=t) for t in titles]
    with app.test_request_context("/"):
        pages = generate_sitemap(app, articles=[], projects=projects)
    urls = [p["url"] for p in pages]
    for slug in (
        "alpha-project",
        "beta-tool",
        "gamma-bot",
        "delta-lab",
        "epsilon-x",
    ):
        assert any(u.endswith(f"/projects/{slug}") for u in urls)
    project_urls = [u for u in urls if "/projects/" in u]
    assert len(project_urls) == 5


def test_local_cover_urls_are_cache_busted(app):
    projects = [
        make_project(
            title="CoverHero",
            image_url="/static/projects/aicom.webp",
            is_featured=True,
        ),
        make_project(title="PlainSecond", image_url=None),
    ]
    html = render_projects(app, projects)
    hero = ARTICLE_RE.findall(html)[0]
    # src, picture source, srcset candidates and data-image all carry ?v=.
    assert re.search(r'src="[^"]*aicom\.webp\?v=', hero)
    source = re.search(r"<source[^>]*>", hero)
    assert source
    assert "aicom-hero-md.webp?v=" in source.group(0)
    assert "aicom-hero.webp?v=" in source.group(0)
    for candidate in ("aicom-xs", "aicom-sm", "aicom-md"):
        assert f"{candidate}.webp?v=" in hero
    assert re.search(r"aicom-md\.webp\?v=", _entry(html, "coverhero")["image"])
    # Hero cover preloads (desktop hero ladder + mobile std ladder).
    head = html.split("<body", 1)[0]
    assert 'rel="preload" as="image"' in head
    assert 'media="(min-width: 768px)"' in head
    assert "aicom-hero-md.webp?v=" in head
    assert 'media="(max-width: 767px)"' in head
    assert "aicom-xs.webp?v=" in head

    # Non-local covers are passed through untouched.
    external = render_projects(
        app, [make_project(title="Ext", image_url="https://example.com/a.png")]
    )
    article = ARTICLE_RE.findall(external)[0]
    assert 'src="https://example.com/a.png"' in article
    assert _entry(external, "ext")["image"] == "https://example.com/a.png"


def test_hero_title_is_h2_normal_title_is_h3(app):
    projects = [
        make_project(title="HeroTitle", is_featured=True),
        make_project(title="NormalTitle", date_added=datetime(2026, 6, 1)),
    ]
    html = render_projects(app, projects)
    articles = ARTICLE_RE.findall(html)
    hero = next(a for a in articles if "HeroTitle" in a)
    normal = next(a for a in articles if "NormalTitle" in a)
    assert re.search(r"<h2[\s>]", hero)
    assert not re.search(r"<h3[\s>]", hero)
    assert re.search(r"<h3[\s>]", normal)
    assert not re.search(r"<h2[\s>]", normal)


def test_npm_pill_falls_through_to_open_source(app):
    with_github = render_projects(
        app,
        [
            make_project(
                title="NpmTool",
                live_demo_link="https://www.npmjs.com/package/tool",
                github_link="https://github.com/example/tool",
            )
        ],
    )
    article = ARTICLE_RE.findall(with_github)[0]
    assert "On npm" not in article
    assert "bg-emerald-500" not in article
    assert "Open source" in article
    # The demo link label itself stays "npm package".
    assert _entry(with_github, "npmtool")["demo_label"] == "npm package"

    without_github = render_projects(
        app,
        [
            make_project(
                title="NpmOnly",
                live_demo_link="https://www.npmjs.com/package/tool",
                github_link=None,
            )
        ],
    )
    article_only = ARTICLE_RE.findall(without_github)[0]
    assert "On npm" not in article_only
    assert "bg-emerald-500" not in article_only
    assert "Open source" not in article_only


def test_jetbrains_mono_fonts_are_subsetted(app):
    fonts_dir = Path(app.root_path) / "static" / "fonts"
    for name in ("jetbrains-mono-400.woff2", "jetbrains-mono-700.woff2"):
        font_path = fonts_dir / name
        assert font_path.is_file(), f"missing {name}"
        assert font_path.stat().st_size < 65536, name
    # Newsreader 600 stays: books.html renders serif headings at
    # font-semibold (600), e.g. book titles.
    assert (fonts_dir / "newsreader-600.woff2").is_file()


def test_focus_detail_merged_into_hero_known_slug(app):
    focus = make_project(
        title="aicom",
        description="DB description that detail copy replaces.",
        image_url="/static/projects/aicom.webp",
        technologies=["Python", "PostgreSQL", "Redis", "Docker"],
        github_link="https://github.com/example/aicom",
        live_demo_link="https://www.npmjs.com/package/aicom",
        is_featured=True,
    )
    other = make_project(title="Beta Project")
    html = render_projects(
        app,
        [focus, other],
        focus_project=focus,
        request_path="/projects/aicom",
    )
    assert "<title>aicom — automated commit messages · Ollayor</title>" in html
    assert "Commit messages without thinking about them." in html
    assert ">Project detail<" not in html

    section = _focus_section(html)
    assert re.search(r"<h1[^>]*>\s*aicom\s*</h1>", section, re.S)
    assert (
        "For developers who commit many times a day and keep breaking flow to write messages."
        in section
    )
    # All stack chips render in the focus block, not just the card's first 3.
    for tech in ("Python", "PostgreSQL", "Redis", "Docker"):
        assert tech in section
    assert "2,300+" in section and "downloads on npm" in section
    assert (
        "Commits land with a consistent message, even on a Friday-afternoon diff."
        in section
    )
    assert 'href="https://github.com/example/aicom"' in section
    assert 'aria-label="npm package for aicom (opens in new tab)"' in section
    # Focus cover figure sits in the top (hero) section and always loads
    # eager at high priority (detail LCP), hero or not.
    figure_img = re.search(
        r'<img[^>]*alt="Diagram of a staged diff becoming a conventional commit message"[^>]*>',
        section,
        re.S,
    )
    assert figure_img is not None
    assert 'loading="eager"' in figure_img.group(0)
    assert 'fetchpriority="high"' in figure_img.group(0)
    assert 'width="1600"' in figure_img.group(0)
    assert 'height="1000"' in figure_img.group(0)
    for candidate in ("aicom-xs", "aicom-sm", "aicom-md"):
        assert f"/static/projects/{candidate}.webp?v=" in figure_img.group(0)
    assert "/static/projects/aicom.webp?v=" in figure_img.group(0)

    scripts = re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', html, re.S
    )
    assert len(scripts) == 1
    graph = json.loads(scripts[0])["@graph"]
    assert [node["@type"] for node in graph] == ["WebPage", "SoftwareApplication"]
    assert graph[0]["name"] == "aicom — automated commit messages · Ollayor"
    assert graph[0]["url"] == "https://ollayor.uz/projects/aicom"
    assert graph[1]["name"] == "aicom"
    assert graph[1]["description"] == (
        "Commit messages without thinking about them. "
        "For developers who commit many times a day and keep breaking flow to write messages."
    )
    assert "CollectionPage" not in html

    # Index render of the same projects: no focus block, CollectionPage only.
    plain = render_projects(app, [focus, other])
    assert ">Project detail<" not in plain
    assert "<title>Projects - Ollayor Maxammadnabiyev</title>" in plain
    assert "SoftwareApplication" not in plain
    plain_scripts = re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', plain, re.S
    )
    plain_parsed = [json.loads(s) for s in plain_scripts]
    assert [p.get("@type") for p in plain_parsed] == ["CollectionPage"]


def test_focus_block_qblog_uses_essay_count(app):
    focus = make_project(
        title="qblog",
        description="DB description.",
        image_url="/static/projects/qblog.webp",
        technologies=["Flask", "Python"],
        github_link="https://github.com/example/qblog",
        live_demo_link="https://ollayor.uz",
    )
    html = render_projects(
        app,
        [focus],
        focus_project=focus,
        request_path="/projects/qblog",
        essay_count=13,
    )
    assert "qblog — blog &amp; projects · Ollayor" in html
    assert "This website — blog, projects, and notes in one place." in html
    # Outcome is the count-free sentence; the live count stays in the
    # stat tile (value + label in separate elements).
    outcome_sentence = "From draft to published in one push, with nothing else to tend."
    assert outcome_sentence in html
    assert "13 essays published so far" not in html

    fallback = render_projects(
        app,
        [focus],
        focus_project=focus,
        request_path="/projects/qblog",
    )
    assert outcome_sentence in fallback


def test_project_data_why_known_unknown_and_dialog_element(app):
    known = make_project(title="aicom", image_url="/static/projects/aicom.webp")
    unknown = make_project(title="Alpha Project")
    html = render_projects(app, [known, unknown])
    assert _entry(html, "aicom")["why"] == (
        "For developers who commit many times a day and keep breaking flow to write messages."
    )
    assert _entry(html, "alpha-project")["why"] == ""
    assert 'id="project-dialog-why"' in html
    assert "dialogWhy.textContent = data.why" in html


def test_focus_og_versioned_and_preload_media_pair(app):
    hero = make_project(
        title="aicom",
        image_url="/static/projects/aicom.webp",
        is_featured=True,
    )
    focus = make_project(
        title="xCall",
        description="DB description.",
        image_url="/static/projects/xcall.webp",
        technologies=["WebRTC"],
    )
    html = render_projects(
        app,
        [hero, focus],
        focus_project=focus,
        request_path="/projects/xcall",
    )
    og = re.search(r'<meta property="og:image" content="([^"]+)"', html)
    assert og and "xcall.webp?v=" in og.group(1)
    assert og.group(1).startswith("https://ollayor.uz/static/projects/xcall.webp")

    head = html.split("<body", 1)[0]
    preloads = re.findall(r'<link rel="preload" as="image"[^>]*>', head)
    joined = " ".join(preloads)
    # Slug routes preload the focus figure with a media-scoped pair
    # mirroring its srcset: desktop sm/md/std at 672px, mobile xs..std.
    assert len(preloads) == 2
    desktop, mobile = preloads
    assert 'media="(min-width: 768px)"' in desktop
    assert 'fetchpriority="high"' in desktop
    assert 'imagesizes="672px"' in desktop
    assert "/static/projects/xcall-sm.webp?v=" in desktop
    assert " 828w," in desktop
    assert "/static/projects/xcall-md.webp?v=" in desktop
    assert " 1024w," in desktop
    assert "/static/projects/xcall.webp?v=" in desktop
    assert " 1600w" in desktop
    assert 'href="/static/projects/xcall-md.webp?v=' in desktop
    assert 'media="(max-width: 767px)"' in mobile
    assert 'imagesizes="100vw"' in mobile
    assert "/static/projects/xcall-xs.webp?v=" in mobile
    assert " 448w," in mobile
    assert "/static/projects/xcall-sm.webp?v=" in mobile
    assert "/static/projects/xcall-md.webp?v=" in mobile
    assert "/static/projects/xcall.webp?v=" in mobile
    assert 'href="/static/projects/xcall-xs.webp?v=' in mobile
    assert "aicom" not in joined
    assert "-hero" not in joined
    # Focus is excluded from the grid; the preloaded candidates are used
    # by the focus figure srcset instead of a card data-image.
    assert 'data-slug="xcall"' not in html
    figure_img = re.search(
        r'<img[^>]*alt="Illustration of an xCall call screen with two participant tiles labelled YOU and STRANGER, microphone and camera toggle shapes, and Next and Stop controls"[^>]*>',
        html,
        re.S,
    )
    assert figure_img is not None
    assert "/static/projects/xcall-md.webp?v=" in figure_img.group(0)


def test_history_js_navigate_structure_light(app):
    # Source-structure asserts only: browser history behavior itself needs a
    # real browser, which this suite does not drive.
    html = render_projects(app, [make_project(title="One"), make_project(title="Two")])
    nav = re.search(
        r"function navigateToProject\(index, source\) \{(.*?)function renderProject",
        html,
        re.S,
    )
    assert nav is not None
    body = nav.group(1)
    assert "var wasOpen = dialog.open || source === 'nav';" in body
    assert (
        "history.pushState({ dialog: slug, depth: sessionDepth + 1 }, '', slugUrl)"
        in body
    )
    assert "history.pushState({ dialog: slug, depth: 1 }, '', slugUrl)" in body
    assert "sessionDepth = sessionDepth + 1;" in body
    assert "sessionDepth = 1;" in body
    assert "replaceState" not in body
    assert html.count("history.pushState") == 2
    # Depth model only: no ownsEntry variable or owns state field.
    assert "ownsEntry" not in html
    assert "owns:" not in html
    assert "state.owns" not in html
    assert "var sessionDepth = 0;" in html
    assert "var exiting = false;" in html
    # Deep-link entry slug captured once at init for close consistency.
    assert "var initialMatch = location.pathname.match(/^\\/projects\\/(.+)$/);" in html
    assert "var initialSlug = initialMatch ? initialMatch[1] : '';" in html
    # Close: unsuppressed close exits the whole session depth in one go;
    # with no session pushes (deep-link entry) it converts to /projects,
    # unless the current slug is the initial deep-link slug.
    close = re.search(
        r"addEventListener\('close'.*?(?=window\.addEventListener\('popstate')",
        html,
        re.S,
    )
    assert close is not None
    assert "suppressClose = false;" in close.group(0)
    assert "if (sessionDepth > 0)" in close.group(0)
    assert "var steps = -sessionDepth;" in close.group(0)
    assert "sessionDepth = 0;" in close.group(0)
    assert "exiting = true;" in close.group(0)
    assert "history.go(steps);" in close.group(0)
    assert "history.back()" not in close.group(0)
    assert "var closeSlug = closeMatch ? closeMatch[1] : '';" in close.group(0)
    assert "if (closeSlug && closeSlug !== initialSlug)" in close.group(0)
    assert "history.replaceState({}, '', '/projects')" in close.group(0)
    assert close.group(0).index("closeSlug !== initialSlug") < close.group(0).index(
        "history.replaceState({}, '', '/projects')"
    )
    # Popstate: exiting lands stay closed (converting a deep-link entry
    # to /projects, unless the landed slug is the initial slug); a matched
    # slug reopens with depth from state.
    pop = re.search(r"addEventListener\('popstate'.*?(?=Scroll reveal)", html, re.S)
    assert pop is not None
    assert "history.state?.depth || 0" in pop.group(0)
    assert "if (exiting)" in pop.group(0)
    assert "exiting = false;" in pop.group(0)
    assert "if (initialSlug && slug === initialSlug)" in pop.group(0)
    assert pop.group(0).index("slug === initialSlug") < pop.group(0).index(
        "history.replaceState({}, '', '/projects')"
    )
    assert "!history.state?.dialog" in pop.group(0)
    assert "history.replaceState({}, '', '/projects')" in pop.group(0)
    assert "sessionDepth = d;" in pop.group(0)
    assert "sessionDepth = 0;" in pop.group(0)
    assert "suppressClose = true;" in pop.group(0)
    # Arrow-key navigation skips only text-entry targets inside the dialog;
    # buttons and links no longer block it.
    assert (
        "if (event.target.closest && "
        "event.target.closest('input, textarea, select, [contenteditable]')) return;"
        in html
    )
    assert "a, button, input, textarea, select" not in html
    # Shortcuts live on the prev/next buttons, not the dialog element.
    dialog_tag = re.search(r"<dialog[^>]*>", html, re.S)
    assert dialog_tag is not None
    assert "aria-keyshortcuts" not in dialog_tag.group(0)
    prev_tag = re.search(r'<button[^>]*id="project-dialog-prev"[^>]*>', html, re.S)
    next_tag = re.search(r'<button[^>]*id="project-dialog-next"[^>]*>', html, re.S)
    assert prev_tag is not None and 'aria-keyshortcuts="ArrowLeft"' in prev_tag.group(0)
    assert next_tag is not None and 'aria-keyshortcuts="ArrowRight"' in next_tag.group(
        0
    )
    arrow_guard_at = html.index("event.target.closest('input, textarea")
    assert arrow_guard_at < html.index("if (event.key === 'ArrowRight')")
    # Title links are intercepted and navigated as closed-source opens.
    # Modified/non-primary clicks keep native behavior (guard first);
    # keyboard activation (detail 0, Enter or Space) preventDefaults and
    # opens the dialog instead of following the link.
    assert "event.target.closest('.project-title-link')" in html
    click_handler = re.search(
        r"document\.addEventListener\('click'.*?(?=document\.addEventListener\('keydown', function \(event\) \{\n\t+if \(event\.key !== ' ')",
        html,
        re.S,
    )
    assert click_handler is not None
    guard = (
        "if (event.metaKey || event.ctrlKey || event.shiftKey || "
        "event.altKey || event.button !== 0) return;"
    )
    assert guard in click_handler.group(0)
    assert click_handler.group(0).index(guard) < click_handler.group(0).index(
        "event.preventDefault();"
    )
    detail_branch = re.search(
        r"if \(event\.detail === 0\) \{([^}]*)\}", click_handler.group(0), re.S
    )
    assert detail_branch is not None
    assert "navigateToProject(cards.indexOf(card), 'closed');" in (
        detail_branch.group(1)
    )
    assert "event.preventDefault();" in click_handler.group(0)
    # Space on a focused title link opens the dialog (no page scroll).
    space_handler = re.search(
        r"document\.addEventListener\('keydown', function \(event\) \{\n\t+if \(event\.key !== ' '.*?\}\);",
        html,
        re.S,
    )
    assert space_handler is not None
    assert "event.target.closest('.project-title-link')" in space_handler.group(0)
    assert "event.preventDefault();" in space_handler.group(0)
    assert "navigateToProject(cards.indexOf(card), 'closed');" in (
        space_handler.group(0)
    )
    # Closed-source opens: overlay button, title click (mouse + detail-0
    # branch), and Space keydown.
    assert html.count(", 'closed')") == 4
    assert html.count(", 'nav')") == 4
    # No auto-open on deep links (initialSlug only steers close/popstate).
    assert "data-initial-slug" not in html


def test_reveal_fallback_conditional_and_scrollbar_gutter(app):
    html = render_projects(app, [make_project()])
    assert "}, 2500);" not in html
    assert (
        "if (!('IntersectionObserver' in window)) "
        "document.documentElement.classList.add('reveal-fallback');" in html
    )
    assert "catch (err)" in html
    body = re.search(r"<body[^>]*class=\"([^\"]+)\"", html)
    assert body and "[scrollbar-gutter:stable]" in body.group(1)


def test_404_noindex_and_homepage_link_via_client(app, client, monkeypatch):
    from projects import Project

    monkeypatch.setattr(Project, "get_visible_projects", staticmethod(list))
    response = client.get("/projects/nope")
    assert response.status_code == 404
    text = response.get_data(as_text=True)
    assert '<meta name="robots" content="noindex" />' in text
    assert re.search(r'<a href="/"[^>]*>Back to homepage</a>', text)
    assert re.search(r'<a href="/projects"[^>]*>All projects</a>', text)
    assert "underline" in text


def test_slug_page_h1_focus_title_no_auto_open_eager_figure_when_not_hero(app):
    hero = make_project(
        title="aicom",
        image_url="/static/projects/aicom.webp",
        is_featured=True,
    )
    focus = make_project(
        title="xCall",
        description="DB description.",
        image_url="/static/projects/xcall.webp",
        technologies=["WebRTC"],
        github_link="https://github.com/example/xcall",
    )
    html = render_projects(
        app,
        [hero, focus],
        focus_project=focus,
        request_path="/projects/xcall",
    )
    main = html.split('id="main-content"', 1)[1]
    assert re.search(r"<h1[^>]*>\s*xCall\s*</h1>", main, re.S)
    assert not re.search(r"<h1[^>]*>\s*Projects\s*</h1>", main, re.S)
    assert "data-initial-slug" not in html
    assert ">Project detail<" not in html
    assert "A random stranger, an instant video call." in main
    assert (
        "Two people, one tab each, talking. Strangers stay strangers: no names, no profiles."
        in main
    )
    figure_img = re.search(
        r'<img[^>]*alt="Illustration of an xCall call screen with two participant tiles labelled YOU and STRANGER, microphone and camera toggle shapes, and Next and Stop controls"[^>]*>',
        main,
        re.S,
    )
    assert figure_img is not None
    # Detail LCP: the focus figure loads eager at high priority even
    # when the focus project is not the grid hero.
    assert 'loading="eager"' in figure_img.group(0)
    assert 'fetchpriority="high"' in figure_img.group(0)
    assert 'sizes="(max-width: 767px) 100vw, 672px"' in figure_img.group(0)
    assert 'width="1600"' in figure_img.group(0)
    assert 'height="1000"' in figure_img.group(0)
    for candidate in ("xcall-xs", "xcall-sm", "xcall-md"):
        assert f"/static/projects/{candidate}.webp?v=" in figure_img.group(0)
    # Grid dropped on slug pages: no articles at all, CTA remains.
    articles = ARTICLE_RE.findall(html)
    assert articles == []
    assert 'data-slug="xcall"' not in html
    assert 'data-slug="aicom"' not in html
    assert "<dialog" not in html
    assert 'id="project-data"' not in html
    # Heading order in the slug page body: h1 focus, detail h2s, h2 CTA.
    h1_at = main.index("<h1")
    cta_at = main.index("Bring strangers face to face in your product.")
    assert "Recent work" not in main
    assert h1_at < cta_at


def test_focus_titles_single_em_dash_and_at_most_55_chars(app):
    cases = [
        ("aicom", "/static/projects/aicom.webp"),
        ("qblog", "/static/projects/qblog.webp"),
        ("xCall", "/static/projects/xcall.webp"),
        ("porla", "/static/projects/porla.webp"),
        ("aimerge", "/static/projects/aimerge.webp"),
    ]
    for title, image_url in cases:
        focus = make_project(
            title=title, description="DB description.", image_url=image_url
        )
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        html = render_projects(
            app,
            [focus],
            focus_project=focus,
            request_path=f"/projects/{slug}",
            essay_count=3,
        )
        title_match = re.search(r"<title>(.*?)</title>", html, re.S)
        assert title_match is not None
        page_title = unescape(title_match.group(1))
        assert len(page_title) <= 55, page_title
        assert page_title.count(" — ") == 1, page_title
        assert page_title.endswith(" · Ollayor"), page_title
        og_title = re.search(r'property="og:title" content="([^"]+)"', html)
        assert og_title and unescape(og_title.group(1)) == page_title
        twitter_title = re.search(r'name="twitter:title" content="([^"]+)"', html)
        assert twitter_title and unescape(twitter_title.group(1)) == page_title
        scripts = re.findall(
            r'<script type="application/ld\+json">(.*?)</script>', html, re.S
        )
        graph = json.loads(scripts[0])["@graph"]
        assert graph[0]["name"] == page_title

    plain = render_projects(app, [make_project(title="aicom")])
    assert "<title>Projects - Ollayor Maxammadnabiyev</title>" in plain


def test_card_title_links_href_inside_heading(app):
    projects = [
        make_project(title="HeroTitle", is_featured=True),
        make_project(title="NormalTitle", date_added=datetime(2026, 6, 1)),
    ]
    html = render_projects(app, projects)
    articles = ARTICLE_RE.findall(html)
    hero = next(a for a in articles if "HeroTitle" in a)
    normal = next(a for a in articles if "NormalTitle" in a)
    hero_heading = re.search(r"<h2[^>]*>(.*?)</h2>", hero, re.S)
    assert hero_heading is not None
    assert '<a class="project-title-link' in hero_heading.group(1).split(">", 1)[
        0
    ] or 'class="project-title-link' in hero_heading.group(1)
    assert 'href="/projects/herotitle"' in hero_heading.group(1)
    assert ">HeroTitle</a>" in hero_heading.group(1)
    # Decorative arrow sibling stays aria-hidden after the link.
    assert 'aria-hidden="true"' in hero_heading.group(1).split("</a>", 1)[1]
    normal_heading = re.search(r"<h3[^>]*>(.*?)</h3>", normal, re.S)
    assert normal_heading is not None
    assert 'class="project-title-link' in normal_heading.group(1)
    assert 'href="/projects/normaltitle"' in normal_heading.group(1)
    assert ">NormalTitle</a>" in normal_heading.group(1)


def test_dialog_claim_evidence_data_attrs_and_elements(app):
    known = make_project(title="aicom", image_url="/static/projects/aicom.webp")
    unknown = make_project(title="Alpha Project")
    html = render_projects(app, [known, unknown])
    assert (
        _entry(html, "aicom")["claim"] == "Commit messages without thinking about them."
    )
    assert _entry(html, "aicom")["evidence"] == "2,300+ downloads on npm"
    assert _entry(html, "alpha-project")["claim"] == ""
    assert _entry(html, "alpha-project")["evidence"] == ""

    dialog = html.split('id="project-dialog"', 1)[1]
    for element_id in (
        "project-dialog-claim",
        "project-dialog-why",
        "project-dialog-description",
        "project-dialog-evidence",
    ):
        assert f'id="{element_id}"' in dialog
    assert dialog.index("project-dialog-claim") < dialog.index("project-dialog-why")
    assert dialog.index("project-dialog-why") < dialog.index(
        "project-dialog-description"
    )
    assert dialog.index("project-dialog-description") < dialog.index(
        "project-dialog-evidence"
    )
    assert "data.claim || data.description" not in html
    assert "dialogClaim.textContent = data.claim || '';" in html
    assert "dialogClaim.style.display = dialogClaim.textContent ? '' : 'none'" in html
    assert "dialogDescription.textContent = data.description || '';" in html
    assert "dialogEvidence.textContent = data.evidence || ''" in html
    assert "dialogEvidence.style.display = data.evidence ? '' : 'none'" in html
    # Dialog image carries the first project's md cover as static src;
    # its markup alt is that project's cover_alt (round41); JS still
    # overwrites it with cover_alt per project on open.
    dialog_img = re.search(r'<img[^>]*id="project-dialog-image"[^>]*>', html, re.S)
    assert dialog_img is not None
    assert 'src="/static/projects/aicom-md.webp?v=' in dialog_img.group(0)
    assert 'loading="lazy"' in dialog_img.group(0)
    assert (
        'alt="Diagram of a staged diff becoming a conventional commit message"'
        in dialog_img.group(0)
    )
    assert (
        "dialogImage.alt = data.cover_alt || "
        "(data.title ? data.title + ' project cover' : '');" in html
    )
    assert "dialogImage.removeAttribute('src')" in html


def test_sitemap_project_image_entries_contain_cover_locs(app):
    from sitemap_generator import generate_sitemap

    projects = [
        make_project(
            title="aicom", image_url="/static/projects/aicom.webp", is_featured=True
        ),
        make_project(title="porla", image_url="/static/projects/porla.webp"),
        make_project(title="ExtProj", image_url="https://example.com/ext.webp"),
        make_project(title="NoImgProj", image_url=None),
    ]
    with app.test_request_context("/"):
        pages = generate_sitemap(app, articles=[], projects=projects)
        xml = render_template("sitemap.xml", pages=pages)
    assert 'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1"' in xml
    assert "<image:loc>http://localhost/static/projects/aicom.webp</image:loc>" in xml
    assert "<image:loc>http://localhost/static/projects/porla.webp</image:loc>" in xml
    assert xml.count("<image:image>") == 2
    assert "https://example.com/ext.webp" not in xml
    by_url = {p["url"]: p.get("image_loc") for p in pages}
    aicom_page = next(u for u in by_url if u.endswith("/projects/aicom"))
    ext_page = next(u for u in by_url if u.endswith("/projects/extproj"))
    assert by_url[aicom_page].endswith("/static/projects/aicom.webp")
    assert by_url[ext_page] is None


def _five_real_projects():
    return [
        make_project(
            title="aicom",
            image_url="/static/projects/aicom.webp",
            is_featured=True,
        ),
        make_project(title="qblog", image_url="/static/projects/qblog.webp"),
        make_project(title="xCall", image_url="/static/projects/xcall.webp"),
        make_project(title="porla", image_url="/static/projects/porla.webp"),
        make_project(title="aimerge", image_url="/static/projects/aimerge.webp"),
    ]


def test_slug_pages_drop_grid_index_renders_five(app):
    # Slug page (focus xCall): grid dropped entirely, no dialog element,
    # detail block and CTA remain.
    projects = _five_real_projects()
    focus = projects[2]
    html = render_projects(
        app,
        projects,
        focus_project=focus,
        request_path="/projects/xcall",
    )
    assert ARTICLE_RE.findall(html) == []
    assert "<dialog" not in html
    assert 'id="project-data"' not in html
    for slug in ("aicom", "qblog", "xcall", "porla", "aimerge"):
        assert f'data-slug="{slug}"' not in html
    assert "<title>xCall — instant random video chat · Ollayor</title>" in html
    assert "A random stranger, an instant video call." in html
    assert (
        "Two people, one tab each, talking. Strangers stay strangers: no names, no profiles."
        in html
    )
    assert 'id="project-dialog-evidence"' not in html
    assert "Recent work" not in html
    assert "Bring strangers face to face in your product." in html

    # Slug page (focus aicom, the hero candidate): same, zero cards.
    projects = _five_real_projects()
    focus = projects[0]
    html = render_projects(
        app,
        projects,
        focus_project=focus,
        request_path="/projects/aicom",
    )
    assert ARTICLE_RE.findall(html) == []
    assert html.count("<dialog") == 1 and 'id="real-lightbox"' in html
    assert 'id="project-dialog"' not in html
    assert 'id="project-data"' not in html
    assert "<title>aicom — automated commit messages · Ollayor</title>" in html
    assert "Recent work" not in html
    main = html.split('id="main-content"', 1)[1]
    assert main.count("<h1") == 1
    assert "Ship your next commit without the stall." in main

    # Index page renders all five cards and five dialog entries.
    index_html = render_projects(app, _five_real_projects(), essay_count=13)
    assert len(ARTICLE_RE.findall(index_html)) == 5
    assert len(_project_data(index_html)) == 5


def test_qblog_evidence_unified_index_card_and_focus_block(app):
    hero = make_project(
        title="aicom",
        image_url="/static/projects/aicom.webp",
        is_featured=True,
    )
    qblog = make_project(
        title="qblog",
        description="DB description.",
        image_url="/static/projects/qblog.webp",
        technologies=["Flask", "Python"],
    )
    index_html = render_projects(app, [hero, qblog], essay_count=13)
    assert _entry(index_html, "qblog")["evidence"] == "13 essays published so far"
    # The dialog renders its evidence line from that same JSON entry.
    assert "dialogEvidence.textContent = data.evidence || ''" in index_html

    fallback_html = render_projects(app, [hero, qblog])
    assert _entry(fallback_html, "qblog")["evidence"] == "Essays published so far"

    focus_html = render_projects(
        app,
        [hero, qblog],
        focus_project=qblog,
        request_path="/projects/qblog",
        essay_count=13,
    )
    section = _focus_section(focus_html)
    # Focus outcome no longer substitutes the evidence line; the count
    # remains in the stat tile only.
    assert "From draft to published in one push, with nothing else to tend." in section
    assert "13 essays published so far" not in section


def test_published_essay_count_helper_success_and_failure(monkeypatch):
    import app as app_module
    from app import _published_essay_count

    class FakeArticle:
        @staticmethod
        def get_article_counts():
            return (2, 13)

    monkeypatch.setattr(app_module, "Article", FakeArticle)
    assert _published_essay_count() == 13

    class ZeroArticle:
        @staticmethod
        def get_article_counts():
            return (0, 0)

    monkeypatch.setattr(app_module, "Article", ZeroArticle)
    assert _published_essay_count() is None

    class BrokenArticle:
        @staticmethod
        def get_article_counts():
            raise RuntimeError("db down")

    monkeypatch.setattr(app_module, "Article", BrokenArticle)
    assert _published_essay_count() is None


def test_fallback_title_em_dash_cut_suffix_and_55_cap(app):
    focus = make_project(
        title="Zeta Tool",
        description="Fast builds — no CMS overhead. Second sentence.",
    )
    html = render_projects(
        app,
        [focus],
        focus_project=focus,
        request_path="/projects/zeta-tool",
    )
    title_match = re.search(r"<title>(.*?)</title>", html, re.S)
    assert title_match is not None
    page_title = unescape(title_match.group(1))
    assert page_title == "Zeta Tool — Fast builds · Ollayor"
    assert len(page_title) <= 55
    assert page_title.count(" — ") == 1
    og_title = re.search(r'property="og:title" content="([^"]+)"', html)
    assert og_title and unescape(og_title.group(1)) == page_title

    long_focus = make_project(
        title="Very Long Unknown Tool Name",
        description=(
            "Alpha beta gamma delta epsilon zeta eta theta iota kappa lambda. More."
        ),
    )
    long_html = render_projects(
        app,
        [long_focus],
        focus_project=long_focus,
        request_path="/projects/very-long-unknown-tool-name",
    )
    long_match = re.search(r"<title>(.*?)</title>", long_html, re.S)
    assert long_match is not None
    long_title = unescape(long_match.group(1))
    assert len(long_title) <= 55
    assert long_title.startswith("Very Long Unknown Tool Name — Alpha")
    assert "kappa" not in long_title


def test_projects_canonical_host_independent_of_localhost_host(app, monkeypatch):
    from app import cache
    from projects import Project

    monkeypatch.setattr(
        Project,
        "get_visible_projects",
        lambda: [
            make_project(
                title="aicom",
                description="Commit messages via AI, with 2,300 downloads.",
                image_url="/static/projects/aicom.webp",
                is_featured=True,
                github_link="https://github.com/example/aicom",
                live_demo_link="https://www.npmjs.com/package/aicom",
            )
        ],
    )
    cache.clear()
    client = app.test_client()
    resp = client.get("/projects", base_url="http://localhost")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    head = body.split("</head>", 1)[0]
    canonical = re.search(r'<link rel="canonical" href="([^"]+)"', head)
    assert canonical and canonical.group(1) == "https://ollayor.uz/projects"
    og_url = re.search(r'property="og:url" content="([^"]+)"', head)
    assert og_url and og_url.group(1) == "https://ollayor.uz/projects"
    og_image = re.search(r'property="og:image" content="([^"]+)"', head)
    assert og_image and og_image.group(1).startswith(
        "https://ollayor.uz/static/projects/aicom.webp?v="
    )
    og_tags = re.findall(r'<meta property="og:[^>]*>', head)
    assert og_tags
    assert "localhost" not in "".join(og_tags)
    assert "localhost" not in canonical.group(0)
    # JSON-LD urls also stay on the canonical host.
    blocks = re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', body, re.S
    )
    parsed = [json.loads(b) for b in blocks]
    collection = next(p for p in parsed if p.get("@type") == "CollectionPage")
    assert collection["url"] == "https://ollayor.uz/projects"
    item_url = collection["mainEntity"]["itemListElement"][0]["url"]
    assert item_url == "https://ollayor.uz/projects/aicom"


def test_focus_slug_page_has_exactly_one_eager_lcp_image(app):
    hero = make_project(
        title="aicom",
        image_url="/static/projects/aicom.webp",
        is_featured=True,
    )
    focus = make_project(
        title="xCall",
        description="DB description.",
        image_url="/static/projects/xcall.webp",
        technologies=["WebRTC"],
    )
    html = render_projects(
        app,
        [hero, focus],
        focus_project=focus,
        request_path="/projects/xcall",
    )
    eager_imgs = re.findall(r'<img\b[^>]*fetchpriority="high"[^>]*>', html)
    assert len(eager_imgs) == 1
    assert (
        'alt="Illustration of an xCall call screen with two participant tiles labelled YOU and STRANGER, microphone and camera toggle shapes, and Next and Stop controls"'
        in eager_imgs[0]
    )
    assert 'loading="eager"' in eager_imgs[0]
    # Grid dropped on slug pages: no card images compete with the
    # focus figure, the single LCP image.
    assert ARTICLE_RE.findall(html) == []


def test_dialog_copy_dedupe_claim_and_evidence(app):
    xcall = make_project(
        title="xCall",
        description="A random stranger, an instant video call. Talk instantly.",
        image_url="/static/projects/xcall.webp",
    )
    aicom = make_project(
        title="aicom",
        description="AI commits for teams; already 2,300 downloads and counting.",
        image_url="/static/projects/aicom.webp",
    )
    porla = make_project(
        title="porla",
        description="Telegram bot that turns chats into courses and quizzes.",
        image_url="/static/projects/porla.webp",
    )
    html = render_projects(app, [xcall, aicom, porla])
    # Description starts with the claim: claim cleared (dialog hides the
    # empty claim element and renders the description paragraph once).
    assert _entry(html, "xcall")["claim"] == ""
    assert _entry(html, "xcall")["evidence"] == "Live at xcall.ollayor.uz"
    # Evidence core ("2,300 downloads") already in the description.
    assert _entry(html, "aicom")["evidence"] == ""
    assert (
        _entry(html, "aicom")["claim"] == "Commit messages without thinking about them."
    )
    # Description does not start with the claim: claim kept.
    assert _entry(html, "porla")["claim"] == "A classroom that runs inside Telegram."


def test_dialog_and_focus_links_have_min_height(app):
    focus = make_project(
        title="xCall",
        description="DB description.",
        image_url="/static/projects/xcall.webp",
        technologies=["WebRTC"],
        github_link="https://github.com/example/xcall",
        live_demo_link="https://xcall.example.com",
    )
    html = render_projects(app, [focus])
    for anchor_id in ("project-dialog-github", "project-dialog-demo"):
        anchor = re.search(rf'id="{anchor_id}"[^>]*class="([^"]+)"', html, re.S)
        assert anchor is not None
        assert "min-h-11" in anchor.group(1)
        assert "items-center" in anchor.group(1)
    slug_html = render_projects(
        app,
        [focus],
        focus_project=focus,
        request_path="/projects/xcall",
    )
    section = slug_html.split('id="main-content"', 1)[1]
    focus_github = re.search(
        r'<a href="https://github\.com/example/xcall"[^>]*class="([^"]+)"', section
    )
    assert focus_github and "min-h-11" in focus_github.group(1)
    assert "items-center" in focus_github.group(1)
    focus_demo = re.search(
        r'<a href="https://xcall\.example\.com"[^>]*class="([^"]+)"', section
    )
    assert focus_demo and "min-h-11" in focus_demo.group(1)
    assert "items-center" in focus_demo.group(1)


def test_footer_nav_wraps_on_narrow_viewports(app):
    html = render_projects(app, [make_project()])
    footer_nav = re.search(r'aria-label="Footer"[^>]*class="([^"]+)"', html, re.S)
    assert footer_nav is None or "flex-wrap" in footer_nav.group(1)
    # class attribute precedes aria-label in _footer.html; assert on the nav tag itself.
    tag = re.search(r"<nav[^>]*aria-label=\"Footer\"[^>]*>", html, re.S)
    assert tag is not None and "flex-wrap" in tag.group(0)


def test_dialog_fields_pairwise_distinct_for_known_slugs(app):
    fixtures = [
        ("aicom", "AI commits for teams; already 2,300 downloads and counting."),
        ("qblog", "Personal site and blog built with Flask."),
        ("xCall", "A random stranger, an instant video call. Talk instantly."),
        ("porla", "Telegram bot that turns chats into courses and quizzes."),
        ("aimerge", "AI that resolves Git merge conflicts for you."),
    ]
    projects = [
        make_project(
            title=title,
            description=description,
            image_url=f"/static/projects/{title.lower()}.webp",
        )
        for title, description in fixtures
    ]
    html = render_projects(app, projects)
    articles = ARTICLE_RE.findall(html)
    assert len(articles) == 5
    slug_by_title = {t.lower(): t.lower() for t, _ in fixtures}
    for entry in _project_data(html):
        slug = entry["slug"]
        assert slug in slug_by_title
        values = [entry[field] for field in ("claim", "why", "description", "evidence")]
        # Empty values are allowed (dedupe cleared them); every non-empty
        # dialog field on a card must differ from the others.
        nonempty = [v for v in values if v]
        assert len(nonempty) == len(set(nonempty)), (slug, values)
    # xCall description starts with its claim, so the claim dedupes to empty.
    assert _entry(html, "xcall")["claim"] == ""


def test_project_open_overlay_not_a_tab_stop(app):
    projects = [
        make_project(title="One", image_url="/static/projects/aicom.webp"),
        make_project(title="Two", image_url=None),
    ]
    html = render_projects(app, projects)
    articles = ARTICLE_RE.findall(html)
    buttons = re.findall(r"<button\b[^>]*project-open[^>]*>", html, re.S)
    assert len(buttons) == len(articles) == 2
    for button in buttons:
        assert 'tabindex="-1"' in button
        assert 'aria-haspopup="dialog"' in button
        assert "aria-label=" in button


def test_font_preloads_match_versioned_font_face_urls(app):
    html = render_projects(app, [make_project()])
    head = html.split("<body", 1)[0]
    font_hrefs = re.findall(r'<link rel="preload" as="font"[^>]*href="([^"]+)"', head)
    # Every preload is cache-busted and matches an inline @font-face src
    # exactly, so the preloaded bytes are the bytes the CSS actually uses.
    face_urls = re.findall(r"@font-face \{[^}]*src: url\(\"([^\"]+)\"\)", head)
    assert len(face_urls) == 4
    for href in font_hrefs:
        assert "?v=" in href
        assert href in face_urls
    assert any("jetbrains-mono-400.woff2?v=" in h for h in font_hrefs)
    assert any("newsreader-700.woff2?v=" in h for h in font_hrefs)
    for family_face in (
        "jetbrains-mono-700.woff2",
        "newsreader-600.woff2",
        "newsreader-700.woff2",
    ):
        assert family_face in " ".join(face_urls)

    # @font-face declarations moved out of the built stylesheet into the
    # templates; tailwind.css carries none of these families anymore.
    static_dir = Path(app.root_path) / "static"
    tailwind_css = (static_dir / "tailwind.css").read_text()
    assert "@font-face" not in tailwind_css
    assert "jetbrains-mono-400.woff2" not in tailwind_css
    assert "newsreader-700.woff2" not in tailwind_css
    # blog-styles.css keeps its own unversioned mono faces for admin pages.
    blog_styles_css = (static_dir / "blog-styles.css").read_text()
    assert "/static/fonts/jetbrains-mono-400.woff2" in blog_styles_css
    input_css = (static_dir / "src" / "input.css").read_text()
    assert "@font-face" not in input_css

    with app.test_request_context("/books"):
        books_html = render_template("books.html", book_sections=[])
    books_head = books_html.split("<body", 1)[0]
    books_font_hrefs = re.findall(
        r'<link rel="preload" as="font"[^>]*href="([^"]+)"', books_head
    )
    books_face_urls = re.findall(
        r"@font-face \{[^}]*src: url\(\"([^\"]+)\"\)", books_head
    )
    assert any("newsreader-700.woff2?v=" in h for h in books_font_hrefs)
    for href in books_font_hrefs:
        assert "?v=" in href
        assert href in books_face_urls

    # The homepage head carries the same inline faces (it loads
    # tailwind.css only, no blog-styles.css).
    with app.test_request_context("/"):
        index_html = render_template(
            "index.html",
            projects=[],
            all_time_readers=0,
            hp={
                "hero_emoji": "",
                "hero_greeting": "",
                "hero_line1": "",
                "hero_line2": "",
                "blog_cta_text": "",
                "show_readers_badge": False,
                "show_projects": False,
            },
        )
    index_head = index_html.split("<body", 1)[0]
    index_face_urls = re.findall(
        r"@font-face \{[^}]*src: url\(\"([^\"]+)\"\)", index_head
    )
    assert len(index_face_urls) == 4
    for face_url in face_urls:
        assert face_url in index_face_urls


def test_focus_section_description_known_removed_unknown_fallback(app):
    # Known slugs have full detail copy, so the DB description paragraph
    # is not rendered standalone in the focus block.
    focus = make_project(
        title="xCall",
        description="Unique focus description sentence for xcall.",
        image_url="/static/projects/xcall.webp",
        technologies=["WebRTC"],
    )
    other = make_project(title="Alpha Project")
    html = render_projects(
        app,
        [other, focus],
        focus_project=focus,
        request_path="/projects/xcall",
    )
    focus_section = _focus_section(html)
    assert "Unique focus description sentence for xcall." not in focus_section
    assert "A random stranger, an instant video call." in focus_section
    # The focus project itself stays out of the grid.
    assert 'data-slug="xcall"' not in html

    # Unknown slugs keep the fallback: the description renders as the
    # claim paragraph before the cover figure.
    unknown = make_project(
        title="UniqueTool",
        description="Unique focus description sentence for unknown.",
        image_url="/static/projects/xcall.webp",
        technologies=["WebRTC"],
    )
    unknown_html = render_projects(
        app,
        [other, unknown],
        focus_project=unknown,
        request_path="/projects/uniquetool",
    )
    unknown_section = _focus_section(unknown_html)
    assert "Unique focus description sentence for unknown." in unknown_section
    assert unknown_section.index(
        "Unique focus description sentence for unknown."
    ) < unknown_section.index("<figure")


def test_data_date_month_year_precision(app):
    html = render_projects(
        app,
        [make_project(title="Dated", date_added=datetime(2025, 10, 15))],
    )
    article = ARTICLE_RE.findall(html)[0]
    assert _entry(html, "dated")["date"] == "Oct 2025"
    assert "Oct 15, 2025" not in article
    assert "Shipped Oct 2025" in article


def test_print_reveal_project_details_and_excluded_source(app):
    html = render_projects(app, [make_project()])
    assert (
        "@media print { .projects-js .reveal { opacity: 1; transform: none; } }" in html
    )
    template_source = _both_template_source(app)
    assert "PROJECT_DETAILS" not in template_source
    assert "project_details.get" in template_source
    assert "loop.index0 != hero_ns.index" not in template_source
    assert template_source.count("loop.index0 not in ns.excluded") == 7

    import app as app_module

    assert set(app_module.PROJECT_DETAILS) == {
        "aicom",
        "qblog",
        "xcall",
        "porla",
        "aimerge",
    }
    with app.test_request_context("/projects"):
        context_details = app_module.inject_globals()["project_details"]
    assert context_details is app_module.PROJECT_DETAILS


def _focus_section(html):
    main = html.split('id="main-content"', 1)[1]
    # Slug pages drop the grid entirely; the CTA section that always
    # follows the focus block marks its end.
    return main.split('class="reveal mt-20', 1)[0]


def test_focus_claim_sentence_once_and_description_removed_known(app):
    focus = make_project(
        title="xCall",
        description="A random stranger, an instant video call. Talk instantly.",
        image_url="/static/projects/xcall.webp",
        technologies=["WebRTC"],
    )
    html = render_projects(
        app,
        [focus],
        focus_project=focus,
        request_path="/projects/xcall",
    )
    section = _focus_section(html)
    # Claim sentence appears exactly once in the focus block: known slugs
    # render no standalone DB description paragraph, so neither the
    # remainder nor the full description text shows up.
    assert section.count("A random stranger, an instant video call.") == 1
    assert "Talk instantly." not in section
    assert "A random stranger, an instant video call. Talk instantly." not in section

    # Description equal to the claim: remainder is empty, paragraph omitted,
    # claim still shown once.
    exact = make_project(
        title="xCall",
        description="A random stranger, an instant video call.",
        image_url="/static/projects/xcall.webp",
        technologies=["WebRTC"],
    )
    exact_html = render_projects(
        app,
        [exact],
        focus_project=exact,
        request_path="/projects/xcall",
    )
    exact_section = _focus_section(exact_html)
    assert exact_section.count("A random stranger, an instant video call.") == 1


def test_focus_ship_date_once_per_slug_fixture(app):
    cases = [
        ("aicom", "/static/projects/aicom.webp"),
        ("qblog", "/static/projects/qblog.webp"),
        ("xCall", "/static/projects/xcall.webp"),
        ("porla", "/static/projects/porla.webp"),
        ("aimerge", "/static/projects/aimerge.webp"),
    ]
    for title, image_url in cases:
        focus = make_project(
            title=title,
            description="DB description.",
            image_url=image_url,
            date_added=datetime(2026, 1, 2),
        )
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        html = render_projects(
            app,
            [focus],
            focus_project=focus,
            request_path=f"/projects/{slug}",
            essay_count=13,
        )
        section = _focus_section(html)
        # Round49: aimerge drops the Stack section (chips move to the
        # outcome mono line), so its shipped-date line goes with it.
        assert section.count("Shipped Jan 2026") == (0 if slug == "aimerge" else 1), (
            title
        )


def test_aicom_meta_description_sentence_boundary(app):
    focus = make_project(
        title="aicom",
        description="DB description.",
        image_url="/static/projects/aicom.webp",
    )
    html = render_projects(
        app,
        [focus],
        focus_project=focus,
        request_path="/projects/aicom",
    )
    og = re.search(r'property="og:description" content="([^"]+)"', html)
    assert og is not None
    description = unescape(og.group(1))
    assert description.endswith(".")
    assert "..." not in description
    assert len(description) <= 160
    assert description == (
        "Commit messages without thinking about them. "
        "For developers who commit many times a day and keep breaking flow to write messages."
    )
    meta = re.search(r'<meta name="description" content="([^"]+)"', html)
    assert meta is not None
    assert unescape(meta.group(1)) == description


def test_sentence_truncate_filter_cuts_at_sentence_boundary(app):
    from app import sentence_truncate as fn

    long_text = "Short one. " + "x" * 200 + ". Tail."
    result = fn(long_text, 160)
    assert result == "Short one."
    assert result.endswith(".")
    assert len(result) <= 160

    short = "Exactly fits."
    assert fn(short, 160) == short


def test_detail_dedupe_filters_shared_by_card_and_focus(app):
    from app import detail_claim, detail_evidence

    details = {"claim": "Claim here.", "evidence": "2,300+ downloads on npm"}
    assert detail_claim(details, "Claim here. More text.") == ""
    assert detail_claim(details, "Other text.") == "Claim here."
    assert detail_evidence(details, "already 2,300 downloads and counting") == ""
    assert detail_evidence(details, "Other text.") == "2,300+ downloads on npm"
    assert detail_evidence("13 essays published so far", "DB description.") == (
        "13 essays published so far"
    )
    assert detail_evidence({}, "anything") == ""


def test_dialog_open_page_link_hint_and_description_toggle(app):
    html = render_projects(app, [make_project(title="aicom")])
    dialog = html.split('id="project-dialog"', 1)[1]
    page_link = re.search(r'<a[^>]*id="project-dialog-page"[^>]*>', dialog, re.S)
    assert page_link is not None
    assert ">Open page</a>" in dialog
    # Plain anchor: no project-title-link class, JS only sets its href.
    assert "project-title-link" not in page_link.group(0)
    assert "var dialogPage = document.getElementById('project-dialog-page');" in html
    assert "dialogPage.href = data.slug ? '/projects/' + data.slug : '';" in html
    assert "← → to browse" in dialog
    hint = re.search(r'<span class="([^"]*)">← → to browse</span>', dialog)
    assert hint is not None
    assert "text-xs" in hint.group(1)
    assert "text-gray-400" in hint.group(1)
    # Empty dialog description hides the paragraph like claim/why/evidence.
    assert "dialogDescription.textContent = data.description || '';" in html
    assert (
        "dialogDescription.style.display = dialogDescription.textContent ? '' : 'none'"
        in html
    )


def test_focus_highlights_stack_next_and_full_chips(app):
    cases = [
        (
            "aicom",
            "/static/projects/aicom.webp",
            "The subject line writes itself while you code",
            "Solo project — CLI design, implementation, and publishing.",
            "Broader diff awareness and message-template styles.",
        ),
        (
            "xCall",
            "/static/projects/xcall.webp",
            "Your preview shows before anyone joins",
            "Solo build — real-time media and UI.",
            "Turn controls and simple moderation.",
        ),
        (
            "porla",
            "/static/projects/porla.webp",
            "Freelancing track: e-commerce, SMM, personal brand, Upwork",
            "Built for a freelancing-course program.",
            "Richer lesson formats without leaving chat.",
        ),
        (
            "aimerge",
            "/static/projects/aimerge.webp",
            "Your working tree stays exactly as git left it until you decide",
            "Solo tool — CLI and AI integration.",
            "More conflict shapes and safer auto-apply rules.",
        ),
        (
            "qblog",
            "/static/projects/qblog.webp",
            "Project deep-dives next to the essays",
            "Solo project — this entire site.",
            "More essays; the template keeps getting out of the way.",
        ),
    ]
    for title, image_url, highlight, role, nxt in cases:
        focus = make_project(
            title=title,
            description="DB description.",
            image_url=image_url,
            technologies=["Python", "PostgreSQL", "Redis", "Docker"],
        )
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        html = render_projects(
            app,
            [focus],
            focus_project=focus,
            request_path=f"/projects/{slug}",
            essay_count=13,
        )
        section = _focus_section(html)
        assert ">Highlights</h2>" in section, title
        assert highlight in section, title
        # Round49: aimerge drops Stack (chips render in the outcome mono
        # line); all other slugs keep the Stack heading.
        if slug == "aimerge":
            assert ">Stack</h2>" not in section, title
        else:
            assert ">Stack</h2>" in section, title
        assert "Stack &amp; role" not in section, title
        assert role not in section, title
        # Round57: every slug keeps its own What's next heading.
        assert ">What's next</h2>" in section, title
        assert nxt in section, title
        # Full chip mode: every tech plain, no card expand affordance.
        for tech in ("Python", "PostgreSQL", "Redis", "Docker"):
            assert tech in section, title
        assert 'class="tech-extra' not in section, title
        assert 'class="tech-more-btn' not in section, title
        # Heading order follows the per-slug order list in PROJECT_DETAILS.
        import app as app_module

        heading_by_section = {
            "problem": "The problem",
            "process": "How it works",
            "highlights": "Highlights",
            "run": "Run it",
            "outcome": "Outcome",
            "stack": "Stack",
            "constraints": "Constraints",
            "next": "What's next",
            "learnings": "Learnings",
        }
        order = app_module.PROJECT_DETAILS[slug]["order"]
        positions = [
            section.index(f">{heading_by_section[s]}</h2>")
            for s in order
            if s != "real" and not (slug == "aicom" and s == "run")
        ]
        assert positions == sorted(positions), title
        # Real figure sits at the 'real' token position in the order.
        # Round43: xcall has no real figure (cover only).
        if slug == "xcall":
            assert f"/static/projects/{slug}-real.webp" not in section, title
            continue
        real_at = section.index(f"/static/projects/{slug}-real.webp")
        real_idx = order.index("real")
        if real_idx > 0:
            prev = order[real_idx - 1]
            assert section.index(f">{heading_by_section[prev]}</h2>") < real_at, title
        if real_idx < len(order) - 1:
            nxt = order[real_idx + 1]
            assert nxt != "real"
            assert real_at < section.index(f">{heading_by_section[nxt]}</h2>"), title

    # Index page renders no focus detail sections.
    plain = render_projects(app, [make_project(title="aicom")])
    assert ">Highlights</h2>" not in plain.split('id="project-dialog"', 1)[0]


def test_project_details_have_problem_process_outcome_run(app):
    import app as app_module

    details = app_module.PROJECT_DETAILS
    assert set(details) == {"aicom", "qblog", "xcall", "porla", "aimerge"}
    for slug, detail in details.items():
        assert detail["problem"], slug
        assert detail["process"], slug
        assert detail["outcome"], slug
        assert detail["learnings"], slug
        if slug == "aicom":
            # aicom drops its Run it block; the real terminal figure remains.
            assert "run" not in detail, slug
        elif slug == "aimerge":
            # Round-31: batch line appended after the INFO line.
            assert len(detail["run"]) == 4, slug
        else:
            assert 2 <= len(detail["run"]) <= 3, slug
    assert details["porla"]["why"] == (
        "For freelancing students who already live in Telegram every day."
    )
    # qblog outcome stays count-free in app.py; the template substitutes
    # the live essay count.
    assert "13" not in details["qblog"]["outcome"]


def test_cover_url_filter_cases(app):
    with app.test_request_context("/projects"):
        cover_url = app.jinja_env.filters["cover_url"]
        plain = cover_url("/static/projects/aicom.webp")
        assert plain.startswith("/static/projects/aicom.webp")
        assert "?v=" in plain
        md = cover_url("/static/projects/aicom.webp", "-md")
        assert "/static/projects/aicom-md.webp?v=" in md
        hero = cover_url("/static/projects/aicom.webp", "-hero")
        assert "/static/projects/aicom-hero.webp?v=" in hero
        # External and non-project values pass through unchanged.
        assert (
            cover_url("https://example.com/a.png", "-md") == "https://example.com/a.png"
        )
        assert cover_url("/static/other.webp", "-md") == "/static/other.webp"
        assert cover_url(None, "-md") is None
        assert cover_url("", "-md") == ""
        # Missing local file: versioned path shape, no ?v= suffix.
        assert (
            cover_url("/static/projects/does-not-exist.webp", "-md")
            == "/static/projects/does-not-exist-md.webp"
        )


def test_link_labels_single_source_and_dialog_chip_class(app):
    html = render_projects(app, [make_project(title="aicom")])
    source = _both_template_source(app)
    # One literal site (the link_labels macro) feeds card links, focus
    # links, and the dialog JSON labels.
    assert source.count("npm package") == 1
    assert "macro link_labels" in source
    assert ".dialog-chip" in html
    assert ".dark .dialog-chip" in html
    assert "chip.className = 'dialog-chip';" in html
    assert "data.techs" in html


def test_dialog_counter_hint_contrast_and_title_focus_ring(app):
    html = render_projects(app, [make_project(title="RingProj", is_featured=True)])
    counter = re.search(r'id="project-dialog-counter"[^>]*class="([^"]+)"', html)
    assert counter and "text-gray-600" in counter.group(1)
    assert "dark:text-gray-400" in counter.group(1)
    hint = re.search(
        r'<span class="([^"]*)">← → to browse</span>',
        html.split('id="project-dialog"', 1)[1],
    )
    assert hint and "text-gray-600" in hint.group(1)
    assert "dark:text-gray-400" in hint.group(1)
    article = ARTICLE_RE.findall(html)[0]
    for fragment in (
        "focus-visible:outline-none",
        "focus-visible:ring-2",
        "focus-visible:ring-gray-900",
        "dark:focus-visible:ring-white",
        "focus-visible:ring-offset-2",
        "focus-visible:ring-offset-white",
        "dark:focus-visible:ring-offset-black",
        "rounded-sm",
    ):
        assert fragment in article, fragment


def test_focus_problem_process_run_outcome_sections(app):
    cases = [
        (
            "aicom",
            "Hand-writing a conventional commit message is a context switch at the worst moment — right before you ship. The diff is right there, but turning it into an accurate message takes longer than the commit itself.",
            "aicom reads the staged diff, sends it to a model, and prints a conventional message ready to commit on Enter.",
            "Commits land with a consistent message, even on a Friday-afternoon diff.",
        ),
        (
            "qblog",
            "Common blogging platforms bury writing under dashboards, plugins, and trackers. I wanted posts to load fast and stay readable for years.",
            "Flask serves essays from PostgreSQL with full-text search, Redis caches hot pages, and everything ships through Vercel's edge. No CMS admin to maintain, no plugin updates to babysit.",
            "From draft to published in one push, with nothing else to tend.",
        ),
        (
            "xCall",
            "WebRTC demos usually mean testing yourself in two tabs. Real random pairing hits NAT problems fast — most restrictive networks need a TURN server or the call never connects.",
            "Signaling runs on Cloudflare Workers over WebSockets while media stays peer-to-peer. STUN/TURN handling covers restrictive networks.",
            "Two people, one tab each, talking. Strangers stay strangers: no names, no profiles.",
        ),
        (
            "porla",
            "Course platforms ask students to juggle another app, another login, and another notification stream. Attendance and homework feedback fall through the cracks between them.",
            "Lessons, quizzes, and progress live inside the Telegram chat itself. Students tap through inline buttons, while mentors get progress and webinar tooling in the same flow.",
            "Teachers see results the moment a quiz ends — nothing to export or forward.",
        ),
        (
            "aimerge",
            "Merge conflicts demand holding two versions of a file in your head while the rest of your day waits. Resolving them by hand is slow, and under time pressure it is where mistakes creep in.",
            "aimerge extracts each conflict hunk, sends both sides to Gemini, and proposes the merged line in the terminal.",
            "Review cycles shrink from marker-editing sessions to a single approval prompt.",
        ),
    ]
    for title, problem, process, outcome in cases:
        focus = make_project(
            title=title,
            description="DB description.",
            image_url=f"/static/projects/{title.lower()}.webp",
            technologies=["Python"],
        )
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        html = render_projects(
            app,
            [focus],
            focus_project=focus,
            request_path=f"/projects/{slug}",
            essay_count=13,
        )
        section = _focus_section(html)
        assert ">The problem</h2>" in section, title
        assert problem in section, title
        if slug == "porla":
            # Round49: porla drops the process section entirely (its
            # content lives in the chat bubbles/transcript).
            assert ">How it works</h2>" not in section, title
            assert process not in unescape(section), title
        elif slug == "xcall":
            # process_steps replace the process paragraph for xcall.
            for step in (
                "Open xcall.ollayor.uz in your browser",
                "Allow camera and microphone",
                "Press Start to pair with a stranger",
            ):
                assert step in section, title
            assert process not in unescape(section), title
        else:
            assert process in unescape(section), title
        assert ">Outcome</h2>" in section, title
        assert outcome in section, title
        # Round53: learnings standalone h2 on every slug.
        assert ">Learnings</h2>" in section, title
        # No standalone evidence paragraph on slug pages (the outcome
        # line replaces it); slug pages render no dialog at all.
        assert 'id="project-dialog-evidence"' not in html
        # Per-slug order: Run it early for CLI slugs, Outcome first for
        # xcall, Highlights first for porla, Constraints early for qblog.
        # The real figure sits at its 'real' token in each order.
        if slug == "aicom":
            # Round50: the only <pre> is the real-figure transcript.
            pre = re.search(r"<pre[^>]*>(.*?)</pre>", section, re.S)
            assert pre is not None and "$ git add greet.py" in pre.group(1), title
            assert ">Run it</h2>" not in section, title
        elif slug == "qblog":
            # Round49: qblog drops the Run it section (run lines stay in
            # the detail data but render nowhere on the slug page).
            assert ">Run it</h2>" not in section, title
        else:
            # Round48: porla's translation <pre> sits in sec_real before
            # Run it; the run block is the first <pre> after its heading.
            run_at = section.index(">Run it</h2>")
            pre = re.search(r"<pre[^>]*>(.*?)</pre>", section[run_at:], re.S)
            assert pre is not None, title
            assert "font-mono" in pre.group(0)
            assert "bg-neutral-900" in pre.group(0)
        base_positions = {
            "problem": section.index(">The problem</h2>"),
            "highlights": section.index(">Highlights</h2>"),
            "outcome": section.index(">Outcome</h2>"),
        }
        # Round49: heading presence follows the per-slug order tokens.
        _heading_for = {
            "process": ">How it works</h2>",
            "stack": ">Stack</h2>",
            "next": ">What's next</h2>",
            "constraints": ">Constraints</h2>",
            "learnings": ">Learnings</h2>",
        }
        for _token, _heading in _heading_for.items():
            if _heading in section:
                base_positions[_token] = section.index(_heading)
        if slug != "xcall":
            base_positions["real"] = section.index(f"/static/projects/{slug}-real.webp")
        if ">Run it</h2>" in section:
            base_positions["run"] = section.index(">Run it</h2>")
            base_positions["pre"] = section.index("<pre", base_positions["run"])
        chains = {
            "aicom": [
                "problem",
                "process",
                "highlights",
                "real",
                "outcome",
                "stack",
                "learnings",
            ],
            "aimerge": [
                "problem",
                "run",
                "pre",
                "real",
                "process",
                "highlights",
                "outcome",
                "constraints",
                "next",
            ],
            "xcall": [
                "outcome",
                "problem",
                "process",
                "highlights",
                "run",
                "pre",
                "stack",
                "next",
                "learnings",
            ],
            "porla": [
                "highlights",
                "real",
                "problem",
                "run",
                "pre",
                "outcome",
                "stack",
                "next",
                "learnings",
            ],
            "qblog": [
                "problem",
                "process",
                "constraints",
                "highlights",
                "real",
                "outcome",
                "stack",
                "learnings",
            ],
        }
        chain = chains[slug]
        assert [base_positions[k] for k in chain] == sorted(
            base_positions[k] for k in chain
        ), title

    # qblog without a live count shows the same static outcome text.
    focus = make_project(
        title="qblog",
        description="DB description.",
        image_url="/static/projects/qblog.webp",
    )
    html = render_projects(
        app, [focus], focus_project=focus, request_path="/projects/qblog"
    )
    fallback_section = _focus_section(html)
    assert ">Outcome</h2>" in fallback_section
    assert (
        "From draft to published in one push, with nothing else to tend."
        in fallback_section
    )


def test_focus_terminal_run_lines_per_slug(app):
    expected = {
        "qblog": [
            "$ git clone https://github.com/olllayor/qblog",
            "$ uv run python app.py",
            "→ running on http://localhost:4200",
        ],
        "xcall": [
            "$ open https://xcall.ollayor.uz",
            "→ Allow camera, then press Start",
            "Stranger connected",
        ],
        "porla": [
            "$ open https://t.me/porlabot",
            "&gt; /start",
            "Welcome! Your classroom in Telegram.",
        ],
        "aimerge": [
            "$ git merge feature-branch",
            "$ aimerge",
            "# unattended: aimerge --auto",
            "INFO: AI suggestion applied.",
        ],
    }
    for slug, lines in expected.items():
        if slug == "qblog":
            # Round49: qblog drops Run it; its run lines render nowhere.
            _, qsection = _slug_focus_html(app, "qblog", "qblog")
            assert ">Run it</h2>" not in qsection
            for _line in lines:
                assert _line not in qsection, _line
            continue
        title = "xCall" if slug == "xcall" else slug
        focus = make_project(
            title=title,
            description="DB description.",
            image_url=f"/static/projects/{slug}.webp",
        )
        html = render_projects(
            app,
            [focus],
            focus_project=focus,
            request_path=f"/projects/{slug}",
            essay_count=13,
        )
        section = _focus_section(html)
        # Round48: skip porla's translation <pre> in sec_real; the run
        # block is the first <pre> after the Run it heading.
        run_at = section.index(">Run it</h2>")
        pre = re.search(r"<pre[^>]*>(.*?)</pre>", section[run_at:], re.S)
        assert pre is not None, slug
        for line in lines:
            assert line in pre.group(1), (slug, line)
    # aicom: no Run it block at all (run field removed).
    aicom_focus = make_project(
        title="aicom",
        description="DB description.",
        image_url="/static/projects/aicom.webp",
    )
    aicom_html = render_projects(
        app,
        [aicom_focus],
        focus_project=aicom_focus,
        request_path="/projects/aicom",
    )
    aicom_section = _focus_section(aicom_html)
    assert ">Run it</h2>" not in aicom_section
    # Round50: aicom transcript <pre> renders under the real figure.
    assert "$ git add greet.py" in unescape(aicom_section)
    assert "$ git add src/auth.ts" not in aicom_section
    # aimerge still has its Run it block.
    assert ">Run it</h2>" in _slug_focus_html(app, "aimerge", "aimerge")[1]


def test_porla_og_description_fits_both_sentences(app):
    focus = make_project(
        title="porla",
        description="DB description.",
        image_url="/static/projects/porla.webp",
    )
    html = render_projects(
        app, [focus], focus_project=focus, request_path="/projects/porla"
    )
    og = re.search(r'property="og:description" content="([^"]+)"', html)
    assert og is not None
    description = unescape(og.group(1))
    assert description.endswith(".")
    assert len(description) <= 160
    assert description.count(".") >= 2
    assert "A classroom that runs inside Telegram." in description
    assert (
        "For freelancing students who already live in Telegram every day."
        in description
    )


def test_project_data_json_order_count_and_no_data_attrs(app):
    projects = _five_real_projects()
    html = render_projects(app, projects, essay_count=13)
    entries = _project_data(html)
    articles = ARTICLE_RE.findall(html)
    assert len(articles) == 5
    dom_slugs = []
    for article in articles:
        tag = re.search(r"<article[^>]*>", article, re.S).group(0)
        # Articles keep only data-slug for click mapping.
        assert re.findall(r"data-[a-z-]+=", tag) == ["data-slug="]
        dom_slugs.append(re.search(r'data-slug="([^"]+)"', article).group(1))
    assert [e["slug"] for e in entries] == dom_slugs
    required = {
        "slug",
        "title",
        "description",
        "claim",
        "why",
        "evidence",
        "image",
        "github",
        "demo",
        "techs",
        "featured",
        "date",
    }
    for entry in entries:
        assert required <= set(entry), entry["slug"]
    assert _entry(html, "qblog")["evidence"] == "13 essays published so far"
    # JS parses the JSON once and never reads dialog fields from dataset.
    assert "JSON.parse" in html
    assert "projectData[current]" in html
    assert "card.dataset" not in html
    assert html.count("dataset.") == 1  # tech-more button only

    # Slug page: grid and dialog both dropped.
    focus = projects[2]  # xCall
    slug_html = render_projects(
        app,
        projects,
        focus_project=focus,
        request_path="/projects/xcall",
        essay_count=13,
    )
    assert "<dialog" not in slug_html
    assert 'id="project-data"' not in slug_html
    assert ARTICLE_RE.findall(slug_html) == []


def _slug_focus_html(app, title, slug, essay_count=13):
    focus = make_project(
        title=title,
        description="DB description.",
        image_url=f"/static/projects/{slug}.webp",
        technologies=["Python"],
        github_link="https://github.com/example/tool",
        live_demo_link="https://example.com/tool",
    )
    html = render_projects(
        app,
        [focus],
        focus_project=focus,
        request_path=f"/projects/{slug}",
        essay_count=essay_count,
    )
    # Scope strictly to the focus <section>: with a single project there
    # is no grid div, so _focus_section would swallow the dialog/scripts.
    scoped = html.split('<section class="mb-10"', 1)[1].split("</section>", 1)[0]
    return html, scoped


KNOWN_SLUGS = (
    ("aicom", "aicom"),
    ("qblog", "qblog"),
    ("xCall", "xcall"),
    ("porla", "porla"),
    ("aimerge", "aimerge"),
)


def test_focus_section_sentences_unique_per_known_slug(app):
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        # The aimerge transcript is a verbatim terminal code block (it
        # repeats the run line and prompt lines by design); prose
        # uniqueness applies to the surrounding copy, not the transcript.
        section = re.sub(r"<details.*?</details>", "", section, flags=re.S)
        # Round47: the lightbox dialog repeats the figcaption as its
        # visible aria-describedby caption by design; dialog chrome is
        # not prose duplication.
        section = re.sub(r"<dialog.*?</dialog>", "", section, flags=re.S)
        # Visible text only, scoped to the focus section (meta/JSON-LD
        # repeats of the claim stay out). Block tags become line breaks
        # so each paragraph, heading, and run line splits on its own.
        text = re.sub(
            r"</?(p|h[1-6]|li|figcaption|pre|figure|div|ul|section|span)[^>]*>",
            "\n",
            section,
        )
        text = unescape(re.sub(r"<[^>]+>", "", text))
        sentences = []
        for line in text.splitlines():
            line = " ".join(line.split())
            # Repeated structural markers (diff "+" rows, hunk headers,
            # bubble speaker prefixes) are not prose sentences.
            if (
                not line
                or line
                in (
                    "+",
                    "@@ proposal @@",
                    "✓",
                    "▸",
                    "Bot:",
                    "You:",
                    "--------------------",
                )
                or line.startswith("@@ proposal ")
            ):
                continue
            sentences.extend(
                s.strip() for s in re.split(r"(?<=[.!?])\s+", line) if s.strip()
            )
        dupes = sorted({s for s in sentences if sentences.count(s) > 1})
        assert not dupes, (slug, dupes)


def test_focus_problem_process_learnings_outcome_headings_all_slugs(app):
    import app as app_module

    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        # Round49: each slug keeps only its order-token headings;
        # dropped tokens merge into a neighbouring section instead.
        headings_by_slug = {
            "aicom": (
                ">The problem</h2>",
                ">How it works</h2>",
                ">Highlights</h2>",
                ">Stack</h2>",
                ">Outcome</h2>",
                ">Learnings</h2>",
            ),
            "aimerge": (
                ">The problem</h2>",
                ">How it works</h2>",
                ">Highlights</h2>",
                ">Outcome</h2>",
                ">Constraints</h2>",
                ">What's next</h2>",
            ),
            "porla": (
                ">The problem</h2>",
                ">Highlights</h2>",
                ">Run it</h2>",
                ">Stack</h2>",
                ">What's next</h2>",
                ">Outcome</h2>",
                ">Learnings</h2>",
            ),
            "qblog": (
                ">The problem</h2>",
                ">How it works</h2>",
                ">Highlights</h2>",
                ">Stack</h2>",
                ">Outcome</h2>",
                ">Constraints</h2>",
                ">Learnings</h2>",
            ),
            "xcall": (
                ">The problem</h2>",
                ">How it works</h2>",
                ">Highlights</h2>",
                ">Stack</h2>",
                ">What's next</h2>",
                ">Outcome</h2>",
                ">Run it</h2>",
                ">Learnings</h2>",
            ),
        }
        for heading in headings_by_slug[slug]:
            assert heading in section, (slug, heading)
        assert app_module.PROJECT_DETAILS[slug]["learnings"] in section, slug
        if app_module.PROJECT_DETAILS[slug].get("outcome_style", "band") == "band":
            assert 'class="text-lg text-gray-700 dark:text-gray-300' in section, slug


def test_focus_second_visual_real_figure_and_run_it_heading(app):
    cases = [
        ("aicom", "aicom", 1200, 525),
        ("qblog", "qblog", 1200, 416),
        ("porla", "porla", 672, 650),
        ("aimerge", "aimerge", 1200, 1440),
    ]
    import app as app_module

    for title, slug, width, height in cases:
        if slug == "aimerge":
            # Round-33 PIL transcript: read dims from the file via the
            # image_dims filter instead of hardcoding them here.
            with app.test_request_context("/projects"):
                width, height = app.jinja_env.filters["image_dims"](
                    "/static/projects/aimerge-real.webp"
                )
        _, section = _slug_focus_html(app, title, slug)
        assert f"/static/projects/{slug}-real.webp?v=" in section, slug
        assert f"/static/projects/{slug}-real-sm.webp?v=" in section, slug
        expected_alt = app_module.PROJECT_DETAILS[slug]["real_alt"]
        img = re.search(
            rf'<img[^>]*alt="{re.escape(expected_alt)}"[^>]*>', section, re.S
        )
        assert img is not None, slug
        tag = img.group(0)
        assert f"/static/projects/{slug}-real-sm.webp?v=" in tag, slug
        if slug == "porla":
            # Composite std 672w plus distinct 448w sm candidate.
            assert " 448w," in tag, slug
            assert tag.count("672w") == 1, slug
        else:
            assert " 672w," in tag, slug
        assert f"/static/projects/{slug}-real.webp?v=" in tag, slug
        assert f" {width}w" in tag, slug
        expected_sizes = {
            "aimerge": "(max-width: 767px) 100vw, 640px",
            "porla": "(max-width: 767px) 100vw, 448px",
        }.get(slug, "(max-width: 767px) 100vw, 672px")
        assert f'sizes="{expected_sizes}"' in tag, slug
        assert f'width="{width}"' in tag, slug
        assert f'height="{height}"' in tag, slug
        assert 'loading="lazy"' in tag, slug
        expected_captions = {
            "aicom": ">aicom, real terminal run</figcaption>",
            "qblog": ">ollayor.uz blog — essay index</figcaption>",
            "aimerge": ">Example terminal transcript: conflict proposed and resolved (path shortened)</figcaption>",
        }
        if slug == "porla":
            # real_caption renders through {{ }} (autoescaped quotes).
            assert (
                "Porla bot welcome message (Uzbek): &#39;Welcome to Porla "
                "freelancing courses — press Start to begin.&#39;" in section
            )
        else:
            assert expected_captions[slug] in section, slug
            assert app_module.PROJECT_DETAILS[slug]["real_caption"] in unescape(
                section
            ), slug
        if slug == "aimerge":
            assert "mt-8 relative left-1/2 -translate-x-1/2" in section, slug
            assert 'style="width:min(640px, calc(100vw - 3rem))"' in section, slug
            assert "w-[min(56rem,calc(100vw-3rem))]" not in section, slug
        if slug == "porla":
            assert (
                "mt-8 bg-white dark:bg-neutral-900 rounded-2xl p-2 "
                "ring-1 ring-gray-200 dark:ring-white/10" in section
            ), slug
            assert 'style="max-width:448px"' in section, slug
        if slug == "qblog":
            assert "sm:translate-x-6" not in section, slug
        if slug == "aicom":
            assert ">Run it</h2>" not in section, slug
            # Round50: transcript <pre> under the real figure.
            assert "$ git add greet.py" in unescape(section), slug
        elif slug == "qblog":
            # Round49: qblog drops Run it (dark recapture changed dims).
            assert ">Run it</h2>" not in section, slug
        else:
            assert ">Run it</h2>" in section, slug
            assert ">Run it</h3>" not in section, slug
            # Round48: porla's translation <pre> precedes Run it; scope
            # the run-block <pre> search to after the Run it heading.
            run_at = section.index(">Run it</h2>")
            assert run_at < section.index("<pre", run_at), slug
        for suffix in ("-real.webp", "-real-sm.webp"):
            real_file = Path(app.root_path) / "static" / "projects" / f"{slug}{suffix}"
            assert real_file.is_file(), (slug, suffix)
    # Round43: xcall real figure dropped; cover figure remains alone.
    _, xsection = _slug_focus_html(app, "xCall", "xcall")
    assert "/static/projects/xcall-real.webp" not in xsection
    assert xsection.count("<figure") == 1
    assert (
        'alt="Illustration of an xCall call screen with two participant tiles labelled YOU and STRANGER, microphone and camera toggle shapes, and Next and Stop controls"'
        in xsection
    )


def test_og_image_cover_url_and_no_slice_path(app):
    source = _both_template_source(app)
    assert "[8:]" not in source
    focus = make_project(
        title="porla",
        description="DB description.",
        image_url="/static/projects/porla.webp",
    )
    html = render_projects(
        app, [focus], focus_project=focus, request_path="/projects/porla"
    )
    og = re.search(r'<meta property="og:image" content="([^"]+)"', html)
    assert og is not None
    assert og.group(1).startswith("https://ollayor.uz/static/projects/porla.webp?v=")


def test_link_labels_single_literal_and_computation_site(app):
    source = _both_template_source(app)
    assert source.count("{% macro link_labels") == 1
    assert source.count("ns.pill_label =") == 1
    assert source.count("ns.demo_label =") == 1
    assert "set pill_label" not in source
    # Definition plus the two call sites (card macro, focus block);
    # project_links itself no longer recomputes labels.
    assert source.count("link_labels(") == 3
    assert "macro project_links(title, gh, dm, mode, lbl)" in source


def test_project_links_focus_visible_ring_and_dialog_alt_and_card_date(app):
    project = make_project(
        title="RingLinks",
        github_link="https://github.com/example/ring",
        live_demo_link="https://example.com/ring",
        date_added=datetime(2026, 3, 1),
    )
    html = render_projects(app, [project])
    article = ARTICLE_RE.findall(html)[0]
    for anchor in re.findall(r"<a\b[^>]*>", article, re.S):
        if "project-title-link" in anchor:
            continue
        assert "focus-visible:ring-2" in anchor, anchor
        assert "focus-visible:outline-none" in anchor, anchor
    # Card date line uses the higher-contrast gray.
    date_line = re.search(
        r'<p class="text-xs ([^"]*)"[^>]*>\s*Shipped Mar 2026', article
    )
    assert date_line is not None
    assert "text-gray-600" in date_line.group(1)
    # Dialog image alt is set from the title when an image is present.
    assert (
        "dialogImage.alt = data.cover_alt || "
        "(data.title ? data.title + ' project cover' : '');" in html
    )
    assert "' project preview'" not in html

    _, section = _slug_focus_html(app, "aicom", "aicom")
    for anchor in re.findall(r"<a\b[^>]*>", section, re.S):
        assert "focus-visible:ring-2" in anchor, anchor


def test_aimerge_run_lines_have_no_emoji(app):
    import app as app_module

    run_text = "\n".join(app_module.PROJECT_DETAILS["aimerge"]["run"])
    assert "✅" not in run_text
    assert "INFO: AI suggestion applied." in run_text
    assert "INFO: Conflict processing completed." not in run_text
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    assert "✅" not in section


def test_project_details_stats_and_constraints_shape():
    import app as app_module

    details = app_module.PROJECT_DETAILS
    assert set(details) == {"aicom", "qblog", "xcall", "porla", "aimerge"}
    for slug, detail in details.items():
        if "stats" in detail:
            assert slug in {"aicom", "qblog"}, slug
            stats = detail["stats"]
            # One tile for real-number slugs; aimerge has no stats.
            assert len(stats) == 1, slug
            for stat in stats:
                assert set(stat) == {"value", "label"}, slug
                assert stat["value"], slug
                assert stat["label"], slug
        else:
            assert slug in {"xcall", "porla", "aimerge"}, slug
        constraints = detail["constraints"]
        sentences = [s for s in constraints.split(". ") if s.strip()]
        # qblog constraints are one em-dash sentence after the round-28
        # copy disjoint pass; aimerge carries three (round59 key
        # sentence appended); every other slug keeps two sentences.
        expected_sentences = {"qblog": 1, "aimerge": 3}.get(slug, 2)
        assert len(sentences) == expected_sentences, (slug, constraints)
        assert constraints.endswith("."), slug
    assert details["aicom"]["stats"][0] == {
        "value": "2,300+",
        "label": "downloads on npm",
    }
    assert details["aicom"]["outcome"] == (
        "Commits land with a consistent message, even on a Friday-afternoon diff."
    )
    assert details["aicom"]["evidence"] == "2,300+ downloads on npm"
    assert details["qblog"]["stats"][0] == {
        "value": "{essays}",
        "label": "essays published",
    }
    assert "stats" not in details["xcall"]
    assert (
        details["xcall"]["outcome"]
        == "Two people, one tab each, talking. Strangers stay strangers: no names, no profiles."
    )
    assert details["qblog"]["stats"] == [
        {"value": "{essays}", "label": "essays published"}
    ]
    assert details["aicom"]["stats"] == [
        {"value": "2,300+", "label": "downloads on npm"}
    ]
    assert "stats" not in details["porla"]
    assert "stats" not in details["aimerge"]
    assert details["porla"]["outcome"] == (
        "Teachers see results the moment a quiz ends — nothing to export or forward."
    )
    # Round51: aicom uses rows highlights; no diff_lines field.
    assert "diff_lines" not in details["aicom"]
    assert details["aicom"]["highlights_style"] == "terminal"
    assert details["aimerge"]["outcome"] == (
        "Review cycles shrink from marker-editing sessions to a single approval prompt."
    )
    # Role copy removed: Stack section renders tech chips only.
    for slug, detail in details.items():
        assert "role" not in detail, slug


def test_focus_stats_tiles_constraints_and_section_order(app):
    expected_stats = {
        "aicom": ["2,300+"],
        "qblog": ["13"],
    }
    import app as app_module

    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug, essay_count=13)
        # Band outcome only on aicom/qblog (round38 variants elsewhere).
        band_cls = (
            "rounded-2xl border border-gray-200 dark:border-white/10 "
            "bg-gray-50 dark:bg-white/5 p-6"
        )
        if app_module.PROJECT_DETAILS[slug].get("outcome_style", "band") == "band":
            assert band_cls in section, slug
        else:
            assert band_cls not in section, slug
        _stat_scale = app_module.PROJECT_DETAILS[slug].get("stat_scale", "text-2xl")
        values = re.findall(
            r'<p class="font-serif '
            + re.escape(_stat_scale)
            + r' font-bold">([^<]+)</p>',
            section,
        )
        if "stats" in app_module.PROJECT_DETAILS[slug]:
            stats = app_module.PROJECT_DETAILS[slug]["stats"]
            if len(stats) == 1:
                # Single real-numbers tile at the per-slug stat_scale
                # (round67), centered, no 3-col grid.
                assert "grid-cols-1 min-[480px]:grid-cols-3 gap-4" not in section, slug
                assert "grid-cols-3" not in section, slug
                assert 'class="text-center mt-4"' in section, slug
                assert values == expected_stats[slug], (slug, values)
            else:
                # aimerge: three tiles in the 3-column grid branch.
                assert len(stats) == 3, slug
                assert "grid-cols-1 min-[480px]:grid-cols-3 gap-4" in section, slug
                assert values == [], (slug, values)
                grid_values = re.findall(
                    r'<p class="font-serif text-2xl font-bold">([^<]+)</p>',
                    section,
                )
                assert grid_values == [
                    "Interactive",
                    "GEMINI_API_KEY",
                    "CLI",
                ], (slug, grid_values)
            for stat in stats:
                assert f">{stat['label']}</p>" in section, slug
        else:
            assert slug in {"xcall", "porla", "aimerge"}, slug
            assert "grid-cols-1 min-[480px]:grid-cols-3 gap-4" not in section, slug
            assert values == [], (slug, values)
        assert app_module.PROJECT_DETAILS[slug]["constraints"] in unescape(section), (
            slug
        )
        # Round53: Constraints standalone h2 text-xl on every slug.
        assert ">Constraints</h2>" in section, slug
        assert ">Constraints</h3>" not in section, slug
        # Full focus order: cover figure and links first, then the
        # per-slug section order (real figure at its order token).
        positions = {
            "cover": section.index("</figure>"),
            "links": section.index("https://github.com/example/tool"),
            "problem": section.index(">The problem</h2>"),
            "highlights": section.index(">Highlights</h2>"),
            "outcome": section.index(">Outcome</h2>"),
        }
        _pos_heading = {
            "stack": ">Stack</h2>",
            "next": ">What's next</h2>",
            "constraints": ">Constraints</h2>",
            "learnings": ">Learnings</h2>",
            "run": ">Run it</h2>",
        }
        for _token, _heading in _pos_heading.items():
            if _heading in section:
                positions[_token] = section.index(_heading)
        if slug != "xcall":
            positions["real"] = section.index(f"/static/projects/{slug}-real.webp")
        chains = {
            "aicom": [
                "cover",
                "links",
                "problem",
                "highlights",
                "real",
                "outcome",
                "stack",
                "learnings",
            ],
            "aimerge": [
                "cover",
                "links",
                "problem",
                "run",
                "real",
                "highlights",
                "outcome",
                "constraints",
                "next",
            ],
            "xcall": [
                "cover",
                "links",
                "outcome",
                "problem",
                "highlights",
                "run",
                "stack",
                "next",
                "learnings",
            ],
            "porla": [
                "cover",
                "links",
                "highlights",
                "real",
                "problem",
                "run",
                "outcome",
                "stack",
                "next",
                "learnings",
            ],
            "qblog": [
                "cover",
                "links",
                "problem",
                "constraints",
                "highlights",
                "real",
                "outcome",
                "stack",
                "learnings",
            ],
        }
        chain = chains[slug]
        assert [positions[k] for k in chain] == sorted(positions[k] for k in chain), (
            slug
        )
        assert section.count("https://github.com/example/tool") == 1, slug

    # qblog stat value falls back to an em dash without a live count.
    _, fallback = _slug_focus_html(app, "qblog", "qblog", essay_count=None)
    values = re.findall(
        r'<p class="font-serif text-2xl font-bold">([^<]+)</p>',
        fallback,
    )
    assert values[0] == "—", values


def test_cover_srcset_filter_cases(app):
    with app.test_request_context("/projects"):
        cover_srcset = app.jinja_env.filters["cover_srcset"]
        std = cover_srcset("/static/projects/aicom.webp")
        assert "/static/projects/aicom-xs.webp?v=" in std
        assert " 448w," in std
        assert "/static/projects/aicom-sm.webp?v=" in std
        assert " 828w," in std
        assert "/static/projects/aicom-md.webp?v=" in std
        assert " 1024w," in std
        assert "/static/projects/aicom.webp?v=" in std
        assert std.endswith(" 1600w")
        hero = cover_srcset("/static/projects/aicom.webp", "hero")
        assert "/static/projects/aicom-hero-md.webp?v=" in hero
        assert " 896w," in hero
        assert "/static/projects/aicom-hero.webp?v=" in hero
        assert hero.endswith(" 1600w")
        assert cover_srcset("https://example.com/a.png") == ""
        assert cover_srcset("https://example.com/a.png", "hero") == ""
        assert cover_srcset("/static/other.webp") == ""
        assert cover_srcset(None) == ""
        assert cover_srcset("") == ""
        # Std file unparseable/missing -> '' (no literal ladder fallback).
        assert cover_srcset("/static/projects/does-not-exist.webp") == ""
        assert cover_srcset("/static/projects/does-not-exist.webp", "hero") == ""
        # Parsed widths equal the actual file dims for every candidate.
        image_dims = app.jinja_env.filters["image_dims"]
        for suffix in ("-xs", "-sm", "-md", ""):
            width = image_dims(f"/static/projects/aicom{suffix}.webp")[0]
            assert f" {width}w" in std, suffix
        for suffix in ("-hero-md", "-hero"):
            width = image_dims(f"/static/projects/aicom{suffix}.webp")[0]
            assert f" {width}w" in hero, suffix


def test_template_uses_cover_srcset_filter(app):
    source = _both_template_source(app)
    assert "cover_srcset" in source
    assert "std_xs_url" not in source
    assert "hero_md_url" not in source
    assert "_focus_std_xs_url" not in source
    assert "detail_description" not in source


def test_detail_description_filter_removed(app):
    import app as app_module

    assert "detail_description" not in app.jinja_env.filters
    assert not hasattr(app_module, "detail_description")


def test_text_gray_500_only_paired_in_projects_template(app):
    # Round55: light-mode gray-500 allowed only paired with
    # dark:text-gray-400 (bare gray-400 tokens are gone); the older
    # gray-600/dark:gray-400 body pairs stay.
    source = _both_template_source(app)
    assert re.findall(r"(?<![\w:-])text-gray-500(?! dark:text-gray-400)", source) == []
    assert "text-gray-600 dark:text-gray-400" in source


def test_dialog_cta_and_tech_more_focus_rings(app):
    project = make_project(
        title="aicom",
        image_url="/static/projects/aicom.webp",
        technologies=["Python", "Flask", "Redis", "Docker"],
    )
    html = render_projects(app, [project])
    for element_id in (
        "project-dialog-github",
        "project-dialog-demo",
        "project-dialog-prev",
        "project-dialog-next",
        "project-dialog-page",
        "project-dialog-close",
    ):
        tag = re.search(rf'<(?:a|button)[^>]*id="{element_id}"[^>]*>', html, re.S)
        assert tag is not None, element_id
        assert "focus-visible:ring-2" in tag.group(0), element_id
        assert "focus-visible:outline-none" in tag.group(0), element_id
    cta = re.search(r'<a[^>]*href="mailto:contact@ollayor\.uz"[^>]*>', html, re.S)
    assert cta is not None
    assert "focus-visible:ring-2" in cta.group(0)
    assert "focus-visible:outline-none" in cta.group(0)
    card_html = render_projects(app, [project])
    more = re.search(
        r'<button[^>]*class="[^"]*tech-more-btn[^"]*"[^>]*>', card_html, re.S
    )
    assert more is not None
    assert "focus-visible:ring-2" in more.group(0)
    assert "focus-visible:outline-none" in more.group(0)


def test_og_dims_default_for_external_cover(app):
    html = render_projects(
        app, [make_project(title="ExtOnly", image_url="https://example.com/a.png")]
    )
    assert '<meta property="og:image:width" content="1200" />' in html
    assert '<meta property="og:image:height" content="630" />' in html
    assert '<meta property="og:image:width" content="1600" />' not in html


# Production technology chips per slug (live /projects project-data,
# verified against ollayor.uz/projects during round-17).
TECH_CHIPS_BY_SLUG = {
    "aicom": ["TypeScript", "Git", "npm", "OpenRouter"],
    "qblog": ["Python", "Flask", "PostgreSQL", "HTML", "CSS"],
    "xcall": [
        "WebRTC",
        "WebSockets",
        "Bun",
        "Cloudflare Workers",
        "STUN/TURN",
        "TypeScript",
    ],
    "porla": ["Python", "PostgreSQL", "aiogram", "Django", "Telegram Bot API"],
    "aimerge": ["Python", "Git", "Gemini API", "argparse"],
}


def test_outcome_tiles_not_duplicated_in_highlights():
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    def hl_text(item):
        return item["text"] if isinstance(item, dict) else item

    for slug, detail in app_module.PROJECT_DETAILS.items():
        # Round51: aicom uses rows highlights; no diff_lines field.
        if slug == "aicom":
            assert "diff_lines" not in detail
        highlights = [norm(hl_text(h)) for h in detail.get("highlights", [])]
        process = norm(detail["process"])
        chips = {norm(c) for c in TECH_CHIPS_BY_SLUG[slug]}
        outcome = norm(detail["outcome"])
        # Outcome must be disjoint from problem/process/highlights: its
        # normalized sentence is not a substring of their combined text,
        # and no single sentence there equals it.
        source_texts = [
            detail["problem"],
            detail["process"],
            *[hl_text(h) for h in detail.get("highlights", [])],
            *detail.get("diff_lines", []),
            *detail.get("process_steps", []),
        ]
        combined_source = norm(" ".join(source_texts))
        assert outcome not in combined_source, (slug, outcome)
        # Vice versa: no source sentence is inside the outcome either.
        assert combined_source not in outcome, (slug, outcome)
        sentences = []
        for text in source_texts:
            sentences.extend(
                norm(s) for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()
            )
        assert outcome not in sentences, (slug, outcome)
        for sentence in sentences:
            assert sentence not in outcome, (slug, sentence)
        stats = detail.get("stats", [])
        stat_values = [norm(s["value"]) for s in stats]
        assert outcome not in stat_values, (slug, outcome)
        for stat in stats:
            value = norm(stat["value"])
            label = norm(stat["label"])
            combined = norm(f"{stat['value']} {stat['label']}")
            for highlight in highlights:
                assert combined not in highlight, (slug, stat, highlight)
                assert value not in highlight, (slug, stat, highlight)
                assert label not in highlight, (slug, stat, highlight)
            assert combined not in process, (slug, stat, process)
            assert value not in process, (slug, stat, process)
            assert label not in process, (slug, stat, process)
            assert value not in chips, (slug, stat)
            assert label not in chips, (slug, stat)
            assert combined not in chips, (slug, stat)
            for chip in chips:
                assert combined not in chip, (slug, stat, chip)
            # Combined value+label stays out of the outcome (a single
            # word such as aimerge's "Approval" may recur there).
            assert combined not in outcome, (slug, stat, outcome)
    # qblog outcome must stay disjoint from its evidence/tile text: the
    # count lives in the tile and dialog evidence, not the outcome.
    qblog = app_module.PROJECT_DETAILS["qblog"]
    q_outcome = norm(qblog["outcome"])
    for evidence_text in (qblog["evidence"], "13 essays published so far"):
        evidence = norm(evidence_text)
        assert q_outcome != evidence
        assert evidence not in q_outcome
    tile = qblog["stats"][0]
    tile_combined = norm(f"{tile['value']} {tile['label']}")
    assert tile_combined not in q_outcome
    for phrase in ("load fast", "stay readable", "dashboards"):
        assert phrase not in q_outcome, phrase


def test_outcome_prefixes_not_evidence_style_for_new_slugs():
    import app as app_module

    for slug in ("xcall", "porla", "aimerge"):
        outcome = app_module.PROJECT_DETAILS[slug]["outcome"]
        for prefix in ("Live at", "Live bot", "Open source"):
            assert not outcome.startswith(prefix), (slug, outcome)


def test_real_image_filter_porla_and_xcall_dims(app):
    with app.test_request_context("/projects"):
        real_image = app.jinja_env.filters["real_image"]
        # porla composite: std 672w plus distinct 448w sm candidate.
        porla = real_image("porla")
        assert porla["width"] == 672 and porla["height"] == 650
        assert porla["src"].startswith("/static/projects/porla-real.webp?v=")
        assert len([c for c in porla["srcset"].split(", ") if c]) == 3
        assert " 448w, " in porla["srcset"]
        assert porla["srcset"].endswith(" 672w")
        assert porla["sizes"] == "(max-width: 767px) 100vw, 448px"
        porla_sm = Path(app.root_path) / "static" / "projects" / "porla-real-sm.webp"
        assert porla_sm.is_file()
        # Round43: xcall real figure dropped, filter returns {}.
        assert real_image("xcall") == {}
        assert real_image("aimerge")["sizes"] == "(max-width: 767px) 100vw, 640px"
        assert real_image("aicom")["sizes"] == "(max-width: 767px) 100vw, 672px"
        assert real_image("qblog")["sizes"] == "(max-width: 767px) 100vw, 672px"
        assert real_image("no-such-slug") == {}
        assert real_image("../etc") == {}
    source = _both_template_source(app)
    assert "_real_dims" not in source
    assert "real_image" in source


def test_accent_and_real_alt_per_slug():
    import app as app_module

    expected_accents = {
        "aicom": "#34d399",
        "qblog": "#f59e0b",
        "xcall": "#2dd4bf",
        "porla": "#38bdf8",
        "aimerge": "#a78bfa",
    }
    expected_alts = {
        "aicom": "aicom terminal committing feat(greet): add greet function",
        "qblog": "ollayor.uz blog index: 01 aicom (i hate writing commit messages, so i automated them), 02 Payment Systems: the simple map and the messy details, with dates",
        "porla": "Porla bot welcome message in Uzbek (freelancing courses welcome, press Start to begin) with green Start button",
        "aimerge": "Example terminal transcript showing a merge conflict, AI proposal applied, and processing completed; local path shortened",
    }
    expected_cover_alts = {
        "aicom": "Diagram of a staged diff becoming a conventional commit message",
        "qblog": ("Illustration of the ollayor.uz blog homepage with essay list"),
        "xcall": "Illustration of an xCall call screen with two participant tiles labelled YOU and STRANGER, microphone and camera toggle shapes, and Next and Stop controls",
        "porla": "Illustration of a phone showing a Telegram classroom chat with a Start button",
        "aimerge": "Illustration of a split diff view merging two branches with a proposed resolution",
    }
    for slug, detail in app_module.PROJECT_DETAILS.items():
        assert detail["accent"] == expected_accents[slug], slug
        if slug == "xcall":
            assert "real_alt" not in detail, slug
            assert "real_caption" not in detail, slug
        else:
            assert detail["real_alt"] == expected_alts[slug], slug
        assert detail["cover_alt"] == expected_cover_alts[slug], slug


def test_image_dims_filter_on_real_files(app):
    with app.test_request_context("/projects"):
        image_dims = app.jinja_env.filters["image_dims"]
        assert image_dims("/static/projects/aicom.webp") == (1600, 1000)
        assert image_dims("/static/projects/aicom-hero.webp") == (1600, 686)
        assert image_dims("/static/projects/aicom-hero-md.webp") == (896, 384)
        assert image_dims("/static/projects/aicom-xs.webp") == (448, 280)
        assert image_dims("/static/projects/aicom-sm.webp") == (828, 518)
        assert image_dims("/static/projects/aicom-md.webp") == (1024, 640)
        # Absolute/versioned URLs containing the local path parse too.
        assert image_dims("https://ollayor.uz/static/projects/aicom.webp?v=abc123") == (
            1600,
            1000,
        )
        assert image_dims("/static/projects/aicom.webp?v=abc123") == (1600, 1000)
        assert image_dims("https://example.com/a.png") == (0, 0)
        assert image_dims("/static/projects/does-not-exist.webp") == (0, 0)
        assert image_dims(None) == (0, 0)
        assert image_dims("") == (0, 0)
        # cover_srcset widths derive from the same files.
        cover_srcset = app.jinja_env.filters["cover_srcset"]
        std = cover_srcset("/static/projects/aicom.webp")
        assert " 448w," in std and " 828w," in std
        assert " 1024w," in std and std.endswith(" 1600w")
        hero = cover_srcset("/static/projects/aicom.webp", "hero")
        assert " 896w," in hero and hero.endswith(" 1600w")
        # Missing files: unparseable std -> '' (candidates omitted).
        assert cover_srcset("/static/projects/does-not-exist.webp") == ""
        assert cover_srcset("/static/projects/does-not-exist.webp", "hero") == ""


def test_card_and_focus_imgs_use_true_std_dims(app):
    # Card (std local cover) carries true file dims.
    projects = [
        make_project(
            title="CardDims",
            image_url="/static/projects/aicom.webp",
            is_featured=True,
        ),
        make_project(title="PlainSecond", image_url=None),
    ]
    html = render_projects(app, projects)
    hero = ARTICLE_RE.findall(html)[0]
    assert 'width="1600"' in hero
    assert 'height="1000"' in hero
    # Focus figure likewise (std src).
    focus = make_project(
        title="aicom",
        description="DB description.",
        image_url="/static/projects/aicom.webp",
        technologies=["Python"],
    )
    html_focus = render_projects(
        app, [focus], focus_project=focus, request_path="/projects/aicom"
    )
    figure_img = re.search(
        r'<img[^>]*alt="Diagram of a staged diff becoming a conventional commit message"[^>]*>',
        html_focus,
        re.S,
    )
    assert figure_img is not None
    assert 'width="1600"' in figure_img.group(0)
    assert 'height="1000"' in figure_img.group(0)


def test_og_dims_conditional_on_local_file(app):
    # Local cover that exists: og dims set from the file.
    local = render_projects(
        app,
        [
            make_project(
                title="OgLocal",
                image_url="/static/projects/aicom.webp",
                is_featured=True,
            )
        ],
    )
    assert '<meta property="og:image:width" content="1600" />' in local
    assert '<meta property="og:image:height" content="1000" />' in local
    # Local path whose file is missing: dims unset, seo_meta defaults apply.
    missing = render_projects(
        app,
        [
            make_project(
                title="OgMissing",
                image_url="/static/projects/does-not-exist.webp",
                is_featured=True,
            )
        ],
    )
    assert '<meta property="og:image:width" content="1600" />' not in missing
    assert '<meta property="og:image:width" content="1200" />' in missing
    assert '<meta property="og:image:height" content="630" />' in missing


def test_outcome_band_accent_and_constraints_wrapper(app):
    import app as app_module

    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        accent = app_module.PROJECT_DETAILS[slug]["accent"]
        if app_module.PROJECT_DETAILS[slug].get("outcome_style", "band") == "band":
            assert f"border-top: 3px solid {accent}" in section, slug
            assert f"color-mix(in srgb, {accent} 8%, transparent)" in section, slug
        else:
            assert f"border-top: 3px solid {accent}" not in section, slug
        # Round53: constraints wrapper plain mt-10, standalone on
        # every slug (no ruled pt-8/border-t special case).
        assert (
            "mt-10 pt-8 border-t border-gray-200 dark:border-white/10" not in section
        ), slug
        standalone = re.search(
            r'<div class="mt-10">\s*<h2[^>]*>Constraints</h2>', section
        )
        assert standalone is not None, slug
        assert app_module.PROJECT_DETAILS[slug]["constraints"] in unescape(section), (
            slug
        )
        assert "mt-16 pt-10" not in section, slug
        if slug == "qblog":
            assert "before:content-" in section, slug
            assert (
                'class="border-l-2 border-gray-300 dark:border-white/20 pl-4"'
                not in section
            ), slug
        elif slug == "xcall":
            assert ">Learnings</h2>" in section, slug
            assert (
                'class="border-l-2 border-gray-300 dark:border-white/20 pl-4"'
                in section
            ), slug
            assert app_module.PROJECT_DETAILS[slug]["learnings"] in unescape(section), (
                slug
            )
        elif slug == "aimerge":
            # Round53: learnings standalone with bordered wrapper.
            assert (
                'class="border-l-2 border-gray-300 dark:border-white/20 pl-4"'
                in section
            ), slug
        else:
            assert (
                'class="border-l-2 border-gray-300 dark:border-white/20 pl-4"'
                in section
            ), slug


def test_aicom_cover_script_lines(app):
    source = (
        Path(app.root_path) / "scripts" / "generate_project_covers.py"
    ).read_text()
    # Diagram scene, not terminal lines.
    assert '"$ git add ."' not in source
    assert '"$ aicom"' not in source
    assert '"diff"' in source
    assert '"→"' in source
    assert '"aicom — diff to message"' not in source
    assert 'panel(img, "aicom' not in source
    assert '"aicom — terminal"' not in source
    assert '"fix(api): guard empty diff before prompting"' in source
    assert '"1 file changed, 3 insertions(+), 1 deletion(-)"' in source
    assert "feat: add JWT authentication" not in source
    assert "45 insertions" not in source
    assert "[0.16, 0.38, 0.60, 0.82]" not in source
    assert "[0.12, 0.34, 0.56, 0.80]" not in source


def test_real_wrapper_classes_per_slug_and_run_it_order_variant(app):
    import app as app_module

    # Width/layout truth lives in the template now; porla alone
    # carries framed=True.
    for slug, detail in app_module.PROJECT_DETAILS.items():
        if slug == "xcall":
            assert "figure_variant" not in detail, slug
        else:
            assert detail.get("figure_variant") == (
                "framed"
                if slug == "porla"
                else ("breakout" if slug == "aimerge" else "standard")
            ), slug
    expected = {
        "aicom": "mt-8",
        "qblog": "mt-8",
        "xcall": "mt-8 relative left-1/2 -translate-x-1/2",
        "porla": (
            "mt-8 bg-white dark:bg-neutral-900 rounded-2xl p-2 "
            "ring-1 ring-gray-200 dark:ring-white/10"
        ),
        "aimerge": "mt-8 relative left-1/2 -translate-x-1/2",
    }
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        figure = re.search(
            r'<figure class="([^"]+)"[^>]*>\s*(?:<a[^>]*>\s*)?<img', section, re.S
        )
        # Breakout positioning comes from the breakout flag in the
        # template, wrapper classes computed there from mt-8 + flags.
        if slug == "xcall":
            # Round43: no real figure; only the cover figure remains.
            assert section.count("<figure") == 1, slug
            assert f'class="{expected[slug]}"' not in section, slug
        else:
            assert f'class="{expected[slug]}"' in section, slug
            assert figure is not None or expected[slug] in section, slug
        highlights_at = section.index(">Highlights</h2>")
        if slug in ("aicom", "qblog"):
            assert ">Run it</h2>" not in section, slug
        elif slug == "aimerge":
            assert section.index(">Run it</h2>") < highlights_at, slug
        else:
            assert highlights_at < section.index(">Run it</h2>"), slug


def test_no_dimension_fallback_literals_in_template(app):
    source = _both_template_source(app)
    assert "or 800" not in source
    assert "or 500" not in source
    # Dialog img dims are derived via _dlg_dims (round39), never literals;
    # JS sets them from JSON per project.
    assert 'width="1024"' not in source
    assert 'height="640"' not in source
    # Conditional dims elsewhere: card/focus imgs only emit width/height
    # when the local file parses.
    # Card dims are computed once in the macro (single img branch).
    assert source.count("_card_dims[0]") == 1
    assert source.count("_card_w") >= 2
    html = render_projects(
        app, [make_project(title="Ext", image_url="https://example.com/a.png")]
    )
    article = ARTICLE_RE.findall(html)[0]
    img = re.search(r"<img[^>]*>", article, re.S)
    assert img is not None
    assert "width=" not in img.group(0)
    assert "height=" not in img.group(0)
    dialog_img = re.search(r'<img[^>]*id="project-dialog-image"[^>]*>', html, re.S)
    assert dialog_img is not None
    assert "width=" not in dialog_img.group(0)
    assert "height=" not in dialog_img.group(0)


def test_focus_section_macros_and_order_loop(app):
    source = _both_template_source(app)
    for name in (
        "sec_problem",
        "sec_process",
        "sec_highlights",
        "sec_run",
        "sec_real",
        "sec_outcome",
        "sec_stack",
        "sec_constraints",
        "sec_next",
        "sec_learnings",
    ):
        assert f"{{% macro {name}" in source, name
    assert "run_block" not in source
    assert "_focus_order" in source
    assert "for _section in _focus_order" in source
    assert "_focus_detail.order" in source


def test_focus_section_heading_order_per_slug(app):
    expected = {
        "aicom": [
            "The problem",
            "How it works",
            "Highlights",
            "Outcome",
            "Stack",
            "Constraints",
            "What's next",
            "Learnings",
        ],
        "aimerge": [
            "The problem",
            "Run it",
            "How it works",
            "Highlights",
            "Outcome",
            "Constraints",
            "What's next",
            "Learnings",
        ],
        "xcall": [
            "Outcome",
            "The problem",
            "How it works",
            "Highlights",
            "Run it",
            "Stack",
            "Constraints",
            "What's next",
            "Learnings",
        ],
        "porla": [
            "Highlights",
            "The problem",
            "Run it",
            "Outcome",
            "Stack",
            "Constraints",
            "What's next",
            "Learnings",
        ],
        "qblog": [
            "The problem",
            "How it works",
            "Constraints",
            "Highlights",
            "Outcome",
            "Stack",
            "What's next",
            "Learnings",
        ],
    }

    def headings_of(section):
        return [
            re.sub(r"<[^>]+>", "", h).strip()
            for h in re.findall(r"<h2[^>]*>(.*?)</h2>", section, re.S)
        ]

    # PROJECT_DETAILS orders are the distinct per-slug token lists.
    import app as app_module

    assert {s: d["order"] for s, d in app_module.PROJECT_DETAILS.items()} == {
        "aicom": [
            "problem",
            "process",
            "highlights",
            "real",
            "outcome",
            "stack",
            "constraints",
            "next",
            "learnings",
        ],
        "aimerge": [
            "problem",
            "run",
            "real",
            "process",
            "highlights",
            "outcome",
            "constraints",
            "next",
            "learnings",
        ],
        "xcall": [
            "outcome",
            "problem",
            "process",
            "highlights",
            "run",
            "stack",
            "constraints",
            "next",
            "learnings",
        ],
        "porla": [
            "highlights",
            "real",
            "problem",
            "run",
            "outcome",
            "stack",
            "constraints",
            "next",
            "learnings",
        ],
        "qblog": [
            "problem",
            "process",
            "constraints",
            "highlights",
            "real",
            "outcome",
            "stack",
            "next",
            "learnings",
        ],
    }
    heading_by_section = {
        "problem": "The problem",
        "process": "How it works",
        "highlights": "Highlights",
        "run": "Run it",
        "outcome": "Outcome",
        "stack": "Stack",
        "constraints": "Constraints",
        "next": "What's next",
        "learnings": "Learnings",
    }
    orders = []
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        headings = headings_of(section)
        assert headings == expected[slug], (slug, headings)
        order = app_module.PROJECT_DETAILS[slug]["order"]
        assert headings == [
            heading_by_section[s]
            for s in order
            if s != "real" and not (slug == "aicom" and s == "run")
        ], slug
        # Real figure position follows its token between heading markers.
        token_positions = []
        for token in order:
            if slug == "aicom" and token == "run":
                continue
            if token == "real":
                if slug == "xcall":
                    continue
                token_positions.append(
                    section.index(f"/static/projects/{slug}-real.webp")
                )
            else:
                token_positions.append(
                    section.index(f">{heading_by_section[token]}</h2>")
                )
        assert token_positions == sorted(token_positions), slug
        # Heading scale by kind: problem/process/run/learnings (round58
        # promotion) stay text-2xl, outcome is text-3xl (round44);
        # highlights/stack/constraints/next: round61 unifies highlights
        # to text-2xl, text-3xl only when highlights leads the order
        # (porla); stack/constraints/next stay text-xl.
        assert (
            '<h2 class="font-serif text-2xl font-bold mb-3">The problem</h2>' in section
        ), slug
        scale_by_heading = {
            "The problem": "text-2xl",
            "How it works": "text-2xl",
            "Highlights": "text-2xl",
            "Run it": "text-2xl",
            "Outcome": "text-3xl",
            "Stack": "text-xl",
            "Constraints": "text-xl",
            "What's next": "text-xl",
            "Learnings": "text-2xl",
        }
        for tag, heading in re.findall(r"(<h2[^>]*>)([^<]+)</h2>", section):
            expected_scale = scale_by_heading[heading.strip()]
            if heading.strip() == "Outcome" and slug == "aicom":
                # Round66: aicom CTA terminal is the sole peak; its
                # Outcome heading demotes to text-2xl.
                expected_scale = "text-2xl"
            other_scale = "text-xl" if expected_scale == "text-2xl" else "text-2xl"
            assert expected_scale in tag, (slug, heading, tag)
            assert other_scale not in tag, (slug, heading, tag)
        orders.append(tuple(headings))
    # All five heading orders are distinct.
    assert len(set(orders)) == 5

    # Unknown slugs use the default order with existing fallbacks: no
    # detail headings, but stack chips still render.
    unknown = make_project(
        title="UniqueTool",
        description="Unique description.",
        image_url="/static/projects/aicom.webp",
        technologies=["Python"],
    )
    html = render_projects(
        app,
        [unknown],
        focus_project=unknown,
        request_path="/projects/uniquetool",
    )
    section = html.split('<section class="mb-10"', 1)[1].split("</section>", 1)[0]
    assert headings_of(section) == []
    assert "Python" in section
    assert "-real.webp" not in section


def test_cover_alt_card_focus_and_dialog(app):
    import app as app_module

    projects = _five_real_projects()
    html = render_projects(app, projects)
    articles = ARTICLE_RE.findall(html)
    for entry in _project_data(html):
        slug = entry["slug"]
        cover_alt = app_module.PROJECT_DETAILS[slug]["cover_alt"]
        assert entry["cover_alt"] == cover_alt, slug
        article = next(a for a in articles if f'data-slug="{slug}"' in a)
        alts = re.findall(r'<img[^>]*alt="([^"]*)"', article, re.S)
        assert cover_alt in alts, (slug, alts)
        assert 'alt=""' not in article
    assert "data.cover_alt ||" in html
    assert (
        "dialogImage.alt = data.cover_alt || "
        "(data.title ? data.title + ' project cover' : '');" in html
    )
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        cover_alt = app_module.PROJECT_DETAILS[slug]["cover_alt"]
        assert f'alt="{cover_alt}"' in section, slug

    # Unknown slugs fall back to "<title> project cover".
    unknown = make_project(
        title="NoDetail Tool", image_url="/static/projects/aicom.webp"
    )
    unknown_html = render_projects(app, [unknown])
    assert _entry(unknown_html, "nodetail-tool")["cover_alt"] == (
        "NoDetail Tool project cover"
    )
    article = ARTICLE_RE.findall(unknown_html)[0]
    assert 'alt="NoDetail Tool project cover"' in article


def test_real_width_per_slug_drives_sizes(app):
    import app as app_module

    expected_widths = {
        "aicom": 672,
        "qblog": 672,
        "porla": 448,
        "aimerge": 640,
    }
    with app.test_request_context("/projects"):
        real_image = app.jinja_env.filters["real_image"]
        for slug, width in expected_widths.items():
            detail = app_module.PROJECT_DETAILS[slug]
            assert "real_sizes" not in detail, slug
            assert detail["real_width"] == width, slug
            assert real_image(slug)["sizes"] == (
                f"(max-width: 767px) 100vw, {width}px"
            ), slug
        # Round44: xcall carries no real-figure config; filter stays {}.
        assert "real_width" not in app_module.PROJECT_DETAILS["xcall"]
        assert real_image("xcall") == {}
    source = (Path(app.root_path) / "app.py").read_text()
    assert '"real_sizes"' not in source
    assert '"real_width"' in source
    # Focus figure display width comes from the injected global.
    with app.test_request_context("/projects"):
        assert app_module.inject_globals()["cover_display_px"] == 672
    template_source = _both_template_source(app)
    assert "{{ cover_display_px }}px" in template_source


def test_section_treatment_constraints_spacing_and_learnings_wrapper(app):
    import app as app_module

    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        # Round53: plain mt-10 constraints wrapper, standalone on
        # every slug (no ruled break).
        assert "mt-10 pt-8 border-t" not in section, slug
        _standalone = re.search(
            r'<div class="mt-10">\s*<h2[^>]*>Constraints</h2>', section
        )
        assert _standalone is not None, slug
        assert "mt-16 pt-10" not in section, slug
        text_at = section.index(app_module.PROJECT_DETAILS[slug]["learnings"])
        if slug == "xcall":
            assert ">Learnings</h2>" in section, slug
            wrapper = 'class="border-l-2 border-gray-300 dark:border-white/20 pl-4"'
            assert wrapper in section, slug
            wrapper_at = section.index(wrapper)
            learnings_at = section.index(">Learnings</h2>")
            next_text_at = section.index(app_module.PROJECT_DETAILS[slug]["next"])
            assert next_text_at < learnings_at < wrapper_at < text_at, slug
            continue
        learnings_at = section.index(">Learnings</h2>")
        if slug == "qblog":
            wrapper_at = section.index("before:content-")
            assert "font-serif italic text-xl text-center" in section, slug
            assert (
                'class="border-l-2 border-gray-300 dark:border-white/20 pl-4"'
                not in section
            ), slug
        else:
            wrapper = 'class="border-l-2 border-gray-300 dark:border-white/20 pl-4"'
            assert wrapper in section, slug
            wrapper_at = section.index(wrapper)
        assert learnings_at < wrapper_at < text_at, slug


def test_og_image_alt_is_cover_alt_for_focus_and_list(app):
    import app as app_module

    def og_alt(html):
        match = re.search(r'property="og:image:alt"[^>]*content="([^"]+)"', html, re.S)
        assert match is not None
        return unescape(match.group(1))

    def twitter_alt(html):
        match = re.search(r'name="twitter:image:alt"[^>]*content="([^"]+)"', html, re.S)
        assert match is not None
        return unescape(match.group(1))

    for title, slug in KNOWN_SLUGS:
        html, _ = _slug_focus_html(app, title, slug)
        expected = app_module.PROJECT_DETAILS[slug]["cover_alt"]
        assert og_alt(html) == expected, slug
        assert twitter_alt(html) == expected, slug

    # List page: first project's cover_alt.
    html = render_projects(app, _five_real_projects())
    assert og_alt(html) == app_module.PROJECT_DETAILS["aicom"]["cover_alt"]
    assert twitter_alt(html) == app_module.PROJECT_DETAILS["aicom"]["cover_alt"]

    # Unknown slug falls back to "<title> project cover".
    unknown = make_project(title="OgFallback", image_url="/static/projects/aicom.webp")
    html = render_projects(
        app,
        [unknown],
        focus_project=unknown,
        request_path="/projects/ogfallback",
    )
    assert og_alt(html) == "OgFallback project cover"


def test_real_figure_gate_is_real_image_presence(app):
    source = _both_template_source(app)
    # Hard-coded slug allowlist is gone; presence of a real image gates it.
    assert (
        "_focus_slug in ['qblog', 'aimerge', 'porla', 'aicom', 'xcall']" not in source
    )
    assert "{% set _real = _focus_slug | real_image %}" in source
    assert "macro sec_real" in source
    assert "real and real.src" in source
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        if slug == "xcall":
            assert "/static/projects/xcall-real.webp" not in section, slug
            assert section.count("<figure") == 1, slug
        else:
            assert f"/static/projects/{slug}-real.webp?v=" in section, slug
            assert f"/static/projects/{slug}-real-sm.webp?v=" in section, slug


def test_structural_variants_bubbles_steps_quote(app):
    import app as app_module

    assert app_module.PROJECT_DETAILS["porla"]["highlights_style"] == "bubbles"
    assert (
        app_module.PROJECT_DETAILS["aicom"]["highlights_style"] == "terminal"
    )  # Round60
    assert app_module.PROJECT_DETAILS["aimerge"]["highlights_style"] == "hunks"
    assert app_module.PROJECT_DETAILS["xcall"]["process_steps"] == [
        "Open xcall.ollayor.uz in your browser",
        "Allow camera and microphone",
        "Press Start to pair with a stranger",
    ]
    assert app_module.PROJECT_DETAILS["qblog"]["learnings_style"] == "quote"

    # porla: highlights render as chat bubbles in a ul/li list. Incoming
    # bubbles stay left/gray; the outgoing Progress bubble is sky/right.
    _, porla = _slug_focus_html(app, "porla", "porla")
    assert "list-disc" not in porla
    assert re.search(
        r'<ul class="space-y-3[^"]*list-none">\s*<li\s+class="max-w-\[85%\]', porla
    )
    bubbles = re.findall(
        r'<li\s+class="(max-w-\[85%\][^"]*)"[^>]*>(.*?)</li>', porla, re.S
    )
    assert len(bubbles) == 3, bubbles
    assert bubbles[0][1] == (
        '<span class="sr-only">Bot:</span>'
        "Freelancing track: e-commerce, SMM, personal brand, Upwork"
    )
    assert "mr-auto" in bubbles[0][0] and "bg-gray-100 dark:bg-white/5" in bubbles[0][0]
    assert bubbles[1][1] == (
        '<span class="sr-only">Bot:</span>'
        "Mentor guidance from experienced practitioners"
    )
    assert "mr-auto" in bubbles[1][0] and "bg-gray-100 dark:bg-white/5" in bubbles[1][0]
    assert "bg-sky-100" not in bubbles[1][0]
    assert bubbles[2][1] == (
        '<span class="sr-only">You:</span>Mentors answer questions without opening another dashboard'
    )
    assert (
        "ml-auto" in bubbles[2][0] and "bg-sky-100 dark:bg-sky-900/40" in bubbles[2][0]
    )
    assert porla.count("bg-sky-100 dark:bg-sky-900/40") == 2

    # xcall: numbered step rows replace the process paragraph, in an ol.
    _, xcall = _slug_focus_html(app, "xCall", "xcall")
    steps_ol = re.search(r"<ol[^>]*>(.*?)</ol>", xcall, re.S)
    assert steps_ol is not None
    assert steps_ol.group(1).count("<li") == 3
    assert "Press Start to pair with a stranger" in steps_ol.group(1)
    assert xcall.count("rounded-full bg-gray-100 dark:bg-white/10") == 3
    for number in (">1</span>", ">2</span>", ">3</span>"):
        assert number in xcall
    assert (
        "Signaling runs on Cloudflare Workers over WebSockets while media stays peer-to-peer."
        not in unescape(xcall)
    )

    # qblog: pull-quote learnings replace the bordered paragraph.
    _, qblog = _slug_focus_html(app, "qblog", "qblog")
    quote = re.search(r"<blockquote><p[^>]*>(.*?)</p></blockquote>", qblog, re.S)
    assert quote is not None
    assert "The boring stack wins" in quote.group(1)
    assert "font-serif italic text-xl text-center" in qblog
    assert "before:content-" in qblog
    assert "before:text-5xl" in qblog

    # Round60: aicom terminal highlights (dark container, markers), no diff block.
    _, aicom = _slug_focus_html(app, "aicom", "aicom")
    assert "aicom reads the staged diff, sends it to a model" in unescape(aicom)
    assert "list-disc" not in aicom
    for line in app_module.PROJECT_DETAILS["aicom"]["highlights"]:
        assert line in aicom, line
    assert "diff-line" not in aicom
    assert "- wip: stuff" not in aicom
    assert (
        aicom.count('<span aria-hidden="true" class="text-emerald-400">▸</span>') == 3
    )
    assert ">01</span>" not in aicom
    assert 'class="border-l-2 border-gray-300 dark:border-white/20 pl-4"' in aicom
    assert "before:content-" not in aicom

    # aimerge: hunk blocks with distinct @@ proposal n/3 @@ headers.
    _, aimerge_section = _slug_focus_html(app, "aimerge", "aimerge")
    assert "list-disc" not in aimerge_section
    for header in (
        "@@ proposal 1/3 @@",
        "@@ proposal 2/3 @@",
        "@@ proposal 3/3 @@",
    ):
        assert aimerge_section.count(header) == 1, header
    assert aimerge_section.count("@@ proposal @@") == 0
    assert aimerge_section.count("text-xs text-rose-700 dark:text-rose-300") == 3
    assert "text-rose-500" not in aimerge_section
    assert (
        aimerge_section.count(
            "border border-rose-300/60 dark:border-rose-400/30 border-l-4 "
            "rounded-r-lg px-4 py-3 font-mono text-base bg-rose-50/60 "
            "dark:bg-rose-400/5"
        )
        == 3
    )
    # Round53: aimerge learnings standalone h2 with bordered wrapper.
    assert 'class="border-l-2 border-gray-300 dark:border-white/20 pl-4"' in (
        aimerge_section
    )
    assert ">Learnings</h2>" in aimerge_section
    assert app_module.PROJECT_DETAILS["aimerge"]["learnings"] in aimerge_section
    assert "before:content-" not in aimerge_section

    # xcall checks / qblog rows variants (ul/li, no disc list).
    _, section = _slug_focus_html(app, "xCall", "xcall")
    assert section.count('aria-hidden="true">✓</span>') == 3
    for phrase in (
        "Your preview shows before anyone joins",
        "Next swaps strangers while the tab stays open",
        "Mic and camera toggles stay visible during the call",
    ):
        assert phrase in section
    _, section = _slug_focus_html(app, "qblog", "qblog")
    for number in (">01</span>", ">02</span>", ">03</span>"):
        assert number in section
    assert section.count("border-b border-gray-200") == 3


def test_highlight_variants_per_slug_markers(app):
    # Round60: aicom terminal: dark container with markers, no diff/numbers.
    _, aicom = _slug_focus_html(app, "aicom", "aicom")
    highlights_at = aicom.index(">Highlights</h2>")
    rows = aicom[highlights_at:].split("Outcome</h2>", 1)[0]
    assert len(re.findall(r"<li[\s>]", rows)) == 3
    for number in (">01</span>", ">02</span>", ">03</span>"):
        assert number not in rows, number
    assert rows.count('<span aria-hidden="true" class="text-emerald-400">▸</span>') == 3
    assert "bg-neutral-900 rounded-xl p-4 font-mono text-sm space-y-2" in rows
    assert "diff-line" not in rows
    assert "text-rose-400" not in rows
    for line in (
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ):
        assert line in rows, line

    # aimerge hunks: distinct @@ headers inside rose bordered blocks.
    _, aimerge_section = _slug_focus_html(app, "aimerge", "aimerge")
    hunk_headers = re.findall(
        r'<p class="text-xs text-rose-700 dark:text-rose-300 mb-1">([^<]+)</p>',
        aimerge_section,
    )
    assert hunk_headers == [
        "@@ proposal 1/3 @@",
        "@@ proposal 2/3 @@",
        "@@ proposal 3/3 @@",
    ]
    assert len(set(hunk_headers)) == 3
    assert aimerge_section.count("border-l-4 rounded-r-lg") == 3
    assert "bg-rose-50/60 dark:bg-rose-400/5" in aimerge_section

    # porla bubbles: sky only on the ml-auto (outgoing Progress) bubble.
    _, porla = _slug_focus_html(app, "porla", "porla")
    sky_bubbles = re.findall(r'class="[^"]*ml-auto bg-sky-100[^"]*"', porla)
    assert len(sky_bubbles) == 1, sky_bubbles
    gray_bubbles = re.findall(r'class="[^"]*mr-auto bg-gray-100[^"]*"', porla)
    assert len(gray_bubbles) == 2, gray_bubbles

    # xcall checks / qblog rows: ul/li, no diff/hunk markers in highlights.
    _, section = _slug_focus_html(app, "xCall", "xcall")
    hl = section.split(">Highlights</h2>", 1)[1].split("Outcome</h2>", 1)[0]
    assert "<ul" in hl and 'aria-hidden="true">✓</span>' in hl
    assert "@@ proposal @@" not in hl
    _, section = _slug_focus_html(app, "qblog", "qblog")
    hl = section.split(">Highlights</h2>", 1)[1].split("Run it</h2>", 1)[0]
    assert "<ul" in hl and ">01</span>" in hl and "border-b" in hl
    assert "@@ proposal @@" not in hl


def test_card_picture_dedupe_and_og_single_loop(app):
    source = _both_template_source(app)
    # OG candidate selection is a single loop with one url assignment.
    assert source.count("{% for _p in _og_candidates %}") == 1
    assert source.count("page_image_ns.url =") == 1
    assert source.count("page_image_ns.alt =") == 1

    # Wide local hero: picture + source + exactly one img.
    hero_html = render_projects(
        app,
        [
            make_project(
                title="PicHero",
                image_url="/static/projects/aicom.webp",
                is_featured=True,
            )
        ],
    )
    hero = ARTICLE_RE.findall(hero_html)[0]
    assert "<picture>" in hero
    assert "<source" in hero
    assert hero.count("<img") == 1

    # Non-local cover: plain img, no picture.
    ext_html = render_projects(
        app, [make_project(title="ExtCard", image_url="https://example.com/a.png")]
    )
    ext = ARTICLE_RE.findall(ext_html)[0]
    assert "<picture>" not in ext
    assert ext.count("<img") == 1
    assert 'src="https://example.com/a.png"' in ext

    # Round49: the card macro delegates to cover_img (no own <img tag);
    # the shared macro carries the single cover <img> in the template.
    macro_src = source.split("{% macro project_card", 1)[1].split("{% endmacro %}", 1)[
        0
    ]
    assert macro_src.count("<img") == 0, macro_src.count("<img")
    assert source.count("{% macro cover_img") == 1
    cover_macro = source.split("{% macro cover_img", 1)[1].split("{% endmacro %}", 1)[0]
    assert cover_macro.count("<img") == 1

    # Local standard (non-wide) cover: picture, no source, one img.
    std_html = render_projects(
        app,
        [
            make_project(
                title="StdHero",
                image_url="/static/projects/aicom.webp",
                is_featured=True,
            ),
            make_project(
                title="StdCard",
                image_url="/static/projects/porla.webp",
                date_added=datetime(2026, 3, 1),
            ),
        ],
    )
    std_card = next(a for a in ARTICLE_RE.findall(std_html) if "StdCard" in a)
    assert "<picture>" in std_card
    assert "<source" not in std_card
    assert std_card.count("<img") == 1
    std_img = re.search(r"<img[^>]*>", std_card, re.S)
    assert std_img is not None and "srcset=" in std_img.group(0)


def test_real_captions_per_slug(app):
    import app as app_module

    expected = {
        "aicom": "aicom, real terminal run",
        "qblog": "ollayor.uz blog — essay index",
        "aimerge": "Example terminal transcript: conflict proposed and resolved (path shortened)",
    }
    for slug, caption in expected.items():
        assert app_module.PROJECT_DETAILS[slug]["real_caption"] == caption, slug
    assert app_module.PROJECT_DETAILS["porla"]["real_caption"].startswith(
        "Porla bot welcome message (Uzbek):"
    )
    assert "real_caption" not in app_module.PROJECT_DETAILS["xcall"]
    for title, slug in KNOWN_SLUGS:
        if slug == "xcall":
            continue
        _, section = _slug_focus_html(app, title, slug)
        caption = app_module.PROJECT_DETAILS[slug]["real_caption"]
        assert caption in unescape(section), slug


def test_round23_list_semantics_all_highlight_variants(app):
    # Every slug's highlights container is a ul with li rows.
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        hl = section.split(">Highlights</h2>", 1)[1]
        # Cut at the next h2 section after highlights.
        hl = re.split(r"<h2[^>]*>", hl, maxsplit=1)[0]
        assert "<ul" in hl, slug
        assert "<li" in hl, slug
        assert "<ul" in hl.split("<li", 1)[0] or "<li" in hl, slug

    # porla: highlights parent is UL; sky bubble carries Progress only.
    _, porla = _slug_focus_html(app, "porla", "porla")
    assert re.search(
        r'<ul class="space-y-3[^"]*">\s*<li\s+class="[^"]*mr-auto[^"]*"[^>]*>'
        r'<span class="sr-only">Bot:</span>'
        r"Freelancing track: e-commerce, SMM, personal brand, Upwork</li>",
        porla,
    )
    sky = re.search(
        r'<li\s+class="[^"]*ml-auto bg-sky-100[^"]*"[^>]*>(.*?)</li>', porla, re.S
    )
    assert sky is not None
    assert sky.group(1) == (
        '<span class="sr-only">You:</span>Mentors answer questions without opening another dashboard'
    )
    gray_inners = re.findall(
        r'<li\s+class="[^"]*mr-auto bg-gray-100[^"]*"[^>]*>(.*?)</li>', porla, re.S
    )
    assert gray_inners == [
        '<span class="sr-only">Bot:</span>'
        "Freelancing track: e-commerce, SMM, personal brand, Upwork",
        '<span class="sr-only">Bot:</span>'
        "Mentor guidance from experienced practitioners",
    ]

    # xcall: process steps parent is OL.
    _, xcall = _slug_focus_html(app, "xCall", "xcall")
    assert re.search(r"<ol[^>]*>\s*<li", xcall)

    # qblog: learnings quote sits inside a blockquote.
    _, qblog = _slug_focus_html(app, "qblog", "qblog")
    assert re.search(
        r"<blockquote><p[^>]*>The boring stack wins.*?</p></blockquote>",
        qblog,
        re.S,
    )


def test_round23_aicom_diff_lines_and_no_run_token(app):
    import app as app_module

    detail = app_module.PROJECT_DETAILS["aicom"]
    assert detail["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    assert "run" not in detail["order"]
    _, section = _slug_focus_html(app, "aicom", "aicom")
    for line in detail["highlights"]:
        assert line in section, line
    assert ">Run it</h2>" not in section
    # Old highlights phrases no longer render in the diff block.
    assert "Works from the terminal you already use" not in section


def test_round23_xcall_checks_disjoint_and_qblog_rows(app):
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    xcall = app_module.PROJECT_DETAILS["xcall"]
    assert xcall["highlights_style"] == "checks"
    assert xcall["highlights"] == [
        "Your preview shows before anyone joins",
        "Next swaps strangers while the tab stays open",
        "Mic and camera toggles stay visible during the call",
    ]
    others = " ".join(
        norm(t)
        for t in [
            xcall["why"],
            xcall["problem"],
            xcall["process"],
            *xcall["process_steps"],
        ]
    )
    for highlight in xcall["highlights"]:
        assert norm(highlight) not in others, highlight
    for fragment in xcall["process_steps"]:
        assert norm(fragment) not in norm(" ".join(xcall["highlights"]))

    qblog = app_module.PROJECT_DETAILS["qblog"]
    assert qblog["highlights_style"] == "rows"
    assert qblog["outcome"] == (
        "From draft to published in one push, with nothing else to tend."
    )


def test_round24_aimerge_hunk_labels_and_tiles_disjoint(app):
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    # Proposal 3/3 covers the interactive default; --auto lives
    # in the run lines instead.
    assert aimerge["highlights"] == [
        {
            "label": "@@ proposal 1/3 @@",
            "text": "Your working tree stays exactly as git left it until you decide",
        },
        {
            "label": "@@ proposal 2/3 @@",
            "text": "A repo-wide queue of conflicts clears in one batch pass",
        },
        {
            "label": "@@ proposal 3/3 @@",
            "text": "Wrong answers loop back to the prompt, files untouched",
        },
    ]
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    headers = re.findall(
        r'<p class="text-xs text-rose-700 dark:text-rose-300 mb-1">([^<]+)</p>',
        section,
    )
    assert headers == [
        "@@ proposal 1/3 @@",
        "@@ proposal 2/3 @@",
        "@@ proposal 3/3 @@",
    ]
    assert len(set(headers)) == 3
    for item in aimerge["highlights"]:
        # Assert against the unescaped section text.
        assert item["text"] in unescape(section)

    # No stats field: outcome band renders the sentence only, no tile grid.
    assert "stats" not in aimerge
    assert "grid-cols-1 min-[480px]:grid-cols-3 gap-4" not in section
    assert ">Interactive</p>" not in section
    assert aimerge["outcome"] in section
    assert ">Outcome</h2>" in section
    # Outcome stays disjoint from highlights/process (normalized).
    outcome = norm(aimerge["outcome"])
    combined_sources = norm(
        " ".join(
            [aimerge["process"]]
            + [h["text"] for h in aimerge["highlights"]]
            + [h["label"] for h in aimerge["highlights"]]
        )
    )
    assert outcome not in combined_sources


def test_round24_porla_bubbles_speaker_prefixes_and_outcomes(app):
    import app as app_module

    porla_detail = app_module.PROJECT_DETAILS["porla"]
    assert porla_detail["highlights"] == [
        {
            "text": "Freelancing track: e-commerce, SMM, personal brand, Upwork",
            "side": "incoming",
        },
        {
            "text": "Mentor guidance from experienced practitioners",
            "side": "incoming",
        },
        {
            "text": "Mentors answer questions without opening another dashboard",
            "side": "outgoing",
        },
    ]
    assert porla_detail["outcome"] == (
        "Teachers see results the moment a quiz ends — nothing to export or forward."
    )
    _, porla = _slug_focus_html(app, "porla", "porla")
    sky = re.search(
        r'<li\s+class="[^"]*ml-auto bg-sky-100[^"]*"[^>]*>(.*?)</li>', porla, re.S
    )
    assert sky is not None
    assert "Mentors answer questions without opening another dashboard" in sky.group(1)
    assert '<span class="sr-only">You:</span>' in sky.group(1)
    gray_inners = re.findall(
        r'<li\s+class="[^"]*mr-auto bg-gray-100[^"]*"[^>]*>(.*?)</li>', porla, re.S
    )
    assert len(gray_inners) == 2
    assert "Freelancing track" in gray_inners[0]
    assert '<span class="sr-only">Bot:</span>' in gray_inners[0]
    assert "Mentor guidance" in gray_inners[1]
    assert '<span class="sr-only">Bot:</span>' in gray_inners[1]
    # porla figcaption (translated welcome + Start) unchanged.
    assert porla_detail["real_caption"] == (
        "Porla bot welcome message (Uzbek): 'Welcome to Porla "
        "freelancing courses — press Start to begin.' (whitespace trimmed)"
    )
    assert "Welcome to Porla" in unescape(porla)
    assert "press Start to begin" in unescape(porla)

    qblog = app_module.PROJECT_DETAILS["qblog"]
    assert qblog["outcome"] == (
        "From draft to published in one push, with nothing else to tend."
    )
    assert "One deploy ships the whole site" not in qblog["outcome"]
    assert "Mentors check scores" not in porla_detail["outcome"]
    # No template override reintroduces the old outcome copy.
    source = _both_template_source(app)
    assert "One deploy ships the whole site" not in source
    assert "Mentors check scores in the same thread" not in source
    assert (
        "{% set _focus_outcome_text = (_focus_detail.outcome if _focus_detail else '') %}"
        in source
    )


def test_round24_dead_code_removed_and_real_figure_onerror(app, monkeypatch):
    import app as app_module

    # Round51: aicom uses rows highlights; no diff_lines key, no run token.
    aicom = app_module.PROJECT_DETAILS["aicom"]
    assert "diff_lines" not in aicom
    assert "run" not in aicom["order"]
    assert aicom["highlights"]

    # list-disc fallback branch removed from the template source.
    source = _both_template_source(app)
    assert "list-disc" not in source

    # Unknown style falls through to rows rendering.
    monkeypatch.setitem(
        app_module.PROJECT_DETAILS,
        "unknowntool",
        {
            "tagline": "unknowntool — mystery tool",
            "claim": "A mystery tool claim.",
            "why": "For mystery users.",
            "problem": "Mystery problem text.",
            "process": "Mystery process text.",
            "highlights": ["First mystery row", "Second mystery row"],
            "next": "Mystery next step.",
            "outcome": "Mystery outcome text.",
            "accent": "#ffffff",
            "cover_alt": "Mystery cover",
            "constraints": "Mystery constraint one. Mystery constraint two.",
            "learnings": "Mystery learning.",
            "order": [
                "problem",
                "process",
                "highlights",
                "outcome",
                "stack",
                "constraints",
                "next",
                "learnings",
            ],
        },
    )
    unknown = make_project(
        title="unknowntool",
        description="DB description.",
        image_url=None,
        technologies=["Python"],
    )
    html = render_projects(
        app,
        [unknown],
        focus_project=unknown,
        request_path="/projects/unknowntool",
    )
    section = _focus_section(html)
    assert "list-disc" not in html
    assert ">01</span>" in section
    assert ">02</span>" in section
    assert section.count("border-b border-gray-200") == 2
    assert "First mystery row" in section
    assert "Second mystery row" in section

    # Real figure: failed load removes the whole figure (caption too).
    # Card/focus cover imgs keep this.remove().
    assert source.count("onerror=\"this.closest('figure').remove()\"") == 1
    for title, slug in KNOWN_SLUGS:
        if slug == "xcall":
            continue
        _, slug_section = _slug_focus_html(app, title, slug)
        real_img = re.search(
            rf'<img[^>]*alt="{re.escape(app_module.PROJECT_DETAILS[slug]["real_alt"])}"[^>]*>',
            slug_section,
            re.S,
        )
        assert real_img is not None, slug
        assert "onerror=\"this.closest('figure').remove()\"" in real_img.group(0), slug
        assert slug_section.count("this.closest('figure').remove()") == 1, slug
    # Round49: card + focus covers share cover_img, so the literal
    # this.remove() onerror appears once (inside that macro).
    assert source.count('onerror="this.remove()"') == 1


def test_round24_xcall_highlights_unchanged(app):
    import app as app_module

    xcall = app_module.PROJECT_DETAILS["xcall"]
    assert xcall["highlights"] == [
        "Your preview shows before anyone joins",
        "Next swaps strangers while the tab stays open",
        "Mic and camera toggles stay visible during the call",
    ]
    _, section = _slug_focus_html(app, "xCall", "xcall")
    for phrase in xcall["highlights"]:
        assert phrase in section


def test_round25_copy_echoes_disjoint_from_process_and_why():
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    qblog = app_module.PROJECT_DETAILS["qblog"]
    assert qblog["highlights"][0] == "Project deep-dives next to the essays"
    q_others = norm(" ".join([qblog["why"], qblog["problem"], qblog["process"]]))
    assert norm(qblog["highlights"][0]) not in q_others

    aicom = app_module.PROJECT_DETAILS["aicom"]
    assert aicom["highlights"][2] == "Works on the branch you are already on"
    a_others = norm(" ".join([aicom["why"], aicom["problem"], aicom["process"]]))
    assert norm(aicom["highlights"][2]) not in a_others

    xcall = app_module.PROJECT_DETAILS["xcall"]
    assert xcall["highlights"][0] == "Your preview shows before anyone joins"
    x_others = norm(
        " ".join(
            [
                xcall["why"],
                xcall["problem"],
                xcall["process"],
                *xcall["process_steps"],
            ]
        )
    )
    assert norm(xcall["highlights"][0]) not in x_others


def test_round28_porla_framed_wrapper_class(app):
    import app as app_module

    expected = (
        "mt-8 bg-white dark:bg-neutral-900 rounded-2xl p-2 "
        "ring-1 ring-gray-200 dark:ring-white/10"
    )
    porla = app_module.PROJECT_DETAILS["porla"]
    assert porla.get("figure_variant") == "framed"
    _, section = _slug_focus_html(app, "porla", "porla")
    assert f'class="{expected}"' in section


def test_round25_motion_cues_css_and_classes(app):
    html = render_projects(app, [make_project(title="MotionProj")])
    assert "@media (prefers-reduced-motion: no-preference)" in html
    assert "@keyframes pu-fade-up" in html
    assert "@keyframes pu-pulse" in html
    # Round55: dead diff branch + its CSS removed (aicom uses rows).
    assert ".diff-line" not in html
    assert ".bubble-in { animation: pu-fade-up .4s ease-out both; }" in html
    assert ".bubble-in:nth-child(2) { animation-delay: 60ms; }" in html
    assert ".bubble-in:nth-child(3) { animation-delay: 120ms; }" in html
    assert ".bubble-in:nth-child(4) { animation-delay: 180ms; }" in html
    assert ".step-pulse { animation: pu-pulse 2.2s ease-in-out 2; }" in html

    _, aicom = _slug_focus_html(app, "aicom", "aicom")
    assert aicom.count("diff-line") == 0  # Round51: rows, no diff lines
    _, porla = _slug_focus_html(app, "porla", "porla")
    assert porla.count("bubble-in") == 3
    _, xcall = _slug_focus_html(app, "xCall", "xcall")
    assert xcall.count("step-pulse") == 3


def test_round25_slot_constants_centered(app):
    import app as app_module

    assert app_module.HERO_SLOT_PX == 896
    assert app_module.CARD_SLOT_PX == 448
    assert app_module.COVER_DISPLAY_PX == 672
    with app.test_request_context("/projects"):
        globals_ = app_module.inject_globals()
    assert globals_["hero_slot_px"] == 896
    assert globals_["card_slot_px"] == 448
    assert globals_["cover_display_px"] == 672

    template_source = _both_template_source(app)
    assert "896px" not in template_source
    assert "448px" not in template_source
    assert "672px" not in template_source
    assert "{{ hero_slot_px }}px" in template_source
    assert "{{ card_slot_px }}px" in template_source
    assert "{{ cover_display_px }}px" in template_source

    app_source = (Path(app.root_path) / "app.py").read_text()
    assert app_source.count("672") == 1
    assert '.get("real_width", COVER_DISPLAY_PX)' in app_source


def test_round25_hunk_fallback_distinct_for_plain_strings(app, monkeypatch):
    import app as app_module

    original = app_module.PROJECT_DETAILS["aimerge"]
    monkeypatch.setitem(
        app_module.PROJECT_DETAILS,
        "aimerge",
        {**original, "highlights": ["Plain first row", "Plain second row"]},
    )
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    headers = re.findall(
        r'<p class="text-xs text-rose-700 dark:text-rose-300 mb-1">([^<]+)</p>',
        section,
    )
    assert headers == ["@@ proposal 1 @@", "@@ proposal 2 @@"]


def test_round25_nav_theme_toggle_contrast(app):
    html = render_projects(app, [make_project()])
    toggle = re.search(r'id="theme-toggle"[^>]*class="([^"]+)"', html, re.S)
    assert toggle is not None
    assert "text-gray-600" in toggle.group(1)
    assert "dark:text-gray-400" in toggle.group(1)
    assert "text-gray-500" not in toggle.group(1)
    nav_source = (Path(app.root_path) / "templates" / "_nav.html").read_text()
    assert "text-gray-500" not in nav_source


def test_round26_width_single_source_breakout_styles_and_closings(app):
    import app as app_module

    # Round49: closing deleted for aicom and aimerge.
    expected_closings = {
        "qblog": "New essays land here first.",
        "xcall": "Your next stranger is one click away.",
        "porla": "Homework happens in the thread now.",
    }
    removed_closings = {
        "aicom": "Ship the message, keep the flow.",
        "aimerge": "Conflicts proposed, not fought.",
    }
    breakout_slugs = set()
    for slug, detail in app_module.PROJECT_DETAILS.items():
        # real_width is the single width source; layout/framing classes
        # are computed in the template.
        assert "real_sizes" not in detail, slug
        if slug == "xcall":
            assert "figure_variant" not in detail, slug
        else:
            assert detail.get("figure_variant") == (
                "framed"
                if slug == "porla"
                else ("breakout" if slug == "aimerge" else "standard")
            ), slug
        if detail.get("figure_variant") == "breakout":
            breakout_slugs.add(slug)
        if slug in expected_closings:
            assert detail["closing"] == expected_closings[slug], slug
        else:
            assert "closing" not in detail, slug
    assert breakout_slugs == {"aimerge"}

    for title, slug in KNOWN_SLUGS:
        detail = app_module.PROJECT_DETAILS[slug]
        html, section = _slug_focus_html(app, title, slug)
        width = detail.get("real_width")
        if slug == "xcall":
            assert section.count("<figure") == 1, slug
            assert "width:min(" not in section, slug
        elif detail.get("figure_variant") == "breakout":
            assert f'style="width:min({width}px, calc(100vw - 3rem))"' in section, slug
        else:
            assert f'style="max-width:{width}px"' in section, slug
        # Closing line: centered serif italic, after sections, before CTA.
        # Round49: aicom/aimerage render no closing line at all.
        if slug in removed_closings:
            assert removed_closings[slug] not in section, slug
            continue
        assert detail["closing"] in section, slug
        assert (
            '<p class="font-serif italic text-xl text-center mt-14">'
            f"{detail['closing']}</p>" in section
        ), slug
        main_at = html.index('id="main-content"')
        assert html.index(detail["closing"]) < html.index(detail["cta"]), slug
        assert main_at < html.index(detail["closing"]), slug

    # Index page renders no closing lines.
    plain = render_projects(app, _five_real_projects(), essay_count=13)
    plain_main = plain.split('id="project-dialog"', 1)[0]
    for closing in expected_closings.values():
        assert closing not in plain_main, closing


def test_round26_section_variation_merges(app):
    import app as app_module

    details = app_module.PROJECT_DETAILS
    # Round53: aicom constraints standalone after Stack (token kept).
    # Round57: aicom next is its own standalone What's next section
    # before Learnings (no merged Next: paragraph in Learnings).
    order = details["aicom"]["order"]
    assert "constraints" in order and "next" in order
    _, aicom = _slug_focus_html(app, "aicom", "aicom")
    assert '<h2 class="font-serif text-xl font-bold mb-3">Constraints</h2>' in aicom
    assert ">Constraints</h3>" not in aicom
    assert ">What's next</h2>" in aicom
    stack_at = aicom.index(">Stack</h2>")
    cons_at = aicom.index(details["aicom"]["constraints"])
    learnings_at = aicom.index(">Learnings</h2>")
    assert stack_at < cons_at < learnings_at
    assert cons_at < aicom.index(">What's next</h2>") < learnings_at
    assert aicom.index(details["aicom"]["next"]) < learnings_at
    # xcall: learnings standalone at the end of its order.
    assert details["xcall"]["order"][-1] == "learnings"
    _, xcall = _slug_focus_html(app, "xCall", "xcall")
    assert '<h2 class="font-serif text-2xl font-bold mb-3">Learnings</h2>' in xcall
    assert ">Learnings</h3>" not in xcall
    x_next_at = xcall.index(">What's next</h2>")
    learnings_at = xcall.index(details["xcall"]["learnings"])
    closing_at = xcall.index(details["xcall"]["closing"])
    assert x_next_at < learnings_at < closing_at
    for slug, detail in details.items():
        assert not detail.get("merge_constraints"), slug
        assert not detail.get("merge_learnings"), slug


def test_round26_spacing_unify_sec_wrappers(app):
    source = _both_template_source(app)
    region = source[
        source.index("{% macro sec_problem") : source.index("{% macro link_labels")
    ]
    # Section h2s carry no mt-8; wrappers carry the spacing by kind.
    for tag in re.findall(r"<h2[^>]*>", region):
        assert "mt-8" not in tag, tag
    expected_wrapper = {
        "sec_problem": "mt-10",
        "sec_process": "mt-10",
        "sec_highlights": "mt-8",
        "sec_run": "mt-10",
        "sec_outcome": "mt-12",
        "sec_stack": "mt-8",
        "sec_constraints": "mt-10",
        "sec_next": "mt-8",
        "sec_learnings": "mt-8",
    }
    for name, wrapper in expected_wrapper.items():
        body = region.split(f"{{% macro {name}", 1)[1].split("{% endmacro %}", 1)[0]
        assert f'class="{wrapper}' in body, name
    # Rendered: no section h2 carries mt-8 on any slug page.
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        for tag in re.findall(r"<h2[^>]*>", section):
            assert "mt-8" not in tag, (slug, tag)
        assert 'class="mt-10' in section, slug


def test_round26_qblog_outcome_disjoint_and_aimerge_no_stats(app):
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    qblog = app_module.PROJECT_DETAILS["qblog"]
    assert qblog["outcome"] == (
        "From draft to published in one push, with nothing else to tend."
    )
    outcome = norm(qblog["outcome"])
    assert "fast" not in outcome
    sources = [qblog["problem"], qblog["process"], *qblog["highlights"]]
    combined = norm(" ".join(sources))
    assert outcome not in combined
    assert combined not in outcome
    for text in sources:
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            sentence = norm(sentence)
            if sentence:
                assert sentence not in outcome, sentence
                assert outcome not in sentence, sentence
    tile = qblog["stats"][0]
    assert norm(f"{tile['value']} {tile['label']}") not in outcome

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert "stats" not in aimerge
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    assert "grid-cols-1 min-[480px]:grid-cols-3 gap-4" not in section
    assert "grid-cols-3" not in section
    assert ">Outcome</h2>" in section
    assert aimerge["outcome"] in section


def test_round27_copy_xcall_highlights_and_aicom_diff_line(app):
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    xcall = app_module.PROJECT_DETAILS["xcall"]
    assert xcall["highlights"] == [
        "Your preview shows before anyone joins",
        "Next swaps strangers while the tab stays open",
        "Mic and camera toggles stay visible during the call",
    ]
    assert xcall["highlights_style"] == "checks"
    # Highlights stay disjoint from why/problem/process/steps in both
    # substring directions.
    sources = [
        xcall["why"],
        xcall["problem"],
        xcall["process"],
        *xcall["process_steps"],
    ]
    for highlight in xcall["highlights"]:
        for source in sources:
            assert norm(highlight) not in norm(source), (highlight, source)
            assert norm(source) not in norm(highlight), (highlight, source)
    _, section = _slug_focus_html(app, "xCall", "xcall")
    for highlight in xcall["highlights"]:
        assert highlight in section
        assert (
            section.count(f'aria-hidden="true">✓</span><span>{highlight}</span>') == 1
        )

    aicom = app_module.PROJECT_DETAILS["aicom"]
    assert aicom["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    _, aicom_section = _slug_focus_html(app, "aicom", "aicom")
    assert "+ staged scope only: what you added, nothing else" not in aicom_section
    assert "+ atomic: one command, one commit" not in aicom_section
    # qblog outcome unchanged.
    assert app_module.PROJECT_DETAILS["qblog"]["outcome"] == (
        "From draft to published in one push, with nothing else to tend."
    )


def test_round27_width_truth_breakout_flag_and_template_literals(app):
    import app as app_module

    details = app_module.PROJECT_DETAILS
    assert details["porla"]["real_width"] == 448
    assert details["aimerge"]["real_width"] == 640
    assert "real_width" not in details["xcall"]
    assert details["aicom"]["real_width"] == 672
    assert details["qblog"]["real_width"] == 672
    for slug, detail in details.items():
        if slug == "xcall":
            assert "figure_variant" not in detail, slug
        else:
            assert detail.get("figure_variant") == (
                "framed"
                if slug == "porla"
                else ("breakout" if slug == "aimerge" else "standard")
            ), slug
    assert {s for s, d in details.items() if d.get("figure_variant") == "breakout"} == {
        "aimerge",
    }

    source = _both_template_source(app)
    for literal in ("672px", "896px", "448px"):
        assert literal not in source, literal
    assert "else 672" not in source
    assert "figure_variant" in source
    assert "relative left-1/2 -translate-x-1/2" in source
    assert "cover_display_px" in source

    for title, slug in KNOWN_SLUGS:
        detail = details[slug]
        _, section = _slug_focus_html(app, title, slug)
        if slug == "xcall":
            assert section.count("<figure") == 1, slug
            assert 'class="mt-8 relative left-1/2 -translate-x-1/2"' not in section, (
                slug
            )
        elif detail.get("figure_variant") == "breakout":
            assert 'class="mt-8 relative left-1/2 -translate-x-1/2"' in section, slug
            assert (
                f'style="width:min({detail["real_width"]}px, calc(100vw - 3rem))"'
                in section
            ), slug
        else:
            assert f'style="max-width:{detail["real_width"]}px"' in section, slug
    _, qblog_section = _slug_focus_html(app, "qblog", "qblog")
    assert "sm:translate-x-6" not in qblog_section


def test_round27_multi_stat_grid_branch_renders_both_tiles(app, monkeypatch):
    import app as app_module

    original = app_module.PROJECT_DETAILS["aicom"]
    monkeypatch.setitem(
        app_module.PROJECT_DETAILS,
        "aicom",
        {
            **original,
            "stats": [
                {"value": "AlphaVal", "label": "alpha label"},
                {"value": "BetaVal", "label": "beta label"},
            ],
        },
    )
    _, section = _slug_focus_html(app, "aicom", "aicom")
    assert "grid-cols-1 min-[480px]:grid-cols-3 gap-4" in section
    assert 'class="text-center mt-4"' not in section
    assert ">AlphaVal</p>" in section
    assert ">alpha label</p>" in section
    assert ">BetaVal</p>" in section
    assert ">beta label</p>" in section


def test_round27_section_wrapper_gaps_by_kind(app):
    _, section = _slug_focus_html(app, "qblog", "qblog")
    # Round49: qblog drops Run it and What's next tokens.
    expected = {
        "The problem": "mt-10",
        "How it works": "mt-10",
        "Constraints": "mt-10",
        "Highlights": "mt-8",
        "Outcome": "mt-12",
        "Stack": "mt-8",
        "Learnings": "mt-8",
    }
    for heading, wrapper in expected.items():
        match = re.search(
            rf'<div class="([^"]*)"[^>]*>\s*<h2[^>]*>{re.escape(heading)}</h2>',
            section,
        )
        assert match is not None, heading
        assert match.group(1).startswith(wrapper), (heading, match.group(1))
        if heading == "Constraints":
            # Round59: exactly mt-10, no pt-8/border-t ruled special.
            assert match.group(1) == "mt-10", match.group(1)
    assert "mt-10 pt-8 border-t" not in section
    # h2 margins uniform.
    for tag in re.findall(r"<h2[^>]*>", section):
        assert "mb-3" in tag, tag
    assert '<h2 class="font-serif text-3xl font-bold mb-3">Outcome</h2>' in section


def test_round27_dialog_off_slug_pages(app):
    focus = make_project(
        title="xCall",
        description="DB description.",
        image_url="/static/projects/xcall.webp",
        technologies=["WebRTC"],
    )
    slug_html = render_projects(
        app,
        [focus],
        focus_project=focus,
        request_path="/projects/xcall",
    )
    assert "<dialog" not in slug_html
    assert 'id="project-data"' not in slug_html
    assert 'id="project-dialog"' not in slug_html.split("<script", 1)[0]

    index_html = render_projects(app, [focus])
    assert "<dialog" in index_html
    assert 'id="project-dialog"' in index_html
    assert len(_project_data(index_html)) == 1


def test_round27_gray500_absent_projects_nav_base_and_rendered(app):
    # Round55: gray-500 pairs live only in projects.html highlight
    # numbers; nav/base stay gray-500-free and the unknown-slug index
    # renders none (no highlights rows).
    for name in ("_nav.html", "base.html"):
        source = (Path(app.root_path) / "templates" / name).read_text()
        assert "text-gray-500" not in source, name
    index_html = render_projects(app, [make_project(title="Alpha")])
    # Card chrome carries the two always-rendered round55 pairs
    # (fallback initial letter + title arrow); no row numbers here.
    assert index_html.count("text-gray-500") == 2
    _, slug_html = _slug_focus_html(app, "aicom", "aicom")
    # Round60: aicom terminal highlights drop the gray-500 row numbers.
    assert slug_html.count("text-gray-500") == 0


def test_round33_aimerge_transcript_dims_and_caption(app):
    import app as app_module

    with app.test_request_context("/projects"):
        image_dims = app.jinja_env.filters["image_dims"]
        # Round-33 PIL transcript (1200w canvas): dims come from the
        # files via the filter, never hardcoded here.
        std_dims = image_dims("/static/projects/aimerge-real.webp")
        sm_dims = image_dims("/static/projects/aimerge-real-sm.webp")
        assert std_dims[0] == 1200, std_dims
        assert sm_dims[0] == 672, sm_dims
        assert sm_dims[1] == round(std_dims[1] * 672 / std_dims[0]), (
            std_dims,
            sm_dims,
        )
        real_image = app.jinja_env.filters["real_image"]
        aimerge = real_image("aimerge")
        assert (aimerge["width"], aimerge["height"]) == std_dims
        assert " 672w," in aimerge["srcset"]
        assert aimerge["srcset"].endswith(f" {std_dims[0]}w")
        assert aimerge["sizes"] == "(max-width: 767px) 100vw, 640px"
    assert (
        app_module.PROJECT_DETAILS["aimerge"]["real_caption"]
        == "Example terminal transcript: conflict proposed and resolved (path shortened)"
    )
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    assert (
        ">Example terminal transcript: conflict proposed and resolved (path shortened)</figcaption>"
        in section
    )


def test_round27_aicom_cover_no_window_chrome(app):
    source = (
        Path(app.root_path) / "scripts" / "generate_project_covers.py"
    ).read_text()
    region = source.split("def cover_aicom", 1)[1].split("def cover_qblog", 1)[0]
    assert "panel(img," not in region
    assert "aicom — diff to message" not in region
    assert "panel_frame(img, box)" in region
    with app.test_request_context("/projects"):
        image_dims = app.jinja_env.filters["image_dims"]
        assert image_dims("/static/projects/aicom.webp") == (1600, 1000)
        assert image_dims("/static/projects/aicom-hero.webp") == (1600, 686)
        assert image_dims("/static/projects/aicom-sm.webp") == (828, 518)
        assert image_dims("/static/projects/aicom-md.webp") == (1024, 640)
        assert image_dims("/static/projects/aicom-xs.webp") == (448, 280)
        assert image_dims("/static/projects/aicom-hero-md.webp") == (896, 384)


def test_round33_aimerge_transcript_alt_and_applied_line_ink(app):
    import app as app_module

    with app.test_request_context("/projects"):
        image_dims = app.jinja_env.filters["image_dims"]
        std_dims = image_dims("/static/projects/aimerge-real.webp")
        sm_dims = image_dims("/static/projects/aimerge-real-sm.webp")
        assert sm_dims[0] == 672, sm_dims
        real = app.jinja_env.filters["real_image"]("aimerge")
        assert (real["width"], real["height"]) == std_dims
        assert " 672w," in real["srcset"]
        assert real["srcset"].endswith(f" {std_dims[0]}w")
    assert app_module.PROJECT_DETAILS["aimerge"]["real_alt"] == (
        "Example terminal transcript showing a merge conflict, AI proposal applied, "
        "and processing completed; local path shortened"
    )
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    assert (
        'alt="Example terminal transcript showing a merge conflict, AI proposal '
        'applied, and processing completed; local path shortened"' in section
    )
    assert "redacted" not in section
    # Pixel readback (round-52 core crop): INFO: AI suggestion
    # applied is crop-relative line 16 (24px top pad + 36px
    # pitch), renders in full; ink must span past x=260.
    from PIL import Image

    img = Image.open(
        Path(app.root_path) / "static" / "projects" / "aimerge-real.webp"
    ).convert("L")
    assert img.size == std_dims
    band_top = 24 + 16 * 36
    band = img.crop((48, band_top, std_dims[0] - 48, band_top + 36))
    assert sum(1 for value in band.getdata() if value > 150) > 80
    tail = img.crop((260, band_top, 700, band_top + 36))
    assert sum(1 for value in tail.getdata() if value > 150) > 20


def test_round28_copy_disjoint_qblog_xcall_aicom_aimerge():
    import app as app_module

    details = app_module.PROJECT_DETAILS
    qblog = details["qblog"]
    assert qblog["constraints"] == (
        "No comments or accounts by design — the surface stays small."
    )
    assert qblog["next"] == "More essays; the template keeps getting out of the way."
    assert qblog["learnings"] == (
        "The boring stack wins: fewer moving parts meant everything "
        "stayed maintainable while everything around it changed."
    )
    assert qblog["outcome"] == (
        "From draft to published in one push, with nothing else to tend."
    )
    combined = " ".join(
        [
            qblog["constraints"],
            qblog["next"],
            qblog["learnings"],
            qblog["outcome"],
        ]
    )
    assert combined.count("fast") == 0
    assert combined.count("light") == 0
    assert "light" not in qblog["outcome"]

    xcall = details["xcall"]
    assert xcall["highlights"][2] == (
        "Mic and camera toggles stay visible during the call"
    )
    assert (
        xcall["outcome"]
        == "Two people, one tab each, talking. Strangers stay strangers: no names, no profiles."
    )

    # The replaced diff line was index 3 ("+ message format ...").
    assert details["aicom"]["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    assert details["aimerge"]["run"] == [
        "$ git merge feature-branch",
        "$ aimerge",
        "# unattended: aimerge --auto",
        "INFO: AI suggestion applied.",
    ]


def test_round28_merged_h3_labels(app):
    import app as app_module

    # Round53: aicom constraints standalone text-xl h2 (no h3);
    # xcall learnings stay a standalone text-xl h2.
    h2_constraints = '<h2 class="font-serif text-xl font-bold mb-3">Constraints</h2>'
    h2_learnings = '<h2 class="font-serif text-2xl font-bold mb-3">Learnings</h2>'
    _, aicom = _slug_focus_html(app, "aicom", "aicom")
    assert h2_constraints in aicom
    assert ">Constraints</h3>" not in aicom
    assert (
        aicom.index(">Stack</h2>")
        < aicom.index(app_module.PROJECT_DETAILS["aicom"]["constraints"])
        < aicom.index(">Learnings</h2>")
    )
    _, xcall = _slug_focus_html(app, "xCall", "xcall")
    assert h2_learnings in xcall
    assert ">Learnings</h3>" not in xcall
    assert (
        xcall.index(">What's next</h2>")
        < xcall.index(h2_learnings)
        < xcall.index(app_module.PROJECT_DETAILS["xcall"]["learnings"])
    )


def test_round28_per_slug_cta_and_qblog_closing(app):
    import app as app_module

    expected_ctas = {
        "aicom": "Ship your next commit without the stall.",
        "qblog": "Essays first, platform second.",
        "xcall": "Bring strangers face to face in your product.",
        "porla": "Lessons that live where students already are.",
        "aimerge": "Let the tool propose, you dispose.",
    }
    for slug, cta in expected_ctas.items():
        assert app_module.PROJECT_DETAILS[slug]["cta"] == cta, slug
    for title, slug in KNOWN_SLUGS:
        html, _ = _slug_focus_html(app, title, slug)
        heading = re.search(
            rf"<h2[^>]*>\s*{re.escape(expected_ctas[slug])}\s*</h2>", html
        )
        assert heading is not None, slug
        assert "Have an idea that needs building?" not in html, slug

    index_html = render_projects(app, _five_real_projects(), essay_count=13)
    assert "Have an idea that needs building?" in index_html
    for cta in expected_ctas.values():
        assert cta not in index_html, cta

    assert app_module.PROJECT_DETAILS["qblog"]["closing"] == (
        "New essays land here first."
    )
    _, qblog_section = _slug_focus_html(app, "qblog", "qblog")
    assert "New essays land here first." in qblog_section


def test_round28_width_truth_final(app):
    import app as app_module

    app_source = (Path(app.root_path) / "app.py").read_text()
    assert "figure_class" not in app_source
    template_source = _both_template_source(app)
    assert "figure_class" not in template_source
    assert "figure_variant" in template_source
    assert "real.figure_variant == 'framed'" in template_source

    expected_wrappers = {
        "aicom": "mt-8",
        "qblog": "mt-8",
        "xcall": "mt-8 relative left-1/2 -translate-x-1/2",
        "porla": (
            "mt-8 bg-white dark:bg-neutral-900 rounded-2xl p-2 "
            "ring-1 ring-gray-200 dark:ring-white/10"
        ),
        "aimerge": "mt-8 relative left-1/2 -translate-x-1/2",
    }
    for slug, detail in app_module.PROJECT_DETAILS.items():
        assert "figure_class" not in detail, slug
        if slug == "xcall":
            assert "figure_variant" not in detail, slug
        else:
            assert detail.get("figure_variant") == (
                "framed"
                if slug == "porla"
                else ("breakout" if slug == "aimerge" else "standard")
            ), slug
    for title, slug in KNOWN_SLUGS:
        detail = app_module.PROJECT_DETAILS[slug]
        _, section = _slug_focus_html(app, title, slug)
        if slug == "xcall":
            assert section.count("<figure") == 1, slug
            continue
        assert f'class="{expected_wrappers[slug]}"' in section, slug
        width = detail.get("real_width")
        if detail.get("figure_variant") == "breakout":
            assert f'style="width:min({width}px, calc(100vw - 3rem))"' in section, slug
        else:
            assert f'style="max-width:{width}px"' in section, slug


def test_round33_aimerge_transcript_disclosure(app):
    import app as app_module

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert aimerge["real_caption"] == (
        "Example terminal transcript: conflict proposed and resolved (path shortened)"
    )
    assert aimerge["real_alt"] == (
        "Example terminal transcript showing a merge conflict, AI proposal applied, "
        "and processing completed; local path shortened"
    )
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    assert (
        ">Example terminal transcript: conflict proposed and resolved (path shortened)</figcaption>"
        in section
    )
    assert f'alt="{aimerge["real_alt"]}"' in section
    assert "redacted" not in aimerge["real_caption"]
    assert "redacted" not in aimerge["real_alt"]
    with app.test_request_context("/projects"):
        image_dims = app.jinja_env.filters["image_dims"]
        std_dims = image_dims("/static/projects/aimerge-real.webp")
        real = app.jinja_env.filters["real_image"]("aimerge")
        assert (real["width"], real["height"]) == std_dims


def test_round29_copy_qblog_fast_purge_aicom_aimerge_disjoint():
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    details = app_module.PROJECT_DETAILS

    qblog = details["qblog"]
    assert qblog["cta"] == "Essays first, platform second."
    combined = " ".join(
        [
            qblog["outcome"],
            qblog["constraints"],
            qblog["next"],
            qblog["learnings"],
            qblog["cta"],
        ]
    )
    assert combined.count("fast") == 0

    aicom = details["aicom"]
    assert aicom["process"] == (
        "aicom reads the staged diff, sends it to a model, and prints a "
        "conventional message ready to commit on Enter."
    )
    assert aicom["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    a_others = norm(
        " ".join([aicom["why"], aicom["problem"], aicom["process"], aicom["outcome"]])
    )
    for line in aicom["highlights"]:
        assert norm(line.lstrip("+- ").strip()) not in a_others

    aimerge = details["aimerge"]
    assert aimerge["highlights"] == [
        {
            "label": "@@ proposal 1/3 @@",
            "text": "Your working tree stays exactly as git left it until you decide",
        },
        {
            "label": "@@ proposal 2/3 @@",
            "text": "A repo-wide queue of conflicts clears in one batch pass",
        },
        {
            "label": "@@ proposal 3/3 @@",
            "text": "Wrong answers loop back to the prompt, files untouched",
        },
    ]
    am_others = norm(" ".join([aimerge["process"], aimerge["outcome"]]))
    for item in aimerge["highlights"]:
        assert norm(item["text"]) not in am_others
    assert norm(aimerge["outcome"]) not in norm(
        " ".join(
            [aimerge["process"]]
            + [h["text"] for h in aimerge["highlights"]]
            + [h["label"] for h in aimerge["highlights"]]
        )
    )


def test_round29_merged_h3_both_mt4(app):
    # Round53: aicom constraints standalone text-xl h2 (no h3);
    # xcall learnings stay a standalone text-xl h2.
    _, aicom = _slug_focus_html(app, "aicom", "aicom")
    assert '<h2 class="font-serif text-xl font-bold mb-3">Constraints</h2>' in aicom
    assert ">Constraints</h3>" not in aicom
    _, xcall = _slug_focus_html(app, "xCall", "xcall")
    assert '<h2 class="font-serif text-2xl font-bold mb-3">Learnings</h2>' in xcall
    assert ">Learnings</h3>" not in xcall


def test_round29_dialog_image_dims_json_and_js(app):
    local = make_project(title="DimLocal", image_url="/static/projects/aicom.webp")
    external = make_project(
        title="DimExt", image_url="https://example.com/a.png", is_featured=True
    )
    plain = make_project(title="DimNone", image_url=None)
    html = render_projects(app, [local, external, plain])
    # The JSON image is the -md variant; its file dims are 1024x640.
    assert _entry(html, "dimlocal")["image_width"] == 1024
    assert _entry(html, "dimlocal")["image_height"] == 640
    assert _entry(html, "dimext")["image_width"] == 0
    assert _entry(html, "dimext")["image_height"] == 0
    assert _entry(html, "dimnone")["image_width"] == 0
    assert _entry(html, "dimnone")["image_height"] == 0
    # JS sets dims from the JSON values before assigning src; the markup
    # dialog img now carries the first project's derived -md dims
    # (round39), which JS still overwrites per project.
    assert "dialogImage.width = data.image_width;" in html
    assert "dialogImage.height = data.image_height;" in html
    assert html.index("dialogImage.width = data.image_width;") < html.index(
        "dialogImage.src = data.image;"
    )
    assert "dialogImage.removeAttribute('width');" in html
    assert "dialogImage.removeAttribute('height');" in html
    dialog_img = re.search(r'<img[^>]*id="project-dialog-image"[^>]*>', html, re.S)
    assert dialog_img is not None
    assert 'width="1024"' in dialog_img.group(0)
    assert 'height="640"' in dialog_img.group(0)


def test_round29_constraints_wrapper_normalized(app):
    # Round52: sec_constraints wrapper is plain mt-10 like the stack
    # and next wrappers; the ruled-break comment is gone.
    source = _both_template_source(app)
    region = source.split("{% macro sec_constraints", 1)[1].split("{% endmacro %}", 1)[
        0
    ]
    assert "Deliberate ruled break" not in source
    assert "pt-8 border-t" not in region
    assert '<div class="mt-10">' in region
    _, section = _slug_focus_html(app, "qblog", "qblog")
    assert '<div class="mt-10">' in section
    # Sublabel paragraph stays under the Constraints heading.
    assert "The tradeoffs, stated plainly." in section


def test_round30_aicom_diff_lines_disjoint_process_outcome_why():
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    aicom = app_module.PROJECT_DETAILS["aicom"]
    assert aicom["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    combined = norm(" ".join([aicom["process"], aicom["outcome"], aicom["why"]]))
    combined_sentences = [
        norm(s)
        for s in re.split(
            r"(?<=[.!?])\s+",
            " ".join([aicom["process"], aicom["outcome"], aicom["why"]]),
        )
        if s.strip()
    ]
    for line in aicom["highlights"]:
        stripped = norm(line[1:].strip()) if line[:1] in "+-" else norm(line)
        # Line (minus its diff marker) is not part of process+outcome+why...
        assert stripped not in combined, line
        # ...and vice versa: neither the combined text nor any of its
        # sentences appears inside the stripped line.
        assert combined not in stripped, line
        for sentence in combined_sentences:
            assert sentence not in stripped, (line, sentence)


def test_round30_aimerge_interactive_highlight_learnings_sole_approval():
    import app as app_module

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert (
        aimerge["highlights"][2]["text"]
        == "Wrong answers loop back to the prompt, files untouched"
    )
    assert aimerge["learnings"] == (
        "Most conflicts are one line long; the tool earns its keep "
        "on the three-line ones."
    )
    # The outcome keeps the sole approval mention.
    assert "approval" in aimerge["outcome"]
    for item in aimerge["highlights"]:
        assert "approval" not in item["text"].lower()
        assert "say yes" not in item["text"].lower()
    assert "approval" not in aimerge["learnings"].lower()
    assert "Nothing lands until you say yes" not in aimerge["learnings"]


def test_round30_cta_body_per_slug_and_index_default(app):
    import app as app_module

    expected_bodies = {
        "aicom": "Single-purpose CLIs for the work you repeat every day.",
        "qblog": "Your words, your domain, published straight from git.",
        "xcall": "Videochat infrastructure you can embed without building WebRTC plumbing.",
        "porla": "Built for teachers tired of chasing homework over email.",
        "aimerge": "MIT-licensed and open source — read every line before you trust it.",
    }
    generic = "I take on freelance builds — web apps, bots, and developer tools."
    for slug, body in expected_bodies.items():
        assert app_module.PROJECT_DETAILS[slug]["cta_body"] == body, slug
    for title, slug in KNOWN_SLUGS:
        html, _ = _slug_focus_html(app, title, slug)
        assert expected_bodies[slug] in unescape(html), slug
        assert generic not in html, slug
    index_html = render_projects(app, _five_real_projects(), essay_count=13)
    assert generic in index_html
    for body in expected_bodies.values():
        assert body not in index_html


def test_round30_slug_html_no_project_dialog_string_core_script_stays(app):
    for title, slug in KNOWN_SLUGS:
        html, _ = _slug_focus_html(app, title, slug)
        assert "project-dialog" not in html, slug
        assert "history.pushState" not in html, slug
        # Core script (reveal + tech-more) still ships on slug pages.
        assert "/* Scroll reveal */" in html, slug
        assert "document.querySelectorAll('.tech-more-btn')" in html, slug
        assert 'id="project-data"' not in html, slug
    index_html = render_projects(app, _five_real_projects(), essay_count=13)
    assert "project-dialog" in index_html
    assert "history.pushState" in index_html
    assert "/* Scroll reveal */" in index_html
    assert len(_project_data(index_html)) == 5


def test_round30_heading_scale_per_kind_qblog_render(app):
    # qblog renders every section kind, so one slug render covers all
    # nine heading scales.
    _, section = _slug_focus_html(app, "qblog", "qblog")
    tags = {
        heading.strip(): tag
        for tag, heading in re.findall(r"(<h2[^>]*>)([^<]+)</h2>", section)
    }
    # Round49: qblog drops Run it. Round57: What's next is standalone.
    for heading in ("The problem", "How it works"):
        assert "text-2xl" in tags[heading], heading
        assert "text-xl" not in tags[heading], heading
    assert "Run it" not in tags and "What's next" in tags
    assert "text-xl" in tags["What's next"]
    # Round44: Outcome scales up to text-3xl on every slug.
    assert "text-3xl" in tags["Outcome"], "Outcome"
    assert "text-2xl" not in tags["Outcome"], "Outcome"
    # Round61: highlights unify to text-2xl (qblog does not lead).
    assert "text-2xl" in tags["Highlights"], "Highlights"
    assert "text-xl" not in tags["Highlights"], "Highlights"
    for heading in ("Stack", "Constraints"):
        assert "text-xl" in tags[heading], heading
        assert "text-2xl" not in tags[heading], heading
    # Round58: Learnings promoted to text-2xl on every slug.
    assert "text-2xl" in tags["Learnings"], "Learnings"
    assert "text-xl" not in tags["Learnings"], "Learnings"
    # Round53: aicom Constraints standalone text-xl h2 (no h3).
    _, aicom = _slug_focus_html(app, "aicom", "aicom")
    assert '<h2 class="font-serif text-xl font-bold mb-3">Constraints</h2>' in aicom
    assert ">Constraints</h3>" not in aicom
    _, xcall = _slug_focus_html(app, "xCall", "xcall")
    assert '<h2 class="font-serif text-2xl font-bold mb-3">Learnings</h2>' in xcall
    assert ">Learnings</h3>" not in xcall


def test_round30_dialog_image_markup_dims(app):
    html = render_projects(app, [make_project(title="DimMarkup")])
    dialog_img = re.search(r'<img[^>]*id="project-dialog-image"[^>]*>', html, re.S)
    assert dialog_img is not None
    assert "width=" not in dialog_img.group(0)
    assert "height=" not in dialog_img.group(0)
    # JS still overwrites/removes those defaults per project from JSON.
    assert "dialogImage.width = data.image_width;" in html
    assert "dialogImage.removeAttribute('width');" in html


def test_round31_aimerge_interactive_highlight_batch_run_disjoint(app):
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    new_text = "Wrong answers loop back to the prompt, files untouched"
    assert aimerge["highlights"][2]["text"] == new_text
    assert aimerge["highlights"][2]["label"] == "@@ proposal 3/3 @@"
    assert all("Batch mode available" not in h["text"] for h in aimerge["highlights"])
    # Disjoint from process/outcome/constraints in both directions.
    hl = norm(new_text)
    for source in (aimerge["process"], aimerge["outcome"], aimerge["constraints"]):
        assert hl not in norm(source), source
        assert norm(source) not in hl, source
    combined = norm(
        " ".join([aimerge["process"], aimerge["outcome"], aimerge["constraints"]])
    )
    assert hl not in combined
    assert combined not in hl
    # --auto fact moved into the run lines.
    assert aimerge["run"] == [
        "$ git merge feature-branch",
        "$ aimerge",
        "# unattended: aimerge --auto",
        "INFO: AI suggestion applied.",
    ]
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    assert new_text in unescape(section)
    assert "# unattended: aimerge --auto" in section
    assert "Batch mode available (--auto)" not in section
    # Round-33 PIL transcript replaces the redacted capture (no rerun /
    # no Gemini key used); dims are read via the filter, not pinned bytes.
    with app.test_request_context("/projects"):
        image_dims = app.jinja_env.filters["image_dims"]
        std_dims = image_dims("/static/projects/aimerge-real.webp")
        assert std_dims[0] == 1200, std_dims
        assert image_dims("/static/projects/aimerge-real-sm.webp")[0] == 672
    assert aimerge["real_caption"] == (
        "Example terminal transcript: conflict proposed and resolved (path shortened)"
    )


def test_round31_aicom_diff_lines_free_model_once_no_staged_scope(app):
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    aicom = app_module.PROJECT_DETAILS["aicom"]
    # Round51: rows highlights; free-model row appears exactly once;
    # staged-scope row is present as the second row (was removed in diff).
    assert aicom["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    assert (
        sum(
            line == "Works on the branch you are already on"
            for line in aicom["highlights"]
        )
        == 1
    )
    assert "diff_lines" not in aicom
    # Disjoint vs process+outcome+why+constraints, both directions.
    sources = [aicom["process"], aicom["outcome"], aicom["why"], aicom["constraints"]]
    combined = norm(" ".join(sources))
    sentences = [
        norm(s) for s in re.split(r"(?<=[.!?])\s+", " ".join(sources)) if s.strip()
    ]
    for line in aicom["highlights"]:
        stripped = norm(line[1:].strip()) if line[:1] in "+-" else norm(line)
        assert stripped not in combined, line
        assert combined not in stripped, line
        for sentence in sentences:
            assert sentence not in stripped, (line, sentence)
    _, section = _slug_focus_html(app, "aicom", "aicom")
    assert "Works on the branch you are already on" in section
    assert section.count("Works on the branch you are already on") == 1
    assert "Drafts arrive formatted for `git commit -m`" in section
    assert "- wip: stuff" not in section


def test_round31_qblog_outcome_disjoint_no_fast_no_old_phrases(app):
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    qblog = app_module.PROJECT_DETAILS["qblog"]
    new_outcome = "From draft to published in one push, with nothing else to tend."
    assert qblog["outcome"] == new_outcome
    # Old outcome phrases gone from app.py entirely (no substitution path
    # in the template reintroduces them; tile keeps the {essays} count).
    app_source = (Path(app.root_path) / "app.py").read_text()
    assert "millisecond" not in app_source
    assert "light enough" not in app_source
    assert "One deploy, millisecond pages" not in app_source
    template_source = _both_template_source(app)
    assert "millisecond" not in template_source
    assert "light enough" not in template_source
    # Disjoint vs problem/process/chips/highlights/constraints/next/learnings.
    outcome = norm(new_outcome)
    sources = [
        qblog["problem"],
        qblog["process"],
        *qblog["highlights"],
        qblog["constraints"],
        qblog["next"],
        qblog["learnings"],
        *TECH_CHIPS_BY_SLUG["qblog"],
    ]
    for source in sources:
        assert outcome not in norm(source), source
        assert norm(source) not in outcome, source
    combined_sources = norm(" ".join(sources))
    assert outcome not in combined_sources
    assert combined_sources not in outcome
    # "fast" purge across outcome+constraints+next+learnings+cta+cta_body.
    combined = " ".join(
        [
            qblog["outcome"],
            qblog["constraints"],
            qblog["next"],
            qblog["learnings"],
            qblog["cta"],
            qblog["cta_body"],
        ]
    )
    assert combined.count("fast") == 0
    # Rendered focus block shows the new outcome, stat tile still counts.
    _, section = _slug_focus_html(app, "qblog", "qblog", essay_count=13)
    assert new_outcome in section
    assert ">13</p>" in section
    assert "millisecond" not in section
    assert "light enough" not in section


def test_round31_constraints_wrapper_no_ruled_break(app):
    # Round52: no ruled-break comment or border-t wrapper remains;
    # the constraints wrapper matches stack/next (mt-10 only).
    source = _both_template_source(app)
    region = source.split("{% macro sec_constraints", 1)[1].split("{% endmacro %}", 1)[
        0
    ]
    assert "Deliberate ruled break" not in source
    assert "to separate the stack from the closing sections" not in source
    assert '<div class="mt-10">' in region
    assert "pt-8" not in region and "border-t" not in region
    _, section = _slug_focus_html(app, "qblog", "qblog")
    assert '<div class="mt-10">' in section
    assert "Deliberate ruled break" not in section


def test_round33_aimerge_transcript_padding_background_no_bar(app):
    from PIL import Image

    import app as app_module

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert aimerge["real_caption"] == (
        "Example terminal transcript: conflict proposed and resolved (path shortened)"
    )
    assert aimerge["real_alt"] == (
        "Example terminal transcript showing a merge conflict, AI proposal applied, "
        "and processing completed; local path shortened"
    )
    with app.test_request_context("/projects"):
        image_dims = app.jinja_env.filters["image_dims"]
        std_dims = image_dims("/static/projects/aimerge-real.webp")
        sm_dims = image_dims("/static/projects/aimerge-real-sm.webp")
        assert std_dims[0] == 1200, std_dims
        assert sm_dims[0] == 672, sm_dims
        real = app.jinja_env.filters["real_image"]("aimerge")
        assert (real["width"], real["height"]) == std_dims
        assert " 672w," in real["srcset"]
        assert real["srcset"].endswith(f" {std_dims[0]}w")

    img = Image.open(
        Path(app.root_path) / "static" / "projects" / "aimerge-real.webp"
    ).convert("RGB")
    assert img.size == std_dims
    # Plain panel: every corner is the #111113 background (no chrome,
    # no border bleed), within webp q85 tolerance.
    for xy in (
        (5, 5),
        (img.width - 6, 5),
        (5, img.height - 6),
        (img.width - 6, img.height - 6),
    ):
        r, g, b = img.getpixel(xy)
        assert max(abs(r - 17), abs(g - 17), abs(b - 19)) <= 12, (xy, (r, g, b))
    gray = img.convert("L")
    # Round53 extended crop: Processing (first ink band, top 15)
    # through completed (last ink band, bottom at height-17). Pads
    # are the maximal no-bleed gaps (15px top, 16px bottom; the
    # 42px line pitch leaves no room for 24px pads). No ink in the
    # outer pad rows and no neighbour-line fragments.
    top_pad = gray.crop((0, 0, img.width, 15))
    assert max(top_pad.getdata()) <= 80
    bottom_pad = gray.crop((0, img.height - 16, img.width, img.height))
    assert max(bottom_pad.getdata()) <= 80
    # No redaction bar: the panel background is #111113 (17-19), so a
    # pure-black bar would stand out as many <=2 pixels in the AI
    # PROPOSAL header band (band 8, top 396). None is rendered.
    proposal_top = 396
    proposal = gray.crop((48, proposal_top, img.width - 48, proposal_top + 36))
    assert sum(1 for value in proposal.getdata() if value <= 2) < 50
    # AI PROPOSAL header, ERROR between the Apply prompts, second
    # prompt, applied line: bands 8, 12, 13, 14 (measured tops).
    for band_top in (396, 603, 645, 687):
        band = gray.crop((48, band_top, 800, band_top + 36))
        assert sum(1 for value in band.getdata() if value > 150) > 50, band_top


def test_round32_copy_qblog_cta_body_and_aicom_free_only_in_diff():
    import app as app_module

    details = app_module.PROJECT_DETAILS
    qblog = details["qblog"]
    assert qblog["cta_body"] == (
        "Your words, your domain, published straight from git."
    )
    combined = " ".join(
        [
            qblog["outcome"],
            qblog["constraints"],
            qblog["next"],
            qblog["learnings"],
            qblog["cta"],
            qblog["cta_body"],
        ]
    )
    assert combined.count("fast") == 0

    aicom = details["aicom"]
    assert aicom["constraints"] == (
        "Only the staged diff is sent to the model. Model choice caps message quality."
    )
    others = " ".join(
        [aicom["constraints"], aicom["process"], aicom["outcome"], aicom["why"]]
    ).lower()
    assert "chore(deps): bump pytest to 8.4" not in others
    serialized = str(aicom).lower()
    # Round59: the branch row is the sole carrier; the old
    # free-API-key/free-model/OpenRouter wording is gone; no
    # diff_lines field.
    assert serialized.count("works on the branch you are already on") == 1
    assert serialized.count("free model via openrouter") == 0
    assert serialized.count("free api key") == 0
    assert (
        sum("works on the branch" in line.lower() for line in aicom["highlights"]) == 1
    )
    assert "diff_lines" not in aicom


def test_round32_merged_h3_paragraphs_both_mt3(app):
    # Round53: aicom constraints standalone paragraph under its h2
    # (no mt-3 merged class); xcall learnings standalone too.
    import app as app_module

    _, aicom = _slug_focus_html(app, "aicom", "aicom")
    aicom_text = app_module.PROJECT_DETAILS["aicom"]["constraints"]
    m = re.search(r'<p class="([^"]*)">' + re.escape(aicom_text) + r"</p>", aicom)
    assert m is not None
    assert m.group(1) == "text-gray-600 dark:text-gray-400 leading-relaxed max-w-2xl"
    assert "mt-3" not in m.group(1)
    assert "mt-4" not in m.group(1)

    _, xcall = _slug_focus_html(app, "xCall", "xcall")
    xcall_text = app_module.PROJECT_DETAILS["xcall"]["learnings"]
    m2 = re.search(r'<p class="([^"]*)">' + re.escape(xcall_text) + r"</p>", xcall)
    assert m2 is not None
    assert "mt-3" not in m2.group(1)
    assert "mt-4" not in m2.group(1)


def test_round32_dialog_static_src_first_project_md(app):
    first = make_project(
        title="FirstSlug",
        image_url="/static/projects/porla.webp",
        is_featured=True,
    )
    second = make_project(title="SecondSlug", image_url="/static/projects/aicom.webp")
    html = render_projects(app, [first, second])
    dialog_img = re.search(r'<img[^>]*id="project-dialog-image"[^>]*>', html, re.S)
    assert dialog_img is not None
    tag = dialog_img.group(0)
    assert 'src="/static/projects/porla-md.webp?v=' in tag
    assert 'loading="lazy"' in tag
    # Round39: static dims derived from the first project's -md file.
    assert 'width="1024"' in tag
    assert 'height="640"' in tag
    # Static dialog alt is always the generic literal; JS overwrites it
    # per project (see test_round33_dialog_static_alt_*).
    assert 'alt="Project cover"' in tag
    # JS still overwrites src/alt/dims per project.
    assert "dialogImage.src = data.image;" in html

    # Non-local first cover: static src is empty.
    external = render_projects(
        app,
        [
            make_project(title="ExtFirst", image_url="https://example.com/a.png"),
            second,
        ],
    )
    ext_img = re.search(r'<img[^>]*id="project-dialog-image"[^>]*>', external, re.S)
    assert ext_img is not None
    assert 'src=""' in ext_img.group(0)

    # Slug renders have no dialog (existing behavior, restated here).
    _, section = _slug_focus_html(app, "aicom", "aicom")
    assert "project-dialog-image" not in section


def test_round33_cta_button_per_slug_and_index_generic(app):
    import app as app_module

    expected = {
        "aicom": {"label": "Discuss a tool build", "href": "mailto:contact@ollayor.uz"},
        "qblog": {"label": "Read the essays", "href": "/blog"},
        "xcall": {
            "label": "Try the live demo",
            "href": "https://xcall.ollayor.uz",
            "external": True,
        },
        "porla": {
            "label": "Open the bot",
            "href": "https://t.me/porlabot",
            "external": True,
        },
        "aimerge": {
            "label": "Star on GitHub",
            "href": "https://github.com/olllayor/aimerge",
            "external": True,
        },
    }

    def cta_anchor(html):
        for attrs, inner in re.findall(r"<a\b([^>]*)>(.*?)</a>", html, re.S):
            if "px-5 py-2.5" in attrs:
                text = unescape(re.sub(r"<[^>]+>", " ", inner))
                return attrs, " ".join(text.split())
        raise AssertionError("CTA anchor not found")

    for title, slug in KNOWN_SLUGS:
        button = expected[slug]
        assert app_module.PROJECT_DETAILS[slug]["cta_button"] == button, slug
        html, _ = _slug_focus_html(app, title, slug)
        if slug == "qblog":
            # Round48: quote CTA is a text link (underline), no pill.
            m = re.search(r"<a\b([^>]*)>\s*Read the essays(.*?)</a>", html, re.S)
            assert m is not None, slug
            attrs = m.group(1)
            assert "underline-offset-4" in attrs, slug
            assert "px-5 py-2.5" not in attrs, slug
            text = " ".join(
                unescape(
                    re.sub(r"<[^>]+>", " ", "Read the essays" + m.group(2))
                ).split()
            )
        else:
            attrs, text = cta_anchor(html)
        assert text.startswith(button["label"]), (slug, text)
        assert f'href="{button["href"]}"' in attrs, (slug, attrs)
        if button.get("external"):
            assert 'target="_blank"' in attrs, slug
            assert 'rel="noopener noreferrer"' in attrs, slug
        else:
            assert "target=" not in attrs, slug

    # Index (no focus): generic mailto CTA, unchanged.
    index_html = render_projects(app, _five_real_projects(), essay_count=13)
    attrs, text = cta_anchor(index_html)
    assert text == "Start a project"
    assert 'href="mailto:contact@ollayor.uz"' in attrs
    assert "target=" not in attrs


def test_round33_highlights_heading_text_xl_problem_and_outcome_text_3xl(app):
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        tags = {
            heading.strip(): tag
            for tag, heading in re.findall(r"(<h2[^>]*>)([^<]+)</h2>", section)
        }
        # Round66: highlights are text-2xl on every slug.
        assert "text-2xl" in tags["Highlights"], (slug, tags["Highlights"])
        assert "text-xl" not in tags["Highlights"], (slug, tags["Highlights"])
        assert "text-2xl" in tags["The problem"], (slug, tags["The problem"])
        assert "text-xl" not in tags["The problem"], (slug, tags["The problem"])
        # Round66: aicom Outcome demotes (its CTA terminal is the peak).
        _oc_cls = "text-2xl" if slug == "aicom" else "text-3xl"
        _oc_other = "text-3xl" if slug == "aicom" else "text-2xl"
        assert _oc_cls in tags["Outcome"], (slug, tags["Outcome"])
        assert _oc_other not in tags["Outcome"], (slug, tags["Outcome"])


def test_round33_dialog_static_alt_is_first_project_cover_alt(app):
    import app as app_module

    html = render_projects(app, _five_real_projects())
    dialog_img = re.search(r'<img[^>]*id="project-dialog-image"[^>]*>', html, re.S)
    assert dialog_img is not None
    alt = re.search(r'alt="([^"]*)"', dialog_img.group(0), re.S)
    assert alt is not None
    # Round41: static markup alt is the first project's cover_alt
    # (aicom here); JS still overwrites it with cover_alt per project.
    assert alt.group(1) == app_module.PROJECT_DETAILS["aicom"]["cover_alt"]
    assert (
        "dialogImage.alt = data.cover_alt || "
        "(data.title ? data.title + ' project cover' : '');" in html
    )
    # Static src still points at the first (aicom) project's md cover.
    assert 'src="/static/projects/aicom-md.webp?v=' in dialog_img.group(0)


def test_round33_aimerge_transcript_line_colors(app):
    from PIL import Image

    with app.test_request_context("/projects"):
        std_dims = app.jinja_env.filters["image_dims"](
            "/static/projects/aimerge-real.webp"
        )
    img = Image.open(
        Path(app.root_path) / "static" / "projects" / "aimerge-real.webp"
    ).convert("RGB")
    assert img.size == std_dims

    # Round53 extended crop ink-band tops (measured): band 0 is
    # Processing, 8 the AI PROPOSAL header, 12 ERROR between the
    # Apply prompts, 13 the second prompt, 14 the applied line,
    # 16 the completed line.
    band_tops = [
        15,
        99,
        142,
        183,
        237,
        270,
        309,
        363,
        396,
        435,
        489,
        561,
        603,
        645,
        687,
        729,
        813,
    ]

    def band(index):
        top = band_tops[index]
        return img.crop((48, top, 800, top + 36))

    # Default line (band 0, Processing): bright near-white ink.
    assert sum(1 for p in band(0).getdata() if max(p) > 180) > 100
    # INFO applied line (band 14): mid-gray ink, channels close.
    info = band(14)
    assert (
        sum(
            1
            for p in info.getdata()
            if max(p) - min(p) <= 15 and 100 < sum(p) / 3 < 190
        )
        > 200
    )
    # Band 12 is the rose ERROR line between the prompts; band 13
    # is the second Apply prompt (default ink).
    assert sum(1 for p in band(12).getdata() if p[0] > 200 and p[0] - p[1] > 40) > 50
    assert sum(1 for p in band(13).getdata() if max(p) > 180) > 100
    # AI PROPOSAL header (band 8): violet ink, blue above red.
    assert sum(1 for p in band(8).getdata() if p[2] > 180 and p[2] - p[0] > 30) > 50


def test_round34_aimerge_transcript_details_render(app):
    import app as app_module

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    lines = aimerge["transcript"]
    assert lines[16] == "INFO: AI suggestion applied."
    assert lines[17] == "INFO: Updated example.txt with AI resolutions."
    assert lines[19] == "INFO: Conflict processing completed."
    # Round50: aimerge, qblog, and aicom carry a transcript field.
    for slug, detail in app_module.PROJECT_DETAILS.items():
        assert ("transcript" in detail) == (slug in ("aimerge", "qblog", "aicom")), slug

    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    assert '<details class="mt-4">' in section
    assert (
        '<summary class="cursor-pointer text-sm font-medium">Read transcript</summary>'
        in section
    )
    assert (
        'class="mt-3 overflow-x-auto rounded-xl bg-neutral-900 text-neutral-200 '
        'p-4 font-mono text-xs leading-relaxed"' in section
    )
    # Full transcript text renders verbatim inside the pre.
    assert "\n".join(lines) in unescape(section)
    for key_line in (
        "AI suggestion applied",
        "Updated example.txt",
        "Conflict processing completed",
    ):
        assert key_line in section, key_line
    # The transcript sits after the real figure.
    assert section.index("</figure>") < section.index('<details class="mt-4">')

    # Every other slug except porla (round48 English-translation
    # details) and the round50 transcript carriers renders no
    # transcript details block.
    for title, slug in KNOWN_SLUGS:
        if slug in ("aimerge", "porla", "qblog", "aicom"):
            continue
        _, other = _slug_focus_html(app, title, slug)
        assert "<details" not in other, slug
        assert "Read transcript" not in other, slug
    _, porla_section = _slug_focus_html(app, "porla", "porla")
    assert (
        '<summary class="cursor-pointer text-sm font-medium">English translation</summary>'
        in porla_section
    )
    assert "Read transcript" not in porla_section


def test_round34_copy_aimerge_interactive_aicom_constraints_and_cta(app):
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    hl3_text = "Wrong answers loop back to the prompt, files untouched"
    assert aimerge["highlights"][2]["text"] == hl3_text
    # Disjoint from process/outcome and highlights[0..1], both ways.
    hl = norm(hl3_text)
    sources = [
        aimerge["process"],
        aimerge["outcome"],
        aimerge["highlights"][0]["text"],
        aimerge["highlights"][1]["text"],
    ]
    for source in sources:
        assert hl not in norm(source), source
        assert norm(source) not in hl, source
    combined = norm(" ".join(sources))
    assert hl not in combined
    assert combined not in hl
    _, aimerge_section = _slug_focus_html(app, "aimerge", "aimerge")
    assert hl3_text in unescape(aimerge_section)

    aicom = app_module.PROJECT_DETAILS["aicom"]
    assert aicom["constraints"] == (
        "Only the staged diff is sent to the model. Model choice caps message quality."
    )
    assert "diff grows" not in aicom["constraints"]
    assert "dilute" not in aicom["constraints"]
    # The diff-size point lives only in learnings now.
    assert "diff size" in aicom["learnings"]
    _, aicom_section = _slug_focus_html(app, "aicom", "aicom")
    assert aicom["constraints"] in unescape(aicom_section)
    assert "diff grows" not in aicom_section
    assert "dilute" not in aicom_section

    # aicom CTA label changed; href unchanged.
    assert aicom["cta_button"] == {
        "label": "Discuss a tool build",
        "href": "mailto:contact@ollayor.uz",
    }
    aicom_html, _ = _slug_focus_html(app, "aicom", "aicom")
    assert "Discuss a tool build" in aicom_html
    assert 'href="mailto:contact@ollayor.uz"' in aicom_html


def test_round35_cta_headings_bodies_and_closings_per_slug(app):
    import app as app_module

    expected = {
        "aicom": (
            "Ship your next commit without the stall.",
            "Single-purpose CLIs for the work you repeat every day.",
            "Ship the message, keep the flow.",
        ),
        "qblog": (
            "Essays first, platform second.",
            "Your words, your domain, published straight from git.",
            "New essays land here first.",
        ),
        "xcall": (
            "Bring strangers face to face in your product.",
            "Videochat infrastructure you can embed without building WebRTC plumbing.",
            "Your next stranger is one click away.",
        ),
        "porla": (
            "Lessons that live where students already are.",
            "Built for teachers tired of chasing homework over email.",
            "Homework happens in the thread now.",
        ),
        "aimerge": (
            "Let the tool propose, you dispose.",
            "MIT-licensed and open source — read every line before you trust it.",
            "Conflicts proposed, not fought.",
        ),
    }
    old_ctas = {
        "aicom": "Want a tool like this for your team?",
        "qblog": "Want the same quiet corner for your writing?",
        "xcall": "Want real-time magic in your product?",
        "porla": "Want learning inside Telegram?",
        "aimerge": "Want fewer merge headaches?",
    }
    for slug, (cta, body, closing) in expected.items():
        detail = app_module.PROJECT_DETAILS[slug]
        assert detail["cta"] == cta, slug
        assert detail["cta_body"] == body, slug
        # Round49: aicom/aimerge closing fields deleted.
        if slug in ("aicom", "aimerge"):
            assert "closing" not in detail, slug
        else:
            assert detail["closing"] == closing, slug
            assert detail["cta"] != detail["closing"], slug
    for title, slug in KNOWN_SLUGS:
        cta, body, closing = expected[slug]
        html, section = _slug_focus_html(app, title, slug)
        assert re.search(rf"<h2[^>]*>\s*{re.escape(cta)}\s*</h2>", html) is not None, (
            slug
        )
        assert body in unescape(html), slug
        if slug in ("aicom", "aimerge"):
            assert closing not in section, slug
        else:
            assert closing in section, slug
        assert old_ctas[slug] not in html, slug


def test_round35_real_width_aimerge_640_sizes(app):
    import app as app_module

    expected_widths = {
        "aicom": 672,
        "qblog": 672,
        "porla": 448,
        "aimerge": 640,
    }
    with app.test_request_context("/projects"):
        real_image = app.jinja_env.filters["real_image"]
        for slug, width in expected_widths.items():
            assert app_module.PROJECT_DETAILS[slug]["real_width"] == width, slug
            assert real_image(slug)["sizes"] == (
                f"(max-width: 767px) 100vw, {width}px"
            ), slug
        assert "real_width" not in app_module.PROJECT_DETAILS["xcall"]
        assert real_image("xcall") == {}
    for title, slug in KNOWN_SLUGS:
        detail = app_module.PROJECT_DETAILS[slug]
        _, section = _slug_focus_html(app, title, slug)
        if slug == "xcall":
            assert section.count("<figure") == 1, slug
        elif detail.get("figure_variant") == "breakout":
            assert (
                f'style="width:min({detail["real_width"]}px, '
                'calc(100vw - 3rem))"' in section
            ), slug
        else:
            assert f'style="max-width:{detail["real_width"]}px"' in section, slug
    app_source = (Path(app.root_path) / "app.py").read_text()
    assert '"real_width": 576' not in app_source
    # Round52: aimerge width moves 464 -> 640; old literal is gone.
    assert '"real_width": 464' not in app_source
    assert '"real_width": 640' in app_source
    template_source = _both_template_source(app)
    assert "448px" not in template_source
    assert "512px" not in template_source
    assert "576px" not in template_source


def test_round35_dialog_static_alt_literal_and_js_overwrite(app):
    import app as app_module

    template_source = _both_template_source(app)
    assert 'alt="{{ _dlg_alt }}"' in template_source
    assert "_dlg_alt" in template_source
    assert "_first_detail" not in template_source
    html = render_projects(app, _five_real_projects())
    dialog_img = re.search(r'<img[^>]*id="project-dialog-image"[^>]*>', html, re.S)
    assert dialog_img is not None
    # Round41: static alt is the first (aicom) project's cover_alt.
    assert (
        f'alt="{app_module.PROJECT_DETAILS["aicom"]["cover_alt"]}"'
        in dialog_img.group(0)
    )
    assert 'src="/static/projects/aicom-md.webp?v=' in dialog_img.group(0)
    # JS still overwrites the static alt with cover_alt per project.
    assert (
        "dialogImage.alt = data.cover_alt || "
        "(data.title ? data.title + ' project cover' : '');" in html
    )
    assert (
        _entry(html, "aicom")["cover_alt"]
        == (app_module.PROJECT_DETAILS["aicom"]["cover_alt"])
    )


def test_round36_cta_bodies_off_frame(app):
    import app as app_module

    expected = {
        "aicom": "Single-purpose CLIs for the work you repeat every day.",
        "qblog": "Your words, your domain, published straight from git.",
        "xcall": "Videochat infrastructure you can embed without building WebRTC plumbing.",
        "porla": "Built for teachers tired of chasing homework over email.",
        "aimerge": "MIT-licensed and open source — read every line before you trust it.",
    }
    bodies = [app_module.PROJECT_DETAILS[slug]["cta_body"] for slug in expected]
    for slug, body in expected.items():
        assert app_module.PROJECT_DETAILS[slug]["cta_body"] == body, slug
    prefixes = [" ".join(body.lower().split()[:3]) for body in bodies]
    assert len(set(prefixes)) == len(prefixes) == 5
    # Round64: every cta_body leaves the "I build" framing; xcall and
    # aimerge never used it, the other three were rewritten off-frame.
    assert sum(not b.startswith("I build") for b in bodies) == 5
    assert sum(b.startswith("I build") for b in bodies) == 0
    for title, slug in KNOWN_SLUGS:
        html, _ = _slug_focus_html(app, title, slug)
        assert expected[slug] in unescape(html), slug


def test_round36_aicom_diff_line1_wip_disjoint():
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    aicom = app_module.PROJECT_DETAILS["aicom"]
    assert aicom["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    sources = [aicom["process"], aicom["outcome"], aicom["why"], aicom["constraints"]]
    combined = norm(" ".join(sources))
    sentences = [
        norm(s) for s in re.split(r"(?<=[.!?])\s+", " ".join(sources)) if s.strip()
    ]
    for line in aicom["highlights"]:
        stripped = norm(line[1:].strip()) if line[:1] in "+-" else norm(line)
        assert stripped not in combined, line
        assert combined not in stripped, line
        for sentence in sentences:
            assert sentence not in stripped, (line, sentence)


def test_round36_aimerge_highlight3_interactive_disjoint(app):
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    hl3 = "Wrong answers loop back to the prompt, files untouched"
    assert aimerge["highlights"][2]["text"] == hl3
    sources = [
        aimerge["process"],
        aimerge["outcome"],
        aimerge["constraints"],
        aimerge["highlights"][0]["text"],
        aimerge["highlights"][1]["text"],
    ]
    hl = norm(hl3)
    for source in sources:
        assert hl not in norm(source), source
        assert norm(source) not in hl, source
    combined = norm(" ".join(sources))
    assert hl not in combined
    assert combined not in hl
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    assert hl3 in unescape(section)


def test_round36_merged_h3_promoted_classes(app):
    # Round53: no merged h3 markup remains; aicom constraints are a
    # standalone text-xl h2 section after Stack.
    template_source = _both_template_source(app)
    for heading in ("Constraints", "Learnings"):
        assert f">{heading}</h3>" not in template_source, heading
    _, aicom = _slug_focus_html(app, "aicom", "aicom")
    assert '<h2 class="font-serif text-xl font-bold mb-3">Constraints</h2>' in aicom
    _, xcall = _slug_focus_html(app, "xCall", "xcall")
    assert '<h2 class="font-serif text-2xl font-bold mb-3">Learnings</h2>' in xcall


def test_round36_real_candidates_and_aimerge_640(app):
    import app as app_module

    assert app_module.PROJECT_DETAILS["aimerge"]["real_width"] == 640
    with app.test_request_context("/projects"):
        real_image = app.jinja_env.filters["real_image"]
        image_dims = app.jinja_env.filters["image_dims"]
        assert real_image("xcall") == {}
        assert image_dims("/static/projects/xcall-real-md.webp") == (0, 0)
        porla = real_image("porla")
        assert "/static/projects/porla-real-xs.webp?v=" in porla["srcset"]
        assert " 360w" in porla["srcset"]
        assert image_dims("/static/projects/porla-real-xs.webp") == (360, 348)
        aimerge = real_image("aimerge")
        assert aimerge["sizes"] == "(max-width: 767px) 100vw, 640px"
        for slug in ("porla", "aicom", "qblog", "aimerge"):
            widths = [
                int(m.group(1))
                for m in (
                    re.search(r"\s(\d+)w$", c.strip())
                    for c in real_image(slug)["srcset"].split(", ")
                )
                if m
            ]
            assert widths == sorted(widths), (slug, widths)
            assert len(widths) == len(set(widths)), (slug, widths)


def test_round36_webp_dims_lru_cache_resolved(app):
    import app as app_module

    source = (Path(app.root_path) / "app.py").read_text()
    assert "@lru_cache" in source
    assert "_webp_dims_cached" in source
    assert "str(Path(path).resolve())" in source
    target = Path(app.root_path) / "static" / "projects" / "aimerge-real-md.webp"
    before = app_module._webp_dims_cached.cache_info().hits
    assert app_module._webp_dims(target) == (928, 662)
    assert app_module._webp_dims(str(target)) == (928, 662)
    assert app_module._webp_dims_cached.cache_info().hits > before


def test_round37_aimerge_core_crop_first_last_lines(app):
    from PIL import Image

    import app as app_module

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert aimerge["real_caption"] == (
        "Example terminal transcript: conflict proposed and resolved (path shortened)"
    )
    assert aimerge["real_alt"] == (
        "Example terminal transcript showing a merge conflict, AI proposal applied, "
        "and processing completed; local path shortened"
    )
    # Round55: transcript field trimmed to the image crop span
    # (Processing .. completed inclusive); details render that field.
    assert aimerge["transcript"][0] == ">>> Processing example.txt"
    assert aimerge["transcript"][16] == "INFO: AI suggestion applied."
    assert aimerge["transcript"][-1] == "INFO: Conflict processing completed."
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    assert "\n".join(aimerge["transcript"]) in unescape(section)

    with app.test_request_context("/projects"):
        image_dims = app.jinja_env.filters["image_dims"]
        assert image_dims("/static/projects/aimerge-real.webp") == (1200, 856)
        assert image_dims("/static/projects/aimerge-real-sm.webp") == (672, 479)
        assert image_dims("/static/projects/aimerge-real-md.webp") == (928, 662)
        assert image_dims("/static/projects/aimerge-real-xs.webp") == (360, 257)
        real = app.jinja_env.filters["real_image"]("aimerge")
        assert (real["width"], real["height"]) == (1200, 856)
        assert " 672w, " in real["srcset"]
        assert "/static/projects/aimerge-real-md.webp?v=" in real["srcset"]
        assert " 928w, " in real["srcset"]
        assert real["srcset"].endswith(" 1200w")

    # Pixel readback (round53 extended crop, measured ink bands):
    # first ink band is Processing (top 15), AI PROPOSAL header band
    # top 396, last ink band is completed (top 813, bottom 839).
    # Maximal no-bleed pads (15 top, 16 bottom) hold no ink, so no
    # glyph clips and no neighbour-line fragments remain; Review
    # and prompt lines below completed are excluded.
    img = Image.open(
        Path(app.root_path) / "static" / "projects" / "aimerge-real.webp"
    ).convert("L")
    assert img.size == (1200, 856)
    assert max(img.crop((0, 0, img.width, 15)).getdata()) <= 80
    assert max(img.crop((0, img.height - 16, img.width, img.height)).getdata()) <= 80
    for band_top in (15, 396, 813):
        band = img.crop((48, band_top, 800, band_top + 36))
        assert sum(1 for value in band.getdata() if value > 150) > 50, band_top


def test_round37_cta_body_copy_disjoint():
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    def assert_disjoint(body, sources):
        body_norm = norm(body)
        for source in sources:
            assert body_norm not in norm(source), source
            assert norm(source) not in body_norm, source
            for sentence in re.split(r"(?<=[.!?])\s+", source):
                if sentence.strip():
                    assert norm(sentence) not in body_norm, sentence
                    assert body_norm not in norm(sentence), sentence

    porla = app_module.PROJECT_DETAILS["porla"]
    assert porla["cta_body"] == (
        "Built for teachers tired of chasing homework over email."
    )
    # Round52: disjoint vs heading, why, outcome, process, highlights.
    assert_disjoint(
        porla["cta_body"],
        [porla["cta"], porla["why"], porla["outcome"], porla["process"]]
        + [h.get("text", h) if isinstance(h, dict) else h for h in porla["highlights"]],
    )

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert (
        aimerge["cta_body"]
        == "MIT-licensed and open source — read every line before you trust it."
    )
    assert_disjoint(
        aimerge["cta_body"],
        [aimerge["problem"], aimerge["process"], aimerge["outcome"]],
    )


def test_round37_merged_h3_ruled_breaks(app):
    # Round53: no ruled break anywhere; aicom Constraints is a
    # standalone mt-10 wrapper section (plain, unruled).
    template_source = _both_template_source(app)
    for heading in ("Constraints", "Learnings"):
        assert f">{heading}</h3>" not in template_source, heading
    _, aicom = _slug_focus_html(app, "aicom", "aicom")
    assert '<h2 class="font-serif text-xl font-bold mb-3">Constraints</h2>' in aicom
    assert (
        re.search(r'<div class="mt-10">\s*<h2[^>]*>Constraints</h2>', aicom) is not None
    )
    assert (
        'class="mt-10 pt-8 border-t border-gray-200 dark:border-white/10"' not in aicom
    )
    _, xcall = _slug_focus_html(app, "xCall", "xcall")
    assert '<h2 class="font-serif text-2xl font-bold mb-3">Learnings</h2>' in xcall


def test_round37_layout_comment_and_generic_essays_stat(app, monkeypatch):
    import app as app_module

    app_source = (Path(app.root_path) / "app.py").read_text()
    comment = (
        "# Layout axes are independent by design: figure_variant selects "
        "figure presentation, real_width is the single display-width "
        "source for style+sizes."
    )
    assert comment in app_source
    assert app_source.index(comment) < app_source.index("PROJECT_DETAILS = {")

    template_source = _both_template_source(app)
    outcome_region = template_source.split("{% macro sec_outcome", 1)[1].split(
        "{% endmacro %}", 1
    )[0]
    assert "slug ==" not in outcome_region
    assert "_stat.value == '{essays}'" in outcome_region

    # Generic substitution: a {essays} stat on any slug renders the
    # live count, not only on qblog.
    original = app_module.PROJECT_DETAILS["aicom"]
    monkeypatch.setitem(
        app_module.PROJECT_DETAILS,
        "aicom",
        {**original, "stats": [{"value": "{essays}", "label": "essays published"}]},
    )
    _, section = _slug_focus_html(app, "aicom", "aicom", essay_count=13)
    assert ">13</p>" in section
    _, fallback = _slug_focus_html(app, "aicom", "aicom", essay_count=None)
    assert ">—</p>" in fallback


def test_round37_webp_dims_cache_key_includes_mtime_and_size(app):
    import app as app_module

    app_source = (Path(app.root_path) / "app.py").read_text()
    assert "def _webp_dims_cached(resolved_path, mtime_ns, size):" in app_source
    assert "stat.st_mtime_ns" in app_source
    assert "stat.st_size" in app_source
    assert "_webp_dims_cached(resolved_path, stat.st_mtime_ns, stat.st_size)" in (
        app_source
    )
    target = Path(app.root_path) / "static" / "projects" / "aimerge-real-md.webp"
    info = app_module._webp_dims_cached.cache_info()
    assert app_module._webp_dims(target) == (928, 662)
    after = app_module._webp_dims_cached.cache_info()
    assert after.hits + after.misses > info.hits + info.misses
    assert app_module._webp_dims(target) == (928, 662)
    final = app_module._webp_dims_cached.cache_info()
    assert final.hits > after.hits


def test_round37_aimerge_real_md_candidate_in_filter(app):
    with app.test_request_context("/projects"):
        real_image = app.jinja_env.filters["real_image"]
        aimerge = real_image("aimerge")
        assert "/static/projects/aimerge-real-md.webp?v=" in aimerge["srcset"]
        assert " 928w" in aimerge["srcset"]


def _norm(text):
    return " ".join(str(text).lower().strip().split())


def test_round38_qblog_outcome_and_cta_copy_counts(app):
    import app as app_module

    qblog = app_module.PROJECT_DETAILS["qblog"]
    assert qblog["outcome"] == (
        "From draft to published in one push, with nothing else to tend."
    )
    assert qblog["cta_body"] == (
        "Your words, your domain, published straight from git."
    )
    combined = " ".join([qblog["outcome"], qblog["constraints"], qblog["cta_body"]])
    assert combined.count("CMS") <= 2
    assert "admin" not in _norm(qblog["outcome"])
    assert "admin" not in _norm(qblog["cta_body"])
    outcome = _norm(qblog["outcome"])
    tile_texts = [f"{stat['value']} {stat['label']}" for stat in qblog.get("stats", [])]
    sources = [qblog["problem"], qblog["process"], *qblog["highlights"], *tile_texts]
    for source in sources:
        assert outcome not in _norm(source), source
        assert _norm(source) not in outcome, source


def test_round38_aimerge_highlights_copy_and_disjoint():
    import app as app_module

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert [h["text"] for h in aimerge["highlights"]] == [
        "Your working tree stays exactly as git left it until you decide",
        "A repo-wide queue of conflicts clears in one batch pass",
        "Wrong answers loop back to the prompt, files untouched",
    ]
    assert [h["label"] for h in aimerge["highlights"]] == [
        "@@ proposal 1/3 @@",
        "@@ proposal 2/3 @@",
        "@@ proposal 3/3 @@",
    ]
    for text in [h["text"] for h in aimerge["highlights"]]:
        for source in (aimerge["process"], aimerge["outcome"]):
            assert _norm(text) not in _norm(source), source
            assert _norm(source) not in _norm(text), text


def test_round38_aicom_diff_lines_final_list_and_disjoint():
    import app as app_module

    aicom = app_module.PROJECT_DETAILS["aicom"]
    assert aicom["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    assert len(set(aicom["highlights"])) == 3
    assert "no editor opens mid-flow" not in " ".join(aicom["highlights"]).lower()
    others = _norm(" ".join([aicom["process"], aicom["outcome"]]))
    for line in aicom["highlights"]:
        stripped = _norm(line[1:].strip()) if line[:1] in "+-" else _norm(line)
        assert stripped not in others, line
        assert others not in stripped, line


def test_round38_unmerged_sections(app):
    import app as app_module

    details = app_module.PROJECT_DETAILS
    for slug, detail in details.items():
        assert not detail.get("merge_constraints"), slug
        assert not detail.get("merge_learnings"), slug
    aicom_order = details["aicom"]["order"]
    # Round53: aicom constraints token kept (standalone section).
    # Round57: aicom next token kept (standalone What's next section).
    assert "constraints" in aicom_order and "next" in aicom_order
    _, aicom = _slug_focus_html(app, "aicom", "aicom")
    assert '<h2 class="font-serif text-xl font-bold mb-3">Constraints</h2>' in aicom
    assert ">Constraints</h3>" not in aicom
    assert details["xcall"]["order"][-1] == "learnings"
    _, xcall = _slug_focus_html(app, "xCall", "xcall")
    assert '<h2 class="font-serif text-2xl font-bold mb-3">Learnings</h2>' in xcall
    assert ">Learnings</h3>" not in xcall
    source = _both_template_source(app)
    assert "merge_constraints" not in source
    assert "merge_learnings" not in source


def test_round38_outcome_style_variants(app):
    import app as app_module

    expected = {
        "aicom": "band",
        "qblog": "band",
        "xcall": "quote",
        "porla": "bubble",
        "aimerge": "terminal",
    }
    for slug, style in expected.items():
        assert app_module.PROJECT_DETAILS[slug]["outcome_style"] == style, slug
    titles = {slug: title for title, slug in KNOWN_SLUGS}
    _, aicom = _slug_focus_html(app, titles["aicom"], "aicom")
    assert "border-top: 3px solid #34d399" in aicom
    _, qblog = _slug_focus_html(app, titles["qblog"], "qblog")
    assert "border-top: 3px solid #f59e0b" in qblog
    _, xcall = _slug_focus_html(app, titles["xcall"], "xcall")
    assert "font-serif italic text-2xl text-center" in xcall
    assert "color-mix(in srgb" not in xcall
    assert (
        "rounded-2xl border border-gray-200 dark:border-white/10 bg-gray-50"
        not in xcall
    )
    _, porla = _slug_focus_html(app, titles["porla"], "porla")
    assert "rounded-2xl bg-sky-100 dark:bg-sky-900/40 px-5 py-4 max-w-[85%]" in porla
    _, aimerge = _slug_focus_html(app, titles["aimerge"], "aimerge")
    assert "bg-neutral-900 rounded-xl p-4 font-mono text-sm" in aimerge
    assert '<span aria-hidden="true">→ </span>' in aimerge


def test_round38_width_single_display_width_and_dialog_dims(app):
    source = _both_template_source(app)
    # Round52: no template-side _display_w recompute anywhere; the
    # filter's display_width (from detail real_width) is the source.
    assert "_display_w" not in source
    assert (
        "detail.real_width if detail and detail.real_width else cover_display_px"
        not in source
    )
    macro = source.split("{% macro sec_real", 1)[1].split("{% endmacro %}", 1)[0]
    # Round52: sec_real consumes real.sizes, real.figure_variant and
    # real.display_width directly; no local fallback parsing.
    assert "_figure_variant" not in macro
    assert macro.count("{{ real.display_width }}px") == 2
    assert 'sizes="{{ real.sizes }}"' in macro
    assert "_sizes" not in macro
    assert "real.figure_variant" in macro
    assert "detail.figure_variant" not in macro

    local = make_project(title="Round38Local", image_url="/static/projects/aicom.webp")
    html = render_projects(app, [local])
    dialog_img = re.search(r'<img[^>]*id="project-dialog-image"[^>]*>', html, re.S)
    assert dialog_img is not None
    # Round39 supersedes the round38 no-static-dims rule: the markup img
    # carries the first project's derived -md dims.
    assert 'width="1024"' in dialog_img.group(0)
    assert 'height="640"' in dialog_img.group(0)
    entry = _entry(html, "round38local")
    assert entry["image_width"] == 1024
    assert entry["image_height"] == 640
    assert html.index("dialogImage.width = data.image_width;") < html.index(
        "dialogImage.src = data.image;"
    )


def test_round38_real_image_candidates_and_pixels(app):
    from PIL import Image

    root = Path(app.root_path) / "static" / "projects"
    with app.test_request_context("/projects"):
        dims = app.jinja_env.filters["image_dims"]
        real_image = app.jinja_env.filters["real_image"]
        assert dims("/static/projects/xcall-real.webp") == (0, 0)
        assert real_image("xcall") == {}
        assert dims("/static/projects/aimerge-real.webp") == (1200, 856)
        assert dims("/static/projects/aimerge-real-sm.webp") == (672, 479)
        assert dims("/static/projects/aimerge-real-md.webp") == (928, 662)
        assert dims("/static/projects/aimerge-real-xs.webp") == (360, 257)
        aimerge = real_image("aimerge")
        assert " 360w," in aimerge["srcset"]
        assert " 672w," in aimerge["srcset"]
        assert " 928w," in aimerge["srcset"]
        assert aimerge["srcset"].endswith(" 1200w")

    # Round53 extended-crop readback: last ink band is the
    # completed line (top 813); bottom 16px pad holds no ink.
    gray = Image.open(root / "aimerge-real.webp").convert("L")
    assert gray.size == (1200, 856)
    assert (
        max(gray.crop((0, gray.height - 16, gray.width, gray.height)).getdata()) <= 80
    )
    band_top = 813
    band = gray.crop((48, band_top, 800, band_top + 36))
    assert sum(1 for value in band.getdata() if value > 150) > 50


def _cta_segment(html):
    return html.split('class="reveal mt-20', 1)[1].split("</section>", 1)[0]


def test_round39_aicom_diff_line2_fix_api_disjoint(app):
    import app as app_module

    aicom = app_module.PROJECT_DETAILS["aicom"]
    # Round51: second rows highlight replaces the old diff line 2.
    new_line = "Drafts arrive formatted for `git commit -m`"
    assert aicom["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    assert len(set(aicom["highlights"])) == 3
    assert "feat: conventional format, every time" not in aicom["highlights"]
    assert "diff_lines" not in aicom

    # Disjoint vs process/outcome/why/constraints in both directions.
    sources = [aicom["process"], aicom["outcome"], aicom["why"], aicom["constraints"]]
    stripped = _norm(new_line)
    combined = _norm(" ".join(sources))
    assert stripped not in combined
    assert combined not in stripped
    for source in sources:
        assert stripped not in _norm(source), source
        assert _norm(source) not in stripped, source
        for sentence in re.split(r"(?<=[.!?])\s+", source):
            if sentence.strip():
                assert stripped not in _norm(sentence), sentence
                assert _norm(sentence) not in stripped, sentence

    _, section = _slug_focus_html(app, "aicom", "aicom")
    assert section.count(new_line) == 1
    assert "feat: conventional format, every time" not in section
    assert "+ chore(deps): bump pytest to 8.4" not in section


def test_round39_cta_style_per_slug_and_plain_fallbacks(app):
    import app as app_module

    expected_styles = {
        "aicom": "terminal",
        "qblog": "quote",
        "xcall": "band",
        "porla": "bubble",
        "aimerge": "plain",
    }
    for slug, style in expected_styles.items():
        assert app_module.PROJECT_DETAILS[slug]["cta_style"] == style, slug
    # qblog outcome copy (round41 wording).
    assert app_module.PROJECT_DETAILS["qblog"]["outcome"] == (
        "From draft to published in one push, with nothing else to tend."
    )

    titles = {slug: title for title, slug in KNOWN_SLUGS}
    button_class = (
        "rounded-full bg-gray-900 text-white dark:bg-white dark:text-black px-5 py-2.5"
    )
    # Round58: plain style (aimerge + generic fallback) is outline now.
    plain_button_class = (
        "rounded-full border border-gray-300 dark:border-white/20 "
        "bg-transparent text-gray-900 dark:text-white px-5 py-2.5"
    )

    # aicom terminal: dark wrapper, light heading, muted body.
    aicom_html, _ = _slug_focus_html(app, titles["aicom"], "aicom")
    cta = _cta_segment(aicom_html)
    assert (
        'class="flex flex-col bg-neutral-900 dark:bg-neutral-900 rounded-2xl p-6 text-left"'
        in cta
    )
    heading = re.search(r"<h2 class=\"([^\"]*)\"", cta)
    assert heading is not None and "text-neutral-100" in heading.group(1)
    assert "text-neutral-400" in cta
    # Round40: terminal branch overrides the default dark button classes.
    assert (
        "bg-white text-neutral-900 hover:bg-neutral-200 "
        "focus-visible:ring-white focus-visible:ring-offset-neutral-900" in cta
    )
    assert button_class not in cta

    # qblog quote: centered, serif italic heading, centered narrow body.
    qblog_html, _ = _slug_focus_html(app, titles["qblog"], "qblog")
    cta = _cta_segment(qblog_html)
    assert '<div class="flex flex-col items-center text-center">' in cta
    assert 'class="font-serif italic text-2xl font-bold tracking-tight"' in cta
    assert "max-w-md mx-auto" in cta
    # Round48: quote CTA button is a text link, not a pill.
    assert button_class not in cta
    assert "underline underline-offset-4" in cta

    # xcall band: accent border-top + color-mix wash like its outcome band
    # pattern (xcall outcome itself is a quote, so the wash is CTA-only).
    xcall_html, _ = _slug_focus_html(app, titles["xcall"], "xcall")
    cta = _cta_segment(xcall_html)
    # Round41: band is a flex row (text left, button right).
    assert (
        'class="flex flex-col p-6 rounded-2xl flex flex-col sm:flex-row '
        'items-start sm:items-center gap-6"' in cta
    )
    assert "border-top: 3px solid #2dd4bf" in cta
    assert "color-mix(in srgb, #2dd4bf 8%, transparent)" in cta
    assert button_class in cta

    # porla bubble: sky container, left aligned, capped width.
    porla_html, _ = _slug_focus_html(app, titles["porla"], "porla")
    cta = _cta_segment(porla_html)
    assert (
        'class="bg-sky-100 dark:bg-sky-900/40 rounded-2xl p-6 max-w-[85%] mr-auto flex flex-col"'
        in cta
    )
    assert "ml-auto" not in cta
    assert button_class in cta

    # aimerge plain: current markup, no wrapper div.
    aimerge_html, _ = _slug_focus_html(app, titles["aimerge"], "aimerge")
    cta = _cta_segment(aimerge_html)
    assert "text-left" not in cta
    assert "text-center" not in cta
    assert 'class="font-serif text-2xl font-bold tracking-tight"' in cta
    assert "text-gray-600 dark:text-gray-400 mt-3 max-w-xl leading-relaxed" in cta
    assert plain_button_class in cta
    assert button_class not in cta

    # Index (no focus): plain current markup with the generic CTA.
    index_html = render_projects(app, _five_real_projects(), essay_count=13)
    cta = _cta_segment(index_html)
    assert "Have an idea that needs building?" in cta
    assert 'class="font-serif text-2xl font-bold tracking-tight"' in cta
    assert "text-gray-600 dark:text-gray-400 mt-3 max-w-xl leading-relaxed" in cta
    assert "bg-neutral-900 dark:bg-neutral-900 rounded-2xl p-6 text-left" not in cta
    assert '<div class="flex flex-col items-center text-center">' not in cta
    assert "border-top: 3px solid" not in cta
    assert "max-w-[85%]" not in cta
    assert plain_button_class in cta

    # Unknown focus slug: plain current markup, generic CTA copy.
    unknown = make_project(
        title="unknowntool",
        description="DB description.",
        image_url=None,
        technologies=["Python"],
    )
    unknown_html = render_projects(
        app,
        [unknown],
        focus_project=unknown,
        request_path="/projects/unknowntool",
    )
    cta = _cta_segment(unknown_html)
    assert "Have an idea that needs building?" in cta
    assert 'class="font-serif text-2xl font-bold tracking-tight"' in cta
    assert "bg-neutral-900 dark:bg-neutral-900 rounded-2xl p-6 text-left" not in cta
    assert '<div class="flex flex-col items-center text-center">' not in cta
    assert "border-top: 3px solid" not in cta
    assert "max-w-[85%]" not in cta


def test_round39_dialog_static_dims_derived_and_absent_when_zero(app):
    source = _both_template_source(app)
    # Dims are computed once at the top from the first project's -md
    # cover; the template carries no literal fallback dimensions.
    assert "_dlg_dims" in source
    assert 'cover_url("-md")' in source
    assert "image_dims" in source
    assert "_dlg_dims[0] > 0" in source
    assert 'width="1024"' not in source
    assert 'height="640"' not in source

    with app.test_request_context("/projects"):
        assert app.jinja_env.filters["image_dims"](
            "/static/projects/aicom-md.webp"
        ) == (1024, 640)

    # Index render: first project is aicom, so the static dialog img
    # carries its -md file dims, derived through the filter above.
    html = render_projects(app, _five_real_projects())
    dialog_img = re.search(r'<img[^>]*id="project-dialog-image"[^>]*>', html, re.S)
    assert dialog_img is not None
    assert 'width="1024"' in dialog_img.group(0)
    assert 'height="640"' in dialog_img.group(0)
    assert 'src="/static/projects/aicom-md.webp?v=' in dialog_img.group(0)
    # JS still overwrites dims per project from the JSON payload.
    assert "dialogImage.width = data.image_width;" in html

    # External first cover: image_dims returns (0, 0), so both attrs
    # are absent from the markup img.
    external = render_projects(
        app,
        [
            make_project(title="ExtFirst", image_url="https://example.com/a.png"),
            make_project(
                title="aicom", image_url="/static/projects/aicom.webp", is_featured=True
            ),
        ],
    )
    ext_img = re.search(r'<img[^>]*id="project-dialog-image"[^>]*>', external, re.S)
    assert ext_img is not None
    assert 'src=""' in ext_img.group(0)
    assert "width=" not in ext_img.group(0)
    assert "height=" not in ext_img.group(0)


def test_round40_xcall_padded_crop_and_aimerge_composite_crop(app):
    import app as app_module

    root = Path(app.root_path) / "static" / "projects"
    xcall = app_module.PROJECT_DETAILS["xcall"]
    assert "real_caption" not in xcall
    assert "real_alt" not in xcall
    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert (
        aimerge["real_caption"]
        == "Example terminal transcript: conflict proposed and resolved (path shortened)"
    )
    assert aimerge["real_alt"] == (
        "Example terminal transcript showing a merge conflict, AI proposal "
        "applied, and processing completed; local path shortened"
    )

    with app.test_request_context("/projects"):
        image_dims = app.jinja_env.filters["image_dims"]
        assert image_dims("/static/projects/aimerge-real.webp") == (1200, 856)
        assert image_dims("/static/projects/aimerge-real-sm.webp") == (672, 479)
        assert image_dims("/static/projects/aimerge-real-md.webp") == (928, 662)
        assert image_dims("/static/projects/aimerge-real-xs.webp") == (360, 257)
        assert app.jinja_env.filters["real_image"]("xcall") == {}
        real_a = app.jinja_env.filters["real_image"]("aimerge")
        assert (real_a["width"], real_a["height"]) == (1200, 856)
        assert " 928w, " in real_a["srcset"]
        assert real_a["srcset"].endswith(" 1200w")

    from PIL import Image

    _, xsection = _slug_focus_html(app, "xCall", "xcall")
    assert "/static/projects/xcall-real.webp" not in xsection
    assert xsection.count("<figure") == 1

    # Aimerge: trimmed transcript (round55); ERROR line sits between
    # the two Apply prompts, then applied -> Updated -> completed.
    assert aimerge["transcript"][14] == "ERROR: Please enter 'y' or 'n'."
    _, asection = _slug_focus_html(app, "aimerge", "aimerge")
    assert "\n".join(aimerge["transcript"]) in unescape(asection)
    assert (
        ">Example terminal transcript: conflict proposed and resolved (path shortened)</figcaption>"
        in asection
    )
    assert f'alt="{aimerge["real_alt"]}"' in asection

    gray = Image.open(root / "aimerge-real.webp").convert("L")
    assert gray.size == (1200, 856)
    assert max(gray.crop((0, 0, gray.width, 15)).getdata()) <= 80
    assert (
        max(gray.crop((0, gray.height - 16, gray.width, gray.height)).getdata()) <= 80
    )
    # Measured ink-band tops: 0 Processing, 8 AI PROPOSAL header,
    # 12 ERROR, 13 second prompt, 14 applied, 16 completed.
    band_tops = [
        15,
        99,
        142,
        183,
        237,
        270,
        309,
        363,
        396,
        435,
        489,
        561,
        603,
        645,
        687,
        729,
        813,
    ]
    for index in (0, 8, 12, 13, 14, 16):
        top = band_tops[index]
        band = gray.crop((48, top, 800, top + 36))
        assert sum(1 for value in band.getdata() if value > 150) > 50, index
    # No splice seam: the ERROR band (12) carries rose ink between
    # the two Apply prompt bands (11 and 13).
    rgb = Image.open(root / "aimerge-real.webp").convert("RGB")
    assert sum(1 for p in rgb.getdata() if p[0] > 200 and p[0] - p[1] > 40) > 50


def test_round40_copy_motion_cta_contrast_heading_and_dialog_guard(app):
    import app as app_module

    xcall = app_module.PROJECT_DETAILS["xcall"]
    assert xcall["cta"] == "Bring strangers face to face in your product."
    assert xcall["cta"] != xcall["closing"]
    assert xcall["cta_body"] == (
        "Videochat infrastructure you can embed without building WebRTC plumbing."
    )
    body = _norm(xcall["cta_body"])
    for source in (xcall["outcome"], xcall["cta"]):
        assert body not in _norm(source), source
        assert _norm(source) not in body, source

    porla = app_module.PROJECT_DETAILS["porla"]
    learnings = "The chat thread turned out to be the gradebook, the classroom, and the reminder system."
    assert porla["learnings"] == learnings
    learnings_norm = _norm(learnings)
    for source in (porla["claim"], porla["cta"], porla["outcome"]):
        assert learnings_norm not in _norm(source), source
        assert _norm(source) not in learnings_norm, source

    titles = {slug: title for title, slug in KNOWN_SLUGS}
    xhtml, xsection = _slug_focus_html(app, titles["xcall"], "xcall")
    assert xcall["cta"] in xhtml
    assert xcall["cta_body"] in xhtml
    _, porla_section = _slug_focus_html(app, titles["porla"], "porla")
    assert learnings in porla_section

    # Reduced motion: the two pulse/fade classes stop animating.
    reduced_rule = ".step-pulse, .bubble-in { animation: none; }"
    assert reduced_rule in xhtml
    source = _both_template_source(app)
    reduce_block = source.split("@media (prefers-reduced-motion: reduce)", 1)[1].split(
        "</style>", 1
    )[0]
    assert reduced_rule in reduce_block

    # Dialog dims are only computed on index renders (no focus project).
    assert re.search(r"\{% if not focus_project %\}\s*\{% set _dlg_dims", source)
    aicom_html, _ = _slug_focus_html(app, titles["aicom"], "aicom")
    assert "project-dialog-image" not in aicom_html
    assert 'width="1024"' not in aicom_html
    index_html = render_projects(app, _five_real_projects())
    assert 'width="1024"' in index_html

    # aicom terminal CTA: white button on the dark card, white ring.
    cta = _cta_segment(aicom_html)
    anchor = re.search(r"<a\b([^>]*)>", cta)
    assert anchor is not None
    assert "bg-white" in anchor.group(1)
    assert "focus-visible:ring-white" in anchor.group(1)
    assert (
        "bg-white text-neutral-900 hover:bg-neutral-200 "
        "focus-visible:ring-white focus-visible:ring-offset-neutral-900" in cta
    )
    # Other branches keep the default dark button classes.
    xcta = _cta_segment(xhtml)
    assert (
        "rounded-full bg-gray-900 text-white dark:bg-white dark:text-black px-5 py-2.5"
        in xcta
    )

    # Round66: qblog quote CTA heading demotes to text-2xl (Outcome peaks).
    qblog_html, _ = _slug_focus_html(app, titles["qblog"], "qblog")
    qcta = _cta_segment(qblog_html)
    assert 'class="font-serif italic text-2xl font-bold tracking-tight"' in qcta


def test_round41_aimerge_disclosure_caption_alt_image_unchanged(app):
    import app as app_module

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert aimerge["real_caption"] == (
        "Example terminal transcript: conflict proposed and resolved (path shortened)"
    )
    assert aimerge["real_alt"] == (
        "Example terminal transcript showing a merge conflict, AI proposal "
        "applied, and processing completed; local path shortened"
    )
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    assert (
        ">Example terminal transcript: conflict proposed and resolved "
        "(path shortened)</figcaption>" in section
    )
    assert f'alt="{aimerge["real_alt"]}"' in section
    # Full transcript below still renders verbatim, retry line included.
    assert "ERROR: Please enter 'y' or 'n'." in unescape(section)
    with app.test_request_context("/projects"):
        assert app.jinja_env.filters["image_dims"](
            "/static/projects/aimerge-real.webp"
        ) == (1200, 856)


def test_round41_copy_outcomes_cta_bodies_disjoint_and_deploy_outcome(app):
    import app as app_module

    qblog = app_module.PROJECT_DETAILS["qblog"]
    assert (
        qblog["outcome"]
        == "From draft to published in one push, with nothing else to tend."
    )
    assert qblog["cta_body"] == (
        "Your words, your domain, published straight from git."
    )
    porla = app_module.PROJECT_DETAILS["porla"]
    assert porla["cta_body"] == (
        "Built for teachers tired of chasing homework over email."
    )

    def assert_disjoint(text, sources):
        body = _norm(text)
        for source in sources:
            assert body not in _norm(source), source
            assert _norm(source) not in body, source
            for sentence in re.split(r"(?<=[.!?])\s+", source):
                if sentence.strip():
                    assert _norm(sentence) not in body, sentence
                    assert body not in _norm(sentence), sentence

    assert_disjoint(qblog["cta_body"], [qblog["cta"], qblog["why"], qblog["outcome"]])
    # Round52: disjoint vs heading, why, outcome, process, highlights.
    assert_disjoint(
        porla["cta_body"],
        [porla["cta"], porla["why"], porla["outcome"], porla["process"]]
        + [h.get("text", h) if isinstance(h, dict) else h for h in porla["highlights"]],
    )
    tile_texts = [f"{s['value']} {s['label']}" for s in qblog.get("stats", [])]
    assert_disjoint(
        qblog["outcome"],
        [qblog["problem"], qblog["process"], *qblog["highlights"], *tile_texts],
    )

    # Round59: the qblog outcome is the deploy sentence (app.py only);
    # no template carries a competing outcome. "Tashkent" is gone.
    root = Path(app.root_path)
    assert qblog["outcome"].count("Tashkent") == 0
    assert "Tashkent" not in (root / "app.py").read_text()
    for tpl in (root / "templates").rglob("*.html"):
        assert "Tashkent" not in tpl.read_text(), tpl
    assert "Essays publish by pushing to git" not in (root / "app.py").read_text()

    _, qsection = _slug_focus_html(app, "qblog", "qblog")
    assert qblog["outcome"] in qsection
    assert "Tashkent" not in qsection
    qhtml, _ = _slug_focus_html(app, "qblog", "qblog")
    assert qblog["cta_body"] in _cta_segment(qhtml)


def _cta_order(segment, heading, body, button):
    segment = unescape(segment)
    assert segment.index(heading) < segment.index(body) < segment.index(button)


def test_round41_cta_structure_per_style(app):
    import app as app_module

    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug, style in {
        "aicom": "terminal",
        "qblog": "quote",
        "xcall": "band",
        "porla": "bubble",
        "aimerge": "plain",
    }.items():
        assert app_module.PROJECT_DETAILS[slug]["cta_style"] == style, slug

    # aicom terminal: heading, native, body, button (round61 order).
    aicom_html, _ = _slug_focus_html(app, titles["aicom"], "aicom")
    cta = _cta_segment(aicom_html)
    d = app_module.PROJECT_DETAILS["aicom"]
    assert (
        cta.index(d["cta"])
        < cta.index(d["cta_native"]["text"])
        < cta.index(d["cta_body"])
        < cta.index(d["cta_button"]["label"])
    )
    # Round57: no terminal button-row wrapper div; the single button
    # carries the row's mt-6 spacing via its order class instead.
    assert 'class="mt-6 flex flex-wrap items-center gap-3"' not in cta
    assert "mt-6 rounded-md font-mono" in cta
    assert (
        'class="flex flex-col bg-neutral-900 dark:bg-neutral-900 rounded-2xl p-6 text-left"'
        in cta
    )

    # qblog quote: centered heading, body, button (round61 order;
    # button no longer sits above the body).
    qblog_html, _ = _slug_focus_html(app, titles["qblog"], "qblog")
    cta = _cta_segment(qblog_html)
    d = app_module.PROJECT_DETAILS["qblog"]
    assert (
        cta.index(d["cta"])
        < cta.index(d["cta_body"])
        < cta.index(d["cta_button"]["label"])
    )
    assert '<div class="flex flex-col items-center text-center">' in cta
    assert "max-w-md mx-auto" in cta

    # xcall band: flex row, text left, button right (sm:ml-auto shrink-0).
    xcall_html, _ = _slug_focus_html(app, titles["xcall"], "xcall")
    cta = _cta_segment(xcall_html)
    d = app_module.PROJECT_DETAILS["xcall"]
    _cta_order(cta, d["cta"], d["cta_body"], d["cta_button"]["label"])
    assert (
        'class="flex flex-col p-6 rounded-2xl flex flex-col sm:flex-row '
        'items-start sm:items-center gap-6"' in cta
    )
    anchor = re.search(r"<a\b([^>]*)>", cta)
    assert anchor is not None
    assert "sm:ml-auto" in anchor.group(1)
    assert "shrink-0" in anchor.group(1)

    # porla bubble: heading+body+button+native inside the sky bubble
    # (round61 order); native chip is last inside the bubble.
    porla_html, _ = _slug_focus_html(app, titles["porla"], "porla")
    cta = _cta_segment(porla_html)
    d = app_module.PROJECT_DETAILS["porla"]
    _cta_order(cta, d["cta"], d["cta_body"], d["cta_button"]["label"])
    assert (
        'class="bg-sky-100 dark:bg-sky-900/40 rounded-2xl p-6 max-w-[85%] mr-auto flex flex-col"'
        in cta
    )
    bubble_close = cta.index("</div>", cta.index("@porlabot"))
    assert (
        cta.index(d["cta_body"])
        < cta.index(d["cta_button"]["label"])
        < cta.index("@porlabot")
        < bubble_close
    )
    assert "sm:ml-auto" not in cta

    # aimerge plain: stacked heading, body, button; no wrapper chrome.
    aimerge_html, _ = _slug_focus_html(app, titles["aimerge"], "aimerge")
    cta = _cta_segment(aimerge_html)
    d = app_module.PROJECT_DETAILS["aimerge"]
    _cta_order(cta, d["cta"], d["cta_body"], d["cta_button"]["label"])
    # Round57: plain CTA sits in the shared flex flex-col wrapper.
    assert "flex flex-col" in cta
    assert "bg-sky-100" not in cta
    assert "border-top: 3px solid" not in cta

    # Index and unknown focus: plain existing markup, generic order.
    for html in (
        render_projects(app, _five_real_projects(), essay_count=13),
        render_projects(
            app,
            [
                make_project(
                    title="unknowntool",
                    description="DB description.",
                    image_url=None,
                    technologies=["Python"],
                )
            ],
            focus_project=make_project(
                title="unknowntool",
                description="DB description.",
                image_url=None,
                technologies=["Python"],
            ),
            request_path="/projects/unknowntool",
        ),
    ):
        cta = _cta_segment(html)
        _cta_order(
            cta,
            "Have an idea that needs building?",
            "I take on freelance builds — web apps, bots, and developer tools.",
            "Start a project",
        )
        assert "flex flex-col" in cta
        assert "bg-sky-100" not in cta
        assert '<div class="flex flex-col items-center text-center">' not in cta


def test_round41_highlights_promotion_per_slug(app):
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        tags = {
            heading.strip(): tag
            for tag, heading in re.findall(r"(<h2[^>]*>)([^<]+)</h2>", section)
        }
        # Round66: highlights are text-2xl on every slug.
        assert "text-2xl" in tags["Highlights"], (slug, tags["Highlights"])
        assert "text-xl" not in tags["Highlights"], (slug, tags["Highlights"])
        assert not re.search(r"<h3[^>]*>\s*Highlights", section), slug


def test_round41_dialog_static_alt_from_first_cover(app):
    import app as app_module

    source = _both_template_source(app)
    assert "_dlg_alt" in source
    assert 'alt="{{ _dlg_alt }}"' in source
    assert "_dlg_dims[0] > 0" in source

    # Index: first project is aicom, dialog alt is its cover_alt exact,
    # and the derived 1024x640 static dims stay.
    html = render_projects(app, _five_real_projects())
    dialog_img = re.search(r'<img[^>]*id="project-dialog-image"[^>]*>', html, re.S)
    assert dialog_img is not None
    assert (
        f'alt="{app_module.PROJECT_DETAILS["aicom"]["cover_alt"]}"'
        in dialog_img.group(0)
    )
    assert 'width="1024"' in dialog_img.group(0)
    assert 'height="640"' in dialog_img.group(0)

    # First project without a detail entry: fallback literal.
    external = render_projects(
        app,
        [make_project(title="ExtFirst", image_url="https://example.com/a.png")],
    )
    ext_img = re.search(r'<img[^>]*id="project-dialog-image"[^>]*>', external, re.S)
    assert ext_img is not None
    assert 'alt="Project cover"' in ext_img.group(0)

    # Slug pages render no dialog at all.
    slug_html, _ = _slug_focus_html(app, "aicom", "aicom")
    assert "project-dialog-image" not in slug_html


def test_round42_copy_qblog_porla_aimerge_aicom():
    import app as app_module

    details = app_module.PROJECT_DETAILS
    qblog = details["qblog"]
    assert qblog["outcome"] == (
        "From draft to published in one push, with nothing else to tend."
    )
    assert qblog["constraints"] == (
        "No comments or accounts by design — the surface stays small."
    )
    fields = [
        qblog["problem"],
        qblog["process"],
        qblog["constraints"],
        qblog["outcome"],
        qblog["cta"],
        qblog["cta_body"],
    ]
    joined = " ".join(fields)
    assert joined.count("CMS") == 1
    assert "CMS" in qblog["process"]
    for field in (
        qblog["problem"],
        qblog["process"],
        qblog["constraints"],
        qblog["cta"],
    ):
        assert "git" not in field.lower(), field
    # Round64: the new cta_body names git explicitly.
    assert "git" in qblog["cta_body"].lower()

    porla = details["porla"]
    assert (
        porla["cta_body"] == "Built for teachers tired of chasing homework over email."
    )
    body = _norm(porla["cta_body"])
    for source in (porla["cta"], porla["why"], porla["outcome"]):
        assert body not in _norm(source), source
        assert _norm(source) not in body, source

    aimerge = details["aimerge"]
    hl3 = "Wrong answers loop back to the prompt, files untouched"
    assert aimerge["highlights"][2]["text"] == hl3
    hl = _norm(hl3)
    for source in (
        aimerge["process"],
        aimerge["outcome"],
        aimerge["highlights"][0]["text"],
        aimerge["highlights"][1]["text"],
    ):
        assert hl not in _norm(source), source
        assert _norm(source) not in hl, source

    aicom = details["aicom"]
    assert aicom["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    stripped = _norm(aicom["highlights"][2])
    for source in (
        aicom["process"],
        aicom["outcome"],
        aicom["why"],
        aicom["constraints"],
    ):
        assert stripped not in _norm(source), source
        assert _norm(source) not in stripped, source


def test_round42_hierarchy_constraints_sublabel_and_cta_terminal_order(app):
    sublabel = (
        '<p class="text-sm text-gray-600 dark:text-gray-400 -mt-1 mb-3">'
        "The tradeoffs, stated plainly.</p>"
    )
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        # Round53: sublabel rides on every standalone Constraints
        # section (all five slugs now standalone).
        assert sublabel in section, slug
        # Highlights rule (round66): text-2xl on every slug.
        tags = {
            heading.strip(): tag
            for tag, heading in re.findall(r"(<h2[^>]*>)([^<]+)</h2>", section)
        }
        assert "text-2xl" in tags["Highlights"], (slug, tags["Highlights"])

    aicom_html, _ = _slug_focus_html(app, "aicom", "aicom")
    cta = _cta_segment(aicom_html)
    d_cta = cta.index("Single-purpose CLIs for the work you repeat every day.")
    d_btn = cta.index("Discuss a tool build")
    assert cta.index("Ship your next commit without the stall.") < d_cta < d_btn


def test_round42_figure_variant_enum_and_wrapper_classes(app):
    import app as app_module

    expected = {
        "aicom": "standard",
        "qblog": "standard",
        "porla": "framed",
        "aimerge": "breakout",
    }
    xcall = app_module.PROJECT_DETAILS["xcall"]
    assert "figure_variant" not in xcall
    assert "real_width" not in xcall
    for slug, variant in expected.items():
        detail = app_module.PROJECT_DETAILS[slug]
        assert "breakout" not in detail, slug
        assert "framed" not in detail, slug
        assert detail["figure_variant"] == variant, slug
    with app.test_request_context("/projects"):
        real_image = app.jinja_env.filters["real_image"]
        for slug, variant in expected.items():
            real = real_image(slug)
            if real:
                assert real["figure_variant"] == variant, slug

    wrappers = {
        "aicom": 'class="mt-8"',
        "qblog": 'class="mt-8"',
        "xcall": 'class="mt-8 relative left-1/2 -translate-x-1/2"',
        "porla": (
            'class="mt-8 bg-white dark:bg-neutral-900 rounded-2xl p-2 '
            'ring-1 ring-gray-200 dark:ring-white/10"'
        ),
        "aimerge": 'class="mt-8 relative left-1/2 -translate-x-1/2"',
    }
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        if slug == "xcall":
            assert section.count("<figure") == 1, slug
            assert wrappers[slug] not in section, slug
        else:
            assert wrappers[slug] in section, slug

    source = _both_template_source(app)
    assert "detail.breakout" not in source
    assert "detail.framed" not in source
    assert "figure_variant" in source


def test_round42_project_links_aria_opens_in_new_tab(app):
    suffix = " (opens in new tab)"
    project = make_project(
        title="LinkProj",
        github_link="https://github.com/example/linkproj",
        live_demo_link="https://example.com/linkproj",
    )
    html = render_projects(app, [project])
    article = ARTICLE_RE.findall(html)[0]
    assert f'aria-label="GitHub repository for LinkProj{suffix}"' in article
    assert f'aria-label="Live demo for LinkProj{suffix}"' in article
    assert 'aria-label="GitHub repository for LinkProj"' not in article

    focus = make_project(
        title="aicom",
        description="DB description.",
        image_url="/static/projects/aicom.webp",
        github_link="https://github.com/example/aicom",
        live_demo_link="https://www.npmjs.com/package/aicom",
    )
    focus_html = render_projects(
        app,
        [focus],
        focus_project=focus,
        request_path="/projects/aicom",
    )
    assert f'aria-label="GitHub repository for aicom{suffix}"' in focus_html
    assert f'aria-label="npm package for aicom{suffix}"' in focus_html


def test_round43_xcall_real_dropped_others_present(app):
    import app as app_module

    root = Path(app.root_path) / "static" / "projects"
    for suffix in ("-real.webp", "-real-sm.webp", "-real-md.webp", "-real-xs.webp"):
        assert not (root / f"xcall{suffix}").is_file(), suffix
    xcall = app_module.PROJECT_DETAILS["xcall"]
    assert "real_caption" not in xcall
    assert "real_alt" not in xcall
    assert (
        xcall["cover_alt"]
        == "Illustration of an xCall call screen with two participant tiles labelled YOU and STRANGER, microphone and camera toggle shapes, and Next and Stop controls"
    )
    _, xsection = _slug_focus_html(app, "xCall", "xcall")
    assert "/static/projects/xcall-real" not in xsection
    assert "blurred stand-in feeds" not in xsection
    # Cover figure remains, and it is the only figure on the page.
    assert xsection.count("<figure") == 1
    assert f'alt="{xcall["cover_alt"]}"' in xsection
    with app.test_request_context("/projects"):
        real_image = app.jinja_env.filters["real_image"]
        assert real_image("xcall") == {}
        for slug in ("aicom", "qblog", "porla", "aimerge"):
            real = real_image(slug)
            assert real, slug
            assert f"/static/projects/{slug}-real.webp?v=" in real["src"], slug
    for title, slug in KNOWN_SLUGS:
        if slug == "xcall":
            continue
        _, section = _slug_focus_html(app, title, slug)
        assert f"/static/projects/{slug}-real.webp?v=" in section, slug


def test_round43_copy_exact_and_disjoint(app):
    import app as app_module

    details = app_module.PROJECT_DETAILS

    def all_strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            for item in value.values():
                yield from all_strings(item)
        elif isinstance(value, list | tuple):
            for item in value:
                yield from all_strings(item)

    def assert_disjoint(text, sources):
        norm_text = _norm(text)
        for source in sources:
            assert norm_text not in _norm(source), (text, source)
            assert _norm(source) not in norm_text, (text, source)
            for sentence in re.split(r"(?<=[.!?])\s+", source):
                if sentence.strip():
                    assert _norm(sentence) not in norm_text, sentence
                    assert norm_text not in _norm(sentence), sentence

    qblog = details["qblog"]
    assert qblog["outcome"] == (
        "From draft to published in one push, with nothing else to tend."
    )
    # "babysit" survives only in the process field (count == 1 overall).
    assert " ".join(all_strings(qblog)).count("babysit") == 1
    assert "babysit" in qblog["process"]
    assert_disjoint(
        qblog["outcome"],
        [qblog["problem"], qblog["process"], qblog["constraints"], qblog["cta"]],
    )

    porla = details["porla"]
    assert porla["cta_body"] == (
        "Built for teachers tired of chasing homework over email."
    )
    # Round52: disjoint vs heading, why, outcome, process, highlights.
    assert_disjoint(
        porla["cta_body"],
        [porla["cta"], porla["why"], porla["outcome"], porla["process"]]
        + [h.get("text", h) if isinstance(h, dict) else h for h in porla["highlights"]],
    )
    porla_html, _ = _slug_focus_html(app, "porla", "porla")
    assert porla["cta_body"] in unescape(_cta_segment(porla_html))
    assert "Quizzes graded the moment students tap an answer." not in porla_html

    aimerge = details["aimerge"]
    assert [h["text"] for h in aimerge["highlights"]] == [
        "Your working tree stays exactly as git left it until you decide",
        "A repo-wide queue of conflicts clears in one batch pass",
        "Wrong answers loop back to the prompt, files untouched",
    ]
    assert [h["label"] for h in aimerge["highlights"]] == [
        "@@ proposal 1/3 @@",
        "@@ proposal 2/3 @@",
        "@@ proposal 3/3 @@",
    ]
    for item in aimerge["highlights"]:
        assert_disjoint(item["text"], [aimerge["process"], aimerge["outcome"]])

    aicom = details["aicom"]
    assert aicom["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    for line in aicom["highlights"]:
        stripped = line[1:].strip() if line[:1] in "+-" else line
        assert_disjoint(stripped, [aicom["process"], aicom["outcome"]])

    xcall = details["xcall"]
    assert xcall["highlights"] == [
        "Your preview shows before anyone joins",
        "Next swaps strangers while the tab stays open",
        "Mic and camera toggles stay visible during the call",
    ]
    _, xsection = _slug_focus_html(app, "xCall", "xcall")
    for highlight in xcall["highlights"]:
        assert highlight in xsection
    _, asection = _slug_focus_html(app, "aicom", "aicom")
    for line in aicom["highlights"]:
        assert line in asection


def test_round43_highlights_lead_and_cta_heading_scales(app):
    source = _both_template_source(app)
    # Round66: lead branch removed; highlights always text-2xl.
    assert "{% macro sec_highlights(detail) %}" in source
    assert "_hl_lead" not in source
    assert "sec_highlights(_focus_detail)" in source
    assert "_hl_primary" not in source

    def highlights_tag(slug_title):
        _, section = _slug_focus_html(app, *slug_title)
        match = re.search(r'(<h2 class="[^"]*">Highlights</h2>)', section)
        assert match is not None
        return match.group(1)

    # Round66: porla Highlights demote to text-2xl (Outcome peaks).
    assert highlights_tag(("porla", "porla")) == (
        '<h2 class="font-serif text-2xl font-bold mb-3">Highlights</h2>'
    )
    # Round61: not first -> text-2xl on every non-lead slug.
    assert highlights_tag(("xCall", "xcall")) == (
        '<h2 class="font-serif text-2xl font-bold mb-3">Highlights</h2>'
    )
    assert highlights_tag(("aicom", "aicom")) == (
        '<h2 class="font-serif text-2xl font-bold mb-3">Highlights</h2>'
    )
    assert highlights_tag(("aimerge", "aimerge")) == (
        '<h2 class="font-serif text-2xl font-bold mb-3">Highlights</h2>'
    )

    expected_cta_classes = {
        "aicom": "font-serif text-3xl md:text-4xl font-bold tracking-tight text-neutral-100",
        "qblog": "font-serif italic text-2xl font-bold tracking-tight",
        "xcall": "font-serif text-2xl font-bold tracking-tight",
        "porla": "font-serif text-2xl font-bold tracking-tight",
        "aimerge": "font-serif text-2xl font-bold tracking-tight",
    }
    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug, expected_class in expected_cta_classes.items():
        html, _ = _slug_focus_html(app, titles[slug], slug)
        cta = _cta_segment(html)
        heading = re.search(r'<h2 class="([^"]*)">', cta)
        assert heading is not None, slug
        assert heading.group(1) == expected_class, slug
    index_html = render_projects(app, _five_real_projects(), essay_count=13)
    heading = re.search(r'<h2 class="([^"]*)">', _cta_segment(index_html))
    assert heading is not None
    assert heading.group(1) == expected_cta_classes["aimerge"]


def test_round43_porla_recrop_dims_and_start_button_pad(app):
    from PIL import Image

    root = Path(app.root_path) / "static" / "projects"
    with app.test_request_context("/projects"):
        dims = app.jinja_env.filters["image_dims"]
        assert dims("/static/projects/porla-real.webp") == (672, 650)
        assert dims("/static/projects/porla-real-sm.webp") == (448, 433)
        assert dims("/static/projects/porla-real-xs.webp") == (360, 348)
        real = app.jinja_env.filters["real_image"]("porla")
        assert (real["width"], real["height"]) == (672, 650)
        assert " 360w," in real["srcset"]
        assert " 448w," in real["srcset"]
        assert real["srcset"].endswith(" 672w")
    img = Image.open(root / "porla-real.webp").convert("RGB")
    assert img.size == (672, 650)
    # Green Start bar sits above a white pad: center pixel 30px above
    # the bottom is green, the bottom rows are white (not flush-cut).
    bar_px = img.getpixel((img.width // 2, img.height - 30))
    assert bar_px[1] > 100 and bar_px[0] < 80, bar_px
    for y in range(img.height - 12, img.height):
        for x in range(0, img.width, 24):
            px = img.getpixel((x, y))
            assert px[0] > 240 and px[1] > 240 and px[2] > 240, (x, y, px)


def test_round43_qblog_recrop_two_complete_rows(app):
    # Round49: dark-scheme recapture (color_scheme="dark", 1280x800
    # viewport, full-page shot). Crop measured on the capture: y0=466
    # (row 1 top 506 minus 40), row 2 date ink ends y=883, +28 raw px
    # pad -> exactly 24px pad at 1200w. Ink is light on dark now.
    from PIL import Image

    root = Path(app.root_path) / "static" / "projects"
    with app.test_request_context("/projects"):
        dims = app.jinja_env.filters["image_dims"]
        assert dims("/static/projects/qblog-real.webp") == (1200, 416)
        assert dims("/static/projects/qblog-real-sm.webp") == (672, 233)
        real = app.jinja_env.filters["real_image"]("qblog")
        assert (real["width"], real["height"]) == (1200, 416)
        assert " 672w," in real["srcset"]
        assert real["srcset"].endswith(" 1200w")
    img = Image.open(root / "qblog-real.webp").convert("L")
    assert img.size == (1200, 416)

    def bright_in(y0, y1):
        band = img.crop((0, y0, img.width, y1))
        return sum(1 for value in band.getdata() if value > 140)

    # Final-file bands (capture y minus 466, scaled by 1200/1280):
    # row 1 title+excerpt+date 506-646 -> 37-169; row 2 title 720-775
    # -> 238-290; row 2 excerpt+date 797-883 -> 310-392.
    assert bright_in(37, 169) > 3000
    assert bright_in(238, 290) > 2000
    assert bright_in(310, 393) > 2000
    # Nothing truncated at the bottom edge: the pad under the
    # last ink row (row 2 date, y=392) carries no text ink.
    assert bright_in(img.height - 23, img.height) == 0


def test_round44_cover_and_real_alt_labels():
    import app as app_module

    details = app_module.PROJECT_DETAILS
    assert details["xcall"]["cover_alt"] == (
        "Illustration of an xCall call screen with two participant tiles "
        "labelled YOU and STRANGER, microphone and camera toggle shapes, and Next and Stop controls"
    )
    assert details["porla"]["cover_alt"] == (
        "Illustration of a phone showing a Telegram classroom chat with a Start button"
    )
    assert details["aimerge"]["cover_alt"] == (
        "Illustration of a split diff view merging two branches "
        "with a proposed resolution"
    )
    assert details["qblog"]["cover_alt"] == (
        "Illustration of the ollayor.uz blog homepage with essay list"
    )
    assert details["aicom"]["cover_alt"] == (
        "Diagram of a staged diff becoming a conventional commit message"
    )
    assert details["porla"]["real_alt"] == (
        "Porla bot welcome message in Uzbek (freelancing courses welcome, "
        "press Start to begin) with green Start button"
    )
    assert details["qblog"]["real_alt"] == (
        "ollayor.uz blog index: 01 aicom (i hate writing commit messages, "
        "so i automated them), 02 Payment Systems: the simple map and "
        "the messy details, with dates"
    )


def test_round44_copy_cms_count_porla_cta_and_aimerge_caption():
    import app as app_module

    details = app_module.PROJECT_DETAILS
    qblog = details["qblog"]
    assert qblog["why"] == (
        "For readers who want short technical notes that load quietly and read cleanly."
    )
    combined = " ".join(
        qblog[field]
        for field in (
            "problem",
            "process",
            "why",
            "constraints",
            "outcome",
            "cta",
            "cta_body",
        )
    )
    assert combined.count("CMS") == 1
    assert details["porla"]["cta_body"] == (
        "Built for teachers tired of chasing homework over email."
    )
    aimerge = details["aimerge"]
    assert aimerge["real_caption"] == (
        "Example terminal transcript: conflict proposed and resolved (path shortened)"
    )
    assert aimerge["real_alt"] == (
        "Example terminal transcript showing a merge conflict, AI proposal applied, "
        "and processing completed; local path shortened"
    )


def test_round44_qblog_cover_rows_and_std_dims(app):
    source = (
        Path(app.root_path) / "scripts" / "generate_project_covers.py"
    ).read_text()
    region = source.split("def cover_qblog", 1)[1].split("def cover_xcall", 1)[0]
    assert (
        '("aicom (i hate writing commit messages, '
        'so i automated them)", "Oct 2025")' in region
    )
    assert (
        '("Payment Systems: the simple map, the messy details", "Sep 2025")' in region
    )
    assert '"aicom (i hate writing commit messages)"' not in region
    with app.test_request_context("/projects"):
        dims = app.jinja_env.filters["image_dims"]
        assert dims("/static/projects/qblog.webp") == (1600, 1000)
        assert dims("/static/projects/qblog-hero.webp") == (1600, 686)
        assert dims("/static/projects/qblog-xs.webp") == (448, 280)


def test_round44_constraints_sublabel_and_outcome_scale_all_slugs(app):
    sublabel = (
        '<p class="text-sm text-gray-600 dark:text-gray-400 -mt-1 mb-3">'
        "The tradeoffs, stated plainly.</p>"
    )
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        # Round53: sublabel on every standalone Constraints section.
        assert sublabel in section, slug
        # Round66: aicom Outcome demotes to text-2xl (CTA terminal peaks).
        _oc = "text-2xl" if slug == "aicom" else "text-3xl"
        assert f'<h2 class="font-serif {_oc} font-bold mb-3">Outcome</h2>' in section, (
            slug
        )


def test_round44_real_figure_zoom_link(app):
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        if slug == "xcall":
            assert "screenshot full size" not in section, slug
            assert "-real.webp" not in section, slug
            continue
        anchor = re.search(
            rf'<a href="/static/projects/{slug}-real\.webp\?v=[^"]+"\s+'
            rf'aria-label="View {re.escape(title)} screenshot full size"\s+'
            rf'class="real-zoom block[^"]*"\s*>'
            rf"\s*<img",
            section,
        )
        assert anchor is not None, slug
        assert 'target="_blank"' not in anchor.group(0)
        assert section.index("</a>", anchor.start()) < section.index(
            "<figcaption", anchor.start()
        ), slug


def test_round44_xcall_dead_config_and_filter_others(app):
    import app as app_module

    xcall = app_module.PROJECT_DETAILS["xcall"]
    assert "real_width" not in xcall
    assert "figure_variant" not in xcall
    with app.test_request_context("/projects"):
        real_image = app.jinja_env.filters["real_image"]
        assert real_image("xcall") == {}
        for slug in ("aicom", "qblog", "porla", "aimerge"):
            real = real_image(slug)
            assert real, slug
            assert f"/static/projects/{slug}-real.webp?v=" in real["src"], slug
    _, xsection = _slug_focus_html(app, "xCall", "xcall")
    assert "/static/projects/xcall-real" not in xsection
    assert xsection.count("<figure") == 1


def test_round45_illustration_caption_all_slugs(app):
    caption = (
        '<figcaption class="text-xs text-gray-600 dark:text-gray-400 mt-2">'
        "Illustration</figcaption>"
    )
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        assert section.count(caption) == 1, slug


def test_round45_xcall_real_note_and_others_without(app):
    import app as app_module

    note = "No screenshot: calls need two people."
    assert app_module.PROJECT_DETAILS["xcall"]["real_note"] == note
    for slug, detail in app_module.PROJECT_DETAILS.items():
        if slug != "xcall":
            assert "real_note" not in detail, slug
    _, xsection = _slug_focus_html(app, "xCall", "xcall")
    # Round49: xcall order drops the real token, so the note paragraph
    # no longer renders (the real_note field itself is retained).
    assert (
        f'<p class="mt-4 text-sm text-gray-600 dark:text-gray-400">{note}</p>'
        not in xsection
    )
    assert note not in xsection
    assert "/static/projects/xcall-real" not in xsection
    assert xsection.count("<figure") == 1
    for title, slug in KNOWN_SLUGS:
        if slug == "xcall":
            continue
        _, section = _slug_focus_html(app, title, slug)
        assert note not in section, slug


def test_round45_aimerge_full_transcript_image(app):
    from PIL import Image

    import app as app_module

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert aimerge["real_caption"] == (
        "Example terminal transcript: conflict proposed and resolved (path shortened)"
    )
    assert aimerge["real_alt"] == (
        "Example terminal transcript showing a merge conflict, AI proposal "
        "applied, and processing completed; local path shortened"
    )
    transcript = aimerge["transcript"]
    # Round55: trimmed to the crop span (old indices minus 10, tail cut).
    assert len(transcript) == 20
    assert transcript[0] == ">>> Processing example.txt"
    assert transcript[13].startswith("Apply AI suggestion?")
    assert transcript[14] == "ERROR: Please enter 'y' or 'n'."
    assert transcript[15].startswith("Apply AI suggestion?")
    assert transcript[17] == "INFO: Updated example.txt with AI resolutions."
    assert transcript[19] == "INFO: Conflict processing completed."
    assert transcript[-1] == "INFO: Conflict processing completed."
    assert not any("GEMINI_API_KEY" in line for line in transcript)
    assert not any("Review changes" in line for line in transcript)

    with app.test_request_context("/projects"):
        dims = app.jinja_env.filters["image_dims"]
        assert dims("/static/projects/aimerge-real.webp") == (1200, 856)
        assert dims("/static/projects/aimerge-real-sm.webp") == (672, 479)
        assert dims("/static/projects/aimerge-real-md.webp") == (928, 662)
        assert dims("/static/projects/aimerge-real-xs.webp") == (360, 257)

    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    assert f">{aimerge['real_caption']}</figcaption>" in section
    assert f'alt="{aimerge["real_alt"]}"' in section
    # Verbatim details transcript, ERROR between the two prompts.
    plain = unescape(section)
    first_prompt = plain.index("Apply AI suggestion? (y)es / (n)o:\n")
    error_at = plain.index("ERROR: Please enter 'y' or 'n'.")
    second_prompt = plain.index("Apply AI suggestion? (y)es / (n)o: y")
    assert first_prompt < error_at < second_prompt

    rgb = Image.open(
        Path(app.root_path) / "static" / "projects" / "aimerge-real.webp"
    ).convert("RGB")
    assert rgb.size == (1200, 856)

    # Round53 extended crop: measured ink-band tops, band 0 is
    # Processing, band 12 the rose ERROR line, band 16 (last) the
    # completed line. Review/prompt lines below completed are
    # excluded from the image and (round55) from the transcript field.
    band_tops = [
        15,
        99,
        142,
        183,
        237,
        270,
        309,
        363,
        396,
        435,
        489,
        561,
        603,
        645,
        687,
        729,
        813,
    ]

    def band(index):
        top = band_tops[index]
        return rgb.crop((48, top, 800, top + 36))

    assert (
        sum(1 for px in band(12).getdata() if px[0] > 200 and px[0] - px[1] > 40) > 50
    )
    for index in (0, 12, 16):
        assert sum(1 for px in band(index).getdata() if max(px) > 120) > 50, index


def test_round45_real_lightbox_zoom(app):
    html, section = _slug_focus_html(app, "aicom", "aicom")
    assert 'id="real-lightbox"' in html
    assert 'id="real-lightbox-image"' in html
    close = re.search(r'<button[^>]*id="real-lightbox-close"[^>]*>', html, re.S)
    assert close is not None
    assert 'aria-label="Close image"' in close.group(0)
    assert "min-h-11" in close.group(0) and "min-w-11" in close.group(0)

    anchor = re.search(
        r'<a href="/static/projects/aicom-real\.webp\?v=[^"]+"[^>]*>', section
    )
    assert anchor is not None
    assert 'target="_blank"' not in anchor.group(0)
    assert "real-zoom" in anchor.group(0)

    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    zoom_scripts = [block for block in scripts if "real-zoom" in block]
    assert len(zoom_scripts) == 1
    zoom = zoom_scripts[0]
    assert "event.preventDefault();" in zoom
    assert "lightboxImage.src = link.href;" in zoom
    assert "lightboxImage.alt = imgAlt;" in zoom
    assert "dialog.showModal();" in zoom
    assert "if (event.target === dialog) dialog.close();" in zoom
    assert "Escape" not in zoom

    _, xsection = _slug_focus_html(app, "xCall", "xcall")
    xhtml = render_projects(
        app,
        [make_project(title="xCall", image_url="/static/projects/xcall.webp")],
        focus_project=make_project(
            title="xCall", image_url="/static/projects/xcall.webp"
        ),
        request_path="/projects/xcall",
    )
    assert 'id="real-lightbox"' not in xsection
    assert 'id="real-lightbox"' not in xhtml

    index_html = render_projects(app, _five_real_projects())
    assert 'id="real-lightbox"' not in index_html
    assert "real-zoom" not in index_html


def test_round45_qblog_cover_hero_copy(app):
    source = (
        Path(app.root_path) / "scripts" / "generate_project_covers.py"
    ).read_text()
    region = source.split("def cover_qblog", 1)[1].split("def cover_xcall", 1)[0]
    assert '"Thoughts on design,"' in region
    assert '"technology & life."' in region
    assert (
        '"A collection of essays and observations on the things that matter."' in region
    )
    assert "hey! i'm ollayor" not in region
    assert "i break things" not in region
    with app.test_request_context("/projects"):
        dims = app.jinja_env.filters["image_dims"]
        assert dims("/static/projects/qblog.webp") == (1600, 1000)
        assert dims("/static/projects/qblog-hero.webp") == (1600, 686)
        assert dims("/static/projects/qblog-md.webp") == (1024, 640)
        assert dims("/static/projects/qblog-sm.webp") == (828, 518)
        assert dims("/static/projects/qblog-xs.webp") == (448, 280)
    from PIL import Image

    img = Image.open(
        Path(app.root_path) / "static" / "projects" / "qblog.webp"
    ).convert("L")
    # Headline block carries bright ink in the upper content area.
    band = img.crop((130, 250, 1000, 470))
    assert sum(1 for value in band.getdata() if value > 150) > 500


def test_round46_porla_cta_heading_text_3xl(app):
    # Round66 supersedes: bubble CTA heading is flat text-2xl.
    html, _ = _slug_focus_html(app, "porla", "porla")
    cta = _cta_segment(html)
    heading = re.search(r'<h2 class="([^"]*)">', cta)
    assert heading is not None
    assert heading.group(1) == "font-serif text-2xl font-bold tracking-tight"


def test_round46_slug_illustration_caption_after_aspect_div(app):
    caption = (
        '<figcaption class="text-xs text-gray-600 dark:text-gray-400 mt-2">'
        "Illustration</figcaption>"
    )
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        assert section.count(caption) == 1, slug
        figure = re.search(r'<figure class="mt-6 max-w-2xl">', section)
        assert figure is not None, slug
        # Outer figure is plain: no crop classes of its own.
        assert "overflow-hidden" not in figure.group(0), slug
        assert "aspect-" not in figure.group(0), slug
        aspect_at = section.index(
            '<div class="aspect-[16/10] w-full overflow-hidden rounded-2xl">'
        )
        assert figure.start() < aspect_at, slug
        aspect_close = section.index("</div>", aspect_at)
        caption_at = section.index(caption)
        # Caption is a sibling after the aspect wrapper closes, still
        # inside the figure: visible, never cropped by overflow-hidden.
        assert aspect_close < caption_at, slug
        assert caption_at < section.index("</figure>", caption_at), slug


def test_round46_card_illustration_badge_per_card(app):
    badge = (
        '<span class="absolute bottom-2 left-2 rounded-full bg-black/60 '
        'text-white text-[10px] leading-none px-2 py-1">Illustration</span>'
    )
    html = render_projects(app, _five_real_projects(), essay_count=13)
    articles = ARTICLE_RE.findall(html)
    assert len(articles) == 5
    for article in articles:
        assert article.count(badge) == 1, article[:120]
        # Badge sits inside the image wrapper: after the cover img,
        # before the card title row.
        assert article.index("<img") < article.index(badge)
        assert article.index(badge) < article.index("project-title-link")


def test_round46_porla_splice_whitespace_trimmed(app):
    from PIL import Image

    root = Path(app.root_path) / "static" / "projects"
    img = Image.open(root / "porla-real.webp").convert("RGB")
    assert img.size == (672, 650)
    assert Image.open(root / "porla-real-sm.webp").size == (448, 433)
    assert Image.open(root / "porla-real-xs.webp").size == (360, 348)
    with app.test_request_context("/projects"):
        real = app.jinja_env.filters["real_image"]("porla")
        assert (real["width"], real["height"]) == (672, 650)

    width, height = img.size
    dark_rows = []
    green_rows = []
    white_run = []
    longest_white = 0
    current_white = 0
    for y in range(height):
        px = list(img.crop((0, y, width, y + 1)).getdata())
        dark = sum(1 for r, g, b in px if r < 120 and g < 120 and b < 120)
        green = sum(1 for r, g, b in px if g > 100 and g > r + 20 and g > b + 20)
        near_white = sum(1 for r, g, b in px if r > 242 and g > 242 and b > 242) / width
        if dark > 20:
            dark_rows.append(y)
        if green > width // 2:
            green_rows.append(y)
        if near_white > 0.98:
            current_white += 1
            white_run.append(y)
            longest_white = max(longest_white, current_white)
        else:
            current_white = 0

    assert dark_rows and green_rows
    bar_top = green_rows[0]
    last_text = max(y for y in dark_rows if y < bar_top)
    # 12px kept under the last text row + 12px above the Start bar.
    assert bar_top - last_text - 1 == 24
    # Welcome lines, course lines, and the final instruction line all
    # keep their ink; the Start bar keeps its full height (unclipped).
    assert any(y < 200 for y in dark_rows)
    assert any(300 < y < last_text - 40 for y in dark_rows)
    assert any(last_text - 20 <= y <= last_text for y in dark_rows)
    assert green_rows[-1] - green_rows[0] + 1 >= 60
    # Dead whitespace is gone: the longest near-white run (top margin)
    # stays under 15% of the spliced height.
    assert longest_white / height < 0.15


def test_round46_porla_caption_notes_trimmed_alt_true(app):
    import app as app_module

    porla = app_module.PROJECT_DETAILS["porla"]
    assert porla["real_caption"].endswith("(whitespace trimmed)")
    assert porla["real_caption"].startswith(
        "Porla bot welcome message (Uzbek): 'Welcome to Porla"
    )
    assert porla["real_alt"] == (
        "Porla bot welcome message in Uzbek (freelancing courses welcome, "
        "press Start to begin) with green Start button"
    )
    _, section = _slug_focus_html(app, "porla", "porla")
    assert porla["real_caption"] in unescape(section)


def test_round46_aimerge_retry_highlight_disjoint():
    import app as app_module

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    target = aimerge["highlights"][1]["text"]
    assert target == "A repo-wide queue of conflicts clears in one batch pass"
    sources = [
        aimerge["process"],
        aimerge["outcome"],
        aimerge["highlights"][0]["text"],
        aimerge["highlights"][2]["text"],
    ]
    for source in sources:
        assert _norm(target) not in _norm(source), source
        assert _norm(source) not in _norm(target), source
    texts = [h["text"] for h in aimerge["highlights"]]
    for i, one in enumerate(texts):
        for other in texts[i + 1 :]:
            assert _norm(one) not in _norm(other)
            assert _norm(other) not in _norm(one)


def test_round46_cta_heading_scale_all_styles(app):
    expected_cta_classes = {
        "aicom": (
            "font-serif text-3xl md:text-4xl font-bold tracking-tight text-neutral-100"
        ),
        "qblog": "font-serif italic text-2xl font-bold tracking-tight",
        "xcall": "font-serif text-2xl font-bold tracking-tight",
        "porla": "font-serif text-2xl font-bold tracking-tight",
        "aimerge": "font-serif text-2xl font-bold tracking-tight",
    }
    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug, expected_class in expected_cta_classes.items():
        html, _ = _slug_focus_html(app, titles[slug], slug)
        heading = re.search(r'<h2 class="([^"]*)">', _cta_segment(html))
        assert heading is not None, slug
        assert heading.group(1) == expected_class, slug
        # Round66 scales: only the terminal CTA (aicom) peaks at
        # text-3xl md:text-4xl; every other CTA heading is flat text-2xl.
        if slug == "aicom":
            assert "text-3xl md:text-4xl" in heading.group(1), slug
        elif slug == "qblog":
            assert "italic text-2xl font-bold" in heading.group(1), slug
            assert "md:text-4xl" not in heading.group(1), slug
        else:
            assert heading.group(1) == (
                "font-serif text-2xl font-bold tracking-tight"
            ), slug


def test_round46_lightbox_img_static_attrs(app):
    import app as app_module

    for slug in ("aicom", "porla"):
        html, _ = _slug_focus_html(app, slug, slug)
        tag = re.search(r'<img id="real-lightbox-image"[^>]*>', html, re.S)
        assert tag is not None, slug
        markup = tag.group(0)
        # No static src: JS assigns src/alt when the lightbox opens.
        assert "src=" not in markup, slug
        assert "srcset" not in markup, slug
        detail = app_module.PROJECT_DETAILS[slug]
        assert f'alt="{detail["real_alt"]}"' in markup, slug
        with app.test_request_context("/projects"):
            real = app.jinja_env.filters["real_image"](slug)
        assert f'width="{real["width"]}"' in markup, slug
        assert f'height="{real["height"]}"' in markup, slug
        assert "lightboxImage.src = link.href;" in html, slug
        assert "lightboxImage.alt = imgAlt;" in html, slug


def test_round47_xcall_cover_silhouettes_chips_pills_and_dims(app):
    from PIL import Image

    source = (
        Path(app.root_path) / "scripts" / "generate_project_covers.py"
    ).read_text()
    region = source.split("def cover_xcall", 1)[1].split("def cover_porla", 1)[0]
    # Round48 figures: shirt + hair + face ellipses per tile.
    # Round49 adds two more td.ellipse sites: You's ears and the eyes.
    # Round52 V4 adds the chin-shadow ellipse.
    assert region.count("td.ellipse(") == 7
    assert "skins = [(242, 200, 160), (184, 124, 84)]" in region
    assert "hairs = [(101, 67, 33), (18, 16, 20)]" in region
    assert "shirts = [(20, 148, 136), (30, 58, 138)]" in region
    # Round50 V3: varied head sizes/positions (Friend smaller+lower).
    assert "head_d = int(th * 0.52)" in region
    assert "head_cy = int(th * (0.38 if i == 0 else 0.42))" in region
    assert "GaussianBlur" in region
    assert '"YOU"' in region and '"STRANGER"' in region
    # Bottom-left label chips drawn as rounded rects on each tile.
    assert "chip_font" in region and "td.rounded_rectangle(" in region
    # Control bar pills: glyph pills plus Next/Stop text pills.
    assert '"Next"' in region and '"Stop"' in region
    assert "mono(28)" in region
    assert "mono(72, bold=True)" in region
    assert "pill_h" in region

    root = Path(app.root_path) / "static" / "projects"
    with app.test_request_context("/projects"):
        dims = app.jinja_env.filters["image_dims"]
        assert dims("/static/projects/xcall.webp") == (1600, 1000)
        assert dims("/static/projects/xcall-md.webp") == (1024, 640)
        assert dims("/static/projects/xcall-sm.webp") == (828, 518)
        assert dims("/static/projects/xcall-xs.webp") == (448, 280)
        assert dims("/static/projects/xcall-hero.webp") == (1600, 686)
        assert dims("/static/projects/xcall-hero-md.webp") == (896, 384)

    img = Image.open(root / "xcall.webp").convert("RGB")
    # Round48: head centers carry the skin tones (you light, friend
    # medium); heads span ~55% of the 640px tile height.
    left_head = img.getpixel((421, 403))
    right_head = img.getpixel((1179, 429))
    for got, expected in (
        (left_head, (242, 200, 160)),
        (right_head, (184, 124, 84)),
    ):
        assert all(abs(g - e) <= 16 for g, e in zip(got, expected, strict=True)), (
            got,
            expected,
        )
    # Stop pill: rose ink concentrated in the control-bar band.
    bar = img.crop((0, 800, img.width, 1000))
    rose = sum(
        1 for p in bar.getdata() if p[0] > 200 and p[0] - p[1] > 60 and p[0] - p[2] > 60
    )
    assert rose > 1000, rose
    # 448 rendition (native xs) keeps the rose Stop pill readable ink.
    xs_img = Image.open(root / "xcall-xs.webp").convert("RGB")
    xs_rose = sum(
        1
        for p in xs_img.getdata()
        if p[0] > 200 and p[0] - p[1] > 60 and p[0] - p[2] > 60
    )
    assert xs_rose > 50, xs_rose


def test_round47_aimerge_example_caption_honesty(app):
    import app as app_module

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert aimerge["real_caption"] == (
        "Example terminal transcript: conflict proposed and resolved (path shortened)"
    )
    assert aimerge["real_alt"] == (
        "Example terminal transcript showing a merge conflict, AI proposal "
        "applied, and processing completed; local path shortened"
    )
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    assert (
        ">Example terminal transcript: conflict proposed and resolved "
        "(path shortened)</figcaption>" in section
    )
    assert f'alt="{aimerge["real_alt"]}"' in section


def test_round47_cta_markers_per_slug(app):
    titles = {slug: title for title, slug in KNOWN_SLUGS}

    aicom_html, _ = _slug_focus_html(app, titles["aicom"], "aicom")
    cta = _cta_segment(aicom_html)
    # Round61: install line sits in the dark terminal CTA between
    # heading and body in DOM order (visual order classes preserved).
    assert "$ npm install -g aicom" in cta
    assert (
        cta.index("Ship your next commit without the stall.")
        < cta.index("$ npm install -g aicom")
        < cta.index("Single-purpose CLIs for the work you repeat every day.")
        < cta.index("Discuss a tool build")
    )
    assert "xcall.ollayor.uz</span>" not in cta
    assert "@porlabot" not in cta

    xcall_html, _ = _slug_focus_html(app, titles["xcall"], "xcall")
    cta = _cta_segment(xcall_html)
    assert "font-mono text-xs" in cta
    assert ">xcall.ollayor.uz</span>" in cta
    assert (
        cta.index("Videochat infrastructure")
        < cta.index("xcall.ollayor.uz")
        < cta.index("Try the live demo")
    )
    assert "npm install -g aicom" not in cta
    assert "@porlabot" not in cta

    porla_html, _ = _slug_focus_html(app, titles["porla"], "porla")
    cta = _cta_segment(porla_html)
    anchor = '<a href="https://t.me/porlabot" class="inline-flex items-center min-h-11 py-2 font-mono text-sm underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gray-900 dark:focus-visible:ring-white rounded-sm">@porlabot</a>'
    assert anchor in cta
    # Inside the bubble: after body and button (round61 native last),
    # before the bubble closes.
    assert cta.index(
        "Built for teachers tired of chasing homework over email."
    ) < cta.index(anchor)
    assert cta.index(anchor) < cta.index("</div>", cta.index(anchor))
    assert cta.index("Open the bot") < cta.index(anchor)
    assert "npm install -g aicom" not in cta

    for slug in ("qblog", "aimerge"):
        html, _ = _slug_focus_html(app, titles[slug], slug)
        seg = _cta_segment(html)
        assert "npm install -g aicom" not in seg, slug
        assert ">xcall.ollayor.uz</span>" not in seg, slug
        assert ">@porlabot</a>" not in seg, slug

    index_html = render_projects(app, _five_real_projects(), essay_count=13)
    seg = _cta_segment(index_html)
    assert "npm install -g aicom" not in seg
    assert ">xcall.ollayor.uz</span>" not in seg
    assert ">@porlabot</a>" not in seg


def test_round47_lightbox_caption_describedby_and_aria_label_js(app):
    import app as app_module

    html, _ = _slug_focus_html(app, "porla", "porla")
    dialog = re.search(r'<dialog id="real-lightbox"[^>]*>', html, re.S)
    assert dialog is not None
    assert 'aria-describedby="real-lightbox-caption"' in dialog.group(0)
    assert 'aria-label="porla screenshot"' in dialog.group(0)
    caption = re.search(
        r'<p id="real-lightbox-caption" class="text-sm text-gray-600 '
        r'dark:text-gray-400 mt-3">(.*?)</p>',
        html,
        re.S,
    )
    assert caption is not None
    assert (
        unescape(caption.group(1))
        == (app_module.PROJECT_DETAILS["porla"]["real_caption"])
    )
    # Caption sits inside the dialog after the image.
    assert html.index('id="real-lightbox-image"') < caption.start()
    assert caption.start() < html.index("</dialog>", caption.start())
    # Image height leaves room so the caption stays visible in the cap.
    assert "max-h-[calc(100dvh-6rem)]" in html
    # Round50: JS must not overwrite the static dialog aria-label.
    assert "dialog.setAttribute('aria-label', imgAlt);" not in html
    assert "var imgAlt = figureImage ? figureImage.alt : '';" in html
    assert "lightboxImage.alt = imgAlt;" in html
    assert "captionEl.textContent = figcaption.textContent;" in html

    aicom_html, _ = _slug_focus_html(app, "aicom", "aicom")
    assert 'aria-describedby="real-lightbox-caption"' in aicom_html
    assert "aicom, real terminal run" in unescape(aicom_html)


def test_round47_code_single_sources(app):
    source = _both_template_source(app)

    # Round50: CTA heading classes live in app.py CTA_STYLE_CLASSES;
    # the template CTA region carries no size literal.
    cta_start = source.index("{% set _cta_style")
    cta_region = source[cta_start : source.index("</section>", cta_start)]
    assert cta_region.count("text-3xl md:text-4xl") == 0

    # sec_real consumes real.sizes + real.figure_variant exclusively.
    macro = source.split("{% macro sec_real", 1)[1].split("{% endmacro %}", 1)[0]
    assert "display_w=none" not in macro
    assert "_display_w = display_w" not in macro
    assert "_sizes" not in macro
    assert 'sizes="{{ real.sizes }}"' in macro
    assert "real.figure_variant" in macro
    assert "detail.figure_variant" not in macro
    assert (
        "sec_real(_focus_detail, _real, focus_project.title, _display_w)" not in source
    )
    # Round52: the dead top-level _display_w recompute is gone; the
    # real_image filter display_width is the single source.
    assert (
        "{% set _display_w = _focus_detail.real_width if _focus_detail "
        "and _focus_detail.real_width else cover_display_px %}" not in source
    )
    assert "_display_w" not in source

    # sec_outcome: one wrapper div, conditional band extras only.
    outcome = source.split("{% macro sec_outcome", 1)[1].split("{% endmacro %}", 1)[0]
    assert outcome.count('<div class="mt-12') == 1
    assert "_outcome_style == 'band'" in outcome


def test_round47_qblog_real_bottom_crop(app):
    # Round49: dark recapture; ink is bright on a dark background.
    from PIL import Image

    root = Path(app.root_path) / "static" / "projects"
    with app.test_request_context("/projects"):
        dims = app.jinja_env.filters["image_dims"]
        assert dims("/static/projects/qblog-real.webp") == (1200, 416)
        assert dims("/static/projects/qblog-real-sm.webp") == (672, 233)
        real = app.jinja_env.filters["real_image"]("qblog")
        assert (real["width"], real["height"]) == (1200, 416)
        assert " 672w" in real["srcset"]

    img = Image.open(root / "qblog-real.webp").convert("L")
    assert img.size == (1200, 416)
    # Dark background: the bottom pad strip averages near-black (the
    # dim hero photo keeps a few pixels up to ~91 at the right edge).
    pad = img.crop((0, img.height - 24, img.width, img.height))
    pad_values = list(pad.getdata())
    assert sum(pad_values) / len(pad_values) < 30
    # Last bright row is the row-2 date line; exactly 24px of pad follows.
    last_ink = -1
    for y in range(img.height - 1, -1, -1):
        if max(img.crop((0, y, img.width, y + 1)).getdata()) > 140:
            last_ink = y
            break
    assert last_ink == 392, last_ink
    assert img.height - last_ink - 1 == 23
    # Row 2 (title through date) is complete above the crop.
    row2 = img.crop((0, 238, img.width, 416))
    assert sum(1 for v in row2.getdata() if v > 140) > 3000
    # sm rendition derives from the cropped std (672w, same aspect).
    sm = Image.open(root / "qblog-real-sm.webp")
    assert sm.size == (672, round(416 * 672 / 1200))


def test_round48_aimerge_cta_prompt_before_heading(app):
    import app as app_module

    details = app_module.PROJECT_DETAILS
    assert (
        details["aimerge"]["cta_prompt"] == "$ ship branches without fighting markers"
    )
    for slug in ("aicom", "qblog", "xcall", "porla"):
        assert "cta_prompt" not in details[slug], slug

    html, _ = _slug_focus_html(app, "aimerge", "aimerge")
    cta = _cta_segment(html)
    prompt = (
        '<p class="text-sm font-mono text-gray-600 dark:text-gray-400 mb-2">'
        "$ ship branches without fighting markers</p>"
    )
    assert prompt in cta
    assert cta.index("$ ship branches without fighting markers") < cta.index(
        details["aimerge"]["cta"]
    )
    # Stacked plain order after the prompt: heading, body, button.
    assert (
        cta.index(details["aimerge"]["cta"])
        < cta.index(details["aimerge"]["cta_body"])
        < cta.index(details["aimerge"]["cta_button"]["label"])
    )
    for title, slug in KNOWN_SLUGS:
        if slug == "aimerge":
            continue
        other_html, _ = _slug_focus_html(app, title, slug)
        assert "$ ship branches without fighting markers" not in _cta_segment(
            other_html
        ), slug


def test_round48_qblog_quote_cta_text_link(app):
    html, _ = _slug_focus_html(app, "qblog", "qblog")
    cta = _cta_segment(html)
    anchor = re.search(r"<a\b([^>]*)>\s*Read the essays\b(.*?)</a>", cta, re.S)
    assert anchor is not None
    attrs = anchor.group(1)
    assert "underline" in attrs
    assert "underline-offset-4" in attrs
    assert "rounded-full" not in attrs
    assert "bg-gray-900" not in attrs
    assert "bg-white" not in attrs
    assert 'href="/blog"' in attrs
    assert '<span aria-hidden="true">→</span>' in anchor.group(2)


def test_round48_aicom_xcall_cta_body_exact_and_disjoint():
    import app as app_module

    def assert_disjoint(text, sources):
        body = _norm(text)
        for source in sources:
            assert body not in _norm(source), source
            assert _norm(source) not in body, source
            for sentence in re.split(r"(?<=[.!?])\s+", source):
                if sentence.strip():
                    assert _norm(sentence) not in body, sentence
                    assert body not in _norm(sentence), sentence

    aicom = app_module.PROJECT_DETAILS["aicom"]
    assert aicom["cta_body"] == "Single-purpose CLIs for the work you repeat every day."
    assert_disjoint(aicom["cta_body"], [aicom["process"], aicom["outcome"]])

    xcall = app_module.PROJECT_DETAILS["xcall"]
    assert xcall["cta_body"] == (
        "Videochat infrastructure you can embed without building WebRTC plumbing."
    )
    assert_disjoint(xcall["cta_body"], [xcall["outcome"], xcall["cta"]])


def test_round48_cta_native_single_source(app):
    import app as app_module

    details = app_module.PROJECT_DETAILS
    # Round55: aicom cta_native restored (terminal install line).
    assert details["aicom"]["cta_native"] == {
        "text": "$ npm install -g aicom",
        "href": None,
    }
    assert details["xcall"]["cta_native"] == {
        "text": "xcall.ollayor.uz",
        "href": None,
    }
    assert details["porla"]["cta_native"] == {
        "text": "@porlabot",
        "href": "https://t.me/porlabot",
    }
    # Round65: qblog gains a count-aware native line; aimerge has none.
    assert details["qblog"]["cta_native"] == {
        "text": "{essays} essays published",
        "href": None,
    }
    assert "cta_native" not in details["aimerge"]

    source = _both_template_source(app)
    assert source.count("$ npm install -g aicom") == 0
    assert source.count("xcall.ollayor.uz") == 0
    assert source.count("@porlabot") == 0
    # One sec_cta macro, one call site covering index fallback and slug.
    assert source.count("{% macro sec_cta") == 1
    assert source.count("{{ pm.sec_cta(") == 1
    assert "detail.cta_native" in source

    titles = {slug: title for title, slug in KNOWN_SLUGS}
    aicom_html, _ = _slug_focus_html(app, titles["aicom"], "aicom")
    assert "$ npm install -g aicom" in _cta_segment(aicom_html)
    xcall_html, _ = _slug_focus_html(app, titles["xcall"], "xcall")
    assert ">xcall.ollayor.uz</span>" in _cta_segment(xcall_html)
    porla_html, _ = _slug_focus_html(app, titles["porla"], "porla")
    assert (
        '<a href="https://t.me/porlabot" class="inline-flex items-center min-h-11 py-2 font-mono text-sm underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gray-900 dark:focus-visible:ring-white rounded-sm">@porlabot</a>'
        in _cta_segment(porla_html)
    )

    # Index CTA stays the generic fallback with no natives.
    index_html = render_projects(app, _five_real_projects(), essay_count=13)
    seg = _cta_segment(index_html)
    assert "Have an idea that needs building?" in seg
    assert "I take on freelance builds — web apps, bots, and developer tools." in seg
    assert "Start a project" in seg
    assert "$ npm install -g aicom" not in seg
    assert ">xcall.ollayor.uz</span>" not in seg
    assert ">@porlabot</a>" not in seg


def test_round48_porla_transcript_en_details(app):
    import app as app_module

    expected = [
        "Welcome to Porla freelancing courses!",
        "This bot helps you learn the skills you need to grow your freelancing practice:",
        "• Courses on trade, e-commerce, SMM, personal branding, and Upwork",
        "• Support and guidance from experienced mentors",
        "• A dedicated platform for supporting women",
        "Press “Start” to begin!",
    ]
    porla = app_module.PROJECT_DETAILS["porla"]
    assert porla["transcript_en"] == expected
    for slug in ("aicom", "qblog", "xcall", "aimerge"):
        assert "transcript_en" not in app_module.PROJECT_DETAILS[slug], slug

    _, section = _slug_focus_html(app, "porla", "porla")
    assert (
        '<summary class="cursor-pointer text-sm font-medium">English translation</summary>'
        in section
    )
    text = unescape(section)
    for line in expected:
        assert line in text, line

    # aimerge keeps its own verbatim transcript details (distinct summary).
    _, asection = _slug_focus_html(app, "aimerge", "aimerge")
    assert (
        '<summary class="cursor-pointer text-sm font-medium">Read transcript</summary>'
        in asection
    )
    assert "English translation" not in asection
    assert "ERROR: Please enter 'y' or 'n'." in unescape(asection)

    for title, slug in KNOWN_SLUGS:
        if slug == "porla":
            continue
        _, other_section = _slug_focus_html(app, title, slug)
        assert "English translation" not in other_section, slug


def test_round48_xcall_cover_figures_pixels(app):
    from PIL import Image

    root = Path(app.root_path) / "static" / "projects"
    img = Image.open(root / "xcall.webp").convert("RGB")

    def near(pixel, expected, tol=24):
        return all(abs(g - e) <= tol for g, e in zip(pixel, expected, strict=True))

    # Skin-tone head centers (you light, stranger medium).
    assert near(img.getpixel((421, 403)), (242, 200, 160)), img.getpixel((421, 403))
    assert near(img.getpixel((1179, 429)), (184, 124, 84)), img.getpixel((1179, 429))
    # You: short brown hair crescent above the face center column.
    assert near(img.getpixel((421, 185)), (101, 67, 33)), img.getpixel((421, 185))
    # Stranger: long black hair beside the face, over the navy shirt.
    # Round55 V6: narrower hair; probe sits in pure hair just inside
    # the groove band (old x=1016 now lands on a groove stroke).
    assert near(img.getpixel((1023, 500)), (18, 16, 20)), img.getpixel((1023, 500))
    # Shirt shoulders fill the tile bottoms.
    assert near(img.getpixel((421, 760)), (20, 148, 136)), img.getpixel((421, 760))
    assert near(img.getpixel((1439, 760)), (30, 58, 138)), img.getpixel((1439, 760))
    # Head diameter ~55% of the 640px tile height (no upper void).
    skin_rows = [
        y
        for y in range(160, 800)
        if (lambda p: p[0] > 200 and p[1] > 150)(img.getpixel((421, y)))
    ]
    # Round50 V3: neck trapezoid extends the skin column below the chin.
    assert skin_rows and 300 < (max(skin_rows) - min(skin_rows)) < 430
    # 448px downscale of std keeps both skin tones at the centers.
    small = img.resize((448, 280), Image.LANCZOS)
    assert near(small.getpixel((118, 113)), (242, 200, 160), tol=32)
    assert near(small.getpixel((330, 120)), (184, 124, 84), tol=32)
    # Cover alt copy unchanged.
    import app as app_module

    assert app_module.PROJECT_DETAILS["xcall"]["cover_alt"] == (
        "Illustration of an xCall call screen with two participant tiles labelled YOU and STRANGER, microphone and camera toggle shapes, and Next and Stop controls"
    )


def test_round49_orders_headings_pairwise_and_merged_sections(app):
    import itertools

    import app as app_module

    expected_orders = {
        "aicom": [
            "problem",
            "process",
            "highlights",
            "real",
            "outcome",
            "stack",
            "constraints",
            "next",
            "learnings",
        ],
        "aimerge": [
            "problem",
            "run",
            "real",
            "process",
            "highlights",
            "outcome",
            "constraints",
            "next",
            "learnings",
        ],
        "porla": [
            "highlights",
            "real",
            "problem",
            "run",
            "outcome",
            "stack",
            "constraints",
            "next",
            "learnings",
        ],
        "qblog": [
            "problem",
            "process",
            "constraints",
            "highlights",
            "real",
            "outcome",
            "stack",
            "next",
            "learnings",
        ],
        "xcall": [
            "outcome",
            "problem",
            "process",
            "highlights",
            "run",
            "stack",
            "constraints",
            "next",
            "learnings",
        ],
    }
    details = app_module.PROJECT_DETAILS
    for slug, order in expected_orders.items():
        assert details[slug]["order"] == order, slug

    def headings_of(section):
        return [
            re.sub(r"<[^>]+>", "", h).strip()
            for h in re.findall(r"<h2[^>]*>(.*?)</h2>", section, re.S)
        ]

    sections = {}
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        sections[slug] = section
    # Every pair of heading sequences differs in at least 3 zip
    # positions, and shares at most 5 headings at the same position
    # (measured max same-position share is 3; set-intersection share
    # runs higher because the same heading kinds recur across slugs).
    seq = {
        slug: [t for t in details[slug]["order"] if t != "real"]
        for slug in expected_orders
    }
    for a, b in itertools.combinations(seq, 2):
        diffs = sum(1 for x, y in zip(seq[a], seq[b], strict=False) if x != y)
        same_pos = sum(1 for x, y in zip(seq[a], seq[b], strict=False) if x == y)
        assert diffs >= 3, (a, b, diffs)
        assert same_pos <= 5, (a, b, same_pos)

    merged_cls = 'class="mt-3 text-sm text-gray-600 dark:text-gray-400"'
    # Round53: constraints standalone h2 on every slug; merged
    # mt-3 paragraph markers absent. aicom next under Learnings.
    aicom = sections["aicom"]
    ad = details["aicom"]
    assert f"<p {merged_cls}>{ad['constraints']}</p>" not in aicom
    assert aicom.index(">Stack</h2>") < aicom.index(">Constraints</h2>")
    assert aicom.index(">Constraints</h2>") < aicom.index(ad["constraints"])
    # Round57: aicom next standalone before Learnings, no merged
    # "Next:" paragraph inside the Learnings section.
    assert ">What's next</h2>" in aicom
    assert f"Next: {ad['next']}" not in aicom
    assert aicom.index(ad["next"]) < aicom.index(">Learnings</h2>")
    # aimerge: stack chips as mono line in Outcome; learnings standalone after Next.
    aimerge = sections["aimerge"]
    amd = details["aimerge"]
    assert (
        '<p class="font-mono text-sm text-gray-600 dark:text-gray-400 mt-3">Python</p>'
        in aimerge
    )
    assert aimerge.index(amd["outcome"]) < aimerge.index("Python</p>")
    assert aimerge.index(">Outcome</h2>") < aimerge.index("Python</p>")
    assert aimerge.index(amd["next"]) < aimerge.index(amd["learnings"])
    # porla: constraints standalone after Stack; process gone entirely.
    porla = sections["porla"]
    pd = details["porla"]
    assert f"<p {merged_cls}>{pd['constraints']}</p>" not in porla
    assert ">Constraints</h2>" in porla
    assert ">How it works</h2>" not in porla
    assert pd["process"] not in unescape(porla)
    # qblog: next standalone before Learnings (Round57).
    qblog = sections["qblog"]
    qd = details["qblog"]
    assert ">What's next</h2>" in qblog
    assert f"Next: {qd['next']}" not in qblog
    assert qblog.index(qd["next"]) < qblog.index(">Learnings</h2>")
    # xcall: constraints standalone after Stack.
    xcall = sections["xcall"]
    xd = details["xcall"]
    assert f"<p {merged_cls}>{xd['constraints']}</p>" not in xcall
    assert ">Constraints</h2>" in xcall
    assert xcall.index(">Stack</h2>") < xcall.index(xd["constraints"])


def test_round49_closings_cta_shell_and_a11y(app):
    import app as app_module

    details = app_module.PROJECT_DETAILS
    for slug in ("aicom", "aimerge"):
        assert "closing" not in details[slug], slug
    _, aicom = _slug_focus_html(app, "aicom", "aicom")
    assert "Ship the message, keep the flow." not in aicom
    _, aimerge = _slug_focus_html(app, "aimerge", "aimerge")
    assert "Conflicts proposed, not fought." not in aimerge

    def cta_section_class(html):
        m = re.search(
            r'<section\s+id="cta-section"\s+class="reveal mt-20([^"]*)"', html, re.S
        )
        assert m is not None
        return m.group(1)

    xhtml, _ = _slug_focus_html(app, "xCall", "xcall")
    assert "border-t" not in cta_section_class(xhtml)
    assert "pt-12" not in cta_section_class(xhtml)
    phtml, _ = _slug_focus_html(app, "porla", "porla")
    assert "border-t" not in cta_section_class(phtml)
    assert "pt-12" not in cta_section_class(phtml)
    ahtml, _ = _slug_focus_html(app, "aicom", "aicom")
    assert "border-t" in cta_section_class(ahtml)
    assert "pt-12" in cta_section_class(ahtml)

    # A11y: focus section labelled; lightbox labelled by title.
    assert '<section class="mb-10" aria-label="Project details">' in ahtml
    dialog = re.search(r'<dialog id="real-lightbox"[^>]*>', phtml, re.S)
    assert dialog is not None
    assert 'aria-label="porla screenshot"' in dialog.group(0)


def test_round49_copy_exact():
    import app as app_module

    details = app_module.PROJECT_DETAILS
    assert (
        details["qblog"]["outcome"]
        == "From draft to published in one push, with nothing else to tend."
    )
    assert (
        details["porla"]["cta_body"]
        == "Built for teachers tired of chasing homework over email."
    )
    assert [h["text"] for h in details["aimerge"]["highlights"]] == [
        "Your working tree stays exactly as git left it until you decide",
        "A repo-wide queue of conflicts clears in one batch pass",
        "Wrong answers loop back to the prompt, files untouched",
    ]
    assert details["aicom"]["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    assert details["xcall"]["cover_alt"] == (
        "Illustration of an xCall call screen with two participant tiles "
        "labelled YOU and STRANGER, microphone and camera toggle shapes, and Next and Stop controls"
    )


def test_round49_cover_img_and_cta_native_single_sources(app):
    source = _both_template_source(app)
    assert source.count("{% macro cover_img") == 1
    cover_macro = source.split("{% macro cover_img", 1)[1].split("{% endmacro %}", 1)[0]
    assert cover_macro.count("<img") == 1
    card_macro = source.split("{% macro project_card", 1)[1].split("{% endmacro %}", 1)[
        0
    ]
    assert card_macro.count("<img") == 0
    assert "cover_img(cover_src" in card_macro
    assert "cover_img(_focus_std_url" in source

    cta_region = source.split("{% macro sec_cta", 1)[1].split("{% endmacro %}", 1)[0]
    # Round52: anchor/span markup lives once in cta_native_line; each
    # style branch in sec_cta calls it exactly once with map classes.
    native_macro = source.split("{% macro cta_native_line", 1)[1].split(
        "{% endmacro %}", 1
    )[0]
    assert native_macro.count("native.text") == 2
    assert native_macro.count("native.href") == 2
    assert native_macro.count("<a href=") == 1
    assert native_macro.count("<span") == 1
    # Round54: one native render block for all styles.
    # Round65: sec_cta builds the substituted native text (essay
    # count placeholder) and passes a namespace to the macro.
    assert cta_region.count("cta_native_line(namespace(text=_native_text") == 1
    assert (
        cta_region.count(
            "cta_native_line(namespace(text=_native_text, href=detail.cta_native.href),"
        )
        == 1
    )
    assert "_cta_classes.native_wrap" in cta_region
    assert "_cta_classes.native_order" not in cta_region
    assert "_cta_style in ['terminal', 'band', 'bubble']" not in cta_region
    assert cta_region.count("detail.cta_native.text") == 1
    assert cta_region.count("detail.cta_native.href") == 1
    # Native text literals stay out of the template entirely.
    for literal in ("$ npm install -g aicom", "xcall.ollayor.uz", "@porlabot"):
        assert literal not in native_macro + cta_region, literal


def test_round49_xcall_cover_facial_features(app):
    from PIL import Image

    root = Path(app.root_path) / "static" / "projects"
    img = Image.open(root / "xcall.webp").convert("RGB")

    def near(pixel, expected, tol=24):
        return all(abs(g - e) <= tol for g, e in zip(pixel, expected, strict=True))

    # Eyes: dark oval centers for both participants.
    for xy in ((358, 389), (484, 389), (1121, 416), (1237, 416)):
        px = img.getpixel(xy)
        assert max(px) < 100, (xy, px)
    # Smile arc: dark ink concentrated in the mouth band, left face.
    smile = img.crop((340, 490, 502, 540))
    assert sum(1 for p in smile.getdata() if max(p) < 100) > 200
    # Ears (You) protrude at the head sides in darker skin.
    assert near(img.getpixel((255, 420)), (213, 176, 141), tol=20), img.getpixel(
        (255, 420)
    )
    # Round52 V4: Friend hair is one silhouette mass behind the head
    # and shoulders; both sides beside the face read as hair.
    assert near(img.getpixel((1039, 600)), (18, 16, 20)), img.getpixel((1039, 600))
    assert near(img.getpixel((1319, 600)), (18, 16, 20)), img.getpixel((1319, 600))
    # Chin shadow (skin x0.85) sits below the chin over the neck.
    assert near(img.getpixel((421, 588)), (206, 170, 136), tol=20), img.getpixel(
        (421, 588)
    )
    # Face centers stay skin (features sit off-center).
    assert near(img.getpixel((421, 403)), (242, 200, 160)), img.getpixel((421, 403))
    assert near(img.getpixel((1179, 429)), (184, 124, 84)), img.getpixel((1179, 429))
    # 448px downscale: eyes still read as dark dots.
    xs = Image.open(root / "xcall-xs.webp").convert("RGB")
    for xy in ((100, 109), (136, 109), (314, 117), (346, 117)):
        px = xs.getpixel(xy)
        assert max(px) < 110, (xy, px)


def test_round49_qblog_real_dark_capture(app):
    from PIL import Image

    root = Path(app.root_path) / "static" / "projects"
    img = Image.open(root / "qblog-real.webp").convert("L")
    assert img.size == (1200, 416)
    # Dark background at the bottom-left corner, bright row ink.
    assert img.getpixel((10, img.height - 10)) < 60
    row1 = img.crop((0, 37, img.width, 169))
    row2 = img.crop((0, 238, img.width, 393))
    assert sum(1 for v in row1.getdata() if v > 140) > 3000
    assert sum(1 for v in row2.getdata() if v > 140) > 3000
    sm = Image.open(root / "qblog-real-sm.webp")
    assert sm.size == (672, 233)


def test_round52_xcall_cover_v4_faces_distinct(app):
    from PIL import Image

    import app as app_module

    source = (
        Path(app.root_path) / "scripts" / "generate_project_covers.py"
    ).read_text()
    region = source.split("def cover_xcall", 1)[1].split("def cover_porla", 1)[0]
    # Varied heads: Friend smaller and lower than You.
    assert "head_d = int(th * 0.52)" in region
    assert "head_cy = int(th * (0.38 if i == 0 else 0.42))" in region
    # Soft window-rect highlight panels behind heads.
    assert "win_w = int(head_d * 1.9)" in region
    assert "fill=(32, 88, 82)" in region
    # Neck trapezoid connecting head to shoulders (no detached blob).
    assert "neck_top_w" in region and "neck_bot_w" in region
    assert "td.polygon(" in region
    # Round52 V4: single Friend hair silhouette drawn before the
    # neck, shirt after the neck, chin shadow over the neck; no
    # separate side slabs remain.
    assert "groove_frac" in region and "groove_fill" in region
    assert "int(c * 0.85)" in region
    assert region.index("int(head_r * 1.35)") < region.index("neck_top_w =")
    assert region.index("neck_top_w =") < region.index("fill=shirts[i]")
    assert region.index("fill=shirts[i]") < region.index("int(c * 0.85)")
    assert region.index("int(c * 0.85)") < region.index(
        "[scx - head_r, head_cy - head_r, scx + head_r, head_cy + head_r]"
    )
    # You crew collar; round64 unified thin smile arc, no pocket diamond.
    assert "collar_r_x" in region
    assert "pocket_cx" not in region and "pocket_cy" not in region
    assert "td.chord(" not in region
    assert "int(head_r * 0.038)" in region
    assert "int(head_r * 0.085)" not in region
    # Alt/caption copy unchanged.
    assert app_module.PROJECT_DETAILS["xcall"]["cover_alt"] == (
        "Illustration of an xCall call screen with two participant tiles "
        "labelled YOU and STRANGER, microphone and camera toggle shapes, and Next and Stop controls"
    )

    root = Path(app.root_path) / "static" / "projects"
    img = Image.open(root / "xcall.webp").convert("RGB")
    xs_img = Image.open(root / "xcall-xs.webp").convert("RGB")

    def near(pixel, expected, tol=24):
        return all(abs(g - e) <= tol for g, e in zip(pixel, expected, strict=True))

    def dark_count(src, box):
        crop = src.crop(box)
        return sum(1 for p in crop.getdata() if max(p) < 110)

    # Face centers: You (larger, higher) and Friend (smaller, lower).
    assert near(img.getpixel((421, 403)), (242, 200, 160))
    assert near(img.getpixel((1179, 429)), (184, 124, 84))
    # Window-rect panels read behind both heads.
    assert near(img.getpixel((120, 240)), (32, 88, 82), tol=16)
    assert near(img.getpixel((900, 250)), (32, 88, 82), tol=16)
    # Round52 V4: chin shadows (skin x0.85) sit on the slim necks
    # below both chins; Friend hair mass frames the face sides.
    assert near(img.getpixel((421, 588)), (206, 170, 136), tol=20)
    assert near(img.getpixel((1179, 595)), (156, 105, 71), tol=20)
    assert near(img.getpixel((1039, 600)), (18, 16, 20), tol=20)
    assert near(img.getpixel((1319, 600)), (18, 16, 20), tol=20)
    assert "int(head_r * 0.30)" in region
    # Crew collar line (You) on the shirt; no pocket diamond (Friend).
    assert near(img.getpixel((421, 662)), (10, 105, 98), tol=24)
    pocket_box = img.crop((1380, 650, 1470, 730))
    assert sum(1 for p in pocket_box.getdata() if p[0] > 200 and p[1] > 230) == 0
    xs_pocket_box = xs_img.crop((385, 175, 415, 205))
    assert sum(1 for p in xs_pocket_box.getdata() if p[0] > 180 and p[1] > 200) == 0
    # Round64: smiles unified — symmetric boxes around each face
    # (centres (421,403) and (1179,429), smile centre +36px) carry
    # equal thin-arc ink at std size and comparable ink at 448px.
    you_dark = dark_count(img, (361, 439, 481, 499))
    friend_dark = dark_count(img, (1119, 465, 1239, 525))
    assert you_dark > 100, you_dark
    assert abs(friend_dark - you_dark) <= you_dark * 0.1, (you_dark, friend_dark)
    xs_you = dark_count(xs_img, (103, 124, 133, 140))
    xs_friend = dark_count(xs_img, (315, 132, 345, 148))
    assert xs_you > 0 and xs_friend > 0, (xs_you, xs_friend)
    assert abs(xs_friend - xs_you) <= max(xs_you, xs_friend) * 0.35, (
        xs_you,
        xs_friend,
    )


def test_round50_copy_porla_cta_body_and_qblog_outcome(app):
    import app as app_module

    porla = app_module.PROJECT_DETAILS["porla"]
    qblog = app_module.PROJECT_DETAILS["qblog"]
    assert porla["cta_body"] == (
        "Built for teachers tired of chasing homework over email."
    )
    # Live qblog outcome already matches the target sentence exactly.
    assert qblog["outcome"] == (
        "From draft to published in one push, with nothing else to tend."
    )
    assert "fast" not in _norm(qblog["outcome"])
    assert "light" not in _norm(qblog["outcome"])

    def assert_disjoint(text, sources):
        body = _norm(text)
        for source in sources:
            assert body not in _norm(source), source
            assert _norm(source) not in body, source
            for sentence in re.split(r"(?<=[.!?])\s+", source):
                if sentence.strip():
                    assert _norm(sentence) not in body, sentence
                    assert body not in _norm(sentence), sentence

    # Round52: disjoint vs heading, why, outcome, process, highlights.
    assert_disjoint(
        porla["cta_body"],
        [porla["cta"], porla["why"], porla["outcome"], porla["process"]]
        + [h.get("text", h) if isinstance(h, dict) else h for h in porla["highlights"]],
    )
    porla_html, _ = _slug_focus_html(app, "porla", "porla")
    assert porla["cta_body"] in unescape(_cta_segment(porla_html))
    assert "I build bot-powered courses for teachers who live on Telegram." not in (
        porla_html
    )


def test_round50_cta_styles_map_exact_and_template_literals_gone(app):
    import app as app_module

    # Round58: plain (aimerge) is an outline button; bubble (porla)
    # keeps the filled pill the two styles shared before.
    plain_button = (
        "inline-flex items-center gap-2 mt-6 rounded-full "
        "border border-gray-300 dark:border-white/20 bg-transparent "
        "text-gray-900 dark:text-white px-5 py-2.5 text-sm font-medium "
        "transition-transform duration-200 min-h-11 hover:opacity-90 active:scale-95 "
        "focus-visible:outline-none focus-visible:ring-2 "
        "focus-visible:ring-gray-900 dark:focus-visible:ring-white "
        "focus-visible:ring-offset-2 focus-visible:ring-offset-white "
        "dark:focus-visible:ring-offset-black"
    )
    bubble_button = (
        "inline-flex items-center gap-2 mt-6 rounded-full bg-gray-900 text-white "
        "dark:bg-white dark:text-black px-5 py-2.5 text-sm font-medium "
        "transition-transform duration-200 min-h-11 hover:opacity-90 active:scale-95 "
        "focus-visible:outline-none focus-visible:ring-2 "
        "focus-visible:ring-gray-900 dark:focus-visible:ring-white "
        "focus-visible:ring-offset-2 focus-visible:ring-offset-white "
        "dark:focus-visible:ring-offset-black"
    )
    expected = {
        "plain": {
            "wrap": "",
            "heading": "font-serif text-2xl font-bold tracking-tight",
            "body": ("text-gray-600 dark:text-gray-400 mt-3 max-w-xl leading-relaxed"),
            "native_wrap": "",
            "native": "",
            "button": plain_button,
        },
        "terminal": {
            "wrap": "bg-neutral-900 dark:bg-neutral-900 rounded-2xl p-6 text-left",
            "heading": (
                "font-serif text-3xl md:text-4xl font-bold tracking-tight "
                "text-neutral-100"
            ),
            "body": "text-neutral-400 mt-3 max-w-xl leading-relaxed",
            "native_wrap": "font-mono text-sm text-emerald-400 mt-3",
            "native": "",
            "button": (
                "inline-flex items-center gap-2 mt-6 rounded-md font-mono bg-white "
                "text-neutral-900 hover:bg-neutral-200 focus-visible:ring-white "
                "focus-visible:ring-offset-neutral-900 px-5 py-2.5 text-sm "
                "font-medium transition-transform duration-200 min-h-11 active:scale-95 "
                "focus-visible:outline-none focus-visible:ring-2 "
                "focus-visible:ring-offset-2"
            ),
        },
        "quote": {
            "wrap": "text-center",
            "heading": "font-serif italic text-2xl font-bold tracking-tight",
            "body": (
                "text-gray-600 dark:text-gray-400 mt-3 max-w-md mx-auto leading-relaxed"
            ),
            "native_wrap": "mt-3",
            "native": "",
            "button": (
                "inline-flex items-center gap-2 mt-6 inline-flex items-center min-h-11 py-2 text-sm font-medium "
                "text-gray-900 dark:text-white underline underline-offset-4 "
                "hover:opacity-90 transition-opacity focus-visible:outline-none "
                "focus-visible:ring-2 focus-visible:ring-gray-900 "
                "dark:focus-visible:ring-white focus-visible:ring-offset-2 "
                "focus-visible:ring-offset-white "
                "dark:focus-visible:ring-offset-black rounded-sm"
            ),
        },
        "band": {
            "wrap": (
                "p-6 rounded-2xl flex flex-col sm:flex-row items-start "
                "sm:items-center gap-6"
            ),
            "heading": "font-serif text-2xl font-bold tracking-tight",
            "body": ("text-gray-600 dark:text-gray-400 mt-3 max-w-xl leading-relaxed"),
            "native_wrap": "mt-3",
            "native": (
                "inline-flex font-mono text-xs px-2 py-1 rounded-md "
                "border border-gray-300/60 dark:border-white/10 "
                "bg-white/60 dark:bg-white/10 text-gray-700 dark:text-gray-200"
            ),
            "button": (
                "inline-flex items-center gap-2 rounded-full bg-gray-900 "
                "text-white dark:bg-white dark:text-black px-5 py-2.5 text-sm "
                "font-medium transition-transform duration-200 min-h-11 hover:opacity-90 "
                "active:scale-95 focus-visible:outline-none "
                "focus-visible:ring-2 focus-visible:ring-gray-900 "
                "dark:focus-visible:ring-white "
                "focus-visible:ring-offset-2 "
                "focus-visible:ring-offset-white "
                "dark:focus-visible:ring-offset-black sm:ml-auto shrink-0"
            ),
        },
        "bubble": {
            "wrap": "",
            "heading": "font-serif text-2xl font-bold tracking-tight",
            "body": ("text-gray-600 dark:text-gray-400 mt-3 max-w-xl leading-relaxed"),
            "native_wrap": "mt-3",
            # Round61: porla native anchor gains a focus ring.
            "native": (
                "inline-flex items-center min-h-11 py-2 "
                "font-mono text-sm underline "
                "focus-visible:outline-none focus-visible:ring-2 "
                "focus-visible:ring-gray-900 "
                "dark:focus-visible:ring-white rounded-sm"
            ),
            "button": bubble_button,
        },
    }
    # Round57: original six keys keep their exact class strings; the
    # map additionally carries flex/order layout keys per style.
    for style, classes in app_module.CTA_STYLE_CLASSES.items():
        assert {k: classes[k] for k in expected[style]} == expected[style], style
    layout = {
        "plain": ("", "flex flex-col"),
        "terminal": ("", "flex flex-col"),
        "quote": ("items-center", "flex flex-col items-center"),
        "band": ("", "flex flex-col"),
        "bubble": (
            "",
            "bg-sky-100 dark:bg-sky-900/40 rounded-2xl p-6 max-w-[85%] "
            "mr-auto flex flex-col",
        ),
    }
    for style, (outer, text_wrap) in layout.items():
        classes = app_module.CTA_STYLE_CLASSES[style]
        assert classes["outer"] == outer, style
        assert classes["text_wrap"] == text_wrap, style
        for key in ("heading_order", "body_order", "native_order", "button_order"):
            assert key not in classes, (style, key)
    # Round61: placement joins the named keys (single axis with skin).
    expected_placements = {
        "plain": "stack",
        "terminal": "stack",
        "quote": "stack",
        "band": "band",
        "bubble": "bubble",
    }
    for style, classes in app_module.CTA_STYLE_CLASSES.items():
        assert classes["placement"] == expected_placements[style], style
        assert set(classes) == {
            "wrap",
            "heading",
            "body",
            "button",
            "native_wrap",
            "native",
            "outer",
            "text_wrap",
            "placement",
        }, style
    assert app_module.inject_globals()["cta_styles"] is app_module.CTA_STYLE_CLASSES

    source = _both_template_source(app)
    region = source.split("{% macro sec_cta", 1)[1].split("{% macro link_labels", 1)[0]
    literals = [
        "bg-neutral-900 dark:bg-neutral-900 rounded-2xl p-6 text-left",
        'class="text-center"',
        "bg-sky-100 dark:bg-sky-900/40 rounded-2xl p-6 max-w-[85%] mr-auto",
        "p-6 rounded-2xl flex flex-col sm:flex-row",
        "text-neutral-100",
        "text-neutral-400 mt-3",
        "max-w-md mx-auto",
        "bg-white text-neutral-900",
        "bg-gray-900 text-white dark:bg-white dark:text-black",
        "underline underline-offset-4",
        "sm:ml-auto shrink-0",
    ]
    for literal in literals:
        assert literal not in region, literal
    assert "_cta_classes.wrap" in region
    assert "_cta_classes.heading" in region
    assert "_cta_classes.body" in region
    # Round61: anchor markup lives once in cta_button_link (above
    # sec_cta); sec_cta places it via the token loop plus the band
    # sibling call (two calls, one anchor source).
    assert "_cta_classes.button" not in region
    assert region.count("cta_button_link(detail, _cta_classes, _cta_style)") == 2
    assert "for _token in _cta_order" in region
    button_macro = source.split("{% macro cta_button_link", 1)[1].split(
        "{% endmacro %}", 1
    )[0]
    assert "classes.button" in button_macro
    assert button_macro.count("<a") == 1
    assert "cta_styles.get(_cta_style, cta_styles.plain)" in region

    # Index (no focus detail) falls back to the plain map entry.
    index_html = render_projects(app, _five_real_projects(), essay_count=13)
    heading = re.search(r'<h2 class="([^"]*)">', _cta_segment(index_html))
    assert heading is not None
    assert heading.group(1) == expected["plain"]["heading"]


def test_round50_sec_real_display_width_from_filter(app):
    source = _both_template_source(app)
    macro = source.split("{% macro sec_real", 1)[1].split("{% endmacro %}", 1)[0]
    # Round52: display width and figure variant come straight from
    # the filter dict (display_width = detail real_width single
    # source; figure_variant already enum-validated by the filter),
    # never recomputed or defaulted in the template. The filter
    # "width" key stays native px for the img attributes. Remaining
    # 'breakout'/'framed' checks are presentation branches only.
    assert "_display_w" not in macro
    assert "_figure_variant" not in macro
    assert "else 'standard'" not in macro
    assert "sizes.split" not in source
    assert 'sizes="{{ real.sizes }}"' in macro
    assert macro.count("{{ real.display_width }}px") == 2
    assert macro.count("real.figure_variant ==") == 3

    with app.test_request_context("/projects"):
        real = app.jinja_env.filters["real_image"]("porla")
        assert real["width"] == 672
        assert real["display_width"] == 448
        assert real["sizes"] == "(max-width: 767px) 100vw, 448px"
    _, section = _slug_focus_html(app, "porla", "porla")
    assert 'style="max-width:448px"' in section


def test_round50_lightbox_gating_and_js_copy(app):
    source = _both_template_source(app)
    assert (
        "{% set _has_real = (_focus_slug | real_image) if _focus_slug else {} %}"
        in source
    )
    # Script block gated on _has_real, not merely on a focus project.
    gate = source.index("var dialog = document.getElementById('real-lightbox');")
    assert (
        "{% if _has_real %}" in source[source.rindex("<script>", 0, gate) - 40 : gate]
    )

    xhtml, xsection = _slug_focus_html(app, "xCall", "xcall")
    assert "real-lightbox" not in xhtml
    assert "real-lightbox" not in xsection

    porla_html, _ = _slug_focus_html(app, "porla", "porla")
    assert "lightboxImage.srcset = figureImage.srcset || '';" in porla_html
    assert "lightboxImage.sizes = figureImage.sizes || '';" in porla_html
    assert "lightboxImage.width = figureImage.width;" in porla_html
    assert "lightboxImage.height = figureImage.height;" in porla_html
    assert "lightboxImage.alt = imgAlt;" in porla_html
    assert "dialog.setAttribute('aria-label'" not in porla_html
    # Static per-slug dialog label stands.
    dialog = re.search(r'<dialog id="real-lightbox"[^>]*>', porla_html, re.S)
    assert dialog is not None
    assert 'aria-label="porla screenshot"' in dialog.group(0)
    assert 'aria-describedby="real-lightbox-caption"' in dialog.group(0)


def test_round50_transcripts_per_slug(app):
    import app as app_module

    details = app_module.PROJECT_DETAILS
    qblog_transcript = [
        "01  aicom (i hate writing commit messages, so i automated them) — Oct 24, 2025 · 2 min read",
        "02  Payment Systems: the simple map and the messy details (so you don't learn them the hard way) — Sep 24, 2025 · 4 min read",
    ]
    aicom_transcript = [
        "$ git add greet.py",
        "$ aicom",
        "feat(greet): add greet function",
        "[main (root-commit) 6a32d46] feat(greet): add greet function",
        "1 file changed, 2 insertions(+)",
        "create mode 100644 greet.py",
    ]
    assert details["qblog"]["transcript"] == qblog_transcript
    assert details["aicom"]["transcript"] == aicom_transcript
    assert "transcript" not in details["porla"]
    assert "transcript" not in details["xcall"]
    for slug in ("aicom", "qblog", "xcall", "aimerge"):
        assert "transcript_en" not in details[slug], slug

    _, qsection = _slug_focus_html(app, "qblog", "qblog")
    assert (
        '<summary class="cursor-pointer text-sm font-medium">Read transcript</summary>'
        in qsection
    )
    for line in qblog_transcript:
        assert line in unescape(qsection), line
    assert "English translation" not in qsection

    _, asection = _slug_focus_html(app, "aicom", "aicom")
    assert (
        '<summary class="cursor-pointer text-sm font-medium">Read transcript</summary>'
        in asection
    )
    for line in aicom_transcript:
        assert line in unescape(asection), line

    _, psection = _slug_focus_html(app, "porla", "porla")
    assert "English translation" in psection
    assert "Read transcript" not in psection

    _, xsection = _slug_focus_html(app, "xCall", "xcall")
    assert "Read transcript" not in xsection
    assert "English translation" not in xsection


def test_round51_qblog_outcome_rendered_at_source(app):
    import app as app_module

    new_outcome = "From draft to published in one push, with nothing else to tend."
    old_outcome = "Essays open quietly, one column, nothing competing for attention."
    qblog = app_module.PROJECT_DETAILS["qblog"]
    assert qblog["outcome"] == new_outcome
    assert qblog["cta_body"] == (
        "Your words, your domain, published straight from git."
    )
    combined = " ".join(
        [
            qblog["outcome"],
            qblog["constraints"],
            qblog["next"],
            qblog["learnings"],
            qblog["cta"],
            qblog["cta_body"],
        ]
    )
    assert combined.lower().count("fast") == 0
    # Render source is the dict outcome via _focus_outcome_text (no template
    # override): the rendered slug carries the new string, not the old one.
    source = _both_template_source(app)
    assert (
        "{% set _focus_outcome_text = (_focus_detail.outcome if _focus_detail else '') %}"
        in source
    )
    assert old_outcome not in (Path(app.root_path) / "app.py").read_text()
    html, section = _slug_focus_html(app, "qblog", "qblog")
    assert new_outcome in html
    assert new_outcome in section
    assert old_outcome not in html
    assert qblog["cta_body"] in _cta_segment(html)


def test_round51_aimerge_cta_body_disjoint(app):
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert aimerge["cta_body"] == (
        "MIT-licensed and open source — read every line before you trust it."
    )
    assert aimerge["cta_prompt"] == "$ ship branches without fighting markers"
    body = norm(aimerge["cta_body"])
    for source in (aimerge["cta_prompt"], aimerge["outcome"], aimerge["process"]):
        assert body not in norm(source), source
        assert norm(source) not in body, source
    html, _ = _slug_focus_html(app, "aimerge", "aimerge")
    assert aimerge["cta_body"] in _cta_segment(html)
    assert aimerge["cta_prompt"] in html
    assert "Ship branches without stopping to fight markers." not in html


def test_round51_aicom_rows_highlights_no_diff(app):
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    aicom = app_module.PROJECT_DETAILS["aicom"]
    assert "diff_lines" not in aicom
    assert aicom["highlights_style"] == "terminal"
    assert aicom["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    sources = [aicom["process"], aicom["outcome"], aicom["why"], aicom["constraints"]]
    for row in aicom["highlights"]:
        for source in sources:
            assert norm(row) not in norm(source), (row, source)
            assert norm(source) not in norm(row), (row, source)
    _, section = _slug_focus_html(app, "aicom", "aicom")
    for row in aicom["highlights"]:
        assert row in section, row
    # Round60: terminal markers replace the row numbers.
    assert (
        section.count('<span aria-hidden="true" class="text-emerald-400">▸</span>') == 3
    )
    for number in (">01</span>", ">02</span>", ">03</span>"):
        assert number not in section, number
    assert "- wip: stuff" not in section
    assert "wip" not in section
    assert "+ chore(deps): bump pytest to 8.4" not in section
    assert "diff-line" not in section


def test_round51_real_image_figure_variant_validation(app, monkeypatch):
    import app as app_module

    with app.test_request_context("/projects"):
        real_image = app.jinja_env.filters["real_image"]
        base = dict(app_module.PROJECT_DETAILS["aicom"])
        for variant, expected in (
            ("breakout", "breakout"),
            ("framed", "framed"),
            ("standard", "standard"),
            ("weird", "standard"),
            (None, "standard"),
            ("", "standard"),
        ):
            detail = dict(base)
            detail["figure_variant"] = variant
            monkeypatch.setitem(app_module.PROJECT_DETAILS, "aicom", detail)
            assert real_image("aicom")["figure_variant"] == expected, variant
        detail = dict(base)
        del detail["figure_variant"]
        monkeypatch.setitem(app_module.PROJECT_DETAILS, "aicom", detail)
        assert real_image("aicom")["figure_variant"] == "standard"


def test_round51_sec_cta_single_wrapper_no_slug_literals(app):
    import app as app_module

    source = _macros_source(app)
    cta_region = source.split("{% macro sec_cta", 1)[1].split("{% endmacro %}", 1)[0]
    outcome_region = source.split("{% macro sec_outcome", 1)[1].split(
        "{% endmacro %}", 1
    )[0]
    for slug in ("aicom", "qblog", "xcall", "porla", "aimerge"):
        assert slug not in cta_region, slug
        assert slug not in outcome_region, slug
    # ONE unconditional wrapper div: class/style built conditionally, but
    # no wrapper open/close split across style branches. Round57: the
    # wrapper is the flex flex-col sec_cta wrapper carrying the style's
    # wrap classes from the map.
    # Round65: wrapper class computed into _cta_outer_class (line wrap).
    assert cta_region.count('<div class="{{ _cta_outer_class }}"') == 1
    assert "_cta_classes.wrap" in cta_region
    assert "if _cta_classes.wrap" not in cta_region
    assert "['terminal', 'quote', 'band']" not in cta_region
    wrapper_line = next(
        line
        for line in cta_region.splitlines()
        if '<div class="{{ _cta_outer_class }}"' in line
    )
    assert wrapper_line.strip().startswith("<div class=")
    assert "\t\t\t\t</div>" in cta_region
    # Every slug keeps its style's wrap class, heading/body/button order,
    # and balanced divs in the rendered CTA segment.
    for title, slug in KNOWN_SLUGS:
        detail = app_module.PROJECT_DETAILS[slug]
        html, _ = _slug_focus_html(app, title, slug)
        cta = _cta_segment(html)
        wrap = app_module.CTA_STYLE_CLASSES[detail["cta_style"]]["wrap"]
        if wrap:
            assert wrap in cta, slug
        cta = unescape(cta)
        # Round61: heading < body < button on every slug (aicom's
        # native line sits between heading and body in DOM order).
        assert (
            cta.index(detail["cta"])
            < cta.index(detail["cta_body"])
            < cta.index(detail["cta_button"]["label"])
        ), slug
        assert cta.count("<div") == cta.count("</div>"), slug
    # Band keeps its accent inline style on the single wrapper.
    xhtml, _ = _slug_focus_html(app, "xCall", "xcall")
    assert "border-top: 3px solid #2dd4bf" in _cta_segment(xhtml)


def test_round52_xcall_neck_junction_v4_pixels(app):
    from PIL import Image

    source = (
        Path(app.root_path) / "scripts" / "generate_project_covers.py"
    ).read_text()
    region = source.split("def cover_xcall", 1)[1].split("def cover_porla", 1)[0]
    # Round52 V4 draw order: Friend hair silhouette first, then the
    # tapered neck (0.22 top half-width), then the shirt overlapping
    # the neck base, then the chin shadow, then faces. No slabs.
    assert "neck_top_w = int(head_r * 0.30)" in region
    assert "groove_frac" in region and "groove_fill" in region
    assert region.index("int(head_r * 1.35)") < region.index("neck_top_w =")
    assert region.index("neck_top_w =") < region.index("fill=shirts[i]")
    assert region.index("fill=shirts[i]") < region.index("int(c * 0.85)")
    # cap, hair silhouette, shirt, chin shadow, ear, face, eyes.
    assert region.count("td.ellipse(") == 7

    def near(pixel, expected, tol=24):
        return all(abs(g - e) <= tol for g, e in zip(pixel, expected, strict=True))

    root = Path(app.root_path) / "static" / "projects"
    img = Image.open(root / "xcall.webp").convert("RGB")
    xs_img = Image.open(root / "xcall-xs.webp").convert("RGB")
    # Chin shadows (skin x0.85) over the slim necks below both chins,
    # at std size and in the 448px rendition.
    assert near(img.getpixel((421, 588)), (206, 170, 136), tol=20)
    assert near(img.getpixel((1179, 595)), (156, 105, 71), tol=20)
    assert near(xs_img.getpixel((118, 165)), (206, 170, 136), tol=28)
    assert near(xs_img.getpixel((330, 167)), (156, 105, 71), tol=28)


def test_round53_xcall_hair_grooves_neck_collar_v5(app):
    from PIL import Image

    source = (
        Path(app.root_path) / "scripts" / "generate_project_covers.py"
    ).read_text()
    region = source.split("def cover_xcall", 1)[1].split("def cover_porla", 1)[0]
    # Round53 V5 / Round54 V6 / Round55: Friend hair stays one
    # silhouette ellipse (1.35), three lighter strand groove strokes per side
    # are drawn over the hair sides before neck/shirt/face trim
    # them, both necks widen to 0.30 top half-width, and both
    # shirts get a collar arc over the neck base.
    assert "for groove_frac in (1.06, 1.18, 1.30):" in region
    assert "groove_fill = tuple(min(255, int(c * 4.5)) for c in hairs[i])" in region
    assert "gd.line(" in region
    assert "neck_top_w = int(head_r * 0.30)" in region
    assert region.count("collar_r_x = int(head_r * 0.55)") == 2
    assert region.index("int(head_r * 1.35)") < region.index("(1.06, 1.18, 1.30)")
    assert region.index("(1.06, 1.18, 1.30)") < region.index("neck_top_w =")
    assert region.count("td.ellipse(") == 7

    def near(pixel, expected, tol=24):
        return all(abs(g - e) <= tol for g, e in zip(pixel, expected, strict=True))

    root = Path(app.root_path) / "static" / "projects"
    img = Image.open(root / "xcall.webp").convert("RGB")
    # Groove centers at std y=500 (Friend center x=1179, groove
    # offsets 176/196/216px = 1.06/1.18/1.30r; y=500 is where all
    # three strokes still run) read lighter than hair: grooves near
    # (81,72,90) (x4.5, round58), pure hair near (18,16,20).
    for gx in (1002, 982, 962, 1354, 1374, 1394):
        px = img.getpixel((gx, 500))
        assert near(px, (81, 72, 90), tol=12), (gx, px)
    for hx in (1023, 1335):
        px = img.getpixel((hx, 500))
        assert near(px, (18, 16, 20), tol=10), (hx, px)
        assert max(px) <= 24, (hx, px)
    # Single hair mass still frames both cheeks (no slabs/blob).
    assert near(img.getpixel((1039, 600)), (18, 16, 20), tol=20)
    assert near(img.getpixel((1319, 600)), (18, 16, 20), tol=20)
    # Collar arcs over both neck bases: Friend navy, You teal.
    assert near(img.getpixel((1179, 685)), (22, 44, 104), tol=16)
    assert near(img.getpixel((421, 662)), (10, 105, 98), tol=24)
    # Xs rendition: groove columns read lighter than pure hair
    # (column 281 mean above hair column 278) at 448px.
    xs_img = Image.open(root / "xcall-xs.webp").convert("RGB")

    def col_mean(x):
        vals = [max(xs_img.getpixel((x, y))) for y in range(140, 161)]
        return sum(vals) / len(vals)

    assert col_mean(281) > 30
    assert col_mean(281) > col_mean(278)


def test_round53_aimerge_extended_crop_and_copy(app):
    from collections import Counter

    from PIL import Image

    import app as app_module

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert aimerge["real_caption"] == (
        "Example terminal transcript: conflict proposed and resolved (path shortened)"
    )
    assert aimerge["real_alt"] == (
        "Example terminal transcript showing a merge conflict, AI proposal "
        "applied, and processing completed; local path shortened"
    )
    # Display slot stays 640px; sizes logic is width-based, the
    # taller extended crop only changes the native height.
    assert aimerge["real_width"] == 640
    with app.test_request_context("/projects"):
        image_dims = app.jinja_env.filters["image_dims"]
        assert image_dims("/static/projects/aimerge-real.webp") == (1200, 856)
        assert image_dims("/static/projects/aimerge-real-sm.webp") == (672, 479)
        assert image_dims("/static/projects/aimerge-real-md.webp") == (928, 662)
        assert image_dims("/static/projects/aimerge-real-xs.webp") == (360, 257)
        real = app.jinja_env.filters["real_image"]("aimerge")
        assert (real["width"], real["height"]) == (1200, 856)
        assert real["sizes"] == "(max-width: 767px) 100vw, 640px"

    # Measured ink bands in the extended crop (Processing through
    # completed): 17 bands, first top 15, last bottom height-17,
    # ERROR is band 12, pads hold no ink (no bleed, no clipping).
    img = Image.open(
        Path(app.root_path) / "static" / "projects" / "aimerge-real.webp"
    ).convert("L")
    assert img.size == (1200, 856)
    w, h = img.size
    data = img.tobytes()
    bg = Counter(data).most_common(1)[0][0]
    ink = [any(abs(b - bg) > 30 for b in data[y * w : (y + 1) * w]) for y in range(h)]
    bands = []
    start = None
    for y, v in enumerate(ink):
        if v and start is None:
            start = y
        if not v and start is not None:
            bands.append((start, y - 1))
            start = None
    if start is not None:
        bands.append((start, h - 1))
    merged = []
    for a, b in bands:
        if merged and a - merged[-1][1] <= 8:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    assert len(merged) == 17, merged
    assert merged[0][0] == 15
    assert merged[-1][1] == h - 17
    assert max(data[: 15 * w]) <= 80
    assert max(data[(h - 16) * w :]) <= 80
    err_top, err_bot = merged[12]
    err_band = img.crop((48, err_top, 800, err_bot + 1))
    assert sum(1 for value in err_band.getdata() if value > 150) > 50


def test_round53_copy_exact_and_disjoint(app):
    import app as app_module

    def norm(text):
        return " ".join(str(text).lower().strip().split())

    def assert_disjoint(text, sources):
        body = norm(text)
        for source in sources:
            assert body not in norm(source), source
            assert norm(source) not in body, source
            for sentence in re.split(r"(?<=[.!?])\s+", source):
                if sentence.strip():
                    assert norm(sentence) not in body, sentence
                    assert body not in norm(sentence), sentence

    details = app_module.PROJECT_DETAILS
    qblog = details["qblog"]
    assert qblog["cta_body"] == (
        "Your words, your domain, published straight from git."
    )
    assert "fast" not in norm(qblog["cta_body"])
    assert "cms" not in norm(qblog["cta_body"])
    assert_disjoint(
        qblog["cta_body"],
        [
            qblog["cta"],
            qblog["why"],
            qblog["outcome"],
            qblog["problem"],
            qblog["process"],
        ]
        + list(qblog["highlights"]),
    )
    qhtml, _ = _slug_focus_html(app, "qblog", "qblog")
    assert qblog["cta_body"] in _cta_segment(qhtml)

    aimerge = details["aimerge"]
    assert aimerge["highlights"][0]["text"] == (
        "Your working tree stays exactly as git left it until you decide"
    )
    assert_disjoint(
        aimerge["highlights"][0]["text"],
        [aimerge["process"], aimerge["outcome"]],
    )

    aicom = details["aicom"]
    assert aicom["highlights"][0] == "The subject line writes itself while you code"
    assert_disjoint(
        aicom["highlights"][0],
        [aicom["process"], aicom["outcome"], aicom["why"], aicom["constraints"]],
    )
    # Round55: aicom cta_native restored inside the terminal CTA.
    assert aicom["cta_native"] == {"text": "$ npm install -g aicom", "href": None}
    ahtml, _ = _slug_focus_html(app, "aicom", "aicom")
    cta = _cta_segment(ahtml)
    assert "Discuss a tool build" in cta
    assert "npm install -g aicom" in cta


def test_round53_constraints_learnings_standalone_everywhere(app):
    import app as app_module

    details = app_module.PROJECT_DETAILS
    h2_constraints = '<h2 class="font-serif text-xl font-bold mb-3">Constraints</h2>'
    h2_learnings = '<h2 class="font-serif text-2xl font-bold mb-3">Learnings</h2>'
    sections = {}
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        sections[slug] = section
        d = details[slug]
        assert h2_constraints in section, slug
        assert (
            re.search(r'<div class="mt-10">\s*<h2[^>]*>Constraints</h2>', section)
            is not None
        ), slug
        merged_c = (
            '<p class="mt-3 text-sm text-gray-600 dark:text-gray-400">'
            + d["constraints"]
            + "</p>"
        )
        assert merged_c not in section, slug
        merged_l = (
            '<p class="text-gray-600 dark:text-gray-400 leading-relaxed '
            'max-w-2xl mt-3">' + d["learnings"] + "</p>"
        )
        assert merged_l not in section, slug
    assert h2_learnings in sections["xcall"]
    # Tokens: constraints right after stack on aicom/porla/xcall.
    for slug in ("aicom", "porla", "xcall"):
        order = details[slug]["order"]
        assert order.index("constraints") == order.index("stack") + 1, slug
    assert details["xcall"]["order"][-1] == "learnings"
    # Template merge fallbacks removed from sec_stack/sec_next.
    source = _both_template_source(app)
    assert "_stack_order" not in source
    assert "_next_order" not in source
    assert "merge_constraints" not in source
    assert "merge_learnings" not in source


def test_round54_xcall_cover_v6_symmetric_grooves_no_pocket(app):
    from PIL import Image

    source = (
        Path(app.root_path) / "scripts" / "generate_project_covers.py"
    ).read_text()
    region = source.split("def cover_xcall", 1)[1].split("def cover_porla", 1)[0]
    # Equal head sizes, one symmetric torso width, lighter grooves.
    assert "head_d = int(th * 0.52)" in region
    assert "torso_w = int(tw * 0.43)" in region
    assert region.count("torso_w") >= 3
    assert "int(tw * 0.43)" not in region.replace("torso_w = int(tw * 0.43)", "")
    assert "groove_fill = tuple(min(255, int(c * 4.5)) for c in hairs[i])" in region
    assert "pocket_cx" not in region and "pocket_cy" not in region

    root = Path(app.root_path) / "static" / "projects"
    img = Image.open(root / "xcall.webp").convert("RGB")

    def span(y, x0, x1, col, tol=24):
        hits = [
            x
            for x in range(x0, x1)
            if all(
                abs(g - e) <= tol
                for g, e in zip(img.getpixel((x, y)), col, strict=True)
            )
        ]
        # Longest contiguous run: ignores isolated compression pixels
        # near the ear edge outside the head run.
        best = run = 0
        prev = None
        for x in hits:
            run = run + 1 if prev is not None and x == prev + 1 else 1
            best = max(best, run)
            prev = x
        return best - 1

    # Symmetric busts: equal head widths and equal torso widths.
    # Head width is the skin bbox width: single-row probes are brittle
    # (eye/mouth strokes break rows; compression outliers extend one
    # row's span). Bbox num: std skin scan, step 2.
    def head_bbox_width(x0, x1, col):
        xs_seen = []
        for y in range(160, 880, 2):
            for x in range(x0, x1, 2):
                if all(
                    abs(g - e) <= 24
                    for g, e in zip(img.getpixel((x, y)), col, strict=True)
                ):
                    xs_seen.append(x)
        return max(xs_seen) - min(xs_seen)

    you_head = head_bbox_width(56, 786, (242, 200, 160))
    friend_head = head_bbox_width(814, 1544, (184, 124, 84))
    assert abs(you_head - friend_head) <= 4, (you_head, friend_head)
    you_torso = span(700, 0, 800, (20, 148, 136), tol=20)
    friend_torso = span(700, 800, 1600, (30, 58, 138), tol=20)
    assert abs(you_torso - friend_torso) <= 4, (you_torso, friend_torso)
    # No pocket diamond: old pocket locality carries no near-white ink.
    pocket_box = img.crop((1380, 650, 1470, 730))
    assert sum(1 for p in pocket_box.getdata() if p[0] > 200 and p[1] > 230) == 0
    # Grooves visible at 448px: lighter than the pure hair columns.
    xs_img = Image.open(root / "xcall-xs.webp").convert("RGB")

    def col_mean(x):
        vals = [max(xs_img.getpixel((x, y))) for y in range(140, 161)]
        return sum(vals) / len(vals)

    assert col_mean(281) > 30
    assert col_mean(281) > col_mean(278)


def test_round54_qblog_cover_date_and_real_crop_variants(app):
    from PIL import Image

    source = (
        Path(app.root_path) / "scripts" / "generate_project_covers.py"
    ).read_text()
    region = source.split("def cover_qblog", 1)[1].split("def cover_xcall", 1)[0]
    assert (
        '("Payment Systems: the simple map, the messy details", "Sep 2025")' in region
    )
    assert "Sep 2024" not in region

    root = Path(app.root_path) / "static" / "projects"
    with app.test_request_context("/projects"):
        dims = app.jinja_env.filters["image_dims"]
        # Last substantive ink row 391 + 24px pad -> height 416.
        assert dims("/static/projects/qblog-real.webp") == (1200, 416)
        assert dims("/static/projects/qblog-real-md.webp") == (896, 311)
        assert dims("/static/projects/qblog-real-sm.webp") == (672, 233)
        assert dims("/static/projects/qblog-real-xs.webp") == (360, 125)
        real = app.jinja_env.filters["real_image"]("qblog")
        assert (real["width"], real["height"]) == (1200, 416)
        for cand in (" 360w", " 672w", " 896w"):
            assert cand in real["srcset"], real["srcset"]
        assert real["srcset"].endswith(" 1200w")

    img = Image.open(root / "qblog-real.webp").convert("L")

    def bright_in(y0, y1):
        band = img.crop((0, y0, img.width, y1))
        return sum(1 for value in band.getdata() if value > 140)

    # Both rows complete (title+excerpt+date), nothing truncated.
    assert bright_in(37, 169) > 3000
    assert bright_in(238, 290) > 2000
    assert bright_in(310, 393) > 2000
    assert bright_in(img.height - 23, img.height) == 0


def test_round54_copy_porla_aimerge_aicom_exact_and_disjoint():
    import app as app_module

    def assert_disjoint(text, sources):
        body = _norm(text)
        for source in sources:
            assert body not in _norm(source), source
            assert _norm(source) not in body, source
            for sentence in re.split(r"(?<=[.!?])\s+", source):
                if sentence.strip():
                    assert _norm(sentence) not in body, sentence
                    assert body not in _norm(sentence), sentence

    porla = app_module.PROJECT_DETAILS["porla"]
    assert porla["cta_body"] == (
        "Built for teachers tired of chasing homework over email."
    )
    assert_disjoint(
        porla["cta_body"],
        [porla["cta"], porla["why"], porla["outcome"], porla["problem"]],
    )

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert aimerge["cta_body"] == (
        "MIT-licensed and open source — read every line before you trust it."
    )
    assert_disjoint(
        aimerge["cta_body"],
        [
            aimerge["problem"],
            aimerge["process"],
            aimerge["outcome"],
            aimerge["cta_prompt"],
        ],
    )

    aicom = app_module.PROJECT_DETAILS["aicom"]
    # README (olllayor/aicom master): `npm install -g aicom`.
    assert aicom["highlights"][1] == "Drafts arrive formatted for `git commit -m`"
    assert_disjoint(
        aicom["highlights"][1],
        [aicom["process"], aicom["outcome"], aicom["why"], aicom["constraints"]],
    )


def test_round54_spacing_by_tier_on_qblog(app):
    _, section = _slug_focus_html(app, "qblog", "qblog")
    expected = {
        "The problem": "mt-10",
        "How it works": "mt-10",
        "Highlights": "mt-8",
        "Outcome": "mt-12",
        "Stack": "mt-8",
        "Constraints": "mt-10",
        "Learnings": "mt-8",
    }
    for heading, wrapper in expected.items():
        match = re.search(
            rf'<div class="([^"]*)"[^>]*>\s*<h2[^>]*>{re.escape(heading)}</h2>',
            section,
        )
        assert match is not None, heading
        assert match.group(1).startswith(wrapper), (heading, match.group(1))
    # Run it stays primary (mt-10) and What's next secondary (mt-8)
    # at the macro level; qblog renders neither as its own section.
    source = _both_template_source(app)
    for macro, wrapper in (("sec_run", "mt-10"), ("sec_next", "mt-8")):
        body = source.split(f"{{% macro {macro}", 1)[1].split("{% endmacro %}", 1)[0]
        assert f'class="{wrapper}' in body, macro


def test_round54_motion_finite_pulse_and_native_single_block(app):
    html = render_projects(app, [make_project(title="MotionProj")])
    assert ".step-pulse { animation: pu-pulse 2.2s ease-in-out 2; }" in html
    assert "pu-pulse 2.2s ease-in-out infinite" not in html

    source = _both_template_source(app)
    cta_region = source.split("{% macro sec_cta", 1)[1].split("{% endmacro %}", 1)[0]
    # Round65: substituted native passed as a namespace.
    assert cta_region.count("cta_native_line(namespace(text=_native_text") == 1
    assert "_cta_style in ['terminal', 'band', 'bubble']" not in cta_region
    assert "detail.cta_native and _cta_classes.native_wrap" in cta_region
    native_macro = source.split("{% macro cta_native_line", 1)[1].split(
        "{% endmacro %}", 1
    )[0]
    assert native_macro.count("<a href=") == 1
    assert native_macro.count("<span") == 1
    assert source.count("$ npm install -g aicom") == 0


def test_round55_xcall_hair_v6_groove_contrast_at_xs(app):
    import statistics

    from PIL import Image

    root = Path(app.root_path)
    gen = (root / "scripts" / "generate_project_covers.py").read_text()
    assert "hair_rx = int(head_r * 1.35)" in gen
    assert "tuple(min(255, int(c * 4.5)) for c in hairs[i])" in gen
    assert "max(8, int(head_r * 0.07))" in gen
    assert "max(12, int(head_r * 0.09))" in gen

    img = Image.open(root / "static" / "projects" / "xcall-xs.webp").convert("RGB")
    assert img.size == (448, 280)

    def lum(px):
        return 0.299 * px[0] + 0.587 * px[1] + 0.114 * px[2]

    # Friend tile centre x=330 in the xs rendition; rows 135-165 cross
    # the hair sides beside the face (pure hair between grooves at
    # offsets 52/57, groove centers at offsets 49/55/60, both sides).
    hair = []
    groove = []
    for y in range(135, 166):
        for dx in (-57, -52, 52, 57):
            hair.append(lum(img.getpixel((330 + dx, y))))
        for dx in (-60, -55, -49, 49, 55, 60):
            groove.append(lum(img.getpixel((330 + dx, y))))
    hair_med = statistics.median(hair)
    groove_med = statistics.median(groove)
    assert hair_med < 30
    assert groove_med - hair_med >= 8


def test_round55_aimerge_transcript_trimmed_to_crop(app):
    import app as app_module

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    expected = [
        ">>> Processing example.txt",
        "",
        "--- Conflict #1 in example.txt ---",
        "OURS (HEAD):",
        "This is the first line modified by main.",
        "--------------------",
        "THEIRS:",
        "This is the first line modified by feature-a.",
        "--------------------",
        "AI PROPOSAL:",
        "This is the first line modified by main and feature-a.",
        "--------------------",
        "",
        "Apply AI suggestion? (y)es / (n)o:",
        "ERROR: Please enter 'y' or 'n'.",
        "Apply AI suggestion? (y)es / (n)o: y",
        "INFO: AI suggestion applied.",
        "INFO: Updated example.txt with AI resolutions.",
        "",
        "INFO: Conflict processing completed.",
    ]
    assert aimerge["transcript"] == expected
    assert aimerge["transcript"][0].startswith(">>> Processing")
    assert aimerge["transcript"][-1] == "INFO: Conflict processing completed."
    joined = "\n".join(aimerge["transcript"])
    assert "GEMINI_API_KEY" not in joined
    assert "Review changes" not in joined

    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    pre = re.search(r"<details[^>]*>.*?<pre[^>]*>(.*?)</pre>", section, re.S)
    assert pre is not None
    assert unescape(pre.group(1)) == joined


def test_round55_copy_bodies_highlights_aicom_native(app):
    import app as app_module

    def assert_disjoint_both_ways(text, sources):
        body = _norm(text)
        for source in sources:
            assert body not in _norm(source), source
            assert _norm(source) not in body, source

    porla = app_module.PROJECT_DETAILS["porla"]
    assert porla["cta_body"] == (
        "Built for teachers tired of chasing homework over email."
    )
    assert_disjoint_both_ways(
        porla["cta_body"], [porla["cta"], porla["outcome"], porla["process"]]
    )

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert aimerge["cta_body"] == (
        "MIT-licensed and open source — read every line before you trust it."
    )
    assert_disjoint_both_ways(
        aimerge["cta_body"],
        [aimerge["cta"], aimerge["cta_prompt"], aimerge["outcome"], aimerge["process"]],
    )
    assert aimerge["highlights"][1] == {
        "label": "@@ proposal 2/3 @@",
        "text": "A repo-wide queue of conflicts clears in one batch pass",
    }

    aicom = app_module.PROJECT_DETAILS["aicom"]
    assert aicom["cta_native"] == {"text": "$ npm install -g aicom", "href": None}
    aicom_html, _ = _slug_focus_html(app, "aicom", "aicom")
    cta = _cta_segment(aicom_html)
    assert "$ npm install -g aicom" in cta
    # Round61 DOM order: heading < native < body < button.
    assert (
        cta.index("Ship your next commit without the stall.")
        < cta.index("$ npm install -g aicom")
        < cta.index("Single-purpose CLIs for the work you repeat every day.")
        < cta.index("Discuss a tool build")
    )


def test_round55_index_cta_fallback_degeneric(app):
    import app as app_module

    source = _both_template_source(app)
    assert "Want the same for your product?" not in source
    assert "Let's talk" not in source
    assert "Have an idea that needs building?" in source
    assert "Start a project" in source

    html = render_projects(app, [make_project(title="Alpha Project")])
    assert "Have an idea that needs building?" in html
    assert "Start a project" in html
    assert "I take on freelance builds — web apps, bots, and developer tools." in html
    assert 'href="mailto:contact@ollayor.uz"' in html
    assert "Want the same for your product?" not in html
    assert "Let's talk" not in html

    # Slug CTAs unchanged: each known detail keeps its heading/body/button.
    for title, slug in KNOWN_SLUGS:
        detail = app_module.PROJECT_DETAILS[slug]
        slug_html, _ = _slug_focus_html(app, title, slug)
        cta = _cta_segment(slug_html)
        assert detail["cta"] in cta, slug
        assert detail["cta_body"] in unescape(cta), slug
        assert detail["cta_button"]["label"] in cta, slug
        assert "Have an idea that needs building?" not in cta, slug


def test_round55_contrast_no_bare_text_gray_400(app):
    source = _both_template_source(app)
    # No bare light-mode text-gray-400 token (dark:/dark:before: pairs only).
    assert re.findall(r"(?<![\w:-])text-gray-400", source) == []
    assert source.count("before:text-gray-400") == source.count(
        "dark:before:text-gray-400"
    )
    assert "before:text-gray-500 dark:before:text-gray-400" in source
    assert "text-gray-500 dark:text-gray-400" in source
    # Every dark:text-gray-400 class pairs with a gray-500/600 light token
    # in the same class attribute (existing gray-600 pairs preserved).
    for cls in re.findall(r'class="([^"]*)"', source):
        if "dark:text-gray-400" in cls:
            assert "text-gray-500" in cls or "text-gray-600" in cls, cls


def test_round55_no_dead_diff_branch_aicom_rows(app):
    source = _both_template_source(app)
    assert "diff_lines" not in source
    assert "diff-line" not in source
    assert "highlights_style == 'diff'" not in source
    assert "diff" not in source

    _, section = _slug_focus_html(app, "aicom", "aicom")
    # Round60: terminal markers replace the row numbers on aicom.
    numbers = re.findall(
        r'<span class="font-mono text-sm text-gray-500 dark:text-gray-400" '
        r'aria-hidden="true">(\d\d)</span>',
        section,
    )
    assert numbers == []
    assert (
        section.count('<span aria-hidden="true" class="text-emerald-400">▸</span>') == 3
    )


def test_round55_qblog_cover_third_row(app):
    from PIL import Image

    root = Path(app.root_path)
    gen = (root / "scripts" / "generate_project_covers.py").read_text()
    # Exact live title (ollayor.uz/blog, 3rd essay) kept in source comment;
    # emoji dropped in pixels (DejaVu lacks U+1F300).
    assert "🌀 Node.js Event Loop:" in gen
    assert "Node.js Event Loop: Microtasks vs Macrotasks (Explained with Fun!)" in gen
    assert '"Aug 2025"' in gen

    accent = (245, 158, 11)

    def accent_runs(path, y_min):
        img = Image.open(root / "static" / "projects" / path).convert("RGB")
        runs = []
        start = None
        for y in range(img.height):
            count = sum(
                1
                for x in range(125, 150)
                if all(abs(img.getpixel((x, y))[i] - accent[i]) <= 12 for i in range(3))
            )
            if count >= 10 and start is None:
                start = y
            elif count < 10 and start is not None:
                runs.append((start, y - 1))
                start = None
        if start is not None:
            runs.append((start, img.height - 1))
        return [r for r in runs if r[0] > y_min]

    std_rows = accent_runs("qblog.webp", 300)
    assert len(std_rows) == 3
    assert all(bottom - top >= 80 for top, bottom in std_rows)
    # Bottom void inside the panel (bottom edge y=960) stays under 15%.
    assert (960 - std_rows[-1][1]) / 1000 <= 0.15

    hero_rows = accent_runs("qblog-hero.webp", 300)
    assert len(hero_rows) == 3
    assert hero_rows[-1][1] <= 646


def test_round56_xcall_hair_eyes_v7(app):
    import statistics

    from PIL import Image

    root = Path(app.root_path)
    source = (root / "scripts" / "generate_project_covers.py").read_text()
    region = source.split("def cover_xcall", 1)[1].split("def cover_porla", 1)[0]
    # One wide ellipse hair mass, drawn before the shirt.
    assert "hair_rx = int(head_r * 1.35)" in region
    assert region.count("hair_rx =") == 1
    assert region.index("hair_rx =") < region.index("fill=shirts[i]")
    assert "hair_bot = int(th * 0.92)" in region
    # Grooves: x4.5 lightened (round58), std width max(8, 0.07r), xs bumped.
    assert "groove_fill = tuple(min(255, int(c * 4.5)) for c in hairs[i])" in region
    assert "max(8, int(head_r * 0.07))" in region
    assert "max(12, int(head_r * 0.09))" in region
    assert "for groove_frac in (1.06, 1.18, 1.30):" in region
    assert region.index("groove_frac") < region.index("neck_top_w =")
    # Eyes (round64): one round-dot grammar for both figures.
    assert region.count("eye_rx, eye_ry = int(head_r * 0.10), int(head_r * 0.10)") == 1
    assert "int(head_r * 0.06), int(head_r * 0.15)" not in region

    img = Image.open(root / "static" / "projects" / "xcall.webp").convert("RGB")

    def lum(px):
        return 0.299 * px[0] + 0.587 * px[1] + 0.114 * px[2]

    def dark_run(cx, cy, dx, dy):
        # Width of the dark eye along (dx, dy) through its centre (cx, cy).
        lo = 0
        while lum(img.getpixel((cx + dx * (lo + 1), cy + dy * (lo + 1)))) < 80:
            lo += 1
        hi = 0
        while lum(img.getpixel((cx - dx * (hi + 1), cy - dy * (hi + 1)))) < 80:
            hi += 1
        return lo + hi + 1

    # You eyes (centres x=421+-60, y~390): round, width ~= height.
    you_w = dark_run(361, 390, 1, 0)
    you_h = dark_run(361, 390, 0, 1)
    assert abs(you_w - you_h) <= 4, (you_w, you_h)
    assert 28 <= you_w <= 40, you_w
    # Friend eyes (centres x=1179+-60, y~416): round dots, same size
    # as You (equal head radii drive both).
    friend_w = dark_run(1119, 416, 1, 0)
    friend_h = dark_run(1119, 416, 0, 1)
    assert abs(friend_w - friend_h) <= 4, (friend_w, friend_h)
    assert 28 <= friend_w <= 40, friend_w
    assert abs(friend_w - you_w) <= 4, (friend_w, you_w)

    # Std grooves read lighter than pure hair between them.
    for gx in (1002, 982, 962, 1354, 1374, 1394):
        px = img.getpixel((gx, 500))
        assert all(abs(g - e) <= 12 for g, e in zip(px, (81, 72, 90), strict=True)), (
            gx,
            px,
        )
    for hx in (992, 1012, 1364, 1384):
        assert max(img.getpixel((hx, 500))) < 26, hx

    # Xs rendition at 448px: groove streaks resolve beside the face.
    xs = Image.open(root / "static" / "projects" / "xcall-xs.webp").convert("RGB")
    assert xs.size == (448, 280)
    hair_vals = []
    groove_vals = []
    for y in range(135, 166):
        for dx in (-57, -52, 52, 57):
            hair_vals.append(lum(xs.getpixel((330 + dx, y))))
        for dx in (-60, -55, -49, 49, 55, 60):
            groove_vals.append(lum(xs.getpixel((330 + dx, y))))
    assert statistics.median(groove_vals) - statistics.median(hair_vals) >= 12


def test_round56_porla_top_crop_caption_alt(app):
    from PIL import Image

    import app as app_module

    porla = app_module.PROJECT_DETAILS["porla"]
    assert porla["real_caption"] == (
        "Porla bot welcome message (Uzbek): 'Welcome to Porla freelancing "
        "courses — press Start to begin.' (whitespace trimmed)"
    )
    assert porla["real_alt"] == (
        "Porla bot welcome message in Uzbek (freelancing courses welcome, "
        "press Start to begin) with green Start button"
    )
    root = Path(app.root_path) / "static" / "projects"
    with app.test_request_context("/projects"):
        dims = app.jinja_env.filters["image_dims"]
        assert dims("/static/projects/porla-real.webp") == (672, 650)
        assert dims("/static/projects/porla-real-sm.webp") == (448, 433)
        assert dims("/static/projects/porla-real-xs.webp") == (360, 348)
        real = app.jinja_env.filters["real_image"]("porla")
        assert (real["width"], real["height"]) == (672, 650)
        assert " 360w," in real["srcset"]
        assert " 448w," in real["srcset"]
        assert real["srcset"].endswith(" 672w")

    img = Image.open(root / "porla-real.webp").convert("RGB")
    assert img.size == (672, 650)
    width, height = img.size

    def dark_count(y):
        return sum(
            1
            for x in range(width)
            if (lambda px: px[0] < 120 and px[1] < 120 and px[2] < 120)(
                img.getpixel((x, y))
            )
        )

    # Top crop: first ink row (welcome text) kept with exactly 16px pad.
    first_ink = next(y for y in range(height) if dark_count(y) > 20)
    assert first_ink == 16
    assert first_ink <= 20
    # Welcome text ink is fully present below the pad (not clipped).
    assert dark_count(first_ink + 4) > 20
    # Green Start bar fully present with white pad below it.
    green_rows = [
        y
        for y in range(height)
        if sum(
            1
            for x in range(width)
            if (lambda px: px[1] > 100 and px[1] > px[0] + 20 and px[1] > px[2] + 20)(
                img.getpixel((x, y))
            )
        )
        > width // 2
    ]
    assert green_rows and green_rows[-1] - green_rows[0] + 1 >= 60
    for y in range(height - 12, height):
        for x in range(0, width, 24):
            px = img.getpixel((x, y))
            assert px[0] > 240 and px[1] > 240 and px[2] > 240, (x, y, px)


def test_round56_porla_cta_body_exact_and_disjoint(app):
    import app as app_module

    porla = app_module.PROJECT_DETAILS["porla"]
    assert porla["cta_body"] == (
        "Built for teachers tired of chasing homework over email."
    )
    body = _norm(porla["cta_body"])
    sources = [porla["cta"], porla["why"], porla["outcome"], porla["process"]]
    sources += [
        h.get("text", h) if isinstance(h, dict) else h for h in porla["highlights"]
    ]
    for source in sources:
        assert body not in _norm(source), source
        assert _norm(source) not in body, source
    porla_html, _ = _slug_focus_html(app, "porla", "porla")
    assert porla["cta_body"] in unescape(_cta_segment(porla_html))


def test_round56_sec_cta_single_anchor_source_and_rendered_classes(app):
    import app as app_module

    source = _macros_source(app)
    # Round59: the anchor markup lives once in cta_button_link; sec_cta
    # carries no anchor itself, only three conditional calls placing
    # the single rendered button per style.
    assert source.count("{% macro cta_button_link") == 1
    sec_cta = source.split("{% macro sec_cta", 1)[1].split("{% endmacro %}", 1)[0]
    assert sec_cta.count("<a") == 0
    assert sec_cta.count("cta_button_link(detail, _cta_classes, _cta_style)") == 2
    # Every style carries button classes in the map, quote included.
    for style, classes in app_module.CTA_STYLE_CLASSES.items():
        assert classes["button"], style
    assert "underline" in app_module.CTA_STYLE_CLASSES["quote"]["button"]
    assert "underline-offset-4" in app_module.CTA_STYLE_CLASSES["quote"]["button"]
    # Rendered CTA anchor per slug keeps its style's mapped button classes,
    # label, and href (markup unchanged by the dedupe).
    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug, title in titles.items():
        detail = app_module.PROJECT_DETAILS[slug]
        html, _ = _slug_focus_html(app, title, slug)
        cta = unescape(_cta_segment(html))
        label = detail["cta_button"]["label"]
        anchor = re.search(
            r"<a\b([^>]*)>\s*" + re.escape(label) + r"\b(.*?)</a>", cta, re.S
        )
        assert anchor is not None, slug
        assert detail["cta_button"]["href"] in anchor.group(1), slug
        assert app_module.CTA_STYLE_CLASSES[detail["cta_style"]][
            "button"
        ] in anchor.group(1), slug


def test_round57_xcall_grooves_over_dome_std_and_xs(app):
    import statistics

    from PIL import Image

    root = Path(app.root_path)
    source = (root / "scripts" / "generate_project_covers.py").read_text()
    region = source.split("def cover_xcall", 1)[1].split("def cover_porla", 1)[0]
    # Grooves start at the dome, lightened x4.5 (round58), clipped to the hair
    # ellipse mask (alpha multiplied, never a black fill), drawn on
    # the groove layer before neck/shirt/face trim the ends.
    assert "groove_y0 = head_cy - int(head_r * 0.85)" in region
    assert "groove_fill = tuple(min(255, int(c * 4.5)) for c in hairs[i])" in region
    assert "ImageChops.multiply(groove_layer.split()[3], groove_mask)" in region
    assert "groove_layer.putalpha(\n                ImageChops.multiply" in region
    assert region.index("groove_mask") < region.index("neck_top_w =")
    assert "max(8, int(head_r * 0.07))" in region
    assert "max(12, int(head_r * 0.09))" in region
    assert region.count("hair_rx =") == 1

    def lum(px):
        return 0.299 * px[0] + 0.587 * px[1] + 0.114 * px[2]

    def band_diff(img, cx, groove_dxs, hair_dxs, rows):
        groove = [lum(img.getpixel((cx + dx, y))) for dx in groove_dxs for y in rows]
        hair = [lum(img.getpixel((cx + dx, y))) for dx in hair_dxs for y in rows]
        return statistics.median(groove) - statistics.median(hair)

    std = Image.open(root / "static" / "projects" / "xcall.webp").convert("RGB")
    assert std.size == (1600, 1000)
    # Friend centre (1179, 428): dome band above the centre line and
    # the side band below it both read grooves over pure hair.
    assert band_diff(std, 1179, (-175, 175), (-185, 185), range(380, 420)) >= 10
    assert band_diff(std, 1179, (-195, 195), (-205, 205), range(395, 420)) >= 10
    assert (
        band_diff(
            std,
            1179,
            (-215, -195, -175, 175, 195, 215),
            (-205, -185, 185, 205),
            range(470, 590),
        )
        >= 10
    )
    groove_px = std.getpixel((1179 + 175, 380))
    assert all(abs(g - e) <= 12 for g, e in zip(groove_px, (81, 72, 90), strict=True))
    hair_px = std.getpixel((1179 + 185, 500))
    assert all(abs(g - e) <= 10 for g, e in zip(hair_px, (18, 16, 20), strict=True))
    # No black slab fill from the clipped layer: hair between grooves
    # stays the hair colour on both cheeks below the face too.
    for hx in (1039, 1319):
        px = std.getpixel((hx, 600))
        assert all(abs(g - e) <= 20 for g, e in zip(px, (18, 16, 20), strict=True)), (
            hx,
            px,
        )

    xs = Image.open(root / "static" / "projects" / "xcall-xs.webp").convert("RGB")
    assert xs.size == (448, 280)
    # Friend centre (330, 120) at 448px: dome and side grooves both
    # stay at least 10 luminance points above the hair between them.
    assert band_diff(xs, 330, (-49, 49), (-52, 52), range(107, 118)) >= 10
    assert band_diff(xs, 330, (-55, 55), (-57, 57), range(111, 118)) >= 10
    assert (
        band_diff(
            xs,
            330,
            (-60, -55, -49, 49, 55, 60),
            (-57, -52, 52, 57),
            range(135, 166),
        )
        >= 10
    )


def test_round57_copy_outcomes_highlights_cta_bodies_disjoint(app):
    import app as app_module

    def assert_disjoint(text, sources):
        body = _norm(text)
        for source in sources:
            assert body not in _norm(source), source
            assert _norm(source) not in body, source
            for sentence in re.split(r"(?<=[.!?])\s+", str(source)):
                if sentence.strip():
                    assert _norm(sentence) not in body, sentence
                    assert body not in _norm(sentence), sentence

    def all_strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, list):
            for item in value:
                yield from all_strings(item)
        elif isinstance(value, dict):
            for item in value.values():
                yield from all_strings(item)

    qblog = app_module.PROJECT_DETAILS["qblog"]
    assert qblog["outcome"] == (
        "From draft to published in one push, with nothing else to tend."
    )
    assert_disjoint(
        qblog["outcome"],
        [qblog["problem"], qblog["process"], qblog["constraints"], qblog["cta"]],
    )
    # "babysit" survives only in the process sentence.
    assert " ".join(all_strings(qblog)).count("babysit") == 1
    assert "babysit" in qblog["process"]
    assert "babysit" not in qblog["outcome"]

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert aimerge["highlights"][2] == {
        "label": "@@ proposal 3/3 @@",
        "text": "Wrong answers loop back to the prompt, files untouched",
    }
    assert_disjoint(
        aimerge["highlights"][2]["text"],
        [aimerge["process"], aimerge["outcome"], *aimerge["run"]],
    )

    porla = app_module.PROJECT_DETAILS["porla"]
    assert porla["cta_body"] == (
        "Built for teachers tired of chasing homework over email."
    )
    assert_disjoint(
        porla["cta_body"],
        [porla["cta"], porla["why"], porla["outcome"], porla["process"]]
        + [h.get("text", h) if isinstance(h, dict) else h for h in porla["highlights"]],
    )


def test_round57_next_standalone_everywhere_no_merged_learnings(app):
    import app as app_module

    source = _both_template_source(app)
    learnings_macro = source.split("{% macro sec_learnings", 1)[1].split(
        "{% endmacro %}", 1
    )[0]
    # Learnings renders its paragraph only: no merged Next: text.
    assert "detail.next" not in learnings_macro
    assert "Next:" not in learnings_macro
    next_macro = source.split("{% macro sec_next", 1)[1].split("{% endmacro %}", 1)[0]
    assert '<h2 class="font-serif text-xl font-bold mb-3">What\'s next</h2>' in (
        next_macro
    )

    for title, slug in KNOWN_SLUGS:
        detail = app_module.PROJECT_DETAILS[slug]
        assert "next" in detail["order"], slug
        _, section = _slug_focus_html(app, title, slug)
        assert section.count(">What's next</h2>") == 1, slug
        assert (
            '<h2 class="font-serif text-xl font-bold mb-3">What\'s next</h2>' in section
        ), slug
        # The standalone next paragraph sits before Learnings, which
        # then carries only the learnings text (no Next:, no next text).
        learnings_at = section.index(">Learnings</h2>")
        assert section.index(detail["next"]) < learnings_at, slug
        assert "Next:" not in section[learnings_at:], slug
        assert detail["next"] not in section[learnings_at:], slug


def test_round57_sec_cta_single_button_order_and_rendered_classes(app):
    import app as app_module

    source = _macros_source(app)
    sec_cta = source.split("{% macro sec_cta", 1)[1].split("{% endmacro %}", 1)[0]
    # Round61: one anchor total, in cta_button_link; sec_cta calls it
    # twice (token loop for stack/bubble, sibling for band).
    assert sec_cta.count("<a") == 0
    assert sec_cta.count("cta_button_link(detail, _cta_classes, _cta_style)") == 2
    assert "flex flex-col" in sec_cta

    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug, title in titles.items():
        detail = app_module.PROJECT_DETAILS[slug]
        style = detail["cta_style"]
        classes = app_module.CTA_STYLE_CLASSES[style]
        html, _ = _slug_focus_html(app, title, slug)
        cta = unescape(_cta_segment(html))
        label = detail["cta_button"]["label"]
        anchor = re.search(
            r"<a\b([^>]*)>\s*" + re.escape(label) + r"\b(.*?)</a>", cta, re.S
        )
        assert anchor is not None, slug
        # Button classes/labels unchanged from the map; DOM order places
        # the single button (round62: no order utility classes).
        assert classes["button"] in anchor.group(1), slug
        assert "min-h-11" in anchor.group(1), slug
        assert detail["cta_button"]["href"] in anchor.group(1), slug
        # Round61 DOM order per slug (cta_order tokens).
        at_heading = cta.index(detail["cta"])
        at_body = cta.index(detail["cta_body"])
        at_button = cta.index(label)
        assert at_heading < at_body < at_button, slug
        native = detail.get("cta_native")
        if native:
            # Round65: qblog native renders with the fixture essay count.
            at_native = cta.index(native["text"].replace("{essays}", "13"))
            if slug == "aicom":
                assert at_heading < at_native < at_body, slug
            elif slug == "porla":
                assert at_button < at_native, slug
            else:
                assert at_body < at_native < at_button, slug

    # Terminal (aicom): button inside the dark wrapper, after native.
    aicom_html, _ = _slug_focus_html(app, "aicom", "aicom")
    cta = unescape(_cta_segment(aicom_html))
    assert "mt-6 rounded-md font-mono" in cta
    assert cta.index("Discuss a tool build") < cta.rindex("</div>")
    # Quote (qblog): centered flow, arrow span (native added round65).
    qblog_html, _ = _slug_focus_html(app, "qblog", "qblog")
    cta = unescape(_cta_segment(qblog_html))
    assert "items-center" in cta
    assert '<span aria-hidden="true">→</span>' in cta
    # Band (xcall): row wrap, button last with sm:ml-auto.
    xcall_html, _ = _slug_focus_html(app, "xCall", "xcall")
    cta = unescape(_cta_segment(xcall_html))
    assert "sm:flex-row" in cta
    band_button = re.search(r"<a\b([^>]*)>\s*Try the live demo\b(.*?)</a>", cta, re.S)
    assert band_button is not None
    assert "shrink-0" in band_button.group(1)
    assert "sm:ml-auto" in band_button.group(1)
    # Bubble (porla): heading/body/button/native all inside the bubble
    # div (round61); native chip last before the bubble div closes.
    porla_html, _ = _slug_focus_html(app, "porla", "porla")
    cta = unescape(_cta_segment(porla_html))
    bubble_close = cta.index("</div>", cta.index("@porlabot"))
    assert cta.index("Open the bot") < cta.index("@porlabot") < bubble_close


def test_round58_qblog_outcome_result_first_rendered_and_disjoint(app):
    import app as app_module

    qblog = app_module.PROJECT_DETAILS["qblog"]
    new_outcome = "From draft to published in one push, with nothing else to tend."
    old_outcome = "Essays publish by pushing to git — the repo is the whole newsroom."
    assert qblog["outcome"] == new_outcome
    # Why checked first: it carries none of the outcome's key words, so
    # no why edit is needed and the outcome stays disjoint from it too.
    for word in ("deploy", "settings", "visit"):
        assert word not in _norm(qblog["why"]), word

    def assert_disjoint(text, sources):
        body = _norm(text)
        for source in sources:
            assert body not in _norm(source), source
            assert _norm(source) not in body, source
            for sentence in re.split(r"(?<=[.!?])\s+", str(source)):
                if sentence.strip():
                    assert _norm(sentence) not in body, sentence
                    assert body not in _norm(sentence), sentence

    assert_disjoint(
        qblog["outcome"],
        [
            qblog["problem"],
            qblog["process"],
            qblog["constraints"],
            qblog["cta"],
            qblog["cta_body"],
        ],
    )
    app_source = (Path(app.root_path) / "app.py").read_text()
    assert old_outcome not in app_source
    html, section = _slug_focus_html(app, "qblog", "qblog")
    assert section.count(new_outcome) == 1
    assert section.count("Tashkent") == 0
    assert new_outcome in html
    assert old_outcome not in html


def test_round58_aimerge_unattended_run_line_disjoint_from_highlights(app):
    import app as app_module

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert aimerge["run"] == [
        "$ git merge feature-branch",
        "$ aimerge",
        "# unattended: aimerge --auto",
        "INFO: AI suggestion applied.",
    ]
    assert (
        "# or batch: aimerge --auto" not in (Path(app.root_path) / "app.py").read_text()
    )
    # "batch" now lives only in highlight 2's text.
    assert "batch" in aimerge["highlights"][1]["text"]
    for line in aimerge["run"]:
        assert "batch" not in line, line
    for idx in (0, 2):
        assert "batch" not in aimerge["highlights"][idx]["text"], idx

    def assert_disjoint(text, sources):
        body = _norm(text)
        for source in sources:
            assert body not in _norm(source), source
            assert _norm(source) not in body, source

    highlight_texts = []
    for h in aimerge["highlights"]:
        highlight_texts += [h["label"], h["text"]]
    for line in aimerge["run"]:
        assert_disjoint(line, highlight_texts)
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    assert "# unattended: aimerge --auto" in section
    assert "# or batch: aimerge --auto" not in section


def test_round58_xcall_grooves_stronger_and_dome_two_tone(app):
    import statistics

    from PIL import Image

    root = Path(app.root_path)
    source = (root / "scripts" / "generate_project_covers.py").read_text()
    region = source.split("def cover_xcall", 1)[1].split("def cover_porla", 1)[0]
    assert "groove_fill = tuple(min(255, int(c * 4.5)) for c in hairs[i])" in region
    assert "max(8, int(head_r * 0.07))" in region
    # Round63: You's cap grooves use the narrower std width.
    assert "max(6, int(head_r * 0.05))" in region
    # Two-tone dome: lighter alpha ellipse over the upper dome.
    assert "dome_layer" in region
    assert "tuple(min(255, int(c * 1.8)) for c in hairs[i]) + (70,)" in region
    assert region.index("dome_layer") < region.index("int(c * 4.5)")

    def lum(px):
        return 0.299 * px[0] + 0.587 * px[1] + 0.114 * px[2]

    def band_diff(img, cx, groove_dxs, hair_dxs, rows):
        groove = [lum(img.getpixel((cx + dx, y))) for dx in groove_dxs for y in rows]
        hair = [lum(img.getpixel((cx + dx, y))) for dx in hair_dxs for y in rows]
        return statistics.median(groove) - statistics.median(hair)

    std = Image.open(root / "static" / "projects" / "xcall.webp").convert("RGB")
    assert std.size == (1600, 1000)
    assert band_diff(std, 1179, (-175, 175), (-185, 185), range(380, 420)) >= 14
    assert band_diff(std, 1179, (-195, 195), (-205, 205), range(395, 420)) >= 14
    assert (
        band_diff(
            std,
            1179,
            (-215, -195, -175, 175, 195, 215),
            (-205, -185, 185, 205),
            range(470, 590),
        )
        >= 14
    )
    groove_px = std.getpixel((1179 + 175, 380))
    assert all(abs(g - e) <= 12 for g, e in zip(groove_px, (81, 72, 90), strict=True))
    # No slabs: hair between/below grooves stays near pure hair.
    for hx in (1039, 1319):
        px = std.getpixel((hx, 600))
        assert all(abs(g - e) <= 20 for g, e in zip(px, (18, 16, 20), strict=True)), (
            hx,
            px,
        )
    # Faces stay distinct.
    assert all(
        abs(g - e) <= 12
        for g, e in zip(std.getpixel((421, 403)), (242, 200, 160), strict=True)
    )
    assert all(
        abs(g - e) <= 12
        for g, e in zip(std.getpixel((1179, 429)), (184, 124, 84), strict=True)
    )

    xs = Image.open(root / "static" / "projects" / "xcall-xs.webp").convert("RGB")
    assert xs.size == (448, 280)
    assert band_diff(xs, 330, (-49, 49), (-52, 52), range(107, 118)) >= 14
    assert band_diff(xs, 330, (-55, 55), (-57, 57), range(111, 118)) >= 14
    assert (
        band_diff(
            xs,
            330,
            (-60, -55, -49, 49, 55, 60),
            (-57, -52, 52, 57),
            range(135, 166),
        )
        >= 14
    )


def test_round63_xcall_you_hair_cap_grooves(app):
    from PIL import Image

    root = Path(app.root_path)
    source = (root / "scripts" / "generate_project_covers.py").read_text()
    region = source.split("def cover_xcall", 1)[1].split("def cover_porla", 1)[0]
    # You's cap: three lighter arc strokes (hair x2.2) following the
    # cap arc, clipped to the cap ellipse, xs width bumped like Friend.
    assert "tuple(min(255, int(c * 2.2)) for c in hairs[i])" in region
    assert "for groove_frac in (0.72, 0.84, 0.96):" in region
    assert "max(6, int(head_r * 0.05))" in region
    assert "gd.arc(" in region
    # Friend's groove spec is unchanged.
    assert "for groove_frac in (1.06, 1.18, 1.30):" in region
    assert "tuple(min(255, int(c * 4.5)) for c in hairs[i])" in region

    def near(pixel, expected, tol=18):
        return all(abs(g - e) <= tol for g, e in zip(pixel, expected, strict=True))

    std = Image.open(root / "static" / "projects" / "xcall.webp").convert("RGB")
    # Cap center global (421, 350), r=166: arc bbox tops at 350-166*frac,
    # stroke width grows inward, so band centers sit ~4px below the tops.
    for gy in (194, 214, 234):
        px = std.getpixel((421, gy))
        assert near(px, (222, 147, 72), tol=24), (gy, px)
    # Hair between the arcs stays pure hair color (no slabs).
    for hy in (201, 220):
        px = std.getpixel((421, hy))
        assert near(px, (101, 67, 33), tol=14), (hy, px)
    # No groove ink outside the cap ellipse.
    outside = 0
    for yy in range(170, 540):
        for xx in range(226, 616):
            if near(std.getpixel((xx, yy)), (222, 147, 72)):
                lx, ly = xx - 421, yy - 350
                if (lx / 174) ** 2 + (ly / 166) ** 2 > 1.0:
                    outside += 1
    assert outside == 0
    # Faces stay distinct from each other.
    assert near(std.getpixel((421, 403)), (242, 200, 160), tol=12)
    assert near(std.getpixel((1179, 429)), (184, 124, 84), tol=12)

    xs = Image.open(root / "static" / "projects" / "xcall-xs.webp").convert("RGB")
    assert xs.size == (448, 280)
    # Three groove peaks at the crown center column, hair between.
    for gy in (54, 60, 65):
        assert xs.getpixel((117, gy))[0] > 180, (gy, xs.getpixel((117, gy)))
    for hy in (58, 63):
        assert xs.getpixel((117, hy))[0] < 170, (hy, xs.getpixel((117, hy)))


def test_round58_cta_button_skins_per_slug(app):
    import app as app_module

    styles = app_module.CTA_STYLE_CLASSES
    terminal = styles["terminal"]["button"]
    assert "rounded-md" in terminal
    assert "font-mono" in terminal
    assert "rounded-full" not in terminal
    assert "bg-white" in terminal
    assert "text-neutral-900" in terminal
    assert "rounded-full" in styles["band"]["button"]
    assert "rounded-full" in styles["bubble"]["button"]
    assert "bg-gray-900" in styles["bubble"]["button"]
    plain = styles["plain"]["button"]
    assert "border border-gray-300" in plain
    assert "dark:border-white/20" in plain
    assert "bg-transparent" in plain
    assert "text-gray-900 dark:text-white" in plain
    assert "bg-gray-900" not in plain
    assert "underline" in styles["quote"]["button"]
    assert "underline-offset-4" in styles["quote"]["button"]

    expected_substrings = {
        "aicom": ("rounded-md", "font-mono"),
        "xcall": ("rounded-full",),
        "porla": ("rounded-full", "bg-gray-900"),
        "aimerge": ("border border-gray-300", "dark:border-white/20", "bg-transparent"),
        "qblog": ("underline", "underline-offset-4"),
    }
    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug, needles in expected_substrings.items():
        detail = app_module.PROJECT_DETAILS[slug]
        html, _ = _slug_focus_html(app, titles[slug], slug)
        cta = unescape(_cta_segment(html))
        label = detail["cta_button"]["label"]
        anchor = re.search(
            r"<a\b([^>]*)>\s*" + re.escape(label) + r"\b(.*?)</a>", cta, re.S
        )
        assert anchor is not None, slug
        for needle in needles:
            assert needle in anchor.group(1), (slug, needle)


def test_round58_learnings_heading_text_2xl_all_slugs(app):
    source = _both_template_source(app)
    learnings_macro = source.split("{% macro sec_learnings", 1)[1].split(
        "{% endmacro %}", 1
    )[0]
    promoted = '<h2 class="font-serif text-2xl font-bold mb-3">Learnings</h2>'
    assert promoted in learnings_macro
    assert '<h2 class="font-serif text-xl font-bold mb-3">Learnings</h2>' not in (
        learnings_macro
    )
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        assert promoted in section, slug
        assert section.count(promoted) == 1, slug
    # qblog quote variant keeps serif italic quote treatment.
    _, qsection = _slug_focus_html(app, "qblog", "qblog")
    assert "font-serif italic text-xl text-center" in qsection
    assert promoted in qsection


def test_round58_vercel_projects_html_cache_rule(app):
    import json

    data = json.loads((Path(__file__).parents[1] / "vercel.json").read_text())
    cache = "public, max-age=300, s-maxage=300, stale-while-revalidate=86400"
    by_src = {route.get("src"): route for route in data["routes"]}
    assert by_src["/projects"]["headers"]["cache-control"] == cache
    # Legacy-routes spelling of the brief's /projects/:slug source.
    assert by_src["/projects/(.*)"]["headers"]["cache-control"] == cache
    assert by_src["/projects"]["dest"] == "app.py"
    assert by_src["/projects/(.*)"]["dest"] == "app.py"
    # Static immutable rule untouched.
    assert by_src["/static/(.*)"]["headers"]["cache-control"] == (
        "public, max-age=31536000, immutable"
    )


def _assert_disjoint_both_ways(text, sources):
    body = _norm(text)
    for source in sources:
        assert body not in _norm(source), source
        assert _norm(source) not in body, source
        for sentence in re.split(r"(?<=[.!?])\s+", str(source)):
            if sentence.strip():
                assert _norm(sentence) not in body, sentence
                assert body not in _norm(sentence), sentence


def test_round59_qblog_outcome_true_source_rendered_once_and_disjoint(app, monkeypatch):
    import app as app_module

    qblog = app_module.PROJECT_DETAILS["qblog"]
    outcome = "From draft to published in one push, with nothing else to tend."
    old_outcome = (
        "New essays go live with the next deploy — no settings pages to visit."
    )
    assert qblog["outcome"] == outcome
    root = Path(app.root_path)
    app_source = (root / "app.py").read_text()
    tpl_source = _both_template_source(app)
    # True source is the PROJECT_DETAILS dict via _focus_outcome_text;
    # no competing hard-coded outcome string in app.py or the template.
    assert app_source.count(outcome) == 1
    assert tpl_source.count(outcome) == 0
    assert app_source.count(old_outcome) == 0
    assert tpl_source.count(old_outcome) == 0
    for competing in (
        "Tashkent",
        "Essays open quietly",
        "One git push publishes",
    ):
        assert competing not in app_source, competing
        assert competing not in tpl_source, competing
    assert (
        "{% set _focus_outcome_text = (_focus_detail.outcome if _focus_detail else '') %}"
        in tpl_source
    )
    tile_texts = [f"{s['value']} {s['label']}" for s in qblog.get("stats", [])] + [
        qblog["evidence"],
        "13 essays published so far",
    ]
    _assert_disjoint_both_ways(
        outcome,
        [
            qblog["problem"],
            qblog["process"],
            qblog["constraints"],
            qblog["cta"],
            qblog["cta_body"],
            *qblog["highlights"],
            *tile_texts,
        ],
    )
    html, section = _slug_focus_html(app, "qblog", "qblog")
    assert section.count(outcome) == 1, section.count(outcome)
    assert html.count(outcome) == 1, html.count(outcome)
    assert old_outcome not in section
    assert old_outcome not in html
    # Full route render via the test client, not just the dict/source.
    from app import cache
    from projects import Project

    focus = make_project(
        title="qblog",
        description="DB description.",
        image_url="/static/projects/qblog.webp",
        technologies=["Flask", "Python"],
        github_link="https://github.com/example/qblog",
        live_demo_link="https://ollayor.uz",
    )
    monkeypatch.setattr(Project, "get_visible_projects", lambda: [focus])
    cache.clear()
    response = app.test_client().get("/projects/qblog")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert body.count(outcome) == 1, body.count(outcome)
    assert old_outcome not in body


def test_round59_aimerge_run_tail_ends_at_applied(app):
    import app as app_module

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert aimerge["run"] == [
        "$ git merge feature-branch",
        "$ aimerge",
        "# unattended: aimerge --auto",
        "INFO: AI suggestion applied.",
    ]
    assert "INFO: Conflict processing completed." not in "\n".join(aimerge["run"])
    # Transcript (details) unchanged: still ends at the completed line.
    assert aimerge["transcript"][-1] == "INFO: Conflict processing completed."
    assert aimerge["transcript"][-3:] == [
        "INFO: Updated example.txt with AI resolutions.",
        "",
        "INFO: Conflict processing completed.",
    ]
    highlight_texts = []
    for h in aimerge["highlights"]:
        highlight_texts += [h["label"], h["text"]]
    for line in aimerge["run"]:
        _assert_disjoint_both_ways(line, highlight_texts)
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    run_pre = re.search(r"Run it</h2>\s*<pre[^>]*>(.*?)</pre>", section, re.S)
    assert run_pre is not None
    run_lines = unescape(run_pre.group(1)).splitlines()
    assert run_lines[-1] == "INFO: AI suggestion applied.", run_lines
    assert "INFO: Conflict processing completed." not in run_lines


def test_round59_porla_learnings_exact_and_disjoint(app):
    import app as app_module

    porla = app_module.PROJECT_DETAILS["porla"]
    learnings = (
        "The chat thread turned out to be the gradebook, the classroom, "
        "and the reminder system."
    )
    assert porla["learnings"] == learnings
    assert (
        "Attendance stops depending on a second app"
        not in (Path(app.root_path) / "app.py").read_text()
    )
    highlight_texts = [
        h.get("text", h) if isinstance(h, dict) else h for h in porla["highlights"]
    ]
    _assert_disjoint_both_ways(
        learnings,
        [
            porla["cta"],
            porla["why"],
            porla["outcome"],
            porla["process"],
            porla["cta_body"],
            *highlight_texts,
        ],
    )
    _, section = _slug_focus_html(app, "porla", "porla")
    assert learnings in section


def test_round59_constraints_wrapper_mt10_only(app):
    source = _both_template_source(app)
    region = source.split("{% macro sec_constraints", 1)[1].split("{% endmacro %}", 1)[
        0
    ]
    assert '<div class="mt-10">' in region
    assert "pt-8" not in region
    assert "border-t" not in region
    assert "The tradeoffs, stated plainly." in region
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        match = re.search(r'<div class="([^"]*)">\s*<h2[^>]*>Constraints</h2>', section)
        assert match is not None, slug
        assert match.group(1) == "mt-10", (slug, match.group(1))
        assert "mt-10 pt-8 border-t" not in section, slug


def test_round61_sec_cta_dom_order_per_slug(app):
    import app as app_module

    source = _macros_source(app)
    sec_cta = source.split("{% macro sec_cta", 1)[1].split("{% endmacro %}", 1)[0]
    # Round61: anchor markup in cta_button_link; loop + band calls.
    assert sec_cta.count("<a") == 0
    assert sec_cta.count("cta_button_link(detail, _cta_classes, _cta_style)") == 2
    # Round65: wrapper class computed into _cta_outer_class (line wrap).
    assert sec_cta.count('<div class="{{ _cta_outer_class }}"') == 1
    assert "{% set _cta_outer_class = 'flex flex-col' %}" in sec_cta
    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug, title in titles.items():
        detail = app_module.PROJECT_DETAILS[slug]
        style = detail["cta_style"]
        classes = app_module.CTA_STYLE_CLASSES[style]
        html, _ = _slug_focus_html(app, title, slug)
        cta = unescape(_cta_segment(html))
        marker_idx = {
            "heading": cta.index(detail["cta"]),
            "body": cta.index(detail["cta_body"]),
            "button": cta.index(detail["cta_button"]["label"]),
        }
        native = detail.get("cta_native")
        if native:
            marker_idx["native"] = cta.index(native["text"].replace("{essays}", "13"))
        dom_order = [
            name for name, _ in sorted(marker_idx.items(), key=lambda kv: kv[1])
        ]
        # Round61 cta_order tokens (prompt handled separately below).
        expected_order = [token for token in detail["cta_order"] if token != "prompt"]
        assert dom_order == expected_order, (slug, dom_order)
        assert detail["cta_order"] == [
            name
            for name in detail["cta_order"]
            if name in marker_idx or name == "prompt"
        ]
        label = detail["cta_button"]["label"]
        anchor = re.search(
            r"<a\b([^>]*)>\s*" + re.escape(label) + r"\b(.*?)</a>", cta, re.S
        )
        assert anchor is not None, slug
        assert classes["button"] in anchor.group(1), slug
        assert "min-h-11" in anchor.group(1), slug
        assert detail["cta_button"]["href"] in anchor.group(1), slug
    # Bubble (porla): text, button, and native chip inside the
    # bubble-colored inner div (via the map text_wrap), round61.
    porla_html, _ = _slug_focus_html(app, "porla", "porla")
    cta = unescape(_cta_segment(porla_html))
    bubble_wrap = app_module.CTA_STYLE_CLASSES["bubble"]["text_wrap"]
    assert bubble_wrap in cta
    bubble_close = cta.index("</div>", cta.index("@porlabot"))
    assert cta.index("Open the bot") < cta.index("@porlabot") < bubble_close


def test_muse59_aicom_highlights_exact_and_disjoint(app):
    import app as app_module

    aicom = app_module.PROJECT_DETAILS["aicom"]
    assert aicom["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    sources = [
        aicom["problem"],
        aicom["process"],
        aicom["outcome"],
        aicom["why"],
        aicom["constraints"],
    ]
    for row in aicom["highlights"]:
        _assert_disjoint_both_ways(row, sources)
    _, section = _slug_focus_html(app, "aicom", "aicom")
    for row in aicom["highlights"]:
        assert row in section, row


def test_muse59_aimerge_highlight3_and_constraints_key_sentence(app):
    import app as app_module

    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    assert aimerge["highlights"][2] == {
        "label": "@@ proposal 3/3 @@",
        "text": "Wrong answers loop back to the prompt, files untouched",
    }
    assert aimerge["constraints"] == (
        "Conflicts spanning renames or binary files do not reduce to "
        "text hunks. Those still need a human, and the tool should say "
        "so instead of guessing. The key lives in GEMINI_API_KEY, "
        "never in the repo."
    )
    hl_texts = [h["text"] for h in aimerge["highlights"]]
    _assert_disjoint_both_ways(
        hl_texts[2],
        [
            aimerge["process"],
            aimerge["outcome"],
            hl_texts[0],
            hl_texts[1],
            aimerge["constraints"],
        ],
    )
    _assert_disjoint_both_ways(
        "The key lives in GEMINI_API_KEY, never in the repo.", hl_texts
    )
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    assert hl_texts[2] in section
    assert "The key lives in GEMINI_API_KEY, never in the repo." in section


def test_muse59_highlights_tiers(app):
    source = _both_template_source(app)
    # Round66: no lead tier; highlights are always text-2xl.
    call_line = next(
        line for line in source.splitlines() if "sec_highlights(_focus_detail" in line
    )
    assert "hunks" not in call_line
    expected = {
        "porla": "text-2xl",
        "aimerge": "text-2xl",
        "aicom": "text-2xl",
        "xcall": "text-2xl",
        "qblog": "text-2xl",
    }
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        tag = re.search(r"(<h2[^>]*>Highlights</h2>)", section).group(1)
        assert expected[slug] in tag, (slug, tag)
        for other in ("text-3xl", "text-2xl", "text-xl"):
            if other != expected[slug]:
                assert other not in tag, (slug, tag)


def test_round61_cta_bubble_native_last_and_quote_button_after_body(app):
    import app as app_module

    # Bubble (porla): button inside the bubble div after the body,
    # native chip last inside the bubble (round61).
    porla_html, _ = _slug_focus_html(app, "porla", "porla")
    cta = unescape(_cta_segment(porla_html))
    detail = app_module.PROJECT_DETAILS["porla"]
    bubble_close = cta.index("</div>", cta.index("@porlabot"))
    assert (
        cta.index(detail["cta_body"])
        < cta.index("Open the bot")
        < cta.index("@porlabot")
        < bubble_close
    )

    # Quote (qblog): heading, body, button in DOM order (round61).
    qblog_html, _ = _slug_focus_html(app, "qblog", "qblog")
    cta = unescape(_cta_segment(qblog_html))
    detail = app_module.PROJECT_DETAILS["qblog"]
    assert (
        cta.index(detail["cta"])
        < cta.index(detail["cta_body"])
        < cta.index(detail["cta_button"]["label"])
    )
    assert "flex flex-col items-center" in cta

    # Exactly one rendered CTA anchor per slug.
    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug, title in titles.items():
        html, _ = _slug_focus_html(app, title, slug)
        seg = unescape(_cta_segment(html))
        label = app_module.PROJECT_DETAILS[slug]["cta_button"]["label"]
        assert seg.count(label) == 1, slug


def test_round61_cta_styles_named_dict_no_tuples(app):
    import app as app_module

    src = (Path(app.root_path) / "app.py").read_text()
    # Round61: explicit dict-of-dicts replaces the tuple builder.
    assert not hasattr(app_module, "_CTA_TUPLES")
    assert not hasattr(app_module, "_CTA_KEYS")
    assert "_CTA_TUPLES" not in src
    assert "_CTA_KEYS" not in src
    block = src.split("# fmt: off", 1)[1].split("# fmt: on", 1)[0]
    assert max(len(line) for line in block.splitlines()) < 200
    assert set(app_module.CTA_STYLE_CLASSES) == {
        "plain",
        "terminal",
        "quote",
        "band",
        "bubble",
    }
    for style, classes in app_module.CTA_STYLE_CLASSES.items():
        for key in (
            "wrap",
            "heading",
            "body",
            "button",
            "native_wrap",
            "native",
            "outer",
            "text_wrap",
            "placement",
        ):
            assert key in classes, (style, key)
        for key in ("heading_order", "body_order", "native_order", "button_order"):
            assert key not in classes, (style, key)
    assert app_module.inject_globals()["cta_styles"] is app_module.CTA_STYLE_CLASSES


_ROUND60_STOPWORDS = {
    "about",
    "above",
    "after",
    "again",
    "against",
    "already",
    "also",
    "among",
    "because",
    "been",
    "before",
    "being",
    "below",
    "between",
    "both",
    "could",
    "does",
    "doing",
    "down",
    "during",
    "each",
    "every",
    "few",
    "from",
    "further",
    "having",
    "itself",
    "more",
    "most",
    "other",
    "over",
    "same",
    "should",
    "some",
    "such",
    "than",
    "that",
    "their",
    "theirs",
    "them",
    "themselves",
    "then",
    "there",
    "these",
    "they",
    "this",
    "those",
    "through",
    "under",
    "until",
    "very",
    "were",
    "what",
    "when",
    "where",
    "which",
    "while",
    "with",
    "without",
    "would",
    "yours",
    "yourself",
    "yourselves",
}


def _round60_content_words(text):
    return {
        word
        for word in re.findall(r"[a-z]+", str(text).lower())
        if len(word) >= 5 and word not in _ROUND60_STOPWORDS
    }


def test_round61_aicom_highlights_exact_and_substring_disjoint(app):
    import app as app_module

    aicom = app_module.PROJECT_DETAILS["aicom"]
    # Round61 copy (mechanism verified against the aicom README:
    # staged diff analyzed, ready `git commit -m` line printed).
    assert aicom["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    # Normalized substring disjoint, both directions, vs each source.
    for highlight in aicom["highlights"]:
        _assert_disjoint_both_ways(
            highlight,
            [
                aicom["problem"],
                aicom["process"],
                aicom["outcome"],
                aicom["why"],
                aicom["constraints"],
            ],
        )
    _, section = _slug_focus_html(app, "aicom", "aicom")
    for highlight in aicom["highlights"]:
        assert highlight in section, highlight
    # aimerge highlights are unchanged by round60.
    assert app_module.PROJECT_DETAILS["aimerge"]["highlights"] == [
        {
            "label": "@@ proposal 1/3 @@",
            "text": "Your working tree stays exactly as git left it until you decide",
        },
        {
            "label": "@@ proposal 2/3 @@",
            "text": "A repo-wide queue of conflicts clears in one batch pass",
        },
        {
            "label": "@@ proposal 3/3 @@",
            "text": "Wrong answers loop back to the prompt, files untouched",
        },
    ]


def test_round60_porla_cta_body_exact_and_word_disjoint(app):
    import app as app_module

    porla = app_module.PROJECT_DETAILS["porla"]
    # Round64 copy, off-frame. The round60 zero-word-overlap metric is
    # superseded: the brief's disjoint bar is normalized substring in
    # both directions vs heading/why/outcome/process/highlights.
    assert porla["cta_body"] == (
        "Built for teachers tired of chasing homework over email."
    )
    _assert_disjoint_both_ways(
        porla["cta_body"],
        [porla["cta"], porla["why"], porla["outcome"], porla["process"]]
        + [h.get("text", h) if isinstance(h, dict) else h for h in porla["highlights"]],
    )
    html, _ = _slug_focus_html(app, "porla", "porla")
    assert porla["cta_body"] in unescape(_cta_segment(html))


def test_round60_hunks_items_text_base_labels_unchanged(app):
    _, section = _slug_focus_html(app, "aimerge", "aimerge")
    items = re.findall(r'<li class="([^"]*border-l-4[^"]*)">', section)
    assert len(items) == 3, items
    for classes in items:
        assert "text-base" in classes.split(), classes
        assert "text-sm" not in classes.split(), classes
    labels = re.findall(
        r'<p class="(text-xs[^"]*mb-1)">(@@ proposal \d/3 @@)</p>', section
    )
    assert labels == [
        ("text-xs text-rose-700 dark:text-rose-300 mb-1", "@@ proposal 1/3 @@"),
        ("text-xs text-rose-700 dark:text-rose-300 mb-1", "@@ proposal 2/3 @@"),
        ("text-xs text-rose-700 dark:text-rose-300 mb-1", "@@ proposal 3/3 @@"),
    ]


def test_round61_cta_placement_from_style_map_and_dom_order(app):
    import app as app_module

    # Round61 single axis: placement lives in the style dict, and
    # the old per-slug cta_placement field is gone everywhere.
    expected_placements = {
        "aicom": "stack",
        "qblog": "stack",
        "xcall": "band",
        "porla": "bubble",
        "aimerge": "stack",
    }
    for slug, placement in expected_placements.items():
        detail = app_module.PROJECT_DETAILS[slug]
        assert "cta_placement" not in detail, slug
        style = detail["cta_style"]
        assert app_module.CTA_STYLE_CLASSES[style]["placement"] == placement, slug
    assert '"cta_placement"' not in (Path(app.root_path) / "app.py").read_text()
    source = _macros_source(app)
    sec_cta = source.split("{% macro sec_cta", 1)[1].split("{% endmacro %}", 1)[0]
    assert "detail.cta_placement" not in sec_cta
    assert "_cta_classes.placement" in sec_cta
    assert "_cta_classes.placement == 'band'" in sec_cta
    assert "_cta_classes.placement != 'band'" in sec_cta
    # Wrapper/skin classes still come from the style map.
    assert "cta_styles.get(_cta_style, cta_styles.plain)" in sec_cta
    assert "_cta_classes.wrap" in sec_cta
    # Anchor markup lives once in cta_button_link (directly above
    # sec_cta); the combined CTA macro region holds exactly one <a.
    # sec_cta places that macro via the token loop plus the band
    # sibling call (two calls).
    cta_region = source.split("{% macro cta_button_link", 1)[1].split(
        "{% macro link_labels", 1
    )[0]
    assert cta_region.count("<a") == 1
    assert sec_cta.count("<a") == 0
    assert sec_cta.count("cta_button_link(detail, _cta_classes, _cta_style)") == 2
    # Rendered DOM order per slug follows cta_order (round61).
    expected_orders = {
        "aicom": ["heading", "native", "body", "button"],
        "qblog": ["heading", "body", "native", "button"],
        "xcall": ["heading", "body", "native", "button"],
        "porla": ["heading", "body", "button", "native"],
        "aimerge": ["prompt", "heading", "body", "button"],
    }
    for slug, expected_order in expected_orders.items():
        assert app_module.PROJECT_DETAILS[slug]["cta_order"] == expected_order, slug
    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug, expected_order in expected_orders.items():
        detail = app_module.PROJECT_DETAILS[slug]
        html, _ = _slug_focus_html(app, titles[slug], slug)
        cta = unescape(_cta_segment(html))
        marker_idx = {
            "heading": cta.index(detail["cta"]),
            "body": cta.index(detail["cta_body"]),
            "button": cta.index(detail["cta_button"]["label"]),
        }
        if detail.get("cta_native"):
            marker_idx["native"] = cta.index(
                detail["cta_native"]["text"].replace("{essays}", "13")
            )
        if detail.get("cta_prompt"):
            marker_idx["prompt"] = cta.index(detail["cta_prompt"])
        dom_order = [
            name for name, _ in sorted(marker_idx.items(), key=lambda kv: kv[1])
        ]
        assert dom_order == expected_order, (slug, dom_order)


def test_round60_button_base_and_rendered_classes_byte_identical(app):
    import app as app_module

    assert app_module.BUTTON_BASE == "inline-flex items-center gap-2"
    src = (Path(app.root_path) / "app.py").read_text()
    assert src.count("BUTTON_BASE =") == 1
    block = src.split("# fmt: off", 1)[1].split("# fmt: on", 1)[0]
    # Round61: readable multi-line named dict; no 600-char tuple lines.
    assert max(len(line) for line in block.splitlines()) < 200
    for style, classes in app_module.CTA_STYLE_CLASSES.items():
        assert classes["button"].startswith(app_module.BUTTON_BASE), style
    # Exact rendered button classes (button + button_order) per slug,
    # snapshotted from the round60 live render before the refactor.
    expected = {
        "aicom": (
            "inline-flex items-center gap-2 mt-6 rounded-md font-mono bg-white "
            "text-neutral-900 hover:bg-neutral-200 focus-visible:ring-white "
            "focus-visible:ring-offset-neutral-900 px-5 py-2.5 text-sm "
            "font-medium transition-transform duration-200 min-h-11 active:scale-95 "
            "focus-visible:outline-none focus-visible:ring-2 "
            "focus-visible:ring-offset-2"
        ),
        "qblog": (
            "inline-flex items-center gap-2 mt-6 inline-flex items-center min-h-11 py-2 text-sm font-medium "
            "text-gray-900 dark:text-white underline underline-offset-4 "
            "hover:opacity-90 transition-opacity focus-visible:outline-none "
            "focus-visible:ring-2 focus-visible:ring-gray-900 "
            "dark:focus-visible:ring-white focus-visible:ring-offset-2 "
            "focus-visible:ring-offset-white dark:focus-visible:ring-offset-black "
            "rounded-sm"
        ),
        "xcall": (
            "inline-flex items-center gap-2 rounded-full bg-gray-900 "
            "text-white dark:bg-white dark:text-black px-5 py-2.5 text-sm "
            "font-medium transition-transform duration-200 min-h-11 hover:opacity-90 "
            "active:scale-95 focus-visible:outline-none "
            "focus-visible:ring-2 focus-visible:ring-gray-900 "
            "dark:focus-visible:ring-white focus-visible:ring-offset-2 "
            "focus-visible:ring-offset-white dark:focus-visible:ring-offset-black "
            "sm:ml-auto shrink-0"
        ),
        "porla": (
            "inline-flex items-center gap-2 mt-6 rounded-full bg-gray-900 "
            "text-white dark:bg-white dark:text-black px-5 py-2.5 text-sm "
            "font-medium transition-transform duration-200 min-h-11 hover:opacity-90 "
            "active:scale-95 focus-visible:outline-none "
            "focus-visible:ring-2 focus-visible:ring-gray-900 "
            "dark:focus-visible:ring-white focus-visible:ring-offset-2 "
            "focus-visible:ring-offset-white dark:focus-visible:ring-offset-black"
        ),
        "aimerge": (
            "inline-flex items-center gap-2 mt-6 rounded-full border "
            "border-gray-300 dark:border-white/20 bg-transparent "
            "text-gray-900 dark:text-white px-5 py-2.5 text-sm font-medium "
            "transition-transform duration-200 min-h-11 hover:opacity-90 "
            "active:scale-95 focus-visible:outline-none "
            "focus-visible:ring-2 focus-visible:ring-gray-900 "
            "dark:focus-visible:ring-white focus-visible:ring-offset-2 "
            "focus-visible:ring-offset-white dark:focus-visible:ring-offset-black"
        ),
    }
    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug, expected_class in expected.items():
        detail = app_module.PROJECT_DETAILS[slug]
        label = detail["cta_button"]["label"]
        html, _ = _slug_focus_html(app, titles[slug], slug)
        cta = unescape(_cta_segment(html))
        anchor = re.search(
            r"<a\b([^>]*)>\s*" + re.escape(label) + r"\b.*?</a>", cta, re.S
        )
        assert anchor is not None, slug
        rendered = re.search(r'class="([^"]*)"', anchor.group(1)).group(1)
        assert rendered == expected_class, slug
    # Index fallback keeps the plain button class byte-identical too.
    index_html = render_projects(app, [make_project(title="Alpha")])
    index_cta = unescape(_cta_segment(index_html))
    anchor = re.search(r"<a\b([^>]*)>\s*Start a project\b.*?</a>", index_cta, re.S)
    assert anchor is not None
    rendered = re.search(r'class="([^"]*)"', anchor.group(1)).group(1)
    assert rendered == expected["aimerge"], rendered


def test_round60_aicom_terminal_highlights_and_qblog_rows_unchanged(app):
    import app as app_module

    assert app_module.PROJECT_DETAILS["aicom"]["highlights_style"] == "terminal"
    assert app_module.PROJECT_DETAILS["qblog"]["highlights_style"] == "rows"
    _, aicom = _slug_focus_html(app, "aicom", "aicom")
    region = aicom.split(">Highlights</h2>", 1)[1].split("aicom-real.webp", 1)[0]
    assert (
        '<ul class="bg-neutral-900 rounded-xl p-4 font-mono text-sm '
        'space-y-2 max-w-2xl list-none">' in region
    )
    assert (
        region.count('<span aria-hidden="true" class="text-emerald-400">▸</span>') == 3
    )
    for number in (">01</span>", ">02</span>", ">03</span>"):
        assert number not in region, number
    for highlight in app_module.PROJECT_DETAILS["aicom"]["highlights"]:
        assert highlight in region, highlight
    _, qblog = _slug_focus_html(app, "qblog", "qblog")
    qregion = qblog.split(">Highlights</h2>", 1)[1].split("qblog-real.webp", 1)[0]
    for number in (">01</span>", ">02</span>", ">03</span>"):
        assert number in qregion, number
    assert "▸" not in qregion
    assert "bg-neutral-900 rounded-xl p-4 font-mono text-sm space-y-2" not in qregion


def test_round61_copy_exact_and_disjoint(app):
    import app as app_module

    aicom = app_module.PROJECT_DETAILS["aicom"]
    assert aicom["highlights"] == [
        "The subject line writes itself while you code",
        "Drafts arrive formatted for `git commit -m`",
        "Works on the branch you are already on",
    ]
    for highlight in aicom["highlights"]:
        _assert_disjoint_both_ways(
            highlight,
            [
                aicom["problem"],
                aicom["process"],
                aicom["outcome"],
                aicom["why"],
                aicom["constraints"],
            ],
        )
    porla = app_module.PROJECT_DETAILS["porla"]
    assert porla["highlights"] == [
        {
            "text": "Freelancing track: e-commerce, SMM, personal brand, Upwork",
            "side": "incoming",
        },
        {
            "text": "Mentor guidance from experienced practitioners",
            "side": "incoming",
        },
        {
            "text": "Mentors answer questions without opening another dashboard",
            "side": "outgoing",
        },
    ]
    _assert_disjoint_both_ways(
        porla["highlights"][2]["text"],
        [porla["problem"], porla["process"], porla["outcome"], porla["cta_body"]],
    )
    _, porla_section = _slug_focus_html(app, "porla", "porla")
    assert porla["highlights"][2]["text"] in porla_section


def test_round61_highlights_heading_tiers_and_cta_dom_orders(app):
    import app as app_module

    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        tag = re.search(r"(<h2[^>]*>Highlights</h2>)", section).group(1)
        # Round66: highlights are text-2xl on every slug.
        assert "text-2xl" in tag, (slug, tag)
        for other in ("text-3xl", "text-xl"):
            assert other not in tag, (slug, tag)

    expected_orders = {
        "aicom": ["heading", "native", "body", "button"],
        "qblog": ["heading", "body", "native", "button"],
        "xcall": ["heading", "body", "native", "button"],
        "porla": ["heading", "body", "button", "native"],
        "aimerge": ["prompt", "heading", "body", "button"],
    }
    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug, expected_order in expected_orders.items():
        detail = app_module.PROJECT_DETAILS[slug]
        assert detail["cta_order"] == expected_order, slug
        html, _ = _slug_focus_html(app, titles[slug], slug)
        cta = unescape(_cta_segment(html))
        markers = {
            "heading": cta.index(detail["cta"]),
            "body": cta.index(detail["cta_body"]),
            "button": cta.index(detail["cta_button"]["label"]),
        }
        if detail.get("cta_native"):
            markers["native"] = cta.index(
                detail["cta_native"]["text"].replace("{essays}", "13")
            )
        if detail.get("cta_prompt"):
            markers["prompt"] = cta.index(detail["cta_prompt"])
        dom_order = [name for name, _ in sorted(markers.items(), key=lambda kv: kv[1])]
        assert dom_order == expected_order, (slug, dom_order)
        if slug == "xcall":
            # Band side-by-side preserved: button is the band sibling
            # carrying the row-push classes, after the text wrap.
            anchor = re.search(
                r"<a\b([^>]*)>\s*" + re.escape(detail["cta_button"]["label"]),
                cta,
            )
            assert anchor is not None
            assert "sm:ml-auto" in anchor.group(1)
            assert "shrink-0" in anchor.group(1)
            assert "shrink-0" in anchor.group(1)

    # Index and unknown-focus fall back to heading < body < button.
    for html in (
        render_projects(app, _five_real_projects(), essay_count=13),
        render_projects(
            app,
            [make_project(title="unknowntool", image_url=None)],
            focus_project=make_project(title="unknowntool", image_url=None),
            request_path="/projects/unknowntool",
        ),
    ):
        cta = unescape(_cta_segment(html))
        assert (
            cta.index("Have an idea that needs building?")
            < cta.index("I take on freelance builds")
            < cta.index("Start a project")
        )


def test_round61_cta_single_axis_named_dict_and_porla_focus_ring(app):
    import app as app_module

    assert '"cta_placement"' not in (Path(app.root_path) / "app.py").read_text()
    for slug, detail in app_module.PROJECT_DETAILS.items():
        assert "cta_placement" not in detail, slug
    expected_placements = {
        "plain": "stack",
        "terminal": "stack",
        "quote": "stack",
        "band": "band",
        "bubble": "bubble",
    }
    for style, placement in expected_placements.items():
        assert app_module.CTA_STYLE_CLASSES[style]["placement"] == placement, style
    src = (Path(app.root_path) / "app.py").read_text()
    block = src.split("# fmt: off", 1)[1].split("# fmt: on", 1)[0]
    assert max(len(line) for line in block.splitlines()) < 200
    assert not hasattr(app_module, "_CTA_TUPLES")
    # Rendered button classes stay byte-identical to the map values.
    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug, title in titles.items():
        detail = app_module.PROJECT_DETAILS[slug]
        classes = app_module.CTA_STYLE_CLASSES[detail["cta_style"]]
        html, _ = _slug_focus_html(app, title, slug)
        cta = unescape(_cta_segment(html))
        anchor = re.search(
            r"<a\b([^>]*)>\s*"
            + re.escape(detail["cta_button"]["label"])
            + r"\b.*?</a>",
            cta,
            re.S,
        )
        assert anchor is not None, slug
        rendered = re.search(r'class="([^"]*)"', anchor.group(1)).group(1)
        assert rendered == classes["button"], slug
    # Porla native anchor gains the focus-visible ring (round61 fix 6).
    porla_html, _ = _slug_focus_html(app, "porla", "porla")
    cta = unescape(_cta_segment(porla_html))
    native_anchor = re.search(
        r'<a href="https://t\.me/porlabot" class="([^"]*)">@porlabot</a>', cta
    )
    assert native_anchor is not None
    for token in (
        "focus-visible:outline-none",
        "focus-visible:ring-2",
        "focus-visible:ring-gray-900",
        "dark:focus-visible:ring-white",
        "rounded-sm",
    ):
        assert token in native_anchor.group(1), token


def _order_utility_tokens(segment):
    tokens = []
    for class_attr in re.findall(r'class="([^"]*)"', segment):
        tokens.extend(class_attr.split())
    return [
        token for token in tokens if token.startswith("order-") or ":order-" in token
    ]


def test_round62_cta_no_order_utilities_dom_drives_visual(app):
    import app as app_module

    for style, classes in app_module.CTA_STYLE_CLASSES.items():
        for key in ("heading_order", "body_order", "native_order", "button_order"):
            assert key not in classes, (style, key)
        assert _order_utility_tokens(classes["text_wrap"]) == [], style
    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug, title in titles.items():
        detail = app_module.PROJECT_DETAILS[slug]
        html, _ = _slug_focus_html(app, title, slug)
        cta = unescape(_cta_segment(html))
        assert _order_utility_tokens(cta) == [], slug
        markers = {
            "heading": cta.index(detail["cta"]),
            "body": cta.index(detail["cta_body"]),
            "button": cta.index(detail["cta_button"]["label"]),
        }
        if detail.get("cta_native"):
            markers["native"] = cta.index(
                detail["cta_native"]["text"].replace("{essays}", "13")
            )
        if detail.get("cta_prompt"):
            markers["prompt"] = cta.index(detail["cta_prompt"])
        dom_order = [name for name, _ in sorted(markers.items(), key=lambda kv: kv[1])]
        assert dom_order == detail["cta_order"], (slug, dom_order)
    # Band keeps its row-push layout classes (not order utilities).
    xcall_html, _ = _slug_focus_html(app, "xCall", "xcall")
    xcta = unescape(_cta_segment(xcall_html))
    assert "sm:ml-auto" in xcta and "shrink-0" in xcta
    # Index fallback (plain style) also carries no order utilities.
    index_html = render_projects(app, _five_real_projects(), essay_count=13)
    assert _order_utility_tokens(unescape(_cta_segment(index_html))) == []


def test_round62_cta_targets_at_least_44px(app):
    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug, title in titles.items():
        html, _ = _slug_focus_html(app, title, slug)
        cta = unescape(_cta_segment(html))
        for anchor in re.findall(r"<a\b([^>]*)>", cta):
            class_match = re.search(r'class="([^"]*)"', anchor)
            assert class_match is not None, slug
            assert "min-h-11" in class_match.group(1), (slug, anchor)
    # Quote (qblog) text-link CTA gains the 44px floor, keeps underline.
    qblog_html, _ = _slug_focus_html(app, "qblog", "qblog")
    qcta = unescape(_cta_segment(qblog_html))
    assert "inline-flex items-center min-h-11 py-2" in qcta
    assert "underline underline-offset-4" in qcta
    # Porla native link gains the 44px floor, keeps mono underline.
    porla_html, _ = _slug_focus_html(app, "porla", "porla")
    pcta = unescape(_cta_segment(porla_html))
    native_anchor = re.search(
        r'<a href="https://t\.me/porlabot" class="([^"]*)">@porlabot</a>', pcta
    )
    assert native_anchor is not None
    assert "inline-flex items-center min-h-11 py-2" in native_anchor.group(1)
    assert "font-mono" in native_anchor.group(1)
    assert "underline" in native_anchor.group(1)
    # Dialog pill buttons keep their existing min-h-11 floor.
    index_html = render_projects(app, [make_project(title="Alpha")])
    for anchor_id in (
        "project-dialog-github",
        "project-dialog-demo",
        "project-dialog-prev",
        "project-dialog-next",
        "project-dialog-page",
    ):
        anchor = re.search(rf'id="{anchor_id}"[^>]*class="([^"]+)"', index_html, re.S)
        assert anchor is not None, anchor_id
        assert "min-h-11" in anchor.group(1), anchor_id


def test_round62_aicom_copy_exact_and_disjoint():
    import app as app_module

    aicom = app_module.PROJECT_DETAILS["aicom"]
    assert aicom["highlights"][0] == "The subject line writes itself while you code"
    assert aicom["cta_body"] == "Single-purpose CLIs for the work you repeat every day."

    def assert_disjoint(text, sources):
        body = _norm(text)
        for source in sources:
            assert body not in _norm(source), source
            assert _norm(source) not in body, source
            for sentence in re.split(r"(?<=[.!?])\s+", source):
                if sentence.strip():
                    assert _norm(sentence) not in body, sentence
                    assert body not in _norm(sentence), sentence

    assert_disjoint(
        aicom["highlights"][0],
        [aicom["process"], aicom["outcome"], aicom["why"], aicom["constraints"]],
    )
    assert_disjoint(
        aicom["cta_body"],
        [
            aicom["cta"],
            aicom["why"],
            aicom["outcome"],
            aicom["process"],
            aicom["constraints"],
            *aicom["highlights"],
        ],
    )


def test_round62_sec_cta_native_gate_data_driven(app):
    import app as app_module

    assert app_module.CTA_STYLE_CLASSES["plain"]["native_wrap"] == ""
    # Round65: quote gains a native_wrap so the qblog count line renders.
    for style in ("terminal", "band", "bubble", "quote"):
        assert app_module.CTA_STYLE_CLASSES[style]["native_wrap"], style
    source = _macros_source(app)
    region = source.split("{% macro sec_cta", 1)[1].split("{% endmacro %}", 1)[0]
    assert "detail.cta_native and _cta_classes.native_wrap" in region
    assert "_cta_style in ['terminal', 'band', 'bubble']" not in region
    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug in ("aicom", "xcall", "porla", "qblog"):
        detail = app_module.PROJECT_DETAILS[slug]
        html, _ = _slug_focus_html(app, titles[slug], slug)
        rendered = detail["cta_native"]["text"].replace("{essays}", "13")
        assert rendered in unescape(_cta_segment(html)), slug


def test_round62_sec_cta_region_lines_at_most_200(app):
    source = _macros_source(app)
    # Region: sec_cta macro only, by macro start/end markers.
    region = source.split("{% macro sec_cta", 1)[1].split("{% endmacro %}", 1)[0]
    assert region
    assert max(len(line) for line in region.splitlines()) <= 200
    # Helper macros feeding sec_cta share the same budget.
    helpers = source.split("{% macro cta_native_line", 1)[1].split(
        "{% macro link_labels", 1
    )[0]
    assert max(len(line) for line in helpers.splitlines()) <= 200


def test_round62_verify_projects_browser_script_compiles(app):
    script = Path(app.root_path) / "scripts" / "verify_projects_browser.py"
    assert script.is_file()
    compile(script.read_text(), str(script), "exec")


def test_round64_cta_bodies_off_frame_exact_and_disjoint(app):
    import app as app_module

    expected = {
        "aicom": "Single-purpose CLIs for the work you repeat every day.",
        "qblog": "Your words, your domain, published straight from git.",
        "xcall": "Videochat infrastructure you can embed without building WebRTC plumbing.",
        "porla": "Built for teachers tired of chasing homework over email.",
        "aimerge": "MIT-licensed and open source — read every line before you trust it.",
    }
    for slug, body in expected.items():
        detail = app_module.PROJECT_DETAILS[slug]
        assert detail["cta_body"] == body, slug
        # Round64: no slug frames its CTA body with "I build".
        assert not body.startswith("I build"), slug
        _assert_disjoint_both_ways(
            body,
            [detail["cta"], detail["why"], detail["outcome"], detail["process"]]
            + [
                h.get("text", h) if isinstance(h, dict) else h
                for h in detail["highlights"]
            ],
        )
    for title, slug in KNOWN_SLUGS:
        html, _ = _slug_focus_html(app, title, slug)
        assert expected[slug] in unescape(_cta_segment(html)), slug


def test_round64_stack_and_next_sublabels(app):
    stack_sub = (
        '<p class="text-sm text-gray-600 dark:text-gray-400 -mt-1">'
        "The tools underneath.</p>"
    )
    next_sub = (
        '<p class="text-sm text-gray-600 dark:text-gray-400 -mt-1">'
        "Where it goes from here.</p>"
    )
    for title, slug in KNOWN_SLUGS:
        _, section = _slug_focus_html(app, title, slug)
        assert re.search(r">What's next</h2>\s*" + re.escape(next_sub), section), slug
        if slug == "aimerge":
            # aimerge has no Stack section (chips live in the outcome).
            assert ">Stack</h2>" not in section, slug
            assert stack_sub not in section, slug
        else:
            assert re.search(r">Stack</h2>\s*" + re.escape(stack_sub), section), slug
    # Unknown slug: no detail headings, so no sublabels either.
    unknown = make_project(title="UniqueTool", image_url="/static/projects/aicom.webp")
    html = render_projects(
        app,
        [unknown],
        focus_project=unknown,
        request_path="/projects/uniquetool",
    )
    assert stack_sub not in html
    assert next_sub not in html


def test_round64_sec_cta_id_single_anchor_and_rendered_order(app):
    import app as app_module

    source = _macros_source(app)
    assert source.count('id="cta-section"') == 1
    btn_macro = source.split("{% macro cta_button_link", 1)[1].split(
        "{% endmacro %}", 1
    )[0]
    assert btn_macro.count("<a") == 1
    sec_cta = source.split("{% macro sec_cta", 1)[1].split("{% endmacro %}", 1)[0]
    assert sec_cta.count("<a") == 0
    assert sec_cta.count("<h2") == 1
    assert sec_cta.count("{{ body }}") == 1
    # Band sibling exception documented; the macro is still called
    # from the token loop plus the band sibling placement only.
    assert "Band sibling exception" in sec_cta
    assert sec_cta.count("cta_button_link(detail, _cta_classes, _cta_style)") == 2

    for title, slug in KNOWN_SLUGS:
        detail = app_module.PROJECT_DETAILS[slug]
        html, _ = _slug_focus_html(app, title, slug)
        assert html.count('id="cta-section"') == 1, slug
        cta = unescape(_cta_segment(html))
        markers = {
            "heading": cta.index(detail["cta"]),
            "body": cta.index(detail["cta_body"]),
            "button": cta.index(detail["cta_button"]["label"]),
        }
        if detail.get("cta_native"):
            markers["native"] = cta.index(
                detail["cta_native"]["text"].replace("{essays}", "13")
            )
        if detail.get("cta_prompt"):
            markers["prompt"] = cta.index(detail["cta_prompt"])
        dom_order = [name for name, _ in sorted(markers.items(), key=lambda kv: kv[1])]
        assert dom_order == detail["cta_order"], (slug, dom_order)
        expected_anchors = 1 + (
            1 if (detail.get("cta_native") or {}).get("href") else 0
        )
        assert cta.count("<a") == expected_anchors, slug


def test_round64_xcall_faces_unified_and_grooves_to_boundary(app):
    from PIL import Image

    root = Path(app.root_path)
    source = (root / "scripts" / "generate_project_covers.py").read_text()
    region = source.split("def cover_xcall", 1)[1].split("def cover_porla", 1)[0]
    # One eye grammar (round dots, same size) and one mouth grammar
    # (thin arc) for both figures; no filled chord anywhere.
    assert region.count("eye_rx, eye_ry = int(head_r * 0.10), int(head_r * 0.10)") == 1
    assert "td.chord(" not in region
    assert "int(head_r * 0.085)" not in region
    assert (
        region.count("smile_r_x, smile_r_y = int(head_r * 0.30), int(head_r * 0.36)")
        == 1
    )
    # Groove strokes end at the hair ellipse boundary per offset.
    assert "groove_y1 = hair_cy + int(" in region
    assert "math.sqrt(max(0.0, 1.0 - (groove_dx / hair_rx) ** 2))" in region

    def lum(px):
        return 0.299 * px[0] + 0.587 * px[1] + 0.114 * px[2]

    def near(pixel, expected, tol=14):
        return all(abs(g - e) <= tol for g, e in zip(pixel, expected, strict=True))

    def dark_run(img, cx, cy, dx, dy):
        lo = 0
        while lum(img.getpixel((cx + dx * (lo + 1), cy + dy * (lo + 1)))) < 80:
            lo += 1
        hi = 0
        while lum(img.getpixel((cx - dx * (hi + 1), cy - dy * (hi + 1)))) < 80:
            hi += 1
        return lo + hi + 1

    def dark_count(img, box):
        return sum(1 for p in img.crop(box).getdata() if max(p) < 110)

    img = Image.open(root / "static" / "projects" / "xcall.webp").convert("RGB")
    assert img.size == (1600, 1000)
    # Both eyes round and equal-sized at std.
    you_w = dark_run(img, 361, 390, 1, 0)
    you_h = dark_run(img, 361, 390, 0, 1)
    friend_w = dark_run(img, 1120, 416, 1, 0)
    friend_h = dark_run(img, 1120, 416, 0, 1)
    assert abs(you_w - you_h) <= 4, (you_w, you_h)
    assert abs(friend_w - friend_h) <= 4, (friend_w, friend_h)
    assert abs(friend_w - you_w) <= 4, (friend_w, you_w)
    # Symmetric mouth-arc ink is equal at std (same radii/width).
    you_dark = dark_count(img, (361, 439, 481, 499))
    friend_dark = dark_count(img, (1119, 465, 1239, 525))
    assert you_dark > 100, you_dark
    assert abs(friend_dark - you_dark) <= you_dark * 0.1, (you_dark, friend_dark)
    # Outer groove (x=963, boundary global y~565) carries groove ink
    # right up to the hair edge and stops there (tile bg beyond).
    groove_rows = [
        y for y in range(430, 580) if near(img.getpixel((963, y)), (81, 72, 90))
    ]
    assert groove_rows and max(groove_rows) >= 558, groove_rows[-3:]
    assert not near(img.getpixel((963, 575)), (81, 72, 90))
    # Hair between grooves stays pure hair (no slabs); heads/shirts intact.
    assert near(img.getpixel((1023, 500)), (18, 16, 20), tol=24)
    assert near(img.getpixel((421, 403)), (242, 200, 160), tol=12)
    assert near(img.getpixel((1179, 429)), (184, 124, 84), tol=12)
    assert near(img.getpixel((421, 760)), (20, 148, 136), tol=12)
    assert near(img.getpixel((1439, 760)), (30, 58, 138), tol=12)

    # Xs rendition: same face grammar at 448px.
    xs = Image.open(root / "static" / "projects" / "xcall-xs.webp").convert("RGB")
    assert xs.size == (448, 280)
    xs_you = dark_count(xs, (103, 124, 133, 140))
    xs_friend = dark_count(xs, (315, 132, 345, 148))
    assert xs_you > 20 and xs_friend > 20, (xs_you, xs_friend)
    assert min(xs_you, xs_friend) >= max(xs_you, xs_friend) * 0.5, (
        xs_you,
        xs_friend,
    )
    for xy in ((118, 113), (330, 120)):
        assert near(xs.getpixel(xy), (242, 200, 160), tol=32) or near(
            xs.getpixel(xy), (184, 124, 84), tol=32
        ), xy


def test_round64_verify_script_cta_section_and_checks(app):
    script_path = Path(app.root_path) / "scripts" / "verify_projects_browser.py"
    script = script_path.read_text()
    compile(script, str(script_path), "exec")
    # CTA located by id, never by mt-20 class hunting.
    assert "mt-20" not in script
    assert script.count('getElementById("cta-section")') == 3
    # Per-slug DOM + visual order at desktop width.
    assert "expected_cta_order" in script
    assert "EXPECTED_CTA_ORDER" not in script
    assert "for slug in SLUGS:" in script
    assert "cta-visual-order" in script
    assert "cta-dom-order" in script
    # Lightbox: open on click, Escape closes, focus returns.
    assert "lightbox-open" in script
    assert "lightbox-close-focus" in script
    assert 'page.keyboard.press("Escape")' in script
    assert "focus_on_trigger" in script


def test_round65_copy_exact_and_disjoint(app):
    import app as app_module

    porla = app_module.PROJECT_DETAILS["porla"]
    aimerge = app_module.PROJECT_DETAILS["aimerge"]
    # (a) porla CTA body.
    assert (
        porla["cta_body"] == "Built for teachers tired of chasing homework over email."
    )
    _assert_disjoint_both_ways(
        porla["cta_body"],
        [porla["cta"], porla["why"], porla["outcome"], porla["process"]],
    )
    # (b) aimerge highlight 3 (the terminal/editor retry hunk).
    assert aimerge["highlights"] == [
        {
            "label": "@@ proposal 1/3 @@",
            "text": "Your working tree stays exactly as git left it until you decide",
        },
        {
            "label": "@@ proposal 2/3 @@",
            "text": "A repo-wide queue of conflicts clears in one batch pass",
        },
        {
            "label": "@@ proposal 3/3 @@",
            "text": "Wrong answers loop back to the prompt, files untouched",
        },
    ]
    _assert_disjoint_both_ways(
        aimerge["highlights"][2]["text"],
        [aimerge["process"], aimerge["outcome"]],
    )
    app_source = (Path(app.root_path) / "app.py").read_text()
    assert "Bots that run enrollments, lessons, and quizzes" not in app_source
    assert "Retries stay in the terminal, never in your editor" not in app_source
    # Rendered: new copy shows on the slug pages.
    porla_html, _ = _slug_focus_html(app, "porla", "porla")
    assert porla["cta_body"] in unescape(_cta_segment(porla_html))
    _, aimerge_section = _slug_focus_html(app, "aimerge", "aimerge")
    assert aimerge["highlights"][2]["text"] in aimerge_section


def test_round65_cta_heading_scales_rendered(app):
    import app as app_module

    expected = {
        "aicom": "font-serif text-3xl md:text-4xl font-bold tracking-tight text-neutral-100",
        "qblog": "font-serif italic text-2xl font-bold tracking-tight",
        "xcall": "font-serif text-2xl font-bold tracking-tight",
        "porla": "font-serif text-2xl font-bold tracking-tight",
        "aimerge": "font-serif text-2xl font-bold tracking-tight",
    }
    titles = {slug: title for title, slug in KNOWN_SLUGS}
    for slug, expected_class in expected.items():
        detail = app_module.PROJECT_DETAILS[slug]
        style = detail["cta_style"]
        assert app_module.CTA_STYLE_CLASSES[style]["heading"] == expected_class, slug
        html, _ = _slug_focus_html(app, titles[slug], slug)
        heading = re.search(r'<h2 class="([^"]*)">', _cta_segment(html))
        assert heading is not None, slug
        assert heading.group(1) == expected_class, slug
    # Style-level scales (round66): only terminal keeps the peak;
    # quote/band/bubble/plain headings are flat text-2xl.
    assert "text-3xl md:text-4xl" in app_module.CTA_STYLE_CLASSES["terminal"]["heading"]
    for style in ("quote", "band", "bubble", "plain"):
        heading_cls = app_module.CTA_STYLE_CLASSES[style]["heading"]
        assert "text-2xl" in heading_cls, style
        assert "text-3xl" not in heading_cls, style
        assert "md:text-4xl" not in heading_cls, style
    assert app_module.CTA_STYLE_CLASSES["quote"]["heading"] == (
        "font-serif italic text-2xl font-bold tracking-tight"
    )
    assert "md:text-4xl" not in app_module.CTA_STYLE_CLASSES["quote"]["heading"]
    assert app_module.CTA_STYLE_CLASSES["bubble"]["heading"] == (
        "font-serif text-2xl font-bold tracking-tight"
    )


def test_round65_qblog_cta_native_count_and_order(app):
    import app as app_module

    qblog = app_module.PROJECT_DETAILS["qblog"]
    assert qblog["cta_native"] == {"text": "{essays} essays published", "href": None}
    assert qblog["cta_order"] == ["heading", "body", "native", "button"]
    # Other slugs keep their existing orders.
    assert app_module.PROJECT_DETAILS["aicom"]["cta_order"] == [
        "heading",
        "native",
        "body",
        "button",
    ]
    assert app_module.PROJECT_DETAILS["xcall"]["cta_order"] == [
        "heading",
        "body",
        "native",
        "button",
    ]
    assert app_module.PROJECT_DETAILS["porla"]["cta_order"] == [
        "heading",
        "body",
        "button",
        "native",
    ]
    assert app_module.PROJECT_DETAILS["aimerge"]["cta_order"] == [
        "prompt",
        "heading",
        "body",
        "button",
    ]
    # Generic placeholder substitution lives in the sec_cta native branch.
    source = _macros_source(app)
    region = source.split("{% macro sec_cta", 1)[1].split("{% endmacro %}", 1)[0]
    assert "replace('{essays}', essay_count | string)" in region
    assert "detail.cta_native and _cta_classes.native_wrap" in region

    # Rendered with the fixture count (13 via _slug_focus_html).
    html, _ = _slug_focus_html(app, "qblog", "qblog", essay_count=13)
    cta = unescape(_cta_segment(html))
    assert "13 essays published" in cta
    assert "{essays}" not in cta
    assert (
        cta.index(qblog["cta"])
        < cta.index(qblog["cta_body"])
        < cta.index("13 essays published")
        < cta.index(qblog["cta_button"]["label"])
    )
    # Fallback without a live count: token stripped, capitalised line.
    fallback_html, _ = _slug_focus_html(app, "qblog", "qblog", essay_count=None)
    fallback_cta = unescape(_cta_segment(fallback_html))
    assert "<span>Essays published</span>" in fallback_cta
    assert "{essays}" not in fallback_cta
    assert (
        fallback_cta.index(qblog["cta"])
        < fallback_cta.index(qblog["cta_body"])
        < fallback_cta.index("Essays published")
        < fallback_cta.index(qblog["cta_button"]["label"])
    )


def test_round65_sec_cta_region_lines_at_most_120(app):
    source = _macros_source(app)
    region = source.split("{% macro sec_cta", 1)[1].split("{% endmacro %}", 1)[0]
    assert region
    assert max(len(line) for line in region.splitlines()) <= 120


def test_round65_verify_script_extensions(app):
    script_path = Path(app.root_path) / "scripts" / "verify_projects_browser.py"
    script = script_path.read_text()
    compile(script, str(script_path), "exec")
    # (a) Overflow widths across all paths.
    assert "OVERFLOW_WIDTHS = (360, 768, 1024, 1440)" in script
    assert "for width in OVERFLOW_WIDTHS:" in script
    assert "for path in PATHS:" in script
    # (b) Lightbox per real-figure slug; xcall asserts absence.
    assert 'LIGHTBOX_SLUGS = ("aicom", "qblog", "porla", "aimerge")' in script
    assert "for slug in LIGHTBOX_SLUGS:" in script
    assert "lightbox-absent /projects/xcall" in script
    assert 'page.keyboard.press("Escape")' in script
    # (c) Dark pass per slug: zero overflow + dialog/lightbox alts.
    assert 'color_scheme="dark"' in script
    assert "dark-overflow {path}" in script
    assert "dark-dialog-alt {path}" in script
    assert "DARK_DIALOG_ALT_JS" in script
    # (d) Performance budget per slug via performance entries.
    assert "PERF_BUDGET_JS" in script
    assert "perf-budget {path}" in script
    assert "500_000" in script
    assert "transferSize" in script
    # Expected order sourced solely from app.py; no fallback table.
    assert "from app import PROJECT_DETAILS" in script
    assert "sys.path.insert(0, str(Path(__file__).resolve().parent.parent))" in script
    assert '"qblog": ["heading", "body", "native", "button"]' not in script
    assert '"aicom": ["heading", "native", "body", "button"]' not in script


def test_round66_one_dominant_heading_peak_per_slug(app):
    import app as app_module

    def is_peak(cls):
        # Desktop (md:) size >= 30px: md:text-3xl/4xl, or a base
        # text-3xl/4xl with no smaller md override.
        if "md:text-3xl" in cls or "md:text-4xl" in cls:
            return True
        if re.search(r"(?<![\w:-])text-(3xl|4xl)\b", cls):
            return "md:text-2xl" not in cls and "md:text-xl" not in cls
        return False

    expected_peak_text = {
        slug: (
            app_module.PROJECT_DETAILS[slug]["cta"] if slug == "aicom" else "Outcome"
        )
        for _, slug in KNOWN_SLUGS
    }
    for title, slug in KNOWN_SLUGS:
        html, _ = _slug_focus_html(app, title, slug)
        # Scope to the <main> region and drop dialog/lightbox markup:
        # dialog and lightbox titles are excluded from the peak metric.
        main = html.split("<main", 1)[1].split("</main>", 1)[0]
        main = re.sub(r"<dialog.*?</dialog>", "", main, flags=re.S)
        headings = [
            (cls, re.sub(r"\s+", " ", text).strip())
            for cls, text in re.findall(r'<h2 class="([^"]*)"[^>]*>([^<]+)</h2>', main)
        ]
        peaks = [(cls, text) for cls, text in headings if is_peak(cls)]
        assert len(peaks) == 1, (slug, headings)
        assert peaks[0][1] == expected_peak_text[slug], (slug, peaks)

        # Round67: stat values fold into the peak system via
        # per-slug stat_scale. Metric: exactly one element (h2 peak
        # or stat <p>) sits at the slug's maximum desktop size.
        def _size_px(cls):
            m = re.search(r"md:text-\[([0-9.]+)rem\]", cls)
            if m:
                return float(m.group(1)) * 16
            for name, px in (
                ("md:text-4xl", 36),
                ("md:text-3xl", 30),
                ("md:text-2xl", 24),
            ):
                if name in cls:
                    return px
            m = re.search(r"(?<![\w:-])text-(3xl|4xl|2xl)\b", cls)
            return {"text-4xl": 36, "text-3xl": 30, "text-2xl": 24}.get(
                m.group(0) if m else "", 0
            )

        stat_ps = [
            cls
            for cls, _text in re.findall(
                r'<p class="(font-serif [^"]*font-bold)">([^<]+)</p>', main
            )
        ]
        all_sizes = [peaks[0][0]] + stat_ps
        _max = max(_size_px(c) for c in all_sizes)
        _at_max = [c for c in all_sizes if _size_px(c) == _max]
        assert len(_at_max) == 1, (slug, _max, _at_max)
        assert _at_max[0] == peaks[0][0], (slug, _at_max)
        if slug == "aicom":
            assert "text-3xl md:text-4xl" in peaks[0][0], slug
        else:
            assert "text-3xl" in peaks[0][0], slug
            assert "md:text-4xl" not in peaks[0][0], slug


def test_round66_outcome_scale_data_and_cta_heading_strings():
    import app as app_module

    expected_scale = {
        "aicom": "text-2xl",
        "qblog": "text-3xl",
        "xcall": "text-3xl",
        "porla": "text-3xl",
        "aimerge": "text-3xl",
    }
    for slug, scale in expected_scale.items():
        assert app_module.PROJECT_DETAILS[slug]["outcome_scale"] == scale, slug
    headings = {
        style: classes["heading"]
        for style, classes in app_module.CTA_STYLE_CLASSES.items()
    }
    assert headings["terminal"] == (
        "font-serif text-3xl md:text-4xl font-bold tracking-tight text-neutral-100"
    )
    assert headings["quote"] == "font-serif italic text-2xl font-bold tracking-tight"
    assert headings["band"] == "font-serif text-2xl font-bold tracking-tight"
    assert headings["bubble"] == "font-serif text-2xl font-bold tracking-tight"
    assert headings["plain"] == "font-serif text-2xl font-bold tracking-tight"


def test_round66_sec_highlights_no_text_3xl_and_macro_line_lengths(app):
    source = _macros_source(app)
    highlights = source.split("{% macro sec_highlights", 1)[1].split(
        "{% endmacro %}", 1
    )[0]
    assert "text-3xl" not in highlights
    assert "lead" not in highlights.split("\n", 1)[0]
    for macro in ("sec_outcome", "sec_highlights", "sec_cta"):
        region = source.split(f"{{% macro {macro}", 1)[1].split("{% endmacro %}", 1)[0]
        assert region, macro
        assert max(len(line) for line in region.splitlines()) <= 120, macro


def test_round66_verify_script_single_source_and_breadth(app):
    script_path = Path(app.root_path) / "scripts" / "verify_projects_browser.py"
    script = script_path.read_text()
    compile(script, str(script_path), "exec")
    # Single source: import PROJECT_DETAILS from app, exit 2 on failure,
    # and no hand-mirrored fallback order table.
    assert "from app import PROJECT_DETAILS" in script
    assert "single source of truth, no fallback table" in script
    assert "return 2" in script
    assert '"aicom": ["heading", "native", "body", "button"]' not in script
    assert '"qblog": ["heading", "body", "native", "button"]' not in script
    assert '"porla": ["heading", "body", "button", "native"]' not in script
    assert '"aimerge": ["prompt", "heading", "body", "button"]' not in script
    assert "expected_cta_order" in script
    # Breadth: CTA order at 360/768/1280, perf/dark/reduced-motion per slug.
    assert "for width in (360, 768, 1024, 1280, 1440):" in script
    assert 'f"cta-visual-order {path} viewport={width} ' in script
    assert "for slug in SLUGS:" in script
    assert (
        'f"perf-budget {path} viewport=1280 bytes={perf_bytes} budget=500000"' in script
    )
    assert 'f"dark-overflow {path} viewport=1280 "' in script
    assert 'f"dark-dialog-alt {path} alts={alts} n={len(alts)}"' in script
    assert 'f"reduced-motion {path} "' in script
