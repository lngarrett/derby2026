#!/usr/bin/env python3
"""Try various tracks + capture exact request shape."""
from __future__ import annotations
from pathlib import Path
from curl_cffi import requests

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

# Pull the upcomingTracks list (auth'd)
r = s.get("https://www.twinspires.com/api/bdsio/bds/upcomingtracks",
          params={"begindate": "20260430", "enddate": "20260501"}, timeout=15)
print(f"upcomingtracks → [{r.status_code}]")
data = r.json()
us_tb = []
for t in data.get("upcomingTracks", []):
    info = t["upcomingTrack"]
    if info["country"] == "USA" and info["track_type"] == "TB":
        us_tb.append(info)
print(f"  US TB tracks: {len(us_tb)}")
print()

# Find tracks active right now
print("=== Try OddsMtpPost on each active US TB ===")
for info in us_tb[:15]:
    tk = info["bris_code"]
    for fmt in [tk, f"{tk},{info['race_date'].replace('-','')}", f"{tk},USA"]:
        r = s.get("https://www.twinspires.com/adw/track/OddsMtpPost",
                  params={"tracksInfo": fmt}, timeout=10)
        ct = r.headers.get("content-type", "")[:30]
        body = r.text[:300].replace("\n", " ")
        if r.status_code != 204 and r.status_code != 400:
            print(f"  {tk} fmt={fmt!r} → [{r.status_code}/{ct}] {body[:200]}")
            break
        elif r.status_code == 200 and r.text:
            print(f"  {tk} fmt={fmt!r} → [200] DATA: {body[:300]}")
            break
    else:
        continue

print()
print("=== try wpsfullpools-equiv (modern) ===")
for path in ["/adw/track/wpsfullpools", "/adw/track/wpsFullPools", "/adw/track/exoticpools",
             "/adw/track/willpays", "/adw/track/scratches"]:
    for tk in ["SH", "RP", "DED", "CT", "HOO"]:
        r = s.get(f"https://www.twinspires.com{path}",
                  params={"tracksInfo": tk}, timeout=10)
        body = r.text[:250].replace("\n", " ")
        if r.status_code != 400 and r.status_code != 404 and (r.text and r.text != ""):
            print(f"  {path}?tracksInfo={tk} → [{r.status_code}] {body[:200]}")
