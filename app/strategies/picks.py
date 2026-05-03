"""Shared pick functions used by all four strategy modules.

Two pickers, two philosophies:
  pick_likely(ctx)  — horse most likely to win (max blended_p). Public play.
  pick_value(ctx)   — horse with best price-to-likelihood ratio (max
                      blended_p * decimal) among contenders with blended_p
                      >= CONTENDER_MIN_PROB. Sharp play.

Both return (HorseScore, meta) or None. Meta is a dict with diagnostics so
the strategy can render bet details (model_p, market_p, blended_p, edge,
steam, decimal).
"""
from __future__ import annotations

import model as M
from .base import (
    StrategyContext,
    devig_market_probs,
    blended_probs_normalized,
    steam_signal,
)

CONTENDER_MIN_PROB = 0.05  # blended_p floor for value picker's contender pool


def _build_meta(pick: M.HorseScore, blended: dict[str, float],
                market_probs: dict[str, float], history: dict) -> dict:
    p = blended.get(pick.program_num, 0.0)
    d = pick.live_decimal or pick.ml_decimal or pick.fair_decimal
    edge = (p * d - 1.0) if (d and d > 1 and p > 0) else None
    return {
        "blended_p": p,
        "model_p": pick.win_prob,
        "market_p": market_probs.get(pick.program_num, 0.0) if market_probs else 0.0,
        "decimal": d,
        "edge": edge,
        "steam": steam_signal(history.get(pick.program_num)),
        "have_market": bool(market_probs),
    }


def pick_likely(ctx: StrategyContext) -> tuple[M.HorseScore, dict] | None:
    """Most likely to win — max blended probability."""
    active = ctx.active()
    if not active:
        return None
    market_probs = devig_market_probs(ctx.scores, use="live")
    blended = blended_probs_normalized(ctx.scores, market_probs if market_probs else None)
    if not blended:
        return None
    pick = max(active, key=lambda s: blended.get(s.program_num, 0.0))
    return pick, _build_meta(pick, blended, market_probs, ctx.history)


def pick_value(ctx: StrategyContext) -> tuple[M.HorseScore, dict] | None:
    """Best edge in the contender pool. Falls back to most-likely if no
    contender has blended_p >= CONTENDER_MIN_PROB or if no live market."""
    active = ctx.active()
    if not active:
        return None
    market_probs = devig_market_probs(ctx.scores, use="live")
    blended = blended_probs_normalized(ctx.scores, market_probs if market_probs else None)
    if not blended:
        return None

    if not market_probs:
        pick = max(active, key=lambda s: blended.get(s.program_num, 0.0))
        return pick, _build_meta(pick, blended, market_probs, ctx.history)

    contenders = [s for s in active if blended.get(s.program_num, 0.0) >= CONTENDER_MIN_PROB]
    if not contenders:
        contenders = active

    def ev_score(s: M.HorseScore) -> float:
        d = s.live_decimal or s.ml_decimal or s.fair_decimal
        p = blended.get(s.program_num, 0.0)
        if not d or d <= 1 or p <= 0:
            return -1.0
        return p * d

    pick = max(contenders, key=ev_score)
    return pick, _build_meta(pick, blended, market_probs, ctx.history)


def ranked_others_by_blended(ctx: StrategyContext, exclude_pn: str) -> list[M.HorseScore]:
    """Active horses ranked by blended probability, excluding one. Used by
    the spicy cards to build their box legs alongside the seed pick."""
    market_probs = devig_market_probs(ctx.scores, use="live")
    blended = blended_probs_normalized(ctx.scores, market_probs if market_probs else None)
    others = [s for s in ctx.active() if s.program_num != exclude_pn]
    others.sort(key=lambda s: -blended.get(s.program_num, 0.0))
    return others
