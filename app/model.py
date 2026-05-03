"""Probability + scoring model for Derby/Oaks 2026 picks engine."""
from __future__ import annotations
import math
import statistics
from dataclasses import dataclass, field
from typing import Any


# --- Composite weights (sum to 1.0) -----------------------------------------
# Prime Power already blends class+speed+recency, so it carries the most.
# Best-speed-at-distance is kept small to avoid double-counting Prime Power.
W_PRIME_POWER     = 0.40   # BRIS Prime Power, z-scored across active field
W_BEST_SPEED_DIST = 0.05   # BRIS best speed at today's distance, z-scored
W_PEDIGREE_DIST   = 0.20   # BRIS pedigree-at-distance rating, z-scored
W_PACE_FIT        = 0.20   # style vs projected pace pressure (z-ish, ~[-1.5,1.5])
W_TRAINER_FORM    = 0.05   # current-year trainer win% vs 15% baseline, n-weighted
W_FORM_TREND      = 0.05   # last-3 BRIS speed trend (-1.5..1.5)
W_WORKOUT         = 0.05   # bullet works in last 6 (0..1.5)

# --- Probability transform --------------------------------------------------
# We transform composite z-scores into win probabilities by softmaxing at a
# *data-driven* temperature instead of a hand-picked one. The old code locked
# T=1.5, which over-flattened sharp fields and chronically pushed the
# favorite below its market price (manufacturing fake mid-tier overlays).
#
# Choice: solve T so the resulting distribution's Shannon entropy matches a
# target entropy derived from field size. Stakes-class Derby/Oaks fields
# have a top-end probability around 28-35% on the favorite; this maps to a
# normalized entropy of ~0.85 of uniform for ~20 horses, ~0.78 for ~14, and
# ~0.72 for ~8. We target that curve. When de-vigged market probabilities
# are available, we instead match the *market's* observed entropy directly,
# which gives the model the same shape as the toteboard without copying its
# rankings — the rankings still come from the BRIS composite.
TARGET_ENTROPY_RATIO_BASE = 0.78  # at a 14-horse field
TARGET_ENTROPY_RATIO_SLOPE = 0.012  # +/- per horse away from 14
T_MIN = 0.45   # never sharpen below this (numerical guardrail)
T_MAX = 3.00   # never flatten beyond this (numerical guardrail)
T_SOLVE_ITERS = 60   # bisection iterations — converges to ~1e-5 in 50

# --- Data-deficiency / scratched markers ------------------------------------
# Data-deficient horses (no Prime Power — usually foreign shippers) used to
# get a hard composite penalty. That backfired: BRIS missing a foreign G1
# winner doesn't mean the public is wrong about them. We just flag the gap
# in notes and let the geometric blend pull from the market.
SCRATCHED_COMPOSITE = -99.0    # any value < -90 means "out of pool"


@dataclass
class HorseScore:
    program_num: str
    name: str
    run_style: str = ""
    quirin_speed_pts: int | None = None
    sire: str = ""
    trainer: str = ""
    jockey: str = ""
    raw_components: dict[str, float] = field(default_factory=dict)
    composite: float = 0.0
    win_prob: float = 0.0
    fair_decimal: float = 0.0
    fair_fractional: str = ""
    live_decimal: float | None = None
    ml_decimal: float | None = None
    edge: float | None = None
    notes: list[str] = field(default_factory=list)


def fractional_to_decimal(s: str) -> float | None:
    if not s:
        return None
    s = s.strip()
    for sep in ("/", "-"):
        if sep in s:
            try:
                num, den = s.split(sep)
                return (float(num) / float(den)) + 1.0
            except (ValueError, ZeroDivisionError):
                return None
    try:
        v = float(s)
        return v + 1.0
    except ValueError:
        return None


