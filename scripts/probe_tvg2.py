#!/usr/bin/env python3
"""Deep probe of TVG page source."""
from curl_cffi import requests
import re

s = requests.Session(impersonate="chrome120")
r = s.get("https://www.tvg.com/promos/track/churchill-downs", timeout=20)
text = r.text
print(f"fetched {len(text)} bytes")

# Save for offline analysis
with open("/tmp/tvg.html", "w") as f:
    f.write(text)
print("saved /tmp/tvg.html")

# Find all unique URL strings
all_urls = set()
for m in re.findall(r'https?://[^\s"\'<>]{4,200}', text):
    if any(s in m.lower() for s in ["api", "graphql", "odds", "/race", "tote", "pool", "willpay", "fanduel"]):
        if not any(b in m.lower() for b in ["googletagmanager", "analytics", "doubleclick", "facebook", "adobedtm", ".css", ".png", ".jpg", ".woff", ".svg"]):
            all_urls.add(m)

print()
print("=== relevant URLs ===")
for u in sorted(all_urls)[:40]:
    print(f"  {u}")

# graphql operations / mutations
print()
print("=== graphql mentions ===")
for kw in ["graphql", "GraphQL", "operationName", "ApolloClient", "useQuery"]:
    cnt = text.count(kw)
    if cnt:
        print(f"  '{kw}' appears {cnt} times")
        i = text.find(kw)
        ctx = text[max(0, i - 100): i + 200]
        ctx = re.sub(r"\s+", " ", ctx)
        print(f"    first context: {ctx[:250]}")

# Look for the specific pattern: GraphQL endpoint
print()
print("=== graphql endpoints ===")
for m in set(re.findall(r'["\']https?://[a-z0-9.-]+/(graphql|GraphQL)["\']?', text)):
    print(f"  {m}")

# Inline state for race/odds/pool
print()
print("=== JSON state with odds/pools ===")
for kw in ['"odds"', '"raceOdds"', '"willPays"', '"pools"', '"runners"']:
    if kw in text:
        i = text.find(kw)
        ctx = text[max(0, i - 50): i + 300]
        ctx = re.sub(r"\s+", " ", ctx)
        print(f"  found {kw}: ...{ctx[:300]}...")
