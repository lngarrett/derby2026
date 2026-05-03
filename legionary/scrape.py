#!/usr/bin/env python3
"""TwinSpires live odds scraper for Derby/Oaks 2026.

Runs once per invocation. Designed to be triggered by systemd timer or cron
every 5 minutes. Decides whether to scrape based on time-to-post for the next
CD race; only scrapes when the next race's MTP is between 0 and 30.

Configuration (in CONFIG_DIR):
  cookies.txt   — TwinSpires browser session cookies (full Cookie header value)
  .env          — DERBY_INGEST_USER, DERBY_INGEST_PASS, INGEST_URL

Output:
  Posts JSON snapshot to INGEST_URL via HTTP basic auth.
  Logs to LOG_FILE.

Run with --help to see options. See CLAUDE.md in this directory for context
about why each piece exists.
"""
from __future__ import annotations
import argparse
import base64
import json
import os
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests as REQ  # plain HTTP for the ingest POST
from curl_cffi import requests as CR  # for TLS-impersonated TwinSpires GETs

HERE = Path(__file__).resolve().parent
CONFIG_DIR = Path(os.environ.get("DERBY_CONFIG_DIR", os.path.expanduser("~/.config/derby-scraper")))
LOG_FILE = Path(os.environ.get("DERBY_LOG_FILE", str(HERE / "scrape.log")))
COOKIE_FILE = CONFIG_DIR / "cookies.txt"
ENV_FILE = CONFIG_DIR / ".env"

# Marquee races — always polled, always commented on, regardless of MTP.
# Users will be checking the Derby all day; we want fresh live data + tone
# whenever they look, not static fallback until the active window opens.
MARQUEE_RACES: set[tuple[str, int]] = {("20260502", 12)}


# Real post times parsed from official BRIS data on the EC2 host.
# Times are America/Louisville (= EDT/UTC-4 in May), 24-hour format.
# These came from BRIS race_conditions (field 16), NOT hardcoded guesses.
SCHEDULE = {
    # Friday 2026-05-01 (Oaks Day) — Oaks at 8:40 PM (R13)
    "20260501": {
        1: "12:30", 2: "13:00", 3: "13:30", 4: "14:00", 5: "14:35",
        6: "15:12", 7: "15:48", 8: "16:30", 9: "17:12", 10: "18:01",
        11: "18:56", 12: "19:40", 13: "20:40",
    },
    # Saturday 2026-05-02 (Derby Day) — Derby at 6:57 PM (R12)
    "20260502": {
        1: "11:00", 2: "11:32", 3: "12:05", 4: "12:38", 5: "13:12",
        6: "13:53", 7: "14:38", 8: "15:23", 9: "16:06", 10: "16:50",
        11: "17:39", 12: "18:57", 13: "20:00", 14: "20:33",
    },
}

# How early to start scraping a race
LEAD_MIN = int(os.environ.get("DERBY_LEAD_MIN", "30"))

ENDPOINTS = ("wpsfullpools", "exoticpools", "oddsmtppost")
TS_BASE = "https://www.twinspires.com"