def decimal_to_fractional(d: float) -> str:
    if d is None or d <= 1:
        return "-"
    payoff = d - 1.0
    common = [
        (0.05, "1/20"), (0.10, "1/10"), (0.20, "1/5"), (0.25, "1/4"),
        (0.30, "3/10"), (0.40, "2/5"), (0.50, "1/2"), (0.60, "3/5"),
        (0.70, "7/10"), (0.80, "4/5"),
        (1.00, "1/1"),
        (1.20, "6/5"), (1.40, "7/5"), (1.50, "3/2"), (1.60, "8/5"),
        (1.80, "9/5"),
        (2.00, "2/1"), (2.50, "5/2"),
        (3.00, "3/1"), (3.50, "7/2"),
        (4.00, "4/1"), (4.50, "9/2"),
        (5.00, "5/1"), (6.00, "6/1"), (7.00, "7/1"),
        (8.00, "8/1"), (9.00, "9/1"), (10.00, "10/1"),
        (12.00, "12/1"), (15.00, "15/1"), (20.00, "20/1"),
        (25.00, "25/1"), (30.00, "30/1"), (40.00, "40/1"),
        (50.00, "50/1"), (75.00, "75/1"), (99.00, "99/1"),
    ]
    closest = min(common, key=lambda x: abs(x[0] - payoff))
    return closest[1]


def pp_sort_key(pn):
    s = str(pn).strip()
    digits = ""
    rest = ""
    for i, c in enumerate(s):
        if c.isdigit():
            digits += c
        else:
            rest = s[i:]
            break
    return (int(digits) if digits else 999, rest)


def zscore(values: list[float]) -> list[float]:
    cleaned = [v for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))]
    if len(cleaned) < 2:
        return [0.0 if v is None else 0.0 for v in values]
    mu = statistics.fmean(cleaned)
    sd = statistics.pstdev(cleaned) or 1.0
    return [0.0 if v is None else (v - mu) / sd for v in values]


def _softmax_at(values: list[float], temperature: float) -> list[float]:
    if not values:
        return []
    if temperature <= 0:
        temperature = 1.0
    scaled = [v / temperature for v in values]
    m = max(scaled)
    exps = [math.exp(v - m) for v in scaled]
    total = sum(exps)
    if total == 0:
        return [1.0 / len(values)] * len(values)
    return [e / total for e in exps]


def _entropy(probs: list[float]) -> float:
    return -sum(p * math.log(p) for p in probs if p > 0)


def _target_entropy_ratio(n: int) -> float:
    """Target H/H_max as a function of field size n."""
    return max(0.55, min(0.92, TARGET_ENTROPY_RATIO_BASE + TARGET_ENTROPY_RATIO_SLOPE * (n - 14)))


def solve_temperature(composites: list[float], target_ratio: float) -> float:
    """Find T such that softmax(composites/T) has entropy = target_ratio * log(n).

    Bisection on T in [T_MIN, T_MAX]. Higher T -> flatter -> higher entropy,
    so entropy is monotonic in T and bisection converges cleanly.
    """
    n = len(composites)
    if n <= 1:
        return 1.0
    h_max = math.log(n)
    target_h = target_ratio * h_max
    lo, hi = T_MIN, T_MAX
    for _ in range(T_SOLVE_ITERS):
        mid = 0.5 * (lo + hi)
        h = _entropy(_softmax_at(composites, mid))
        if h < target_h:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def softmax_calibrated(composites: list[float],
                       market_probs: list[float] | None = None) -> tuple[list[float], float]:
    """Probability transform with data-driven temperature. Returns (probs, T)."""
    n = len(composites)
    if n == 0:
        return [], 1.0
    if n == 1:
        return [1.0], 1.0
    if market_probs and len(market_probs) == n and sum(market_probs) > 0:
        target_h = _entropy([p for p in market_probs if p > 0])
        target_ratio = target_h / math.log(n)
        target_ratio = max(0.55, min(0.92, target_ratio))
    else:
        target_ratio = _target_entropy_ratio(n)
    T = solve_temperature(composites, target_ratio)
    return _softmax_at(composites, T), T


def parse_pedigree_rating(s: Any) -> float | None:
    if s is None:
        return None
    s = str(s).strip()
    if not s or s in ("0X", "0?"):
        return None
    s = s.rstrip("*?")
    try:
        v = float(s)
        if v <= 0:
            return None
        return v
    except ValueError:
        return None


def get_run_style_class(rs: str | None) -> str:
    if not rs:
        return "?"
    rs = rs.upper()
    if rs == "E" or rs.startswith("E/"):
        return "E/P" if "/" in rs else "E"
    if rs == "P":
        return "P"
    if rs == "S":
        return "S"
    return "?"


