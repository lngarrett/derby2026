#!/usr/bin/env python3
"""Search bundle for the actual param names sent to tote endpoints."""
from __future__ import annotations
import re
from curl_cffi import requests

s = requests.Session(impersonate="chrome120")
s.get("https://www.twinspires.com/bet/program/todays-races", timeout=20)
text = s.get("https://www.twinspires.com/bet/main.e480d5431ccdf0ae.js", timeout=30).text

# Look for the Ld wrapper definition (decorator factory) — usually maps params to query strings
# Also look for URL string concatenation involving these endpoints
for substr in ["willpays?", "oddsmtppost?", "exoticpools?", "wpsfullpools?", "getAllRaces?"]:
    idx = 0
    print(f"=== '{substr}' ===")
    while True:
        i = text.find(substr, idx)
        if i < 0: break
        ctx = text[max(0, i - 100): i + 300]
        ctx = re.sub(r"\s+", " ", ctx)
        print(f"  ...{ctx}...")
        idx = i + 1
    print()

# Also search for the actual bet-type strings in vicinity of willpays
print("=== bet type / wager type constants ===")
for kw in ["WIN", "EXACTA", "TRIFECTA", "PICK_3", "DAILY_DOUBLE", "WPS", "QUINELLA", "type:'"]:
    cnt = text.count(kw)
    if cnt:
        # show one example context
        i = text.find(kw)
        ctx = text[max(0, i - 80): i + 150]
        ctx = re.sub(r"\s+", " ", ctx)
        print(f"  {kw} ({cnt}x): ...{ctx}...")
