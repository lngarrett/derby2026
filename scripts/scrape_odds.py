#!/usr/bin/env python3
"""Headless-Chromium live odds scraper for TwinSpires.

Strategy: load a public race page in real Chromium, intercept the XHR/fetch
responses for the tote endpoints (oddsmtppost, wpsfullpools, exoticpools,
willpays). Save each as JSON, with timestamps.

Usage:
    python scrape_odds.py CD 13            # Oaks (Friday R13)
    python scrape_odds.py CD 12            # Derby (Saturday R12)
    python scrape_odds.py CD 13 --watch    # poll every 60s

Output: writes to ./data/live/<track>_<race>_<endpoint>.json
"""
from __future__ import annotations
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright, Response

OUTDIR = Path(__file__).resolve().parent.parent / "data" / "live"
OUTDIR.mkdir(parents=True, exist_ok=True)

# Tote endpoints we care about
TOTE_PATHS = (
    "/adw/legacy/tote/oddsmtppost",
    "/adw/legacy/tote/wpsfullpools",
    "/adw/legacy/tote/exoticpools",
    "/adw/tote/exoticpools",
    "/adw/tote/willpays",
    "/adw/legacy/tote/getAllRaces",
)


def slug(p: str) -> str:
    return p.strip("/").replace("/", "_")


def scrape_once(track: str, race: int, headed: bool = False) -> dict:
    """Load the TS race page and capture tote responses."""
    captured: dict[str, dict] = {}
    url = f"https://www.twinspires.com/bet/program/todays-races/{track}/{race}"
    print(f"[{datetime.now().isoformat(timespec='seconds')}] loading {url}", file=sys.stderr)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed, args=[
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
        ])
        context = browser.new_context(
            user_agent=("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
            viewport={"width": 1280, "height": 900},
            locale="en-US",
            timezone_id="America/New_York",
        )
        page = context.new_page()

        def on_response(resp: Response):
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
                    print(f"  captured {path} ({resp.status})", file=sys.stderr)
                    break

        page.on("response", on_response)

        try:
            page.goto(url, timeout=45000, wait_until="domcontentloaded")
        except Exception as e:
            print(f"  goto exception: {e}", file=sys.stderr)

        # Let XHRs settle. Tote polling interval is 20-60s, the initial load
        # should fire within ~10s.
        page.wait_for_timeout(15000)

        # If we still don't have odds, give it more time
        if "adw_legacy_tote_oddsmtppost" not in captured:
            print("  no oddsmtppost yet, waiting another 15s...", file=sys.stderr)
            page.wait_for_timeout(15000)

        browser.close()
    return captured


def write_snapshot(track: str, race: int, captured: dict) -> Path:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    snap_path = OUTDIR / f"{track}_{race}_{ts}.json"
    snap_path.write_text(json.dumps({
        "track": track,
        "race": race,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "endpoints": captured,
    }, indent=2, default=str))
    # Also write/overwrite a "latest" symlink-equivalent
    latest = OUTDIR / f"{track}_{race}_latest.json"
    latest.write_text(snap_path.read_text())
    print(f"  → {snap_path}", file=sys.stderr)
    return snap_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("track")
    ap.add_argument("race", type=int)
    ap.add_argument("--watch", action="store_true", help="loop every 60s")
    ap.add_argument("--interval", type=int, default=60)
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()

    while True:
        try:
            captured = scrape_once(args.track, args.race, headed=args.headed)
            write_snapshot(args.track, args.race, captured)
            if not captured:
                print("  ⚠ no tote endpoints captured — page didn't trigger XHRs", file=sys.stderr)
        except Exception as e:
            print(f"  error: {e}", file=sys.stderr)
        if not args.watch:
            return
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
