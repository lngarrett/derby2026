"""Derby 2026 sharp picks site.

Routes:
  GET  /                         → next race auto-redirect
  GET  /race/<track>/<day>/<n>   → race detail with picks
  POST /api/odds                 → basic-auth ingest from scraper
  GET  /api/health               → health probe
  GET  /api/snapshot/<track>/<day>/<n>  → raw last snapshot (json)
"""
from __future__ import annotations
import base64
import json
import os
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

from flask import Flask, abort, jsonify, make_response, redirect, render_template, request, url_for
from markupsafe import Markup

import model as M
from strategies import StrategyContext, evaluate_all as evaluate_strategies
from strategies.commentary import apply_commentary

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
PARSED_DIR = DATA_DIR / "parsed"
SNAP_DIR = DATA_DIR / "snapshots"
SNAP_DIR.mkdir(parents=True, exist_ok=True)

# Basic auth for the scraper -> server ingest
BASIC_AUTH_USER = os.environ.get("DERBY_INGEST_USER", "scraper")
BASIC_AUTH_PASS = os.environ.get("DERBY_INGEST_PASS", "change-me-please")

app = Flask(__name__)


@app.context_processor
def inject_css_version():
    """Cache-busting query param for style.css; updates whenever the file
    changes so browsers re-fetch instead of serving stale CSS."""
    css = APP_DIR / "static" / "style.css"
    try:
        return {"css_version": int(css.stat().st_mtime)}
    except FileNotFoundError:
        return {"css_version": 0}


# ----------------------------------------------------------------------------
# Data loading
# ----------------------------------------------------------------------------

_PARSED_CACHE: dict[str, list[dict]] = {}


def load_parsed(day: str) -> list[dict]:
    """Load BRIS parsed JSON for a card. day = 'friday' | 'saturday'."""
    if day not in _PARSED_CACHE:
        path = PARSED_DIR / f"{day}.json"
        if not path.exists():
            return []
        _PARSED_CACHE[day] = json.loads(path.read_text())
    return _PARSED_CACHE[day]


def horses_for_race(day: str, race_num: int) -> list[dict]:
    return [h for h in load_parsed(day) if h.get("race_num") == race_num]


def race_meta(day: str, race_num: int) -> dict | None:
    horses = horses_for_race(day, race_num)
    if not horses:
        return None
    h0 = horses[0]
    return {
        "track": h0.get("track", "CD"),
        "date": h0.get("date"),
        "day": day,
        "race_num": race_num,
        "race_class": h0.get("race_class"),
        "distance_yards": h0.get("distance_yards"),
        "surface": h0.get("surface"),
        "purse": h0.get("purse"),
        "race_type": h0.get("race_type"),
        "age_sex_rest": h0.get("age_sex_rest"),
        "field_size": len(horses),
    }


# Card schedule (BRIS dates → user-friendly labels and post times)
# Post times sourced from CD official 2026 Oaks/Derby card.
CARDS = {
    "20260501": {"day": "friday", "label": "Oaks Day, Friday May 1"},
    "20260502": {"day": "saturday", "label": "Derby Day, Saturday May 2"},
}

# Real post times parsed from BRIS race_conditions field (NOT hardcoded).
# BRIS embeds "(HH:MM)" in 12-hour format at the end of each condition string;
# we walk the card chronologically (AM until we hit 12, then PM) to get 24h ET.
_POST_TIMES_ET_CACHE: dict[str, dict[int, str]] | None = None


def _parse_card_times(day: str) -> dict[int, str]:
    """Extract post times in HH:MM (24h ET) for each race on a day."""
    import re
    horses = load_parsed(day)
    seen: dict[int, str] = {}
    for h in horses:
        r = h.get("race_num")
        if r is None or r in seen:
            continue
        cond = h.get("race_conditions") or ""
        m = re.search(r"\((\d{1,2}:\d{2})\)\s*\(\s*\d", cond)
        if m:
            seen[r] = m.group(1)
    out: dict[int, str] = {}
    is_pm = False
    for r in sorted(seen):
        hh, mm = seen[r].split(":")
        h_int, m_int = int(hh), int(mm)
        if h_int == 12:
            is_pm = True
            out[r] = f"12:{m_int:02d}"
        else:
            out[r] = f"{(h_int + 12) if is_pm else h_int:02d}:{m_int:02d}"
    return out


