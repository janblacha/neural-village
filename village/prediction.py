"""Personal working memory and supervised dynamics. No access to world state or rewards."""
import numpy as np


TRACE = ("action bit 1", "action bit 2", "action bit 3", "action bit 4", "action bit 5",
         "place bit 1", "place bit 2", "change in reserves", "change in bag", "change in stomach")
EXTRA = ("stomach fullness", "mean perceived child discomfort", "a child here has stomach room",
         "time without a meal")
PLACE = np.array([1, 2, 3, 13])
FOOD, AGE, ENERGY, COLD = 4, 5, 9, 20
PHASES = ("Original learner", "Working memory", "One-step forecasts", "Lookahead",
          "Confidence-weighted planning", "Selective planning")
ERROR_FIELDS = ("bag", "reserves", "stomach", "cold", "child_discomfort")


def summary(rows, ticks_per_year):
    """Pool counts before dividing, including years with no decisions or deaths."""
    def ratio(a, b):
        return float(a / b) if b else None

    def count(field):
        return sum(row["thinking"][field] for row in rows)

    deaths = sum(row["starved_child"] + row["starved_adult"] for row in rows)
    planned, decisions = count("planned"), count("decisions")
    result = dict(decisions=decisions, planned=planned, changed=count("changed"),
                  changed_share=ratio(count("changed"), decisions),
                  average_depth=ratio(count("plan_depth"), planned),
                  confidence=ratio(count("plan_confidence"), planned),
                  food_trips=count("food_trips"), meals_per_trip=ratio(count("trip_gain"), count("food_trips")),
                  loop_turns=count("loop_turns"), loop_share=ratio(count("loop_turns"), decisions),
                  eat_available=count("eat_available"), eat_skipped=count("eat_skipped"),
                  skipped_share=ratio(count("eat_skipped"), count("eat_available")),
                  starvation_per_1000=ratio(1000 * deaths * ticks_per_year, count("exposure_ticks")))
    totals = np.sum([r["thinking"]["forecasts"] for r in rows], axis=0)
    result["by_age"] = []
    for n, correct, *errors in totals:
        result["by_age"].append(dict(samples=int(n), destination_accuracy=ratio(correct, n),
                                     mae={name: ratio(e, n) for name, e in zip(ERROR_FIELDS, errors)}))
    return result


def extra_senses(cfg):
    if not cfg.BRAIN_PHASE:
        return []
    return list(EXTRA) + [f"{i} turns ago · {item}" for i in range(1, cfg.WORKING_TURNS + 1)
                          for item in TRACE]


class WorkingMemory:
    """The same shift register is used for real experiences and private imagined copies."""
    def __init__(self, n, inputs, actions, cfg):
        length = len(extra_senses(cfg))
        self.start = inputs - length
        self.full, self.care, self.here, self.elapsed = range(self.start, self.start + 4)
        self.history = self.elapsed + 1
        self.recent = np.zeros((n, length - 3), np.float32)  # elapsed, then newest first
        self.day = cfg.TICKS_PER_DAY
        # A compact categorical code. Zeroes denote missing history, including at birth.
        def bits(n, width):
            return (0.12 * (2 * ((np.arange(n)[:, None] >> np.arange(width)) & 1) - 1)).astype(np.float32)
        self.actions = bits(actions, 5)
        self.places = bits(len(PLACE), 2)

    def advance(self, old, new, action, place, ate):
        i = self.history
        new[:, self.elapsed] = np.where(ate, 0, np.minimum(1, old[:, self.elapsed] + 1 / (8 * self.day)))
        new[:, i + len(TRACE):] = old[:, i:-len(TRACE)]
        new[:, i:i+5] = self.actions[action]
        new[:, i+5:i+7] = self.places[place]
        new[:, i+7] = (new[:, ENERGY] - old[:, ENERGY]) * 16
        new[:, i+8] = new[:, FOOD] - old[:, FOOD]
        new[:, i+9] = new[:, self.full] - old[:, self.full]

    def record(self, slots, old, action, place, reserves, bag, fullness, ate):
        new = np.empty_like(old)
        new[:, ENERGY], new[:, FOOD], new[:, self.full] = reserves, bag, fullness
        self.advance(old, new, action, place, ate)
        self.recent[slots] = new[:, self.elapsed:]


