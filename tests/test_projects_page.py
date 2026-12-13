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
    assert "Products, tools, and experiments I've built." in html
    # Distinct trimmed techs: Python, Flask, Redis. One featured project.
    assert "2 projects · 3 technologies · 1 featured" in html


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


def test_more_techs_chip_only_past_three(app):
    many = make_project(
        title="Many Techs",
        technologies=[" Python ", "Flask", " Postgres ", "Docker", "Redis"],
    )
    html = render_projects(app, [many])
    assert "+2 more" in html
    assert 'title="Docker, Redis"' in html

    few = make_project(title="Few Techs", technologies=["Python", "Flask", "Redis"])
    html_few = render_projects(app, [few])
    assert " more" not in html_few.split('id="project-dialog"')[0]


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
    assert "Have a project in mind?" in html
    assert 'href="mailto:contact@ollayor.uz"' in html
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
    assert "Have a project in mind?" not in html
    assert "mailto:contact@ollayor.uz" not in html
