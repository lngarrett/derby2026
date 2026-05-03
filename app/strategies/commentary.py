"""Per-race color commentary, durable through tote moves.

Keyed by (day, race_num, strategy_name). Written about race SHAPE not specific
horses, so the text holds even when live odds shift the model's picks
mid-day. The commentary file is loaded at module import; the page does not
re-render commentary on tote refresh, so each entry must be evergreen for
the day.
"""
from __future__ import annotations


COMMENTARY: dict[tuple[str, int, str], str] = {

    # ===== Saturday May 2 — Derby Day =====

    # R1 — co-favorite race, model & public converge near the top
    ("saturday", 1, "likely"):
        "Modest co-favorite shape — public and model converge on the top.",
    ("saturday", 1, "lock"):
        "Co-favorites stacked tight; exacta box catches the obvious 1-2.",
    ("saturday", 1, "value"):
        "Limited price divergence — both views agree on the top of the field.",
    ("saturday", 1, "degen"):
        "Tight race caps lottery upside. Speculative supa, light stake.",

    # R2 — heavy public chalk, model demurs
    ("saturday", 2, "likely"):
        "Heavy public chalk — the favorite is well-backed. Lock-the-public play.",
    ("saturday", 2, "lock"):
        "Public has stacked the top. Chalk exacta cashes when the obvious order holds.",
    ("saturday", 2, "value"):
        "Price-to-likelihood mismatch lives below the chalk. Higher variance.",
    ("saturday", 2, "degen"):
        "Lottery on a chalk-heavy race — pays huge if chaos hits.",

    # R3 — early in card, live tote thin
    ("saturday", 3, "likely"):
        "Live tote not yet active — structural pick on BRIS data.",
    ("saturday", 3, "lock"):
        "Pre-window — exacta box is provisional until the public weighs in.",
    ("saturday", 3, "value"):
        "No price signal yet; betting structural edge only.",
    ("saturday", 3, "degen"):
        "Speculative supa — recheck once windows open.",

    # R4 — heavy chalk
    ("saturday", 4, "likely"):
        "Heavy public conviction on the favorite. The crowd sees a clear top.",
    ("saturday", 4, "lock"):
        "Chalk-stacked exacta. Cashes when the favorite wires it.",
    ("saturday", 4, "value"):
        "Big chalk crowds out price; value lives in the mid-tier.",
    ("saturday", 4, "degen"):
        "Lottery on a chalky race — needs the favorite to bury for any payout.",

    # R5 — real model overlay race
    ("saturday", 5, "likely"):
        "Co-favorite by our model — the chalk pick at a working price.",
    ("saturday", 5, "lock"):
        "Top 3 carry real chance; honest exacta box.",
    ("saturday", 5, "value"):
        "Real overlay — model rates the top much higher than the public.",
    ("saturday", 5, "degen"):
        "Strong value seed + 4-deep coverage. One of the better supa setups today.",

    # R6 — model & public align on co-favorite
    ("saturday", 6, "likely"):
        "Co-favorite where model and public converge. Confident WIN.",
    ("saturday", 6, "lock"):
        "Tight 1-2 with strong contenders; modest exacta payoff.",
    ("saturday", 6, "value"):
        "Slight edge on the same horse the public likes. Convergence pick.",
    ("saturday", 6, "degen"):
        "Less chaos potential when both views agree at the top.",

    # R7 — aggressive model contrarian
    ("saturday", 7, "likely"):
        "Model's chalk isn't the public's chalk — different read on the top.",
    ("saturday", 7, "lock"):
        "Top 3 differs between views; exacta box covers the pre-race ranking.",
    ("saturday", 7, "value"):
        "Aggressive contrarian — model has strong opinion the tote disagrees with.",
    ("saturday", 7, "degen"):
        "Chaos play with model love at the seed. If the contrarian read is right, this prints.",

    # R8 — heavy chalk
    ("saturday", 8, "likely"):
        "Strong public chalk; model defers to the price.",
    ("saturday", 8, "lock"):
        "Chalk exacta — the public's top runs the race.",
    ("saturday", 8, "value"):
        "Better edge in the mid-tier; chalk crowds value out at the top.",
    ("saturday", 8, "degen"):
        "Lottery shot in a chalk race — rare cashes, big when they do.",

    # R9 — mid-overlay race
    ("saturday", 9, "likely"):
        "Mid-priced co-favorite — model lifts a horse the public has at fair.",
    ("saturday", 9, "lock"):
        "Wider exacta box; second slot has real depth.",
    ("saturday", 9, "value"):
        "Mid-overlay with reasonable hit rate. Solid play.",
    ("saturday", 9, "degen"):
        "4-deep box with real edge. Realistic chaos potential.",

    # R10 — super heavy chalk at short odds
    ("saturday", 10, "likely"):
        "Heavy public chalk at short odds — the crowd is locked in.",
    ("saturday", 10, "lock"):
        "Standard chalk exacta in a price-cramped race.",
    ("saturday", 10, "value"):
        "When the chalk is this short, the price lives in the longshot tier.",
    ("saturday", 10, "degen"):
        "Short chalk caps the supa upside; light stake on the lottery.",

    # R11 — tight, both views close
    ("saturday", 11, "likely"):
        "Both views align — moderate co-favorite. Sane WIN, no big edge.",
    ("saturday", 11, "lock"):
        "Tight 1-2 race; exacta box hits decent rate, modest payout.",
    ("saturday", 11, "value"):
        "Slight edge, mostly conviction; often the same horse as LIKELY.",
    ("saturday", 11, "degen"):
        "Low-conviction lottery on a tight race shape.",

    # R12 — KENTUCKY DERBY
    ("saturday", 12, "likely"):
        "Derby's most likely winner by our blend on a 24-horse field.",
    ("saturday", 12, "lock"):
        "Derby exacta with the seed + 2 next-likely. Lock-the-top play.",
    ("saturday", 12, "value"):
        "Real overlay on the Derby — model rates the seed much higher than tote.",
    ("saturday", 12, "degen"):
        "The big swing — supa around the model's Derby horse. Lottery, right kind.",

    # R13 — slight overlay
    ("saturday", 13, "likely"):
        "Mid-priced contender with model lift. Reasonable WIN.",
    ("saturday", 13, "lock"):
        "Modest exacta — both views see real depth.",
    ("saturday", 13, "value"):
        "Slight model edge over the public; sane pick.",
    ("saturday", 13, "degen"):
        "4-deep supa around a model-loved horse. Realistic chance to hit.",

    # R14 — late card, no live tote
    ("saturday", 14, "likely"):
        "No live tote — late-card structural pick. Recheck once windows open.",
    ("saturday", 14, "lock"):
        "Pre-window exacta — provisional play.",
    ("saturday", 14, "value"):
        "No price signal; structural edge only.",
    ("saturday", 14, "degen"):
        "Speculative supa with no market input.",
}


def _resolve_text(day: str, race_num: int, tier_name: str,
                  live: dict[str, str] | None) -> str | None:
    """Live commentary wins; static is the fallback."""
    if live and live.get(tier_name):
        return live[tier_name]
    return COMMENTARY.get((day, race_num, tier_name))


def apply_commentary(tickets: dict, day: str | None, race_num: int | None,
                     race_date: str | None = None) -> dict:
    """Override the yellow per-bet `note` with commentary text.

    Lookup order: live store (fresh) → static dict → strategy default.
    `race_date` is the YYYYMMDD key for the live store; if not provided,
    only the static dict is consulted (keyed by `day` like 'saturday').
    """
    if not day or race_num is None:
        return tickets
    from .live_commentary import get as live_get
    live = live_get(race_date, race_num) if race_date else None

    for tier_name, ticket in tickets.items():
        if not isinstance(ticket, dict):
            continue
        text = _resolve_text(day, race_num, tier_name, live)
        if not text:
            continue
        bets = ticket.get("bets") or []
        if not bets:
            continue
        target = next(
            (b for b in bets if b.get("type", "").endswith("_BOX")),
            None,
        ) or next((b for b in bets if b.get("type") == "WIN"), None) or bets[0]
        target["note"] = text
    return tickets
