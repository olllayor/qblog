import hashlib
import hmac
import io
import logging
import os
import re
import threading
import time
from datetime import UTC, datetime
from functools import lru_cache, wraps
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
from xml.sax.saxutils import escape as xml_escape

import redis
from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    abort,
    flash,
    has_request_context,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_caching import Cache
from flask_login import (
    LoginManager,
    UserMixin,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash

from articles import Article
from books import BOOK_SECTIONS
from database import close_db, get_database_url, init_db
from icons import render_icon
from images import ImageStore
from projects import Project
from search import get_search_service
from settings import HOMEPAGE_DEFAULTS, get_homepage_settings, save_homepage_settings

load_dotenv()

# Configure logging early so we can see startup messages
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

POSTHOG_API_KEY = os.getenv("POSTHOG_API_KEY")
POSTHOG_HOST = os.getenv("POSTHOG_HOST", "https://us.i.posthog.com")
posthog = None
if POSTHOG_API_KEY:
    # Lazy import: posthog is heavy and only needed when configured.
    from posthog import Posthog

    posthog = Posthog(project_api_key=POSTHOG_API_KEY, host=POSTHOG_HOST)
else:
    logger.info("POSTHOG_API_KEY not set. PostHog analytics disabled.")

SENTRY_DSN = os.getenv("SENTRY_DSN")
if SENTRY_DSN:
    # Lazy import: sentry_sdk costs hundreds of ms on cold starts.
    import sentry_sdk

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        # Add data like request headers and IP for users,
        # see https://docs.sentry.io/platforms/python/data-management/data-collected/ for more info
        send_default_pii=True,
    )
else:
    logger.info("SENTRY_DSN not set. Sentry error tracking disabled.")

app = Flask(__name__)
csrf = CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"

# Flask-Login's default context processor calls _get_user() eagerly on every
# render_template, which reads session['_user_id'] and makes Flask emit
# `Vary: Cookie` on every response. The edge refuses to cache those, so every
# public view paid a cold start. Resolve current_user lazily instead: the
# LocalProxy only touches the session when a template actually reads it.
# Public templates never do (only header.html reads current_user). Note the
# article route short-circuits on is_published before touching current_user,
# so published articles stay session-free; keep that ordering.
from flask_login.utils import _user_context_processor as _fl_user_ctx


def _lazy_user_context_processor():
    return {"current_user": current_user}


app.template_context_processors[None] = [
    p for p in app.template_context_processors[None] if p is not _fl_user_ctx
] + [_lazy_user_context_processor]

_static_hash_cache: dict[str, str] = {}


def get_static_version(filename: str) -> str:
    """Return an MD5 hash query parameter for static assets for cache busting."""
    if not filename:
        return ""
    if not app.debug and filename in _static_hash_cache:
        return _static_hash_cache[filename]
    filepath = Path(app.static_folder or "static") / filename
    if filepath.is_file():
        try:
            h = hashlib.md5(filepath.read_bytes(), usedforsecurity=False).hexdigest()[
                :8
            ]
            if not app.debug:
                _static_hash_cache[filename] = h
            return h
        except OSError:
            pass
    return ""


def versioned_static(filename: str) -> str:
    """Return versioned URL for a static file (e.g. /static/css/tailwind.css?v=abcdef12)."""
    if has_request_context():
        url = url_for("static", filename=filename)
    else:
        url = f"/static/{filename}"
    v = get_static_version(filename)
    return f"{url}?v={v}" if v else url


static_versioned = versioned_static

HERO_SLOT_PX = 896
CARD_SLOT_PX = 448
COVER_DISPLAY_PX = 672

# Per-style CTA class literals, single-sourced here so the template
# keeps only layout-order conditionals. Values are the exact rendered
# classes each style used before the move; "plain" is the default.
CTA_STYLE_CLASSES = {
    "plain": {
        "wrap": "",
        "heading": "font-serif text-3xl md:text-4xl font-bold tracking-tight",
        "body": "text-gray-600 dark:text-gray-400 mt-3 max-w-xl leading-relaxed",
        "native_wrap": "",
        "native": "",
        "button": (
            "inline-flex items-center gap-2 mt-6 rounded-full "
            "border border-gray-300 dark:border-white/20 bg-transparent "
            "text-gray-900 dark:text-white px-5 py-2.5 text-sm "
            "font-medium transition-transform duration-200 hover:opacity-90 "
            "active:scale-95 focus-visible:outline-none "
            "focus-visible:ring-2 focus-visible:ring-gray-900 "
            "dark:focus-visible:ring-white "
            "focus-visible:ring-offset-2 "
            "focus-visible:ring-offset-white "
            "dark:focus-visible:ring-offset-black"
        ),
        "outer": "",
        "text_wrap": "flex flex-col order-1",
        "heading_order": "order-1",
        "body_order": "order-2",
        "native_order": "order-3",
        "button_order": "order-2",
    },
    "terminal": {
        "wrap": "bg-neutral-900 dark:bg-neutral-900 rounded-2xl p-6 text-left",
        "heading": (
            "font-serif text-3xl md:text-4xl font-bold tracking-tight text-neutral-100"
        ),
        "body": "text-neutral-400 mt-3 max-w-xl leading-relaxed",
        "native_wrap": "font-mono text-sm text-emerald-400 mt-3",
        "native": "",
        "button": (
            "inline-flex items-center gap-2 rounded-md font-mono bg-white "
            "text-neutral-900 hover:bg-neutral-200 "
            "focus-visible:ring-white focus-visible:ring-offset-neutral-900 "
            "px-5 py-2.5 text-sm font-medium transition-transform "
            "duration-200 active:scale-95 focus-visible:outline-none "
            "focus-visible:ring-2 focus-visible:ring-offset-2"
        ),
        "outer": "",
        "text_wrap": "flex flex-col order-1",
        "heading_order": "order-1",
        "body_order": "order-2",
        "native_order": "order-3",
        "button_order": "order-2 mt-6",
    },
    "quote": {
        "wrap": "text-center",
        "heading": ("font-serif italic text-3xl md:text-4xl font-bold tracking-tight"),
        "body": (
            "text-gray-600 dark:text-gray-400 mt-3 max-w-md mx-auto leading-relaxed"
        ),
        "native_wrap": "",
        "native": "",
        "button": (
            "inline-flex items-center gap-2 mt-6 text-sm font-medium "
            "text-gray-900 dark:text-white underline underline-offset-4 "
            "hover:opacity-90 transition-opacity "
            "focus-visible:outline-none focus-visible:ring-2 "
            "focus-visible:ring-gray-900 dark:focus-visible:ring-white "
            "focus-visible:ring-offset-2 "
            "focus-visible:ring-offset-white "
            "dark:focus-visible:ring-offset-black rounded-sm"
        ),
        "outer": "items-center",
        "text_wrap": "flex flex-col items-center order-1",
        "heading_order": "order-1",
        "body_order": "order-2",
        "native_order": "order-3",
        "button_order": "order-2",
    },
    "band": {
        "wrap": (
            "p-6 rounded-2xl flex flex-col sm:flex-row items-start "
            "sm:items-center gap-6"
        ),
        "heading": "font-serif text-3xl md:text-4xl font-bold tracking-tight",
        "body": "text-gray-600 dark:text-gray-400 mt-3 max-w-xl leading-relaxed",
        "native_wrap": "mt-3",
        "native": (
            "inline-flex font-mono text-xs px-2 py-1 rounded-md "
            "border border-gray-300/60 dark:border-white/10 "
            "bg-white/60 dark:bg-white/10 text-gray-700 dark:text-gray-200"
        ),
        "button": (
            "inline-flex items-center gap-2 rounded-full bg-gray-900 "
            "text-white dark:bg-white dark:text-black px-5 py-2.5 text-sm "
            "font-medium transition-transform duration-200 hover:opacity-90 "
            "active:scale-95 focus-visible:outline-none "
            "focus-visible:ring-2 focus-visible:ring-gray-900 "
            "dark:focus-visible:ring-white "
            "focus-visible:ring-offset-2 "
            "focus-visible:ring-offset-white "
            "dark:focus-visible:ring-offset-black sm:ml-auto shrink-0"
        ),
        "outer": "",
        "text_wrap": "flex flex-col order-1",
        "heading_order": "order-1",
        "body_order": "order-2",
        "native_order": "order-3",
        "button_order": "order-last",
    },
    "bubble": {
        "wrap": "",
        "heading": "font-serif text-3xl md:text-4xl font-bold tracking-tight",
        "body": "text-gray-600 dark:text-gray-400 mt-3 max-w-xl leading-relaxed",
        "native_wrap": "mt-3",
        "native": "font-mono text-sm underline",
        "button": (
            "inline-flex items-center gap-2 mt-6 rounded-full bg-gray-900 "
            "text-white dark:bg-white dark:text-black px-5 py-2.5 text-sm "
            "font-medium transition-transform duration-200 hover:opacity-90 "
            "active:scale-95 focus-visible:outline-none "
            "focus-visible:ring-2 focus-visible:ring-gray-900 "
            "dark:focus-visible:ring-white "
            "focus-visible:ring-offset-2 "
            "focus-visible:ring-offset-white "
            "dark:focus-visible:ring-offset-black"
        ),
        "outer": "",
        "text_wrap": (
            "bg-sky-100 dark:bg-sky-900/40 rounded-2xl p-6 max-w-[85%] "
            "mr-auto flex flex-col order-1"
        ),
        "heading_order": "order-1",
        "body_order": "order-2",
        "native_order": "order-3",
        "button_order": "order-2",
    },
}

