#!/usr/bin/env python3
"""Find the right format for tracksInfo param on /adw/track/OddsMtpPost."""
from __future__ import annotations
from pathlib import Path
from curl_cffi import requests
import json

raw = Path("/home/logan/derby/.secrets/ts_cookies.txt").read_text().strip()
cookies = {p.split("=", 1)[0].strip(): p.split("=", 1)[1].strip() for p in raw.split(";") if "=" in p}

s = requests.Session(impersonate="firefox135")
for k, v in cookies.items():
    s.cookies.set(k, v, domain=".twinspires.com")
s.headers.update({
    "Accept": "application/json, text/plain, */*",
    "SessionID": cookies["SessionID"],
    "Authorization": f"Bearer {cookies['JWT_Session']}",
    "Referer": "https://www.twinspires.com/bet/todays-races/time",
})

print("=== tracksInfo format probes ===")
formats = [
    ("HOO", "single track code"),
    ("HOO,20260430", "track,date"),
    ("HOO|20260430|12", "pipe"),
    ("HOO_20260430_12", "underscore"),
    ("HOO-USA", "with country"),
    ('HOO,USA,TB', "track,country,breed"),
    ('[{"track":"HOO","raceDate":"20260430"}]', "json array"),
    (json.dumps([{"trackBrisCode": "HOO", "raceDate": "20260430"}]), "json with brisCode"),
    ("HOO/20260430", "slash"),
    ("HOO:20260430", "colon"),
    ("HOO|TB|USA|20260430", "pipe full"),
    ("HOO,12,20260430", "track,race,date"),
    ('{"track":"HOO"}', "json object single"),
]

for fmt, label in formats:
    r = s.get("https://www.twinspires.com/adw/track/OddsMtpPost",
              params={"tracksInfo": fmt}, timeout=10)
    body = r.text[:300].replace("\n", " ")
    print(f"  ?tracksInfo={fmt!r} ({label}) → [{r.status_code}] {body[:200]}")

# Also probe the /adw/track/ root to see what other endpoints exist
print()
print("=== other /adw/track/ endpoints ===")
for path in ["/adw/track/getallraces", "/adw/track/scratches", "/adw/track/list", "/adw/track/tracks"]:
    r = s.get(f"https://www.twinspires.com{path}", timeout=10)
    print(f"  {path} → [{r.status_code}] {r.text[:200]}")
