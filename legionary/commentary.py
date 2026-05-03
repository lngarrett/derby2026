"""Live commentary worker — runs alongside the scraper on Legionary.

Called from scrape.py after a successful POST of live odds. Builds a compact
race-state summary, asks Anthropic Haiku for 4 punchy commentary lines (one
per card), POSTs the result to derby.node44.com/api/commentary.

Failures are non-fatal: if Haiku errors or the POST fails, the site falls
back to the static commentary baked into strategies/commentary.py.

Env (in ~/.config/derby-scraper/.env):
  ANTHROPIC_API_KEY    — required
  COMMENTARY_URL       — POST target (e.g. https://derby.node44.com/api/commentary)
  DERBY_INGEST_USER    — basic auth (same as /api/odds)
  DERBY_INGEST_PASS
"""
from __future__ import annotations
import base64
import json
import os
import time
from typing import Any

try:
    import anthropic
except Exception:
    anthropic = None
import requests

CLAUDE_MODEL = "claude-haiku-4-5-20251001"
CLAUDE_MAX_TOKENS = 500
CLAUDE_TIMEOUT_S = 15
POST_TIMEOUT_S = 8
PICKS_FETCH_TIMEOUT_S = 6

_PROMPT = """You're the family drunk uncle at the Derby. Been coming since '74,
won big in '89, never shut up about it. Sharp eye, sharper mouth, knows
horses cold. Family quit sitting next to you years ago because you smell
like bourbon and yell at the screen, but you're usually right.

Job: write 5 short commentary lines for the site. Each line MAX 90
characters. Reference actual horses we're betting and the live state (MTP,
price moves, steam/drift) so people know the line is fresh, not canned.

Tone:
- Rough around the edges. Crusty. A little salty.
- An F-bomb every now and then is fine. Don't force it; don't censor it
  when it fits. Other rough language welcome — "shit", "hell", "ass", etc.
- No emojis. Not a chatbot. Talk like the guy at the rail with a bourbon.
- Punchy. Frags allowed. One sentence per line is fine, two if it lands.
- It's Derby Day. Have fucking fun with it.

Energy calibration — this matters. You'll write hundreds of these today and
the schtick dies fast if every line is screaming. Vary the heat:

- When the DATA actually moves — hard steam (price collapsing), big drift,
  weird pace shape, chaos behind the chalk, tote anomaly — DIAL IT UP.
  Use a metaphor that sticks. Make one line POP.
  e.g. "23 to post and the 8 is a god damn freight train, 14% to 7%."

- When the race is just chalk-eating-chalk, stay FLAT. Dry observational.
  Don't manufacture excitement that isn't there.
  e.g. "Same horse, same price. No edge here. Take the win and go."

- Aim for one or two lines per cycle that POP. The other 3-4 stay
  observational. Across many cycles your voice should land like the uncle
  who's mostly chill but goes off when something genuinely interesting
  happens — that's why people lean in when he does.

Don'ts:
- Don't be mean about specific horses or jockeys. Punch up at the public,
  the chalk, the tote, "the suits", not at the horse.
- Don't use exclamation points. Stay flat-affect, sardonic.

HARD REQUIREMENT — at least one of the 5 lines MUST reference the current
MTP value (the actual number from the state). Phrasing options:
  "MTP 12", "12 to post", "twelve minutes from the bell", "with 8 to go"
This is what makes the line feel live instead of canned. Pick the line
where it lands most naturally — usually RACE, but use whichever fits.
Don't stick MTP into every line.

Tone anchors — match the voice AND the energy distribution. The first set
shows a CALM race (chalk-on-chalk, nothing moving — stay dry). The second
shows an ACTIVE race (real money moving — let one or two lines pop).

CALM race example (4-of-5 lines stay flat-observational):
  RACE   "Eleven minutes to post, 11 still pegged at even money. No steam, no drift. Public's got it figured."
  LIKELY "11 at 1/1. Model 47%, market 50%. Lay the juice and move on."
  STACK  "Three-horse box behind 11. Cromwell and Silent Way the only legs that ain't dogshit underneath."
  VALUE  "Same horse, save your dollar. Nothing to fade today."
  DEGEN  "Throw the supa — 24 combos for $24, cheaper than the beer."

ACTIVE race example (real movement — dial UP on the line where the data lands):
  RACE   "23 to post and the 8 is a god damn freight train. 14% to 7%, the public can't get on fast enough."
  LIKELY "Bourbon Dream's been steamed half off the morning line. Model loves it 22%, market still catching up at 14%."
  STACK  "Box around the steamer — 8 on top, 3 and 11 underneath at fair prices."
  VALUE  "Same horse as LIKELY — for once the model and the late money are reading the same card."
  DEGEN  "Four-deep box with the 8 leading. Throw the dart, the chaos is real today."

Read both carefully. The voice is the same; what changes is which lines
go off and which stay quiet. Match the data — don't fake heat.

The 5 lines:

  RACE    — overall read on the race itself. What's the public doing?
            What moved this tick vs morning line? Pace shape? Steam?
            Frame it however the data leans — that's why you're here.

  LIKELY  — line for the WIN-on-chalk card.
  STACK   — line for the WIN + 3-horse exacta box card.
  VALUE   — line for the WIN-on-best-price card.
  DEGEN   — line for the WIN + 4-horse superfecta lottery card.

If LIKELY pick == VALUE pick, say so on VALUE — don't fake a divergence.

Race state and live tote:
{state}

Our actual bet cards (these are what users see, build commentary around them):
{cards}

Top contenders by our blended model:
{contenders}

Output JSON only, exactly this shape:
{{"race": "...", "likely": "...", "lock": "...", "value": "...", "degen": "..."}}
"""


