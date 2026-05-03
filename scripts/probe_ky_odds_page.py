#!/usr/bin/env python3
"""Inspect kentuckyderby/odds/ page for odds data."""
import re
from curl_cffi import requests

s = requests.Session(impersonate="chrome120")

for path in ["/kentuckyderby/odds/", "/kentuckyoaks/odds/", "/edge/racing"]:
    r = s.get(f"https://www.twinspires.com{path}", timeout=15)
    text = r.text
    print(f"\n=== {path} ({len(text)}b) ===")

    # Save for offline inspection
    fname = f"/tmp/ts_{path.strip('/').replace('/', '_')}.html"
    with open(fname, "w") as f:
        f.write(text)
    print(f"  saved {fname}")

    # Search for odds-related data
    for kw in ['"odds"', '"runners"', '"horses"', "morningLine", "liveOdds",
              'oddsData', 'liveOdds', 'data-odds', 'odds=', '<td>',
              "Phantom", "Forever", "Renegade", "Explora", "Zany"]:
        cnt = text.count(kw)
        if cnt:
            print(f"  {kw!r}: {cnt}x")

    # Extract any JSON-looking structure
    for pat in [
        r'<script[^>]*type=["\']application/json["\'][^>]*>(.+?)</script>',
        r'window\.__INITIAL_STATE__\s*=\s*(\{.+?\});',
        r'window\.__DATA__\s*=\s*(\{.+?\});',
    ]:
        for m in re.findall(pat, text, re.DOTALL):
            print(f"  found JSON-ish: {len(m)}b, first 200: {m[:200]}")

    # Look for table-of-runners patterns
    rows = re.findall(r'<tr[^>]*>(.+?)</tr>', text, re.DOTALL)
    print(f"  table rows: {len(rows)}")
    if rows and len(rows) > 5:
        print(f"  sample row: {re.sub(chr(10), ' ', rows[5])[:400]}")
