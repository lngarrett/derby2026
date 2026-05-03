#!/usr/bin/env python3
"""Search TwinSpires JS bundle for live-odds / pool / WebSocket patterns."""
from __future__ import annotations
import re
from curl_cffi import requests

BASE = "https://www.twinspires.com"


def main():
    s = requests.Session(impersonate="chrome120")
    s.get(f"{BASE}/bet/program/todays-races", timeout=20)
    r = s.get(f"{BASE}/bet/main.e480d5431ccdf0ae.js", timeout=30)
    text = r.text

    print("=== keyword counts ===")
    for kw in [
        "odds", "WillPay", "willpay", "pool", "tote", "wsUrl", "wsURL",
        "websocket", "signalr", "/hub", "program/", "getRunner", "getRace",
        "RaceData", "raceList", "trackList", "subscribe", "PUSHER",
        "scoreboard", "minutes", "mtp", "MTP",
    ]:
        print(f"  {kw}: {text.lower().count(kw.lower())}")

    print("\n=== url-ish patterns containing odds/pool/tote/wager/runner/race ===")
    for label, pat in [
        ("odds path", r'["\']/[A-Za-z0-9._/-]*odds?[A-Za-z0-9._/-]*["\']'),
        ("pool path", r'["\']/[A-Za-z0-9._/-]*[Pp]ool[A-Za-z0-9._/-]*["\']'),
        ("tote path", r'["\']/[A-Za-z0-9._/-]*[Tt]ote[A-Za-z0-9._/-]*["\']'),
        ("wager path", r'["\']/[A-Za-z0-9._/-]*[Ww]ager[A-Za-z0-9._/-]*["\']'),
        ("runner path", r'["\']/[A-Za-z0-9._/-]*[Rr]unner[A-Za-z0-9._/-]*["\']'),
        ("race path", r'["\']/[A-Za-z0-9._/-]*[Rr]ace[A-Za-z0-9._/-]*["\']'),
        ("ws urls", r'wss?://[^\s"\'<>]+'),
        ("api/race", r'["\']/api/[A-Za-z0-9._/-]*[Rr]ace[A-Za-z0-9._/-]*["\']'),
    ]:
        print(f"\n--- {label} ---")
        found = set()
        for m in re.findall(pat, text):
            mm = m.strip("'\"`")
            if mm and len(mm) < 200:
                found.add(mm)
        for m in sorted(found)[:30]:
            print(f"  {m}")


if __name__ == "__main__":
    main()
