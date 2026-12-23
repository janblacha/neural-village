# Scripted checks of trade, talk and meat spoiling (brains bypassed: choices are forced).
import os, sys, numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from village import config as cfg
from village.world import *
ok = True
def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    d = str(detail)
    print(("PASS " if cond else "FAIL ") + name + (f"  ({d})" if d else ""))

def setup(spoil=0.0):
    cfg.MEAT_SPOIL_PER_DAY = spoil
    cfg.GRANARY_START = 0.0
    v = Village(cfg, seed=11)
    S = np.nonzero(v.alive)[0]
    v._pairing = lambda: None
    v.partner[:] = -1
    plan = {}
    def forced(sl, obs, mask, cur):
        out = np.zeros((len(sl), 5), np.int64)
        for i, s in enumerate(sl):
            if int(s) in plan: out[i, :4] = plan[int(s)]
        return out
    v.brains.choose = forced
    pairs = {}
    def pair_up():
        v.neighbor[:] = -1
        for a, b in pairs.items():
            v.neighbor[a] = b
    v._pair_up = pair_up
    v.loc[S] = VILLAGE
    v.bag[:] = 0; v.bag_berries[:] = 0
    return v, S, plan, pairs

def feed(v):
    v.energy[v.alive] = v.emax(v.age[v.alive]); v.stomach[v.alive] = 1.0

def offer_idx(v, gm, gb, km, kb):
    return int(np.nonzero((v.offers == np.array([gm, gb, 0, km, kb, 0], float)).all(1))[0][0])

O_SPEAK = len(main_options(cfg)); O_OFFER = O_SPEAK + 13; O_ACC = O_OFFER + 100

# ---------- pairing (real rule)
v = Village(cfg, seed=12)
v.loc[np.nonzero(v.alive)[0][:5]] = VILLAGE; v.loc[np.nonzero(v.alive)[0][5:]] = FOREST
v._pair_up()
nb = v.neighbor; al = np.nonzero(v.alive)[0]
mutual = all(nb[nb[s]] == s for s in al if nb[s] >= 0)
sameloc = all(v.loc[nb[s]] == v.loc[s] for s in al if nb[s] >= 0)
check("pairing is mutual and in the same place", mutual and sameloc, list(nb[al]))
check("odd ones out have nobody", (nb[al] < 0).sum() == 2, (nb[al] < 0).sum())

# ---------- a swap: a offers 2 meat for 1 berries, b accepts next turn
v, S, plan, pairs = setup()
a, b, c, d = map(int, S[:4])
pairs.update({a: b, b: a})
v.bag[a] = 4.0; v.bag[b] = 3.0; v.bag_berries[b] = 3.0
o = offer_idx(v, 2, 0, 0, 1)
check("offer list has 100 options, option 0 = no offer", len(v.offers) == 100 and not v.offers[0].any())
check("describe offer", describe_offer(v.offers[o]) == "2 meat for 1 berry", describe_offer(v.offers[o]))
v._pair_up(); obs, mask, info = v.sense()
check("b sees a next to them, carrying 4 meat", obs[b, OBS_TRADE] == 1 and abs(obs[b, OBS_TRADE + 1] - 4 / 6) < 1e-6)
check("can't offer more meat than carried", mask[a, O_OFFER + o] and not mask[a, O_OFFER + offer_idx(v, 0, 1, 0, 0)])
check("no accepting without an offer", not mask[b, O_ACC + 1])
plan[a] = (REST, 0, o, 0); feed(v); v.step()
v._pair_up(); obs, mask, info = v.sense()
check("b senses the waiting offer (get 2 meat, give 1 berries)",
      np.allclose(obs[b, OBS_TRADE + 4:OBS_TRADE + 8] * 6, [2, 0, 0, 1]), obs[b, OBS_TRADE + 4:OBS_TRADE + 8] * 6)
check("b may accept", mask[b, O_ACC + 1])
check("nothing moved before accepting", v.bag[a] == 4 and v.bag[b] == 3)
plan[a] = (REST, 0, 0, 0); plan[b] = (REST, 0, 0, 1); feed(v); v.step()
check("trade done: a has 2 meat + 1 berries", abs(v.bag[a] - 3) < 1e-9 and abs(v.bag_berries[a] - 1) < 1e-9, (v.bag[a], v.bag_berries[a]))
check("trade done: b has 2 meat + 2 berries", abs(v.bag[b] - 4) < 1e-9 and abs(v.bag_berries[b] - 2) < 1e-9, (v.bag[b], v.bag_berries[b]))
check("counted once", v.stats["trades"] == 1 and v.n_trades[a] == 1 and v.n_trades[b] == 1)
check("records", v.people[v.pid[a]]["first_trade_tick"] is not None)
plan[b] = (REST, 0, 0, 1); feed(v); v.step()
check("an offer can't be accepted twice", v.stats["trades"] == 1)

# ---------- offer lapses when the offerer walks away
v, S, plan, pairs = setup()
a, b = map(int, S[:2]); pairs.update({a: b, b: a})
v.bag[a] = 4.0; v.bag[b] = 3.0; v.bag_berries[b] = 3.0
plan[a] = (GO_FOREST, 0, offer_idx(v, 2, 0, 0, 1), 0); feed(v); v.step()
pairs.clear()
v._pair_up(); obs, mask, info = v.sense()
check("offer gone once the offerer left", not mask[b, O_ACC + 1] and obs[b, OBS_TRADE + 4:OBS_TRADE + 8].sum() == 0)
plan[a] = (REST, 0, 0, 0); plan[b] = (REST, 0, 0, 1); feed(v); v.step()
check("no trade at a distance", v.stats["trades"] == 0 and v.bag[b] == 3)

