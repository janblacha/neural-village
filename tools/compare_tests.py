"""Compare batches of test worlds (v0.03 and later). Give it one or more folders of runs."""
import os
import json, sys, glob
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from village import config as cfg
from village.world import offer_table, describe_offer, CONTEXTS, REACTIONS, N_ACT
from village.report import trade_type
SP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results", "tests v0.03 (30 years)")
def offers_of(n):
    """The list of possible offers in a run: runs without gold have fewer."""
    return next(t for t in (offer_table(cfg, gold=True), offer_table(cfg, gold=False)) if len(t) == n)
for tag in sys.argv[1:]:
    files = sorted(glob.glob(f"{tag if os.path.isdir(tag) else os.path.join(SP, tag)}/run_seed*.json"))
    T = dict(alive=0, born=0, grew=0, sa=0, sc=0, famines=0, garden=0.0, food=0.0, meat=0.0, spoiled=0.0,
             trades=0, offers=0, fam=0, pyears=0.0, said=0.0, fdeath120=0, oldest=0)
    kinds = made = 0; per_world = []; extra = {}
    n_offers = next((len(y["trade_kinds"]) for f in files for y in json.load(open(f, encoding="utf-8"))["year_log"]
                     if "trade_kinds" in y), 49)
    offers = offers_of(n_offers); types = [trade_type(r) for r in offers]
    for f in files:
        d = json.load(open(f, encoding="utf-8")); Y = d["year_log"]; P = d["people"]
        T["alive"] += Y[-1]["alive_now"]
        T["born"] += sum(1 for p in P if p["gen"] > 0)
        T["grew"] += sum(1 for p in P if p["gen"] > 0 and p["reached_adulthood"])
        T["sa"] += sum(y["starved_adult"] for y in Y); T["sc"] += sum(y["starved_child"] for y in Y)
        T["famines"] += sum(1 for y in Y if y["starved_adult"] + y["starved_child"] >= 5)
        T["fdeath120"] += sum(1 for p in P if p["gen"] == 0 and p["died"] is not None and p["died"] < 120 * 8)
        for y in Y:
            T["garden"] += y.get("harvested", 0); T["food"] += y["berries"] + y["meat"] + y.get("harvested", 0)
            T["meat"] += y["meat"]; T["spoiled"] += y.get("meat_spoiled", 0)
            T["trades"] += y.get("trades", 0); T["offers"] += y.get("offers", 0); T["fam"] += y.get("trade_family", 0)
            T["pyears"] += y["population"]
            if "sounds" in y:
                T["said"] += np.sum(y["sounds"])
                kinds = kinds + np.array(y["trade_kinds"], float); made = made + np.array(y["offers_made"], float)
            if "granary_in" in y:
                for k, x in (("in", sum(y["granary_in"])), ("out", sum(y["granary_out"])), ("level", sum(y["granary_level"])),
                             ("years", 1), ("mined", y["gold_mined"]), ("mine", y["where"][3]), ("where", sum(y["where"]))):
                    extra[k] = extra.get(k, 0) + x
        late = Y[-10:]
        if "granary_in" in late[-1]:
            for k, x in (("mine_late", sum(y["where"][3] for y in late)), ("where_late", sum(sum(y["where"]) for y in late))):
                extra[k] = extra.get(k, 0) + x
            grown = [p for p in P if p["gen"] > 0 and p["reached_adulthood"]]
            extra["grown"] = extra.get("grown", 0) + len(grown)
            extra["been"] = extra.get("been", 0) + sum(1 for p in grown if p["first_mine_visit"] is not None)
        per_world.append(Y[-1]["alive_now"])
    t = max(T["trades"], 1)
    by = {k: kinds[[i for i, x in enumerate(types) if x == k]].sum() / t for k in ("swap", "gift", "same", "gold")}
    print(f"{tag:12s} worlds {len(files)} alive {T['alive']} {per_world} born {T['born']} grew {T['grew']} "
          f"starved {T['sa']}+{T['sc']}={T['sa']+T['sc']} famine-yrs {T['famines']} founders dead by day 120: {T['fdeath120']} "
          f"| garden {T['garden']/T['food']:.0%} meat {T['meat']/T['food']:.0%} spoiled {T['spoiled']/max(T['meat'],1):.0%} "
          f"| trades/person/yr {T['trades']/T['pyears']:.1f} accepted {T['trades']/max(T['offers'],1):.1%} family {T['fam']/t:.0%} "
          f"swap {by['swap']:.0%} gift {by['gift']:.0%} same {by['same']:.0%} | sounds/person/day {T['said']/T['pyears']/cfg.DAYS_PER_YEAR:.1f}")
    if extra:
        days = T["pyears"] * cfg.DAYS_PER_YEAR
        gold = [i for i, x in enumerate(types) if x == "gold"]
        print(f"{'':12s} granary: put in {extra['in'] / days:.2f} and taken out {extra['out'] / days:.2f} meals/person/day, "
              f"holding {extra['level'] / extra['years']:.1f} | mine: {extra['mine'] / extra['where']:.1%} of time (last 10 years "
              f"{extra['mine_late'] / extra['where_late']:.1%}), {extra['mined'] / T['pyears']:.1f} gold/person/year, "
              f"{extra['been']} of {extra['grown']} villagers born there who grew up have been | gold for food: "
              f"{by['gold']:.0%} of trades, accepted {kinds[gold].sum() / max(made[gold].sum(), 1) if gold else 0:.1%}")
