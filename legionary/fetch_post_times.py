"""Pull REAL post times from TwinSpires getAllRaces and emit Python dict."""
from pathlib import Path
from curl_cffi import requests
import json
import sys

raw = Path("/home/logan/.config/derby-scraper/cookies.txt").read_text().strip()
cookies = {p.split("=", 1)[0].strip(): p.split("=", 1)[1].strip() for p in raw.split(";") if "=" in p}

s = requests.Session(impersonate="firefox135")
for k, v in cookies.items():
    s.cookies.set(k, v, domain=".twinspires.com")
s.headers.update({
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:149.0) Gecko/20100101 Firefox/149.0",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.twinspires.com/bet/program/classic/churchill-downs/CD/Thoroughbred/13/advanced",
    "SessionID": cookies["SessionID"],
})

r = s.get("https://www.twinspires.com/adw/legacy/tote/getAllRaces",
          params={"username": "my_tux", "track": "CD", "type": "Thoroughbred"}, timeout=15)
print(f"status: {r.status_code}", file=sys.stderr)
d = r.json()

if "Error" in d:
    print(f"ERROR: {d['Error']}", file=sys.stderr)
    sys.exit(1)

races = d.get("AllRaces", [])
print(f"got {len(races)} races", file=sys.stderr)
print()
for race in races:
    rn = race.get("RaceNumber")
    pt = race.get("PostTime")  # ISO UTC
    cls = race.get("RaceClassification", "")
    print(f"R{rn:>2}  PostTime(UTC)={pt}  ({cls})")
