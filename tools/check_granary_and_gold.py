# Scripted checks of the granary and of gold (brains bypassed: choices are forced).
import os, sys, tempfile, numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from village import config as cfg
from village.world import *
ok = True
def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    d = str(detail)
    print(("PASS " if cond else "FAIL ") + name + (f"  ({d})" if d else ""))

def setup(spoil=0.0, start=0.0):
    cfg.MEAT_SPOIL_PER_DAY, cfg.GRANARY_START = spoil, start
    v = Village(cfg, seed=11)
    S = np.nonzero(v.alive)[0]
    v._pairing = lambda: None
    v.partner[:] = -1
    plan, pairs = {}, {}
    def forced(sl, obs, mask, cur):
        out = np.zeros((len(sl), 5), np.int64)
        for i, s in enumerate(sl):
            for branch, option in plan.get(int(s), {}).items():
                out[i, branch] = option
        return out
    v.brains.choose = forced
    def pair_up():
        v.neighbor[:] = -1
        for a, b in pairs.items():
            v.neighbor[a] = b
    v._pair_up = pair_up
    v.loc[S] = VILLAGE
    v.bag[:] = 0; v.bag_berries[:] = 0
    return v, [int(s) for s in S], plan, pairs

def go(v, n=1):
    for _ in range(n):
        v.energy[v.alive] = v.emax(v.age[v.alive]); v.stomach[v.alive] = 1.0
        v.step()

def look(v):
    v._pair_up()
    obs, mask, _ = v.sense()
    return obs, mask

def option(v, way, kind):
    return int(np.nonzero((v.main_options == np.array([way, kind])).all(1))[0][0])

def use(v, way, kind, amount):
    """The two choices that make up one use of the granary."""
    return {MAIN: option(v, way, kind), AMOUNT: int(np.nonzero(v.granary_amounts == amount)[0][0])}

def offer(v, *six):
    return int(np.nonzero((v.offers == np.array(six, float)).all(1))[0][0])

ALL = np.inf
near = lambda x, y: abs(x - y) < 1e-6
O_OFFER = len(main_options(cfg)) + 13
O_ACC = O_OFFER + 100

# ------------------------------------------------------------ the granary
v, S, plan, pairs = setup()
a, b, c = S[:3]
check("choices: 14 plain actions + put or take meat or berries, 13 things to say, 100 offers, accept or not, 4 amounts",
      v.branches == [18, 13, 100, 2, 4], v.branches)
v.bag[a] = 5.0; v.bag_berries[a] = 2.0             # 3 meat, 2 berries
obs, mask = look(v)
can = lambda s, way, kind: bool(mask[s, option(v, way, kind)])
check("can put in only what is carried",
      can(a, PUT, MEAT) and can(a, PUT, BERRIES) and not can(b, PUT, MEAT) and not can(b, PUT, BERRIES))
check("nothing to take from an empty granary", not mask[S][:, [option(v, TAKE, k) for k in (0, 1)]].any())
plan[a] = use(v, PUT, MEAT, 2); go(v)
check("putting in 2 meat", near(v.granary[MEAT], 2) and near(v.bag[a], 3) and near(v.bag_berries[a], 2), v.granary)
plan[a] = use(v, PUT, BERRIES, ALL); go(v)
check("putting in all berries", near(v.granary[BERRIES], 2) and near(v.bag[a], 1) and near(v.bag_berries[a], 0), v.granary)
plan.clear()
v.loc[c] = FOREST
obs, mask = look(v)
full = [np.log1p(2) / np.log1p(200)] * 2
check("everyone in the village sees how much is in it", np.allclose(obs[[a, b]][:, 15:17], full), obs[b, 15:17])
check("from the forest it can't be seen or used", not obs[c, 15:17].any() and not mask[c, PUT:O_OFFER - 13].any())
check("someone else may take it", can(b, TAKE, MEAT) and can(b, TAKE, BERRIES))
plan[b] = use(v, TAKE, MEAT, 1); go(v)
check("anyone can take food out: b takes 1 meat", near(v.granary[MEAT], 1) and near(v.bag[b], 1) and near(v.bag_berries[b], 0))
plan[b] = use(v, TAKE, BERRIES, ALL); go(v)
check("...and all the berries", near(v.granary[BERRIES], 0) and near(v.bag[b], 3) and near(v.bag_berries[b], 2))
r = v.people[v.pid[b]]; v._sync_record(b); v._sync_record(a)
check("records", near(r["granary_out"], 3) and r["first_take_tick"] is not None and near(v.people[v.pid[a]]["granary_in"], 4))
check("statistics", np.allclose(v.stats["granary_in"], [2, 2]) and np.allclose(v.stats["granary_out"], [1, 2]))

