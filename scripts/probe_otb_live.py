#!/usr/bin/env python3
"""Find a live USA TB track on OTB and inspect its runner data."""
from curl_cffi import requests
import json

s = requests.Session(impersonate="chrome120")

r = s.get("https://ojlbo7v5hb.execute-api.us-west-2.amazonaws.com/current_races/v2", timeout=15)
data = r.json()
candidates = []
for tk in data["todaysraces"]["tracks"]:
    name = tk["name"].lower()
    if any(s in name for s in ["churchill", "charles town", "hoosier", "remington", "sam houston",
                                 "delta", "fair grounds", "keeneland", "belmont", "saratoga",
                                 "woodbine", "penn", "santa anita", "gulfstream", "tampa"]):
        try:
            mtp_int = int(tk["mtp"])
        except Exception:
            mtp_int = 9999
        candidates.append((mtp_int, tk))

candidates.sort(key=lambda x: x[0])
print("=== TB candidates by MTP ===")
for m, tk in candidates[:10]:
    print(f"  meetno={tk['meetno']:>5} mtp={m:>4} race={tk['currentRace']:<3} {tk['name']}")

# Pick the one with lowest MTP (closest to off)
if candidates:
    _, tk = candidates[0]
    url = f"https://nbw78zf703.execute-api.us-west-2.amazonaws.com/today/v2?meetno={tk['meetno']}"
    print(f"\n=== Probing {tk['name']} (meetno={tk['meetno']}) ===")
    r = s.get(url, timeout=15)
    d = r.json()
    for e in d.get("events", []):
        evno = e.get("eventNo")
        if isinstance(evno, dict):
            evno = evno.get("$numberDouble", evno.get("$numberInt", "?"))
        runners = e.get("runners", [])
        results = e.get("results", {})
        finishers = results.get("finisher", [])
        print(f"\n  Race {evno}: {len(runners)} runners, {len(finishers)} finishers")
        if runners:
            r0 = runners[0]
            print(f"    runner keys: {list(r0.keys())}")
            print(f"    sample: {json.dumps(r0, indent=2)[:600]}")
            break
