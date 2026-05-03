#!/usr/bin/env python3
"""Debug version: try multiple URLs and dump every XHR/fetch response."""
from __future__ import annotations
import sys
from playwright.sync_api import sync_playwright

URLS = [
    "https://www.twinspires.com/bet/program/todays-races/CD/13",
    "https://www.twinspires.com/bet/program/upcoming/CD/13",
    "https://www.twinspires.com/bet/program/CD/13",
    "https://www.twinspires.com/bet/program/program/CD/13",
    "https://www.twinspires.com/bet/program/CD",
    "https://www.twinspires.com/bet/track/CD",
    "https://www.twinspires.com/bet/track/CD/13",
    "https://www.twinspires.com/kentuckyderby/odds/",
    "https://www.twinspires.com/kentuckyoaks/odds/",
    "https://www.twinspires.com/bet/program/upcoming-races/CD/13",
]


def probe(url: str):
    print(f"\n=== {url} ===", file=sys.stderr)
    requests = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        context = browser.new_context(
            user_agent=("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
            viewport={"width": 1280, "height": 900},
        )
        page = context.new_page()

        def on_response(resp):
            ct = resp.headers.get("content-type", "")
            if "json" in ct or any(p in resp.url for p in ["/adw/", "/api/", "/apigw/", "graphql"]):
                requests.append((resp.status, resp.url[:200], len(resp.body() if resp.status < 400 else b"")))

        page.on("response", on_response)
        try:
            page.goto(url, timeout=30000, wait_until="domcontentloaded")
            page.wait_for_timeout(8000)
            print(f"  final URL: {page.url}", file=sys.stderr)
            print(f"  title: {page.title()}", file=sys.stderr)
        except Exception as e:
            print(f"  goto error: {e}", file=sys.stderr)
        browser.close()

    print(f"  captured {len(requests)} JSON/api responses:")
    for st, u, sz in requests[:30]:
        print(f"    [{st}] {sz}b {u}")


if __name__ == "__main__":
    for u in URLS:
        probe(u)
