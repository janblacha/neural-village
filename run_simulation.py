"""
Run the village simulation and write a report.

    python run_simulation.py                       # default run (see village/config.py)
    python run_simulation.py --years 80 --seed 3   # a different, shorter world
    python run_simulation.py --seed 1 --resume     # carry on with saved world 1 for another 100 years
    python run_simulation.py --open                # open the report when done
    python run_simulation.py --live                # start menu, run until stopped
    python run_simulation.py --minutes 60          # finish the year in progress at the deadline

The whole world (bodies, brains, memories) is saved every 10 years and at the end,
as results/world_seed<N>.sav, so a run can be continued later with --resume.
"""
import argparse
import json
import math
import os
import time
import webbrowser
from types import SimpleNamespace

from village import config
from village import fast
from village.prediction import PHASES, summary
from village.history import plan_archive
from village.world import Village

SAVE_EVERY_YEARS = 10


def run_years(v, years, deadline, record=None, view=None):
    """Check immediately before starting each year, including after any checkpoint I/O."""
    completed = 0
    while years is None or completed < years:
        if view and completed and view.stopping:
            return
        started = time.monotonic()
        if deadline is not None and started >= deadline:
            return
        for turn in range(v.TPY):
            if view:
                view.wait_for_turn(deadline)
                # The last year may have ended while paused or single-stepping.
                # Stop at that boundary if the next year hasn't taken a turn.
                if completed and turn == 0 and view.stopping:
                    return
            v.step()
            if record is not None:
                record()
            if view:
                view.publish(v, force=turn == v.TPY - 1)
        completed += 1
        yield v.year_log[-1], started
        if not v.alive.any():
            return


def main(argv=None, *, deadline=None):
    """Run one world. Batch callers can share a monotonic deadline across seeds."""
    ap = argparse.ArgumentParser(description="Neural village simulation")
    ap.add_argument("--years", type=int, help="maximum additional years (live menu runs have no limit)")
    ap.add_argument("--minutes", type=float, help="wall-clock minutes to start new years, finishing the current year")
    ap.add_argument("--seed", type=int, help="world seed (default: 1, next unused seed for new menu runs)")
    ap.add_argument("--phase", type=int, choices=range(len(PHASES)),
                    help=f"brain phase (new world default {config.BRAIN_PHASE}, saved phase on resume)")
    ap.add_argument("--resume", action="store_true",
                    help="carry on with the saved world for this seed instead of starting a new one")
    ap.add_argument("--out", help="output folder (default: results, or results/live with --live)")
    ap.add_argument("--live", action="store_true", help="open the Panda3D menu, or auto-start with --years or --minutes")
    ap.add_argument("--no-report", action="store_true")
    ap.add_argument("--open", action="store_true", help="open the report in the browser when done")
    args = ap.parse_args(argv)
    if args.out is None:
        args.out = os.path.join("results", "live") if args.live else "results"
    cfg = SimpleNamespace(**{k: v for k, v in vars(config).items() if k.isupper()})
    if args.phase is not None:
        cfg.BRAIN_PHASE = args.phase
    if args.minutes is not None and (not math.isfinite(args.minutes * 60) or args.minutes <= 0):
        ap.error("--minutes must be finite and positive")
    if args.years is not None and args.years <= 0:
        ap.error("--years must be positive")
    unlimited = args.minutes is None and args.years is None and deadline is None
    if unlimited and not args.live:
        args.years = cfg.YEARS

    os.makedirs(args.out, exist_ok=True)
    if args.seed is None:
        args.seed = 1
        if args.live and unlimited and not args.resume:
            while any(os.path.exists(os.path.join(args.out, name)) for name in
                      (f"world_seed{args.seed}.sav", f"live_seed{args.seed}.html",
                       f"plans_seed{args.seed}_from0.jsonl.gz")):
                args.seed += 1
    save_path = os.path.join(args.out, f"world_seed{args.seed}.sav")
    if args.resume:
        if not os.path.exists(save_path):
            print(f"There is no saved world for seed {args.seed} (looked for {save_path}).")
            print("Run it once without --resume first.")
            return
        try:
            v = Village.load(save_path, cfg, use_saved_phase=args.phase is None)
        except ValueError as e:
            print(f"Can't continue world {args.seed}: {e}.")
            print("Start a new world instead by running without --resume.")
            return
        print(f"Continuing world {args.seed} from year {len(v.year_log)}.")
        if not v.alive.any():
            print("Everyone in this world has already died; there is nothing to continue.")
            return
    else:
        v = Village(cfg, seed=args.seed)
        print(f"Simulating village life (seed {args.seed}).")
        print("Every villager starts with a random brain.")
    if args.live:
        from village.viewer import watch
        watch(v, lambda view: simulate(v, args, deadline, save_path, view), menu=unlimited)
    else:
        simulate(v, args, deadline, save_path)