def log(msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
    line = f"[{ts}] {msg}\n"
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a") as f:
        f.write(line)


def load_env() -> dict:
    env = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            env[k.strip()] = v.strip().strip("\"'")
    # Allow process env to override
    for k in ("DERBY_INGEST_USER", "DERBY_INGEST_PASS", "INGEST_URL"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env


def parse_cookie_string(s: str) -> dict[str, str]:
    out = {}
    for piece in s.split(";"):
        piece = piece.strip()
        if "=" in piece:
            k, _, v = piece.partition("=")
            out[k.strip()] = v.strip()
    return out


def post_dt_for_race(date_yyyymmdd: str, race_num: int) -> datetime | None:
    times = SCHEDULE.get(date_yyyymmdd, {}).get(race_num)
    if not times:
        return None
    hh, mm = times.split(":")
    naive = datetime.strptime(f"{date_yyyymmdd} {hh}:{mm}", "%Y%m%d %H:%M")
    # EDT = UTC-4 (works for May 2026)
    return naive.replace(tzinfo=timezone.utc) + timedelta(hours=4)


def find_next_cd_races(now_utc: datetime | None = None, count: int = 2,
                       post_grace_sec: int = 120) -> list[tuple[str, int, datetime]]:
    """Return up to `count` upcoming CD races (sorted by post). Includes
    races up to post_grace_sec past their post time so we keep scraping
    briefly after the bell to capture closing-line data.

    Used by the daemon to warm up future races before theyre the activen one — when R1 is the focus we want R2 already cooking commentary son users hitting R2 right after R1 dont see stale text."""
    if now_utc is None:
        now_utc = datetime.now(timezone.utc)
    candidates = []
    for date, races in SCHEDULE.items():
        for r, t in races.items():
            pdt = post_dt_for_race(date, r)
            if pdt and (pdt - now_utc).total_seconds() > -post_grace_sec:
                candidates.append((date, r, pdt))
    candidates.sort(key=lambda x: x[2])
    return candidates[:count]


def find_next_cd_race(now_utc: datetime | None = None, post_grace_sec: int = 120) -> tuple[str, int, datetime] | None:
    """Backward-compat: just the first upcoming race."""
    nxt = find_next_cd_races(now_utc, count=1, post_grace_sec=post_grace_sec)
    return nxt[0] if nxt else None


def make_session(cookies_dict: dict[str, str], referer: str) -> CR.Session:
    s = CR.Session(impersonate="firefox135")
    for k, v in cookies_dict.items():
        s.cookies.set(k, v, domain=".twinspires.com")
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:149.0) Gecko/20100101 Firefox/149.0",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Referer": referer,
        "SessionID": cookies_dict.get("SessionID", ""),
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
        "Connection": "keep-alive",
    })
    return s


def pull_race(session: CR.Session, track: str, race: int, breed: str = "Thoroughbred") -> dict:
    out = {"endpoints": {}}
    for ep in ENDPOINTS:
        url = f"{TS_BASE}/adw/legacy/tote/{ep}"
        params = {"username": "my_tux", "track": track, "type": breed, "race": race}
        try:
            r = session.get(url, params=params, timeout=15)
            ct = r.headers.get("content-type", "")
            if r.status_code == 200 and "json" in ct:
                d = r.json()
                if "Error" in d:
                    out["endpoints"][ep] = {"error": d["Error"]}
                else:
                    out["endpoints"][ep] = d
            else:
                out["endpoints"][ep] = {"status": r.status_code, "body": r.text[:200]}
        except Exception as e:
            out["endpoints"][ep] = {"exception": repr(e)}
    return out


def _find_prev_snapshot(track, race, current_ts_str):
    """Find the previous timestamped local snapshot for (track, race), excluding the one just saved."""
    snap_dir = HERE / "snapshots"
    pat = f"{track}_{race:02d}_*.json"
    files = sorted(p for p in snap_dir.glob(pat) if not p.name.endswith("_latest.json") and current_ts_str not in p.name)
    if not files:
        return None
    try:
        return json.loads(files[-1].read_text())
    except Exception:
        return None


def post_snapshot(payload: dict, ingest_url: str, user: str, password: str) -> tuple[int, str]:
    auth_b64 = base64.b64encode(f"{user}:{password}".encode()).decode()
    headers = {"Authorization": f"Basic {auth_b64}", "Content-Type": "application/json"}
    r = REQ.post(ingest_url, headers=headers, data=json.dumps(payload), timeout=15)
    return r.status_code, r.text[:200]


def pick_cadence(mtp: float) -> int:
    # Adaptive scrape cadence in seconds, based on minutes-to-post.
    # Tightens as we approach post to capture late/sharp money.
    if mtp > 30:    return 300   # >30 min: every 5 min
    if mtp > 10:    return 120   # 10-30: every 2 min
    if mtp > 3:     return 60    # 3-10: every 1 min
    return 20                    # ≤3 min through +2 min post: every 20s


