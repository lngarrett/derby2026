#!/usr/bin/env python3
"""Mirror the real browser request exactly, including Firefox UA + correct Referer."""
from __future__ import annotations
from pathlib import Path
from curl_cffi import requests

raw = Path("/home/logan/derby/.secrets/ts_cookies.txt").read_text().strip()
cookies = {p.split("=", 1)[0].strip(): p.split("=", 1)[1].strip() for p in raw.split(";") if "=" in p}

# Use Firefox impersonation to match user's actual Firefox 149
s = requests.Session(impersonate="firefox135")  # closest available
for k, v in cookies.items():
    s.cookies.set(k, v, domain=".twinspires.com")

s.headers.update({
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br, zstd",
    "Connection": "keep-alive",
    "SessionID": cookies["SessionID"],
    "Authorization": f"Bearer {cookies['JWT_Session']}",
    "Referer": "https://www.twinspires.com/bet/todays-races/time",
    "Host": "www.twinspires.com",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "TE": "trailers",
})
print(f"impersonate=firefox135")

print("\n=== various endpoints ===")
endpoints = [
    ("/adw/legacy/tote/oddsmtppost?track=HOO", "GET"),
    ("/adw/legacy/tote/oddsmtppost", "GET"),  # no params, see what comes back
    ("/adw/track/OddsMtpPost?track=HOO", "GET"),
    ("/adw/track/OddsMtpPost", "GET"),
    ("/adw/legacy/tote/getAllRaces?date=20260430", "GET"),
    ("/adw/legacy/tote/getAllRaces", "GET"),
    ("/api/ecomm/ami/customer", "GET"),  # control: should work
    ("/adw/ami/wager/racedate_string", "GET"),
    ("/adw/ami/wager/betamounts", "GET"),
    ("/adw/legacy/wager/poolTypes", "GET"),  # this worked earlier without auth
]

for path, method in endpoints:
    url = f"https://www.twinspires.com{path}"
    try:
        r = s.request(method, url, timeout=10)
        body = r.text[:250].replace("\n", " ")
        ct = r.headers.get("content-type", "")[:30]
        print(f"  [{r.status_code}/{ct}] {path}")
        print(f"      body: {body}")
    except Exception as e:
        print(f"  ERR {path}: {e}")
