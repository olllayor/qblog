#!/usr/bin/env python3
"""Browser checks for the public /projects pages.

Checks the live site (https://ollayor.uz by default; override with
QBLOG_BASE_URL) at a 360px viewport:

- no horizontal overflow (scrollWidth - clientWidth <= 1)
- every anchor/button inside the CTA section is at least 44px tall
- on /projects/aicom, CTA visual order (bounding-box y) matches DOM
  order for heading, native, body, button
- with reduced-motion emulation, .reveal elements compute opacity 1

Prints one PASS/FAIL line per check and exits 1 on any failure.
Requires the ``playwright`` Python package and a Playwright browser.
"""

import os
import sys

BASE_URL = os.environ.get("QBLOG_BASE_URL", "https://ollayor.uz").rstrip("/")
SLUGS = ("aicom", "qblog", "xcall", "porla", "aimerge")
PATHS = ("/projects",) + tuple(f"/projects/{slug}" for slug in SLUGS)

CTA_TARGETS_JS = """
() => {
  const section = [...document.querySelectorAll("section")].find(
    (s) => s.className.includes("mt-20"),
  );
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
  const section = [...document.querySelectorAll("section")].find(
    (s) => s.className.includes("mt-20"),
  );
  if (!section) return [];
  const items = [];
  const heading = section.querySelector("h2");
  if (heading) items.push({label: "heading", el: heading});
  const paragraphs = [...section.querySelectorAll("p")];
  const native = paragraphs.find((p) =>
    p.textContent.includes("$ npm install -g aicom"),
  );
  const body = paragraphs.find((p) => p !== native);
  // DOM order follows cta_order tokens: heading, native, body, button.
  if (native) items.push({label: "native", el: native});
  if (body) items.push({label: "body", el: body});
  const button = section.querySelector("a");
  if (button) items.push({label: "button", el: button});
  return items.map(({label, el}, domIndex) => ({
    label,
    domIndex,
    y: el.getBoundingClientRect().y,
  }));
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


def report(ok, message):
    print(f"{'PASS' if ok else 'FAIL'} {message}")
    return 0 if ok else 1


def main():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("FAIL playwright is not installed (pip install playwright)")
        return 2

    failures = 0
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 360, "height": 740})
        page = context.new_page()
        for path in PATHS:
            url = f"{BASE_URL}{path}"
            page.goto(url, wait_until="load")
            overflow = page.evaluate(OVERFLOW_JS)
            failures += report(
                overflow <= 1,
                f"overflow {path} scrollWidth-clientWidth={overflow}",
            )
            targets = page.evaluate(CTA_TARGETS_JS)
            if not targets:
                failures += report(False, f"cta-height {path} no CTA targets")
            for target in targets:
                failures += report(
                    target["height"] >= 44,
                    f"cta-height {path} '{target['label']}' "
                    f"height={target['height']:.1f}",
                )
        page.goto(f"{BASE_URL}/projects/aicom", wait_until="load")
        ordered = page.evaluate(CTA_ORDER_JS)
        labels = [item["label"] for item in ordered]
        ys = [item["y"] for item in ordered]
        visual = [
            label
            for label, _ in sorted(
                zip(labels, ys, strict=True), key=lambda pair: pair[1]
            )
        ]
        failures += report(
            labels == ["heading", "native", "body", "button"],
            f"cta-dom-order /projects/aicom dom={labels}",
        )
        failures += report(
            visual == labels,
            f"cta-visual-order /projects/aicom visual={visual} y={ys}",
        )
        context.close()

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
