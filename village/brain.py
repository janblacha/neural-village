"""
The villagers' brains.

Every villager owns its own small neural network. For speed, all villagers'
networks are stored side by side in big arrays so they can think and learn in
one go, but no villager ever reads or copies another's weights, and a newborn
always gets a fresh, random network.

Each brain has two value networks that work together:

  * the SELF part senses only the villager's own body and surroundings and
    learns from the villager's own hunger and cold;
  * the CARE part senses the children too and learns from the empathy feeling
    (the children's hunger).

Both parts estimate, for every possible action, how much better (or worse)
things will FEEL over the next while if the villager does it. Their estimates
are added up. The planner in prediction.py can then reconsider main actions
using a personal model of physical outcomes. Keeping the parts separate
means that a new worry (a hungry child) cannot scramble what the villager
already knows about feeding itself.

Every turn a villager makes several choices at once (its main action, what to
say, what to offer, whether to accept an offer). The network has one group of
outputs per choice ("branch"); each branch learns, from the same feelings, how
good each of its options turns out, and is chosen independently.

Learning by doing (Q-learning): the estimates are improved by replaying
remembered experiences ("I was here, did this, felt that, ended up there").

Learning by watching: while a child is with a parent, it records what the
parent did in the parent's situation and nudges its own brain to prefer that
action in that situation.

The heavy sums also exist in a fast version (fast.py), which is used when it's available.
This file is the reference: both must give the same results, and tools/check_fast_brain.py
checks that they do.
"""
import numpy as np

from . import fast
from .prediction import WorkingMemory, Dynamics, Intentions, PHASES, plan

SALIENT_KINDS = ("urgent hunger", "relief or deterioration", "child distress change", "unexpected outcome")


class Net:
    """The weights of every brain part of every villager, side by side.
    Row s is the SELF part of the villager in slot s, row N+s is its CARE part.
    Each part is a 2-hidden-layer tanh network; the SELF part simply cannot see
    the senses about children (its inputs for them are always zero)."""

    def __init__(self, n_rows, n_in, hidden, n_act):
        h1, h2 = hidden
        self.A = n_act
        self.layout = [(n_in, h1), (h1,), (h1, h2), (h2,), (h2, n_act), (n_act,)]
        self.sizes = [int(np.prod(s)) for s in self.layout]
        P = sum(self.sizes)
        f32 = np.float32
        self.theta = np.zeros((n_rows, P), f32)    # the networks themselves
        self.target = np.zeros((n_rows, P), f32)   # slowly-following copies, for stable learning
        self.m = np.zeros((n_rows, P), f32)        # optimiser bookkeeping
        self.v = np.zeros((n_rows, P), f32)

    def unpack(self, flat):
        k = flat.shape[0]
        out, o = [], 0
        for shape, size in zip(self.layout, self.sizes):
            out.append(flat[:, o:o + size].reshape((k,) + shape))
            o += size
        return out

    @staticmethod
    def forward(params, x):
        W1, b1, W2, b2, W3, b3 = params
        a1 = np.tanh(x @ W1 + b1[:, None, :])
        a2 = np.tanh(a1 @ W2 + b2[:, None, :])
        return a2 @ W3 + b3[:, None, :], (x, a1, a2)

    def reset(self, row, rng, memory=None, extra_rng=None):
        parts = []
        for i, shape in enumerate(self.layout):
            if i == 0 and memory is not None:
                # Identical original weights and world RNG stream in matched phase runs.
                base, h = memory.start, shape[1]
                parts.append(rng.normal(0, 1 / np.sqrt(base), (base, h)).ravel())
                parts.append(extra_rng.normal(0, 1 / np.sqrt(shape[0]), (shape[0]-base, h)).ravel())
                continue
            if len(shape) == 2:
                std = 1.0 / np.sqrt(shape[0])
                if shape[1] == self.A:
                    std *= 0.1
                parts.append(rng.normal(0, std, shape).ravel())
            else:
                parts.append(np.zeros(shape))
        self.theta[row] = np.concatenate(parts)
        self.target[row] = self.theta[row]
        self.m[row] = 0
        self.v[row] = 0

    @staticmethod
    def gradient(params, cache, dq):
        x, a1, a2 = cache
        W1, b1, W2, b2, W3, b3 = params
        k = dq.shape[0]
        gW3 = a2.transpose(0, 2, 1) @ dq
        gb3 = dq.sum(1)
        dz2 = (dq @ W3.transpose(0, 2, 1)) * (1.0 - a2 * a2)
        gW2 = a1.transpose(0, 2, 1) @ dz2
        gb2 = dz2.sum(1)
        dz1 = (dz2 @ W2.transpose(0, 2, 1)) * (1.0 - a1 * a1)
        gW1 = x.transpose(0, 2, 1) @ dz1
        gb1 = dz1.sum(1)
        return np.concatenate([gW1.reshape(k, -1), gb1, gW2.reshape(k, -1), gb2,
                               gW3.reshape(k, -1), gb3], axis=1)