def _post_times_et() -> dict[str, dict[int, str]]:
    global _POST_TIMES_ET_CACHE
    if _POST_TIMES_ET_CACHE is None:
        _POST_TIMES_ET_CACHE = {
            "20260501": _parse_card_times("friday"),
            "20260502": _parse_card_times("saturday"),
        }
    return _POST_TIMES_ET_CACHE


# Backward-compat alias used elsewhere in the file.
POST_TIMES_ET = _post_times_et()


def post_dt(date_yyyymmdd: str, race_num: int) -> datetime | None:
    """Return UTC datetime for a race's scheduled post time, or None if unknown."""
    times = POST_TIMES_ET.get(date_yyyymmdd, {}).get(race_num)
    if not times:
        return None
    hh, mm = times.split(":")
    # America/Louisville = ET (EDT in May = UTC-4)
    naive = datetime.strptime(f"{date_yyyymmdd} {hh}:{mm}", "%Y%m%d %H:%M")
    # EDT = UTC-4
    from datetime import timedelta
    return naive.replace(tzinfo=timezone.utc) + timedelta(hours=4)


def all_races() -> list[dict]:
    """Return ordered list of all races across both days, with scheduled post."""
    out = []
    for date, info in sorted(CARDS.items()):
        races = sorted(set(h["race_num"] for h in load_parsed(info["day"])))
        for r in races:
            meta = race_meta(info["day"], r)
            if not meta:
                continue
            meta["post_dt"] = post_dt(date, r)
            meta["card_label"] = info["label"]
            out.append(meta)
    return out


def find_next_race() -> dict | None:
    """Return the *current* race — i.e. the earliest race that hasn't yet
    finished running. We treat a race as still "current" until ~3 min after
    post, so the index stays on a race during the actual running of that
    race instead of jumping forward the moment the gates open. After the
    race is over, move on to the next upcoming. If everything is past,
    fall back to the most recent."""
    now = datetime.now(timezone.utc)
    grace = timedelta(minutes=3)
    races = all_races()
    current_or_upcoming = [
        r for r in races if r.get("post_dt") and r["post_dt"] > (now - grace)
    ]
    if current_or_upcoming:
        current_or_upcoming.sort(key=lambda r: r["post_dt"])
        return current_or_upcoming[0]
    if races:
        races.sort(key=lambda r: r.get("post_dt") or datetime.min.replace(tzinfo=timezone.utc),
                   reverse=True)
        return races[0]
    return None


def find_adjacent_race(track: str, day: str, race_num: int, direction: int) -> dict | None:
    races = all_races()
    races.sort(key=lambda r: (r["date"], r["race_num"]))
    for i, r in enumerate(races):
        if r["day"] == day and r["race_num"] == race_num and r["track"] == track:
            ni = i + direction
            if 0 <= ni < len(races):
                return races[ni]
            return None
    return None


# ----------------------------------------------------------------------------
# Snapshot storage
# ----------------------------------------------------------------------------

def latest_snapshot(track: str, race_num: int, date: str | None = None) -> dict | None:
    """Find the most recent snapshot file for this race.

    When `date` (YYYYMMDD) is supplied, only matches snapshots whose timestamp
    portion is on that date — prevents Friday's R2 from being served to a
    Saturday R2 lookup just because the filenames share a race number.
    """
    pat = f"{track}_{race_num:02d}_*.json"
    files = list(SNAP_DIR.glob(pat))
    files = [f for f in files if not f.name.endswith("_latest.json")]
    if date:
        marker = f"_{date}T"
        files = [f for f in files if marker in f.name]
    files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
    if not files:
        return None
    try:
        return json.loads(files[0].read_text())
    except Exception:
        return None


def odds_history(track: str, race_num: int, date: str | None = None) -> dict[str, list[float]]:
    """Return {program_num: [decimal_odds, ...]} ordered oldest→newest.

    When `date` (YYYYMMDD) is supplied, only includes snapshots from that
    date — same anti-cross-day-leak guard as latest_snapshot.
    """
    pat = f"{track}_{race_num:02d}_*.json"
    files = sorted(SNAP_DIR.glob(pat))  # filename embeds timestamp; lexical = chronological
    files = [f for f in files if not f.name.endswith("_latest.json")]
    if date:
        marker = f"_{date}T"
        files = [f for f in files if marker in f.name]
    out: dict[str, list[float]] = {}
    for f in files:
        try:
            d = json.loads(f.read_text())
        except Exception:
            continue
        omp = (d.get("endpoints") or {}).get("oddsmtppost") or {}
        entries = ((omp.get("WinOdds") or {}).get("Entries")) or []
        for e in entries:
            no = str(e.get("NumOdds"))
            if no in ("99.0", "-1.0"):
                continue
            try:
                no_f = float(no)
            except (TypeError, ValueError):
                continue
            if no_f <= 0:
                continue
            pn = str(e.get("ProgramNumber"))
            out.setdefault(pn, []).append(no_f + 1.0)
    return out


