import os, sys, time, numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from village import config as cfg
for kv in sys.argv[2:]:
    k, val = kv.split("=", 1); setattr(cfg, k, eval(val))
from village.world import *
seed = int(sys.argv[1])
v = Village(cfg, seed=seed)
t = time.time()
for i in range(8 * 120):
    v.step()
dead = [(p["name"], round(p["died"] / 8)) for p in v.people if p["died"] is not None]
print(f"seed {seed}: 120 days {time.time()-t:.0f}s alive {v.alive.sum()} dead {dead} hunger {v.hunger()[v.alive].mean():.2f}")
