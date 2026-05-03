#!/usr/bin/env python3
"""Stealth Playwright scraper for TwinSpires live odds."""
from __future__ import annotations
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright
from playwright_stealth import stealth_sync

OUTDIR = Path(__file__).resolve().parent.parent / "data" / "live"
OUTDIR.mkdir(parents=True, exist_ok=True)

TOTE_PATHS = (
    "/adw/legacy/tote/oddsmtppost",
    "/adw/legacy/tote/wpsfullpools",
    "/adw/legacy/tote/exoticpools",
    "/adw/tote/exoticpools",
    "/adw/tote/willpays",
    "/adw/legacy/tote/getAllRaces",
    "/adw/ami/probables",
)


def slug(p: str) -> str:
    return p.strip("/").replace("/", "_")


def scrape_once(track: str, race: int, debug: bool = False) -> dict:
    captured: dict[str, dict] = {}
    all_xhr: list[tuple[int, str]] = []
    url = f"https://www.twinspires.com/bet/program/todays-races/{track}/{race}"
    print(f"[{datetime.now().isoformat(timespec='seconds')}] loading {url}", file=sys.stderr)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=[
            "--no-sandbox",
            "--disable-blink-features=AutomationControlled",
            "--disable-features=IsolateOrigins,site-per-process",
        ])
        context = browser.new_context(
            user_agent=("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
            viewport={"width": 1280, "height": 900},
            locale="en-US",
            timezone_id="America/New_York",
        )
        page = context.new_page()
        # apply stealth shims
        stealth_sync(page)

        def on_response(resp):
            if debug:
                ct = resp.headers.get("content-type", "")
                if "json" in ct or any(s in resp.url for s in ["/adw/", "/api/", "/apigw/"]):
                    all_xhr.append((resp.status, resp.url[:200]))
            for path in TOTE_PATHS:
                if path in resp.url:
                    try:
                        body = resp.json()
                    except Exception:
                        try:
                            body = resp.text()
                        except Exception:
                            body = "<unreadable>"
                    captured[slug(path)] = {
                        "url": resp.url,
                        "status": resp.status,
                        "fetched_at": datetime.now(timezone.utc).isoformat(),
                        "body": body,
                    }
                    print(f"  ✓ captured {path} ({resp.status})", file=sys.stderr)
                    break

        page.on("response", on_response)

        try:
            page.goto(url, timeout=45000, wait_until="domcontentloaded")
            print(f"  page title: {page.title()!r}", file=sys.stderr)
        except Exception as e:
            print(f"  goto exception: {e}", file=sys.stderr)

        page.wait_for_timeout(20000)

        if "adw_legacy_tote_oddsmtppost" not in captured and not captured:
            print("  no tote responses yet, waiting another 15s...", file=sys.stderr)
            page.wait_for_timeout(15000)

        browser.close()

    if debug:
        print(f"\n--- ALL JSON/api XHRs ({len(all_xhr)}) ---", file=sys.stderr)
        for st, u in all_xhr[:50]:
            print(f"  [{st}] {u}", file=sys.stderr)

    return captured


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("track")
    ap.add_argument("race", type=int)
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--interval", type=int, default=60)
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()

    while True:
        try:
            captured = scrape_once(args.track, args.race, debug=args.debug)
            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            snap = OUTDIR / f"{args.track}_{args.race}_{ts}.json"
            payload = {
                "track": args.track,
                "race": args.race,
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "endpoints": captured,
            }
            snap.write_text(json.dumps(payload, indent=2, default=str))
            (OUTDIR / f"{args.track}_{args.race}_latest.json").write_text(snap.read_text())
            print(f"  → {snap.name} ({len(captured)} endpoints)", file=sys.stderr)
        except Exception as e:
            print(f"  error: {e}", file=sys.stderr)
        if not args.watch:
            return
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