def odds_from_snapshot(snap: dict | None) -> tuple[dict[str, float] | None, dict, str | None, int | None, set[str]]:
    """Extract { program_num: decimal_odds } and metadata from a snapshot.

    Returns (live_odds_dict_or_None, win_pool_pcts_dict, fetched_at,
             mtp_minutes, scratched_program_nums)

    The TwinSpires tote uses NumOdds=-1.0 to signal a scratch — those are the
    truth-of-the-day for late scratches, since BRIS PP files were generated
    days before and don't reflect morning-of scratches.
    """
    if not snap:
        return None, {}, None, None, set()
    eps = snap.get("endpoints", {})

    # OddsMtpPost gives live win odds + MTP
    live_odds = None
    mtp = None
    win_pcts = {}
    scratched: set[str] = set()
    omp = eps.get("oddsmtppost") or {}
    if isinstance(omp, dict) and "WinOdds" in omp:
        entries = omp.get("WinOdds", {}).get("Entries") or []
        if entries:
            live_odds = {}
            for e in entries:
                pn = str(e.get("ProgramNumber"))
                no = e.get("NumOdds")
                try:
                    no_f = float(no)
                except (TypeError, ValueError):
                    continue
                if no_f == -1.0:
                    scratched.add(pn)
                    continue
                if no_f > 0:
                    live_odds[pn] = no_f + 1.0  # decimal payout incl stake
        mi = omp.get("MtpInfo") or {}
        try:
            mtp = int(mi.get("Mtp")) if mi.get("Mtp") not in (None, "") else None
        except (TypeError, ValueError):
            mtp = None

    # WPS pool win percentages (proxy for live odds when raw odds aren't quoted)
    wps = eps.get("wpsfullpools") or {}
    if isinstance(wps, dict):
        ents = (wps.get("WPSPools") or {}).get("Entries") or []
        for e in ents:
            try:
                pct = float(e.get("WinPct", 0))
                if pct > 0:
                    win_pcts[str(e.get("ProgramNumber"))] = pct
            except (TypeError, ValueError):
                continue
        # If we have win pcts but no live odds, derive odds from pcts
        if live_odds is None and win_pcts:
            takeout = 0.16
            live_odds = {}
            for pn, pct in win_pcts.items():
                if pct > 0:
                    p = pct / 100.0
                    # implied odds with takeout adjustment
                    fair_decimal = (1 - takeout) / p if p > 0 else 99.0
                    live_odds[pn] = max(1.10, fair_decimal)

    return live_odds, win_pcts, snap.get("fetched_at"), mtp, scratched


# ----------------------------------------------------------------------------
# Routes
# ----------------------------------------------------------------------------

@app.route("/")
def index():
    nx = find_next_race()
    if not nx:
        return "No races available.", 404
    return redirect(url_for("race_view", track=nx["track"], day=nx["day"], race=nx["race_num"]))


