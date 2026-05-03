#!/usr/bin/env python3
"""Parse BRIS Single PP DRF file into structured horse records.

DRF format: CSV (comma-delimited, double-quote-encapsulated text), 1435 fields per row.
Each row = one horse entered in a race.
"""
from __future__ import annotations
import csv
import json
import sys
from pathlib import Path
from typing import Any


def _f(row: list[str], idx_1based: int) -> str:
    """1-indexed access matching BRIS spec."""
    i = idx_1based - 1
    if 0 <= i < len(row):
        return row[i].strip()
    return ""


def _i(row: list[str], idx: int) -> int | None:
    v = _f(row, idx)
    if v == "":
        return None
    try:
        return int(v)
    except ValueError:
        try:
            return int(float(v))
        except ValueError:
            return None


def _flt(row: list[str], idx: int) -> float | None:
    v = _f(row, idx)
    if v == "":
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _slice_floats(row: list[str], start: int, end: int) -> list[float | None]:
    """Inclusive 1-indexed slice — for repeated-10x fields like 256-265."""
    return [_flt(row, i) for i in range(start, end + 1)]


def _slice_ints(row: list[str], start: int, end: int) -> list[int | None]:
    return [_i(row, i) for i in range(start, end + 1)]


def _slice_strs(row: list[str], start: int, end: int) -> list[str]:
    return [_f(row, i) for i in range(start, end + 1)]