def run_once(track: str = "CD", race: int | None = None, date: str | None = None,
             no_post: bool = False, dry_run: bool = False) -> dict:
    env = load_env()
    if not COOKIE_FILE.exists():
        log(f"FATAL: cookie file not found at {COOKIE_FILE}")
        return {"error": "no_cookie_file"}

    cookie_text = COOKIE_FILE.read_text().strip()
    if not cookie_text:
        log(f"FATAL: cookie file is empty")
        return {"error": "empty_cookie_file"}
    cookies = parse_cookie_string(cookie_text)

    if race:
        target_date = date or datetime.now().strftime("%Y%m%d")
        target_race = race
        target_pdt = post_dt_for_race(target_date, target_race)
    else:
        nxt = find_next_cd_race()
        if not nxt:
            log("no upcoming CD races scheduled")
            return {"error": "no_upcoming"}
        target_date, target_race, target_pdt = nxt

    now = datetime.now(timezone.utc)
    mtp = (target_pdt - now).total_seconds() / 60.0 if target_pdt else 9999.0
    target_pdt_str = target_pdt.isoformat() if target_pdt else "unknown"
    log(f"target: {track} {target_date} R{target_race} at {target_pdt_str} (MTP={mtp:.0f})")

    if dry_run:
        log("dry-run: would scrape")
        return {"dry_run": True, "mtp": mtp}

    referer = f"{TS_BASE}/bet/program/classic/churchill-downs/{track}/Thoroughbred/{target_race}/advanced"
    session = make_session(cookies, referer)
    snapshot = pull_race(session, track, target_race)

    snapshot.update({
        "track": track,
        "race": target_race,
        "date": target_date,
        "day": "friday" if target_date == "20260501" else "saturday" if target_date == "20260502" else "?",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "scheduled_post": target_pdt.isoformat() if target_pdt else None,
        "computed_mtp": int(mtp),
    })

    eps = snapshot["endpoints"]
    wps_ok = "WPSPools" in eps.get("wpsfullpools", {}) and bool(eps["wpsfullpools"].get("WPSPools", {}).get("Entries"))
    omp_entries = eps.get("oddsmtppost", {}).get("WinOdds", {}).get("Entries", []) or []
    real_odds_count = sum(1 for e in omp_entries if e.get("NumOdds") not in ("99.0", "-1.0"))
    omp_ok = bool(omp_entries) and real_odds_count > 0
    is_live = wps_ok or omp_ok
    snapshot["is_live"] = is_live
    snapshot["real_odds_count"] = real_odds_count
    log(f"WPS={wps_ok} OddsMTP={omp_ok} real_odds={real_odds_count}/{len(omp_entries)} (R{target_race})")

    local_dir = HERE / "snapshots"
    local_dir.mkdir(exist_ok=True)
    ts_str = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (local_dir / f"{track}_{target_race:02d}_{ts_str}.json").write_text(json.dumps(snapshot, indent=2))

    if no_post:
        log("--no-post set; not posting to ingest")
        return {"mtp": mtp, "is_live": is_live, "posted": False}

    if not is_live:
        log(f"stub data only (no live odds, no WPS pool) — skipping POST for R{target_race}")
        return {"mtp": mtp, "is_live": False, "posted": False}

    ingest_url = env.get("INGEST_URL")
    user = env.get("DERBY_INGEST_USER")
    password = env.get("DERBY_INGEST_PASS")
    if not all([ingest_url, user, password]):
        log("FATAL: ingest credentials missing in env")
        return {"error": "missing_ingest_creds"}
    code, body = post_snapshot(snapshot, ingest_url, user, password)
    log(f"POST → {code}: {body[:120]}")
    if code == 200:
        try:
            import commentary as _cmt
            prev = _find_prev_snapshot(track, target_race, ts_str)
            _cmt.generate_and_post(snapshot, {"track": track, "race": target_race, "date": target_date}, int(mtp), prev, env, log)
        except Exception as _e:
            log(f"commentary: top-level exception {_e!r}")
    return {"mtp": mtp, "is_live": True, "posted": True, "code": code}


