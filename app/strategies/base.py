"""Shared types and helpers for strategy modules."""
from __future__ import annotations
from dataclasses import dataclass, field
import model as M


# --- Blend ------------------------------------------------------------------
# We blend model probabilities with the de-vigged market via the geometric
# mean (then normalize across the field). Geometric mean naturally damps
# wild divergences: when the BRIS composite says 35% on a horse the market
# prices at 3%, the arithmetic mean would land at ~20% (manufacturing fake
# overlays), but the geometric mean lands at ~10% — closer to "the market
# probably knows something we don't." When model and market roughly agree,
# geometric mean is essentially the average. Symmetric, robust, no tier
# weights to hand-tune.
MIN_PROB_FLOOR = 1e-6     # avoid log(0) issues when one input is zero


@dataclass
class StrategyContext:
    scores: list[M.HorseScore]
    pace: dict
    race_meta: dict
    history: dict[str, list[float]]
    budget: float

    def active(self) -> list[M.HorseScore]:
        return [s for s in self.scores if s.composite > -90]


@dataclass
class StrategyOutput:
    name: str
    label: str
    bets: list[dict] = field(default_factory=list)
    total_cost: float = 0.0
    reasoning: str = ""
    skip: bool = False
    confidence: str = ""
    diagnostics: dict = field(default_factory=dict)

    def to_template_dict(self) -> dict:
        return {
            "name": self.name,
            "label": self.label,
            "bets": self.bets,
            "total_cost": self.total_cost,
            "reasoning": self.reasoning,
            "skip": self.skip,
            "confidence": self.confidence,
            "diagnostics": self.diagnostics,
        }


def devig_market_probs(scores: list[M.HorseScore], use: str = "live") -> dict[str, float]:
    """De-vigged market probabilities. Sum 1/decimal across active horses,
    normalize. The unnormalized excess is the takeout — normalizing strips it."""
    raws: dict[str, float] = {}
    for s in scores:
        if s.composite <= -90:
            continue
        d = s.live_decimal if use == "live" else (s.live_decimal or s.ml_decimal)
        if d and d > 1:
            raws[s.program_num] = 1.0 / d
    total = sum(raws.values())
    if total <= 0:
        return {}
    return {pn: p / total for pn, p in raws.items()}


def field_live_coverage(scores: list[M.HorseScore]) -> tuple[int, int]:
    active = [s for s in scores if s.composite > -90]
    have_live = sum(1 for s in active if s.live_decimal and s.live_decimal > 1)
    return have_live, len(active)


def steam_signal(history_for_horse: list[float] | None) -> float:
    """Returns +1 (steaming/being backed), -1 (drifting/abandoned), 0 (flat)."""
    if not history_for_horse or len(history_for_horse) < 2:
        return 0.0
    open_dec, close_dec = history_for_horse[0], history_for_horse[-1]
    if open_dec <= 1 or close_dec <= 1:
        return 0.0
    open_p = 1.0 / open_dec
    close_p = 1.0 / close_dec
    if open_p <= 0:
        return 0.0
    delta = (close_p - open_p) / open_p
    if delta > 0.15:
        return 1.0
    if delta < -0.15:
        return -1.0
    return 0.0


def blended_prob(model_p: float, market_p: float) -> float:
    """Geometric mean of model and market probabilities. Caller normalizes.

    Naturally damps wild divergences. Used for ranking; the normalized
    version is for display."""
    m = max(model_p, MIN_PROB_FLOOR)
    k = max(market_p, MIN_PROB_FLOOR)
    return (m * k) ** 0.5


def blended_probs_normalized(scores: list[M.HorseScore],
                             market_probs: dict[str, float] | None) -> dict[str, float]:
    """Per-horse geometric blend across the active field, normalized to sum=1.

    When no live market is available, returns model probs as-is (already
    normalized in the score field). When a horse is active but not yet in
    the live tote (e.g. early in the wagering window), uses model prob
    alone for that horse — avoids zero-blending it out of contention.
    """
    if not market_probs:
        return {s.program_num: s.win_prob for s in scores if s.composite > -90}
    raw: dict[str, float] = {}
    for s in scores:
        if s.composite <= -90:
            continue
        m_p = max(s.win_prob, 0.0)
        k_p = market_probs.get(s.program_num, 0.0)
        if k_p > 0 and m_p > 0:
            raw[s.program_num] = blended_prob(m_p, k_p)
        elif k_p > 0:
            raw[s.program_num] = k_p
        else:
            raw[s.program_num] = m_p
    total = sum(raw.values())
    if total <= 0:
        return raw
    return {pn: v / total for pn, v in raw.items()}


