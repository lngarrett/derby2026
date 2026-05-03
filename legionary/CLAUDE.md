# derby-scraper — context for future Claude sessions

This directory contains the **TwinSpires live odds scraper** that runs on
Legionary. It pulls live tote pool data from TwinSpires every 5 minutes (when
the next CD race is within 30 minutes of post) and POSTs JSON snapshots to
`https://derby.node44.com/api/odds`.

## Quick health check

```bash
# Run once manually, see what it does
~/derby-scraper/.venv/bin/python ~/derby-scraper/scrape.py --force

# Check recent log
tail -30 ~/derby-scraper/scrape.log

# See systemd timer status
systemctl --user status derby-scraper.timer
journalctl --user -u derby-scraper.service --since "1 hour ago"
```

## When something breaks

### Symptom: log shows `User 'null' does not have permissions`

The `JWT_Session` cookie expired. The user must re-login to TwinSpires in
their browser and paste fresh cookies.

**Refresh procedure:**

1. User opens https://www.twinspires.com in their browser, ensures logged in
2. F12 → Network tab → reload
3. Click any request to `www.twinspires.com`
4. Copy the entire `cookie:` header value
5. Paste into `~/.config/derby-scraper/cookies.txt` (replace existing
   contents)

Alternatively the user can paste cookies and ask Claude to update the file.
The cookie file should contain ONE line, the entire cookie blob:
`name1=value1; name2=value2; ...`.

### Symptom: log shows `Access Denied` or `Pardon Our Interruption`

Akamai bot detection escalated. Steps:

1. Confirm `curl_cffi` is up to date: `pip install -U curl_cffi`
2. Try a different impersonation profile (in `make_session`, change
   `impersonate="firefox135"` to `chrome120`, `chrome131`, etc.)
3. If still blocked, the IP may be flagged. Try running from a different host.

### Symptom: snapshots empty (no Entries)

Wagering hasn't opened for that race yet. CD wagering opens roughly when
advance betting begins (usually morning of the race day). This is expected
behavior the night before. Empty snapshots are still posted; the app falls
back to BRIS morning line in the UI.

## Files

```
scrape.py              — main scraper (run once per invocation)
~/.config/derby-scraper/
  cookies.txt          — TwinSpires session cookies (refresh as needed)
  .env                 — INGEST_URL, DERBY_INGEST_USER, DERBY_INGEST_PASS
scrape.log             — append-only log (one line per run)
snapshots/             — local copy of every snapshot (debugging)
```

## How it works (architecture)

1. **Schedule lookup** — `SCHEDULE` dict maps `YYYYMMDD → race_num → "HH:MM" ET`.
   Computes scheduled post time for every CD race over the weekend.

2. **Window check** — finds next CD race; if `MTP > 30` (default) or
   `MTP < -2`, exits without scraping. systemd fires every 5 min, so on a
   non-active period nothing happens.

3. **TLS impersonation** — uses `curl_cffi` with `firefox135` profile to
   bypass Akamai TLS fingerprinting. Plain `requests` doesn't work — Akamai
   blocks it.

4. **Auth** — TwinSpires session cookies + `SessionID` header. The `username=my_tux`
   query parameter is hardcoded in the TS frontend (it's a system user, not
   the actual user). Without it the API returns "User null does not have
   permissions".

5. **Three endpoints per race** —
   - `/adw/legacy/tote/wpsfullpools` (Win/Place/Show pools per horse, %)
   - `/adw/legacy/tote/oddsmtppost` (live win odds, MTP, post time)
   - `/adw/legacy/tote/exoticpools` (total exotic pools by type)

6. **Snapshot POST** — packages all three endpoint responses + metadata into
   one JSON, POSTs with HTTP basic auth to the Flask app at
   `https://derby.node44.com/api/odds`. Auth fails → exit code 1 (systemd
   logs failure).

## Why these specific choices?

- **`my_tux` literal**: the TwinSpires Angular frontend hardcodes this in
  every API request. It's not the user's username. Discovered by inspecting
  Network tab on a real browser session. If TwinSpires changes this, the
  scraper breaks.

- **`firefox135` impersonation**: Akamai checks TLS fingerprints. Headless
  Chromium (Playwright) gets blocked. Curl with `chrome120` impersonation
  works for static pages. Firefox impersonation matches the user's actual
  browser (Firefox 149 on Linux).

- **Query params** (`username`, `track`, `type`, `race`): all four are
  required. Track is the BRIS code (CD for Churchill Downs). Type is
  `Thoroughbred` (capitalized).

- **Schedule baked in**: posting times rarely change for a major card. If
  CD changes the post times the day of, the scraper might miss the window.
  Override with `--force` and `--race N` to scrape a specific race anyway.

## Modifying the scraper

If you need to add a new endpoint, race date, or change cadence:

- Add new endpoint paths to `ENDPOINTS` tuple in `scrape.py`
- Update `SCHEDULE` for new race days
- `LEAD_MIN` env var controls the scrape window (default 30 min)
- The systemd timer fires every 5 min — change `OnUnitActiveSec=` in the
  timer unit if you want different cadence

## What good looks like

A successful run looks like:

```
[2026-05-01 22:51:30Z] target: CD 20260501 R13 at 2026-05-01T22:51:00+00:00 (MTP=29)
[2026-05-01 22:51:32Z] WPS=True OddsMTP=True (R13)
[2026-05-01 22:51:32Z] POST → 200: {"file":"CD_13_20260501T225132Z.json","ok":true,"race":13}
```

A skipped run (race not yet in window):

```
[2026-05-01 12:00:00Z] target: CD 20260501 R13 at 2026-05-01T22:51:00+00:00 (MTP=651)
[2026-05-01 12:00:00Z] out of window (MTP=651, lead=30) — skip
```