# ---------- goods gone, bag too full
v, S, plan, pairs = setup()
a, b = map(int, S[:2]); pairs.update({a: b, b: a})
v.bag[a] = 4.0; v.bag[b] = 3.0; v.bag_berries[b] = 3.0
plan[a] = (REST, 0, offer_idx(v, 2, 0, 0, 1), 0); feed(v); v.step()
v.bag[a] = 1.0          # the offerer no longer has the 2 meat
plan[a] = (REST, 0, 0, 0); plan[b] = (REST, 0, 0, 1); feed(v); v.step()
check("trade fails when the offerer lacks the goods", v.stats["trades"] == 0 and v.stats["trades_failed"] == 1 and v.bag[b] == 3)
v.bag[a] = 4.0; v.bag_berries[a] = 0.0; v.bag[b] = 6.0; v.bag_berries[b] = 6.0
plan[a] = (REST, 0, offer_idx(v, 4, 0, 0, 1), 0); plan[b] = (REST, 0, 0, 0); feed(v); v.step()
plan[a] = (REST, 0, 0, 0); plan[b] = (REST, 0, 0, 1); feed(v); v.step()
check("trade fails when it won't fit in the bag", v.stats["trades"] == 0 and v.bag[b] == 6, v.bag[b])

# ---------- gift and request
v, S, plan, pairs = setup()
a, b = map(int, S[:2]); pairs.update({a: b, b: a})
v.bag[a] = 2.0; v.bag_berries[a] = 2.0; v.bag[b] = 2.0; v.bag_berries[b] = 2.0
plan[a] = (REST, 0, offer_idx(v, 0, 1, 0, 0), 0); feed(v); v.step()
plan[a] = (REST, 0, 0, 0); plan[b] = (REST, 0, 0, 1); feed(v); v.step()
check("gift: 1 berries for nothing", v.bag[a] == 1 and v.bag[b] == 3 and v.bag_berries[b] == 3)
plan[a] = (REST, 0, offer_idx(v, 0, 0, 0, 2), 0); plan[b] = (REST, 0, 0, 0); feed(v); v.step()
plan[a] = (REST, 0, 0, 0); plan[b] = (REST, 0, 0, 1); feed(v); v.step()
check("request: nothing for 2 berries", v.bag[a] == 3 and v.bag[b] == 1, (v.bag[a], v.bag[b]))
check("two trades counted, family flag 0", v.stats["trades"] == 2 and v.stats["trade_family"] == 0)

# ---------- hearing
v, S, plan, pairs = setup()
a, b, c, d, e = map(int, S[:5]); pairs.update({a: b, b: a})
v.partner[a], v.partner[c] = c, a          # c is a's family
v.loc[e] = FOREST                           # e is elsewhere
H = OBS_HEARD
end = H + v.heard.shape[1]  # the private working memory follows the heard sounds
plan[a] = (REST, 1 + 1 * 3 + 0, 0, 0); feed(v); v.step()      # "ki" to the person next to me
v._pair_up(); obs, mask, info = v.sense()
check("'ki' to the person next to me: only b hears it, as from the person next to them",
      obs[b, H + 3 + 0] == 1 and obs[[c, d, e], H:end].sum() == 0 and obs[b, H:end].sum() == 1)
plan[a] = (REST, 1 + 2 * 3 + 1, 0, 0); feed(v); v.step()      # "mu" to my family here
v._pair_up(); obs, mask, info = v.sense()
check("'mu' to family: only c hears it, as from family", obs[c, H + 6 + 1] == 1 and obs[[b, d, e], H:end].sum() == 0)
plan[a] = (REST, 1 + 3 * 3 + 2, 0, 0); feed(v); v.step()      # "to" to everyone here
v._pair_up(); obs, mask, info = v.sense()
check("'to' to everyone: b (next to me), c (family), d (someone else) hear it; e (forest) doesn't",
      obs[b, H + 9 + 0] == 1 and obs[c, H + 9 + 1] == 1 and obs[d, H + 9 + 2] == 1 and obs[e, H:end].sum() == 0)
check("the speaker doesn't hear themself", obs[a, H:end].sum() == 0)
plan[a] = (REST, 0, 0, 0); feed(v); v.step()
v._pair_up(); obs, mask, info = v.sense()
check("sounds last one turn", obs[:, H:end].sum() == 0)
check("tallies", list(v.n_said[a]) == [0, 1, 1, 1] and v.stats["sounds"].sum() == 3, list(v.n_said[a]))
check("family audience impossible with no family here", not mask[d, O_SPEAK + 1 + 1] and mask[a, O_SPEAK + 1 + 1])

# ---------- meat spoils, berries keep
v, S, plan, pairs = setup(spoil=0.5)
a = int(S[0]); v.bag[a] = 6.0; v.bag_berries[a] = 2.0
for t in range(cfg.TICKS_PER_DAY):
    feed(v); v.step()
check("half the meat gone after a day, berries kept", abs(v.bag[a] - 2.0 - 2.0) < 1e-6 and v.bag_berries[a] == 2.0, v.bag[a])

# ---------- real brains: a few weeks without errors
cfg.MEAT_SPOIL_PER_DAY = 0.5
v = Village(cfg, seed=13)
for t in range(8 * 21):
    v.step()
th = v.brains.net.theta
check("brains stay finite", np.isfinite(th).all())
check("offers and sounds are made", v.stats["offers"] > 0 and v.stats["sounds"].sum() > 0, (v.stats["offers"], v.stats["sounds"].sum()))
print("ALL PASS" if ok else "SOME FAILED")
