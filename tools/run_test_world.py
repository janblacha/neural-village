# usage: runcfg.py SEED YEARS OUTDIR [K=V ...]
import os, sys, json
os.environ.setdefault("VILLAGE_THREADS", "1")   # one core each, so many test worlds can run side by side
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from village import config as cfg
from village.world import Village
seed, years, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
for kv in sys.argv[4:]:
    k, val = kv.split("=", 1); setattr(cfg, k, eval(val))
v = Village(cfg, seed=seed)
while v.tick < years * cfg.TICKS_PER_YEAR:
    v.step()
    if v.tick % cfg.TICKS_PER_YEAR == 0:
        y = v.year_log[-1]
        print(y["year"], y["alive_now"], y["starved_adult"], y["starved_child"], flush=True)
        if y["alive_now"] == 0: break
os.makedirs(out, exist_ok=True)
json.dump(dict(seed=seed, years=years, ticks_per_year=cfg.TICKS_PER_YEAR, people=v.people,
               year_log=v.year_log, early_log=v.early_log), open(f"{out}/run_seed{seed}.json", "w", encoding="utf-8"),
          default=lambda o: o.item() if hasattr(o, "item") else str(o))
