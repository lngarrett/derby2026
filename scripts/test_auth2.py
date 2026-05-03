#!/usr/bin/env python3
"""Test auth with various header strategies."""
from __future__ import annotations
import re
import sys
from pathlib import Path
from curl_cffi import requests

COOKIE_FILE = Path(__file__).resolve().parent.parent / ".secrets" / "ts_cookies.txt"
COOKIES_RAW = COOKIE_FILE.read_text().strip()

# Parse cookies into dict
def parse_cookies(s: str) -> dict:
    out = {}
    for piece in s.split(";"):
        piece = piece.strip()
        if not piece or "=" not in piece:
            continue
        k, _, v = piece.partition("=")
        out[k.strip()] = v.strip()
    return out

cookies = parse_cookies(COOKIES_RAW)
print(f"parsed {len(cookies)} cookies: {list(cookies.keys())}")

JWT = cookies.get("JWT_Session", "")
print(f"JWT_Session present: {bool(JWT)} (len={len(JWT)})")

# Test 1: cookies dict (curl_cffi will set Cookie: header from this)
print("\n=== Test 1: cookies as dict ===")
s = requests.Session(impersonate="chrome120")
for k, v in cookies.items():
    s.cookies.set(k, v, domain=".twinspires.com")
s.headers.update({
    "Accept": "application/json",
    "Referer": "https://www.twinspires.com/bet/program/todays-races",
})
r = s.get("https://www.twinspires.com/api/ecomm/ami/customer", timeout=10)
print(f"  /api/ecomm/ami/customer → [{r.status_code}] {r.text[:300]}")

r = s.get("https://www.twinspires.com/adw/legacy/tote/oddsmtppost",
          params={"track": "HOO"}, timeout=10)
print(f"  /adw/legacy/tote/oddsmtppost?track=HOO → [{r.status_code}] {r.text[:300]}")

# Test 2: with Authorization Bearer JWT
print("\n=== Test 2: + Authorization Bearer JWT ===")
s2 = requests.Session(impersonate="chrome120")
for k, v in cookies.items():
    s2.cookies.set(k, v, domain=".twinspires.com")
s2.headers.update({
    "Accept": "application/json",
    "Authorization": f"Bearer {JWT}",
    "Referer": "https://www.twinspires.com/bet/program/todays-races",
})
r = s2.get("https://www.twinspires.com/api/ecomm/ami/customer", timeout=10)
print(f"  /api/ecomm/ami/customer → [{r.status_code}] {r.text[:300]}")
r = s2.get("https://www.twinspires.com/adw/legacy/tote/oddsmtppost",
           params={"track": "HOO"}, timeout=10)
print(f"  /adw/legacy/tote/oddsmtppost?track=HOO → [{r.status_code}] {r.text[:300]}")

# Test 3: visit the site first (warm), then call
print("\n=== Test 3: visit page first then call ===")
s3 = requests.Session(impersonate="chrome120")
for k, v in cookies.items():
    s3.cookies.set(k, v, domain=".twinspires.com")
r = s3.get("https://www.twinspires.com/bet/program/todays-races", timeout=15)
print(f"  warm → [{r.status_code}] cookies after: {len(s3.cookies.jar)}")
s3.headers.update({
    "Accept": "application/json",
    "Referer": "https://www.twinspires.com/bet/program/todays-races",
})
r = s3.get("https://www.twinspires.com/api/ecomm/ami/customer", timeout=10)
print(f"  /api/ecomm/ami/customer → [{r.status_code}] {r.text[:300]}")
r = s3.get("https://www.twinspires.com/adw/legacy/tote/oddsmtppost",
           params={"track": "HOO"}, timeout=10)
print(f"  /adw/legacy/tote/oddsmtppost → [{r.status_code}] {r.text[:300]}")

# Test 4: Look at what cookies we actually sent (sanity)
print("\n=== Test 4: dump request headers ===")
print(f"  s3 has {len(s3.cookies.jar)} cookies")
for c in s3.cookies.jar:
    print(f"    {c.name}={c.value[:40]}... domain={c.domain}")