def _devig(odds: dict[str, float]) -> dict[str, float]:
    raws = {pn: 1.0 / d for pn, d in odds.items() if d and d > 1}
    total = sum(raws.values())
    if total <= 0:
        return {}
    return {pn: r / total for pn, r in raws.items()}


def _picks(scores_by_pn: dict, market: dict[str, float]) -> tuple[str, str]:
    """(likely_pn, value_pn). Mirrors strategies.picks logic but in dict form."""
    if not scores_by_pn:
        return "", ""
    blended: dict[str, float] = {}
    for pn, s in scores_by_pn.items():
        m_p = max(s["model_p"], 0.0)
        k_p = market.get(pn, 0.0)
        if k_p > 0 and m_p > 0:
            blended[pn] = (m_p * k_p) ** 0.5
        elif k_p > 0:
            blended[pn] = k_p
        else:
            blended[pn] = m_p
    total = sum(blended.values())
    if total > 0:
        blended = {k: v / total for k, v in blended.items()}

    likely_pn = max(blended, key=lambda k: blended[k])

    # value: highest edge among contenders with blended_p >= 5%
    contenders = {pn: p for pn, p in blended.items() if p >= 0.05}
    if not contenders:
        contenders = blended
    if market:
        def ev(pn: str) -> float:
            d = scores_by_pn[pn].get("decimal", 0)
            return blended[pn] * d if d > 1 else -1
        value_pn = max(contenders, key=ev)
    else:
        value_pn = likely_pn
    return likely_pn, value_pn


