#!/usr/bin/env python3
"""Fetch the TwinSpires JS bundle and extract API URL patterns."""
from __future__ import annotations
import re
import sys
from curl_cffi import requests

BASE = "https://www.twinspires.com"
BUNDLES = [
    "/bet/main.e480d5431ccdf0ae.js",
    "/bet/runtime.8fc72a30851de136.js",
    "/bet/scripts.efd6f1535bd5c6bd.js",
]


def main():
    s = requests.Session(impersonate="chrome120")
    s.get(f"{BASE}/bet/program/todays-races", timeout=20)  # warm cookies

    all_text = ""
    for path in BUNDLES:
        r = s.get(BASE + path, timeout=30)
        print(f"[*] {path} → {r.status_code} {len(r.content)} bytes", file=sys.stderr)
        if r.status_code == 200:
            all_text += "\n" + r.text

    # Extract URL-like strings
    patterns = {
        "https URLs": r'https?://[a-zA-Z0-9._/-]+',
        "API paths": r'["\'`](/api/[a-zA-Z0-9._/-]*|/v\d+/[a-zA-Z0-9._/-]*|/graphql[a-zA-Z0-9._/-]*)["\'`]',
        "host strings": r'["\'`](www\.|api\.|[a-z0-9-]+\.cdiservices\.com|[a-z0-9-]+\.twinspires\.com|[a-z0-9-]+\.churchilldowns\.com)[a-zA-Z0-9._-]*["\'`]',
    }
    print()
    for name, pat in patterns.items():
        print(f"=== {name} ===")
        matches = set()
        for m in re.findall(pat, all_text):
            m = m.strip("'\"`") if isinstance(m, str) else m[0].strip("'\"`")
            matches.add(m)
        # filter
        keep = []
        for m in matches:
            ml = m.lower()
            if any(s in ml for s in (
                "googletag", "google-analytics", "doubleclick", "googleapis",
                "go-mpulse", "akamaihd", "fonts.gstatic", "schema.org",
                "youtube.com", "facebook.com", "twitter.com", "instagram",
                "w3.org", "pinterest", "rss",
            )):
                continue
            if ml.endswith((".png", ".jpg", ".gif", ".svg", ".ico", ".woff", ".woff2", ".css", ".html")):
                continue
            keep.append(m)
        for m in sorted(keep):
            print(f"  {m}")
        print()


if __name__ == "__main__":
    main()