@app.route("/race/<track>/<day>/<int:race>")
def race_view(track: str, day: str, race: int):
    horses = horses_for_race(day, race)
    if not horses:
        abort(404)
    meta = race_meta(day, race)
    meta["post_dt"] = post_dt(meta["date"], race)

    # Compute pace projection + scores
    pace = M.project_pace_pressure(horses)
    scores = M.score_field(horses, pace)

    # Live odds from snapshot (if available). Date-filtered so Friday R2's
    # snapshot doesn't get served when looking up Saturday R2.
    snap = latest_snapshot(track, race, date=meta["date"])
    live_odds, win_pcts, fetched_at, mtp_from_snap, late_scratches = odds_from_snapshot(snap)

    # Apply late scratches reported by the live tote (NumOdds=-1.0). BRIS PP
    # files don't reflect morning-of scratches; this is the truth-of-the-day.
    if late_scratches:
        marked = False
        for s in scores:
            if str(s.program_num) in late_scratches and s.composite > -90:
                s.composite = -99.0
                if "SCRATCHED" not in s.notes:
                    s.notes.append("SCRATCHED")
                marked = True
        if marked:
            # Redistribute win probability across the now-smaller active field
            M.apply_probabilities(scores)

    # ML odds from BRIS
    ml_odds = {}
    for h in horses:
        if h.get("ml_odds"):
            ml_odds[str(h.get("program_num") or h.get("post"))] = float(h["ml_odds"]) + 1.0

    M.attach_odds(scores, live_odds, ml_odds)
    # Structural probabilities are locked once (field-size default entropy).
    # The geometric blend in strategies/base.py is what responds to live odds —
    # we don't re-shape the structural distribution as the market moves.

    # Sparkline series: ML as the "open" point, then every live-tote poll.
    # Bettors think of movement as "where did the public move this horse from
    # the morning line"; live-to-live drift alone misses the biggest signal.
    history = odds_history(track, race, date=meta["date"])
    for pn, ml_dec in ml_odds.items():
        if ml_dec and ml_dec > 1.0:
            history[pn] = [ml_dec] + history.get(pn, [])

    # Budget: URL param wins; otherwise fall back to cookie; otherwise default.
    # The cookie is rewritten on every render so the user keeps their last
    # value across races and reloads without any client JS.
    budget_raw = request.args.get("budget") or request.cookies.get("derby_budget") or "50"
    try:
        budget = float(budget_raw)
    except ValueError:
        budget = 50.0
    if budget < 2:
        budget = 2.0

    # Pull race-level live commentary (separate slot from per-card notes).
    race_commentary = None
    try:
        from strategies.live_commentary import get as _lc_get
        _live = _lc_get(meta.get("date"), race)
        if _live:
            race_commentary = _live.get("race")
    except Exception:
        pass

    ctx = StrategyContext(
        scores=scores,
        pace=pace,
        race_meta=meta,
        history=history,
        budget=budget,
    )
    tickets = evaluate_strategies(ctx)
    tickets = apply_commentary(tickets, day, race, race_date=meta.get("date"))

    # Align the contender table with what the bet cards actually use: replace
    # raw model probability with the geometric blend (model x devigged market)
    # so "Model Win %", "Fair Pay", and "Verdict" reconcile with the strategy
    # picks. Strategies have already run with raw win_prob; only the display
    # layer sees the blended values.
    from strategies.base import devig_market_probs, blended_probs_normalized
    _market_for_display = devig_market_probs(scores, use="live")
    if _market_for_display:
        _blended_for_display = blended_probs_normalized(scores, _market_for_display)
        for s in scores:
            if s.composite > -90 and s.program_num in _blended_for_display:
                s.win_prob = _blended_for_display[s.program_num]
                s.fair_decimal = 1.0 / s.win_prob if s.win_prob > 0 else 99.0
                s.fair_fractional = M.decimal_to_fractional(s.fair_decimal)
                d = s.live_decimal or s.ml_decimal
                if d and d > 1:
                    s.edge = s.win_prob * d - 1.0

    # Sort scores by blended prob for the "contender" view
    scores_for_display = sorted(scores, key=lambda s: -s.win_prob)

    # Snapshot freshness
    snapshot_age_min = None
    if fetched_at:
        try:
            ts = datetime.fromisoformat(fetched_at.replace("Z", "+00:00"))
            snapshot_age_min = (datetime.now(timezone.utc) - ts).total_seconds() / 60.0
        except Exception:
            pass

    # MTP — TwinSpires returns the *next race's* MTP regardless of which race
    # we queried, so its value is only trustworthy when our race actually is
    # the next-up. Compute MTP from the scheduled post and only use the snapshot
    # value if it agrees with the schedule (within 10 min) and is fresh.
    mtp_minutes = None
    computed_mtp = None
    if meta["post_dt"]:
        computed_mtp = int((meta["post_dt"] - datetime.now(timezone.utc)).total_seconds() / 60.0)
    if (
        mtp_from_snap is not None
        and computed_mtp is not None
        and snapshot_age_min is not None
        and snapshot_age_min < 6
        and abs(mtp_from_snap - computed_mtp) <= 10
    ):
        mtp_minutes = mtp_from_snap
    else:
        mtp_minutes = computed_mtp

    prev_race = find_adjacent_race(track, day, race, -1)
    next_race = find_adjacent_race(track, day, race, +1)

    resp = make_response(render_template(
        "race.html",
        meta=meta,
        scores=scores_for_display,
        pace=pace,
        tickets=tickets,
        live_odds=live_odds,
        ml_odds=ml_odds,
        budget=budget,
        race_commentary=race_commentary,
        snapshot_age_min=snapshot_age_min,
        snapshot_source="LIVE TOTE" if (snap and live_odds and mtp_from_snap is not None) else
                         ("WIN POOL %" if (snap and win_pcts) else "BRIS MORNING LINE"),
        mtp_minutes=mtp_minutes,
        post_time_et=POST_TIMES_ET.get(meta["date"], {}).get(race),
        prev_race=prev_race,
        next_race=next_race,
        card_label=CARDS.get(meta["date"], {}).get("label", ""),
        history=history,
        live_users=live_user_count(),
    ))
    # Persist the user's budget across races + reloads.
    resp.set_cookie("derby_budget", str(int(budget)),
                    max_age=30 * 24 * 3600, samesite="Lax")
    return resp