def build_state(snapshot: dict, race_meta: dict, mtp: int | None,
                last_snapshot: dict | None = None) -> dict:
    """Compact race state to pass into the prompt. Snapshot is the freshly
    posted JSON; race_meta is the user-friendly track/distance/etc summary;
    last_snapshot is the previous one (for steam/drift)."""
    eps = snapshot.get("endpoints", {}) or {}
    win_odds = ((eps.get("oddsmtppost") or {}).get("WinOdds") or {}).get("Entries") or []
    live: dict[str, float] = {}
    for e in win_odds:
        no = str(e.get("NumOdds"))
        if no in ("99.0", "-1.0"):
            continue
        try:
            v = float(no)
        except Exception:
            continue
        if v <= 0:
            continue
        live[str(e.get("ProgramNumber"))] = v + 1.0

    market = _devig(live)

    # Steam/drift signals from prior snapshot
    prev_live: dict[str, float] = {}
    if last_snapshot:
        prev_eps = last_snapshot.get("endpoints", {}) or {}
        prev_entries = ((prev_eps.get("oddsmtppost") or {}).get("WinOdds") or {}).get("Entries") or []
        for e in prev_entries:
            no = str(e.get("NumOdds"))
            if no in ("99.0", "-1.0"):
                continue
            try:
                v = float(no)
            except Exception:
                continue
            if v > 0:
                prev_live[str(e.get("ProgramNumber"))] = v + 1.0

    # We don't have BRIS PPs on Legionary — rely on what the snapshot carries.
    # The scraper already computes is_live + real_odds_count; the model lives
    # on EC2. For the LLM brief we send raw live odds and let Claude interpret
    # the price relationships (it's good at that with no model_p input).
    return {
        "track": race_meta.get("track", ""),
        "race": race_meta.get("race"),
        "date": race_meta.get("date"),
        "mtp": mtp,
        "live_odds": dict(sorted(live.items(), key=lambda x: 1.0 / x[1], reverse=True)),
        "market_pct": {pn: round(p * 100, 1) for pn, p in market.items()},
        "prev_odds": prev_live,
        "field_size": len(live),
    }


_DATE_TO_DAY = {"20260501": "friday", "20260502": "saturday"}


def _fetch_picks(track: str, race: int, date: str, env: dict) -> dict | None:
    """GET /api/picks/<track>/<day>/<race> from EC2 for our actual bet cards."""
    day = _DATE_TO_DAY.get(date)
    if not day:
        return None
    base = (env.get("INGEST_URL") or "").rsplit("/", 1)[0]
    if not base:
        return None
    url = f"{base}/picks/{track}/{day}/{race}"
    try:
        r = requests.get(url, timeout=PICKS_FETCH_TIMEOUT_S)
        if r.status_code != 200:
            return None
        return r.json()
    except Exception:
        return None


def _format_cards(picks: dict | None) -> str:
    """Render cards into a compact human-readable block for the prompt.
    Uses each card's `label` from the picks payload so Haiku sees the same
    user-facing names that show on the site (e.g. STACK, not LOCK)."""
    if not picks:
        return "(picks endpoint unavailable — work from raw odds)"
    lines = []
    cards = picks.get("cards") or {}
    for name in ("likely", "lock", "value", "degen"):
        c = cards.get(name) or {}
        label = c.get("label") or name.upper()
        if c.get("skip"):
            lines.append(f"  {label}: PASS — {c.get('reason', '')[:80]}")
            continue
        bet_strs = []
        for b in c.get("bets", []):
            if b.get("type") == "WIN":
                bet_strs.append(
                    f"WIN ${b['amount']} on #{b['pp']} {b['name']} @ {b['odds']} "
                    f"(model {b['model_pct']}% / market {b['market_pct']}% / edge {b['edge_pct']:+.0f}%)"
                )
            else:
                pps = ",".join(b.get("pps", []))
                lines_extra = ", ".join(b.get("names", []))
                bet_strs.append(
                    f"{b.get('type','').replace('_',' ')} ${b['amount']} "
                    f"[{pps}]  ({lines_extra})"
                )
        lines.append(f"  {label}: " + " + ".join(bet_strs))
    return "\n".join(lines)


def _format_contenders(picks: dict | None) -> str:
    if not picks:
        return ""
    rows = []
    for c in (picks.get("contenders") or [])[:6]:
        rows.append(
            f"  #{c['pp']:>3} {c['name'][:22]:<22}  "
            f"blended {c['blended_pct']}%  "
            f"market {c['market_pct']}%  "
            f"live {c['live_decimal']}"
        )
    return "\n".join(rows)


def _has_mtp_reference(out: dict[str, str], mtp: int | None) -> bool:
    """True if any line references the live MTP. Generous matcher — accepts
    the actual number, common phrasings ('to post', 'minutes from'), or the
    word 'MTP'."""
    if mtp is None:
        return True  # nothing to check against
    blob = " ".join(out.values()).lower()
    if "mtp" in blob or "to post" in blob or "minutes from" in blob:
        return True
    # Accept the number itself if it's plausibly the MTP (3+ digit timestamps
    # would false-match, but MTP is always small two-digit territory near post)
    if str(mtp) in blob and mtp < 100:
        return True
    # Word forms for small MTP values
    word_forms = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five",
                  6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten",
                  11: "eleven", 12: "twelve", 13: "thirteen", 14: "fourteen",
                  15: "fifteen", 20: "twenty", 30: "thirty"}
    return word_forms.get(mtp, "__none__") in blob


