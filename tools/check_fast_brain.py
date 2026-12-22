"""Does the fast version of the brains (fast.py) give the same results as the plain one (brain.py)?

A real village is grown for a while so the brains hold real memories. Then the same brains are
trained with both versions, on the same memories, and compared. Computers round numbers a
little differently depending on the order of the sums, so tiny differences are normal."""
import copy, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from village import config as cfg, fast
from village.world import Village
from village.brain import Brains

ok = True
def check(name, value, limit):
    global ok
    good = value <= limit
    ok &= good
    print(f"{'PASS' if good else 'FAIL'}  {name}: {value:.2e} (limit {limit:.0e})")

if not fast.AVAILABLE:
    print("FAIL  the fast version isn't available (is Numba installed?)"); sys.exit(1)

x = np.concatenate([np.linspace(-12, 12, 200001), np.logspace(-30, 0, 4000), -np.logspace(-30, 0, 4000)]).astype(np.float32)
y = x.copy(); fast.tanh_all(y)
true = np.tanh(x.astype(np.float64))
check("tanh, largest relative error", float(np.abs((y - true) / np.where(true == 0, 1, true)).max()), 5e-7)

# a village with families, so that some children also learn by watching
cfg.START_COUPLES, cfg.START_AGE = 8, (6, 30)
v = Village(cfg, seed=11)
alive = np.nonzero(v.alive)[0]
kids = alive[(v.gen[alive] == 0) & (v.age[alive] < 14 * v.TPY)]
grown = np.setdiff1d(alive, kids)
v.mother[kids] = grown[v.sex[grown] == 0][0]
v.father[kids] = grown[v.sex[grown] == 1][0]
for _ in range(400):
    v.step()
b = v.brains
own = np.nonzero(v.alive & (b.r_count[:v.N] >= cfg.MIN_MEMORIES))[0]
watched = ((b.d_count[:v.N] >= cfg.MIN_MEMORIES) & (v.age < cfg.ADULT_AGE * v.TPY))[own]
print(f"      {len(own)} brains, {int(watched.sum())} of them also learning by watching")
if not watched.any():
    ok = False; print("FAIL  nobody was learning by watching, so that part wasn't checked")
w_own, w_watch = np.ones(len(own), np.float32), (watched * cfg.IMITATION_WEIGHT).astype(np.float32)

b.cfg = None                      # settings are a module, which can't be copied
plain, quick = copy.deepcopy(b), copy.deepcopy(b)
b.cfg = plain.cfg = quick.cfg = cfg
plain.use_fast = False
quick.use_fast = True
assert quick._quick() and not plain._quick()
obs = v.sense()[0][own]
check("thinking: largest difference in how good an option looks",
      float(np.abs(plain.values(own, obs) - quick.values(own, obs)).max()), 2e-5)

both = b._both(own)
def step_error():
    """difference between the two results, compared with how far the lesson moved the brain"""
    out = []
    for name in ("theta", "target", "m", "v"):
        p, q, o = (getattr(z.net, name)[both].astype(np.float64) for z in (plain, quick, b))
        moved = np.sqrt(((p - o) ** 2).sum(1))
        out.append((name, float((np.sqrt(((p - q) ** 2).sum(1)) / np.maximum(moved, 1e-30)).max())))
    return out

plain.rng, quick.rng = np.random.default_rng(3), np.random.default_rng(3)
plain.learn(own, w_own, w_watch); quick.learn(own, w_own, w_watch)
for name, e in step_error():
    check(f"one lesson: {name}, difference as a share of what was learned", e, 2e-3)
for _ in range(20):
    plain.learn(own, w_own, w_watch); quick.learn(own, w_own, w_watch)
for name, e in step_error():
    check(f"21 lessons: {name}, difference as a share of what was learned", e, 2e-2)
others = np.setdiff1d(np.arange(b.net.theta.shape[0]), both)
check("brains that had no lesson are untouched", float(np.abs(quick.net.theta[others] - b.net.theta[others]).max()), 0.0)

# the number of threads must not matter: helpers only decide who computes what
import subprocess, hashlib
def history(threads):
    code = ("import sys,hashlib;sys.path.insert(0,%r);from village import config as c;from village.world import Village;"
            "c.START_COUPLES=8;v=Village(c,seed=4)\nfor _ in range(600):v.step()\n"
            "print(hashlib.sha256(v.brains.net.theta.tobytes()+v.energy.tobytes()+v.loc.tobytes()).hexdigest())"
            % os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return subprocess.Popen([sys.executable, "-c", code], env=dict(os.environ, VILLAGE_THREADS=str(threads)),
                            stdout=subprocess.PIPE, text=True)
runs = [history(t) for t in (1, 2, 6, 6)]
hashes = {r.communicate()[0].strip() for r in runs}
same = len(hashes) == 1 and len(next(iter(hashes))) == 64
ok &= same
print(f"{'PASS' if same else 'FAIL'}  same history with 1, 2 and 6 threads, and when repeated")
print("ALL PASS" if ok else "SOMETHING FAILED")
sys.exit(0 if ok else 1)
