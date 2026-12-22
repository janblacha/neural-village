"""
Run the village simulation and write a report.

    python run_simulation.py                       # default run (see village/config.py)
    python run_simulation.py --years 80 --seed 3   # a different, shorter world
    python run_simulation.py --seed 1 --resume     # carry on with saved world 1 for another 100 years
    python run_simulation.py --open                # open the report when done

The whole world (bodies, brains, memories) is saved every 10 years and at the end,
as results/world_seed<N>.sav, so a run can be continued later with --resume.
"""
import argparse
import json
import os
import time
import webbrowser

from village import config as cfg
from village import fast
from village.world import Village

SAVE_EVERY_YEARS = 10


def main():
    ap = argparse.ArgumentParser(description="Neural village simulation")
    ap.add_argument("--years", type=int, default=cfg.YEARS,
                    help="how many years to simulate (with --resume: how many more years)")
    ap.add_argument("--seed", type=int, default=1, help="random seed: each seed is a different world")
    ap.add_argument("--resume", action="store_true",
                    help="carry on with the saved world for this seed instead of starting a new one")
    ap.add_argument("--out", default="results", help="folder for the report and saved world")
    ap.add_argument("--no-report", action="store_true")
    ap.add_argument("--open", action="store_true", help="open the report in the browser when done")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    save_path = os.path.join(args.out, f"world_seed{args.seed}.sav")
    if args.resume:
        if not os.path.exists(save_path):
            print(f"There is no saved world for seed {args.seed} (looked for {save_path}).")
            print("Run it once without --resume first.")
            return
        try:
            v = Village.load(save_path, cfg)
        except ValueError as e:
            print(f"Can't continue world {args.seed}: {e}.")
            print("Start a new world instead by running without --resume.")
            return
        print(f"Continuing world {args.seed} from year {len(v.year_log)} for {args.years} more years.")
        if not v.alive.any():
            print("Everyone in this world has already died; there is nothing to continue.")
            return
    else:
        v = Village(cfg, seed=args.seed)
        print(f"Simulating {args.years} years of village life (seed {args.seed}).")
        print("Every villager starts with a random brain.")
    from village.live import row_from_year_log, write_live_page
    live_path = os.path.join(args.out, f"live_seed{v.seed}.html")
    rows = [row_from_year_log(y) for y in v.year_log]
    years_total = len(v.year_log) + args.years
    write_live_page(live_path, v.seed, years_total, rows)
    print(f"Live progress page: {os.path.abspath(live_path)}")
    if args.open:
        webbrowser.open("file:///" + os.path.abspath(live_path).replace("\\", "/"))
    print(fast.describe())
    print("Progress, one line per year:\n")

    t0 = time.time()
    start_tick = v.tick
    total = start_tick + args.years * cfg.TICKS_PER_YEAR
    while v.tick < total:
        v.step()
        if v.tick % cfg.TICKS_PER_YEAR == 0:
            y = v.year_log[-1]
            el = time.time() - t0
            done = (v.tick - start_tick) / cfg.TICKS_PER_YEAR
            left = el / done * (args.years - done)
            starved = y["starved_child"] + y["starved_adult"]
            print(f"year {y['year']:3d}: {y['alive_now']:3d} alive ({y['children']:4.1f} children) | "
                  f"{y['births']} born, {y['came_of_age']} grew up, {starved} starved, "
                  f"{y['old_age']} died of old age or illness | avg adult hunger {100 * y['adult_hunger']:3.0f}% "
                  f"| {el / 60:5.1f} min, ~{left / 60:.0f} min left", flush=True)
            rows.append(row_from_year_log(y))
            write_live_page(live_path, v.seed, years_total, rows, el, left)
            if y["alive_now"] == 0:
                print("The village has died out.")
                break
            if y["year"] % SAVE_EVERY_YEARS == 0:
                v.save(save_path)

    v.save(save_path)
    with open(os.path.join(args.out, f"run_seed{v.seed}.json"), "w", encoding="utf-8") as f:
        json.dump(dict(seed=v.seed, years=len(v.year_log), ticks_per_year=cfg.TICKS_PER_YEAR,
                       people=v.people, year_log=v.year_log, early_log=v.early_log), f,
                  default=lambda o: o.item() if hasattr(o, "item") else str(o))
    print(f"\nWorld saved to {os.path.abspath(save_path)} (continue it with --seed {v.seed} --resume)")
    report_name = None
    if not args.no_report:
        from village.report import write_report
        path = os.path.abspath(write_report(v, cfg, args.out))
        report_name = os.path.basename(path)
        print(f"Report written to {path}")
    write_live_page(live_path, v.seed, years_total, rows, time.time() - t0, finished=True,
                    report_name=report_name,
                    note="The village has died out." if not v.alive.any() else "")
    if not args.no_report:
        if args.open:
            webbrowser.open("file:///" + path.replace("\\", "/"))


if __name__ == "__main__":
    main()
