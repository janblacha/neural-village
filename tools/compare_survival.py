"""Compare saved villages over identical seeds and a common year horizon.

python tools/compare_survival.py --baseline results/old --candidate results/new --years 25
"""
import argparse
import json
from pathlib import Path


def read_runs(folders):
    """Multiple folders allow earlier runs to supply some of the seeds."""
    data = {}
    for folder in folders:
        paths = sorted(Path(folder).glob("run_seed*.json"))
        if not paths:
            raise ValueError(f"No run_seed*.json in {folder}")
        for path in paths:
            run = json.loads(path.read_text(encoding="utf-8"))
            seed = run["seed"]
            if seed in data:
                raise ValueError(f"Duplicate seed {seed} in the same group")
            data[seed] = run
    return data


def window(run, years):
    """Keep deaths on the books even when the village dies out before the cutoff."""
    rows = run["year_log"][:years]
    if not rows or any(row["year"] != i for i, row in enumerate(rows, 1)):
        raise ValueError(f"Seed {run['seed']} has an incomplete year log")
    if len(rows) < years and rows[-1]["alive_now"]:
        raise ValueError(f"Seed {run['seed']} is still alive at year {len(rows)}. "
                         f"Complete the run or use a shorter horizon than {years} years.")
    if any(not row["alive_now"] for row in rows[:-1]):
        raise ValueError(f"Seed {run['seed']} contains years after extinction")
    return rows


def totals(worlds, ticks_per_year):
    """Pool events and exposure before computing rates, never average rates."""
    rows = [y for world in worlds for y in world]
    counts = {key: sum(y[key] for y in rows) for key in
              ("births", "came_of_age", "starved_child", "starved_adult", "old_age",
               "famished", "famished_with_food")}
    counts.update({key: sum(y["thinking"][key] for y in rows) for key in
                   ("decisions", "eat_available", "eat_skipped", "loop_turns",
                    "food_trips", "trip_gain", "exposure_ticks")})
    counts.update(alive=sum(w[-1]["alive_now"] for w in worlds),
                  extinct=sum(w[-1]["alive_now"] == 0 for w in worlds),
                  starved=counts["starved_child"] + counts["starved_adult"],
                  person_years=counts["exposure_ticks"] / ticks_per_year)

    def ratio(a, b, scale=1):
        return scale * counts[a] / counts[b] if counts[b] else None

    counts.update(starvation_per_1000=ratio("starved", "person_years", 1000),
                  severe_per_1000=ratio("famished", "decisions", 1000),
                  skipped_share=ratio("eat_skipped", "eat_available"),
                  loop_share=ratio("loop_turns", "decisions"),
                  meals_per_trip=ratio("trip_gain", "food_trips"))
    return counts


def compare(baseline, candidate, years, seeds=None):
    if years < 1:
        raise ValueError("Choose a positive number of years")
    if seeds is None and baseline.keys() != candidate.keys():
        raise ValueError("Seed sets differ. Select matched seeds explicitly with --seeds.")
    seeds = sorted(baseline if seeds is None else seeds)
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("Choose one or more distinct seeds")
    if set(seeds) - (baseline.keys() & candidate.keys()):
        raise ValueError("Each requested seed needs a run in both groups")
    calendars = {g[s]["ticks_per_year"] for g in (baseline, candidate) for s in seeds}
    if len(calendars) != 1:
        raise ValueError("Runs use different numbers of ticks per year")
    tpy = calendars.pop()
    result = dict(years=years, seeds=seeds, ticks_per_year=tpy, pairs=[])
    for label, group in (("baseline", baseline), ("candidate", candidate)):
        phases = {group[s]["brain_phase"] for s in seeds}
        if len(phases) != 1:
            raise ValueError(f"Mixed brain phases in {label}")
        worlds = [window(group[s], years) for s in seeds]
        result[label] = dict(phase=phases.pop(), **totals(worlds, tpy))
        for i, rows in enumerate(worlds):
            if label == "baseline":
                result["pairs"].append({"seed": seeds[i]})
            result["pairs"][i][label] = totals([rows], tpy)
    return result


def timeline(baseline, candidate, years, seeds):
    """Keep only displayed values. The interactive view uses the same pooled rates."""
    for year in range(1, years + 1):
        data = compare(baseline, candidate, year, seeds)
        pairs = [[p["seed"], p["baseline"]["alive"], p["candidate"]["alive"],
                  p["baseline"]["starved"], p["candidate"]["starved"]] for p in data["pairs"]]
        yield dict(year=year, baseline=data["baseline"], candidate=data["candidate"], pairs=pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", nargs="+", required=True, type=Path)
    parser.add_argument("--candidate", nargs="+", required=True, type=Path)
    parser.add_argument("--years", type=int, required=True)
    parser.add_argument("--seeds", type=int, nargs="+")
    parser.add_argument("--json", type=Path, help="save totals and per-seed figures")
    parser.add_argument("--html", type=Path, help="write a standalone interactive year-by-year report")
    args = parser.parse_args()
    try:
        before, after = read_runs(args.baseline), read_runs(args.candidate)
        result = compare(before, after, args.years, args.seeds)
    except (ValueError, KeyError) as exc:
        parser.error(str(exc))
    print(f"Through year {args.years} (baseline → candidate)")
    for pair in result["pairs"]:
        a, b = pair["baseline"], pair["candidate"]
        print(f"Seed {pair['seed']:>4}   alive {a['alive']:>3} → {b['alive']:>3}   "
              f"starved {a['starved']:>3} → {b['starved']:>3}")
    print(f"{'All matched seeds':<40} {'Baseline':>13} {'Candidate':>13}")
    for label, field, fmt in (
        ("Brain phase", "phase", "d"), ("Villages extinct", "extinct", "d"),
        ("Population at horizon", "alive", ",d"), ("Births", "births", ",d"),
        ("Reached adulthood", "came_of_age", ",d"), ("Child starvation", "starved_child", ",d"),
        ("Adult starvation", "starved_adult", ",d"), ("Other deaths", "old_age", ",d"),
        ("Person-years", "person_years", ",.1f"), ("Starved per 1,000 person-years", "starvation_per_1000", ".2f"),
        ("Severe hunger per 1,000 decisions", "severe_per_1000", ".2f"),
        ("Skipped eating when available", "skipped_share", ".2%"),
        ("Repeated travel", "loop_share", ".2%"), ("Meals per food trip", "meals_per_trip", ".2f")):
        values = [result[group][field] for group in ("baseline", "candidate")]
        print(f"{label:<40}", *(format(v, fmt).rjust(13) if v is not None else "—".rjust(13) for v in values))
    if args.json:
        args.json.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    if args.html:
        from survival_view import report
        args.html.write_text(report(list(timeline(before, after, args.years, args.seeds))), encoding="utf-8")


if __name__ == "__main__":
    main()
