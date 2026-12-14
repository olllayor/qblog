"""Generate evidence-style project cover images.

Each cover shows the real product surface (terminal, browser tabs, call,
phone chat, conflict diff) rendered with PIL, on a per-slug tinted dark
canvas with one accent color. Renditions per slug: ``{slug}.webp`` 1600x1000,
``{slug}-md.webp`` 1024x640, ``{slug}-sm.webp`` 828x518,
``{slug}-xs.webp`` 448x280, ``{slug}-hero.webp`` 1600x686 and
``{slug}-hero-md.webp`` 896x384.
Hero variants are composed for the ~21:9 frame, not center-crops.
The xs rendition is rendered natively at design size with ``detail="xs"``
(small labels skipped, remaining text bumped up) and then downscaled,
instead of a plain downscale of the standard frame.
Run: uv run --with pillow python scripts/generate_project_covers.py
"""

import math
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parent.parent / "static" / "projects"

PANEL_FILL = (23, 23, 27)
PANEL_BORDER = (38, 38, 43)
TEXT = (226, 226, 230)
MUTED = (148, 148, 156)
ROSE = (251, 113, 133)
HEADER_H = 78

_MONO_KNOWN = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
]
_SERIF_KNOWN = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
]
_SANS_KNOWN = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]


def _fc_match(query):
    exe = shutil.which("fc-match")
    if not exe:
        return None
    try:
        out = subprocess.run(  # noqa: S603 — fixed argv, internal font query only
            [exe, query, "-v"], capture_output=True, text=True, timeout=10
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("file:"):
            return line.split(":", 1)[1].strip().strip('"')
    return None


def _load(candidates, fc_query, fallback_name, size):
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    fc = _fc_match(fc_query)
    if fc and Path(fc).exists():
        try:
            return ImageFont.truetype(fc, size)
        except OSError:
            pass
    try:
        return ImageFont.truetype(fallback_name, size)
    except OSError:
        return ImageFont.load_default(size=size)


def mono(size, bold=False):
    cands = [_MONO_KNOWN[3] if bold else _MONO_KNOWN[2], *_MONO_KNOWN[:2]]
    return _load(
        cands,
        "DejaVu Sans Mono:bold" if bold else "DejaVu Sans Mono",
        "DejaVuSansMono-Bold.ttf" if bold else "DejaVuSansMono.ttf",
        size,
    )


def serif_bold(size):
    return _load(_SERIF_KNOWN, "DejaVu Serif:bold", "DejaVuSerif-Bold.ttf", size)


def sans(size, bold=False):
    return _load(
        _SANS_KNOWN,
        "DejaVu Sans:bold" if bold else "DejaVu Sans",
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
        size,
    )


def is_hero(w, h):
    return h == 686


def panel_box(w, h, kind="default"):
    """Panel rectangle (x0, y0, x1, y1) for a canvas.

    Standard 1600x1000 default keeps the original floating panel.
    Hero 1600x686 uses ~48px side / ~36px top-bottom insets.
    qblog is full-bleed: 40px inset on every side, both sizes.
    xcall has no panel (kind="none" returns None at call sites).
    """
    if kind == "qblog":
        return (40, 40, w - 40, h - 40)
    if kind == "aimerge":
        if is_hero(w, h):
            return (48, 36, w - 48, h - 36)
        return (56, 56, w - 56, h - 56)
    if kind == "aicom":
        if is_hero(w, h):
            return (48, 36, w - 48, h - 36)
        return (48, 48, w - 48, h - 48)
    if is_hero(w, h):
        return (48, 36, w - 48, h - 36)
    return (180, 150, w - 180, h - 150)


# Per-slug canvas tints (top, bottom): same near-black family, subtle hue
# shift per project. aicom #101012 neutral, qblog #161210 warm,
# xcall #0c1416 teal-dark, porla #0e141d blue-dark, aimerge #130f1b violet-dark.
CANVAS_TINTS = {
    "aicom": ((16, 16, 18), (10, 10, 11)),
    "qblog": ((22, 18, 16), (13, 11, 10)),
    "xcall": ((12, 20, 22), (7, 12, 13)),
    "porla": ((14, 20, 29), (8, 12, 17)),
    "aimerge": ((19, 15, 27), (11, 9, 16)),
}


def canvas(w, h, top=(20, 20, 22), bottom=(12, 12, 14)):
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(h - 1, 1)
        c = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        d.line([(0, y), (w, y)], fill=c)
    return img


def panel_frame(img, box):
    """Shadowed rounded panel; returns the draw handle."""
    w, h = img.size
    x0, y0, x1, y1 = box
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle([x0 + 8, y0 + 22, x1 + 8, y1 + 22], 28, fill=(0, 0, 0, 110))
    img.alpha_composite(shadow)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box, 28, fill=PANEL_FILL, outline=PANEL_BORDER, width=2)
    return d


def panel(img, header_title, accent, box, detail="full"):
    """Terminal window chrome: traffic lights + title + accent tick."""
    d = panel_frame(img, box)
    x0, y0, x1, _y1 = box
    for i, col in enumerate([(244, 63, 94), (245, 158, 11), (52, 211, 153)]):
        cx, cyy = x0 + 58 + i * 52, y0 + 39
        d.ellipse([cx - 15, cyy - 15, cx + 15, cyy + 15], fill=col)
    if detail != "xs":
        d.text(
            (x0 + 230, y0 + 39), header_title, font=mono(32), fill=MUTED, anchor="lm"
        )
    d.line(
        [(x0 + 48, y0 + HEADER_H), (x1 - 48, y0 + HEADER_H)], fill=PANEL_BORDER, width=2
    )
    d.rounded_rectangle(
        [x0 + 48, y0 + HEADER_H, x0 + 148, y0 + HEADER_H + 6], 3, fill=accent
    )
    d.line([(x0, y0 + HEADER_H), (x1, y0 + HEADER_H)], fill=PANEL_BORDER, width=2)
    return d