# ----- Ingest API for scraper -----

def _check_basic_auth() -> bool:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Basic "):
        return False
    try:
        decoded = base64.b64decode(auth[6:]).decode("utf-8")
        u, _, p = decoded.partition(":")
        return u == BASIC_AUTH_USER and p == BASIC_AUTH_PASS
    except Exception:
        return False


@app.route("/api/odds", methods=["POST"])
def ingest_odds():
    if not _check_basic_auth():
        return jsonify(error="auth required"), 401
    try:
        payload = request.get_json(force=True, silent=False)
    except Exception:
        return jsonify(error="invalid json"), 400
    if not isinstance(payload, dict):
        return jsonify(error="payload must be object"), 400
    track = str(payload.get("track", "")).upper()
    race = payload.get("race")
    if not track or not isinstance(race, int):
        return jsonify(error="track and race (int) required"), 400

    # Add server-side fetched_at if missing
    payload.setdefault("fetched_at", datetime.now(timezone.utc).isoformat())

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    fname = SNAP_DIR / f"{track}_{race:02d}_{ts}.json"
    fname.write_text(json.dumps(payload, indent=2))
    # Also write/overwrite a "latest" pointer
    latest = SNAP_DIR / f"{track}_{race:02d}_latest.json"
    latest.write_text(fname.read_text())

    return jsonify(ok=True, file=fname.name, race=race)


