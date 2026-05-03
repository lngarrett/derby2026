"""DEGEN — value WIN + 4-horse superfecta box (value pick + top 3 by blended)."""
from __future__ import annotations

import model as M
from .base import StrategyContext, StrategyOutput
from .picks import pick_value, ranked_others_by_blended

NAME = "degen"
LABEL = "DEGEN"

WIN_SHARE = 0.40        # 40% on WIN, 60% on the lottery
SUP_OTHERS_N = 3        # other horses in the box besides the value seed
SUP_MIN_UNIT = 0.10
SUP_MIN_BUDGET = 8      # below this, drop the supa and bullet WIN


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
    seed, meta = picked

    others = ranked_others_by_blended(ctx, seed.program_num)
    if len(others) < SUP_OTHERS_N or ctx.budget < SUP_MIN_BUDGET:
        amount = float(round(ctx.budget))
        return StrategyOutput(
            name=NAME, label=LABEL,
            bets=[_winbet(seed, meta, amount)],
            total_cost=amount,
            reasoning="Field too thin / budget too small for a supa; WIN only.",
        )

    box_horses = [seed] + others[:SUP_OTHERS_N]
    box_horses.sort(key=lambda h: M.pp_sort_key(h.program_num))
    n = len(box_horses)
    combos = n * (n - 1) * (n - 2) * (n - 3)  # 4-horse box = 24 combos

    box_target = ctx.budget * (1 - WIN_SHARE)
    unit = M.fit_box_unit(box_target, combos, min_unit=SUP_MIN_UNIT)
    box_cost = round(unit * combos, 2)
    win_amount = float(round(ctx.budget - box_cost))
    if win_amount < 1:
        win_amount = 1.0

    bets = [
        _winbet(seed, meta, win_amount),
        {
            "type": "SUPERFECTA_BOX",
            "horses": [h.program_num for h in box_horses],
            "names": [h.name for h in box_horses],
            "unit": unit,
            "amount": box_cost,
            "note": f"Value seed #{seed.program_num} + top 3 by blended.",
        },
    ]

    return StrategyOutput(
        name=NAME, label=LABEL,
        bets=bets,
        total_cost=win_amount + box_cost,
        reasoning=(
            f"Lottery shot: WIN on the value pick + 4-horse superfecta box. "
            f"Pays huge if those four lock the top 4 in any order."
        ),
    )