def parse_horse(row: list[str]) -> dict[str, Any]:
    """Map a 1435-field DRF row to a structured dict per BRIS spec."""
    # Today's race
    rec: dict[str, Any] = {
        "track": _f(row, 1),
        "date": _f(row, 2),
        "race_num": _i(row, 3),
        "post": _i(row, 4),
        "entry_flag": _f(row, 5),  # S=scratched
        "distance_yards": _i(row, 6),
        "surface": _f(row, 7),
        "race_type": _f(row, 9),
        "age_sex_rest": _f(row, 10),
        "race_class": _f(row, 11),
        "purse": _i(row, 12),
        "claim_price": _i(row, 13),
        "track_record": _flt(row, 15),
        "race_conditions": _f(row, 16),
        "wager_types_str": _f(row, 16),
        # Trainer/Jockey/Owner
        "trainer": _f(row, 28),
        "trainer_meet_sts": _i(row, 29),
        "trainer_meet_wins": _i(row, 30),
        "jockey": _f(row, 33),
        "jockey_meet_sts": _i(row, 35),
        "jockey_meet_wins": _i(row, 36),
        "owner": _f(row, 39),
        "silks": _f(row, 40),
        "mto_ae": _f(row, 41),  # M=MTO, A=AE
        "program_num": _f(row, 43),
        "ml_odds": _flt(row, 44),
        # Horse identity
        "horse_name": _f(row, 45),
        "year_of_birth": _i(row, 46),
        "foaling_month": _i(row, 47),
        "sex": _f(row, 49),
        "color": _f(row, 50),
        "weight": _i(row, 51),
        "sire": _f(row, 52),
        "sires_sire": _f(row, 53),
        "dam": _f(row, 54),
        "dams_sire": _f(row, 55),
        "breeder": _f(row, 56),
        "bred_state": _f(row, 57),
        "program_post": _f(row, 58),
        # Today's medication / equipment
        "medication": _i(row, 62),  # 0=None,1=L,2=B,3=B+L,4=1stL,5=B+1stL
        "equipment_change": _i(row, 64),  # 0/1=BlnkrOn/2=BlnkrOff
        # Lifetime records
        "lt_dist": {
            "starts": _i(row, 65), "wins": _i(row, 66),
            "places": _i(row, 67), "shows": _i(row, 68),
            "earnings": _i(row, 69),
        },
        "lt_track": {
            "starts": _i(row, 70), "wins": _i(row, 71),
            "places": _i(row, 72), "shows": _i(row, 73),
            "earnings": _i(row, 74),
        },
        "lt_turf": {
            "starts": _i(row, 75), "wins": _i(row, 76),
            "places": _i(row, 77), "shows": _i(row, 78),
            "earnings": _i(row, 79),
        },
        "lt_wet": {
            "starts": _i(row, 80), "wins": _i(row, 81),
            "places": _i(row, 82), "shows": _i(row, 83),
            "earnings": _i(row, 84),
        },
        "current_year": {
            "year": _i(row, 85), "starts": _i(row, 86),
            "wins": _i(row, 87), "places": _i(row, 88),
            "shows": _i(row, 89), "earnings": _i(row, 90),
        },
        "previous_year": {
            "year": _i(row, 91), "starts": _i(row, 92),
            "wins": _i(row, 93), "places": _i(row, 94),
            "shows": _i(row, 95), "earnings": _i(row, 96),
        },
        "lifetime": {
            "starts": _i(row, 97), "wins": _i(row, 98),
            "places": _i(row, 99), "shows": _i(row, 100),
            "earnings": _i(row, 101),
        },
        # Pace & class signals
        "run_style": _f(row, 210),  # E/EP/P/S
        "quirin_speed_pts": _i(row, 211),
        "pace_par_2f": _i(row, 214),
        "pace_par_4f": _i(row, 215),
        "pace_par_6f": _i(row, 216),
        "speed_par": _i(row, 217),
        "late_pace_par": _i(row, 218),
        "tj_combo_365_starts": _i(row, 219),
        "tj_combo_365_wins": _i(row, 220),
        "tj_combo_365_roi": _flt(row, 223),
        "days_since_last": _i(row, 224),
        # AW lifetime
        "lt_aw": {
            "starts": _i(row, 231), "wins": _i(row, 232),
            "places": _i(row, 233), "shows": _i(row, 234),
            "earnings": _i(row, 235), "best_speed": _i(row, 236),
        },
        # Prime Power
        "prime_power": _flt(row, 251),
        # Sire/pedigree extras
        "sire_stud_fee": _i(row, 1177),
        "best_speed_fast": _i(row, 1178),
        "best_speed_turf": _i(row, 1179),
        "best_speed_off": _i(row, 1180),
        "best_speed_distance": _i(row, 1181),
        "auction_price": _i(row, 1222),
        "auction_where": _f(row, 1223),
        "ped_dirt": _f(row, 1264),
        "ped_mud": _f(row, 1265),
        "ped_turf": _f(row, 1266),
        "ped_distance": _f(row, 1267),
        "best_speed_life": _i(row, 1328),
        "best_speed_yr1": _i(row, 1329),
        "best_speed_yr2": _i(row, 1330),
        "best_speed_today_track": _i(row, 1331),
        # Trainer current/prev year
        "trainer_yr": {
            "starts": _i(row, 1147), "wins": _i(row, 1148),
            "places": _i(row, 1149), "shows": _i(row, 1150),
            "roi": _flt(row, 1151),
        },
        "trainer_pyr": {
            "starts": _i(row, 1152), "wins": _i(row, 1153),
            "places": _i(row, 1154), "shows": _i(row, 1155),
            "roi": _flt(row, 1156),
        },
        "jockey_yr": {
            "starts": _i(row, 1157), "wins": _i(row, 1158),
            "places": _i(row, 1159), "shows": _i(row, 1160),
            "roi": _flt(row, 1161),
        },
        "jockey_pyr": {
            "starts": _i(row, 1162), "wins": _i(row, 1163),
            "places": _i(row, 1164), "shows": _i(row, 1165),
            "roi": _flt(row, 1166),
        },
    }

    # Workouts: 12 each, fields 102-209
    workouts = []
    for k in range(12):
        wo = {
            "date": _f(row, 102 + k),
            "time": _flt(row, 114 + k),  # negative = bullet
            "track": _f(row, 126 + k),
            "distance_yds": _i(row, 138 + k),
            "track_cond": _f(row, 150 + k),
            "description": _f(row, 162 + k),
            "main_inner": _f(row, 174 + k),
            "num_works_at_dist": _i(row, 186 + k),
            "rank": _i(row, 198 + k),
        }
        if wo["date"]:
            workouts.append(wo)
    rec["workouts"] = workouts

    # Past performances: 10 each, columnar across many field-ranges
    pps = []
    for k in range(10):
        pp = {
            "date": _f(row, 256 + k),
            "days_since_prev": _i(row, 266 + k),
            "track": _f(row, 276 + k),
            "bris_track_code": _f(row, 286 + k),
            "race_num": _i(row, 296 + k),
            "track_cond": _f(row, 306 + k),
            "distance_yds": _i(row, 316 + k),
            "surface": _f(row, 326 + k),
            "chute": _f(row, 336 + k),
            "entrants": _i(row, 346 + k),
            "post": _i(row, 356 + k),
            "equipment": _f(row, 366 + k),
            "race_name": _f(row, 376 + k),
            "medication": _i(row, 386 + k),
            "trip_comment": _f(row, 396 + k),
            "winner": _f(row, 406 + k),
            "second": _f(row, 416 + k),
            "third": _f(row, 426 + k),
            "winner_wt": _i(row, 436 + k),
            "second_wt": _i(row, 446 + k),
            "third_wt": _i(row, 456 + k),
            "winner_margin": _flt(row, 466 + k),
            "second_margin": _flt(row, 476 + k),
            "third_margin": _flt(row, 486 + k),
            "extra_comment": _f(row, 496 + k),
            "weight": _i(row, 506 + k),
            "odds": _flt(row, 516 + k),
            "entry_flag": _f(row, 526 + k),
            "race_class": _f(row, 536 + k),
            "claim_price": _i(row, 546 + k),
            "purse": _i(row, 556 + k),
            "start_call_pos": _f(row, 566 + k),
            "first_call_pos": _f(row, 576 + k),
            "second_call_pos": _f(row, 586 + k),
            "gate_call_pos": _f(row, 596 + k),
            "stretch_pos": _f(row, 606 + k),
            "finish_pos": _f(row, 616 + k),
            "money_pos": _f(row, 626 + k),
            "start_btnlngths_ldr": _flt(row, 636 + k),
            "start_btnlngths": _flt(row, 646 + k),
            "first_btnlngths_ldr": _flt(row, 656 + k),
            "first_btnlngths": _flt(row, 666 + k),
            "second_btnlngths_ldr": _flt(row, 676 + k),
            "second_btnlngths": _flt(row, 686 + k),
            "race_shape_1c": _i(row, 696 + k),
            "stretch_btnlngths_ldr": _flt(row, 716 + k),
            "stretch_btnlngths": _flt(row, 726 + k),
            "finish_btnlngths_wnr": _flt(row, 736 + k),
            "finish_btnlngths": _flt(row, 746 + k),
            "race_shape_2c": _i(row, 756 + k),
            "pace_2f": _i(row, 766 + k),
            "pace_4f": _i(row, 776 + k),
            "pace_6f": _i(row, 786 + k),  # E2
            "pace_8f": _i(row, 796 + k),
            "pace_10f": _i(row, 806 + k),
            "late_pace": _i(row, 816 + k),
            "speed_rating": _i(row, 846 + k),
            "speed_rating_eqb": _i(row, 856 + k),
            "track_variant": _i(row, 866 + k),
            "frac_2f": _flt(row, 876 + k),
            "frac_3f": _flt(row, 886 + k),
            "frac_4f": _flt(row, 896 + k),
            "frac_5f": _flt(row, 906 + k),
            "frac_6f": _flt(row, 916 + k),
            "frac_7f": _flt(row, 926 + k),
            "frac_8f": _flt(row, 936 + k),
            "frac_10f": _flt(row, 946 + k),
            "frac_12f": _flt(row, 956 + k),
            "frac_14f": _flt(row, 966 + k),
            "frac_16f": _flt(row, 976 + k),
            "final_time": _flt(row, 1036 + k),
            "claimed": _f(row, 1046 + k),
            "trainer": _f(row, 1056 + k),
            "jockey": _f(row, 1066 + k),
            "race_type": _f(row, 1086 + k),
            "favorite": _i(row, 1126 + k),
            "front_bandages": _i(row, 1136 + k),
            "speed_par_class": _i(row, 1167 + k),
            "extended_comment": _f(row, 1383 + k),
        }
        if pp["date"]:
            pps.append(pp)
    rec["past_performances"] = pps

    return rec


def parse_drf(path: Path) -> list[dict[str, Any]]:
    horses = []
    with path.open(newline="", encoding="latin-1") as fh:
        reader = csv.reader(fh, quotechar='"', skipinitialspace=False)
        for row in reader:
            if not row or not row[0].strip():
                continue
            horses.append(parse_horse(row))
    return horses


def main():
    if len(sys.argv) < 2:
        print("Usage: bris_parse.py <DRF file> [<output JSON>]", file=sys.stderr)
        sys.exit(1)
    src = Path(sys.argv[1])
    horses = parse_drf(src)
    out_path = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".json")
    with out_path.open("w") as fh:
        json.dump(horses, fh, indent=2, default=str)
    print(f"parsed {len(horses)} horses → {out_path}")


if __name__ == "__main__":
    main()