@app.route("/api/picks/<track>/<day>/<int:race>")
def picks_json(track: str, day: str, race: int):
    """Compact JSON of the four bet cards for a race. Used by the Legionary
    commentary worker so Haiku sees the actual horses we picked, not its
    own inference from raw odds."""
    track = track.upper()
    day = day.lower()
    horses = horses_for_race(day, race)
    meta = race_meta(day, race)
    if not horses or not meta:
        return jsonify(error="race not found"), 404
    meta["post_dt"] = post_dt(meta["date"], race)

    pace = M.project_pace_pressure(horses)
    scores = M.score_field(horses, pace)

    snap = latest_snapshot(track, race, date=meta["date"])
    live_odds, _wp, fetched_at, mtp_from_snap, late_scratches = odds_from_snapshot(snap)
    if late_scratches:
        for s in scores:
            if str(s.program_num) in late_scratches and s.composite > -90:
                s.composite = -99.0
        M.apply_probabilities(scores)

    ml_odds = {}
    for h in horses:
        if h.get("ml_odds"):
            ml_odds[str(h.get("program_num") or h.get("post"))] = float(h["ml_odds"]) + 1.0
    M.attach_odds(scores, live_odds, ml_odds)

    history = odds_history(track, race, date=meta["date"])
    for pn, ml_dec in ml_odds.items():
        if ml_dec and ml_dec > 1.0:
            history[pn] = [ml_dec] + history.get(pn, [])

    budget = float(request.args.get("budget", 50))
    ctx = StrategyContext(scores=scores, pace=pace, race_meta=meta,
                          history=history, budget=budget)
    tickets = evaluate_strategies(ctx)

    # Compact card summaries
    def summarize(t: dict) -> dict:
        if not t or t.get("skip"):
            return {"skip": True, "reason": (t or {}).get("reasoning", "")}
        out = {"label": t.get("label"), "bets": []}
        for b in t.get("bets", []):
            if b.get("type") == "WIN":
                horse = b.get("horse")
                out["bets"].append({
                    "type": "WIN",
                    "amount": b.get("amount"),
                    "pp": getattr(horse, "program_num", ""),
                    "name": getattr(horse, "name", ""),
                    "odds": b.get("bet_odds_label"),
                    "model_pct": round(b.get("model_pct", 0), 1),
                    "market_pct": round(b.get("implied_pct", 0), 1),
                    "edge_pct": round(b.get("edge_pct") or 0, 1),
                })
            elif b.get("type", "").endswith("_BOX"):
                out["bets"].append({
                    "type": b.get("type"),
                    "amount": b.get("amount"),
                    "unit": b.get("unit"),
                    "pps": list(b.get("horses", [])),
                    "names": list(b.get("names", [])),
                })
        return out

    contenders = []
    from strategies.base import devig_market_probs, blended_probs_normalized
    market = devig_market_probs(scores, use="live")
    blended = blended_probs_normalized(scores, market if market else None)
    ranked = sorted([s for s in scores if s.composite > -90],
                    key=lambda s: -blended.get(s.program_num, 0.0))[:6]
    for s in ranked:
        contenders.append({
            "pp": s.program_num,
            "name": s.name,
            "blended_pct": round(blended.get(s.program_num, 0) * 100, 1),
            "market_pct": round((market.get(s.program_num, 0) * 100) if market else 0, 1),
            "live_decimal": s.live_decimal,
        })

    # MTP from scheduled post (more reliable than snapshot's MTP)
    mtp = None
    if meta.get("post_dt"):
        mtp = int((meta["post_dt"] - datetime.now(timezone.utc)).total_seconds() / 60)

    return jsonify({
        "date": meta["date"],
        "day": day,
        "track": track,
        "race": race,
        "mtp": mtp,
        "race_class": meta.get("race_class"),
        "distance_yards": meta.get("distance_yards"),
        "surface": meta.get("surface"),
        "field_size": meta.get("field_size"),
        "cards": {name: summarize(tickets.get(name)) for name in
                  ("likely", "lock", "value", "degen")},
        "contenders": contenders,
    })


@app.route("/api/commentary", methods=["POST"])
def ingest_commentary():
    """Live commentary from the scraper-side LLM worker. Stores in-memory,
    TTL'd. Display layer falls back to static commentary when no live entry."""
    if not _check_basic_auth():
        return jsonify(error="auth required"), 401
    try:
        payload = request.get_json(force=True, silent=False)
    except Exception:
        return jsonify(error="invalid json"), 400
    if not isinstance(payload, dict):
        return jsonify(error="payload must be object"), 400
    date = str(payload.get("date", ""))
    race = payload.get("race")
    commentary = payload.get("commentary")
    mtp = payload.get("mtp")
    if not date or not isinstance(race, int) or not isinstance(commentary, dict):
        return jsonify(error="date, race (int), commentary (object) required"), 400
    from strategies.live_commentary import put as lc_put
    cleaned = {str(k): str(v) for k, v in commentary.items() if v}
    lc_put(date, race, cleaned, int(mtp) if isinstance(mtp, (int, float)) else None)
    return jsonify(ok=True, race=race, date=date, tiers=list(cleaned))


@app.route("/api/snapshot/<track>/<day>/<int:race>")
def get_snapshot(track: str, day: str, race: int):
    meta = race_meta(day.lower(), race)
    date = meta["date"] if meta else None
    snap = latest_snapshot(track.upper(), race, date=date)
    if not snap:
        return jsonify(error="no snapshot"), 404
    return jsonify(snap)


# ----------------------------------------------------------------------------
# Live user counter — scrapes nginx access log
# ----------------------------------------------------------------------------

import re

_LIVE_LOG_RE = re.compile(
    r'(?P<ip>\S+) \S+ \S+ \[(?P<ts>[^\]]+)\] "(?P<method>\S+) (?P<path>\S+) [^"]+" '
    r'(?P<status>\d+) \S+ "(?P<ref>[^"]*)" "(?P<ua>[^"]*)"'
)
_LIVE_BOT_RE = re.compile(
    r'(bot|crawler|spider|scan|palo alto|paloalto|curl/|wget|python-requests|httpx|go-http-client|libwww|monitoring|uptime|expanse)',
    re.I,
)
_LIVE_LOG_PATH = Path("/var/log/nginx/access.log")
_LIVE_CACHE = {"ts": 0.0, "count": 0}
_LIVE_TTL = 20          # cache result for 20s
_LIVE_WINDOW_MIN = 5    # treat each unique client as "active" for 5 min after last hit


