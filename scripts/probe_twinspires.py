#!/usr/bin/env python3
"""Probe TwinSpires public race pages with Chrome-impersonating TLS to find
the JSON API for live odds.

Strategy:
  1. Hit the public 'todays-races' page with full Chrome impersonation
  2. Parse for embedded API URLs / config / GraphQL endpoints
  3. Try those endpoints with the same session
  4. Report what works
"""
from __future__ import annotations
import re
import sys
from curl_cffi import requests
from urllib.parse import urlparse

BASE = "https://www.twinspires.com"


def main():
    s = requests.Session(impersonate="chrome120")
    print("[*] hitting landing page...", file=sys.stderr)
    r = s.get(f"{BASE}/bet/program/todays-races", timeout=20)
    print(f"    status={r.status_code} size={len(r.content)} type={r.headers.get('content-type')}", file=sys.stderr)
    if r.status_code != 200:
        print(f"    body (first 1000):\n{r.text[:1000]}", file=sys.stderr)
        sys.exit(1)

    html = r.text

    # Find API URLs in the page
    print("\n[*] searching page for API/JSON endpoints...", file=sys.stderr)
    patterns = [
        r"https?://[^\s\"'<>]*api[^\s\"'<>]*",
        r"https?://[^\s\"'<>]*\.json[^\s\"'<>]*",
        r"['\"](?:/api/|/v\d+/|/graphql)[^\s\"'<>]*",
        r"https?://[a-z0-9-]+\.twinspires\.com[^\s\"'<>]*",
        r"['\"][a-z0-9._-]+\.cdiservices\.com[^\s\"'<>]*",
    ]
    found = set()
    for p in patterns:
        for m in re.findall(p, html, flags=re.I):
            m = m.strip("'\"")
            if len(m) > 5 and not m.endswith((".css", ".png", ".jpg", ".gif", ".svg", ".ico", ".woff", ".woff2", ".js")):
                found.add(m)

    # Group by host for readability
    by_host: dict[str, list[str]] = {}
    for u in found:
        parsed = urlparse(u if u.startswith("http") else f"https://x{u}")
        host = parsed.netloc or "(relative)"
        by_host.setdefault(host, []).append(u)

    for host, urls in sorted(by_host.items()):
        print(f"\n--- {host} ---")
        for u in sorted(set(urls))[:20]:
            print(f"  {u}")

    # Look for build/state JSON blob
    print("\n[*] looking for embedded config/state JSON...", file=sys.stderr)
    for tag in re.findall(r'<script[^>]*id="(__NEXT_DATA__|__NUXT__|__INITIAL_STATE__|app-config)"[^>]*>', html, flags=re.I):
        print(f"  found: {tag}")
    for var in re.findall(r"window\.([A-Z_]+)\s*=", html):
        print(f"  window.{var}")

    # Save the HTML for offline inspection
    with open("/tmp/ts/landing.html", "w") as f:
        f.write(html)
    with open("/tmp/ts/cookies.txt", "w") as f:
        for c in s.cookies.jar:
            f.write(f"{c.domain}\t{c.name}={c.value}\n")
    print("\n[*] saved /tmp/ts/landing.html and cookies.txt", file=sys.stderr)


if __name__ == "__main__":
    main()
