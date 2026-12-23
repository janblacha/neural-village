"""Trade preferences and sound patterns across a batch of worlds, v0.03 or later (last 20 years of each)."""
import os
import json, sys, glob, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from village import config as cfg
from village.world import offer_table, describe_offer, CONTEXTS, REACTIONS, N_ACT
SP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results", "tests v0.03 (30 years)")
tag = sys.argv[1]
files = sorted(glob.glob(f"{tag if os.path.isdir(tag) else os.path.join(SP, tag)}/run_seed*.json"))
n_offers = len(json.load(open(files[0], encoding="utf-8"))["year_log"][0]["trade_kinds"])
offers = next(t for t in (offer_table(cfg, gold=True), offer_table(cfg, gold=False)) if len(t) == n_offers)
SN = cfg.SOUND_NAMES
made = np.zeros(len(offers)); done = np.zeros(len(offers)); made_late = np.zeros(len(offers)); done_late = np.zeros(len(offers))
for f in files:
    d = json.load(open(f, encoding="utf-8")); Y = d["year_log"]; P = d["people"]
    for y in Y:
        made += y["offers_made"]; done += y["trade_kinds"]
    for y in Y[-10:]:
        made_late += y["offers_made"]; done_late += y["trade_kinds"]
    rec = Y[-20:]
    snd = np.sum([y["sounds"] for y in rec], 0); sctx = np.sum([y["speak_ctx"] for y in rec], 0)
    lis = np.sum([y["listen"] for y in rec], 0); lb = np.sum([y["listen_base"] for y in rec], 0)
    cb = np.sum([y["ctx_base"] for y in rec], 0) / max(sum(y["ctx_base_n"] for y in rec), 1)
    out = []
    for j in range(cfg.N_SOUNDS):
        n = snd[j].sum()
        r = (sctx[j] / n) / np.maximum(cb, 1e-9)
        top = sorted(((r[c], CONTEXTS[c]) for c in range(len(CONTEXTS)) if c not in (1, 2, 3)), reverse=True)[:2]
        n_loc = lis[j][:, :-2].sum(1); bn = lb[:, :-2].sum(1)
        exp = sum(n_loc[l] * lb[l] / bn[l] for l in range(len(bn)) if bn[l] > 0); ob = lis[j].sum(0)
        rr = sorted(((ob[k] / exp[k], REACTIONS[k]) for k in range(len(REACTIONS)) if exp[k] > 0 and ob[k] >= 30), reverse=True)[:2]
        out.append(f"{SN[j]}: {n/1000:.0f}k aud {np.round(snd[j]/n, 2).tolist()} ctx " + ", ".join(f"{c} x{v:.2f}" for v, c in top)
                   + " | react " + ", ".join(f"{c} x{v:.2f}" for v, c in rr))
    # per-person favourite-sound share and how concentrated individuals are
    shares = [max(p["sounds"]) / sum(p["sounds"]) for p in P if sum(p.get("sounds", [])) >= 200]
    print(f"seed {d['seed']}: personal favourite share median {np.median(shares):.0%} (25% = no preference)")
    for o in out: print("   ", o)
print("\nAcceptance by deal (whole run; last 10 years):")
rows = sorted(range(1, len(offers)), key=lambda k: -done[k])
for k in rows[:16]:
    print(f"  {describe_offer(offers[k]):24s} offered {made[k]:8.0f} happened {done[k]:7.0f} ({done[k]/max(made[k],1):5.1%})"
          f"   last 10y {done_late[k]/max(made_late[k],1):5.1%}")
# acceptance grouped by whether the acceptor gains or loses meals overall
gain = offers[:, 0] + offers[:, 1] - offers[:, 3] - offers[:, 4]   # meals the acceptor ends up with, net
for lab, sel in [("acceptor gains food", gain > 0), ("even", (gain == 0) & (np.arange(len(offers)) > 0)), ("acceptor loses food", gain < 0)]:
    print(f"  {lab:22s} accepted {done[sel].sum()/max(made[sel].sum(),1):.1%} (last 10y {done_late[sel].sum()/max(made_late[sel].sum(),1):.1%})")
