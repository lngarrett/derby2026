"""LIKELY — straight WIN bet on the horse most likely to win."""
from __future__ import annotations

import model as M
from .base import StrategyContext, StrategyOutput
from .picks import pick_likely

NAME = "likely"
LABEL = "LIKELY"


def _winbet(horse: M.HorseScore, meta: dict, amount: float) -> dict:
    bet = M.make_win_bet(horse, amount)
    bet["edge_pct"] = (meta["edge"] or 0.0) * 100
    bet["model_pct"] = meta["blended_p"] * 100
    bet["raw_model_pct"] = meta["model_p"] * 100
    bet["market_pct"] = meta["market_p"] * 100
    bet["steam"] = meta["steam"]
    return bet


def evaluate(ctx: StrategyContext) -> StrategyOutput:
    picked = pick_likely(ctx)
    if picked is None:
        return StrategyOutput(name=NAME, label=LABEL, skip=True,
                              reasoning="No active runners.")
    horse, meta = picked
    amount = float(round(ctx.budget))

    return StrategyOutput(
        name=NAME, label=LABEL,
        bets=[_winbet(horse, meta, amount)],
        total_cost=amount,
        reasoning=(
            f"Most likely to win: #{horse.program_num} {horse.name} "
            f"({meta['blended_p']*100:.1f}% blended)."
        ),
    )
