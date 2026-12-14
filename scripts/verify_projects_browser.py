#!/usr/bin/env python3
"""Browser checks for the public /projects pages.

Checks the live site (https://ollayor.uz by default; override with
QBLOG_BASE_URL):

- no horizontal overflow (scrollWidth - clientWidth <= 1) on the
  index and every slug page at 360/768/1024/1440px viewports
- at 360px, every anchor/button inside the CTA section
  (#cta-section) is at least 44px tall, and every github/demo link
  on the /projects index cards is at least 44px tall

At a 1280px viewport:

- on every slug page, CTA visual order (bounding-box y, with the
  band button read after the text block) matches DOM order
- on /projects/xcall, the band CTA button sits beside the heading
  text (button x > heading x and button y within
  [heading y, body bottom])
- on every slug page with a .real-zoom figure, clicking it opens
  #real-lightbox, Escape closes it, and focus returns to the
  trigger; /projects/xcall has no .real-zoom
- performance budget on /projects/qblog: summed transfer sizes of
  document + stylesheet + image performance entries stay under
  500,000 bytes (value printed)

Dark color scheme on /projects/porla:

- no horizontal overflow (scrollWidth - clientWidth == 0)
- every img inside the dialog/lightbox has a non-empty alt

With reduced-motion emulation, .reveal elements compute opacity 1.

Prints one PASS/FAIL line per check and exits 1 on any failure.
Requires the ``playwright`` Python package and a Playwright browser.
"""

import os
import sys
from pathlib import Path

BASE_URL = os.environ.get("QBLOG_BASE_URL", "https://ollayor.uz").rstrip("/")
SLUGS = ("aicom", "qblog", "xcall", "porla", "aimerge")
PATHS = ("/projects",) + tuple(f"/projects/{slug}" for slug in SLUGS)
OVERFLOW_WIDTHS = (360, 768, 1024, 1440)
LIGHTBOX_SLUGS = ("aicom", "qblog", "porla", "aimerge")

# Source of truth is PROJECT_DETAILS[slug]["cta_order"] in app.py.
# Import it when the repo root is importable from this script; the
# embedded table below is the fallback for standalone runs where
# importing the app module is not possible.
try:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from app import PROJECT_DETAILS as _PROJECT_DETAILS

    EXPECTED_CTA_ORDER = {
        slug: list(detail["cta_order"])
        for slug, detail in _PROJECT_DETAILS.items()
        if "cta_order" in detail
    }
except Exception:  # noqa: BLE001 - fallback table mirrors app.py
    EXPECTED_CTA_ORDER = {
        "aicom": ["heading", "native", "body", "button"],
        "qblog": ["heading", "body", "native", "button"],
        "xcall": ["heading", "body", "native", "button"],
        "porla": ["heading", "body", "button", "native"],
        "aimerge": ["prompt", "heading", "body", "button"],
    }

CTA_TARGETS_JS = """
() => {
  const section = document.getElementById("cta-section");
  if (!section) return [];
  return [...section.querySelectorAll("a, button")].map((el) => {
    const rect = el.getBoundingClientRect();
    const label =
      el.textContent.trim().replace(/\\s+/g, " ").slice(0, 40) || el.tagName;
    return {label, height: rect.height};
  });
}
"""

OVERFLOW_JS = """
() => {
  const doc = document.documentElement;
  const width = Math.max(doc.scrollWidth, document.body.scrollWidth);
  const client = doc.clientWidth;
  return width - client;
}
"""

CTA_ORDER_JS = """
() => {
  const section = document.getElementById("cta-section");
  if (!section) return [];
  const raw = [...section.querySelectorAll("h2, p, a")];
  const paragraphs = raw.filter((el) => el.tagName === "P");
  // Body is the longest paragraph; a "$ ship ..." paragraph is the
  // aimerge prompt; any remaining paragraph is the native line.
  const bodyEl = paragraphs.reduce(
    (best, p) =>
      !best ||
      p.textContent.trim().length > best.textContent.trim().length
        ? p
        : best,
    null,
  );
  const paraLabel = (p) => {
    if (p === bodyEl) return "body";
    if (p.textContent.trim().startsWith("$ ship")) return "prompt";
    return "native";
  };
  const ordered = [];
  for (const el of raw) {
    if (el.tagName === "H2") ordered.push({label: "heading", el});
    else if (el.tagName === "P") ordered.push({label: paraLabel(el), el});
    else if (el.tagName === "A" && !el.closest("p"))
      ordered.push({label: "button", el});
  }
  return ordered.map(({label, el}, domIndex) => {
    const r = el.getBoundingClientRect();
    return {label, domIndex, x: r.x, y: r.y, bottom: r.bottom};
  });
}
"""

CARD_PILL_JS = """
() => {
  return [...document.querySelectorAll("article a[target='_blank']")].map(
    (el) => {
      const rect = el.getBoundingClientRect();
      const label =
        el.getAttribute("aria-label") ||
        el.textContent.trim().replace(/\\s+/g, " ").slice(0, 40) ||
        el.tagName;
      return {label, height: rect.height};
    },
  );
}
"""