def scan_known_live() -> set[tuple[str, int]]:
    # Scan local snapshots for races that have ever returned real odds.
    # Used to bootstrap the daemon's monitor set on startup so we don't
    # forget races (like the Oaks future pool) across daemon restarts.
    live: set[tuple[str, int]] = set()
    snap_dir = HERE / "snapshots"
    if not snap_dir.exists():
        return live
    for f in snap_dir.glob("CD_*.json"):
        try:
            d = json.loads(f.read_text())
            roc = d.get("real_odds_count")
            if roc is None:
                # Older snapshot pre-dating the field — derive from raw entries
                ents = d.get("endpoints", {}).get("oddsmtppost", {}).get("WinOdds", {}).get("Entries", []) or []
                roc = sum(1 for e in ents if e.get("NumOdds") not in ("99.0", "-1.0"))
            if roc > 0:
                key = (d.get("date"), d.get("race"))
                if all(key):
                    live.add(key)
        except Exception:
            pass
    return live


def daemon():
    log("daemon: starting (multi-race adaptive monitor)")
    known_live = scan_known_live()
    if known_live:
        log(f"daemon: bootstrap known_live = {sorted(known_live)}")
    last_scraped: dict[tuple[str, int], datetime] = {}

    while True:
        try:
            now = datetime.now(timezone.utc)

            # Candidate set: every race ever seen live + the next 2 upcoming
            # + marquee races (always-poll). Look-ahead by 1 race so when current
            # goes off, the next is already warm. Marquee races (e.g. the Derby)
            # poll all day so users keep seeing live commentary even hours out.
            candidates: set[tuple[str, int]] = set(known_live) | MARQUEE_RACES
            for nxt in find_next_cd_races(now, count=2):
                candidates.add((nxt[0], nxt[1]))

            # Filter to currently-active (not more than 2 min past post)
            active: list[tuple[str, int, float]] = []
            for date, race in candidates:
                pdt = post_dt_for_race(date, race)
                if not pdt:
                    continue
                secs = (pdt - now).total_seconds()
                if secs < -120:
                    continue
                active.append((date, race, secs / 60.0))

            if not active:
                log("daemon: no active races — sleeping 60s")
                time.sleep(60)
                continue

            # Pick races whose own cadence has elapsed since last scrape
            due = []
            for date, race, mtp in active:
                cadence = pick_cadence(mtp)
                last = last_scraped.get((date, race))
                if last is None or (now - last).total_seconds() >= cadence:
                    due.append((date, race, mtp, cadence))

            for date, race, mtp, cadence in due:
                try:
                    result = run_once(track="CD", race=race, date=date)
                    if result.get("is_live"):
                        known_live.add((date, race))
                except Exception as e:
                    log(f"daemon: scrape exception R{race}: {e!r}")
                last_scraped[(date, race)] = datetime.now(timezone.utc)

            time.sleep(15)
        except KeyboardInterrupt:
            log("daemon: interrupted, exiting")
            return


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--daemon", action="store_true", help="Long-running adaptive scrape loop")
    ap.add_argument("--force", action="store_true", help="(deprecated; gate removed) always scrapes")
    ap.add_argument("--track", default="CD")
    ap.add_argument("--race", type=int, default=None, help="Specific race override")
    ap.add_argument("--date", default=None, help="YYYYMMDD override (default: today)")
    ap.add_argument("--no-post", action="store_true", help="Skip POST to ingest")
    ap.add_argument("--dry-run", action="store_true", help="Don't actually fetch or post")
    args = ap.parse_args()

    if args.daemon:
        daemon()
        return

    result = run_once(track=args.track, race=args.race, date=args.date,
                      no_post=args.no_post, dry_run=args.dry_run)
    if "error" in result:
        sys.exit(2)
    if result.get("code", 0) >= 400:
        sys.exit(1)


if __name__ == "__main__":
    main()