# Per-slug detail copy for /projects cards and the dialog. The qblog
# evidence line needs the live essay count, so this holds the fallback
# text; templates/projects.html swaps in the count-aware line when
# essay_count is available.
# Layout axes are independent by design: figure_variant selects figure presentation, real_width is the single display-width source for style+sizes.
PROJECT_DETAILS = {
    "aicom": {
        "tagline": "aicom — automated commit messages",
        "claim": "Commit messages without thinking about them.",
        "why": "For developers who commit many times a day and keep breaking flow to write messages.",
        "problem": "Hand-writing a conventional commit message is a context switch at the worst moment — right before you ship. The diff is right there, but turning it into an accurate message takes longer than the commit itself.",
        "process": "aicom reads the staged diff, sends it to a model, and prints a conventional message ready to commit on Enter.",
        "next": "Broader diff awareness and message-template styles.",
        "outcome": (
            "Commits land with a consistent message, even on a Friday-afternoon diff."
        ),
        "stats": [
            {"value": "2,300+", "label": "downloads on npm"},
        ],
        "highlights": [
            "Runs entirely in your terminal",
            "One global npm install puts aicom on your PATH.",
            "A free API key is the only setup there is",
        ],
        "real_width": COVER_DISPLAY_PX,
        "highlights_style": "rows",
        "outcome_style": "band",
        "accent": "#34d399",
        "figure_variant": "standard",
        "cta": "Ship your next commit without the stall.",
        "cta_style": "terminal",
        "cta_body": "Commits that explain themselves, without opening an editor.",
        "cta_native": {"text": "$ npm install -g aicom", "href": None},
        "cta_button": {
            "label": "Discuss a tool build",
            "href": "mailto:contact@ollayor.uz",
        },
        "real_caption": "aicom, real terminal run",
        "real_alt": "aicom terminal committing feat(greet): add greet function",
        "transcript": [
            "$ git add greet.py",
            "$ aicom",
            "feat(greet): add greet function",
            "[main (root-commit) 6a32d46] feat(greet): add greet function",
            "1 file changed, 2 insertions(+)",
            "create mode 100644 greet.py",
        ],
        "cover_alt": "Diagram of a staged diff becoming a conventional commit message",
        "order": [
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
        "constraints": (
            "Only the staged diff is sent to the model. "
            "Model choice caps message quality."
        ),
        "learnings": "Message quality lives or dies on diff size — huge diffs need scoping before they need a better prompt.",
        "evidence": "2,300+ downloads on npm",
    },
    "qblog": {
        "tagline": "qblog — blog & projects",
        "claim": "This website — blog, projects, and notes in one place.",
        "why": "For readers who want short technical notes that load quietly and read cleanly.",
        "problem": "Common blogging platforms bury writing under dashboards, plugins, and trackers. I wanted posts to load fast and stay readable for years.",
        "process": "Flask serves essays from PostgreSQL with full-text search, Redis caches hot pages, and everything ships through Vercel's edge. No CMS admin to maintain, no plugin updates to babysit.",
        "highlights": [
            "Project deep-dives next to the essays",
            "Self-hosted subsetted fonts and dark mode",
            "RSS feed and sitemap generated from the same data",
        ],
        "next": "More essays; the template keeps getting out of the way.",
        # The live essay count (_qblog_evidence) stays in the stat tile
        # and the dialog evidence line; the outcome is this sentence.
        "outcome": "The blog looks the same on a phone in Tashkent as on a desktop — no app, no account.",
        "stats": [
            {"value": "{essays}", "label": "essays published"},
        ],
        "real_width": COVER_DISPLAY_PX,
        "highlights_style": "rows",
        "outcome_style": "band",
        "accent": "#f59e0b",
        "figure_variant": "standard",
        "closing": "New essays land here first.",
        "cta": "Essays first, platform second.",
        "cta_style": "quote",
        "cta_body": "I build publishing sites where the essay is the whole page — nothing else competes for attention.",
        "cta_button": {"label": "Read the essays", "href": "/blog"},
        "real_caption": "ollayor.uz blog — essay index",
        "learnings_style": "quote",
        "real_alt": "ollayor.uz blog index: 01 aicom (i hate writing commit messages, so i automated them), 02 Payment Systems: the simple map and the messy details, with dates",
        "transcript": [
            "01  aicom (i hate writing commit messages, so i automated them) — Oct 24, 2025 · 2 min read",
            "02  Payment Systems: the simple map and the messy details (so you don't learn them the hard way) — Sep 24, 2025 · 4 min read",
        ],
        "cover_alt": "Illustration of the ollayor.uz blog homepage with essay list",
        "order": [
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
        "constraints": "No comments or accounts by design — the surface stays small.",
        "learnings": "The boring stack wins: fewer moving parts meant everything stayed maintainable while everything around it changed.",
        "run": [
            "$ git clone https://github.com/olllayor/qblog",
            "$ uv run python app.py",
            "→ running on http://localhost:4200",
        ],
        "evidence": "Essays published so far",
    },
    "xcall": {
        "tagline": "xCall — instant random video chat",
        "claim": "A random stranger, an instant video call.",
        "why": "For a quick face-to-face conversation with a stranger, with no account and no install.",
        "problem": "WebRTC demos usually mean testing yourself in two tabs. Real random pairing hits NAT problems fast — most restrictive networks need a TURN server or the call never connects.",
        "process": "Signaling runs on Cloudflare Workers over WebSockets while media stays peer-to-peer. STUN/TURN handling covers restrictive networks.",
        "highlights": [
            "Your preview shows before anyone joins",
            "Next swaps strangers while the tab stays open",
            "Mic and camera toggles stay visible during the call",
        ],
        "highlights_style": "checks",
        "next": "Turn controls and simple moderation.",
        "outcome": "Two people, one tab each, talking.",
        "process_steps": [
            "Open xcall.ollayor.uz in your browser",
            "Allow camera and microphone",
            "Press Start to pair with a stranger",
        ],
        "accent": "#2dd4bf",
        "outcome_style": "quote",
        "closing": "Your next stranger is one click away.",
        "cta": "Bring strangers face to face in your product.",
        "cta_style": "band",
        "cta_body": "Videochat infrastructure you can embed without building WebRTC plumbing.",
        "cta_native": {"text": "xcall.ollayor.uz", "href": None},
        "cta_button": {
            "label": "Try the live demo",
            "href": "https://xcall.ollayor.uz",
            "external": True,
        },
        "cover_alt": "Illustration of an xCall call screen with two participant tiles labelled YOU and STRANGER and Next and Stop controls",
        "real_note": "No screenshot: calls need two people.",
        "order": [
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
        "constraints": (
            "Browsers require HTTPS and media permissions before any call. "
            "Symmetric NAT networks still need working TURN credentials or "
            "the connection fails."
        ),
        "learnings": "Most bugs were connection-state bugs, not media bugs — reconnection and ICE restart matter more than video quality.",
        "run": [
            "$ open https://xcall.ollayor.uz",
            "→ Allow camera, then press Start",
            "Stranger connected",
        ],
        "evidence": "Live at xcall.ollayor.uz",
    },
    "porla": {
        "tagline": "porla — classroom bot for Telegram",
        "claim": "A classroom that runs inside Telegram.",
        "why": "For freelancing students who already live in Telegram every day.",
        "problem": "Course platforms ask students to juggle another app, another login, and another notification stream. Attendance and homework feedback fall through the cracks between them.",
        "process": "Lessons, quizzes, and progress live inside the Telegram chat itself. Students tap through inline buttons, while mentors get progress and webinar tooling in the same flow.",
        "highlights": [
            {
                "text": "Freelancing track: e-commerce, SMM, personal brand, Upwork",
                "side": "incoming",
            },
            {
                "text": "Mentor guidance from experienced practitioners",
                "side": "incoming",
            },
            {
                "text": "Progress you check without leaving the thread",
                "side": "outgoing",
            },
        ],
        "real_width": 448,
        "next": "Richer lesson formats without leaving chat.",
        "outcome": (
            "Teachers see results the moment a quiz ends — nothing to export or forward."
        ),
        "highlights_style": "bubbles",
        "outcome_style": "bubble",
        "accent": "#38bdf8",
        "figure_variant": "framed",
        "closing": "Homework happens in the thread now.",
        "cta": "Lessons that live where students already are.",
        "cta_style": "bubble",
        "cta_body": "I build Telegram bots that teach, quiz, and track — one thread, no new app.",
        "cta_native": {"text": "@porlabot", "href": "https://t.me/porlabot"},
        "cta_button": {
            "label": "Open the bot",
            "href": "https://t.me/porlabot",
            "external": True,
        },
        "real_caption": (
            "Porla bot welcome message (Uzbek): 'Welcome to Porla "
            "freelancing courses — press Start to begin.' (whitespace trimmed)"
        ),
        "real_alt": "Porla bot welcome message in Uzbek (freelancing courses welcome, press Start to begin) with green Start button",
        "cover_alt": "Illustration of a phone showing a Telegram classroom chat with a Start button",
        "order": [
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
        "constraints": (
            "The Telegram Bots API limits message formats and send rates. "
            "Rich media and offline access are out of scope inside a chat."
        ),
        "learnings": "Attendance stops depending on a second app students forget to open.",
        "run": [
            "$ open https://t.me/porlabot",
            "> /start",
            "Welcome! Your classroom in Telegram.",
        ],
        "evidence": "Live bot on Telegram",
        "transcript_en": [
            "Welcome to Porla freelancing courses!",
            "This bot helps you learn the skills you need to grow your freelancing practice:",
            "• Courses on trade, e-commerce, SMM, personal branding, and Upwork",
            "• Support and guidance from experienced mentors",
            "• A dedicated platform for supporting women",
            "Press “Start” to begin!",
        ],
    },
    "aimerge": {
        "tagline": "aimerge — AI merge-conflict fixes",
        "claim": "Merge conflicts, resolved by proposal.",
        "why": "For developers maintaining long-lived feature branches with frequent conflicts.",
        "problem": "Merge conflicts demand holding two versions of a file in your head while the rest of your day waits. Resolving them by hand is slow, and under time pressure it is where mistakes creep in.",
        "process": "aimerge extracts each conflict hunk, sends both sides to Gemini, and proposes the merged line in the terminal.",
        "highlights": [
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
                "text": "Your Gemini key stays in the environment, never in the repo",
            },
        ],
        "next": "More conflict shapes and safer auto-apply rules.",
        "outcome": (
            "Review cycles shrink from marker-editing sessions to a single "
            "approval prompt."
        ),
        "real_width": 640,
        "highlights_style": "hunks",
        "outcome_style": "terminal",
        "accent": "#a78bfa",
        "figure_variant": "breakout",
        "cta": "Let the tool propose, you dispose.",
        "cta_style": "plain",
        "cta_prompt": "$ ship branches without fighting markers",
        "cta_body": "MIT-licensed and open source — read every line before you trust it.",
        "cta_button": {
            "label": "Star on GitHub",
            "href": "https://github.com/olllayor/aimerge",
            "external": True,
        },
        "real_caption": "Example terminal transcript: conflict proposed and resolved (path shortened)",
        "real_alt": "Example terminal transcript showing a merge conflict, AI proposal applied, and processing completed; local path shortened",
        "cover_alt": "Illustration of a split diff view merging two branches with a proposed resolution",
        "order": [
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
        "constraints": (
            "Conflicts spanning renames or binary files do not reduce to "
            "text hunks. Those still need a human, and the tool should say "
            "so instead of guessing."
        ),
        "learnings": "Most conflicts are one line long; the tool earns its keep on the three-line ones.",
        "run": [
            "$ git merge feature-branch",
            "$ aimerge",
            "INFO: Conflict processing completed.",
            "# unattended: aimerge --auto",
        ],
        "transcript": [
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
        ],
        "evidence": "Open source on GitHub",
    },
}


@app.context_processor
def inject_globals():
    return {
        "now_year": datetime.now(UTC).year,
        "site_url": os.environ.get("SITE_URL", "https://ollayor.uz").rstrip("/"),
        "versioned_static": versioned_static,
        "static_versioned": static_versioned,
        "icon": render_icon,
        "render_icon": render_icon,
        "project_details": PROJECT_DETAILS,
        "cta_styles": CTA_STYLE_CLASSES,
        "hero_slot_px": HERO_SLOT_PX,
        "card_slot_px": CARD_SLOT_PX,
        "cover_display_px": COVER_DISPLAY_PX,
    }


app.jinja_env.filters["versioned_static"] = versioned_static
app.jinja_env.filters["static_versioned"] = static_versioned
app.jinja_env.filters["icon"] = render_icon
app.jinja_env.globals["versioned_static"] = versioned_static
app.jinja_env.globals["static_versioned"] = static_versioned
app.jinja_env.globals["icon"] = render_icon
app.jinja_env.globals["render_icon"] = render_icon
app.jinja_env.filters["render_icon"] = render_icon


TWITTER_IMAGE_HOSTS = {"pbs.twimg.com"}


@app.template_filter("image_thumb")
def image_thumb(url, size="thumb"):
    """Request a smaller rendition for known CDN hosts (currently just Twitter's
    `name=` sizing param); other hosts are returned unchanged since we don't
    control their resizing API."""
    if not url:
        return url
    parsed = urlparse(url)
    if parsed.netloc not in TWITTER_IMAGE_HOSTS:
        return url
    query = parse_qs(parsed.query)
    query["name"] = [size]
    new_query = urlencode(query, doseq=True)
    return urlunparse(parsed._replace(query=new_query))


def _project_slug(title):
    """URL slug for a project title: lowercase, non-alphanumerics become '-'."""
    return re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")


@app.template_filter("slugify")
def slugify(title):
    return _project_slug(title)


@app.template_filter("detail_claim")
def detail_claim(details, description):
    """Claim copy, suppressed when the description already starts with it."""
    claim = (details or {}).get("claim", "") if isinstance(details, dict) else ""
    if claim and (description or "").startswith(claim):
        return ""
    return claim


@app.template_filter("detail_evidence")
def detail_evidence(details, description):
    """Evidence copy, suppressed when its core already appears in the description.

    ``details`` may be a detail dict or a precomputed evidence string
    (the qblog count-aware line).
    """
    raw = details.get("evidence", "") if isinstance(details, dict) else (details or "")
    core = raw.replace("+", "").split(" on ")[0].strip().lower()
    if core and core in (description or "").lower():
        return ""
    return raw


@app.template_filter("sentence_truncate")
def sentence_truncate(text, limit=160):
    """Truncate at a sentence boundary within ``limit`` chars, never mid-word."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if "." in cut:
        return cut[: cut.rfind(".") + 1].strip()
    return cut.rsplit(" ", 1)[0].strip() if " " in cut else cut.strip()


@app.template_filter("cover_url")
def cover_url(image_url, suffix=""):
    """Versioned URL for a local project cover, with an optional variant suffix.

    ``/static/projects/<name>.webp`` becomes
    ``static_versioned("projects/<name><suffix>.webp")``; every other value
    (external URLs, missing covers, non-webp paths) passes through unchanged.
    """
    if (
        image_url
        and str(image_url).startswith("/static/projects/")
        and str(image_url).endswith(".webp")
    ):
        name = Path(str(image_url)).name[: -len(".webp")]
        return static_versioned(f"projects/{name}{suffix}.webp")
    return image_url


def _webp_dims(path):
    """(width, height) from the WebP header, or None. No PIL at runtime."""
    resolved_path = str(Path(path).resolve())
    try:
        stat = Path(resolved_path).stat()
    except OSError:
        return None
    return _webp_dims_cached(resolved_path, stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=None)  # noqa: UP033
def _webp_dims_cached(resolved_path, mtime_ns, size):
    try:
        with open(resolved_path, "rb") as f:
            data = f.read(32)
    except OSError:
        return None
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    kind = data[12:16]
    if kind == b"VP8X" and len(data) >= 30:
        width = int.from_bytes(data[24:27], "little") + 1
        height = int.from_bytes(data[27:30], "little") + 1
        return width, height
    if kind == b"VP8L" and len(data) >= 25:
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if kind == b"VP8 " and len(data) >= 30:
        width = int.from_bytes(data[26:28], "little") & 0x3FFF
        height = int.from_bytes(data[28:30], "little") & 0x3FFF
        return width, height
    return None


@app.template_filter("cover_srcset")
def cover_srcset(image_url, kind="std"):
    """Srcset for a local project cover, or '' for non-local covers.

    ``kind="std"`` returns the xs/sm/md/std ladder; ``kind="hero"`` returns
    the hero-md/hero pair. Widths are derived by parsing each variant
    file; a variant that cannot be parsed is omitted. When the std file
    cannot be parsed, returns ''. Every candidate is cache-busted via
    ``static_versioned``.
    """
    if (
        not image_url
        or not str(image_url).startswith("/static/projects/")
        or not str(image_url).endswith(".webp")
    ):
        return ""
    name = Path(str(image_url)).name[: -len(".webp")]
    static_dir = Path(app.static_folder or "static") / "projects"
    if _webp_dims(static_dir / f"{name}.webp") is None:
        return ""
    variants = ["-hero-md", "-hero"] if kind == "hero" else ["-xs", "-sm", "-md", ""]
    candidates = []
    for suffix in variants:
        dims = _webp_dims(static_dir / f"{name}{suffix}.webp")
        if dims is None:
            continue
        candidates.append(
            f"{static_versioned(f'projects/{name}{suffix}.webp')} {dims[0]}w"
        )
    return ", ".join(candidates)


@app.template_filter("image_dims")
def image_dims(image_url):
    """True (width, height) of a local project cover file, or (0, 0).

    Accepts plain ``/static/projects/<name>.webp`` paths and absolute or
    versioned URLs containing that path (query string ignored). Non-local
    URLs, missing files, and unparseable files yield (0, 0).
    """
    if not image_url or "/static/projects/" not in str(image_url):
        return (0, 0)
    rel = str(image_url).split("/static/projects/", 1)[1]
    rel = rel.split("?", 1)[0].split("#", 1)[0]
    if not rel.endswith(".webp"):
        return (0, 0)
    name = Path(rel).name
    if not name:
        return (0, 0)
    static_dir = Path(app.static_folder or "static") / "projects"
    dims = _webp_dims(static_dir / name)
    return dims if dims else (0, 0)


@app.template_filter("real_image")
def real_image(slug):
    """Src/srcset/sizes/dims for ``{slug}-real.webp`` (+ sized variants).

    Candidates (-xs/-sm/-md/std) dedupe by parsed width and sort by
    width. Returns {} when the std file is missing.
    """
    if not slug or not re.fullmatch(r"[a-z0-9-]+", str(slug)):
        return {}
    static_dir = Path(app.static_folder or "static") / "projects"
    std_path = static_dir / f"{slug}-real.webp"
    std_dims = _webp_dims(std_path) if std_path.is_file() else None
    if std_dims is None:
        return {}
    by_width = {}
    for suffix in ("-real-xs.webp", "-real-sm.webp", "-real-md.webp", "-real.webp"):
        url_name = f"{slug}{suffix}"
        path = static_dir / url_name
        if not path.is_file():
            continue
        dims = _webp_dims(path)
        if dims is None or dims[0] in by_width:
            continue
        by_width[dims[0]] = f"{static_versioned(f'projects/{url_name}')} {dims[0]}w"
    candidates = [by_width[w] for w in sorted(by_width)]
    detail = PROJECT_DETAILS.get(slug) or {}
    figure_variant = detail.get("figure_variant", "standard")
    if figure_variant not in {"breakout", "framed", "standard"}:
        figure_variant = "standard"
    real_width = detail.get("real_width", COVER_DISPLAY_PX)
    sizes = f"(max-width: 767px) 100vw, {real_width}px"
    return {
        "src": static_versioned(f"projects/{slug}-real.webp"),
        "srcset": ", ".join(candidates),
        "sizes": sizes,
        "width": std_dims[0],
        "height": std_dims[1],
        # Single display-width source for figure style + sizes above;
        # "width" stays the native pixel width for the img attributes.
        "display_width": real_width,
        "figure_variant": figure_variant,
    }


@app.template_filter("has_hero_variant")
def has_hero_variant(image_url):
    """True only for local project covers whose ``-hero.webp`` file exists."""
    if not image_url or not str(image_url).startswith("/static/projects/"):
        return False
    base = Path(str(image_url)).name
    stem = base[: -len(".webp")] if base.endswith(".webp") else Path(base).stem
    if not stem:
        return False
    static_dir = Path(app.static_folder or "static")
    return (static_dir / "projects" / f"{stem}-hero.webp").is_file()


# Simple User class for Flask-Login
class User(UserMixin):
    def __init__(self, id):
        self.id = id


@login_manager.user_loader
def load_user(user_id):
    if user_id == ADMIN_USERNAME:
        return User(user_id)
    return None


BLOG_ARTICLES_PER_PAGE = 6


# Configure caching with fallback
def setup_cache():
    # Disable cache in development environment
    if os.getenv("FLASK_ENV") == "development" or os.getenv("FLASK_DEBUG") == "1":
        logger.info("Development mode detected. Caching disabled (NullCache).")
        app.config["CACHE_TYPE"] = "NullCache"
        return Cache(app)

    redis_url = os.getenv("REDIS_URL")

    # Try to use Redis if available
    if redis_url:
        try:
            # Test Redis connection
            redis_client = redis.from_url(redis_url)
            redis_client.ping()

            app.config["CACHE_TYPE"] = "RedisCache"
            app.config["CACHE_REDIS_URL"] = redis_url
            app.config["CACHE_DEFAULT_TIMEOUT"] = 300
            logger.info("Using Redis cache")

        except redis.RedisError as e:
            logger.warning(f"Redis connection failed: {e}. Falling back to SimpleCache")
            app.config["CACHE_TYPE"] = "SimpleCache"
            app.config["CACHE_DEFAULT_TIMEOUT"] = 300
    else:
        logger.info("No Redis URL provided. Using SimpleCache")
        app.config["CACHE_TYPE"] = "SimpleCache"
        app.config["CACHE_DEFAULT_TIMEOUT"] = 360

    return Cache(app)


# Initialize cache with error handling
cache = setup_cache()


# Cache decorator with error handling
def safe_cached(timeout=360, **kwargs):
    def decorator(f):
        # Build the cached view once at decoration time, not per request.
        cached_func = cache.cached(timeout=timeout, **kwargs)(f)

        @wraps(f)
        def wrapper(*args, **kwargs_inner):
            try:
                return cached_func(*args, **kwargs_inner)
            except (redis.ConnectionError, redis.TimeoutError) as e:
                logger.warning(
                    f"Cache error for {f.__name__}: {e}. Executing function without cache."
                )
                # Execute function without cache if Redis fails
                return f(*args, **kwargs_inner)

        return wrapper

    return decorator


# Cache key management functions
def get_cache_key(view_name, **kwargs):
    """Generate cache key for a given view function that matches Flask-Caching format."""
    if view_name == "index":
        return "view//"
    if view_name == "projects":
        return "view//projects"
    if view_name == "project_detail" and "slug" in kwargs:
        return f"view//projects/{kwargs['slug']}"
    if view_name == "blog":
        return "view//blog"
    if view_name == "article" and "slug" in kwargs:
        return f"view//blog/{kwargs['slug']}"
    if kwargs:
        params = "&".join([f"{k}={v}" for k, v in sorted(kwargs.items())])
        return f"view//{view_name}?{params}"
    return f"view//{view_name}"


def invalidate_view_cache(view_name, **kwargs):
    """Safely invalidate cache for a specific view."""
    try:
        cache_key = get_cache_key(view_name, **kwargs)
        cache.delete(cache_key)
        logger.info(f"Cache invalidated for {view_name} with key: {cache_key}")
        if view_name == "article" and "slug" in kwargs:
            cache.delete(f"article_content_{kwargs['slug']}")
    except Exception as e:
        logger.warning(f"Failed to invalidate cache for {view_name}: {e}")


def invalidate_multiple_caches(*view_specs):
    """Invalidate multiple view caches"""
    for view_spec in view_specs:
        if isinstance(view_spec, str):
            invalidate_view_cache(view_spec)
        elif isinstance(view_spec, tuple):
            view_name, kwargs = view_spec
            invalidate_view_cache(view_name, **kwargs)
        else:
            logger.warning(f"Invalid view spec: {view_spec}")


def edge_cache(response, s_maxage, swr=86400):
    """Let Vercel's edge serve this response without running Python.

    Warm function instances still benefit from safe_cached; this covers the
    far more common case of a cold edge request. Only for public, logged-out
    content (no sessions, flashes, or per-user data).
    """
    response.headers["Cache-Control"] = (
        f"public, max-age={s_maxage}, s-maxage={s_maxage}, stale-while-revalidate={swr}"
    )
    return response


def _client_ip():
    """Best-effort client IP: first entry of X-Forwarded-For on Vercel."""
    xff = request.environ.get("HTTP_X_FORWARDED_FOR", "")
    if xff:
        return xff.split(",")[0].strip() or "unknown"
    return request.environ.get("REMOTE_ADDR", "unknown")


_IMG_TAG_RE = re.compile(r"<img\b[^>]*>", re.IGNORECASE)


def lazy_content_images(html):
    """Mark article content images for lazy load, except the first one.

    Idempotent (skips tags that already declare loading). Keeps the lead
    image eager with high fetch priority as the likely LCP element.
    Enforces aspect-ratio or dimensions so browsers allocate layout space before
    image decode, preventing layout shifts (CLS).
    """
    if not html:
        return html
    seen = 0

    def repl(match):
        nonlocal seen
        tag = match.group(0)
        tag_lower = tag.lower()

        has_dims = "width=" in tag_lower and "height=" in tag_lower
        has_aspect = "aspect-ratio" in tag_lower

        extra_parts = []
        if "loading=" not in tag_lower:
            seen += 1
            if seen == 1:
                extra_parts.append(
                    'loading="eager" fetchpriority="high" decoding="async"'
                )
            else:
                extra_parts.append('loading="lazy" decoding="async"')

        if not has_dims and not has_aspect:
            style_match = re.search(r'style=(["\'])(.*?)\1', tag, re.IGNORECASE)
            if style_match:
                existing_style = style_match.group(2).rstrip(";")
                q = style_match.group(1)
                new_style = f"style={q}{existing_style}; aspect-ratio: 16 / 9;{q}"
                tag = tag[: style_match.start()] + new_style + tag[style_match.end() :]
            else:
                extra_parts.append('style="aspect-ratio: 16 / 9;"')

        if extra_parts:
            if tag.endswith("/>"):
                tag = tag[:-2].rstrip() + " " + " ".join(extra_parts) + " />"
            else:
                tag = tag[:-1].rstrip() + " " + " ".join(extra_parts) + ">"

        return tag

    return _IMG_TAG_RE.sub(repl, html)


app.secret_key = os.getenv("FLASK_SECRET_KEY")
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME")
# Prefer a hashed password; fall back to plaintext for backward compatibility.
ADMIN_PASSWORD_HASH = os.getenv("ADMIN_PASSWORD_HASH")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")

_IS_DEV = os.getenv("FLASK_ENV") == "development" or os.getenv("FLASK_DEBUG") == "1"

# Fail fast in production when required secrets are missing, rather than booting
# with secret_key=None (insecure sessions) or an unauthenticatable admin.
_missing = [
    name
    for name, val in (
        ("FLASK_SECRET_KEY", app.secret_key),
        ("ADMIN_USERNAME", ADMIN_USERNAME),
        ("ADMIN_PASSWORD/ADMIN_PASSWORD_HASH", ADMIN_PASSWORD or ADMIN_PASSWORD_HASH),
    )
    if not val
]
if _missing:
    msg = f"Required secrets not set in environment: {', '.join(_missing)}"
    if _IS_DEV:
        logger.error(msg)
    else:
        raise RuntimeError(msg)

# Harden the session cookie for production HTTPS.
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=not _IS_DEV,
)

_db_init_lock = threading.Lock()
_db_initialized = False


@app.before_request
def _ensure_db_initialized():
    # Defer schema init off the import path (Vercel cold starts) and run it at
    # most once per process, on the first request that actually needs the DB.
    global _db_initialized
    if _db_initialized:
        return
    with _db_init_lock:
        if _db_initialized:
            return
        try:
            if not init_db():
                logger.error("Error initializing database during first request")
        except Exception as e:
            logger.error(f"Exception during db initialization: {e}")
        _db_initialized = True


@app.teardown_appcontext
def teardown_db(exception):
    close_db(exception)


def check_admin(username, password):
    # Reject empty/None credentials outright so unset env vars can never match.
    if not username or not password or not ADMIN_USERNAME:
        return False
    user_ok = hmac.compare_digest(username, ADMIN_USERNAME)
    if ADMIN_PASSWORD_HASH:
        pass_ok = check_password_hash(ADMIN_PASSWORD_HASH, password)
    elif ADMIN_PASSWORD:
        pass_ok = hmac.compare_digest(password, ADMIN_PASSWORD)
    else:
        pass_ok = False
    return user_ok and pass_ok


def get_blog_articles(page: int, per_page: int, query: str):
    clean_query = (query or "").strip()
    if not clean_query:
        articles, total_articles = Article.get_published_articles_paginated(
            page=page, per_page=per_page
        )
        return articles, total_articles, False

    search_service = get_search_service()
    search_result = search_service.search_published_slugs(
        query=clean_query, page=page, per_page=per_page
    )

    if search_result.degraded:
        articles, total_articles = Article.get_published_articles_paginated(
            page=page, per_page=per_page
        )
        return articles, total_articles, True

    articles = Article.get_published_articles_by_slugs(search_result.slugs)
    return articles, search_result.total, False


@app.route("/login", methods=["GET", "POST"])
def login():
    # If already logged in and next specified, go there
    if current_user.is_authenticated:
        next_url = request.args.get("next")
        if next_url and next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        if check_admin(username, password):
            user = User(username)
            login_user(user)
            flash("You were just logged in!", "success")

            # Redirect back to the original destination if provided and safe
            next_url = request.form.get("next") or request.args.get("next")
            if next_url and next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)
            return redirect(url_for("admin_dashboard"))
        else:
            flash("Wrong credentials!", "error")

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You were just logged out!", "info")
    return redirect(url_for("login"))


_view_totals_cache = {"ts": 0.0, "data": None}


def cached_view_totals(ttl=120):
    """view_totals is a full-table COUNT(*); reuse it briefly on hot paths."""
    now = time.time()
    if _view_totals_cache["data"] is None or now - _view_totals_cache["ts"] > ttl:
        _view_totals_cache["data"] = Article.get_view_totals()
        _view_totals_cache["ts"] = now
    return _view_totals_cache["data"]


@app.route("/")
@safe_cached(timeout=300)
def index():
    settings = get_homepage_settings()

    projects = []
    if settings.get("show_projects", True):
        try:
            projects = Project.get_homepage_projects()
        except Exception as e:
            logger.warning(f"Failed to load projects: {e}")

    all_time_readers = 0
    if settings.get("show_readers_badge", True):
        try:
            view_totals = cached_view_totals()
            all_time_readers = view_totals.get(
                "all_time", view_totals.get("monthly", 0)
            )
        except Exception as e:
            logger.warning(f"Failed to load view totals: {e}")

    return edge_cache(
        make_response(
            render_template(
                "index.html",
                projects=projects,
                all_time_readers=all_time_readers,
                hp=settings,
            )
        ),
        300,
    )


@app.route("/favicon.ico")
def favicon():
    return redirect(url_for("static", filename="favicon.ico"))


@app.route("/rss")
@app.route("/feed")
@app.route("/rss.xml")
@app.route("/feed.xml")
@safe_cached(timeout=600)
def rss_feed():
    """Generate RSS feed for blog articles"""
    articles = Article.get_published_articles(limit=20)  # Latest 20 articles

    # Build RSS XML
    rss_items = []
    for article in articles:
        pub_date = article.date_published.strftime("%a, %d %b %Y %H:%M:%S GMT")
        description = article.get_summary(300)
        title = xml_escape(article.title or "")
        slug = xml_escape(article.slug or "")
        # A CDATA block cannot contain the sequence "]]>"; split it if present.
        safe_description = (description or "").replace("]]>", "]]]]><![CDATA[>")

        rss_items.append(f"""
        <item>
            <title>{title}</title>
            <link>https://ollayor.uz/blog/{slug}</link>
            <guid isPermaLink="true">https://ollayor.uz/blog/{slug}</guid>
            <pubDate>{pub_date}</pubDate>
            <description><![CDATA[{safe_description}]]></description>
            <author>contact@ollayor.uz (Ollayor Maxammadnabiyev)</author>
        </item>""")

    rss_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
    <channel>
        <title>Ollayor Maxammadnabiyev - Blog</title>
        <link>https://ollayor.uz/blog</link>
        <description>Software engineering, web development, and technology articles by Ollayor Maxammadnabiyev</description>
        <language>en-us</language>
        <lastBuildDate>{datetime.now(UTC).strftime("%a, %d %b %Y %H:%M:%S GMT")}</lastBuildDate>
        <atom:link href="https://ollayor.uz/rss.xml" rel="self" type="application/rss+xml" />
        <webMaster>contact@ollayor.uz (Ollayor Maxammadnabiyev)</webMaster>
        <managingEditor>contact@ollayor.uz (Ollayor Maxammadnabiyev)</managingEditor>
        <image>
            <url>https://ollayor.uz/static/myself-social-optimized.jpg</url>
            <title>Ollayor Maxammadnabiyev</title>
            <link>https://ollayor.uz</link>
        </image>
        {"".join(rss_items)}
    </channel>
</rss>"""

    return edge_cache(Response(rss_xml, mimetype="application/rss+xml"), 600)


def _published_essay_count():
    try:
        _, published_count = Article.get_article_counts()
        return published_count or None
    except Exception as e:
        logger.warning(f"Failed to load essay count: {e}")
        return None


@app.route("/projects")
@safe_cached(timeout=180)
def projects():
    visible_projects = Project.get_visible_projects()
    return edge_cache(
        make_response(
            render_template(
                "projects.html",
                projects=visible_projects,
                essay_count=_published_essay_count(),
            )
        ),
        300,
    )


@app.route("/projects/<slug>")
@safe_cached(timeout=180)
def project_detail(slug):
    visible_projects = Project.get_visible_projects()
    focus_project = next(
        (p for p in visible_projects if _project_slug(p.title) == slug), None
    )
    if focus_project is None:
        abort(404)
    essay_count = _published_essay_count()
    return edge_cache(
        make_response(
            render_template(
                "projects.html",
                projects=visible_projects,
                focus_project=focus_project,
                essay_count=essay_count,
            )
        ),
        300,
    )


@app.route("/books")
@safe_cached(timeout=180)
def books():
    return edge_cache(
        make_response(render_template("books.html", book_sections=BOOK_SECTIONS)),
        300,
    )


@app.route("/blog")
@safe_cached(timeout=180, query_string=True)
def blog():
    start = time.time()
    per_page = BLOG_ARTICLES_PER_PAGE
    query = (request.args.get("q") or "").strip()
    articles, total_articles, search_degraded = get_blog_articles(
        page=1, per_page=per_page, query=query
    )
    duration = time.time() - start
    logger.info(f"/blog route executed in {duration:.3f} seconds")
    has_more = per_page < total_articles
    return edge_cache(
        make_response(
            render_template(
                "blog.html",
                articles=articles,
                per_page=per_page,
                total_articles=total_articles,
                has_more=has_more,
                query=query,
                search_degraded=search_degraded,
            )
        ),
        120,
    )


@app.route("/api/articles")
def api_articles():
    try:
        page = int(request.args.get("page", 1))
    except (TypeError, ValueError):
        page = 1

    try:
        per_page = int(request.args.get("per_page", BLOG_ARTICLES_PER_PAGE))
    except (TypeError, ValueError):
        per_page = BLOG_ARTICLES_PER_PAGE

    per_page = max(1, min(per_page, 24))
    query = (request.args.get("q") or "").strip()

    articles, total_articles, search_degraded = get_blog_articles(
        page=page, per_page=per_page, query=query
    )

    has_more = page * per_page < total_articles

    article_payload = []
    for article in articles:
        formatted_date = (
            article.date_published.strftime("%d %B, %Y")
            if article.date_published
            else ""
        )
        article_payload.append(
            {
                "slug": article.slug,
                "title": article.title,
                "summary": article.get_summary(200),
                "published_on": formatted_date,
                "reading_time": article.get_reading_time(),
            }
        )

    return edge_cache(
        jsonify(
            {
                "articles": article_payload,
                "has_more": has_more,
                "total": total_articles,
                "query": query,
                "search_degraded": search_degraded,
            }
        ),
        120,
        600,
    )


@app.route("/media/ollayor-cv.pdf")
def cv_redirect():
    return redirect(url_for("static", filename="media/Olloyor_s_resume.pdf"))


@app.route("/blog/<slug>")
def article(slug: str):
    # View tracking is intentionally NOT here: it runs client-side via
    # /api/track-view so this HTML stays edge-cacheable.
    # Get article with caching (article content rarely changes)
    cache_key = f"article_content_{slug}"
    article = cache.get(cache_key)

    if article is None:
        article = Article.get_by_slug(slug)
        if article:
            # Cache article for 10 minutes (content doesn't change often)
            cache.set(cache_key, article, timeout=600)

    if not article:
        return render_template("404.html"), 404

    # Check if article is published (unless user is logged in as admin)
    if not article.is_published and not current_user.is_authenticated:
        return render_template("404.html"), 404

    # Get current view count (real-time, not cached) - this should always be fresh
    view_count = Article.get_view_count(slug)

    # Extract first image for social media sharing
    first_image = article.get_first_image(request.url_root.rstrip("/"))

    # Lazy-load below-the-fold content images (idempotent, cached object safe)
    article.content = lazy_content_images(article.content)

    response = make_response(
        render_template(
            "article.html",
            article=article,
            view_count=view_count,
            first_image=first_image,
        )
    )
    if article.is_published:
        # Same HTML for everyone; the count is patched fresh client-side.
        return edge_cache(response, 600)
    # Draft preview for the admin must never sit in a shared cache.
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.route("/api/track-view", methods=["POST"])
@csrf.exempt
def track_view_api():
    """Client-side view reporting so article HTML stays edge-cacheable."""
    data = request.get_json(silent=True) or {}
    slug = (data.get("slug") or "").strip()
    if not slug or len(slug) > 200:
        return jsonify({"status": "error", "message": "Bad slug"}), 400
    user_agent = request.environ.get("HTTP_USER_AGENT", "")
    referrer_host = _referrer_host_from_url((data.get("ref") or "").strip())
    Article.track_view(slug, _client_ip(), user_agent, referrer_host)
    return ("", 204)


@app.route("/api/views/<slug>")
def api_views(slug):
    """Fresh view count for client-side patching of cached article HTML."""
    slug = (slug or "").strip()
    if not slug or len(slug) > 200:
        return jsonify({"status": "error", "message": "Bad slug"}), 400
    return edge_cache(
        jsonify({"slug": slug, "views": Article.get_view_count(slug)}), 30, 300
    )


@app.route("/talks")
def talks():
    return edge_cache(make_response(render_template("talks.html")), 3600)


@app.route("/about")
@safe_cached(timeout=600)
def about():
    return edge_cache(make_response(render_template("about.html")), 3600)


@app.route("/for-llms")
@safe_cached(timeout=600)
def for_llms():
    return edge_cache(make_response(render_template("for_llms.html")), 3600)


@app.route("/matrix")
def matrix():
    return edge_cache(make_response(render_template("matrix.html")), 3600)


def _referrer_host_from_url(url):
    """Bare host from a referrer URL; None for empty/self visits."""
    if not url:
        return None
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if not host or host == request.host.split(":")[0]:
            return None  # direct or same-site navigation
        return host[4:] if host.startswith("www.") else host
    except (ValueError, AttributeError):
        return None


def _referrer_host(referrer):
    """Extract a bare host from a referrer URL; None for direct/self visits."""
    return _referrer_host_from_url(referrer)


def _unique_slug(desired_slug, title):
    """Slugify and dedupe against existing articles."""
    from slugify import slugify

    base = slugify(desired_slug or "") or slugify(title or "")
    if not base:
        return None
    candidate = base
    suffix = 2
    while Article.get_by_slug(candidate) is not None:
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


@app.route("/publish", methods=["GET", "POST"])
@login_required
def publish():
    if request.method == "POST":
        title = (request.form.get("title") or "").strip()
        content = (request.form.get("content") or "").strip()
        is_published = request.form.get("is_published") == "on"
        date_published = datetime.now(UTC)
        if not title or not content:
            flash("Title or content is missing", "error")
            return redirect(url_for("publish"))

        slug = _unique_slug(request.form.get("slug"), title)
        if not slug:
            flash("Could not derive a URL slug from the title.", "error")
            return redirect(url_for("publish"))

        new_article = Article(
            title, content, date_published, is_published=is_published, slug=slug
        )
        if not Article.save_article(new_article):
            flash("Error saving article — nothing was published.", "error")
            return redirect(url_for("publish"))

        # remove the article from cache
        try:
            invalidate_multiple_caches("blog", ("article", {"slug": new_article.slug}))
            # Also clear the article content cache for new articles
            cache.delete(f"article_content_{new_article.slug}")
            logger.info(
                f"Blog and article caches invalidated after publishing new article: {new_article.slug}"
            )
        except Exception as e:
            logger.warning(f"Cache invalidation failed: {e}")

        if is_published:
            flash("Article published successfully!", "success")
            return redirect(url_for("article", slug=new_article.slug))
        else:
            flash("Article saved as draft. You can publish it later.", "info")
            return redirect(url_for("edit_article", slug=new_article.slug))

    return render_template("publish_modern.html")


@app.route("/blog/<slug>/edit", methods=["GET", "POST"])
@login_required
def edit_article(slug):
    article = Article.get_by_slug(slug)
    if not article:
        return render_template("404.html"), 404
    if request.method == "POST":
        old_published_status = article.is_published
        title = (request.form.get("title") or "").strip()
        content = (request.form.get("content") or "").strip()
        if not title or not content:
            flash("Title or content is missing", "error")
            return render_template("publish_modern.html", article=article)
        article.title = title
        article.content = content
        article.is_published = request.form.get("is_published") == "on"

        if Article.update_article(article):
            # Provide appropriate flash message based on publish status
            if article.is_published and not old_published_status:
                flash("Article updated and published successfully!", "success")
            elif not article.is_published and old_published_status:
                flash("Article updated and moved to drafts.", "info")
            elif article.is_published:
                flash("Published article updated successfully!", "success")
            else:
                flash("Draft article updated successfully.", "info")

            try:
                # Invalidate both blog list and specific article caches
                invalidate_multiple_caches("blog", ("article", {"slug": article.slug}))
                # Also clear the article content cache
                cache.delete(f"article_content_{article.slug}")
                logger.info(
                    f"Blog and article caches invalidated after updating article: {article.slug}"
                )
            except Exception as e:
                logger.warning(f"Cache invalidation failed: {e}")
            return redirect(url_for("article", slug=article.slug))
        else:
            flash("Error updating article", "error")

    return render_template("publish_modern.html", article=article)


@app.route("/blog/<slug>/delete", methods=["DELETE", "POST"])
@login_required
def delete_article(slug):
    logger.info(f"Attempting to delete article with slug: {slug}")

    success = Article.delete_article_by_slug(slug)
    if success:
        flash("Article deleted successfully.", "success")

        try:
            invalidate_multiple_caches("blog", ("article", {"slug": slug}))
            # Also clear the article content cache
            cache.delete(f"article_content_{slug}")
            logger.info(
                f"Blog and article caches invalidated after deleting article: {slug}"
            )
        except Exception as e:
            logger.warning(f"Cache invalidation failed: {e}")
    else:
        logger.error("Error deleting article from the database.")
        flash("Error deleting article from the database.", "error")

    return redirect(url_for("blog"))


@app.route("/admin")
@login_required
def admin_dashboard():
    # Aggregate basic stats via COUNT queries — avoid loading article bodies
    try:
        articles_count, published_count = Article.get_article_counts()
    except Exception as e:
        logger.warning("Failed to fetch article counts: %s", e)
        articles_count, published_count = 0, 0
    drafts_count = articles_count - published_count

    try:
        projects_count = Project.get_count()
    except Exception as e:
        logger.warning("Failed to fetch projects count: %s", e)
        projects_count = 0

    view_totals = {"daily": 0, "monthly": 0}
    try:
        view_totals = Article.get_view_totals()
    except Exception as exc:
        logger.warning("Failed to fetch view totals: %s", exc)

    try:
        recent_articles = Article.get_recent_articles(5)
    except Exception as e:
        logger.warning("Failed to fetch recent articles: %s", e)
        recent_articles = []

    try:
        views_by_day = Article.get_views_by_day(30)
    except Exception as e:
        logger.warning("Failed to fetch daily views: %s", e)
        views_by_day = []
    max_daily_views = max((d["views"] for d in views_by_day), default=0)

    try:
        top_articles = Article.get_top_articles_by_views(5)
    except Exception as e:
        logger.warning("Failed to fetch top articles: %s", e)
        top_articles = []

    try:
        device_breakdown = Article.get_device_breakdown(30)
    except Exception as e:
        logger.warning("Failed to fetch device breakdown: %s", e)
        device_breakdown = []
    device_total = sum(d["count"] for d in device_breakdown)

    try:
        top_referrers = Article.get_top_referrers(30)
    except Exception as e:
        logger.warning("Failed to fetch referrers: %s", e)
        top_referrers = []

    return render_template(
        "admin_dashboard.html",
        articles_count=articles_count,
        published_count=published_count,
        drafts_count=drafts_count,
        projects_count=projects_count,
        daily_views=view_totals.get("daily", 0),
        monthly_views=view_totals.get("monthly", 0),
        recent_articles=recent_articles,
        views_by_day=views_by_day,
        max_daily_views=max_daily_views,
        top_articles=top_articles,
        device_breakdown=device_breakdown,
        device_total=device_total,
        top_referrers=top_referrers,
    )


@app.route("/admin/articles")
@login_required
def admin_articles():
    status = request.args.get("status", "all")
    if status not in ("all", "published", "draft"):
        status = "all"
    query = (request.args.get("q") or "").strip() or None
    articles = Article.get_articles_admin(status=status, query=query)
    return render_template(
        "admin_articles.html", articles=articles, status=status, query=query or ""
    )


@app.route("/admin/upload-image", methods=["POST"])
@login_required
def upload_image():
    file = request.files.get("image")
    if file is None or not file.filename:
        return jsonify({"status": "error", "message": "No image provided"}), 400
    raw_bytes = file.read()
    try:
        image_id = ImageStore.save(
            raw_bytes,
            filename=file.filename,
            content_type=file.mimetype,
        )
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    if not image_id:
        return jsonify({"status": "error", "message": "Failed to store image"}), 500

    width, height = None, None
    try:
        from PIL import Image

        with Image.open(io.BytesIO(raw_bytes)) as pil_img:
            width, height = pil_img.size
            if width > 1600:
                height = round(height * (1600 / width))
                width = 1600
    except Exception as e:
        logger.debug(f"Failed to read image dimensions: {e}")

    resp = {
        "status": "success",
        "url": url_for("serve_image", image_id=image_id),
    }
    if width and height:
        resp["width"] = width
        resp["height"] = height
    return jsonify(resp)


@app.route("/media/img/<image_id>")
def serve_image(image_id):
    result = ImageStore.get(image_id)
    if result is None:
        return "Not found", 404
    data, content_type = result
    response = app.response_class(data, mimetype=content_type)
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


@app.route("/admin/projects")
@login_required
def admin_projects():
    all_projects = Project.get_all_projects()
    return render_template("admin_projects.html", projects=all_projects)


@app.route("/admin/db-info")
@login_required
def admin_db_info():
    # Summarize which DB is currently configured and show counts
    url, source = get_database_url()
    # Safe summary for template
    from urllib.parse import urlparse

    parsed = urlparse(url) if url else None
    db_summary = {
        "host": parsed.hostname if parsed else None,
        "db": (parsed.path.lstrip("/") if parsed and parsed.path else None),
        "user": parsed.username if parsed else None,
        "scheme": parsed.scheme if parsed else None,
        "source": source,
    }

    articles_count, _ = Article.get_article_counts()
    projects_count = Project.get_count()

    return render_template(
        "admin_db_info.html",
        db_summary=db_summary,
        articles_count=articles_count,
        projects_count=projects_count,
    )


@app.route("/admin/projects/add", methods=["GET", "POST"])
@login_required
def add_project():
    if request.method == "POST":
        title = request.form.get("title")
        description = request.form.get("description")
        image_url = request.form.get("image_url")
        technologies = request.form.get("technologies")  # Comma-separated string
        github_link = request.form.get("github_link")
        live_demo_link = request.form.get("live_demo_link")

        if not title or not description:
            flash("Title and description are required.", "error")
            return render_template("add_edit_project.html", project=request.form)

        # Convert comma-separated string to list for storage, or handle as string if preferred
        tech_list = (
            [tech.strip() for tech in technologies.split(",")] if technologies else []
        )

        new_project = Project(
            title=title,
            description=description,
            image_url=image_url,
            technologies=tech_list,  # Pass as list
            github_link=github_link,
            live_demo_link=live_demo_link,
        )
        if Project.save_project(new_project):
            flash("Project added successfully!", "success")

            try:
                # Invalidate cache for projects pages
                invalidate_multiple_caches("projects", "index")
                logger.info("Project caches invalidated after adding new project")
            except Exception as e:
                logger.warning(f"Cache invalidation failed: {e}")
            return redirect(url_for("admin_projects"))
        else:
            flash("Error adding project.", "error")
    return render_template("add_edit_project.html")


@app.route("/admin/projects/edit/<int:project_id>", methods=["GET", "POST"])
@login_required
def edit_project(project_id):
    project_to_edit = Project.get_project_by_id(project_id)
    if not project_to_edit:
        flash("Project not found.", "error")
        return redirect(url_for("admin_projects"))

    if request.method == "POST":
        project_to_edit.title = request.form.get("title")
        project_to_edit.description = request.form.get("description")
        project_to_edit.image_url = request.form.get("image_url")
        technologies = request.form.get("technologies")
        project_to_edit.technologies = (
            [tech.strip() for tech in technologies.split(",")] if technologies else []
        )
        project_to_edit.github_link = request.form.get("github_link")
        project_to_edit.live_demo_link = request.form.get("live_demo_link")

        if not project_to_edit.title or not project_to_edit.description:
            flash("Title and description are required.", "error")
            # Pass technologies back as a string for the form
            project_form_data = project_to_edit
            project_form_data.technologies = (
                technologies  # Keep it as string for re-rendering form
            )
            return render_template(
                "add_edit_project.html", project=project_form_data, is_edit=True
            )

        if Project.update_project(project_to_edit):
            flash("Project updated successfully!", "success")
            try:
                # Invalidate cache for projects pages
                invalidate_multiple_caches("projects", "index")
                logger.info("Project caches invalidated after updating project")
            except Exception as e:
                logger.warning(f"Cache invalidation failed: {e}")
            return redirect(url_for("admin_projects"))
        else:
            flash("Error updating project.", "error")
    # For GET request, convert technologies list to comma-separated string for the form
    project_to_edit.technologies = (
        ", ".join(project_to_edit.technologies) if project_to_edit.technologies else ""
    )
    return render_template(
        "add_edit_project.html", project=project_to_edit, is_edit=True
    )


@app.route("/admin/projects/delete/<int:project_id>", methods=["POST"])
@login_required
def delete_project(project_id):
    if Project.delete_project_by_id(project_id):
        try:
            # Invalidate cache for projects pages
            invalidate_multiple_caches("projects", "index")
            logger.info("Project caches invalidated after deleting project")
        except Exception as e:
            logger.warning(f"Cache invalidation failed: {e}")
        flash("Project deleted successfully!", "success")
    else:
        flash("Error deleting project.", "error")
    return redirect(url_for("admin_projects"))


def _invalidate_project_caches():
    try:
        invalidate_multiple_caches("projects", "index")
        for project in Project.get_visible_projects():
            invalidate_view_cache("project_detail", slug=_project_slug(project.title))
    except Exception as e:
        logger.warning(f"Cache invalidation failed: {e}")


@app.route("/admin/projects/<int:project_id>/toggle-visibility", methods=["POST"])
@login_required
def toggle_project_visibility(project_id):
    project = Project.get_project_by_id(project_id)
    if not project:
        flash("Project not found.", "error")
    elif Project.set_flag(project_id, "is_visible", not project.is_visible):
        _invalidate_project_caches()
        state = "hidden from" if project.is_visible else "visible on"
        flash(f"'{project.title}' is now {state} the site.", "success")
    else:
        flash("Error updating project visibility.", "error")
    return redirect(url_for("admin_projects"))


@app.route("/admin/projects/<int:project_id>/toggle-featured", methods=["POST"])
@login_required
def toggle_project_featured(project_id):
    project = Project.get_project_by_id(project_id)
    if not project:
        flash("Project not found.", "error")
    elif Project.set_flag(project_id, "is_featured", not project.is_featured):
        _invalidate_project_caches()
        state = "unfeatured" if project.is_featured else "featured on the homepage"
        flash(f"'{project.title}' {state}.", "success")
    else:
        flash("Error updating featured flag.", "error")
    return redirect(url_for("admin_projects"))


@app.route("/admin/projects/<int:project_id>/move/<direction>", methods=["POST"])
@login_required
def move_project(project_id, direction):
    if direction not in ("up", "down"):
        flash("Invalid direction.", "error")
    elif Project.move(project_id, direction):
        _invalidate_project_caches()
    else:
        flash("Error reordering projects.", "error")
    return redirect(url_for("admin_projects"))


@app.route("/admin/homepage", methods=["GET", "POST"])
@login_required
def admin_homepage():
    if request.method == "POST":
        values = {
            "hero_emoji": (request.form.get("hero_emoji") or "").strip()
            or HOMEPAGE_DEFAULTS["hero_emoji"],
            "hero_greeting": (request.form.get("hero_greeting") or "").strip()
            or HOMEPAGE_DEFAULTS["hero_greeting"],
            "hero_line1": (request.form.get("hero_line1") or "").strip(),
            "hero_line2": (request.form.get("hero_line2") or "").strip(),
            "blog_cta_text": (request.form.get("blog_cta_text") or "").strip()
            or HOMEPAGE_DEFAULTS["blog_cta_text"],
            "show_readers_badge": request.form.get("show_readers_badge") == "on",
            "show_projects": request.form.get("show_projects") == "on",
        }
        if save_homepage_settings(values):
            _invalidate_project_caches()  # also clears the cached index view
            flash("Homepage settings saved.", "success")
        else:
            flash("Error saving homepage settings.", "error")
        return redirect(url_for("admin_homepage"))

    return render_template(
        "admin_homepage.html",
        settings=get_homepage_settings(),
        defaults=HOMEPAGE_DEFAULTS,
    )


@app.route("/compare")
def compare_projects():
    # Logic for comparing projects
    return edge_cache(make_response(render_template("compare.html")), 3600)


@app.errorhandler(404)
def page_not_found(e):
    return render_template("404.html"), 404


@app.errorhandler(500)
def internal_server_error(e):
    return render_template("500.html"), 500


@app.route("/health")
def health_check():
    """Health check endpoint to monitor application and cache status"""
    status = {
        "status": "healthy",
        "cache_type": app.config.get("CACHE_TYPE", "unknown"),
        "timestamp": datetime.now(UTC).isoformat(),
    }

    # Test cache connection
    try:
        cache.set("health_check", "ok", timeout=5)
        cache_result = cache.get("health_check")
        status["cache_status"] = "connected" if cache_result == "ok" else "disconnected"
        cache.delete("health_check")
    except Exception as e:
        status["cache_status"] = f"error: {str(e)}"
        logger.warning(f"Cache health check failed: {e}")

    return status


@app.route("/sitemap.xml")
def sitemap():
    """Generate sitemap for SEO"""
    try:
        articles = Article.get_published_articles()

        from sitemap_generator import generate_sitemap

        pages = generate_sitemap(
            app, articles=articles, projects=Project.get_visible_projects()
        )

        sitemap_xml = render_template("sitemap.xml", pages=pages)
        response = edge_cache(
            app.response_class(sitemap_xml, mimetype="application/xml"), 600
        )
        return response
    except Exception as e:
        logger.error(f"Error generating sitemap: {e}")
        return "Error generating sitemap", 500


@app.route("/image-sitemap.xml")
def image_sitemap():
    """Generate image sitemap for better image SEO"""
    try:
        articles = Article.get_published_articles()

        from sitemap_generator import generate_image_sitemap

        images = generate_image_sitemap(app, articles=articles)

        sitemap_xml = render_template("image_sitemap.xml", images=images)
        response = edge_cache(
            app.response_class(sitemap_xml, mimetype="application/xml"), 600
        )
        return response
    except Exception as e:
        logger.error(f"Error generating image sitemap: {e}")
        return "Error generating image sitemap", 500


@app.route("/robots.txt")
def robots():
    """Generate robots.txt for SEO"""
    robots_content = f"""User-agent: *
Allow: /

# Sitemap
Sitemap: {url_for("sitemap", _external=True)}
Sitemap: {url_for("image_sitemap", _external=True)}

# Disallow admin and private areas
Disallow: /admin/
Disallow: /login
Disallow: /logout
Disallow: /publish
"""

    response = edge_cache(
        app.response_class(robots_content, mimetype="text/plain"), 86400
    )
    return response


@app.route("/admin/clear-cache")
@login_required
def clear_cache():
    """Clear all caches for testing"""
    try:
        cache.clear()
        flash("Cache has been cleared!", "success")
        logger.info("All caches cleared manually")
    except Exception as e:
        flash(f"Error clearing cache: {e}", "error")
        logger.error(f"Error clearing cache: {e}")

    return redirect(url_for("admin_dashboard"))


@app.route("/api/auto-save", methods=["POST"])
@login_required
def auto_save():
    """Auto-save endpoint for the modern editor"""
    try:
        data = request.get_json()
        title = data.get("title", "")
        content = data.get("content", "")
        slug = data.get("slug")

        if not title.strip():
            return {"status": "error", "message": "Title is required"}, 400

        if slug:
            # Update existing article
            article = Article.get_by_slug(slug)
            if not article:
                return {"status": "error", "message": "Article not found"}, 404

            article.title = title
            article.content = content

            if Article.update_article(article):
                # Clear cache
                cache.delete(f"article_content_{article.slug}")
                return {
                    "status": "success",
                    "message": "Auto-saved",
                    "slug": article.slug,
                }
            else:
                return {"status": "error", "message": "Failed to save"}, 500
        else:
            # Create new draft - check if title already exists and append timestamp
            import time

            from slugify import slugify

            base_slug = slugify(title)
            final_slug = base_slug

            # Check if slug exists and make it unique
            existing_article = Article.get_by_slug(final_slug)
            if existing_article:
                timestamp = int(time.time())
                final_slug = f"{base_slug}-{timestamp}"

            new_article = Article(
                title=title,
                content=content,
                date_published=datetime.now(UTC),
                is_published=False,
                slug=final_slug,
            )

            if Article.save_article(new_article):
                return {
                    "status": "success",
                    "message": "Draft created",
                    "slug": new_article.slug,
                }
            else:
                return {"status": "error", "message": "Failed to create draft"}, 500

    except Exception as e:
        logger.error(f"Auto-save error: {e}")
        return {"status": "error", "message": "Server error"}, 500


if __name__ == "__main__":
    debug_mode = (
        os.getenv("FLASK_ENV") == "development" or os.getenv("FLASK_DEBUG") == "1"
    )
    if debug_mode:
        app.config["TEMPLATES_AUTO_RELOAD"] = True
        app.jinja_env.auto_reload = True
        app.config["CACHE_TYPE"] = "NullCache"
        cache.init_app(app, config={"CACHE_TYPE": "NullCache"})
    app.run(port=4200, debug=debug_mode)
