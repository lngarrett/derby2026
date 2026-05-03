from curl_cffi import requests
import json
s = requests.Session(impersonate="chrome120")

for meetno in [79, 73, 16]:  # Sam Houston, Remington, Charles Town
    r = s.get(f"https://nbw78zf703.execute-api.us-west-2.amazonaws.com/today/v2?meetno={meetno}", timeout=15)
    d = r.json()
    print(f"\n=== meet {meetno} ({len(d.get('events', []))} events) ===")
    for e in d["events"]:
        evno = e.get("eventNo")
        if isinstance(evno, dict):
            evno = evno.get("$numberDouble", evno.get("$numberInt"))
        runners = e.get("runners", [])
        finishers = e.get("results", {}).get("finisher", [])
        print(f"  Race {evno}: {len(runners)} runners, {len(finishers)} finishers")
        if runners and not finishers:
            r0 = runners[0]
            print(f"    runner keys: {list(r0.keys())}")
            print(f"    sample: {json.dumps(r0, indent=2)[:800]}")
            break