v, S, plan, pairs = setup(start=50.0)
check("the settlers' supplies are there at the start", near(v.granary[BERRIES], 50))
a, b, c = S[:3]
v.bag[a] = 4.0; v.bag_berries[a] = 4.0
plan[a] = use(v, TAKE, BERRIES, ALL); go(v)
check("can't take more than fits in the bag", near(v.bag[a], cfg.BAG_CAPACITY) and near(v.granary[BERRIES], 48), v.bag[a])
v.granary[:] = [0, 1.5]; plan.clear(); v.bag[:] = 0; v.bag_berries[:] = 0
plan[a] = use(v, TAKE, BERRIES, 4); go(v)
check("asking for more than there is gives what is there", near(v.granary[BERRIES], 0) and near(v.bag[a], 1.5), v.bag[a])
plan[a] = use(v, PUT, BERRIES, 4); go(v)
check("...and the same for putting in", near(v.granary[BERRIES], 1.5) and near(v.bag[a], 0))
v.granary[:] = [0, 3]; plan.clear()
for s in S: v.bag[s] = v.bag_berries[s] = 0.0; plan[s] = use(v, TAKE, BERRIES, 2)
go(v)
check("two people can't take the same food", near(v.granary[BERRIES], 0) and near(v.bag[S].sum(), 3), v.bag[S])
check("using the granary takes a turn", v.stats["actions"][TAKE] == len(S) + 2 and v.stats["actions"][PUT] == 1 and sum(v.stats["actions"]) == 4 * len(S),
      v.stats["actions"])

v, S, plan, pairs = setup(spoil=0.5)
a = S[0]; v.granary[:] = [10, 10]; v.bag[a] = 4.0
go(v, 8 * 30)
check("food in the granary is still there after a month, while meat in a bag rots",
      np.allclose(v.granary, 10) and v.bag[a] < 0.01, (v.granary, round(float(v.bag[a]), 6)))
child = S[1]; v.age[child] = 6 * v.TPY; v.bag[child] = 0; plan[child] = use(v, TAKE, MEAT, 2); go(v)
check("a child of 6 can use it too", v.granary[MEAT] < 8.01 and v.people[v.pid[child]]["first_take_tick"] is not None)
v._kill(a, "test")
check("the granary doesn't care who dies", near(v.granary[BERRIES], 10))

# --------------------------------------------------------------- the mine
v, S, plan, pairs = setup()
a, b, c = S[:3]
obs, mask = look(v)
check("everyone can choose to go to the mine", mask[S, GO_MINE].all())
plan[a] = {MAIN: GO_MINE}; go(v)
obs, mask = look(v)
check("arrived, and senses it", v.loc[a] == MINE and obs[a, 13] == 1 and not obs[a, 1:4].any() and obs[b, 13] == 0)
check("first visit is recorded", v.people[v.pid[a]]["first_mine_visit"] == 0)
check("can't go where one already is; can go everywhere else",
      not mask[a, GO_MINE] and mask[a, [GO_VILLAGE, GO_BUSHES, GO_FOREST, DIG]].all() and not mask[a, FORAGE])
v.bag[a] = 6.0
plan[a] = {MAIN: DIG}; go(v, 10)
check("10 turns of mining = 10 gold, even with a full bag", near(v.gold[a], 10) and near(v.bag[a], 6), v.gold[a])
obs, mask = look(v)
check("senses the gold it carries", near(obs[a, 14], np.log1p(10) / np.log1p(100)), obs[a, 14])
check("mining gives no food", v.stats["berries"] == 0 and v.stats["meat"] == 0 and v.stats["harvested"] == 0)
check("gold can't be eaten", not mask[a, EAT] and not mask[b, EAT])
e0 = v.energy.copy(); v.stomach[:] = 0; v.energy[S] = 20.0; v.step()
check("mining is hard work in the cold", near(20 - v.energy[a], cfg.BURN_MINE * (1 + cfg.COLD_BURN))
      and near(20 - v.energy[b], cfg.BURN_REST * (1 + cfg.COLD_BURN)))
