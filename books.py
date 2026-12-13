"""Books I have read, grouped by section for the public /books page.

Static data on purpose: the list changes rarely, so it lives in code
next to the cover files in static/books/ instead of a database table.
To add a book, drop its cover in static/books/ and append an entry.
"""

BOOK_SECTIONS = [
    {
        "category": "Uzbek Literature",
        "books": [
            {
                "title": "Kecha va Kunduz",
                "author": "Abdulhamid Choʻlpon",
                "cover": "books/kecha-va-kunduz.webp",
            },
            {
                "title": "Mehrobdan chayon",
                "author": "Abdulla Qodiriy",
                "cover": "books/mehrobdan-chayon.webp",
            },
            {
                "title": "Jimjitlik",
                "author": "Said Ahmad",
                "cover": "books/jimjitlik.webp",
            },
            {
                "title": "Anor",
                "author": "Abdulla Qahhor",
                "cover": "books/anor.webp",
            },
        ],
    },
    {
        "category": "Translated Literature",
        "books": [
            {
                "title": "All Quiet on the Western Front",
                "author": "Erich Maria Remarque",
                "cover": "books/all-quiet-on-the-western-front.webp",
            },
            {
                "title": "White Nights",
                "author": "Fyodor Dostoevsky",
                "cover": "books/white-nights.webp",
            },
        ],
    },
]
