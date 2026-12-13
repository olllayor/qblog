"""Generate evidence-style project cover images (1600x1000 WebP).

Each cover shows the real product surface (terminal, browser, call, chat)
rendered with PIL, on a shared dark canvas with one accent color.
Run: uv run --with pillow python scripts/generate_project_covers.py
"""

import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1600, 1000
OUT = Path(__file__).resolve().parent.parent / "static" / "projects"

PANEL = (180, 150, 1420, 850)
PANEL_FILL = (23, 23, 27)
PANEL_BORDER = (38, 38, 43)
TEXT = (226, 226, 230)
MUTED = (148, 148, 156)
ROSE = (251, 113, 133)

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


def canvas():
    img = Image.new("RGB", (W, H))
    top, bottom = (20, 20, 22), (12, 12, 14)
    px = img.load()
    for y in range(H):
        t = y / (H - 1)
        c = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(W):
            px[x, y] = c
    return img


def panel(draw_img, header_title, accent):
    x0, y0, x1, y1 = PANEL
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle([x0 + 8, y0 + 22, x1 + 8, y1 + 22], 28, fill=(0, 0, 0, 110))
    draw_img.alpha_composite(shadow)
    d = ImageDraw.Draw(draw_img)
    d.rounded_rectangle(PANEL, 28, fill=PANEL_FILL, outline=PANEL_BORDER, width=2)
    # window header
    d.line([(x0, y0 + 78), (x1, y0 + 78)], fill=PANEL_BORDER, width=2)
    for i, col in enumerate([(244, 63, 94), (245, 158, 11), (52, 211, 153)]):
        cx, cy = x0 + 58 + i * 52, y0 + 39
        d.ellipse([cx - 15, cy - 15, cx + 15, cy + 15], fill=col)
    d.text((x0 + 230, y0 + 39), header_title, font=mono(32), fill=MUTED, anchor="lm")
    d.line([(x0 + 48, y0 + 78), (x1 - 48, y0 + 78)], fill=PANEL_BORDER, width=2)
    # accent tick under header left
    d.rounded_rectangle([x0 + 48, y0 + 78, x0 + 148, y0 + 84], 3, fill=accent)
    return d


def check(d, x, y, color, size=34):
    """Draw a checkmark glyph manually (font coverage varies)."""
    w = size
    pts = [(x, y + w * 0.45), (x + w * 0.38, y + w * 0.85), (x + w, y - w * 0.25)]
    d.line(pts, fill=color, width=7, joint="curve")


def text_width(d, s, font):
    return d.textlength(s, font=font)


def grad_tile(w, h, top, bottom):
    tile = Image.new("RGB", (w, h))
    px = tile.load()
    for y in range(h):
        t = y / max(h - 1, 1)
        c = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(w):
            px[x, y] = c
    return tile


def silhouette(img, cx, cy, scale, head_fill, body_fill):
    d = ImageDraw.Draw(img)
    r = int(58 * scale)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=head_fill)
    bw, bh = int(150 * scale), int(105 * scale)
    top = cy + int(38 * scale)
    d.pieslice([cx - bw, top, cx + bw, top + 2 * bh], 180, 360, fill=body_fill)
    d.rectangle([cx - bw, top + bh - 2, cx + bw, top + bh + 40], fill=body_fill)


def cover_aicom():
    accent = (52, 211, 153)
    img = canvas().convert("RGBA")
    d = panel(img, "aicom — terminal", accent)
    x = PANEL[0] + 90
    lines = [
        (308, "$ git add .", TEXT, None),
        (418, "$ aicom", TEXT, None),
        (528, "feat(posts): add draft autosave", accent, "check"),
        (638, "→ pushed to origin main", MUTED, None),
    ]
    f = mono(42)
    for y, s, col, kind in lines:
        if kind == "check":
            check(d, x, y, col)
            d.text((x + 58, y + 10), s, font=f, fill=col, anchor="lm")
        else:
            d.text((x, y + 10), s, font=f, fill=col, anchor="lm")
    # small diff bars right side, lower area
    bx = PANEL[2] - 400
    for i, (bw, col) in enumerate([(300, accent), (190, accent), (250, ROSE)]):
        y = 712 + i * 44
        d.rounded_rectangle([bx, y, bx + bw, y + 20], 10, fill=col)
    d.text((bx, 686), "2 files changed", font=mono(32), fill=MUTED, anchor="lm")
    return img


def cover_qblog():
    accent = (245, 158, 11)
    img = canvas().convert("RGBA")
    d = panel(img, "ollayor.uz", accent)
    x = PANEL[0] + 90
    d.text((x, 322), "hey! i'm ollayor", font=serif_bold(92), fill=TEXT, anchor="lm")
    d.text(
        (x, 418),
        "i break things, fix them, then break them better.",
        font=sans(38),
        fill=MUTED,
        anchor="lm",
    )
    rows = [
        ("Building high-throughput Telegram bots", "Oct 2025"),
        ("Modern database indexing patterns", "Sep 2025"),
    ]
    f = sans(37, bold=True)
    for i, (title, date) in enumerate(rows):
        ry = 512 + i * 128
        d.rounded_rectangle(
            [x, ry, PANEL[2] - 90, ry + 96],
            18,
            fill=(28, 28, 33),
            outline=PANEL_BORDER,
            width=2,
        )
        d.rounded_rectangle([x, ry, x + 14, ry + 96], 7, fill=accent)
        d.text((x + 54, ry + 48), title, font=f, fill=TEXT, anchor="lm")
        if text_width(d, title, f) < 760:
            d.text(
                (PANEL[2] - 130, ry + 48), date, font=mono(32), fill=MUTED, anchor="rm"
            )
    return img


