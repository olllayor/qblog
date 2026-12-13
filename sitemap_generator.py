import re
from datetime import datetime

from flask import url_for

from books import BOOK_SECTIONS


def _project_slug(title):
    # Mirror app._project_slug (kept local to avoid a circular import:
    # app imports this module lazily, and this module must stay standalone).
    return re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")


def generate_sitemap(app, articles=None, projects=None):
    """Generate sitemap XML content"""
    pages = [
        {
            "url": url_for("index", _external=True),
            "lastmod": datetime.now().strftime("%Y-%m-%d"),
            "changefreq": "weekly",
            "priority": "1.0",
        },
        {
            "url": url_for("about", _external=True),
            "lastmod": datetime.now().strftime("%Y-%m-%d"),
            "changefreq": "monthly",
            "priority": "0.9",
        },
        {
            "url": url_for("blog", _external=True),
            "lastmod": datetime.now().strftime("%Y-%m-%d"),
            "changefreq": "daily",
            "priority": "0.9",
        },
        {
            "url": url_for("projects", _external=True),
            "lastmod": datetime.now().strftime("%Y-%m-%d"),
            "changefreq": "weekly",
            "priority": "0.8",
        },
        {
            "url": url_for("books", _external=True),
            "lastmod": datetime.now().strftime("%Y-%m-%d"),
            "changefreq": "monthly",
            "priority": "0.7",
        },
        {
            "url": url_for("talks", _external=True),
            "lastmod": datetime.now().strftime("%Y-%m-%d"),
            "changefreq": "monthly",
            "priority": "0.6",
        },
    ]

    if articles:
        for article in articles:
            if article.is_published:
                lastmod = (
                    getattr(article, "date_updated", None) or article.date_published
                )
                pages.append(
                    {
                        "url": url_for("article", slug=article.slug, _external=True),
                        "lastmod": lastmod.strftime("%Y-%m-%d"),
                        "changefreq": "monthly",
                        "priority": "0.7",
                    }
                )

    if projects:
        for project in projects:
            date_added = getattr(project, "date_added", None)
            lastmod = (
                date_added.strftime("%Y-%m-%d")
                if date_added is not None and hasattr(date_added, "strftime")
                else datetime.now().strftime("%Y-%m-%d")
            )
            image_url = getattr(project, "image_url", None)
            image_loc = (
                url_for("static", filename=image_url[8:], _external=True)
                if image_url and image_url.startswith("/static/")
                else None
            )
            pages.append(
                {
                    "url": url_for(
                        "project_detail",
                        slug=_project_slug(getattr(project, "title", "")),
                        _external=True,
                    ),
                    "lastmod": lastmod,
                    "changefreq": "monthly",
                    "priority": "0.7",
                    "image_loc": image_loc,
                }
            )

    return pages


def generate_image_sitemap(app, articles=None):
    """Generate image sitemap for better image SEO"""
    images = []

    static_images = [
        {
            "loc": url_for("static", filename="me.webp", _external=True),
            "title": "Ollayor Maxammadnabiyev - Software Engineer",
            "caption": "Portrait of Ollayor Maxammadnabiyev, Software Engineer",
        },
        {
            "loc": url_for(
                "static", filename="myself-social-optimized.jpg", _external=True
            ),
            "title": "Ollayor Maxammadnabiyev - Social Media Image",
            "caption": "Professional portrait for social media sharing",
        },
    ]

    images.extend(static_images)

    for section in BOOK_SECTIONS:
        for book in section["books"]:
            images.append(
                {
                    "loc": url_for("static", filename=book["cover"], _external=True),
                    "title": f"{book['title']} by {book['author']}",
                    "caption": f"Cover of {book['title']} by {book['author']}",
                    "page_url": url_for("books", _external=True),
                }
            )

    if articles:
        for article in articles:
            if article.is_published:
                first_image = article.get_first_image("")
                if first_image:
                    if not first_image.startswith("http"):
                        # Clean up the path to be relative to static folder
                        clean_path = first_image.lstrip("/")
                        if clean_path.startswith("static/"):
                            clean_path = clean_path[7:]

                        first_image = url_for(
                            "static", filename=clean_path, _external=True
                        )

                    images.append(
                        {
                            "loc": first_image,
                            "title": article.title,
                            "caption": article.get_summary(160),
                            "page_url": url_for(
                                "article", slug=article.slug, _external=True
                            ),
                        }
                    )

    return images
