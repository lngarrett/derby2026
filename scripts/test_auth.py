#!/usr/bin/env python3
"""Test the authenticated TwinSpires endpoints with the user's session cookies."""
from __future__ import annotations
import json
import sys
from pathlib import Path
from curl_cffi import requests

COOKIE_FILE = Path(__file__).resolve().parent.parent / ".secrets" / "ts_cookies.txt"
COOKIES = COOKIE_FILE.read_text().strip()


def session() -> requests.Session:
    s = requests.Session(impersonate="chrome120")
    s.headers.update({
        "Cookie": COOKIES,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.twinspires.com/bet/program/todays-races",
        "Origin": "https://www.twinspires.com",
    })
    return s


def probe(s, path, params=None, label=""):
    url = f"https://www.twinspires.com{path}"
    r = s.get(url, params=params, timeout=15)
    body = r.text[:300].replace("\n", " ")
    short = f"{label or path} ?{params}" if params else (label or path)
    print(f"  [{r.status_code}] {short}: {body}")
    return r


s = session()

print("=== status check (logged in?) ===")
# Check basic auth working
probe(s, "/api/ecomm/ami/customer", label="auth check")

print()
print("=== legacy tote endpoints (the gold) ===")
# Find a track that's currently active, or use a known live one
candidates_today = [
    ("HOO", "20260430"),  # Hoosier Park (had OFF in user screenshot)
    ("CT", "20260430"),   # Charles Town
    ("RP", "20260430"),   # Remington
    ("SH", "20260430"),   # Sam Houston
    ("DED", "20260430"),  # Delta Downs
]

for tk, dt in candidates_today:
    print(f"\n  --- {tk} on {dt} ---")
    for params in [
        {"track": tk, "raceDate": dt},
        {"trackBrisCode": tk, "raceDate": dt},
        {"track": tk},
        {"track": tk, "raceDate": dt, "raceNumber": 12},
    ]:
        r = s.get("https://www.twinspires.com/adw/legacy/tote/oddsmtppost",
                  params=params, timeout=10)
        body = r.text[:200].replace("\n", " ")
        print(f"    legacy/oddsmtppost ?{params} → [{r.status_code}] {body}")

print()
print("=== /adw/track/oddsmtppost (with auth now) ===")
for params in [
    {},
    {"track": "HOO"},
    {"track": "CD"},
]:
    r = s.get("https://www.twinspires.com/adw/track/oddsmtppost", params=params, timeout=10)
    body = r.text[:300].replace("\n", " ")
    print(f"  ?{params} → [{r.status_code}] {body}")
