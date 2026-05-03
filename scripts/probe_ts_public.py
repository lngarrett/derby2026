#!/usr/bin/env python3
"""Probe the no-auth tote endpoints with track + race params."""
from __future__ import annotations
import json
from curl_cffi import requests

BASE = "https://www.twinspires.com"
s = requests.Session(impersonate="chrome120")
s.get(f"{BASE}/bet/program/todays-races", timeout=20)

# Common Churchill Downs codes: 'CD' or 'CDX' or 'CDS'
print("=== willpays variations ===")
for tk in ["CD", "CDS", "CDX", "CHD"]:
    for params in [
        {"track": tk},
        {"track": tk, "race": 12, "date": "20260501"},
        {"track": tk, "raceNumber": 12, "raceDate": "20260501"},
        {"track": tk, "raceNumber": "12"},
        {"trackBrisCode": tk, "raceNumber": "12"},
    ]:
        r = s.get(f"{BASE}/adw/tote/willpays", params=params, timeout=10,
                  headers={"Accept": "application/json"})
        body = r.text[:300]
        print(f"  willpays?{params} → {r.status_code} {body[:200]!r}")
    print()

print("=== exoticpools variations ===")
for tk in ["CD", "CDS"]:
    for params in [
        {"track": tk},
        {"track": tk, "race": 12, "date": "20260501"},
        {"track": tk, "raceNumber": 12, "raceDate": "20260501"},
    ]:
        r = s.get(f"{BASE}/adw/tote/exoticpools", params=params, timeout=10,
                  headers={"Accept": "application/json"})
        body = r.text[:300]
        print(f"  exoticpools?{params} → {r.status_code} {body[:200]!r}")
    print()

# Look for non-tote endpoints that might give odds without auth.
# /apigw/programsearch/runner sounds public-ish
print("=== programsearch/runner ===")
for params in [
    {},
    {"track": "CD"},
    {"track": "CD", "race": 12},
]:
    r = s.get(f"{BASE}/apigw/programsearch/runner", params=params, timeout=10,
              headers={"Accept": "application/json"})
    print(f"  /apigw/programsearch/runner?{params} → {r.status_code}: {r.text[:200]!r}")

# Try the upcomingtracks
print("\n=== upcomingtracks ===")
for path in ["/api/bdsio/bds/upcomingtracks", "/api/bdsio/bds/upcomingTracks"]:
    r = s.get(f"{BASE}{path}", timeout=10, headers={"Accept": "application/json"})
    print(f"  {path} → {r.status_code}: {r.text[:300]!r}")
