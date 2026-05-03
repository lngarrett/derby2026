#!/usr/bin/env python3
"""Probe TVG racetracks/CD page for embedded live data."""
import re
import json
from curl_cffi import requests

s = requests.Session(impersonate="chrome120")
r = s.get("https://www.tvg.com/racetracks/CD", timeout=30)
text = r.text
print(f"=== /racetracks/CD ({len(text)}b) ===")

# Save for offline analysis
with open("/tmp/tvg_cd.html", "w") as f:
    f.write(text)
print("saved /tmp/tvg_cd.html")

# Look for __NEXT_DATA__ blob (Next.js apps embed full state here)
for tag, pat in [
    ("__NEXT_DATA__", r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.+?)</script>'),
    ("__APOLLO_STATE__", r'window\.__APOLLO_STATE__\s*=\s*(\{.+?\})\s*;'),
    ("inline json type", r'<script[^>]*type=["\']application/json["\'][^>]*>(.+?)</script>'),
]:
    matches = re.findall(pat, text, re.DOTALL)
    if matches:
        for m in matches[:1]:
            print(f"\n--- {tag} ({len(m)}b) ---")
            try:
                obj = json.loads(m)
                # Walk for runners/odds keys
                def find(o, target_key, path=""):
                    found = []
                    if isinstance(o, dict):
                        for k, v in o.items():
                            if k == target_key:
                                found.append((path, v))
                            found.extend(find(v, target_key, f"{path}.{k}"))
                    elif isinstance(o, list):
                        for i, v in enumerate(o[:3]):
                            found.extend(find(v, target_key, f"{path}[{i}]"))
                    return found
                for kw in ("runners", "morningOdds", "liveOdds", "currentOdds", "raceNumber", "trackCode", "horses", "horseName"):
                    hits = find(obj, kw)
                    if hits:
                        print(f"  '{kw}' found at {len(hits)} paths, sample:")
                        for path, val in hits[:2]:
                            sval = json.dumps(val)[:200] if not isinstance(val, str) else val[:200]
                            print(f"    {path}: {sval}")
            except Exception as e:
                print(f"  parse error: {e}")
                # Show first 800 chars to see structure
                print(f"  first 800: {m[:800]}")
            break

# Search for live race endpoints (graphql api urls)
print("\n=== api.fanduel.com URLs in page ===")
for m in set(re.findall(r'https?://[a-zA-Z0-9.-]+/[a-zA-Z0-9./_-]+', text)):
    if any(s in m for s in ["api.fanduel", "api.tvg", "graphql", "racing.fan", "tote", "wager"]):
        print(f"  {m[:200]}")

# Find Renegade + nearby content
print("\n=== Renegade context ===")
for i in [text.find("Renegade")]:
    if i > 0:
        ctx = text[max(0,i-200):i+400].replace("\n", " ")
        ctx = re.sub(r"\s+", " ", ctx)
        print(f"  ...{ctx[:600]}...")