def project_pace_pressure(horses: list[dict]) -> dict[str, float]:
    e_count = sum(1 for h in horses if get_run_style_class(h.get("run_style")) == "E")
    ep_count = sum(1 for h in horses if get_run_style_class(h.get("run_style")) == "E/P")
    p_count = sum(1 for h in horses if get_run_style_class(h.get("run_style")) == "P")
    s_count = sum(1 for h in horses if get_run_style_class(h.get("run_style")) == "S")
    speed_pts = [h.get("quirin_speed_pts") for h in horses if h.get("quirin_speed_pts")]
    avg_sp = sum(speed_pts) / len(speed_pts) if speed_pts else 4.0
    high_sp = sum(1 for s in speed_pts if s and s >= 6)
    early = e_count + ep_count
    pressure = min(1.0, (early + 0.4 * p_count + 0.5 * high_sp) / max(1, len(horses)))
    return {
        "E_count": e_count, "EP_count": ep_count, "P_count": p_count,
        "S_count": s_count, "avg_speed_pts": avg_sp,
        "pressure": pressure, "field_size": len(horses),
    }


def pace_fit_score(horse: dict, pace_profile: dict) -> float:
    style = get_run_style_class(horse.get("run_style"))
    speed_pts = horse.get("quirin_speed_pts") or 4
    pressure = pace_profile["pressure"]
    if style == "S":
        return (pressure - 0.5) * 2.0
    if style == "P":
        return (pressure - 0.3) * 1.0
    if style == "E":
        if pressure < 0.3:
            return 1.5
        if pressure > 0.7:
            return -1.5
        return 0.0
    if style == "E/P":
        if pressure > 0.8:
            return -0.7
        return 0.3 if speed_pts >= 5 else 0.0
    return 0.0


def trainer_form_score(horse: dict) -> float:
    yr = horse.get("trainer_yr") or {}
    starts = yr.get("starts") or 0
    wins = yr.get("wins") or 0
    if starts < 10:
        return 0.0
    win_pct = wins / starts
    return (win_pct - 0.15) * math.sqrt(min(starts, 1000))


def form_trend(horse: dict) -> float:
    pps = horse.get("past_performances") or []
    speeds = [p.get("speed_rating") for p in pps[:3] if p.get("speed_rating")]
    if len(speeds) < 2:
        return 0.0
    diff = speeds[0] - speeds[-1]
    return max(-1.5, min(1.5, diff / 5.0))


def workout_signal(horse: dict) -> float:
    workouts = horse.get("workouts") or []
    if not workouts:
        return 0.0
    bullets = sum(1 for w in workouts[:6] if w.get("time") and w["time"] < 0)
    return min(1.5, bullets * 0.4)


def score_field(horses: list[dict], pace_profile: dict) -> list[HorseScore]:
    n = len(horses)
    if n == 0:
        return []

    prime_power = [h.get("prime_power") for h in horses]
    best_dist = [h.get("best_speed_distance") for h in horses]
    ped_dist = [parse_pedigree_rating(h.get("ped_distance")) for h in horses]

    z_pp = zscore(prime_power)
    z_dist = zscore(best_dist)
    z_ped = zscore(ped_dist)

    scores = []
    for i, h in enumerate(horses):
        components = {
            "prime_power": z_pp[i],
            "best_speed_dist": z_dist[i],
            "pedigree_dist": z_ped[i],
            "pace_fit": pace_fit_score(h, pace_profile),
            "trainer_form": trainer_form_score(h),
            "form_trend": form_trend(h),
            "workout": workout_signal(h),
        }
        composite = (
            W_PRIME_POWER     * components["prime_power"] +
            W_BEST_SPEED_DIST * components["best_speed_dist"] +
            W_PEDIGREE_DIST   * components["pedigree_dist"] +
            W_PACE_FIT        * components["pace_fit"] +
            W_TRAINER_FORM    * components["trainer_form"] +
            W_FORM_TREND      * components["form_trend"] +
            W_WORKOUT         * components["workout"]
        )
        data_deficient = h.get("prime_power") is None or h.get("prime_power") == 0
        if h.get("entry_flag") == "S":
            composite = SCRATCHED_COMPOSITE

        notes = []
        if data_deficient:
            notes.append("data-deficient (foreign?)")
        if h.get("entry_flag") == "S":
            notes.append("SCRATCHED")
        if components["pace_fit"] >= 1.0:
            notes.append("pace fits")
        elif components["pace_fit"] <= -1.0:
            notes.append("pace bad")
        if components["form_trend"] >= 1.0:
            notes.append("improving")
        elif components["form_trend"] <= -1.0:
            notes.append("regressing")
        if components["workout"] >= 0.8:
            notes.append("strong works")

        scores.append(HorseScore(
            program_num=str(h.get("program_num") or h.get("post") or ""),
            name=h.get("horse_name", ""),
            run_style=h.get("run_style") or "",
            quirin_speed_pts=h.get("quirin_speed_pts"),
            sire=h.get("sire") or "",
            trainer=h.get("trainer") or "",
            jockey=h.get("jockey") or "",
            raw_components=components,
            composite=composite,
            notes=notes,
        ))

    apply_probabilities(scores)
    return scores