def live_user_count() -> int:
    """Estimate live users from nginx access log.

    Counts unique (IP, User-Agent) pairs that hit /race/* in the last 5 min,
    excluding obvious bots. Each user reloads every 30s via meta-refresh, so
    a real visitor will appear ~10x in the window — we dedupe by IP+UA.
    Cached for 20s to avoid re-reading the log on every page hit.
    """
    now = time.time()
    if now - _LIVE_CACHE["ts"] < _LIVE_TTL:
        return _LIVE_CACHE["count"]

    if not _LIVE_LOG_PATH.exists():
        return 0

    cutoff = datetime.now(timezone.utc) - timedelta(minutes=_LIVE_WINDOW_MIN)
    seen: set[tuple[str, str]] = set()
    try:
        size = _LIVE_LOG_PATH.stat().st_size
        with _LIVE_LOG_PATH.open("rb") as f:
            # Read tail of file — 1MB covers ~5 min of typical traffic comfortably
            if size > 1_000_000:
                f.seek(size - 1_000_000)
                f.readline()  # discard partial line
            for raw in f:
                line = raw.decode("utf-8", errors="replace")
                m = _LIVE_LOG_RE.search(line)
                if not m:
                    continue
                path = m.group("path")
                if not path.startswith("/race/"):
                    continue
                ua = m.group("ua")
                if _LIVE_BOT_RE.search(ua):
                    continue
                try:
                    ts = datetime.strptime(m.group("ts"), "%d/%b/%Y:%H:%M:%S %z")
                except (ValueError, TypeError):
                    continue
                if ts < cutoff:
                    continue
                seen.add((m.group("ip"), ua))
    except (OSError, PermissionError):
        return 0

    count = len(seen)
    _LIVE_CACHE.update({"ts": now, "count": count})
    return count


@app.route("/api/live")
def api_live():
    return jsonify(count=live_user_count(), window_min=_LIVE_WINDOW_MIN)


@app.route("/api/health")
def health():
    return jsonify(
        ok=True,
        time=datetime.now(timezone.utc).isoformat(),
        snapshots=len(list(SNAP_DIR.glob("*.json"))),
    )


# ----------------------------------------------------------------------------
# Template helpers
# ----------------------------------------------------------------------------

# BRIS abbreviates Churchill stakes; map them to their official names.
CD_STAKES_PRETTY = {
    # Oaks Day
    "UnbdlSdn": "Unbridled Sidney",
    "8Belles":  "Eight Belles",
    "Alysheba": "Alysheba",
    "Modesty":  "Modesty",
    "LaTroien": "La Troienne",
    "Edgewood": "Edgewood",
    "KyOaks":   "Kentucky Oaks",
    # Derby Day
    "DctyDst":  "Derby City Distaff",
    "TurfSprt": "Twin Spires Turf Sprint",
    "KnicksGo": "Knicks Go",
    "DstfTfMl": "Churchill Distaff Turf Mile",
    "PDayMile": "Pat Day Mile",
    "AmerTurf": "American Turf",
    "CD":       "Churchill Downs Stakes",
    "TurfClsc": "Old Forester Turf Classic",
    "KyDerby":  "Kentucky Derby",
}


