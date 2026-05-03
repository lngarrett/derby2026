#!/usr/bin/env python3
"""Probe the discovered tote endpoints with various param shapes."""
from __future__ import annotations
import json
from curl_cffi import requests

BASE = "https://www.twinspires.com"

# Build a session that has TwinSpires cookies (Akamai sensor data, BMP_SESSION etc.)
s = requests.Session(impersonate="chrome120")
print("[*] warming session...")
r = s.get(f"{BASE}/bet/program/todays-races", timeout=20)
print(f"    status={r.status_code}, cookies: {len(s.cookies.jar)} jar entries")

# Also visit a specific race page to set context cookies
print("[*] visiting CD race page...")
r = s.get(f"{BASE}/bet/program/todays-races/CD/12", timeout=20)
print(f"    status={r.status_code}")

# Try discovered endpoints with empty params first, to see required signature
endpoints = [
    "/adw/legacy/tote/getAllRaces",
    "/adw/legacy/tote/oddsmtppost",
    "/adw/legacy/tote/wpsfullpools",
    "/adw/legacy/tote/exoticpools",
    "/adw/tote/willpays",
    "/adw/tote/exoticpools",
]

print()
for ep in endpoints:
    url = f"{BASE}{ep}"
    print(f"=== GET {ep} ===")
    rr = s.get(url, timeout=15, headers={"Accept": "application/json"})
    ct = rr.headers.get("content-type", "")
    print(f"  status={rr.status_code} type={ct} size={len(rr.content)}")
    snippet = rr.text[:400].replace("\n", " ")
    print(f"  body: {snippet}")
    print()

# Parametrized try: getAllRaces probably needs a date and/or track
print("=== variants ===")
for params in [
    {"date": "20260501"},
    {"date": "20260501", "track": "CD"},
    {"trackCode": "CD"},
    {"raceDate": "20260501"},
]:
    rr = s.get(f"{BASE}/adw/legacy/tote/getAllRaces", params=params, timeout=10,
               headers={"Accept": "application/json"})
    print(f"  getAllRaces?{params} → {rr.status_code} ({len(rr.content)}b) "
          f"snippet={rr.text[:200]!r}")
