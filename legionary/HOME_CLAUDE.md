# What this machine is doing right now (Derby/Oaks weekend, May 1-2 2026)

**Live site:** https://derby.node44.com

This machine (Legionary) is scraping live TwinSpires tote odds every 5 min
when a CD race is within 30 min of post, and POSTing the snapshots to the
EC2-hosted Flask app at derby.node44.com. The user logs in via their
TwinSpires browser session; their cookies are saved here and used by the
scraper to authenticate.

If the user opens Claude in this machine and says anything about **"tokens",
"cookies", "auth", "refresh", "expired", "WTF", "broken", "site shows
morning line", "no live odds", "BRIS MORNING LINE", "401", "User null",
"permissions"** — they almost certainly need to refresh the cookies.

## DO THIS — refresh the cookies (30 seconds)

The user needs to do step 1 themselves in their browser. You handle steps 2-3.

**Step 1 — User does this in their browser:**

1. Open https://www.twinspires.com — make sure they're logged in
2. Press **F12** (open DevTools) → click **Network** tab
3. Press F5 to reload
4. Click any request to `www.twinspires.com` (any one)
5. Right side: **Request Headers** → find the `cookie:` line (lowercase)
6. Right-click on it → **Copy value** (Firefox) or copy the whole text after `cookie: ` (Chrome)

**Step 2 — User pastes the blob to you, then you run:**

```bash
~/derby-scraper/refresh-cookies.sh 'PASTE_THE_COOKIE_BLOB_HERE'
```

The script:
- Saves to `~/.config/derby-scraper/cookies.txt` (chmod 600)
- Runs a force-scrape against a known-live track to validate auth
- Reports `✅ N live entries pulled — auth working` if successful

**Step 3 — Verify it's actually working on the site:**

Open https://derby.node44.com — within 5 min the scraper timer should pick
up fresh data. If a race is in the active window (≤30 MTP), the page should
show **Odds source: LIVE TOTE** instead of `BRIS MORNING LINE`. If it
doesn't update within 5 min, check the log:

```bash
tail -20 ~/derby-scraper/scrape.log
```

## How to test the scraper RIGHT NOW (without waiting 5 min)

```bash
~/derby-scraper/.venv/bin/python ~/derby-scraper/scrape.py --force
```

This bypasses the 30-MTP gate. It will scrape whatever the next CD race is
and POST it to the site. If it succeeds, you'll see:

```
[<timestamp>] target: CD <date> R<n> at <iso> (MTP=<n>)
[<timestamp>] WPS=True OddsMTP=True (R<n>)
[<timestamp>] POST → 200: {"file":"...","ok":true,"race":<n>}
```

If it shows `User 'null' does not have permissions` — cookies are expired,
go back to "DO THIS — refresh the cookies" above.

## Other things that can go wrong (rarely)

| Symptom | Likely cause | Fix |
|---|---|---|
| `Access Denied` / `Pardon Our Interruption` | Akamai bot detect | Try `chrome120` impersonation in `make_session` (currently `firefox135`) |
| Empty entries (`WPS=False OddsMTP=False`) | Race wagering not yet open | Wait — wagering opens morning of race day for CD |
| Timer not firing | systemd issue | `systemctl --user restart derby-scraper.timer` |
| Site not updating | EC2 ingest auth or DNS | Check `~/derby-scraper/scrape.log` for POST status; check `https://derby.node44.com/api/health` |

## File map

```
~/derby-scraper/
  scrape.py              — scraper (one-shot, runs every 5 min via timer)
  refresh-cookies.sh     — the script user runs to update auth
  CLAUDE.md              — detailed context (you're reading the home-dir version)
  scrape.log             — append-only run log
  snapshots/             — local backup of every snapshot

~/.config/derby-scraper/
  cookies.txt            — TwinSpires session cookies (replaced by refresh script)
  .env                   — INGEST_URL + DERBY_INGEST_USER + DERBY_INGEST_PASS

~/.config/systemd/user/
  derby-scraper.service  — one-shot service unit
  derby-scraper.timer    — fires every 5 min

# Site (running elsewhere on EC2):
# https://derby.node44.com
```

## How to tell at a glance if everything's healthy

```bash
# Quick status check — recent log + timer state
tail -5 ~/derby-scraper/scrape.log
systemctl --user list-timers derby-scraper.timer

# Site health (200 = good)
curl -s https://derby.node44.com/api/health
```

## Race times for reference

- **Friday May 1** (Oaks Day): post times 12:30 PM through 6:51 PM ET
  - **Kentucky Oaks**: Race 13, post **6:51 PM ET**
- **Saturday May 2** (Derby Day): post times 10:30 AM through 8:00 PM ET
  - **Kentucky Derby**: Race 12, post **6:57 PM ET**

The scraper window is ±30 min of post — outside that window, it skips.

---

If anything else seems weird, see `~/derby-scraper/CLAUDE.md` for deeper
architecture detail.