def simulate(v, args, deadline, save_path, view=None):
    from village.live import row_from_year_log, write_live_page
    cfg = v.cfg
    live_path = os.path.join(args.out, f"live_seed{v.seed}.html")
    rows = [row_from_year_log(y) for y in v.year_log]
    years_total = len(rows) + args.years if args.years is not None else None
    t0 = time.monotonic()
    if args.minutes is not None:
        limit = t0 + args.minutes * 60
        deadline = min(deadline, limit) if deadline is not None else limit
    budget = max(0.0, deadline - t0) if deadline is not None else None
    if budget is not None:
        print(f"Time limit: {budget / 60:g} minutes. The current year will finish.")
    write_live_page(live_path, v.seed, years_total, rows, budget=budget)
    print(f"Live progress page: {os.path.abspath(live_path)}")
    if args.open:
        webbrowser.open("file:///" + os.path.abspath(live_path).replace("\\", "/"))
    print(fast.describe())
    print(f"Brain phase {cfg.BRAIN_PHASE} - {PHASES[cfg.BRAIN_PHASE]}")
    print("Progress, one line per year:\n")

    initial_year = len(rows)
    def recorded_years():
        with plan_archive(v, args.out) as record:
            yield from run_years(v, args.years, deadline, record, view)

    for y, started in recorded_years():
        el = time.monotonic() - t0
        done = y["year"] - initial_year
        left = max(0, budget - el) if budget is not None else float("inf")
        if args.years is not None:
            left = min(left, el / done * (args.years - done))
        estimate = f", ~{left / 60:.0f} min left" if math.isfinite(left) else ""
        starved = y["starved_child"] + y["starved_adult"]
        print(f"year {y['year']:3d}: {y['alive_now']:3d} alive | "
              f"{y['births']} born, {y['came_of_age']} grew up, {starved} starved, "
              f"{y['old_age']} died of old age or illness | adult hunger {y['adult_hunger']:.0%} | "
              f"{y['houses']} houses, {y['houses_built']} built, {y['repairs']} repairs, cold {y['cold']:.0%} | "
              f"started +{started-t0:.3f}s, finished +{el:.3f}s{estimate}", flush=True)
        rows.append(row_from_year_log(y))
        write_live_page(live_path, v.seed, years_total, rows, el, left if estimate else None, budget=budget)
        if (y["year"] % SAVE_EVERY_YEARS == 0 and left > 0 and y["alive_now"]
                and not (view and view.stopping)):
            v.save(save_path)

    if view:
        view.saving = True
        view.publish(v, force=True)
    elapsed = time.monotonic() - t0
    if len(rows) == initial_year:
        write_live_page(live_path, v.seed, years_total, rows, elapsed, finished=True,
                        note="Time limit reached before a year could start.", budget=budget)
        print("Time limit reached before a year could start. No files saved except the live page.")
        return
    note = ""
    if not v.alive.any():
        note = "The village has died out."
    elif budget is not None and elapsed >= budget:
        note = "Time limit reached. The last year finished safely."
    elif view and view.stopping:
        note = "Stopped at the end of the year."
    if note:
        print(note)

    v.save(save_path)
    with open(os.path.join(args.out, f"run_seed{v.seed}.json"), "w", encoding="utf-8") as f:
        json.dump(dict(seed=v.seed, years=len(v.year_log), ticks_per_year=cfg.TICKS_PER_YEAR,
                       brain_phase=cfg.BRAIN_PHASE, thinking=summary(v.year_log, v.TPY),
                       people=v.people, year_log=v.year_log, early_log=v.early_log, events=v.events), f,
                  default=lambda o: o.item() if hasattr(o, "item") else str(o))
    print(f"\nWorld saved to {os.path.abspath(save_path)} (continue it with --seed {v.seed} --resume)")
    print(f"Death histories written to {os.path.abspath(v.history.write(v, args.out))}")
    report_name = None
    if not args.no_report:
        from village.report import write_report
        path = os.path.abspath(write_report(v, cfg, args.out))
        report_name = os.path.basename(path)
        print(f"Report written to {path}")
    write_live_page(live_path, v.seed, years_total, rows, elapsed, finished=True,
                    report_name=report_name, note=note, budget=budget)
    if not args.no_report:
        if args.open:
            webbrowser.open("file:///" + path.replace("\\", "/"))


if __name__ == "__main__":
    main()
