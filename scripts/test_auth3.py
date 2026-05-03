#!/usr/bin/env python3
"""Auth test with SessionID custom header (the missing piece)."""
from __future__ import annotations
from pathlib import Path
from curl_cffi import requests

COOKIE_FILE = Path(__file__).resolve().parent.parent / ".secrets" / "ts_cookies.txt"
COOKIES_RAW = COOKIE_FILE.read_text().strip()

def parse_cookies(s):
    out = {}
    for piece in s.split(";"):
        piece = piece.strip()
        if "=" in piece:
            k, _, v = piece.partition("=")
            out[k.strip()] = v.strip()
    return out

cookies = parse_cookies(COOKIES_RAW)
SESSION_ID = cookies.get("SessionID", "")
JWT = cookies.get("JWT_Session", "")
print(f"SessionID: {SESSION_ID}")
print(f"JWT len: {len(JWT)}")

s = requests.Session(impersonate="chrome120")
for k, v in cookies.items():
    s.cookies.set(k, v, domain=".twinspires.com")

# Mirror the actual headers from user's browser
s.headers.update({
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "SessionID": SESSION_ID,                    # ← THE KEY MISSING HEADER
    "Authorization": f"Bearer {JWT}",
    "Referer": "https://www.twinspires.com/bet/program/todays-races",
    "Origin": "https://www.twinspires.com",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
})

print("\n=== /adw/legacy/tote/oddsmtppost (live tracks active right now) ===")
# Hoosier (HOO) had a race OFF in user's screenshot
for tk in ["HOO", "CT", "RP", "SH", "DED", "FE", "CD"]:
    r = s.get("https://www.twinspires.com/adw/legacy/tote/oddsmtppost",
              params={"track": tk}, timeout=10)
    body = r.text[:300].replace("\n", " ")
    print(f"  ?track={tk} → [{r.status_code}] {body}")

print("\n=== getAllRaces ===")
r = s.get("https://www.twinspires.com/adw/legacy/tote/getAllRaces",
          params={"date": "20260430"}, timeout=10)
print(f"  ?date=20260430 → [{r.status_code}] {r.text[:500]}")

print("\n=== exoticpools / wpsfullpools / willpays for HOO ===")
for path in ["/adw/legacy/tote/wpsfullpools", "/adw/legacy/tote/exoticpools",
             "/adw/tote/willpays", "/adw/tote/exoticpools"]:
    r = s.get(f"https://www.twinspires.com{path}",
              params={"track": "HOO"}, timeout=10)
    body = r.text[:200].replace("\n", " ")
    print(f"  {path}?track=HOO → [{r.status_code}] {body}")
