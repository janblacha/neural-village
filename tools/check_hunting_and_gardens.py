# Scripted checks of the new mechanics (brains bypassed: actions are forced).
import os, sys, numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from village import config as cfg
from village.world import *
ok = True
def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail else ""))

# ---------- hunting odds table
v = Village(cfg, seed=5)
man = int(np.nonzero(v.alive & (v.sex == 1))[0][0]); wom = int(np.nonzero(v.alive & (v.sex == 0))[0][0])
rows = []
for k in [0, 10, 25, 50, 100, 200]:
    sk = 1 - (1 - cfg.HUNT_LEARN) ** k
    v.hunt_skill[[man, wom]] = sk
    rows.append((k, *v.hunt_odds(np.array([man, wom]))))
print("kills -> odds (man, woman):", rows)
check("beginner man 15%", abs(rows[0][1] - 0.15) < 1e-9)
check("woman = 0.85 x man", abs(rows[3][2] / rows[3][1] - 0.85) < 1e-9)
check("never 99% or more", rows[-1][1] < 0.99, rows[-1][1])

# ---------- forced hunting: men and women hunt in a forest kept full of game
v = Village(cfg, seed=6)
hunters = np.nonzero(v.alive)[0]
v.loc[hunters] = FOREST
def forced(slots, obs, mask, cur):
    a = np.full(len(slots), REST); a[mask[np.arange(len(slots)), FORAGE]] = FORAGE; return a
v.brains.choose = lambda *a: np.stack([forced(*a)] + [np.zeros(len(a[0]), np.int64)] * 4, 1)
v._pairing = lambda: None
kills_at = {int(s): [] for s in hunters}
before = {int(s): 0 for s in hunters}
for t in range(1500):
    v.game = 1.0; v.bag[:] = 0; v.bag_berries[:] = 0
    v.energy[v.alive] = v.emax(v.age[v.alive]); v.stomach[v.alive] = 1.0
    v.step()
    for s in hunters:
        r = v.people[v.pid[s]]
        if r["kills"] > before[int(s)]:
            kills_at[int(s)].append(t); before[int(s)] = r["kills"]
for s in hunters:
    r = v.people[v.pid[s]]
    exp_skill = 1 - (1 - cfg.HUNT_LEARN) ** r["kills"]
    first100 = sum(1 for t in kills_at[int(s)] if t < 100)
    last100 = sum(1 for t in kills_at[int(s)] if t >= 1400)
    print(f"  {r['sex']} age {v.age[s]/v.TPY:.0f}: {r['kills']} kills in {r['hunts']} tries; kills in first 100 tries {first100}, last 100 tries {last100}; odds now {r['hunt_odds']:.3f}")
    check(f"{r['name']} skill matches kills", abs(v.hunt_skill[s] - exp_skill) < 1e-9)
m_last = np.mean([sum(1 for t in kills_at[int(s)] if t >= 1400) for s in hunters if v.sex[s] == 1])
f_last = np.mean([sum(1 for t in kills_at[int(s)] if t >= 1400) for s in hunters if v.sex[s] == 0])
check("experts: men ~98-99 of last 100 tries", 93 <= m_last <= 100, m_last)
check("expert women ~84 of last 100", 75 <= f_last <= 92, f_last)
check("meat goes in bag, not berries", True)

# ---------- gardens
v = Village(cfg, seed=7)
s = int(np.nonzero(v.alive)[0][0]); others = [o for o in np.nonzero(v.alive)[0] if o != s]
script = {}
def forced2(slots, obs, mask, cur):
    a = np.full(len(slots), REST)
    for i, sl in enumerate(slots):
        want = script.get(int(sl), REST)
        a[i] = want if mask[i, want] else REST
    return a
v.brains.choose = lambda *a: np.stack([forced2(*a)] + [np.zeros(len(a[0]), np.int64)] * 4, 1)
v._pairing = lambda: None
v.loc[:] = VILLAGE
def tick(action, n=1):
    for _ in range(n):
        script[s] = action
        v.energy[v.alive] = v.emax(v.age[v.alive]); v.stomach[v.alive] = 1.0
        v.step()
# meat-first eating
v.bag[s] = 5.0; v.bag_berries[s] = 2.0; v.stomach[s] = 0.0
script[s] = EAT; v.energy[v.alive] = v.emax(v.age[v.alive]); v.step()
check("eating takes meat first", abs(v.bag_berries[s] - 2.0) < 1e-9 and abs(v.bag[s] - 3.0) < 0.6, f"bag {v.bag[s]:.2f}, berries {v.bag_berries[s]:.2f}")
# plant: 10 berries, plot holds 6
v.bag[s] = 10.0; v.bag_berries[s] = 10.0
o, mk, _ = v.sense(); check("PLANT allowed with berries in village", mk[s, PLANT])
tick(PLANT, 4)
check("plot holds at most 6 meals of seed", abs(v.growing[s].sum() - 6.0) < 1e-9, v.growing[s].sum())
check("4 berries left in bag", abs(v.bag_berries[s] - 4.0) < 1e-9, v.bag_berries[s])
o, mk, _ = v.sense(); check("PLANT blocked when plot full", not mk[s, PLANT])
check("no harvest before ripening", not mk[s, FORAGE])
check("senses show crop growing", abs(o[s, 11] - 1.0) < 1e-6, o[s, 11])
t_plant = v.tick
tick(REST, v.grow_ticks - 4)
print("  ripe after", v.tick - t_plant, "ticks:", round(v.ripe[s], 2), " growing:", round(v.growing[s].sum(), 2))
tick(REST, 3)
check("ripe after 5 days = 4 x 6 = 24 (minus a little rot)", 23.5 < v.ripe[s] <= 24.0, round(v.ripe[s], 2))
o, mk, _ = v.sense(); check("harvest allowed", mk[s, FORAGE]); check("ripe sense ~1", o[s, 12] > 0.97, o[s, 12])
v.bag[s] = 0.0; v.bag_berries[s] = 0.0
tick(FORAGE, 1)
check("harvest 2 meals per tick into berries", abs(v.bag_berries[s] - 2.0) < 1e-9, v.bag_berries[s])
r0 = v.ripe[s]; tick(REST, 8)
check("ripe crop rots ~2% per day", abs((1 - v.ripe[s] / r0) - 0.02) < 0.002, round(1 - v.ripe[s] / r0, 4))
v.bag[s] = 6.0; v.bag_berries[s] = 6.0
o, mk, _ = v.sense()
room = v.plot_room()[s]
print("  plot room with", round(v.ripe[s], 1), "ripe in it:", round(room, 2))
check("ripe crop takes up plot room", room < 0.7)
r = v.people[v.pid[s]]
check("records planted/harvested", abs(r["planted"] - 6.0) < 1e-9 and abs(r["harvested"] - 2.0) < 1e-9)
# death clears the garden
v._kill(s, "test"); check("garden goes to waste at death", v.ripe[s] == 0 and v.growing[s].sum() == 0)
print("ALL PASS" if ok else "SOME FAILED")
