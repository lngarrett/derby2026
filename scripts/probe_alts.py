#!/usr/bin/env python3
"""Probe alternative ADW sites for accessible live odds endpoints."""
from __future__ import annotations
import re
from curl_cffi import requests

PAGES = {
    "OTB main": "https://www.offtrackbetting.com/",
    "OTB.us main": "https://www.otb.us/",
    "AmWager wager": "https://www.amwager.com/account/wager/",
    "XpressBet": "https://www.xpressbet.com/",
    "TVG CD page": "https://www.tvg.com/promos/track/churchill-downs",
}

URL_PATS = [
    r'https?://[a-zA-Z0-9._-]+/[a-zA-Z0-9._/-]*[Oo]dds[a-zA-Z0-9._/-]*',
    r'https?://[a-zA-Z0-9._-]+/[a-zA-Z0-9._/-]*[Pp]ool[a-zA-Z0-9._/-]*',
    r'https?://[a-zA-Z0-9._-]+/[a-zA-Z0-9._/-]*[Tt]ote[a-zA-Z0-9._/-]*',
    r'https?://[a-zA-Z0-9._-]+/[a-zA-Z0-9._/-]*[Rr]ace[a-zA-Z0-9._/-]*',
    r'https?://[a-zA-Z0-9._-]+/[a-zA-Z0-9._/-]*api[a-zA-Z0-9._/-]*',
    r'wss?://[^\s"\'<>]+',
    r'["\']/[a-zA-Z0-9._/-]*odds?[a-zA-Z0-9._/-]*["\']',
    r'["\']/[a-zA-Z0-9._/-]*tote[a-zA-Z0-9._/-]*["\']',
    r'["\']/[a-zA-Z0-9._/-]*pool[a-zA-Z0-9._/-]*["\']',
]


def main():
    s = requests.Session(impersonate="chrome120")
    for name, url in PAGES.items():
        print(f"\n=== {name} ({url}) ===")
        try:
            r = s.get(url, timeout=20)
            text = r.text
            print(f"  status={r.status_code} size={len(text)}")

            found = set()
            for p in URL_PATS:
                for m in re.findall(p, text):
                    m = m.strip("'\"`")
                    if not m or len(m) > 200:
                        continue
                    ml = m.lower()
                    if any(x in ml for x in ["googletagmanager", "googletag", "google-analytics", "fb.", "facebook.", "doubleclick", "twitter", "fonts.gstatic", "schema.org", "youtube"]):
                        continue
                    if ml.endswith((".css", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".woff", ".woff2", ".js", ".html")):
                        continue
                    found.add(m)
            for m in sorted(found)[:25]:
                print(f"    {m}")

            # Look for inline script tags with live data
            for tag_match in re.finditer(r'<script[^>]*>(.*?)</script>', text, re.DOTALL):
                content = tag_match.group(1)
                if any(kw in content.lower() for kw in ["odds:", "pool:", "willpay", "tote", '"odds"']):
                    print(f"    [inline script with odds keywords, {len(content)}b]")
                    # show keys mentioned
                    for kw in ["odds", "pool", "tote", "willpay", "race", "horse"]:
                        c = content.lower().count(kw)
                        if c > 1:
                            print(f"      '{kw}' appears {c}x")
                    break
        except Exception as e:
            print(f"  ERR: {e}")


if __name__ == "__main__":
    main()
