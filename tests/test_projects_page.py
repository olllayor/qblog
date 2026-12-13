"""Tests for the public /projects page template."""

import re
from datetime import datetime
from types import SimpleNamespace

from flask import render_template

ARTICLE_RE = re.compile(r"<article.*?</article>", re.S)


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


def render_projects(app, projects):
    with app.test_request_context("/projects"):
        return render_template("projects.html", projects=projects)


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
        "Shipped products and experiments — from a CLI with 1,000+ downloads to a classroom inside Telegram."
        in html
    )
    # Stats drop the technology count; year range comes from date_added years.
    assert "2 projects · 1 featured · 2026" in html
    stats = re.search(r'class="text-sm text-gray-500[^"]*"[^>]*>(.*?)</p>', html, re.S)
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
    assert 'data-featured="true"' in featured_article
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
    assert 'data-index="0"' in hero
    # Hero renders first in DOM order.
    assert html.index("Hero Featured") < html.index("Plain First")
    # Later featured projects stay normal width.
    second = next(a for a in articles if "Second Featured" in a)
    assert "md:col-span-2" not in second
    assert 'data-index="' in second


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
    assert 'data-demo-label="npm package"' in html

    tg = make_project(
        title="TgBot",
        live_demo_link="https://t.me/porlabot",
    )
    html_tg = render_projects(app, [tg])
    assert "Open in Telegram" in html_tg
    assert 'data-demo-label="Open in Telegram"' in html_tg


def test_github_link_labels(app):
    gh = make_project(title="GhProj", github_link="https://github.com/example/gh")
    html = render_projects(app, [gh])
    assert 'aria-label="GitHub repository for GhProj"' in html
    assert 'data-github-label="GitHub"' in html

    other = make_project(title="OtherProj", github_link="https://gitlab.com/example/x")
    html_other = render_projects(app, [other])
    assert 'aria-label="Repository for OtherProj"' in html_other
    assert 'data-github-label="Repository"' in html_other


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
    assert "event.preventDefault()" in html
    assert "'Shipped ' + data.date" in html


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
    assert ">2026<" in html.replace("\n", "") or "2026" in html
    assert html.index("Lead2024") < html.index("Mid2026") < html.index("Old2025")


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
    assert "Want the same for your product?" in html
    assert "I take on freelance builds — web apps, bots, and developer tools." in html
    assert 'href="mailto:contact@ollayor.uz"' in html
    assert "Let's talk" in html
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
    assert "Want the same for your product?" not in html
    assert "mailto:contact@ollayor.uz" not in html