def check(d, x, y, color, size=34):
    """Draw a checkmark glyph manually (font coverage varies)."""
    w = size
    pts = [(x, y + w * 0.45), (x + w * 0.38, y + w * 0.85), (x + w, y - w * 0.25)]
    d.line(pts, fill=color, width=7, joint="curve")


def text_width(d, s, font):
    return d.textlength(s, font=font)


def fit_font(d, text, make_font, max_w, start, minimum=30):
    """Largest size <= start (and >= minimum) whose text fits max_w."""
    size = start
    while size > minimum and text_width(d, text, make_font(size)) > max_w:
        size -= 2
    return make_font(size)


def content_box(box):
    """(x0, content_top, x1, y1) below the window header."""
    x0, y0, x1, y1 = box
    return x0, y0 + HEADER_H, x1, y1


def grad_tile(w, h, top, bottom):
    tile = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(tile)
    for y in range(h):
        t = y / max(h - 1, 1)
        c = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        d.line([(0, y), (w, y)], fill=c)
    return tile


def cover_aicom(w, h, detail="full"):
    accent = (52, 211, 153)
    hero = is_hero(w, h)
    xs = detail == "xs" or w <= 448
    box = panel_box(w, h, kind="aicom")
    x0, ct, x1, y1 = box
    img = canvas(w, h, *CANVAS_TINTS["aicom"]).convert("RGBA")
    # No window chrome: the diagram itself fills the panel.
    d = panel_frame(img, box)
    pad = 64 if hero else 72
    inner_x0, inner_x1 = x0 + pad, x1 - pad
    inner_w = inner_x1 - inner_x0
    edge = 40 if hero else 48
    panel_y0, panel_y1 = ct + edge, y1 - edge
    arrow_w, gap = 80, 28
    left_w = int(inner_w * 0.36)
    left_x0, left_x1 = inner_x0, inner_x0 + left_w
    right_x0, right_x1 = left_x1 + gap + arrow_w + gap, inner_x1
    # Left mini-panel: contained red/green diff bars, fully inside margins.
    d.rounded_rectangle(
        [left_x0, panel_y0, left_x1, panel_y1],
        20,
        fill=(28, 28, 33),
        outline=PANEL_BORDER,
        width=2,
    )
    if not xs:
        d.text(
            (left_x0 + 32, panel_y0 + 40),
            "diff",
            font=mono(34),
            fill=MUTED,
            anchor="lm",
        )
    bars_top = panel_y0 + (36 if xs else 84)
    bars_bottom = panel_y1 - 36
    bar_h = 36 if xs else (22 if hero else 26)
    bar_fracs = [0.82, 0.58, 0.92, 0.64] if xs else [0.82, 0.55, 0.68, 0.92, 0.48, 0.74]
    bar_cols = [(191, 90, 106), (52, 170, 120)]
    avail_w = (left_x1 - 32) - (left_x0 + 32)
    n_bars = len(bar_fracs)
    step = (bars_bottom - bar_h - bars_top) // (n_bars - 1) if n_bars > 1 else 0
    for i, frac in enumerate(bar_fracs):
        by = bars_top + i * step
        bw = int(avail_w * frac)
        d.rounded_rectangle(
            [left_x0 + 32, by, left_x0 + 32 + bw, by + bar_h],
            8,
            fill=bar_cols[i % 2],
        )
    # Center arrow between the panels.
    cy = (panel_y0 + panel_y1) // 2
    arrow_cx = left_x1 + gap + arrow_w // 2
    d.text(
        (arrow_cx, cy),
        "→",
        font=sans(140 if xs else 120, bold=True),
        fill=accent,
        anchor="mm",
    )
    # Right message card.
    d.rounded_rectangle(
        [right_x0, panel_y0, right_x1, panel_y1],
        20,
        fill=(28, 28, 33),
        outline=PANEL_BORDER,
        width=2,
    )
    if xs:
        # Simplified xs scene: bars + arrow + check only.
        check(d, (right_x0 + right_x1) // 2 - 30, cy - 18, accent, size=60)
    else:
        check(d, right_x0 + 36, panel_y0 + 36, accent, size=40)
        msg = "fix(api): guard empty diff before prompting"
        msg_lines = [" ".join(msg.split()[:4]), " ".join(msg.split()[4:])]
        msg_x = right_x0 + 40
        avail = (right_x1 - 40) - msg_x
        f_msg = fit_font(
            d,
            max(msg_lines, key=len),
            lambda s: mono(s),
            avail,
            34 if hero else 38,
            minimum=28,
        )
        msg_y = panel_y0 + int((panel_y1 - panel_y0) * 0.30)
        line_h = 52 if hero else 58
        for i, line in enumerate(msg_lines):
            d.text(
                (msg_x, msg_y + i * line_h), line, font=f_msg, fill=accent, anchor="lm"
            )
        stat = "1 file changed, 3 insertions(+), 1 deletion(-)"
        f_stat = fit_font(d, stat, lambda s: mono(s), avail, 26, minimum=18)
        d.text(
            (msg_x, msg_y + 2 * line_h + 14), stat, font=f_stat, fill=MUTED, anchor="lm"
        )
    return img


def cover_qblog(w, h, detail="full"):
    accent = (245, 158, 11)
    hero = is_hero(w, h)
    xs = detail == "xs" or w <= 448
    box = panel_box(w, h, kind="qblog")
    x0, _y0, x1, y1 = box
    img = canvas(w, h, *CANVAS_TINTS["qblog"]).convert("RGBA")
    d = panel_frame(img, box)
    # Tab strip above the URL bar: active tab with amber dot + underline,
    # inactive tab as a blank bar.
    tab_y0, tab_h = _y0 + 16, 46
    tab_cy = tab_y0 + tab_h // 2
    active_w = 360
    d.rounded_rectangle(
        [x0 + 48, tab_y0, x0 + 48 + active_w, tab_y0 + tab_h],
        12,
        fill=(32, 32, 38),
        outline=PANEL_BORDER,
        width=2,
    )
    d.ellipse([x0 + 76, tab_cy - 8, x0 + 92, tab_cy + 8], fill=accent)
    if not xs:
        d.text(
            (x0 + 108, tab_cy + 1),
            "ollayor.uz",
            font=mono(30),
            fill=TEXT,
            anchor="lm",
        )
    d.rounded_rectangle(
        [x0 + 64, tab_y0 + tab_h - 6, x0 + 48 + active_w - 16, tab_y0 + tab_h],
        3,
        fill=accent,
    )
    inact_x0 = x0 + 48 + active_w + 20
    d.rounded_rectangle(
        [inact_x0, tab_y0 + 6, inact_x0 + 280, tab_y0 + tab_h],
        12,
        fill=(28, 28, 33),
        outline=PANEL_BORDER,
        width=2,
    )
    d.rounded_rectangle(
        [inact_x0 + 28, tab_cy - 8, inact_x0 + 168, tab_cy + 8], 8, fill=(52, 52, 60)
    )
    # URL bar: chevrons + centered pill.
    url_y0 = tab_y0 + tab_h + 14
    url_h = 48
    url_cy = url_y0 + url_h // 2
    for i, glyph in enumerate(["‹", "›"]):
        d.text(
            (x0 + 72 + i * 52, url_cy + 2),
            glyph,
            font=sans(46, bold=True),
            fill=MUTED,
            anchor="mm",
        )
    pill_w = 560
    pcx = (x0 + x1) // 2
    d.rounded_rectangle(
        [pcx - pill_w // 2, url_y0, pcx + pill_w // 2, url_y0 + url_h],
        url_h // 2,
        fill=(28, 28, 33),
        outline=PANEL_BORDER,
        width=2,
    )
    f_url = mono(44 if xs else 30)
    tw = text_width(d, "ollayor.uz", f_url)
    tx = pcx - tw // 2
    d.ellipse([tx - 30, url_cy - 7, tx - 16, url_cy + 7], fill=MUTED)
    d.text((tx, url_cy + 1), "ollayor.uz", font=f_url, fill=TEXT, anchor="lm")
    ct = url_y0 + url_h + 16
    d.line([(x0, ct), (x1, ct)], fill=PANEL_BORDER, width=2)
    ct += 14
    ch = y1 - ct
    x = x0 + 90
    headline_lines = ["Thoughts on design,", "technology & life."]
    head_size = 58 if hero else 84
    f_head = serif_bold(head_size)
    head_y0 = ct + int(ch * (0.09 if hero else 0.12))
    head_pitch = int(head_size * 1.18)
    for i, line in enumerate(headline_lines):
        d.text(
            (x, head_y0 + i * head_pitch),
            line,
            font=f_head,
            fill=TEXT,
            anchor="lm",
        )
    if not xs:
        sub = "A collection of essays and observations on the things that matter."
        d.text(
            (x, head_y0 + head_pitch + (52 if hero else 72)),
            sub,
            font=fit_font(
                d,
                sub,
                lambda s: sans(s),
                (x1 - 90) - x,
                34 if hero else 38,
            ),
            fill=MUTED,
            anchor="lm",
        )
    rows = [
        ("aicom (i hate writing commit messages, so i automated them)", "Oct 2025"),
        ("Payment Systems: the simple map, the messy details", "Sep 2025"),
        # 3rd essay on live ollayor.uz/blog: "🌀 Node.js Event Loop:
        # Microtasks vs Macrotasks (Explained with Fun!)" — Aug 14, 2025.
        # Emoji dropped in pixels (DejaVu lacks U+1F300); cover dates
        # keep the Mon YYYY convention of the rows above.
        (
            "Node.js Event Loop: Microtasks vs Macrotasks (Explained with Fun!)",
            "Aug 2025",
        ),
    ]
    # Hero fits three rows only with shorter rows/tighter gaps.
    row_h = 68 if hero else 96
    gap = 18 if hero else max(24, int(ch * 0.06))
    ry = ct + int(ch * (0.44 if hero else 0.46))
    for title, date in rows:
        f = fit_font(
            d,
            title,
            lambda s: sans(s, bold=True),
            (x1 - 90 - 150) - (x + 54),
            61 if xs else (32 if hero else 35),
            minimum=44 if xs else 30,
        )
        d.rounded_rectangle(
            [x, ry, x1 - 90, ry + row_h],
            18,
            fill=(28, 28, 33),
            outline=PANEL_BORDER,
            width=2,
        )
        d.rounded_rectangle([x, ry, x + 14, ry + row_h], 7, fill=accent)
        d.text((x + 54, ry + row_h // 2), title, font=f, fill=TEXT, anchor="lm")
        if not xs and text_width(d, title, f) < (x1 - 90 - 150) - (x + 54):
            d.text(
                (x1 - 130, ry + row_h // 2),
                date,
                font=mono(32),
                fill=MUTED,
                anchor="rm",
            )
        ry += row_h + gap
    return img


def cover_xcall(w, h, detail="full"):
    # No window chrome: two large participant tiles + control bar direct
    # on canvas. Tiles fill most of the frame; labels sit in bottom-left
    # chips; the control bar sits inside the tiled area below the tiles.
    accent = (45, 212, 191)
    hero = is_hero(w, h)
    xs = detail == "xs" or w <= 448
    img = canvas(w, h, *CANVAS_TINTS["xcall"]).convert("RGBA")
    d = ImageDraw.Draw(img)
    cx = w // 2
    # Compact wordmark row so the tiles dominate the frame.
    word_y = int(h * 0.075)
    d.text(
        (cx, word_y),
        "xCall.",
        font=sans(64 if xs else 76, bold=True),
        fill=accent,
        anchor="mm",
    )
    if not xs:
        d.text(
            (cx, word_y + int(h * (0.08 if hero else 0.055))),
            "WebRTC · P2P",
            font=mono(26),
            fill=MUTED,
            anchor="mm",
        )
    margin = int(w * 0.035)
    gap = int(w * 0.018)
    tw = (w - 2 * margin - gap) // 2
    th = int(h * (0.58 if hero else 0.64))
    ty = int(h * (0.185 if hero else 0.16))
    labels = ("YOU", "STRANGER")
    # Varied figures: (skin, hair, shirt). You: light skin, short brown
    # hair, teal shirt. Stranger: medium skin, long black hair, navy shirt.
    skins = [(242, 200, 160), (184, 124, 84)]
    hairs = [(101, 67, 33), (18, 16, 20)]
    shirts = [(20, 148, 136), (30, 58, 138)]
    chip_font = mono(72, bold=True) if xs else mono(38, bold=True)
    chip_h = 84 if xs else 52
    for i in range(2):
        tx = margin + i * (tw + gap)
        tile = grad_tile(tw, th, (18, 58, 54), (10, 36, 34)).convert("RGBA")
        scx = tw // 2
        # Equal head sizes for both figures (Round54 V6); You sits
        # higher, Friend lower, so the pair keeps its staggered rhythm.
        head_d = int(th * 0.52)
        head_r = head_d // 2
        head_cy = int(th * (0.38 if i == 0 else 0.42))
        # Soft window-rect highlight panel behind the head.
        win_w = int(head_d * 1.9)
        win_h = int(head_d * 1.55)
        win_cy = head_cy + int(head_d * 0.10)
        ImageDraw.Draw(tile).rounded_rectangle(
            [
                scx - win_w // 2,
                win_cy - win_h // 2,
                scx + win_w // 2,
                win_cy + win_h // 2,
            ],
            36,
            fill=(32, 88, 82),
        )
        # Soft radial highlight behind the head (blurred ellipse layer).
        glow = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        glow_r = int(th * 0.38)
        gd.ellipse(
            [scx - glow_r, head_cy - glow_r, scx + glow_r, head_cy + glow_r],
            fill=(190, 240, 230, 52),
        )
        tile.alpha_composite(glow.filter(ImageFilter.GaussianBlur(40 if xs else 64)))
        # Symmetric torso width for both figures (Round54 V6): one
        # value drives the drop shadow and the shirt ellipse.
        torso_w = int(tw * 0.43)
        # Subtle drop shadow under the whole figure.
        shadow = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        ox, oy = 10, 16
        sd.ellipse(
            [
                scx - head_r + ox,
                head_cy - head_r + oy,
                scx + head_r + ox,
                head_cy + head_r + oy,
            ],
            fill=(0, 0, 0, 110),
        )
        sd.ellipse(
            [
                scx - torso_w + ox,
                int(th * 0.70) + oy,
                scx + torso_w + ox,
                int(th * 1.08) + oy,
            ],
            fill=(0, 0, 0, 110),
        )
        tile.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(12)))
        td = ImageDraw.Draw(tile)
        if i == 0:
            # Short hair: cap ellipse shifted up, face drawn over it
            # leaves a brown crescent at the crown.
            cap_up = int(head_d * 0.16)
            cap_rx = int(head_r * 1.05)
            cap_cy = head_cy - cap_up
            td.ellipse(
                [
                    scx - cap_rx,
                    cap_cy - head_r,
                    scx + cap_rx,
                    cap_cy + head_r,
                ],
                fill=hairs[i],
            )
            # Cap grooves: three lighter arc strokes following the cap
            # arc over the crown crescent, on a layer clipped to the cap
            # ellipse so the strokes stay inside the hair mass, drawn
            # before neck/shirt/face trim the inner ends. Groove color
            # is the hair lightened x2.2 (clamped); width is
            # max(6, 0.05r) at std, bumped at xs like Friend's grooves
            # (max(12, 0.09r)) so the arcs resolve at 448px.
            groove_fill = tuple(min(255, int(c * 2.2)) for c in hairs[i])
            groove_w = (
                max(6, int(head_r * 0.05)) if not xs else max(12, int(head_r * 0.09))
            )
            groove_layer = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
            groove_mask = Image.new("L", (tw, th), 0)
            ImageDraw.Draw(groove_mask).ellipse(
                [scx - cap_rx, cap_cy - head_r, scx + cap_rx, cap_cy + head_r],
                fill=255,
            )
            gd = ImageDraw.Draw(groove_layer)
            for groove_frac in (0.72, 0.84, 0.96):
                groove_rx = int(cap_rx * groove_frac)
                groove_ry = int(head_r * groove_frac)
                gd.arc(
                    [
                        scx - groove_rx,
                        cap_cy - groove_ry,
                        scx + groove_rx,
                        cap_cy + groove_ry,
                    ],
                    195,
                    345,
                    fill=groove_fill,
                    width=groove_w,
                )
            groove_layer.putalpha(
                ImageChops.multiply(groove_layer.split()[3], groove_mask)
            )
            tile.alpha_composite(groove_layer)
            td = ImageDraw.Draw(tile)
        else:
            # Friend hair V7: ONE ellipse mass behind head+shoulders,
            # drawn before the shirt, wider than the face (1.35r) with
            # its bottom at the shoulders, so the sides merge into a
            # single silhouette with no separated side panels/slabs.
            hair_rx = int(head_r * 1.35)
            hair_top = head_cy - head_r - int(head_d * 0.06)
            hair_bot = int(th * 0.92)
            td.ellipse(
                [
                    scx - hair_rx,
                    hair_top,
                    scx + hair_rx,
                    hair_bot,
                ],
                fill=hairs[i],
            )
            # Strand grooves over the hair sides and dome: three
            # lighter vertical strokes per side starting at the dome
            # (head_cy - 0.85r) and running down the sides, drawn on a
            # layer clipped to the hair ellipse mask so the stroke
            # tops follow the dome contour, then composited over the
            # hair before neck/shirt/face trim the inner ends.
            # Two-tone dome: a lighter ellipse overlay (alpha) over
            # the upper dome, clipped to the hair ellipse, so the mass
            # is not one flat fill. Drawn before the grooves.
            dome_layer = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
            ImageDraw.Draw(dome_layer).ellipse(
                [
                    scx - hair_rx,
                    hair_top,
                    scx + hair_rx,
                    head_cy + int(head_r * 0.35),
                ],
                fill=tuple(min(255, int(c * 1.8)) for c in hairs[i]) + (70,),
            )
            dome_mask = Image.new("L", (tw, th), 0)
            ImageDraw.Draw(dome_mask).ellipse(
                [scx - hair_rx, hair_top, scx + hair_rx, hair_bot],
                fill=255,
            )
            dome_layer.putalpha(ImageChops.multiply(dome_layer.split()[3], dome_mask))
            tile.alpha_composite(dome_layer)
            td = ImageDraw.Draw(tile)
            # Groove color is the hair lightened x4.5 (clamped). Width
            # is max(8, 0.07r) at std; the xs rendition is rendered at
            # full size then downscaled to 448px, so its width is
            # bumped (0.09r) to keep the streaks legible at 448px.
            # Fractions sit well outside the face (r) and inside the
            # 1.35r hair ellipse, spaced 0.12r apart so three distinct
            # streaks resolve beside the face at xs size.
            groove_fill = tuple(min(255, int(c * 4.5)) for c in hairs[i])
            groove_y0 = head_cy - int(head_r * 0.85)
            hair_cy = (hair_top + hair_bot) // 2
            hair_ry = hair_bot - hair_cy
            groove_w = (
                max(8, int(head_r * 0.07)) if not xs else max(12, int(head_r * 0.09))
            )
            groove_layer = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
            groove_mask = Image.new("L", (tw, th), 0)
            ImageDraw.Draw(groove_mask).ellipse(
                [scx - hair_rx, hair_top, scx + hair_rx, hair_bot],
                fill=255,
            )
            gd = ImageDraw.Draw(groove_layer)
            for groove_frac in (1.06, 1.18, 1.30):
                groove_dx = int(head_r * groove_frac)
                groove_y1 = hair_cy + int(
                    hair_ry * math.sqrt(max(0.0, 1.0 - (groove_dx / hair_rx) ** 2))
                )
                for groove_cx in (scx - groove_dx, scx + groove_dx):
                    gd.line(
                        [(groove_cx, groove_y0), (groove_cx, groove_y1)],
                        fill=groove_fill,
                        width=groove_w,
                    )
            groove_layer.putalpha(
                ImageChops.multiply(groove_layer.split()[3], groove_mask)
            )
            tile.alpha_composite(groove_layer)
            td = ImageDraw.Draw(tile)
        # Neck: tapered skin trapezoid under the chin, narrower at the
        # top (0.30 of head radius for both figures), seated into the
        # shirt collar drawn after it below.
        neck_fill = tuple(int(c * 0.9) for c in skins[i])
        neck_top_w = int(head_r * 0.30)
        neck_bot_w = int(head_r * 0.52)
        neck_y0 = head_cy + int(head_r * 0.72)
        neck_y1 = head_cy + int(head_r * 1.30)
        td.polygon(
            [
                (scx - neck_top_w, neck_y0),
                (scx + neck_top_w, neck_y0),
                (scx + neck_bot_w, neck_y1),
                (scx - neck_bot_w, neck_y1),
            ],
            fill=neck_fill,
        )
        # Shirt shoulders fill the tile bottom, drawn after the neck so
        # its base tucks into the collar; top edge sits below the chin.
        td.ellipse(
            [
                scx - torso_w,
                int(th * 0.70),
                scx + torso_w,
                int(th * 1.08),
            ],
            fill=shirts[i],
        )
        # Chin shadow: small darker-skin ellipse under the chin, over
        # the neck, just before the face covers its top edge.
        shadow_fill = tuple(int(c * 0.85) for c in skins[i])
        shadow_cy = head_cy + int(head_r * 0.95)
        td.ellipse(
            [
                scx - int(head_r * 0.34),
                shadow_cy - int(head_r * 0.15),
                scx + int(head_r * 0.34),
                shadow_cy + int(head_r * 0.15),
            ],
            fill=shadow_fill,
        )
        if i == 0:
            # Ears for You: darker-skin ellipses at the head sides, drawn
            # before the face so only the outer half protrudes.
            ear_fill = tuple(int(c * 0.88) for c in skins[i])
            ear_rx, ear_ry = int(head_r * 0.16), int(head_r * 0.22)
            ear_cy = head_cy + int(head_r * 0.1)
            for ear_cx in (scx - head_r, scx + head_r):
                td.ellipse(
                    [
                        ear_cx - ear_rx,
                        ear_cy - ear_ry,
                        ear_cx + ear_rx,
                        ear_cy + ear_ry,
                    ],
                    fill=ear_fill,
                )
        td.ellipse(
            [scx - head_r, head_cy - head_r, scx + head_r, head_cy + head_r],
            fill=skins[i],
        )
        if i == 0:
            # Crew collar line on the teal shirt, wrapping the neck base.
            collar_r_x = int(head_r * 0.55)
            collar_r_y = int(head_r * 0.38)
            collar_cy = head_cy + int(head_r * 1.22)
            td.arc(
                [
                    scx - collar_r_x,
                    collar_cy - collar_r_y,
                    scx + collar_r_x,
                    collar_cy + collar_r_y,
                ],
                0,
                180,
                fill=(10, 105, 98),
                width=max(4, int(head_r * 0.06)),
            )
        else:
            # Collar arc on the navy shirt, wrapping the widened
            # neck base the same way the crew collar wraps You neck.
            collar_r_x = int(head_r * 0.55)
            collar_r_y = int(head_r * 0.38)
            collar_cy = head_cy + int(head_r * 1.22)
            td.arc(
                [
                    scx - collar_r_x,
                    collar_cy - collar_r_y,
                    scx + collar_r_x,
                    collar_cy + collar_r_y,
                ],
                0,
                180,
                fill=(22, 44, 104),
                width=max(4, int(head_r * 0.06)),
            )
            # Round54 V6: no pocket-square diamond on the navy shirt.
        # Facial features: You gets round dot eyes (rx == ry), Friend
        # gets narrower oval eyes (rx smaller, ry taller), so the two
        # figures read as distinct eye shapes even at xs size.
        feature_col = (38, 30, 26)
        if i == 0:
            eye_rx, eye_ry = int(head_r * 0.10), int(head_r * 0.10)
        else:
            eye_rx, eye_ry = int(head_r * 0.06), int(head_r * 0.15)
        eye_cy = head_cy - int(head_r * 0.08)
        for eye_cx in (scx - int(head_r * 0.36), scx + int(head_r * 0.36)):
            td.ellipse(
                [eye_cx - eye_rx, eye_cy - eye_ry, eye_cx + eye_rx, eye_cy + eye_ry],
                fill=feature_col,
            )
        if i == 0:
            # You: slight closed-mouth smile (small, thin arc).
            smile_r_x, smile_r_y = int(head_r * 0.30), int(head_r * 0.36)
            smile_cy = head_cy + int(head_r * 0.22)
            td.arc(
                [
                    scx - smile_r_x,
                    smile_cy - smile_r_y,
                    scx + smile_r_x,
                    smile_cy + smile_r_y,
                ],
                15,
                165,
                fill=feature_col,
                width=max(3, int(head_r * 0.038)),
            )
        else:
            # Friend: open smile (filled mouth cap plus a thicker arc).
            smile_r_x, smile_r_y = int(head_r * 0.42), int(head_r * 0.40)
            smile_cy = head_cy + int(head_r * 0.16)
            mouth_box = [
                scx - smile_r_x,
                smile_cy - smile_r_y,
                scx + smile_r_x,
                smile_cy + smile_r_y,
            ]
            td.chord(mouth_box, 15, 165, fill=(74, 42, 36))
            td.arc(
                mouth_box,
                15,
                165,
                fill=feature_col,
                width=max(5, int(head_r * 0.085)),
            )
        # Bottom-left participant label chip.
        label = labels[i]
        chip_w = int(td.textlength(label, font=chip_font) + (56 if xs else 36))
        chip_x = 28 if xs else 20
        chip_y = th - chip_h - (28 if xs else 20)
        td.rounded_rectangle(
            [chip_x, chip_y, chip_x + chip_w, chip_y + chip_h], 14, fill=(6, 18, 16)
        )
        td.text(
            (chip_x + chip_w // 2, chip_y + chip_h // 2 + 2),
            label,
            font=chip_font,
            fill=(210, 250, 244),
            anchor="mm",
        )
        mask = Image.new("L", (tw, th), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, tw - 1, th - 1], 24, fill=255)
        tile.putalpha(mask)
        img.alpha_composite(tile, (tx, ty))
    d = ImageDraw.Draw(img)
    # Control bar below the tiles, inside the tiled area: mic and camera
    # glyph pills, then Next and Stop text pills.
    bar_y = ty + th + int(h * 0.035)
    pill_h = int(h * (0.10 if hero else 0.085))
    glyph_w = int(w * 0.075)
    text_font = mono(72) if xs else mono(28)
    pill_gap = 32 if xs else 24
    widths = [
        glyph_w,
        glyph_w,
        int(d.textlength("Next", font=text_font) + (64 if xs else 44)),
        int(d.textlength("Stop", font=text_font) + (64 if xs else 44)),
    ]
    total_w = sum(widths) + pill_gap * (len(widths) - 1)
    px = cx - total_w // 2
    k = pill_h / 85.0
    for i, pw in enumerate(widths):
        pcx, pcy = px + pw // 2, bar_y + pill_h // 2
        if i == 3:
            fill, txt_col = (244, 63, 94), (255, 255, 255)
        else:
            fill, txt_col = (32, 32, 38), TEXT
        d.rounded_rectangle(
            [px, bar_y, px + pw, bar_y + pill_h],
            pill_h // 2,
            fill=fill,
            outline=PANEL_BORDER,
            width=2,
        )
        if i == 0:  # mic glyph: capsule + cradle arc + stem
            d.rounded_rectangle(
                [pcx - 10 * k, pcy - 24 * k, pcx + 10 * k, pcy + 6 * k],
                int(10 * k),
                fill=txt_col,
            )
            d.arc(
                [pcx - 20 * k, pcy - 6 * k, pcx + 20 * k, pcy + 26 * k],
                0,
                180,
                fill=txt_col,
                width=max(2, int(5 * k)),
            )
            d.line(
                [(pcx, pcy + 20 * k), (pcx, pcy + 28 * k)],
                fill=txt_col,
                width=max(2, int(5 * k)),
            )
        elif i == 1:  # camera glyph: body + lens wedge
            d.rounded_rectangle(
                [pcx - 24 * k, pcy - 14 * k, pcx + 8 * k, pcy + 14 * k],
                int(6 * k),
                fill=txt_col,
            )
            d.polygon(
                [
                    (pcx + 8 * k, pcy - 10 * k),
                    (pcx + 26 * k, pcy - 20 * k),
                    (pcx + 26 * k, pcy + 20 * k),
                    (pcx + 8 * k, pcy + 10 * k),
                ],
                fill=txt_col,
            )
        elif i == 2:
            d.text((pcx, pcy + 1), "Next", font=text_font, fill=txt_col, anchor="mm")
        else:
            d.text((pcx, pcy + 1), "Stop", font=text_font, fill=txt_col, anchor="mm")
        px += pw + pill_gap
    return img


def cover_porla(w, h, detail="full"):
    accent = (56, 189, 248)
    hero = is_hero(w, h)
    xs = detail == "xs" or w <= 448
    img = canvas(w, h, *CANVAS_TINTS["porla"]).convert("RGBA")
    # Phone device frame centered; hero and xs frames are wider.
    phone_w = 0.58 if hero or xs else 0.44
    dev_w = int(w * phone_w)
    dev_h = h - (48 if hero else 120)
    dev_x0 = (w - dev_w) // 2
    dev_y0 = (h - dev_h) // 2
    dev_x1, dev_y1 = dev_x0 + dev_w, dev_y0 + dev_h
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle(
        [dev_x0 + 8, dev_y0 + 22, dev_x1 + 8, dev_y1 + 22], 52, fill=(0, 0, 0, 110)
    )
    img.alpha_composite(shadow)
    d = ImageDraw.Draw(img)
    # Side keys on the device edge.
    d.rounded_rectangle(
        [dev_x0 - 5, dev_y0 + 150, dev_x0 + 3, dev_y0 + 230], 4, fill=(52, 52, 60)
    )
    d.rounded_rectangle(
        [dev_x0 - 5, dev_y0 + 250, dev_x0 + 3, dev_y0 + 310], 4, fill=(52, 52, 60)
    )
    d.rounded_rectangle(
        [dev_x0, dev_y0, dev_x1, dev_y1],
        52,
        fill=(14, 14, 18),
        outline=(52, 52, 60),
        width=3,
    )
    inset = 12 if hero else 16
    sx0, sy0, sx1, sy1 = dev_x0 + inset, dev_y0 + inset, dev_x1 - inset, dev_y1 - inset
    d.rounded_rectangle(
        [sx0, sy0, sx1, sy1], 40, fill=PANEL_FILL, outline=PANEL_BORDER, width=2
    )
    scr_cx = (sx0 + sx1) // 2
    # Notch bar + status dots.
    notch_w = int((sx1 - sx0) * 0.36)
    d.rounded_rectangle(
        [scr_cx - notch_w // 2, sy0 + 14, scr_cx + notch_w // 2, sy0 + 34],
        10,
        fill=(8, 8, 10),
    )
    for i, col in enumerate([MUTED, accent, MUTED]):
        dcx = sx1 - 92 + i * 34
        d.ellipse([dcx - 7, sy0 + 17, dcx + 7, sy0 + 31], fill=col)
    pad = 32 if hero else 36
    ix0, ix1 = sx0 + pad, sx1 - pad
    inner_w = ix1 - ix0
    # Chat header: avatar P, name, kind.
    head_y0 = sy0 + (48 if hero else 58)
    av_r = 24 if hero else 26
    avx, avy = ix0 + av_r, head_y0 + av_r
    d.ellipse([avx - av_r, avy - av_r, avx + av_r, avy + av_r], fill=accent)
    d.text(
        (avx, avy + 2),
        "P",
        font=sans(34 if hero else 36, bold=True),
        fill=(8, 20, 28),
        anchor="mm",
    )
    name_x = ix0 + 2 * av_r + 24
    d.text(
        (name_x, head_y0 + 24),
        "Porla bot",
        font=sans(44 if xs else (34 if hero else 36), bold=True),
        fill=TEXT,
        anchor="lm",
    )
    if not xs:
        d.text(
            (name_x, head_y0 + (54 if hero else 62)),
            "bot",
            font=sans(30),
            fill=MUTED,
            anchor="lm",
        )
    head_h = 78 if hero else 84
    divider_y = head_y0 + head_h
    d.line([(ix0, divider_y), (ix1, divider_y)], fill=PANEL_BORDER, width=2)
    # Real Porla welcome copy, wrapped to the screen width.
    bubble_lines = [
        ["Porla frilanserlik", "kurslariga xush kelibsiz!"],
        ["Boshlash uchun Start", "tugmasini bosing!"],
    ]
    f_bubble = sans(44 if xs else (30 if hero else 32))
    bubble_h = 150 if xs else (92 if hero else 132)
    bubble_gap = 10 if hero else 24
    y = divider_y + (14 if hero else 22)
    for lines in bubble_lines:
        bw = int(max(text_width(d, line, f_bubble) for line in lines) + 56)
        bw = min(bw, inner_w)
        d.rounded_rectangle([ix0, y, ix0 + bw, y + bubble_h], 24, fill=(30, 32, 40))
        line_h = 58 if xs else (34 if hero else 46)
        total_h = line_h * len(lines)
        ly = y + (bubble_h - total_h) // 2
        for line in lines:
            d.text(
                (ix0 + 28, ly + line_h // 2),
                line,
                font=f_bubble,
                fill=TEXT,
                anchor="lm",
            )
            ly += line_h
        y += bubble_h + bubble_gap
    # Start pill.
    pill_h = 54 if hero else 68
    pill_w = 220 if hero else 240
    pill_y = y - bubble_gap + (12 if hero else 28)
    d.rounded_rectangle(
        [ix0, pill_y, ix0 + pill_w, pill_y + pill_h], pill_h // 2, fill=accent
    )
    d.text(
        (ix0 + pill_w // 2, pill_y + pill_h // 2 + 1),
        "Start",
        font=sans(48 if xs else 36, bold=True),
        fill=(8, 20, 28),
        anchor="mm",
    )
    # Message input bar anchored at the screen bottom.
    input_h = 56 if hero else 60
    input_y = sy1 - (20 if hero else 24) - input_h
    # Inline keyboard: 2x2 dark buttons above the input bar.
    btn_h = 52 if hero else 64
    btn_gap = 12 if hero else 14
    kb_bottom = input_y - (16 if hero else 18)
    kb_top = kb_bottom - (2 * btn_h + btn_gap)
    labels = ["Courses", "Quiz", "Progress", "Mentor"]
    btn_w = (inner_w - btn_gap) // 2
    f_btn = sans(42 if xs else 30, bold=True)
    for i, label in enumerate(labels):
        bx = ix0 + (i % 2) * (btn_w + btn_gap)
        by = kb_top + (i // 2) * (btn_h + btn_gap)
        d.rounded_rectangle(
            [bx, by, bx + btn_w, by + btn_h],
            14,
            fill=(34, 36, 44),
            outline=PANEL_BORDER,
            width=2,
        )
        d.text(
            (bx + btn_w // 2, by + btn_h // 2 + 1),
            label,
            font=f_btn,
            fill=TEXT,
            anchor="mm",
        )
    d.rounded_rectangle(
        [ix0, input_y, ix1, input_y + input_h],
        input_h // 2,
        fill=(30, 32, 40),
        outline=PANEL_BORDER,
        width=2,
    )
    if not xs:
        d.text(
            (ix0 + 36, input_y + input_h // 2 + 1),
            "Message",
            font=sans(30),
            fill=MUTED,
            anchor="lm",
        )
    scx, scy, sr = ix1 - 42, input_y + input_h // 2, 22
    d.ellipse([scx - sr, scy - sr, scx + sr, scy + sr], fill=accent)
    d.polygon(
        [(scx - 10, scy - 10), (scx + 12, scy), (scx - 10, scy + 10), (scx - 5, scy)],
        fill=(8, 20, 28),
    )
    return img


def cover_aimerge(w, h, detail="full"):
    accent = (167, 139, 250)
    hero = is_hero(w, h)
    xs = detail == "xs" or w <= 448
    box = panel_box(w, h, kind="aimerge")
    x0, y0, x1, y1 = box
    img = canvas(w, h, *CANVAS_TINTS["aimerge"]).convert("RGBA")
    d = panel_frame(img, box)
    pad = 48
    cx = (x0 + x1) // 2
    col_gap = 48
    col_w = ((x1 - x0) - 2 * pad - col_gap) // 2
    left_x0 = x0 + pad
    right_x0 = cx + col_gap // 2
    head_y = y0 + 52
    d.text(
        (left_x0, head_y),
        "OURS",
        font=mono(48 if xs else 30, bold=True),
        fill=(251, 160, 175),
        anchor="lm",
    )
    d.text(
        (right_x0, head_y),
        "THEIRS",
        font=mono(48 if xs else 30, bold=True),
        fill=(150, 185, 245),
        anchor="lm",
    )
    merged_h = 215 if hero else 240
    merged_top = y1 - merged_h
    # Center divider between the two columns.
    d.line([(cx, head_y + 30), (cx, merged_top - 24)], fill=PANEL_BORDER, width=2)
    # Abstract code bars: rose-tinted left, blue-tinted right.
    bars_y0 = head_y + 48
    bars_bottom = merged_top - 40
    n_bars = 4 if hero else 5
    bar_h = 22 if hero else 26
    left_fracs = [0.85, 0.58, 0.96, 0.44, 0.72][:n_bars]
    right_fracs = [0.66, 0.94, 0.5, 0.8, 0.6][:n_bars]
    left_cols = [(158, 74, 92), (190, 90, 108)]
    right_cols = [(76, 110, 165), (96, 132, 190)]
    if n_bars > 1:
        step = (bars_bottom - bar_h - bars_y0) // (n_bars - 1)
    else:
        step = 0
    indents = [0, 36, 0, 52, 24]
    for i in range(n_bars):
        by = bars_y0 + i * step
        ind = indents[i % len(indents)]
        lw = int(col_w * left_fracs[i]) - ind
        d.rounded_rectangle(
            [left_x0 + ind, by, left_x0 + ind + lw, by + bar_h],
            8,
            fill=left_cols[i % 2],
        )
        rw = int(col_w * right_fracs[i]) - ind
        d.rounded_rectangle(
            [right_x0 + ind, by, right_x0 + ind + rw, by + bar_h],
            8,
            fill=right_cols[i % 2],
        )
    # Center violet sparkle with a check.
    spark_cy = bars_y0 + (bars_bottom - bars_y0) // 2
    sv, sh = 58, 22
    spark_pts = [
        (cx, spark_cy - sv),
        (cx + sh, spark_cy - sh),
        (cx + sv, spark_cy),
        (cx + sh, spark_cy + sh),
        (cx, spark_cy + sv),
        (cx - sh, spark_cy + sh),
        (cx - sv, spark_cy),
        (cx - sh, spark_cy - sh),
    ]
    d.ellipse([cx - 72, spark_cy - 72, cx + 72, spark_cy + 72], fill=PANEL_FILL)
    d.polygon(spark_pts, fill=accent)
    check(d, cx - 20, spark_cy - 14, (24, 18, 36), size=40)
    # Merged block: violet-gray bars plus the AI proposal label.
    d.rounded_rectangle(
        [left_x0, merged_top, x1 - pad, y1 - pad],
        18,
        fill=(30, 28, 38),
        outline=PANEL_BORDER,
        width=2,
    )
    d.text(
        (left_x0 + 32, merged_top + 38),
        "AI proposal",
        font=mono(48 if xs else 30),
        fill=accent,
        anchor="lm",
    )
    merged_w = (x1 - pad) - left_x0 - 64
    merged_fracs = [0.55, 0.82, 0.4]
    m_bar_h = 20 if hero else 24
    m_step = 34 if hero else 40
    for i, frac in enumerate(merged_fracs):
        by = merged_top + 74 + i * m_step
        bw = int(merged_w * frac)
        d.rounded_rectangle(
            [left_x0 + 32, by, left_x0 + 32 + bw, by + m_bar_h], 8, fill=(125, 115, 155)
        )
    return img


COVERS = {
    "aicom": cover_aicom,
    "qblog": cover_qblog,
    "xcall": cover_xcall,
    "porla": cover_porla,
    "aimerge": cover_aimerge,
}


SIZES = {
    "std": (1600, 1000),
    "md": (1024, 640),
    "sm": (828, 518),
    "xs": (448, 280),
    "hero": (1600, 686),
    "hero-md": (896, 384),
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in COVERS.items():
        std = fn(1600, 1000).convert("RGB")
        xs_source = fn(1600, 1000, detail="xs").convert("RGB")
        hero = fn(1600, 686).convert("RGB")
        renditions = [
            (f"{name}.webp", std, "std"),
            (f"{name}-md.webp", std.resize(SIZES["md"], Image.LANCZOS), "md"),
            (f"{name}-sm.webp", std.resize(SIZES["sm"], Image.LANCZOS), "sm"),
            (f"{name}-xs.webp", xs_source.resize(SIZES["xs"], Image.LANCZOS), "xs"),
            (f"{name}-hero.webp", hero, "hero"),
            (
                f"{name}-hero-md.webp",
                hero.resize(SIZES["hero-md"], Image.LANCZOS),
                "hero-md",
            ),
        ]
        for filename, rend, size_key in renditions:
            assert rend.size == SIZES[size_key], (
                f"{filename}: {rend.size} != {SIZES[size_key]}"
            )
            out = OUT / filename
            rend.save(out, "WEBP", quality=85)
            print(f"{out} {rend.size}")


if __name__ == "__main__":
    main()
