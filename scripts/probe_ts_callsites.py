#!/usr/bin/env python3
"""Find the actual call signatures (params) for tote endpoints in the bundle."""
from __future__ import annotations
import re
from curl_cffi import requests

s = requests.Session(impersonate="chrome120")
s.get("https://www.twinspires.com/bet/program/todays-races", timeout=20)
text = s.get("https://www.twinspires.com/bet/main.e480d5431ccdf0ae.js", timeout=30).text

for ep in [
    "tote/willpays", "tote/exoticpools", "tote/oddsmtppost",
    "tote/wpsfullpools", "tote/getAllRaces", "upcomingtracks",
]:
    print(f"=== context around '{ep}' ===")
    idx = 0
    found = 0
    while found < 4:
        i = text.find(ep, idx)
        if i < 0:
            break
        # show 250 chars before and 350 after, condensed
        ctx = text[max(0, i - 250): i + 350]
        ctx = re.sub(r"\s+", " ", ctx)
        print(f"  [{i}] ...{ctx}...")
        idx = i + 1
        found += 1
    print()
