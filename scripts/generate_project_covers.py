"""Generate evidence-style project cover images (1600x1000, 1600x686 + 828w small WebP).

Each cover shows the real product surface (terminal, browser, call, chat)
rendered with PIL, on a shared dark canvas with one accent color.
Hero variants (``*-hero.webp``, 1600x686, ~21:9) are composed for that
frame (panel inset ~48px sides / ~36px top-bottom), not center-crops.
Run: uv run --with pillow python scripts/generate_project_covers.py
"""

import math
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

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
    if is_hero(w, h):
        return (48, 36, w - 48, h - 36)
    return (180, 150, w - 180, h - 150)


def canvas(w, h):
    img = Image.new("RGB", (w, h))
    top, bottom = (20, 20, 22), (12, 12, 14)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(h - 1, 1)
        c = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        d.line([(0, y), (w, y)], fill=c)
    return img


def panel(img, header_title, accent, box, header="window"):
    w, h = img.size
    x0, y0, x1, y1 = box
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle([x0 + 8, y0 + 22, x1 + 8, y1 + 22], 28, fill=(0, 0, 0, 110))
    img.alpha_composite(shadow)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box, 28, fill=PANEL_FILL, outline=PANEL_BORDER, width=2)
    cy = y0 + HEADER_H // 2
    if header == "chat":
        # Chat header: avatar circle, name + kind, thin divider.
        avx, r = x0 + 92, 27
        d.ellipse([avx - r, cy - r, avx + r, cy + r], fill=accent)
        d.text(
            (avx, cy + 2),
            "P",
            font=sans(36, bold=True),
            fill=(8, 20, 28),
            anchor="mm",
        )
        d.text(
            (x0 + 140, y0 + 30),
            header_title,
            font=sans(31, bold=True),
            fill=TEXT,
            anchor="lm",
        )
        d.text((x0 + 140, y0 + 60), "bot", font=sans(22), fill=MUTED, anchor="lm")
    elif header == "browser":
        # Browser bar: chevrons + centered URL pill with lock dot.
        for i, glyph in enumerate(["‹", "›"]):
            d.text(
                (x0 + 72 + i * 52, cy + 2),
                glyph,
                font=sans(46, bold=True),
                fill=MUTED,
                anchor="mm",
            )
        pill_w, pill_h = 560, 46
        pcx = (x0 + x1) // 2
        d.rounded_rectangle(
            [pcx - pill_w // 2, cy - pill_h // 2, pcx + pill_w // 2, cy + pill_h // 2],
            pill_h // 2,
            fill=(28, 28, 33),
            outline=PANEL_BORDER,
            width=2,
        )
        f = mono(28)
        tw = text_width(d, header_title, f)
        tx = pcx - tw // 2
        d.ellipse([tx - 30, cy - 7, tx - 16, cy + 7], fill=MUTED)
        d.text((tx, cy + 1), header_title, font=f, fill=TEXT, anchor="lm")
    else:
        # window header (traffic lights + title + accent tick)
        for i, col in enumerate([(244, 63, 94), (245, 158, 11), (52, 211, 153)]):
            cx, cyy = x0 + 58 + i * 52, y0 + 39
            d.ellipse([cx - 15, cyy - 15, cx + 15, cyy + 15], fill=col)
        d.text(
            (x0 + 230, y0 + 39), header_title, font=mono(32), fill=MUTED, anchor="lm"
        )
        d.line(
            [(x0 + 48, y0 + HEADER_H), (x1 - 48, y0 + HEADER_H)],
            fill=PANEL_BORDER,
            width=2,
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


def silhouette(img, cx, cy, scale, head_fill, body_fill):
    d = ImageDraw.Draw(img)
    r = int(58 * scale)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=head_fill)
    bw, bh = int(150 * scale), int(105 * scale)
    top = cy + int(38 * scale)
    d.pieslice([cx - bw, top, cx + bw, top + 2 * bh], 180, 360, fill=body_fill)
    d.rectangle([cx - bw, top + bh - 2, cx + bw, top + bh + 40], fill=body_fill)


def cover_aicom(w, h):
    accent = (52, 211, 153)
    hero = is_hero(w, h)
    box = panel_box(w, h)
    x0, ct, x1, y1 = content_box(box)
    ch = y1 - ct
    img = canvas(w, h).convert("RGBA")
    d = panel(img, "aicom — terminal", accent, box)
    x = x0 + 90
    # Example from the aicom README (olllayor/aicom).
    lines = [
        ("$ git add src/auth.ts", TEXT, None),
        ("$ aicom", TEXT, None),
        ("feat: add JWT authentication to user service", accent, "check"),
        ("1 file changed, 45 insertions(+), 3 deletions(-)", MUTED, None),
    ]
    f = fit_font(
        d,
        max((s for s, _, _ in lines), key=len),
        lambda s: mono(s),
        (x1 - 48) - (x + 58),
        34 if hero else 38,
        minimum=30,
    )
    fracs = [0.12, 0.34, 0.56, 0.80] if hero else [0.12, 0.29, 0.46, 0.62]
    for frac, (s, col, kind) in zip(fracs, lines, strict=True):
        y = ct + int(ch * frac)
        if kind == "check":
            check(d, x, y - 16, col)
            d.text((x + 58, y), s, font=f, fill=col, anchor="lm")
        else:
            d.text((x, y), s, font=f, fill=col, anchor="lm")
    if not hero:
        # Small diff bars right side, lower area (standard frame only).
        bx = x1 - 400
        for i, (bw, col) in enumerate([(300, accent), (190, accent), (250, ROSE)]):
            y = y1 - 140 + i * 44
            d.rounded_rectangle([bx, y, bx + bw, y + 20], 10, fill=col)
    return img


def cover_qblog(w, h):
    accent = (245, 158, 11)
    hero = is_hero(w, h)
    box = panel_box(w, h, kind="qblog")
    x0, ct, x1, y1 = content_box(box)
    ch = y1 - ct
    img = canvas(w, h).convert("RGBA")
    d = panel(img, "ollayor.uz", accent, box, header="browser")
    x = x0 + 90
    d.text(
        (x, ct + int(ch * (0.13 if hero else 0.16))),
        "hey! i'm ollayor",
        font=serif_bold(76 if hero else 92),
        fill=TEXT,
        anchor="lm",
    )
    d.text(
        (x, ct + int(ch * (0.27 if hero else 0.31))),
        "i break things, fix them, then break them better.",
        font=fit_font(
            d,
            "i break things, fix them, then break them better.",
            lambda s: sans(s),
            (x1 - 90) - x,
            34 if hero else 38,
        ),
        fill=MUTED,
        anchor="lm",
    )
    rows = [
        ("aicom (i hate writing commit messages)", "Oct 2025"),
        ("Payment Systems: the simple map, the messy details", "Sep 2024"),
    ]
    row_h = 84 if hero else 96
    gap = max(24, int(ch * (0.045 if hero else 0.06)))
    ry = ct + int(ch * (0.40 if hero else 0.46))
    for title, date in rows:
        f = fit_font(
            d,
            title,
            lambda s: sans(s, bold=True),
            (x1 - 90 - 150) - (x + 54),
            32 if hero else 35,
            minimum=30,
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
        if text_width(d, title, f) < (x1 - 90 - 150) - (x + 54):
            d.text(
                (x1 - 130, ry + row_h // 2),
                date,
                font=mono(32),
                fill=MUTED,
                anchor="rm",
            )
        ry += row_h + gap
    return img


def cover_xcall(w, h):
    # No window chrome: tiles + wordmark direct on canvas.
    accent = (45, 212, 191)
    hero = is_hero(w, h)
    img = canvas(w, h).convert("RGBA")
    d = ImageDraw.Draw(img)
    cx = w // 2
    word_y = int(h * (0.18 if hero else 0.26))
    d.text((cx, word_y), "xCall.", font=sans(104, bold=True), fill=accent, anchor="mm")
    d.text(
        (cx, word_y + (64 if hero else 92)),
        "WebRTC · P2P",
        font=mono(36),
        fill=MUTED,
        anchor="mm",
    )
    # two video tiles
    tw, th, gap = 472, (196 if hero else 248), 48
    ty = int(h * (0.38 if hero else 0.43))
    tx0 = cx - tw - gap // 2
    for i in range(2):
        tx = tx0 + i * (tw + gap)
        tile = grad_tile(tw, th, (18, 58, 54), (10, 36, 34)).convert("RGBA")
        silhouette(
            tile,
            tw // 2,
            int(th * 0.42),
            0.85 if hero else 1.0,
            (27, 99, 92),
            (20, 78, 72),
        )
        mask = Image.new("L", (tw, th), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, tw - 1, th - 1], 24, fill=255)
        tile.putalpha(mask)
        img.alpha_composite(tile, (tx, ty))
    d = ImageDraw.Draw(img)
    # control circles: mic, camera, phone, end
    ccy = int(h * (0.83 if hero else 0.786))
    for i in range(4):
        ccx = cx + int((i - 1.5) * 170)
        fill = (244, 63, 94) if i == 3 else (32, 32, 38)
        d.ellipse(
            [ccx - 42, ccy - 42, ccx + 42, ccy + 42],
            fill=fill,
            outline=PANEL_BORDER,
            width=2,
        )
        # minimal glyphs
        if i == 0:  # mic capsule + stem
            d.rounded_rectangle([ccx - 10, ccy - 24, ccx + 10, ccy + 6], 10, fill=TEXT)
            d.arc([ccx - 20, ccy - 6, ccx + 20, ccy + 26], 0, 180, fill=TEXT, width=5)
            d.line([(ccx, ccy + 20), (ccx, ccy + 28)], fill=TEXT, width=5)
        elif i == 1:  # camera
            d.rounded_rectangle([ccx - 24, ccy - 14, ccx + 8, ccy + 14], 6, fill=TEXT)
            d.polygon(
                [
                    (ccx + 8, ccy - 10),
                    (ccx + 26, ccy - 20),
                    (ccx + 26, ccy + 20),
                    (ccx + 8, ccy + 10),
                ],
                fill=TEXT,
            )
        elif i == 2:  # phone handset: pieslice ring segment + end knobs
            d.pieslice([ccx - 30, ccy - 30, ccx + 30, ccy + 30], 110, 330, fill=TEXT)
            d.ellipse([ccx - 18, ccy - 18, ccx + 18, ccy + 18], fill=(32, 32, 38))
            for ang in (110, 330):
                a = math.radians(ang)
                ex, ey = ccx + 25 * math.cos(a), ccy + 25 * math.sin(a)
                d.ellipse([ex - 12, ey - 10, ex + 12, ey + 10], fill=TEXT)
        else:  # end: handset arc inverted (hang-up)
            d.pieslice(
                [ccx - 30, ccy - 30, ccx + 30, ccy + 30], 290, 510, fill=(255, 255, 255)
            )
            d.ellipse([ccx - 18, ccy - 18, ccx + 18, ccy + 18], fill=(244, 63, 94))
            for ang in (290, 150):
                a = math.radians(ang)
                ex, ey = ccx + 25 * math.cos(a), ccy + 25 * math.sin(a)
                d.ellipse([ex - 12, ey - 10, ex + 12, ey + 10], fill=(255, 255, 255))
    return img


def cover_porla(w, h):
    accent = (56, 189, 248)
    hero = is_hero(w, h)
    box = panel_box(w, h)
    x0, ct, x1, y1 = content_box(box)
    ch = y1 - ct
    img = canvas(w, h).convert("RGBA")
    d = panel(img, "Porla bot", accent, box, header="chat")
    x = x0 + 90
    # Real Porla welcome copy.
    bubbles = [
        "Porla frilanserlik kurslariga xush kelibsiz!",
        "Boshlash uchun Start tugmasini bosing!",
    ]
    bubble_h = 88 if hero else 100
    gap = max(24, int(ch * 0.09))
    y = ct + int(ch * (0.16 if hero else 0.18))
    max_text_w = (x1 - 90) - (x + 72)
    for text in bubbles:
        f = fit_font(
            d, text, lambda s: sans(s), max_text_w, 34 if hero else 36, minimum=30
        )
        bw = int(text_width(d, text, f) + 72)
        d.rounded_rectangle([x, y, x + bw, y + bubble_h], 24, fill=(30, 32, 40))
        d.text((x + 36, y + bubble_h // 2), text, font=f, fill=TEXT, anchor="lm")
        y += bubble_h + gap
    # accent start pill
    pill_y = y + 8
    d.rounded_rectangle(
        [x, pill_y, x + 220, pill_y + (76 if hero else 84)], 42, fill=accent
    )
    d.text(
        (x + 110, pill_y + (38 if hero else 42)),
        "Start",
        font=sans(40, bold=True),
        fill=(8, 20, 28),
        anchor="mm",
    )
    # bottom message input bar with accent send circle
    bar_h = 64
    bar_y = y1 - (84 if hero else 92)
    d.rounded_rectangle(
        [x, bar_y, x1 - 90, bar_y + bar_h],
        bar_h // 2,
        fill=(30, 32, 40),
        outline=PANEL_BORDER,
        width=2,
    )
    d.text(
        (x + 44, bar_y + bar_h // 2 + 1),
        "Message",
        font=sans(30),
        fill=MUTED,
        anchor="lm",
    )
    scx, scy, sr = x1 - 90 - 46, bar_y + bar_h // 2, 24
    d.ellipse([scx - sr, scy - sr, scx + sr, scy + sr], fill=accent)
    d.polygon(
        [(scx - 11, scy - 11), (scx + 13, scy), (scx - 11, scy + 11), (scx - 5, scy)],
        fill=(8, 20, 28),
    )
    return img


def cover_aimerge(w, h):
    accent = (167, 139, 250)
    hero = is_hero(w, h)
    box = panel_box(w, h)
    x0, ct, x1, y1 = content_box(box)
    ch = y1 - ct
    img = canvas(w, h).convert("RGBA")
    d = panel(img, "aimerge — terminal", accent, box)
    x = x0 + 90
    lines = [
        ("$ git merge feature-a", TEXT, 0, None),
        ("CONFLICT (content): in example.txt", ROSE, 0, None),
        (">>> AI proposal: line changed", MUTED, 0, None),
        ("by main and feature-a", MUTED, 80, None),
        ("applied — conflict resolved", accent, 58, "check"),
    ]
    f = fit_font(
        d,
        max((s for s, _, _, _ in lines), key=len),
        lambda s: mono(s),
        (x1 - 48) - x,
        34 if hero else 40,
        minimum=30,
    )
    fracs = [0.09, 0.28, 0.47, 0.64, 0.84] if hero else [0.10, 0.28, 0.46, 0.62, 0.82]
    for frac, (s, col, indent, kind) in zip(fracs, lines, strict=True):
        y = ct + int(ch * frac)
        if kind == "check":
            check(d, x, y - 18, col)
            d.text((x + indent, y), s, font=f, fill=col, anchor="lm")
        else:
            d.text((x + indent, y), s, font=f, fill=col, anchor="lm")
    return img


COVERS = {
    "aicom": cover_aicom,
    "qblog": cover_qblog,
    "xcall": cover_xcall,
    "porla": cover_porla,
    "aimerge": cover_aimerge,
}

SIZES = [(1600, 1000, ""), (1600, 686, "-hero")]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in COVERS.items():
        for w, h, suffix in SIZES:
            img = fn(w, h).convert("RGB")
            out = OUT / f"{name}{suffix}.webp"
            img.save(out, "WEBP", quality=85)
            print(f"{out} {img.size}")
            # small variant: 828w, same aspect (828x518 std, 828x355 hero)
            sm_size = (828, 355) if suffix else (828, 518)
            sm = img.resize(sm_size, Image.LANCZOS)
            sm_out = OUT / f"{name}{suffix}-sm.webp"
            sm.save(sm_out, "WEBP", quality=85)
            print(f"{sm_out} {sm.size}")


if __name__ == "__main__":
    main()
