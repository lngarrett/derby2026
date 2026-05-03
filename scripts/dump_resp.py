from pathlib import Path
from curl_cffi import requests

raw = Path("/home/logan/derby/.secrets/ts_cookies.txt").read_text().strip()
cookies = {p.split("=", 1)[0].strip(): p.split("=", 1)[1].strip() for p in raw.split(";") if "=" in p}

s = requests.Session(impersonate="chrome120")
for k, v in cookies.items():
    s.cookies.set(k, v, domain=".twinspires.com")

jwt = cookies["JWT_Session"]
s.headers.update({
    "Accept": "application/json, text/plain, */*",
    "SessionID": cookies["SessionID"],
    "Authorization": f"Bearer {jwt}",
    "Referer": "https://www.twinspires.com/bet/program/todays-races",
})
r = s.get("https://www.twinspires.com/adw/legacy/tote/oddsmtppost",
          params={"track": "HOO"}, timeout=10)
print(f"status: {r.status_code}")
print(f"content-type: {r.headers.get('content-type')}")
print(f"length: {len(r.text)}")
print()
print("BODY:")
print(r.text)
