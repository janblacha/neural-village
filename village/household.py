"""Kinship, household membership and estates. Nobody's actions are chosen here."""
import numpy as np


def relatives(v, pid):
    """Shortest parent/child distance through three links, including dead ancestors."""
    distance = {pid: 0}
    frontier = [pid]
    for level in range(1, 4):
        following = []
        for i in frontier:
            p = v.people[i]
            for other in (p["mother"], p["father"], *p["children"]):
                if other >= 0 and other not in distance:
                    distance[other] = level
                    following.append(other)
        frontier = following
    return distance


def assign_guardians(v):
    if not v.cfg.GUARDIANSHIP:
        return
    minor = v.age < v.cfg.ADULT_AGE * v.TPY
    alone = v.alive & minor & (v.mother < 0) & (v.father < 0) & (v.guardian < 0)
    if not alone.any():
        return
    adults = np.flatnonzero(v.alive & ~minor)
    if not len(adults):
        return
    load = v.dependents().sum(1)
    for child in np.flatnonzero(alone):
        pid = int(v.pid[child])
        kin = relatives(v, pid)
        # A step-parent has a household tie even in the absence of shared ancestry.
        family = v.people[pid]
        step = family["step_parents"]
        def rank(s):
            i = int(v.pid[s])
            return (0 if i in step else kin.get(i, 4), load[s], v.loc[s] != v.loc[child], i)

        guardian = min(adults, key=rank)
        gid = int(v.pid[guardian])
        v.guardian[child] = guardian
        load[guardian] += 1
        family["guardians"].append(gid)
        v.people[gid]["wards"].append(pid)
        v.events.append(dict(tick=v.tick, kind="guardian", child=pid, guardian=gid))
        v.stats["placements"] += 1


def inherit(v, s, survivors):
    """Transfer finite goods once, respecting carrying, material and plot limits."""
    if not v.cfg.INHERITANCE:
        return
    cfg = v.cfg
    pid = int(v.pid[s])
    kin = relatives(v, pid)
    children = set(v.people[pid]["children"])
    household = set(v.people[pid]["wards"] + v.people[pid]["guardians"])
    def rank(other):
        i = int(v.pid[other])
        if other == v.partner[s]:
            return 0
        if i in children:
            return 1
        if i in household:
            return 2
        return 2 + kin.get(i, 4)

    heirs = sorted((t for t in np.flatnonzero(survivors) if rank(t) < 6),
                   key=lambda t: (rank(t), v.pid[t]))
    meat = max(0., v.bag[s] - v.bag_berries[s])
    berries = max(0., v.bag_berries[s])
    transfers = []
    for t in heirs:
        # A surviving child can occupy a house even before walking age.
        assets = {}
        if v.house[s] > v.house[t]:
            assets["house_ticks"] = int(v.house[s])
            v.house[t], v.house[s] = v.house[s], 0
            v.stats["inherited_houses"] += 1
        if v.gold[s] > 0:
            assets["gold"] = float(v.gold[s])
            v.gold[t] += v.gold[s]
            v.gold[s] = 0
        for field in ("wood", "stone"):
            stock = getattr(v, field)
            amt = min(stock[s], cfg.MATERIAL_CAP - stock[t])
            if amt > 0:
                stock[t] += amt
                stock[s] -= amt
                assets[field] = int(amt)
        if v.age[t] >= cfg.WALK_AGE * v.TPY:
            space = max(0., cfg.BAG_CAPACITY * v.size(v.age[t]) - v.bag[t])
            take_m = min(meat, space)
            take_b = min(berries, space - take_m)
            if take_m + take_b > 0:
                v.bag[t] += take_m + take_b
                v.bag_berries[t] += take_b
                berries -= take_b
                meat -= take_m
                assets.update(meat=float(take_m), berries=float(take_b))
                v.stats["inherited_food"] += float(take_m + take_b)
            # Keep the original maturity dates. Ripe crops use plot space too.
            room = max(0., v.plot_room()[t])
            ripe = min(v.ripe[s], room * cfg.GROW_YIELD)
            if ripe > 0:
                v.ripe[t] += ripe
                v.ripe[s] -= ripe
                assets["ripe"] = float(ripe)
            growing = v.growing[s].sum()
            if growing > 0:
                part = v.growing[s] * np.clip((room - ripe / cfg.GROW_YIELD) / growing, 0, 1)
                v.growing[t] += part
                v.growing[s] -= part
                if part.sum() > 0:
                    assets["growing"] = float(part.sum())
        if assets:
            transfers.append(dict(heir=int(v.pid[t]), **assets))
    stored = float(meat + berries) if cfg.GRANARY else 0.
    if stored:
        v.granary += (meat, berries)
        v.stats["estate_deposits"] += stored
    v.events.append(dict(tick=v.tick, kind="estate", person=pid, transfers=transfers,
                         granary=stored, lost_gold=float(v.gold[s]), lost_ripe=float(v.ripe[s]),
                         lost_growing=float(v.growing[s].sum())))
