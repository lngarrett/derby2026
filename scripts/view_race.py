#!/usr/bin/env python3
"""Print a contender table for one race from parsed BRIS JSON."""
from __future__ import annotations
import json
import sys
from pathlib import Path


def fmt(v, n=4):
    if v is None or v == "":
        return "-"
    if isinstance(v, float):
        return f"{v:.1f}"
    return str(v)[:n] if isinstance(v, str) else str(v)


def main():
    if len(sys.argv) < 3:
        print("Usage: view_race.py <parsed.json> <race_num>", file=sys.stderr)
        sys.exit(1)
    src = Path(sys.argv[1])
    race_num = int(sys.argv[2])
    horses = [h for h in json.loads(src.read_text()) if h["race_num"] == race_num]
    horses.sort(key=lambda h: (h["entry_flag"] == "S", h["post"] or 99))

    if not horses:
        print(f"No horses for race {race_num}")
        return

    h0 = horses[0]
    print(f"=== {h0['track']} race {race_num} on {h0['date']} ===")
    print(f"{h0['race_class']}  |  {h0['distance_yards']}y {h0['surface']}  |  "
          f"Purse ${h0['purse']:,}  |  AgeSex={h0['age_sex_rest']}  |  "
          f"Type={h0['race_type']}")
    print()

    # Header
    cols = [
        ("PP", 3), ("Horse", 22), ("Jockey", 16), ("Trainer", 16),
        ("ML", 6), ("PrimePw", 7), ("RnSty", 5), ("Spd8", 4),
        ("BSpdL", 5), ("BSpdD", 5), ("PedDirt", 7), ("PedDist", 7),
        ("DSL", 4), ("Sire", 18),
    ]
    print(" ".join(name.ljust(w) for name, w in cols))
    print(" ".join("-" * w for _, w in cols))

    for h in horses:
        row = [
            (h["program_num"] or str(h["post"]) or "?", 3),
            (h["horse_name"][:22], 22),
            (h["jockey"][:16], 16),
            (h["trainer"][:16], 16),
            (fmt(h["ml_odds"]), 6),
            (fmt(h["prime_power"]), 7),
            (f"{h['run_style'] or '-'}{h['quirin_speed_pts'] or ''}", 5),
            (fmt(h["speed_par"]), 4),
            (fmt(h["best_speed_life"]), 5),
            (fmt(h["best_speed_distance"]), 5),
            (fmt(h["ped_dirt"]), 7),
            (fmt(h["ped_distance"]), 7),
            (fmt(h["days_since_last"]), 4),
            (h["sire"][:18], 18),
        ]
        print(" ".join(str(v).ljust(w) for v, w in row))

    # Pace map summary
    print()
    print("=== Run Style Summary ===")
    style_counts = {}
    for h in horses:
        if h["entry_flag"] == "S":
            continue
        s = h["run_style"] or "?"
        style_counts[s] = style_counts.get(s, 0) + 1
    for s, c in sorted(style_counts.items()):
        print(f"  {s}: {c}")

    # Top 3 by Prime Power
    print()
    print("=== Top by Prime Power ===")
    by_pp = sorted(
        [h for h in horses if h["entry_flag"] != "S" and h["prime_power"]],
        key=lambda h: -h["prime_power"],
    )
    for h in by_pp[:6]:
        print(f"  {h['program_num'] or h['post']:>3}  {h['horse_name']:25}  "
              f"PP={h['prime_power']:5.1f}  ML={h['ml_odds']}  "
              f"BestLife={h['best_speed_life']}  RunStyle={h['run_style']}{h['quirin_speed_pts']}")


if __name__ == "__main__":
    main()