XCALL_BAND_JS = """
() => {
  const section = document.getElementById("cta-section");
  if (!section) return null;
  const heading = section.querySelector("h2");
  const body = section.querySelectorAll("p")[0];
  const button = section.querySelector("a");
  if (!heading || !body || !button) return null;
  const h = heading.getBoundingClientRect();
  const b = body.getBoundingClientRect();
  const btn = button.getBoundingClientRect();
  return {
    heading: {x: h.x, y: h.y},
    bodyBottom: b.bottom,
    button: {x: btn.x, y: btn.y},
  };
}
"""

REDUCED_MOTION_JS = """
() => {
  const el = document.querySelector(".reveal");
  if (!el) return {opacity: "missing", reduce: false};
  return {
    opacity: getComputedStyle(el).opacity,
    reduce: matchMedia("(prefers-reduced-motion: reduce)").matches,
  };
}
"""

LIGHTBOX_STATE_JS = """
() => {
  const dialog = document.getElementById("real-lightbox");
  const trigger = document.querySelector(".real-zoom");
  return {
    open: !!(dialog && dialog.open),
    focus_on_trigger: !!(trigger && document.activeElement === trigger),
  };
}
"""

PERF_BUDGET_JS = """
() => {
  const nav = performance.getEntriesByType("navigation")[0];
  let total = nav ? nav.transferSize || 0 : 0;
  for (const entry of performance.getEntriesByType("resource")) {
    const isStyle =
      entry.initiatorType === "stylesheet" ||
      /\\.css(\\?|$)/.test(entry.name);
    const isImage =
      entry.initiatorType === "image" ||
      entry.initiatorType === "img" ||
      /\\.(webp|png|jpe?g|gif|svg|avif)(\\?|$)/.test(entry.name);
    if (isStyle || isImage) total += entry.transferSize || 0;
  }
  return total;
}
"""

DARK_DIALOG_ALT_JS = """
() => {
  const alts = [];
  for (const id of ["project-dialog", "real-lightbox"]) {
    const dialog = document.getElementById(id);
    if (!dialog) continue;
    for (const img of dialog.querySelectorAll("img"))
      alts.push(img.getAttribute("alt") || "");
  }
  return alts;
}
"""


def report(ok, message):
    print(f"{'PASS' if ok else 'FAIL'} {message}")
    return 0 if ok else 1


def visual_order(items):
    """Reading order from bounding boxes.

    Stacked CTAs read top-to-bottom by y. The band CTA (xcall) puts
    its button in a right column beside the text block, so the
    button reads after the text items when it sits right of the
    heading and within the heading-to-body-bottom band.
    """
    by_label = {item["label"]: item for item in items}
    button = by_label.get("button")
    heading = by_label.get("heading")
    body = by_label.get("body")
    if (
        button
        and heading
        and body
        and button["x"] > heading["x"] + 50
        and heading["y"] <= button["y"] <= body["bottom"]
    ):
        text_labels = [
            item["label"]
            for item in sorted(
                (i for i in items if i["label"] != "button"),
                key=lambda i: (i["y"], i["x"]),
            )
        ]
        return text_labels + ["button"]
    return [item["label"] for item in sorted(items, key=lambda i: (i["y"], i["x"]))]


