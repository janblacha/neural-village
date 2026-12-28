"""Personal working memory and supervised dynamics. No access to world state or rewards."""
import numpy as np


TRACE = ("action bit 1", "action bit 2", "action bit 3", "action bit 4", "action bit 5",
         "place bit 1", "place bit 2", "change in reserves", "change in bag", "change in stomach")
EXTRA = ("stomach fullness", "mean perceived child discomfort", "a child here has stomach room",
         "time without a meal")
PLACE = np.array([1, 2, 3, 13])
FOOD, AGE, ENERGY, COLD = 4, 5, 9, 20
PHASES = ("Original learner", "Working memory", "One-step forecasts", "Lookahead",
          "Confidence-weighted planning", "Selective planning", "Persistent planning",
          "Food conservation in forecasts", "Planning near exhaustion")
ERROR_FIELDS = ("bag", "reserves", "stomach", "cold", "child_discomfort")


def summary(rows, ticks_per_year):
    """Pool counts before dividing, including years with no decisions or deaths."""
    def ratio(a, b):
        return float(a / b) if b else None

    def count(field):
        return sum(row["thinking"][field] for row in rows)

    deaths = sum(row["starved_child"] + row["starved_adult"] for row in rows)
    severe = sum(row["famished"] for row in rows)
    carrying = sum(row["famished_with_food"] for row in rows)
    planned, decisions = count("planned"), count("decisions")
    result = dict(decisions=decisions, planned=planned, changed=count("changed"),
                  changed_share=ratio(count("changed"), decisions),
                  average_depth=ratio(count("plan_depth"), planned),
                  confidence=ratio(count("plan_confidence"), planned),
                  food_trips=count("food_trips"), meals_per_trip=ratio(count("trip_gain"), count("food_trips")),
                  loop_turns=count("loop_turns"), loop_share=ratio(count("loop_turns"), decisions),
                  eat_available=count("eat_available"), eat_skipped=count("eat_skipped"),
                  skipped_share=ratio(count("eat_skipped"), count("eat_available")),
                  severe_turns=severe, severe_with_food=carrying,
                  severe_per_1000=ratio(1000 * severe, decisions),
                  person_years=count("exposure_ticks") / ticks_per_year,
                  starvation_per_1000=ratio(1000 * deaths * ticks_per_year, count("exposure_ticks")))
    totals = np.sum([r["thinking"]["forecasts"] for r in rows], axis=0)
    result["by_age"] = []
    for key in ("emergencies", "emergency_searches", "continued", "intent_changed", "abandoned",
                "low_reserve_searches", "protected_plans"):
        result[key] = sum(row["thinking"].get(key, 0) for row in rows)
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
        if cfg.BRAIN_PHASE >= 7:
            from .forecast import project_food
            ate = project_food(cfg, m, key[1], key[2], obs, nxt)
        else:
            ate = raw[:, -1] >= 0.5
        nxt[:, 0] = (cfg.HUNGER_FROM_STOMACH * (1 - nxt[:, m.full])
                     + (1 - cfg.HUNGER_FROM_STOMACH) * (1 - nxt[:, ENERGY]))
        nxt[:, 21:m.start] = 0  # cannot anticipate new neighbours, offers or sounds
        nxt[dest != 0, 15:17] = 0
        m.advance(obs, nxt, key[2], key[1], ate)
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


# Rows are compact enough to keep the winning path alongside each death history.
PATH_FIELDS = ("option", "from_place", "destination", "hunger", "bag_fraction", "stomach_fraction",
               "reserves", "cold", "child_discomfort", "relief", "confidence", "habit_gap")
PATH_STATUS = ("none", "new", "continued", "unavailable", "surprise", "revalued",
               "explored", "copied", "unselected", "emergency without evidence", "protected")
NEW, CONTINUE, ILLEGAL, MISMATCH, REVALUED, EXPLORE, COPIED, UNSELECTED, UNKNOWN, PROTECTED = range(1, 11)


def habit_weight(cfg, memory, obs):
    """Reduce reliance on long-run Q values as usable energy runs low.

    Both fuel and expenditure are in adult-equivalent meals, so body size
    cancels. Food in a bag cannot pay the next tick's energy cost.
    """
    peak = max(cfg.BURN_REST, cfg.BURN_WALK, cfg.BURN_GATHER, cfg.BURN_HUNT, cfg.BURN_MINE)
    budget = cfg.PLAN_HORIZON * peak * (1 + cfg.COLD_BURN)
    if budget <= 0:
        return np.ones(len(obs), np.float32)
    fuel = obs[:, ENERGY] * cfg.ENERGY_MAX + obs[:, memory.full] * cfg.STOMACH_SIZE
    return np.clip(fuel / budget - 1, 0, 1)