def _pretty_race_class(rc: str | None) -> str:
    """Translate BRIS race_class shorthand → readable label.

    Examples:
      'Md Sp Wt'      → 'Maiden Special Weight'
      'OClm 80000n2x' → 'Optional Claiming $80K — n/w 2 other'
      'KyDerby-G1'    → 'Kentucky Derby (G1)'
      'KnicksGoL200k' → 'Knicks Go Stakes (Listed)'
    """
    import re
    if not rc:
        return ""
    rc = rc.strip()

    # Stakes pattern: <abbrev>-G<n>
    m = re.match(r"^([A-Za-z0-9]+)-G([1-3])$", rc)
    if m:
        ab, grade = m.group(1), m.group(2)
        name = CD_STAKES_PRETTY.get(ab, ab)
        return f"{name} (G{grade})"

    # Listed stakes pattern: <abbrev>L<purse>k
    m = re.match(r"^([A-Za-z0-9]+?)L(\d+)k$", rc)
    if m:
        ab = m.group(1)
        name = CD_STAKES_PRETTY.get(ab, ab)
        return f"{name} Stakes (Listed)"

    if rc.startswith("Md Sp Wt"):
        return "Maiden Special Weight"
    if rc.startswith("Md Cl"):
        return "Maiden Claiming"
    if rc.startswith("Md "):
        return "Maiden"

    # Optional Claiming with conditions, e.g. "OClm 80000n2x"
    m = re.match(r"^OClm\s+(\d+)([a-z0-9]*)$", rc)
    if m:
        amt = int(m.group(1))
        cond = m.group(2) or ""
        amt_str = f"${amt//1000}K" if amt >= 1000 else f"${amt:,}"
        cm = re.match(r"^n(\d+)([lx])$", cond)
        if cm:
            w, kind = cm.group(1), cm.group(2)
            tail = "lifetime" if kind == "l" else "other"
            return f"Optional Claiming {amt_str} — n/w {w} {tail}"
        return f"Optional Claiming {amt_str}"
    if rc.startswith("OClm"):
        return "Optional Claiming"

    if rc.startswith("Alw"):
        return "Allowance"

    m = re.match(r"^Clm\s*(\d+)", rc)
    if m:
        amt = int(m.group(1))
        return f"Claiming ${amt//1000}K" if amt >= 1000 else f"Claiming ${amt:,}"
    if rc.startswith("Clm"):
        return "Claiming"

    return rc  # passthrough for anything we haven't classified


@app.template_filter("pretty_class")
def fmt_pretty_class(rc):
    return _pretty_race_class(rc)


@app.template_filter("ftd")
def fmt_decimal_to_fractional(d):
    if d is None:
        return "—"
    return M.decimal_to_fractional(d)


@app.template_filter("pct")
def fmt_pct(p, places=1):
    if p is None:
        return "—"
    return f"{p*100:.{places}f}%"


@app.template_filter("money")
def fmt_money(v):
    if v is None:
        return "—"
    if isinstance(v, (int, float)):
        return f"${v:,.0f}"
    return str(v)


@app.template_filter("edgepct")
def fmt_edgepct(e):
    if e is None:
        return "—"
    sign = "+" if e >= 0 else ""
    return f"{sign}{e*100:.0f}%"


@app.template_filter("pp_class")
def fmt_pp_class(pp):
    """CSS class for saddle-cloth color, e.g. '1A' → 'pp-1', '13' → 'pp-13'.
    Coupled entries share the lowest number's cloth color."""
    if pp is None:
        return ""
    s = str(pp).strip()
    digits = ""
    for c in s:
        if c.isdigit():
            digits += c
        else:
            break
    return f"pp-{digits}" if digits else ""


@app.template_filter("sparkline")
def fmt_sparkline(values, width: int = 60, height: int = 18):
    """Tiny inline SVG trend line. Green if drifting shorter (steam),
    red if drifting longer, gray if flat. Returns '' when <2 points."""
    if not values or len(values) < 2:
        return ""
    vmin = min(values)
    vmax = max(values)
    n = len(values)
    if vmax == vmin:
        y_mid = height / 2.0
        path = f"M 1 {y_mid:.1f} L {width - 1} {y_mid:.1f}"
    else:
        # SVG y=0 is the top. Map higher odds (drift) → top, lower odds
        # (steam) → bottom, so a drifting horse trends visually upward
        # ("line up = number up"), matching stock-chart intuition.
        pts = []
        for i, v in enumerate(values):
            x = 1 + (i / (n - 1)) * (width - 2)
            t = (v - vmin) / (vmax - vmin)  # 0..1, higher odds → 1
            y = 1 + (1 - t) * (height - 2)
            pts.append(f"{x:.1f},{y:.1f}")
        path = "M " + " L ".join(pts)

    first, last = values[0], values[-1]
    pct = (last - first) / first
    if pct <= -0.05:
        color = "#3ec46d"   # steaming (odds dropped ≥5%)
    elif pct >= 0.05:
        color = "#ff5d5d"   # drifting (odds rose ≥5%)
    else:
        color = "#8a93a3"   # essentially flat

    title = f"{first:.2f} → {last:.2f} ({pct*100:+.0f}%)"
    return Markup(
        f'<svg class="spark" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg" '
        f'aria-label="{title}"><title>{title}</title>'
        f'<path d="{path}" stroke="{color}" stroke-width="1.5" fill="none" '
        f'stroke-linejoin="round" stroke-linecap="round"/></svg>'
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=False)