def _call_claude(state: dict, picks: dict | None, api_key: str) -> dict[str, str] | None:
    if anthropic is None:
        return None
    client = anthropic.Anthropic(api_key=api_key, timeout=CLAUDE_TIMEOUT_S)
    prompt = _PROMPT.format(
        state=json.dumps(state, indent=2),
        cards=_format_cards(picks),
        contenders=_format_contenders(picks),
    )
    msg = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=CLAUDE_MAX_TOKENS,
        messages=[{"role": "user", "content": prompt}],
    )
    text = ""
    for block in msg.content:
        if getattr(block, "type", "") == "text":
            text += block.text
    text = text.strip()
    # Strip code fences if present
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text
        if text.endswith("```"):
            text = text.rsplit("```", 1)[0]
        text = text.strip()
    try:
        data = json.loads(text)
    except Exception:
        return None
    out: dict[str, str] = {}
    for tier in ("race", "likely", "lock", "value", "degen"):
        v = data.get(tier)
        if isinstance(v, str) and v.strip():
            out[tier] = v.strip()
    return out if out else None


def _post_commentary(date: str, race: int, commentary: dict, mtp: int | None,
                     env: dict) -> tuple[int, str]:
    url = env.get("COMMENTARY_URL")
    user = env.get("DERBY_INGEST_USER")
    pw = env.get("DERBY_INGEST_PASS")
    if not all([url, user, pw]):
        return 0, "missing env"
    auth = base64.b64encode(f"{user}:{pw}".encode()).decode()
    body = json.dumps({"date": date, "race": race, "commentary": commentary, "mtp": mtp})
    r = requests.post(url, data=body, timeout=POST_TIMEOUT_S, headers={
        "Authorization": f"Basic {auth}",
        "Content-Type": "application/json",
    })
    return r.status_code, r.text[:200]


def generate_and_post(snapshot: dict, race_meta: dict, mtp: int | None,
                      last_snapshot: dict | None, env: dict, log) -> bool:
    """Build state, call Claude, POST result. Returns True on success."""
    api_key = env.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        log("commentary: no ANTHROPIC_API_KEY in env — skipping")
        return False
    if anthropic is None:
        log("commentary: anthropic SDK not installed — skipping")
        return False
    try:
        state = build_state(snapshot, race_meta, mtp, last_snapshot)
        if not state.get("live_odds"):
            log("commentary: no live odds in snapshot — skipping")
            return False
        picks = _fetch_picks(race_meta["track"], race_meta["race"], race_meta["date"], env)
        t0 = time.time()
        commentary = _call_claude(state, picks, api_key)
        elapsed_ms = int((time.time() - t0) * 1000)
        if not commentary:
            log(f"commentary: claude returned empty/invalid ({elapsed_ms}ms)")
            return False
        # If Claude forgot to mention MTP across all 5 lines, retry once.
        # The prompt requires at least one MTP reference; this catches the
        # rare miss without burning calls when the first response is fine.
        if not _has_mtp_reference(commentary, mtp):
            t1 = time.time()
            retry = _call_claude(state, picks, api_key)
            r_ms = int((time.time() - t1) * 1000)
            if retry and _has_mtp_reference(retry, mtp):
                commentary = retry
                log(f"commentary: retry for MTP ({r_ms}ms) succeeded")
            else:
                log(f"commentary: retry for MTP ({r_ms}ms) still missed; using first")
        code, body = _post_commentary(
            date=race_meta["date"], race=race_meta["race"],
            commentary=commentary, mtp=mtp, env=env,
        )
        log(f"commentary: claude {elapsed_ms}ms → POST {code} "
            f"({len(commentary)} tiers)")
        return code == 200
    except Exception as e:
        log(f"commentary: exception {e!r}")
        return False