class Dynamics:
    """One tanh net per person with a separate readout per (place, main action).

    Predict changes in normalized physical senses, destination and intake. A gather
    in the forest and a gather in the garden can thus have quite different effects.
    No off-policy rollouts, parent demonstrations or Q targets enter these lessons.
    """
    def __init__(self, n, actions, memory, cfg):
        self.memory = memory
        self.fields = np.array([FOOD, ENERGY, memory.full, COLD, memory.care, 6, 7, memory.here,
                                10, 11, 12, 14, 15, 16, 17, 18, 19])
        self.d = d = len(self.fields)
        h = cfg.MODEL_HIDDEN
        # Unoccupied slots are included in checkpoints. Only initialize random
        # weights at birth, and keep unused rows deterministic.
        self.hidden = np.zeros((n, d + 2, h), np.float32)
        shape = (n, len(PLACE), actions)
        self.head = np.zeros(shape + (h + 1, d + len(PLACE) + 1), np.float32)
        self.count = np.zeros(shape, np.int64)
        self.error = np.zeros(shape, np.float32)
        self.low = np.zeros(shape + (d,), np.float32)
        self.high = np.zeros_like(self.low)
        self.surprise = np.zeros(n, np.float32)

    def reset(self, slot, rng):
        self.hidden[slot] = rng.normal(0, 0.35, self.hidden.shape[1:])
        self.head[slot] = rng.normal(0, 0.001, self.head.shape[1:])
        self.count[slot] = self.error[slot] = self.surprise[slot] = 0
        self.low[slot] = self.high[slot] = 0

    def forward(self, key, obs):
        x = np.column_stack((obs[:, self.fields], obs[:, AGE], np.ones(len(obs), np.float32)))
        hidden = np.tanh(np.einsum("ni,nij->nj", x, self.hidden[key[0]]))
        z = np.column_stack((hidden, x[:, -1]))
        weights = self.head[key]
        return np.einsum("ni,nij->nj", z, weights), (x, z, weights)

    def project(self, cfg, key, obs, raw):
        """Bound extrapolation by changes actually experienced in this context."""
        m, d = self.memory, self.d
        delta = np.clip(raw[:, :d], self.low[key], self.high[key])
        nxt = obs.copy()
        nxt[:, self.fields] = np.maximum(0, obs[:, self.fields] + delta)
        bounded = self.fields[[0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 14, 15, 16]]
        nxt[:, bounded] = np.minimum(1, nxt[:, bounded])
        nxt[:, 10] = np.minimum(nxt[:, FOOD], nxt[:, 10])
        nxt[:, m.care] = np.minimum(nxt[:, m.care], 2)
        dest = raw[:, d:d+len(PLACE)].argmax(1)
        nxt[:, PLACE] = 0
        nxt[np.arange(len(obs)), PLACE[dest]] = 1
        nxt[:, 8] = np.where(dest == key[1], np.minimum(1, obs[:, 8] + 1/16), 0)
        nxt[:, AGE] += 1 / (60 * cfg.TICKS_PER_YEAR)
        nxt[:, 0] = (cfg.HUNGER_FROM_STOMACH * (1 - nxt[:, m.full])
                     + (1 - cfg.HUNGER_FROM_STOMACH) * (1 - nxt[:, ENERGY]))
        nxt[:, 21:m.start] = 0  # cannot anticipate new neighbours, offers or sounds
        nxt[dest != 0, 15:17] = 0
        m.advance(obs, nxt, key[2], key[1], raw[:, -1] >= 0.5)
        return nxt

    def learn(self, cfg, slots, obs, action, actual, stats):
        """Score each forecast before updating it. Exactly one real transition per slot."""
        m, d = self.memory, self.d
        key = slots, obs[:, PLACE].argmax(1), action
        raw, (x, z, weights) = self.forward(key, obs)
        forecast = self.project(cfg, key, obs, raw)
        target = np.empty_like(raw)
        target[:, :d] = actual[:, self.fields] - obs[:, self.fields]
        target[:, d:-1] = actual[:, PLACE]
        target[:, -1] = actual[:, m.elapsed] == 0
        miss = (forecast[:, PLACE].argmax(1) != actual[:, PLACE].argmax(1))
        # Errors are measured in fractions of the applicable capacity, by age at choice.
        diff = np.abs(forecast[:, self.fields[:5]] - actual[:, self.fields[:5]])
        age = obs[:, AGE] * 60
        group = (age >= 10).astype(int) + (age >= cfg.ADULT_AGE)
        np.add.at(stats["forecasts"], group, np.column_stack((np.ones(len(slots)), ~miss, diff)))
        error = miss + diff[:, 0] + 8*diff[:, 1] + diff[:, 2] + diff[:, 3] + diff[:, 4]
        count = self.count[key]
        rate = np.maximum(cfg.MODEL_ERROR_RATE, 1 / (count + 1))
        self.error[key] += rate * (error - self.error[key])
        self.surprise[slots] = error
        self.count[key] += 1
        change = target[:, :d]
        self.low[key] = np.where(count[:, None], np.minimum(self.low[key], change), change)
        self.high[key] = np.where(count[:, None], np.maximum(self.high[key], change), change)

        # Normalized online gradient descent on one-step squared error. Normalizing
        # by feature power keeps an active hidden layer from taking larger steps.
        residual = target - raw
        step = cfg.MODEL_RATE / (z*z).sum(1)
        self.head[key] = weights + step[:, None, None] * z[:, :, None] * residual[:, None, :]
        dz = np.einsum("nj,nij->ni", residual, weights[:, :-1]) * (1 - z[:, :-1]**2)
        self.hidden[slots] += (step / (x*x).sum(1))[:, None, None] * x[:, :, None] * dz[:, None, :]

    def confidence(self, key):
        n = self.count[key]
        return (n / (n + 4) / (1 + 4*self.error[key])).astype(np.float32)