def main():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("FAIL playwright is not installed (pip install playwright)")
        return 2

    failures = 0
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for width in OVERFLOW_WIDTHS:
            overflow_ctx = browser.new_context(
                viewport={"width": width, "height": 740 if width == 360 else 900}
            )
            overflow_page = overflow_ctx.new_page()
            for path in PATHS:
                overflow_page.goto(f"{BASE_URL}{path}", wait_until="load")
                overflow = overflow_page.evaluate(OVERFLOW_JS)
                failures += report(
                    overflow <= 1,
                    f"overflow {path} viewport={width} "
                    f"scrollWidth-clientWidth={overflow}",
                )
            overflow_ctx.close()

        context = browser.new_context(viewport={"width": 360, "height": 740})
        page = context.new_page()
        for path in PATHS:
            url = f"{BASE_URL}{path}"
            page.goto(url, wait_until="load")
            targets = page.evaluate(CTA_TARGETS_JS)
            if not targets:
                failures += report(False, f"cta-height {path} no CTA targets")
            for target in targets:
                failures += report(
                    target["height"] >= 44,
                    f"cta-height {path} '{target['label']}' "
                    f"height={target['height']:.1f}",
                )
            if path == "/projects":
                pills = page.evaluate(CARD_PILL_JS)
                if not pills:
                    failures += report(
                        False, "card-pill-height /projects no github/demo links"
                    )
                if pills:
                    min_height = min(p["height"] for p in pills)
                    short = [
                        f"{p['label']}={p['height']:.1f}"
                        for p in pills
                        if p["height"] < 44
                    ]
                    failures += report(
                        min_height >= 44,
                        f"card-pill-height /projects min_height="
                        f"{min_height:.1f} n={len(pills)}"
                        + (f" short={short}" if short else ""),
                    )
        context.close()

        desktop = browser.new_context(viewport={"width": 1280, "height": 900})
        page = desktop.new_page()
        for slug in SLUGS:
            path = f"/projects/{slug}"
            page.goto(f"{BASE_URL}{path}", wait_until="load")
            ordered = page.evaluate(CTA_ORDER_JS)
            labels = [item["label"] for item in ordered]
            ys = [round(item["y"], 1) for item in ordered]
            visual = visual_order(ordered) if ordered else []
            failures += report(
                labels == EXPECTED_CTA_ORDER[slug],
                f"cta-dom-order {path} viewport=1280 dom={labels}",
            )
            failures += report(
                visual == labels,
                f"cta-visual-order {path} viewport=1280 visual={visual} y={ys}",
            )
        page.goto(f"{BASE_URL}/projects/xcall", wait_until="load")
        band = page.evaluate(XCALL_BAND_JS)
        if band is None:
            failures += report(
                False, "xcall-band-order /projects/xcall viewport=1280 missing elements"
            )
        else:
            heading_x = band["heading"]["x"]
            heading_y = band["heading"]["y"]
            body_bottom = band["bodyBottom"]
            button_x = band["button"]["x"]
            button_y = band["button"]["y"]
            side_by_side = button_x > heading_x and heading_y <= button_y <= body_bottom
            failures += report(
                side_by_side,
                f"xcall-band-order /projects/xcall viewport=1280 "
                f"button_x={button_x:.1f} heading_x={heading_x:.1f} "
                f"button_y={button_y:.1f} heading_y={heading_y:.1f} "
                f"body_bottom={body_bottom:.1f}",
            )
        # Lightbox per slug with a real figure: click opens
        # #real-lightbox, Escape closes, focus returns to trigger.
        for slug in LIGHTBOX_SLUGS:
            path = f"/projects/{slug}"
            page.goto(f"{BASE_URL}{path}", wait_until="load")
            triggers = page.locator(".real-zoom").count()
            if triggers != 1:
                failures += report(
                    False,
                    f"lightbox-open {path} .real-zoom count={triggers}",
                )
                continue
            page.click(".real-zoom")
            state = page.evaluate(LIGHTBOX_STATE_JS)
            failures += report(
                bool(state["open"]),
                f"lightbox-open {path} open={state['open']}",
            )
            page.keyboard.press("Escape")
            state = page.evaluate(LIGHTBOX_STATE_JS)
            failures += report(
                not state["open"] and state["focus_on_trigger"],
                f"lightbox-close-focus {path} "
                f"open={state['open']} "
                f"focus_returned={state['focus_on_trigger']}",
            )
        # xcall has no real figure: no zoom trigger at all.
        page.goto(f"{BASE_URL}/projects/xcall", wait_until="load")
        triggers = page.locator(".real-zoom").count()
        failures += report(
            triggers == 0,
            f"lightbox-absent /projects/xcall .real-zoom count={triggers}",
        )
        desktop.close()

        # Performance budget on qblog: document + stylesheet + image
        # transfer sizes from performance entries. Fresh context so
        # cached responses (transferSize 0) do not undercount.
        perf_ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        perf_page = perf_ctx.new_page()
        perf_page.goto(f"{BASE_URL}/projects/qblog", wait_until="load")
        perf_bytes = perf_page.evaluate(PERF_BUDGET_JS)
        failures += report(
            perf_bytes < 500_000,
            f"perf-budget /projects/qblog viewport=1280 "
            f"bytes={perf_bytes} budget=500000",
        )
        perf_ctx.close()

        dark = browser.new_context(
            viewport={"width": 1280, "height": 900},
            color_scheme="dark",
        )
        page = dark.new_page()
        page.goto(f"{BASE_URL}/projects/porla", wait_until="load")
        overflow = page.evaluate(OVERFLOW_JS)
        failures += report(
            overflow == 0,
            f"dark-overflow /projects/porla viewport=1280 "
            f"scrollWidth-clientWidth={overflow}",
        )
        alts = page.evaluate(DARK_DIALOG_ALT_JS)
        failures += report(
            bool(alts) and all(alt.strip() for alt in alts),
            f"dark-dialog-alt /projects/porla alts={alts}",
        )
        dark.close()

        reduced = browser.new_context(
            viewport={"width": 360, "height": 740},
            reduced_motion="reduce",
        )
        page = reduced.new_page()
        page.goto(f"{BASE_URL}/projects/aicom", wait_until="load")
        motion = page.evaluate(REDUCED_MOTION_JS)
        failures += report(
            motion["reduce"] and motion["opacity"] == "1",
            "reduced-motion /projects/aicom "
            f"reduce={motion['reduce']} reveal opacity={motion['opacity']}",
        )
        reduced.close()
        browser.close()

    print(f"{'FAIL' if failures else 'PASS'} summary failures={failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
