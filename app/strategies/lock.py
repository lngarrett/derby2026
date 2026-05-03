"""LOCK — chalk WIN + 3-horse exacta box of the top 3 by blended probability."""
from __future__ import annotations

import model as M
from .base import StrategyContext, StrategyOutput
from .picks import pick_likely, ranked_others_by_blended

NAME = "lock"
LABEL = "STACK"

WIN_SHARE = 0.60        # 60% on WIN, 40% on the exacta box
EXA_OTHERS_N = 2        # other horses in the box besides the seed
EXA_MIN_UNIT = 0.50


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
    seed, meta = picked

    others = ranked_others_by_blended(ctx, seed.program_num)
    if len(others) < EXA_OTHERS_N or ctx.budget < 2:
        amount = float(round(ctx.budget))
        return StrategyOutput(
            name=NAME, label=LABEL,
            bets=[_winbet(seed, meta, amount)],
            total_cost=amount,
            reasoning="Field too thin / budget too small; WIN only.",
        )

    box_horses = [seed] + others[:EXA_OTHERS_N]
    box_horses.sort(key=lambda h: M.pp_sort_key(h.program_num))
    n = len(box_horses)
    combos = n * (n - 1)  # 3-horse box = 6 combos

    box_target = ctx.budget * (1 - WIN_SHARE)
    unit = M.fit_box_unit(box_target, combos, min_unit=EXA_MIN_UNIT)
    box_cost = round(unit * combos, 2)
    win_amount = float(round(ctx.budget - box_cost))
    if win_amount < 1:
        win_amount = 1.0

    bets = [
        _winbet(seed, meta, win_amount),
        {
            "type": "EXACTA_BOX",
            "horses": [h.program_num for h in box_horses],
            "names": [h.name for h in box_horses],
            "unit": unit,
            "amount": box_cost,
            "note": f"#{seed.program_num} {seed.name} + top 2 by blended.",
        },
    ]

    return StrategyOutput(
        name=NAME, label=LABEL,
        bets=bets,
        total_cost=win_amount + box_cost,
        reasoning=(
            f"Lock the chalk: WIN on #{seed.program_num} {seed.name} + "
            f"3-horse exacta box across the top of the field."
        ),
    )