old = v.gold[a]; plan.clear(); go(v, 8 * 30)
check("gold never goes bad", v.gold[a] == old)

# ---------------------------------------------------------- buying and selling
v, S, plan, pairs = setup()
a, b = S[:2]; pairs.update({a: b, b: a})
v.gold[a] = 5.0; v.bag[b] = 4.0
o = offer(v, 0, 0, 1, 2, 0, 0)
check("describe an offer", describe_offer(v.offers[o]) == "1 gold for 2 meat", describe_offer(v.offers[o]))
obs, mask = look(v)
check("b sees that a carries gold", near(obs[b, OBS_TRADE + 8], np.log1p(5) / np.log1p(100)))
check("only gold one has can be offered", mask[a, O_OFFER + o] and not mask[b, O_OFFER + o])
plan[a] = {OFFER: o}; go(v)
obs, mask = look(v)
check("b senses the offer: would get 1 gold, would give 2 meat",
      near(obs[b, OBS_TRADE + 9], np.log1p(1) / np.log1p(100)) and near(obs[b, OBS_TRADE + 6] * 6, 2) and obs[b, OBS_TRADE + 10] == 0)
plan.clear(); plan[b] = {ACCEPT: 1}; go(v)
check("food for gold", near(v.gold[a], 4) and near(v.gold[b], 1) and near(v.bag[a], 2) and near(v.bag[b], 2), (v.gold[[a, b]], v.bag[[a, b]]))
plan.clear(); plan[a] = {OFFER: offer(v, 1, 0, 0, 0, 0, 0.25)}; go(v)
plan.clear(); plan[b] = {ACCEPT: 1}; go(v)
check("gold can be split: 1 meat for a quarter of gold", near(v.gold[a], 4.25) and near(v.gold[b], 0.75) and near(v.bag[a], 1))
plan.clear(); plan[a] = {OFFER: offer(v, 1, 0, 0, 0, 0, 1)}; go(v)
obs, mask = look(v)
check("can't pay with gold one doesn't have", not mask[b, O_ACC + 1] and near(obs[b, OBS_TRADE + 10], np.log1p(1) / np.log1p(100)))
v._sync_record(a); r = v.people[v.pid[a]]
check("records: paid 1, got 0.25", near(r["gold_paid"], 1) and near(r["gold_got"], 0.25) and near(r["gold"], 4.25))
check("no gold appears or disappears in trades", near(v.gold.sum(), 5))
v._kill(a, "test")
check("the dead leave no gold behind, but the record keeps it", v.gold[a] == 0 and near(r["gold"], 4.25))

# ------------------------------------------------- switched off, saving, real brains
cfg.GRANARY = cfg.GOLD_MINE = False
v = Village(cfg, seed=11); S = np.nonzero(v.alive)[0]; obs, mask, _ = v.sense()
check("both can be switched off", v.branches == [14, 13, 49, 2, 1] and not mask[:, GO_MINE].any() and v.granary.sum() == 0)
cfg.GRANARY = cfg.GOLD_MINE = True
cfg.MEAT_SPOIL_PER_DAY, cfg.GRANARY_START = 0.5, 100.0
v = Village(cfg, seed=13)
total = lambda v: v.stats["granary_in"].sum() - v.stats["granary_out"].sum() + 100.0
for t in range(8 * 40):
    v.step()
check("granary books balance", near(total(v), v.granary.sum()) and (v.granary >= 0).all(), v.granary.round(2))
check("gold books balance", near(v.gold.sum(), v.stats["gold_mined"]) or not v.alive[S].all(), v.gold.sum())
check("bags are consistent", (v.bag_berries <= v.bag + 1e-9).all() and (v.bag >= 0).all() and (v.bag <= 6 + 1e-6).all())
check("everyone has been to the mine and used the granary",
      all(p["first_mine_visit"] is not None and p["first_store_tick"] is not None and p["first_take_tick"] is not None for p in v.people))
check("brains stay finite", np.isfinite(v.brains.net.theta).all())
path = os.path.join(tempfile.mkdtemp(), "w.sav"); v.save(path); w = Village.load(path, cfg)
for t in range(200):
    v.step(); w.step()
check("same history after saving and resuming", np.array_equal(v.brains.net.theta, w.brains.net.theta)
      and np.array_equal(v.gold, w.gold) and np.array_equal(v.granary, w.granary))
print("ALL PASS" if ok else "SOME FAILED")
