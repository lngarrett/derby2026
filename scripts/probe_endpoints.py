#!/usr/bin/env python3
"""Verify ALL three odds endpoints work (wpsfullpools + exoticpools + oddsmtppost)."""
from pathlib import Path
from curl_cffi import requests
import json

raw = Path("/home/logan/derby/.secrets/ts_cookies.txt").read_text().strip()
cookies = {p.split("=", 1)[0].strip(): p.split("=", 1)[1].strip() for p in raw.split(";") if "=" in p}

s = requests.Session(impersonate="firefox135")
for k, v in cookies.items():
    s.cookies.set(k, v, domain=".twinspires.com")
s.headers.update({
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:149.0) Gecko/20100101 Firefox/149.0",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.twinspires.com/bet/program/classic/charles-town/CT/Thoroughbred/8/advanced",
    "SessionID": cookies["SessionID"],
})

PARAMS = {"username": "my_tux", "track": "CT", "type": "Thoroughbred", "race": 8}
print(f"Testing CT R8 with: {PARAMS}\n")

for path in [
    "/adw/legacy/tote/wpsfullpools",
    "/adw/legacy/tote/exoticpools",
    "/adw/legacy/tote/oddsmtppost",
    "/adw/legacy/tote/getAllRaces",
]:
    r = s.get(f"https://www.twinspires.com{path}", params=PARAMS, timeout=10)
    ct = r.headers.get("content-type", "")[:30]
    print(f"=== {path} → [{r.status_code}/{ct}] ===")
    if "json" in ct and r.status_code == 200:
        d = r.json()
        if "Error" in d:
            print(f"  ERROR: {d['Error']}")
        else:
            print(f"  top keys: {list(d.keys())}")
            print(f"  first 1500: {json.dumps(d)[:1500]}")
    else:
        print(f"  body: {r.text[:300]}")
    print()
