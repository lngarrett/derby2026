#!/usr/bin/env python3
"""Replicate the EXACT browser cURL → fetch live odds.

Then test:
  1) Aus Mackay R3 (the user's reference race) → confirm format works
  2) Charles Town R8 / Delta Downs R13 (live US TB) → confirm US TB tracks work
  3) Find TS internal track code for Churchill Downs
  4) Check JWT expiry + Set-Cookie response → durability assessment
"""
from __future__ import annotations
import base64
import json
import time
from pathlib import Path
from curl_cffi import requests

raw = Path("/home/logan/derby/.secrets/ts_cookies.txt").read_text().strip()
cookies = {p.split("=", 1)[0].strip(): p.split("=", 1)[1].strip() for p in raw.split(";") if "=" in p}

# Decode JWT to see expiry
def decode_jwt(token: str) -> dict:
    parts = token.split(".")
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    return json.loads(base64.urlsafe_b64decode(payload))

jwt_payload = decode_jwt(cookies["JWT_Session"])
print(f"JWT exp: {jwt_payload['exp']} ({time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(jwt_payload['exp']))})")
print(f"JWT ses: {jwt_payload['ses']} ({time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(jwt_payload['ses']))})")
print(f"now is:    {int(time.time())} ({time.strftime('%Y-%m-%d %H:%M:%S')})")
print()

s = requests.Session(impersonate="firefox135")
for k, v in cookies.items():
    s.cookies.set(k, v, domain=".twinspires.com")

s.headers.update({
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:149.0) Gecko/20100101 Firefox/149.0",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br, zstd",
    "Referer": "https://www.twinspires.com/bet/program/classic/aus-mackay/A86/Thoroughbred/3/advanced",
    "SessionID": cookies["SessionID"],
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "Connection": "keep-alive",
    "TE": "trailers",
})

print("=== TEST 1: Aus Mackay R3 (replicate user's exact request) ===")
r = s.get("https://www.twinspires.com/adw/legacy/tote/wpsfullpools",
          params={"username": "my_tux", "track": "A86", "type": "Thoroughbred", "race": 3},
          timeout=15)
print(f"  status: {r.status_code} ct: {r.headers.get('content-type')}")
if r.status_code == 200 and "json" in r.headers.get("content-type", ""):
    data = r.json()
    if "Error" not in data:
        entries = data.get("WPSPools", {}).get("Entries", [])
        print(f"  ✅ {len(entries)} entries with live pool data")
        for e in entries[:3]:
            print(f"    #{e.get('ProgramNumber')} Win={e.get('Win')} Place={e.get('Place')} Show={e.get('Show')} WinPct={e.get('WinPct')}")
    else:
        print(f"  ERROR: {data['Error']}")
else:
    print(f"  body: {r.text[:300]}")

# Capture Set-Cookie to see if cookies refresh
new_cookies = []
for c in s.cookies.jar:
    new_cookies.append(c.name)
print(f"  cookie count after: {len(new_cookies)}")

print()
print("=== TEST 2: try US tracks with various code formats ===")
# US TB tracks live right now
for track_label, codes in [
    ("Charles Town", ["CT", "CHT", "USS", "C44", "CHA"]),
    ("Delta Downs", ["DED", "DDD", "DD", "DLD"]),
    ("Sam Houston", ["SH", "SHR", "SHP", "HOU"]),
    ("Remington", ["RP", "REM", "RMP"]),
]:
    print(f"  --- {track_label} ---")
    for tk in codes:
        for race in [8, 9, 10, 11, 12, 13]:
            r = s.get("https://www.twinspires.com/adw/legacy/tote/wpsfullpools",
                      params={"username": "my_tux", "track": tk, "type": "Thoroughbred", "race": race},
                      timeout=8)
            if r.status_code == 200 and "json" in r.headers.get("content-type", ""):
                data = r.json()
                if "Error" not in data and data.get("WPSPools", {}).get("Entries"):
                    entries = data["WPSPools"]["Entries"]
                    print(f"    ✅ track={tk} race={race}: {len(entries)} entries")
                    print(f"       first: {entries[0]}")
                    break
        else:
            continue
        break

print()
print("=== TEST 3: Find Churchill Downs internal code ===")
# Probe upcomingtracks for internal code
r = s.get("https://www.twinspires.com/api/bdsio/bds/upcomingtracks",
          params={"begindate": "20260501", "enddate": "20260502"}, timeout=15)
data = r.json()
for t in data.get("upcomingTracks", []):
    info = t["upcomingTrack"]
    if "churchill" in info.get("track_name", "").lower():
        print(f"  Found: {info}")
        # Try TS internal code variants
        for tk in [info["bris_code"], info.get("track_id"), "C66", "CD9", "CDX"]:
            if not tk:
                continue
            r2 = s.get("https://www.twinspires.com/adw/legacy/tote/wpsfullpools",
                       params={"username": "my_tux", "track": tk, "type": "Thoroughbred", "race": 13},
                       timeout=8)
            if r2.status_code == 200 and "json" in r2.headers.get("content-type", ""):
                d2 = r2.json()
                err = d2.get("Error", {}).get("Description", "")
                print(f"    track={tk} → {err if err else 'OK with entries'}")

print()
print("=== TEST 4: getAllRaces (to discover all internal track codes) ===")
r = s.get("https://www.twinspires.com/adw/legacy/tote/getAllRaces",
          params={"username": "my_tux", "type": "Thoroughbred"}, timeout=15)
print(f"  status: {r.status_code}")
if r.status_code == 200 and "json" in r.headers.get("content-type", ""):
    data = r.json()
    if "Error" not in data:
        # Show structure
        print(f"  top keys: {list(data.keys())}")
        races = data.get("Races", data.get("races", []))
        if isinstance(races, list):
            print(f"  races list: {len(races)} entries")
            if races:
                print(f"  first: {json.dumps(races[0])[:500]}")
        else:
            print(f"  body excerpt: {json.dumps(data)[:500]}")
    else:
        print(f"  ERROR: {data['Error']}")
else:
    print(f"  body: {r.text[:200]}")