class Intentions:
    """Per-person winning trajectory. A cursor advances only after execution."""
    def __init__(self, n, horizon):
        self.path = np.zeros((n, horizon, len(PATH_FIELDS)), np.float32)
        self.length = np.zeros(n, np.int32)
        self.cursor = np.zeros(n, np.int32)
        self.status = np.zeros(n, np.int8)
        self.emergency = np.zeros(n, bool)
        self.low_reserve = np.zeros(n, bool)
        self.fresh = np.zeros(n, bool)

    def reset(self, slot):
        self.length[slot] = self.cursor[slot] = self.status[slot] = 0
        self.fresh[slot] = self.emergency[slot] = False
        if hasattr(self, "low_reserve"):  # v0.07 phase-6 checkpoints
            self.low_reserve[slot] = False
        self.path[slot] = 0

    def prepare(self, brains, slots, obs, allowed, ranked, consider, explore):
        cfg, m = brains.cfg, brains.memory
        emergency = (brains.phase >= 6) & (obs[:, 0] >= cfg.EMERGENCY_HUNGER)
        self.emergency[slots] = emergency
        if brains.phase >= 8:
            self.low_reserve[slots] = False
        self.fresh[slots] = False
        self.status[slots] = 0
        consider |= emergency
        active = (self.cursor[slots] < self.length[slots]) & (brains.phase >= 6)
        self.status[slots[active & explore]] = EXPLORE
        self.length[slots[consider | explore | ~active]] = 0
        self.status[slots[emergency]] = UNKNOWN
        i = np.flatnonzero(active & ~consider & ~explore)
        if not len(i):
            return
        s = slots[i]
        at = self.cursor[s]
        before, step = self.path[s, at-1], self.path[s, at]
        a = step[:, 0].astype(int)
        # Compare actual senses to the original forecast, not a new prediction
        # from a network that has just been trained on the outcome.
        delta = np.abs(obs[i][:, [0, FOOD, m.full, ENERGY, COLD, m.care]] - before[:, 3:9])
        error = delta.sum(1) + 7 * delta[:, 3]
        mismatch = (obs[i][:, PLACE].argmax(1) != before[:, 2]) | (error > cfg.INTENT_ERROR)
        # The planner already considered the habitual preference. Abandon the
        # step if a competing choice has gained appreciably since the forecast.
        gap = ranked[i].max(1) - ranked[i, a]
        margin = cfg.INTENT_MARGIN * step[:, 10] * (1 - error / cfg.INTENT_ERROR)
        reason = np.select([~allowed[i, a], mismatch, gap > step[:, 11] + margin],
                           [ILLEGAL, MISMATCH, REVALUED], default=CONTINUE)
        self.status[s] = reason
        self.length[s[reason != CONTINUE]] = 0

    def choose(self, slots, choice):
        follow = self.status[slots] == CONTINUE
        s = slots[follow]
        choice[follow] = self.path[s, self.cursor[s], 0].astype(int)

    def executed(self, slots, copied):
        """Retain the attempted path for this turn's log even on an override."""
        self.status[slots[copied & (self.length[slots] > 0)]] = COPIED
        used = ((self.status[slots] == NEW) | (self.status[slots] == CONTINUE)
                | (self.status[slots] == PROTECTED))
        self.cursor[slots[used]] += 1
        self.length[slots[~used]] = 0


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
    book = brains.intentions
    if brains.phase >= 5:
        # Revisit settled habits periodically, sooner on near ties or surprises.
        exp = brains.experience[slots]
        top = np.partition(ranked, -2, axis=1)[:, -2:]
        uncertain = (top[:, 1] - top[:, 0] <= cfg.PLAN_CLOSE) | (model.surprise[slots] > 0.25)
        consider &= ((exp % cfg.PLAN_INTERVAL == 0)
                     | (uncertain & (exp % max(1, cfg.PLAN_INTERVAL // 2) == 0)))
    book.prepare(brains, slots, obs, allowed, ranked, consider, explore)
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
    # Fix the weight at the real state for the whole search. Otherwise one
    # branch can improve its score just by changing how values are scaled.
    reliance = None
    if brains.phase >= 8 and book.emergency[slots].any():
        scale = np.where(book.emergency[slots], habit_weight(cfg, m, obs), 1)
        if np.any(scale[rows] < 1):
            reliance = scale[rows]
            book.low_reserve[owner] = reliance < 1
            # Unmodelled actions compete on the same scale as modelled ones.
            active = np.unique(rows)
            scores[active] *= scale[active, None]
    total = np.zeros(len(rows), np.float32)
    multiplier = np.ones_like(total)
    confidence = model.confidence((owner, loc[rows], first))
    # A path can end early at depleted reserves or a place with no supported
    # continuations. Keep its final value in competition with longer paths.
    finished = np.full(len(rows), -np.inf, np.float32)
    root_depth = np.zeros(len(rows), np.int32)
    routes = np.zeros((len(rows), cfg.PLAN_HORIZON, len(PATH_FIELDS)), np.float32)
    lengths = np.zeros(len(rows), np.int32)
    stopped_routes = np.zeros_like(routes)
    stopped_lengths = np.zeros_like(lengths)
    # Keep prefixes only for beams surviving pruning. Each expanded candidate
    # points to its parent, so sorting can never splice two paths together.
    prefix = parent = None
    gap = ranked[rows].max(1) - base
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
        if reliance is None:
            habit_term, continuation = base, leaf
        else:
            habit_term, continuation = base * reliance[roots], leaf * reliance[roots]
        total += multiplier * ((1 - weight)*habit_term + weight*relief)
        multiplier *= weight * cfg.DISCOUNT
        value = total + multiplier * continuation

        # Stable ties follow action order. Keep the highest valued paths per root.
        order = np.lexsort((-value, roots))
        sorted_roots = roots[order]
        indices = np.arange(len(order))
        start = np.r_[True, sorted_roots[1:] != sorted_roots[:-1]]
        rank = indices - np.maximum.accumulate(np.where(start, indices, 0))
        best = order[start]
        r = roots[best]
        chosen = best[value[best] > finished[r]]
        winners = roots[chosen]
        earlier = r[value[best] <= finished[r]]
        routes[earlier] = stopped_routes[earlier]
        lengths[earlier] = stopped_lengths[earlier]
        frame = np.column_stack((action, key[1], nxt[:, PLACE].argmax(1),
                                 nxt[:, [0, FOOD, m.full, ENERGY, COLD, m.care]],
                                 relief, model.confidence(key), gap)).astype(np.float32)
        if step:
            routes[winners, :step] = prefix[parent[chosen]]
        routes[winners, step] = frame[chosen]
        lengths[winners] = step + 1
        scores[rows[r], first[r]] = np.maximum(value[best], finished[r])
        root_depth[r] = step + 1
        if step + 1 == cfg.PLAN_HORIZON:
            break
        keep = order[rank < cfg.PLAN_WIDTH]
        current = frame[keep, None]
        prefix = np.concatenate((prefix[parent[keep]], current), axis=1) if step else current
        place = nxt[keep][:, PLACE].argmax(1)
        known = model.count[owner[keep], place] >= cfg.PLAN_MIN_SAMPLES
        extend = legal[keep] & known & alive[keep, None]
        stops = np.flatnonzero(~extend.any(1))
        if len(stops):
            # A runner-up can stop before the current winner. Retain the
            # stopped path separately in case the winner later loses value.
            sr = roots[keep[stops]]
            first_stop = stops[np.r_[True, np.diff(sr) != 0]]
            improved = first_stop[value[keep[first_stop]] > finished[roots[keep[first_stop]]]]
            ended = roots[keep[improved]]
            finished[ended] = value[keep[improved]]
            stopped_lengths[ended] = step + 1
            stopped_routes[ended, :step+1] = prefix[improved]
        parent, action = np.nonzero(extend)
        if not len(parent):
            break
        idx = keep[parent]
        owner, state, roots = owner[idx], nxt[idx], roots[idx]
        total, multiplier, base = total[idx], multiplier[idx], q[idx, action]
        gap = leaf[idx] - base

    # An unmodelled legal action can still win on habit. Log the best simulated
    # alternative in that case, without committing the villager to following it.
    order = np.lexsort((first, -scores[rows, first], rows))
    best = order[np.r_[True, np.diff(rows[order]) != 0]]
    i = rows[best]
    ss = slots[i]
    winner = np.where(allowed[i], scores[i], -np.inf).argmax(1)
    book.path[ss, :cfg.PLAN_HORIZON] = routes[best]
    book.length[ss] = lengths[best]
    book.cursor[ss] = 0
    book.fresh[ss] = True
    book.status[ss] = np.where(explore[i], EXPLORE, np.where(first[best] == winner, NEW, UNSELECTED))
    if reliance is not None:
        # A random main choice may interrupt a credible recovery. Only defer
        # it at critical reserves, when the chosen path actually restores
        # usable energy and stays alive. No action gets special treatment.
        route = routes[best]
        valid = np.arange(cfg.PLAN_HORIZON) < lengths[best, None]
        now = obs[i, ENERGY] * cfg.ENERGY_MAX + obs[i, m.full] * cfg.STOMACH_SIZE
        fuel = route[:, :, 6] * cfg.ENERGY_MAX + route[:, :, 5] * cfg.STOMACH_SIZE
        recovers = (valid & (fuel > now[:, None])).any(1)
        survives = (~valid | (route[:, :, 6] > 0)).all(1)
        protect = explore[i] & (reliance[best] == 0) & (first[best] == winner) & recovers & survives
        explore[i[protect]] = False
        book.status[ss[protect]] = PROTECTED
    np.maximum.at(depth, rows, root_depth)
    # Mean reliability over the first moves actually evaluated.
    np.add.at(trust, rows, confidence)
    trust /= np.maximum(1, np.bincount(rows, minlength=len(slots)))
    return habit, depth, trust