def drive(cfg, memory, obs):
    h = obs[:, 0]
    return h + h*h + cfg.COLD_DISCOMFORT * obs[:, COLD] + cfg.EMPATHY * obs[:, memory.care]


def plan(brains, slots, obs, allowed, scores, explore):
    """Re-rank main actions in place. Only hypothetical observations enter the beam.

    With confidence c, back up (1-c) Q(s,a) + c [r + discount V(s')].
    Carry the accumulated prefix and remaining multiplier down each path so an
    unreliable step discounts everything imagined beyond it. At a leaf, use the
    best legal habitual value. Never feed an imagined transition to replay.
    """
    from .world import imagined_mask
    cfg, model = brains.cfg, brains.model
    m, n = model.memory, scores.shape[1]
    ranked = np.where(allowed, scores, -np.inf)
    habit = ranked.argmax(1)
    depth = np.zeros(len(slots), np.int32)
    trust = np.zeros(len(slots), np.float32)
    consider = ~explore
    if brains.phase >= 5:
        # Revisit settled habits periodically, sooner on near ties or surprises.
        exp = brains.experience[slots]
        top = np.partition(ranked, -2, axis=1)[:, -2:]
        uncertain = (top[:, 1] - top[:, 0] <= cfg.PLAN_CLOSE) | (model.surprise[slots] > 0.25)
        consider &= ((exp % cfg.PLAN_INTERVAL == 0)
                     | (uncertain & (exp % max(1, cfg.PLAN_INTERVAL // 2) == 0)))
    if not consider.any():
        return habit, depth, trust

    # Each supported first action gets its own beam, even if its Q is low.
    loc = obs[:, PLACE].argmax(1)
    supported = model.count[slots, loc] >= cfg.PLAN_MIN_SAMPLES
    rows, first = np.nonzero(consider[:, None] & allowed & supported)
    if not len(rows):
        return habit, depth, trust
    roots = np.arange(len(rows))
    owner = slots[rows]
    state, action = obs[rows], first
    base = scores[rows, first]
    total = np.zeros(len(rows), np.float32)
    multiplier = np.ones_like(total)
    confidence = model.confidence((owner, loc[rows], first))
    # A path can end early at depleted reserves or a place with no supported
    # continuations. Keep its final value in competition with longer paths.
    finished = np.full(len(rows), -np.inf, np.float32)
    root_depth = np.zeros(len(rows), np.int32)
    for step in range(cfg.PLAN_HORIZON):
        key = owner, state[:, PLACE].argmax(1), action
        raw, _ = model.forward(key, state)
        nxt = model.project(cfg, key, state, raw)
        legal = imagined_mask(cfg, m, nxt, n)
        q = brains.values(owner, nxt)[:, :n]
        alive = nxt[:, ENERGY] > 0
        nxt[~alive, 0] = 1
        leaf = np.where(alive, np.where(legal, q, -np.inf).max(1), 0)
        relief = cfg.FEELING_SCALE * (drive(cfg, m, state) - drive(cfg, m, nxt))
        weight = model.confidence(key) if brains.phase >= 4 else 1.0
        if step == 0:
            weight = weight * cfg.PLAN_WEIGHT
        total += multiplier * ((1 - weight)*base + weight*relief)
        multiplier *= weight * cfg.DISCOUNT
        value = total + multiplier * leaf

        # Stable ties follow action order. Keep the highest valued paths per root.
        order = np.lexsort((-value, roots))
        sorted_roots = roots[order]
        indices = np.arange(len(order))
        start = np.r_[True, sorted_roots[1:] != sorted_roots[:-1]]
        rank = indices - np.maximum.accumulate(np.where(start, indices, 0))
        best = order[start]
        r = roots[best]
        scores[rows[r], first[r]] = np.maximum(value[best], finished[r])
        root_depth[r] = step + 1
        if step + 1 == cfg.PLAN_HORIZON:
            break
        keep = order[rank < cfg.PLAN_WIDTH]
        place = nxt[keep][:, PLACE].argmax(1)
        known = model.count[owner[keep], place] >= cfg.PLAN_MIN_SAMPLES
        extend = legal[keep] & known & alive[keep, None]
        stopped = keep[~extend.any(1)]
        np.maximum.at(finished, roots[stopped], value[stopped])
        parent, action = np.nonzero(extend)
        if not len(parent):
            break
        idx = keep[parent]
        owner, state, roots = owner[idx], nxt[idx], roots[idx]
        total, multiplier, base = total[idx], multiplier[idx], q[idx, action]

    np.maximum.at(depth, rows, root_depth)
    # Mean reliability over the first moves actually evaluated.
    np.add.at(trust, rows, confidence)
    trust /= np.maximum(1, np.bincount(rows, minlength=len(slots)))
    return habit, depth, trust
