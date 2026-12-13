"""Tests for the public /books page and its cover assets."""

from pathlib import Path

from books import BOOK_SECTIONS
from sitemap_generator import generate_image_sitemap, generate_sitemap

EXPECTED_BOOKS = [
    ("Kecha va Kunduz", "Abdulhamid Choʻlpon"),
    ("Mehrobdan chayon", "Abdulla Qodiriy"),
    ("Jimjitlik", "Said Ahmad"),
    ("Anor", "Abdulla Qahhor"),
    ("All Quiet on the Western Front", "Erich Maria Remarque"),
    ("White Nights", "Fyodor Dostoevsky"),
]


def _all_books():
    return [book for section in BOOK_SECTIONS for book in section["books"]]


def test_books_data_matches_reading_list():
    """The page data lists exactly the books read, each with a cover."""
    listed = [(book["title"], book["author"]) for book in _all_books()]
    assert listed == EXPECTED_BOOKS
    assert all(book["cover"].startswith("books/") for book in _all_books())


def test_books_page_renders_titles_authors_and_covers(client):
    resp = client.get("/books")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    for section in BOOK_SECTIONS:
        assert section["category"] in html
    for title, author in EXPECTED_BOOKS:
        assert title in html
        assert author in html
    for book in _all_books():
        assert book["cover"] in html


def test_books_page_is_edge_cacheable_without_vary(client):
    """Public page must not touch the session: no Vary, public Cache-Control."""
    resp = client.get("/books")
    assert resp.status_code == 200
    assert resp.headers.get("Vary") is None
    assert "s-maxage" in (resp.headers.get("Cache-Control") or "")


def test_books_covers_exist_on_disk(app):
    static_dir = Path(app.root_path) / "static"
    for book in _all_books():
        cover_path = static_dir / book["cover"]
        assert cover_path.is_file(), f"Missing cover: {book['cover']}"
        assert cover_path.stat().st_size > 0, f"Empty cover: {book['cover']}"


def test_books_in_sitemaps(app):
    with app.test_request_context("/"):
        pages = generate_sitemap(app, articles=[])
        assert any(p["url"].endswith("/books") for p in pages)

        images = generate_image_sitemap(app, articles=[])
        book_images = [
            img for img in images if img.get("page_url", "").endswith("/books")
        ]
        assert len(book_images) == len(_all_books())
        assert all(img["loc"].endswith(".webp") for img in book_images)


def test_books_link_in_nav(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert 'href="/books"' in resp.get_data(as_text=True)


def test_books_page_has_no_search_or_filters(client):
    """Only 6 books: no search box, filter chips, or result count."""
    resp = client.get("/books")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'id="book-search"' not in html
    assert "filter-chip" not in html
    assert 'id="books-count"' not in html
    assert 'id="books-empty"' not in html
    assert "Showing 6 of 6 books" not in html


def test_books_covers_within_size_budget(app):
    """Page-speed budget: no cover over 100 KB, all covers under 250 KB."""
    static_dir = Path(app.root_path) / "static"
    total = 0
    for book in _all_books():
        size = (static_dir / book["cover"]).stat().st_size
        assert size <= 100_000, f"{book['cover']} is {size} bytes"
        total += size
    assert total <= 250_000, f"Book covers total {total} bytes"


def test_books_page_has_detail_dialog_and_cover_buttons(client):
    """Each cover is a button that opens the detail dialog for that book."""
    resp = client.get("/books")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert "<dialog" in html and 'id="book-dialog"' in html
    assert 'id="book-dialog-prev"' in html
    assert 'id="book-dialog-next"' in html
    assert html.count('class="book-card') == len(_all_books())
    for title, author in EXPECTED_BOOKS:
        assert f'aria-label="View details for {title} by {author}"' in html
