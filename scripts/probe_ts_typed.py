#!/usr/bin/env python3
"""Hit willpays/exoticpools with type values."""
from curl_cffi import requests
import json

s = requests.Session(impersonate="chrome120")
s.get("https://www.twinspires.com/bet/program/todays-races", timeout=20)

print("=== willpays with type variations ===")
for type_val in ["WIN", "EXACTA", "TRIFECTA", "QU", "DD", "P3", "PICK_3", "WPS", "ALL", "PL", "PS"]:
    for params in [
        {"track": "CD", "type": type_val},
        {"track": "CD", "type": type_val, "race": 12},
        {"track": "CD", "type": type_val, "raceNumber": 12, "raceDate": "20260501"},
    ]:
        r = s.get("https://www.twinspires.com/adw/tote/willpays", params=params, timeout=10,
                  headers={"Accept": "application/json"})
        if r.status_code != 400 or "type" not in r.text.lower()[:200]:
            body = r.text[:300]
            print(f"  willpays?{params} → {r.status_code}: {body[:250]}")
        elif "race" in r.text.lower()[:200] or "missing" in r.text.lower():
            body = r.text[:200]
            print(f"  willpays?{params} → {r.status_code}: {body[:200]}")

print("\n=== exoticpools with type ===")
for type_val in ["EXACTA", "TRIFECTA", "QU", "DD", "P3", "ALL"]:
    for params in [
        {"track": "CD", "type": type_val},
        {"track": "CD", "type": type_val, "race": 12},
        {"track": "CD", "type": type_val, "raceNumber": 12, "raceDate": "20260501"},
    ]:
        r = s.get("https://www.twinspires.com/adw/tote/exoticpools", params=params, timeout=10,
                  headers={"Accept": "application/json"})
        body = r.text[:250]
        print(f"  exoticpools?{params} → {r.status_code}: {body[:200]}")

# Also try /adw/track/OddsMtpPost spotted earlier
print("\n=== /adw/track/OddsMtpPost variants ===")
for params in [
    {"track": "CD"},
    {"track": "CD", "raceDate": "20260501"},
    {"track": "CD", "raceDate": "20260501", "raceNumber": 12},
    {"track": "CD", "race": 12},
    {},
]:
    for path in ["/adw/track/OddsMtpPost", "/adw/track/oddsmtppost"]:
        r = s.get(f"https://www.twinspires.com{path}", params=params, timeout=10,
                  headers={"Accept": "application/json"})
        body = r.text[:250]
        print(f"  {path}?{params} → {r.status_code}: {body[:200]}")