def apply_probabilities(scores: list[HorseScore],
                        market_probs: dict[str, float] | None = None) -> float:
    """Run calibrated softmax over active horses; redistribute mass.

    market_probs: optional pp -> de-vigged market prob. When supplied, the
    softmax temperature is solved so the model's entropy matches the
    market's, instead of falling back to the field-size default. Returns the
    chosen temperature so callers can log it.
    """
    active = [s for s in scores if s.composite > -90]
    composites = [s.composite for s in active]
    market_vec: list[float] | None = None
    if market_probs:
        m = [market_probs.get(s.program_num, 0.0) for s in active]
        if sum(m) > 0.5:
            market_vec = m
    probs, T = softmax_calibrated(composites, market_vec)
    for s, p in zip(active, probs):
        s.win_prob = p
        s.fair_decimal = 1 / p if p > 0 else 99.0
        s.fair_fractional = decimal_to_fractional(s.fair_decimal)
    for s in scores:
        if s.composite <= -90:
            s.win_prob = 0.0
            s.fair_decimal = 0.0
            s.fair_fractional = "SCR"
    return T


def attach_odds(scores: list[HorseScore], live_win_odds: dict[str, float] | None,
                ml_odds: dict[str, float] | None) -> None:
    for s in scores:
        if live_win_odds and s.program_num in live_win_odds:
            s.live_decimal = live_win_odds[s.program_num]
        if ml_odds and s.program_num in ml_odds:
            s.ml_decimal = ml_odds[s.program_num]
        odds = s.live_decimal or s.ml_decimal
        if odds and s.win_prob > 0:
            s.edge = (s.win_prob * odds) - 1.0


def implied_prob(decimal_odds: float | None) -> float | None:
    if decimal_odds is None or decimal_odds <= 1:
        return None
    return 1.0 / decimal_odds


def bet_odds(score: HorseScore) -> tuple[float, str]:
    if score.live_decimal:
        return score.live_decimal, "LIVE"
    if score.ml_decimal:
        return score.ml_decimal, "ML"
    return score.fair_decimal, "FAIR"


def make_win_bet(score: HorseScore, amount: float, note: str = "") -> dict:
    bdec, src = bet_odds(score)
    payout_total = amount * bdec
    profit = amount * (bdec - 1.0)
    bet = {
        "type": "WIN",
        "horse": score,
        "amount": amount,
        "bet_odds_decimal": bdec,
        "bet_odds_source": src,
        "bet_odds_label": decimal_to_fractional(bdec),
        "implied_pct": (implied_prob(bdec) or 0) * 100,
        "model_pct": score.win_prob * 100,
        "payout_total": payout_total,
        "profit": profit,
    }
    if note:
        bet["note"] = note
    return bet


def alloc_box_unit(target_dollars: float, num_horses: int) -> int:
    combos = num_horses * (num_horses - 1)
    if target_dollars <= 0 or combos <= 0:
        return 1
    raw = target_dollars / combos
    for u in (10, 5, 2, 1):
        if u <= raw:
            return u
    return 1


def alloc_unit_for_combos(target_dollars: float, combos: int,
                          allowed=(5, 2, 1, 0.5)) -> float:
    if target_dollars <= 0 or combos <= 0:
        return min(allowed)
    raw = target_dollars / combos
    for u in sorted(allowed, reverse=True):
        if u <= raw:
            return u
    return min(allowed)


def fit_box_unit(budget: float, combos: int, min_unit: float = 0.10) -> float:
    """Scale a box unit so unit*combos ~ budget. Falls back to min_unit when
    the budget is too small for a clean fit (over-budget bet at minimum)."""
    if combos <= 0 or budget <= 0:
        return min_unit
    raw = budget / combos
    if raw < min_unit:
        return min_unit
    if raw >= 10:
        return float(int(raw))
    if raw >= 1:
        return float(int(raw * 2)) / 2
    if raw >= 0.50:
        return 0.50
    if raw >= 0.20:
        return 0.20
    return 0.10