class Brains:
    N_FEELINGS = 2   # 0 = own hunger and cold, 1 = children's hunger (empathy)

    def __init__(self, n_slots, n_in, branches, self_inputs, cfg, rng):
        self.cfg, self.rng = cfg, rng
        self.branches = [int(b) for b in branches]          # options per choice
        self.offsets = [int(o) for o in np.cumsum([0] + self.branches[:-1])]
        self.NB = len(self.branches)
        n_act = sum(self.branches)
        self.N, self.I, self.A = n_slots, n_in, n_act
        self.phase = cfg.BRAIN_PHASE
        if self.phase not in range(len(PHASES)) or min(cfg.WORKING_TURNS, cfg.MODEL_HIDDEN, cfg.PLAN_HORIZON,
                                            cfg.PLAN_INTERVAL, cfg.PLAN_MIN_SAMPLES, cfg.PLAN_WIDTH) < 1:
            raise ValueError(f"Use phase 0–{len(PHASES)-1} and positive memory, model and planning sizes")
        if (cfg.INTENT_ERROR <= 0 or cfg.SALIENT_CAPACITY < 1 or cfg.SALIENT_REPLAY < 0
                or not 0 <= cfg.EMERGENCY_HUNGER <= 1):
            raise ValueError("Invalid intention, emergency or memory settings")
        if not (0 <= cfg.PLAN_WEIGHT <= 1 and 0 < cfg.MODEL_RATE <= 1 and 0 < cfg.MODEL_ERROR_RATE <= 1):
            raise ValueError("Invalid prediction rate or planning weight")
        self.memory = WorkingMemory(n_slots, n_in, branches[0], cfg) if self.phase else None
        self.model = Dynamics(n_slots, branches[0], self.memory, cfg) if self.phase >= 2 else None
        self.intentions = Intentions(n_slots, cfg.PLAN_HORIZON) if self.phase >= 3 else None
        self.net = Net(2 * n_slots, n_in, cfg.HIDDEN, n_act)
        self.self_mask = np.zeros(n_in, np.float32)
        self.self_mask[list(self_inputs)] = 1.0
        self.appeal = np.ones(n_act)      # how often curiosity picks each option, compared with the others
        N, f32 = n_slots, np.float32
        self.t = np.zeros(N, np.int64)
        self.experience = np.zeros(N, np.int64)   # own decisions made so far

        self.CR, self.CL = cfg.MEMORY_RECENT, cfg.MEMORY_LIFELONG
        self.CS = cfg.SALIENT_CAPACITY if self.phase >= 6 else 0
        self.significant = np.zeros((N, len(SALIENT_KINDS)), np.int64)
        self.replayed = np.zeros(N, np.int64)
        C, D = self.CR + self.CL + self.CS * len(SALIENT_KINDS), cfg.WATCH_MEMORY_SIZE
        # own experiences: slots [0, CR) hold the most recent ones, slots [CR, CR+CL) hold
        # a random sample of the villager's whole life (so old lessons are not forgotten)
        f16 = np.float16   # senses are stored compactly (they are all small numbers)
        self.r_obs = np.zeros((N, C, n_in), f16)
        self.r_act = np.zeros((N, C, self.NB), np.int16)
        self.r_rew = np.zeros((N, C, self.N_FEELINGS), f32)
        self.r_next = np.zeros((N, C, n_in), f16)
        self.r_nmask = np.zeros((N, C, n_act), bool)
        self.r_disc = np.zeros((N, C), f32)   # discount to apply to the value of where I ended up
        self.r_pos = np.zeros(N, np.int64)
        self.r_count = np.zeros(N, np.int64)
        self.l_count = np.zeros(N, np.int64)
        self.n_seen = np.zeros(N, np.int64)
        # things watched (children only)
        self.d_obs = np.zeros((N, D, n_in), f16)
        self.d_act = np.zeros((N, D, self.NB), np.int16)
        self.d_mask = np.zeros((N, D, n_act), bool)
        self.d_pos = np.zeros(N, np.int64)
        self.d_count = np.zeros(N, np.int64)

    def new_brain(self, s, extra_rng=None):
        """Give slot s a brand-new random brain and wipe its memories."""
        if extra_rng is None:
            extra_rng = self.rng
        self.net.reset(s, self.rng, self.memory, extra_rng)
        self.net.reset(self.N + s, self.rng, self.memory, extra_rng)
        if self.memory is not None:
            self.memory.recent[s] = 0
        if self.model is not None:
            self.model.reset(s, extra_rng)
        if self.intentions is not None:
            self.intentions.reset(s)
        self.significant[s] = self.replayed[s] = 0
        self.t[s] = 0
        self.experience[s] = 0
        self.r_pos[s] = self.r_count[s] = 0
        self.l_count[s] = self.n_seen[s] = 0
        self.d_pos[s] = self.d_count[s] = 0

    # ----------------------------------------------------------- thinking
    def _quick(self):
        """The fast version of these brains (see fast.py), or None to use the plain one below."""
        f = getattr(self, "_fast", False)
        if f is False:      # first use, or just loaded from a saved world
            f = self._fast = fast.FastBrains(self) if fast.AVAILABLE and self.use_fast else None
        return f

    use_fast = True

    def __getstate__(self):
        d = self.__dict__.copy()
        d.pop("_fast", None)     # only borrows the arrays above: never saved
        d.pop("main_decision", None)  # consumed on the same turn by the history recorder
        d.pop("planning", None)
        return d

    def _both(self, slots):
        return np.concatenate([slots, self.N + slots])

    def _split_inputs(self, x):
        return np.concatenate([x * self.self_mask, x], axis=0)

    def values(self, slots, obs):
        f = self._quick()
        if f:
            return f.values(slots, obs)
        net = self.net
        q, _ = net.forward(net.unpack(net.theta[self._both(slots)]), self._split_inputs(obs[:, None, :]))
        k = len(slots)
        return q[:k, 0] + q[k:, 0]

    def choose(self, slots, obs, mask, curiosity):
        """One choice per branch: the best-looking allowed option, or (with the chance
        `curiosity`, drawn separately for each branch) a random allowed one."""
        qv = self.values(slots, obs)
        k = len(slots)
        out = np.zeros((k, self.NB), np.int64)
        for b, (o, n) in enumerate(zip(self.offsets, self.branches)):
            m = mask[:, o:o + n]
            random_pick = np.where(m, self.rng.random(m.shape) ** (1.0 / self.appeal[o:o + n]), -1.0).argmax(1)
            explore = self.rng.random(k) < curiosity
            scores = qv[:, o:o + n]
            if b == 0 and self.phase >= 3:
                self.planning = plan(self, slots, obs, m, scores, explore)
            greedy = np.where(m, scores, -np.inf).argmax(1)
            out[:, b] = np.where(explore, random_pick, greedy)
            if b == 0:
                if self.intentions is not None:
                    self.intentions.choose(slots, out[:, b])
                # Keep the actual scores, without another network pass or random draw.
                self.main_decision = (qv[:, o:o + n], greedy, explore)
        return out

    # ---------------------------------------------------------- remembering
    def remember(self, slots, obs, act, rew, nxt, nmask, disc):
        if len(slots) == 0:
            return
        CR, CL = self.CR, self.CL
        self.n_seen[slots] += 1
        # lifelong sample (reservoir sampling: every moment of life equally likely to be kept)
        lc, ns = self.l_count[slots], self.n_seen[slots]
        filling = lc < CL
        replace = ~filling & (self.rng.random(len(slots)) < CL / np.maximum(ns, 1))
        lpos = np.where(filling, lc, self.rng.integers(0, CL, len(slots)))
        keep = filling | replace
        self.l_count[slots] = np.minimum(lc + 1, CL)
        writes = [(self.r_pos[slots], np.ones(len(slots), bool)), (CR + lpos, keep)]
        if self.CS:
            # Separate reservoirs prevent common surprises from evicting every
            # emergency. A transition gets one category and its unmodified reward.
            cfg = self.cfg
            threshold = cfg.FEELING_SCALE * cfg.SALIENT_CHANGE
            kind = np.select([np.maximum(obs[:, 0], nxt[:, 0]) >= cfg.EMERGENCY_HUNGER,
                              np.abs(rew[:, 1]) >= threshold, np.abs(rew[:, 0]) >= threshold,
                              self.model.surprise[slots] >= cfg.SALIENT_SURPRISE], [0, 2, 1, 3], -1)
            valid = kind >= 0
            self.significant[slots[valid], kind[valid]] += 1
            seen = self.significant[slots, kind]
            pos = np.where(seen <= self.CS, seen - 1, (self.rng.random(len(slots))*seen).astype(int))
            writes.append((CR + CL + kind*self.CS + pos, valid & (pos < self.CS)))
        for pos, sel in writes:
            ss, pp = slots[sel], pos[sel]
            self.r_obs[ss, pp] = obs[sel]
            self.r_act[ss, pp] = act[sel]
            self.r_rew[ss, pp] = rew[sel]
            self.r_next[ss, pp] = nxt[sel]
            self.r_nmask[ss, pp] = nmask[sel]
            self.r_disc[ss, pp] = disc[sel]
        p = self.r_pos[slots]
        self.r_pos[slots] = (p + 1) % CR
        self.r_count[slots] = np.minimum(self.r_count[slots] + 1, CR)

    def watch(self, slots, obs, act, mask):
        if len(slots) == 0:
            return
        D = self.cfg.WATCH_MEMORY_SIZE
        p = self.d_pos[slots]
        self.d_obs[slots, p] = obs
        if self.memory is not None:
            # A child cannot see inside a parent's working memory.
            self.d_obs[slots, p, self.memory.elapsed:] = 0
        self.d_act[slots, p] = act
        self.d_mask[slots, p] = mask
        self.d_pos[slots] = (p + 1) % D
        self.d_count[slots] = np.minimum(self.d_count[slots] + 1, D)

    # ------------------------------------------------------------- learning
    def learn(self, slots, w_own, w_watch):
        """One learning step for each brain in `slots`.
        w_own:   weight of learning from own experience (0 or 1)
        w_watch: weight of learning from watching parents (children only)"""
        k = len(slots)
        if k == 0:
            return
        cfg, rng = self.cfg, self.rng
        B = cfg.BATCH

        # which memories to replay, and which watched moments

        cnt = np.maximum(self.r_count[slots], 1)
        ii = (rng.random((k, B)) * cnt[:, None]).astype(np.int64)
        lcnt = self.l_count[slots]
        half = B // 2
        li = self.CR + (rng.random((k, B - half)) * np.maximum(lcnt, 1)[:, None]).astype(np.int64)
        ii[:, half:] = np.where(lcnt[:, None] > 0, li, ii[:, half:])
        if self.CS:
            self._replay_significant(slots, ii, w_own)
        dcnt = np.maximum(self.d_count[slots], 1)
        jj = (rng.random((k, B)) * dcnt[:, None]).astype(np.int64)

        # how big a step to take (a young brain learns fast, an experienced one settles down)
        lr0 = cfg.LEARNING_RATE_LATE + (cfg.LEARNING_RATE - cfg.LEARNING_RATE_LATE) * np.exp(
            -self.experience[slots] / cfg.LEARNING_RATE_FADE)
        t = self.t[slots] + 1
        self.t[slots] = t
        lr = lr0 * np.sqrt(1 - self.BETA2 ** t) / (1 - self.BETA1 ** t)

        f = self._quick()
        if f:
            f.learn(slots, ii, jj, w_own, w_watch, lr)
        else:
            self._learn_plain(slots, ii, jj, w_own, w_watch, lr)

    def _replay_significant(self, slots, ii, w_own):
        """Replace a bounded share of the random lifetime sample in both backends."""
        limit = min(self.cfg.SALIENT_REPLAY, ii.shape[1] // 2)
        if not limit:
            return
        counts = np.minimum(self.significant[slots], self.CS)
        # Sample across represented categories. A lone surprising turn should
        # not immediately dominate training, so ramp up as memories accumulate.
        n = counts.sum(1)
        take = np.minimum(limit, n // 8) * (w_own > 0)
        self.replayed[slots] += take
        weights = np.sqrt(counts).cumsum(1)
        draw = self.rng.random((len(slots), limit)) * weights[:, -1:]
        group = (draw[:, :, None] >= weights[:, None, :-1]).sum(2)
        size = np.take_along_axis(counts, group, axis=1)
        offset = (self.rng.random(size.shape)*size).astype(int)
        sample = self.CR + self.CL + group*self.CS + offset
        ii[:, -limit:] = np.where(np.arange(limit) < take[:, None], sample, ii[:, -limit:])

    BETA1, BETA2 = 0.9, 0.999    # the Adam optimiser's memory (also in fast.py)

    def _learn_plain(self, slots, ii, jj, w_own, w_watch, lr):
        cfg, B, k = self.cfg, self.cfg.BATCH, len(slots)
        rows = slots[:, None]
        s, a = self.r_obs[rows, ii].astype(np.float32), self.r_act[rows, ii].astype(np.int64)
        r, s2 = self.r_rew[rows, ii], self.r_next[rows, ii].astype(np.float32)
        nm, dc = self.r_nmask[rows, ii], self.r_disc[rows, ii]

        ds, da, dm = (self.d_obs[rows, jj].astype(np.float32), self.d_act[rows, jj].astype(np.int64),
                      self.d_mask[rows, jj])
        net, both = self.net, self._both(slots)
        P, T = net.unpack(net.theta[both]), net.unpack(net.target[both])
        # one pass for both parts over: own memories | watched moments | where I ended up
        X = self._split_inputs(np.concatenate([s, ds, s2], axis=1))
        q, cache = net.forward(P, X)
        qT, _ = net.forward(T, self._split_inputs(s2))
        q_tot = q[:k] + q[k:]

        y_now = np.concatenate([r[..., 0], r[..., 1]])
        dc2 = np.concatenate([dc, dc])
        w2 = np.concatenate([w_own, w_own])
        gw = ((w_watch[:, None] / B) * np.ones((k, B)))[..., None].astype(np.float32)
        dq = np.zeros(q.shape, np.float32)
        for b, (o, n) in enumerate(zip(self.offsets, self.branches)):
            sl = slice(o, o + n)
            # where I ended up: which option of this choice would the whole brain pick there?
            best_next = np.where(nm[..., sl], q_tot[:, 2 * B:, sl], -1e9).argmax(-1)
            best2 = np.concatenate([best_next, best_next])
            qn = np.take_along_axis(qT[..., sl], best2[..., None], -1)[..., 0]
            y = y_now + dc2 * qn
            ab = np.concatenate([a[..., b], a[..., b]])
            qsa = np.take_along_axis(q[:, :B, sl], ab[..., None], -1)[..., 0]
            g_own = (np.clip(qsa - y, -cfg.SURPRISE_LIMIT, cfg.SURPRISE_LIMIT) * (w2[:, None] / B)).astype(np.float32)
            np.put_along_axis(dq[:, :B], (o + ab)[..., None], g_own[..., None], -1)

            # watching: make the parent's choice the preferred one in the parent's situation
            q_watch = q_tot[:, B:2 * B, sl]
            da_b = da[..., b]
            is_demo = np.arange(n)[None, None, :] == da_b[..., None]
            aug = np.where(dm[..., sl], q_watch + np.where(is_demo, 0.0, cfg.IMITATION_MARGIN), -1e9)
            top = aug.argmax(-1)
            dq_watch = np.zeros((k, B, n), np.float32)
            np.put_along_axis(dq_watch, top[..., None], gw, -1)
            cur = np.take_along_axis(dq_watch, da_b[..., None], -1)
            np.put_along_axis(dq_watch, da_b[..., None], cur - gw, -1)
            dq[:k, B:2 * B, sl] = dq_watch
            dq[k:, B:2 * B, sl] = dq_watch

        g = net.gradient(P, cache, dq)
        norm = np.sqrt((g * g).sum(1, keepdims=True))
        g *= np.minimum(1.0, cfg.GRAD_CLIP / (norm + 1e-8))

        # Adam optimiser
        b1_, b2_ = self.BETA1, self.BETA2
        lr = np.concatenate([lr, lr])[:, None]
        m = b1_ * net.m[both] + (1 - b1_) * g
        v = b2_ * net.v[both] + (1 - b2_) * g * g
        th = net.theta[both] - (lr * m / (np.sqrt(v) + 1e-8)).astype(np.float32)
        net.theta[both], net.m[both], net.v[both] = th, m, v
        tg = net.target[both]
        net.target[both] = tg + cfg.TARGET_SMOOTHING * (th - tg)
