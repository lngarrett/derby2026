"""VALUE — straight WIN bet on the highest-edge contender."""
from __future__ import annotations

import model as M
from .base import StrategyContext, StrategyOutput
from .picks import pick_value

NAME = "value"
LABEL = "VALUE"


def _winbet(horse: M.HorseScore, meta: dict, amount: float) -> dict:
    bet = M.make_win_bet(horse, amount)
    bet["edge_pct"] = (meta["edge"] or 0.0) * 100
    bet["model_pct"] = meta["blended_p"] * 100
    bet["raw_model_pct"] = meta["model_p"] * 100
    bet["market_pct"] = meta["market_p"] * 100
    bet["steam"] = meta["steam"]
    return bet


def evaluate(ctx: StrategyContext) -> StrategyOutput:
    picked = pick_value(ctx)
    if picked is None:
        return StrategyOutput(name=NAME, label=LABEL, skip=True,
                              reasoning="No active runners.")
    horse, meta = picked
    amount = float(round(ctx.budget))

    edge_pct = (meta["edge"] or 0.0) * 100
    return StrategyOutput(
        name=NAME, label=LABEL,
        bets=[_winbet(horse, meta, amount)],
        total_cost=amount,
        reasoning=(
            f"Best price-to-likelihood: #{horse.program_num} {horse.name} "
            f"@ {M.decimal_to_fractional(meta['decimal'] or 0)} "
            f"({edge_pct:+.0f}% vs blended)."
        ),
    )