def cover_xcall():
    accent = (45, 212, 191)
    img = canvas().convert("RGBA")
    d = panel(img, "xCall — call", accent)
    cx = (PANEL[0] + PANEL[2]) // 2
    d.text((cx, 300), "xCall.", font=sans(104, bold=True), fill=accent, anchor="mm")
    d.text((cx, 392), "connected · 00:42", font=mono(36), fill=MUTED, anchor="mm")
    # two video tiles
    tw, th, gap = 472, 248, 48
    ty = 452
    tx0 = cx - tw - gap // 2
    for i in range(2):
        tx = tx0 + i * (tw + gap)
        tile = grad_tile(tw, th, (18, 58, 54), (10, 36, 34)).convert("RGBA")
        silhouette(tile, tw // 2, 104, 1.0, (27, 99, 92), (20, 78, 72))
        mask = Image.new("L", (tw, th), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, tw - 1, th - 1], 24, fill=255)
        tile.putalpha(mask)
        img.alpha_composite(tile, (tx, ty))
    d = ImageDraw.Draw(img)
    # control circles: mic, camera, phone, end
    for i in range(4):
        ccx = cx + (i - 1.5) * 170
        ccy = 786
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
        elif i == 2:  # phone handset bar
            d.rounded_rectangle([ccx - 26, ccy - 9, ccx + 26, ccy + 9], 9, fill=TEXT)
            d.ellipse([ccx - 32, ccy - 12, ccx - 18, ccy + 12], fill=TEXT)
            d.ellipse([ccx + 18, ccy - 12, ccx + 32, ccy + 12], fill=TEXT)
        else:  # end: phone-down bar
            d.rounded_rectangle(
                [ccx - 26, ccy - 4, ccx + 26, ccy + 12], 8, fill=(255, 255, 255)
            )
    return img


def cover_porla():
    accent = (56, 189, 248)
    img = canvas().convert("RGBA")
    d = panel(img, "Porla bot", accent)
    x = PANEL[0] + 90
    # avatar + name row handled in header; bubbles below
    f = sans(36)
    bubbles = [
        ("Welcome! Your classroom in Telegram.", False),
        ("Question 3 of 10 — which command starts the bot?", False),
    ]
    y = 300
    for text, _ in bubbles:
        tw = text_width(d, text, f)
        bw = int(tw + 72)
        d.rounded_rectangle([x, y, x + bw, y + 92], 24, fill=(30, 32, 40))
        d.text((x + 36, y + 46), text, font=f, fill=TEXT, anchor="lm")
        y += 132
    # accent start pill
    d.rounded_rectangle([x, y + 24, x + 220, y + 108], 42, fill=accent)
    d.text(
        (x + 110, y + 66),
        "Start",
        font=sans(40, bold=True),
        fill=(8, 20, 28),
        anchor="mm",
    )
    # reply bubble right
    rt = "I think /start"
    rf = sans(36)
    rw = int(text_width(d, rt, rf) + 72)
    rx = PANEL[2] - 90 - rw
    d.rounded_rectangle([rx, y + 24, rx + rw, y + 116], 24, fill=(24, 48, 64))
    d.text((rx + 36, y + 70), rt, font=rf, fill=TEXT, anchor="lm")
    return img


def cover_aimerge():
    accent = (167, 139, 250)
    img = canvas().convert("RGBA")
    d = panel(img, "aimerge — terminal", accent)
    x = PANEL[0] + 90
    f = mono(40)
    d.text((x, 318), "$ git merge feature-a", font=f, fill=TEXT, anchor="lm")
    d.text(
        (x, 428), "CONFLICT (content): in example.txt", font=f, fill=ROSE, anchor="lm"
    )
    d.text((x, 538), ">>> AI proposal: line changed", font=f, fill=MUTED, anchor="lm")
    d.text((x + 80, 624), "by main and feature-a", font=f, fill=MUTED, anchor="lm")
    check(d, x, 722, accent)
    d.text(
        (x + 58, 732), "applied — conflict resolved", font=f, fill=accent, anchor="lm"
    )
    return img


COVERS = {
    "aicom": cover_aicom,
    "qblog": cover_qblog,
    "xcall": cover_xcall,
    "porla": cover_porla,
    "aimerge": cover_aimerge,
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in COVERS.items():
        img = fn().convert("RGB")
        out = OUT / f"{name}.webp"
        img.save(out, "WEBP", quality=85)
        print(f"{out} {img.size}")


if __name__ == "__main__":
    main()
