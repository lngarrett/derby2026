"""Strategy registry + dispatcher.

Four cards, two philosophies:
  Left side  — most likely to win (public/chalk side)
    LIKELY  — straight WIN bullet on the chalk
    LOCK    — chalk WIN + 3-horse exacta box of top contenders

  Right side — best price (sharp / +EV side)
    VALUE   — straight WIN bullet on the value pick
    DEGEN   — value WIN + 4-horse superfecta box

Both sides use the same probability model. They diverge on selection rule:
LIKELY/LOCK pick by max blended_p, VALUE/DEGEN pick by max edge in the
contender pool. When the model and market agree, both sides converge on
the same horse.

Order in REGISTRY = render order in the UI.
"""
from __future__ import annotations

from .base import StrategyContext, StrategyOutput
from . import likely, lock, value, degen

REGISTRY = [
    likely,
    lock,
    value,
    degen,
]


def evaluate_all(ctx: StrategyContext) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for mod in REGISTRY:
        try:
            result = mod.evaluate(ctx)
        except Exception as e:
            result = StrategyOutput(
                name=getattr(mod, "NAME", mod.__name__),
                label=getattr(mod, "LABEL", mod.__name__).upper(),
                skip=True,
                reasoning=f"Strategy errored: {e!r}",
            )
        out[result.name] = result.to_template_dict()
    return out


__all__ = ["StrategyContext", "StrategyOutput", "evaluate_all", "REGISTRY"]
