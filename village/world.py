"""
The world: the village, the bushes, the forest, and the people in it.

The world only enforces physics and biology (bodies burn energy, bushes
regrow, babies are born to healthy couples, people age). Every choice a
villager makes comes out of its own brain.
"""
import gzip
import os
import pickle

import numpy as np

from . import names
from .brain import Brains

VILLAGE, BUSHES, FOREST = 0, 1, 2
PLACE_NAMES = ["village", "bushes", "forest"]

REST, GO_VILLAGE, GO_BUSHES, GO_FOREST, FORAGE, EAT, FEED, PLANT = range(8)
ACTION_NAMES = ["rest", "go to village", "go to bushes", "go to forest",
                "gather / hunt / harvest", "eat", "feed a child", "plant berries"]
N_ACT = 8

# Every turn a villager makes four choices at once. Talking and dealing take no time.
MAIN, SPEAK, OFFER, ACCEPT = range(4)
CHOICE_NAMES = ["main action", "what to say", "what to offer", "whether to accept an offer"]
AUDIENCES = ["the person next to me", "my family here", "everyone here"]
SOURCES = ["the person next to me", "my family", "someone else"]
# for the report's dictionary of sounds: situations of the speaker, and reactions of listeners
CONTEXTS = ["hungry", "in the village", "at the bushes", "in the forest", "carrying meat",
            "carrying berries", "a child (under 15)", "making an offer"]
REACTIONS = ACTION_NAMES + ["accept an offer", "make an offer"]

# What a villager senses (the inputs to its brain)
BASE_SENSES = [
    "my hunger",
    "I am in the village", "I am at the bushes", "I am in the forest",
    "food I am carrying",
    "my age",
    "hunger of my hungriest child",
    "hunger of my hungriest child that is here with me",
    "how long I have been in this place",
    "my body reserves (how well fed / thin I am)",
    "berries I am carrying (food that could be planted)",
    "my garden: crop still growing",
    "my garden: ripe crop waiting",
]
TRADE_SENSES = [
    "someone is next to me",
    "meat the person next to me is carrying",
    "berries the person next to me is carrying",
    "the person next to me is my family",
    "an offer is waiting for me: meat I would get",
    "an offer is waiting for me: berries I would get",
    "an offer is waiting for me: meat I would give",
    "an offer is waiting for me: berries I would give",
]
OBS_TRADE = len(BASE_SENSES)
OBS_HEARD = OBS_TRADE + len(TRADE_SENSES)
CHILD_SENSES = [6, 7]   # only the CARE part of the brain sees the children's hunger
WORLD_VERSION = 3   # a saved world can only be resumed by the version that made it


def sense_names(cfg):
    """Everything a brain senses, in order (the sounds heard come last)."""
    return BASE_SENSES + TRADE_SENSES + [f'heard "{n}" from {src}'
                                         for n in cfg.SOUND_NAMES[:cfg.N_SOUNDS] for src in SOURCES]


def branch_sizes(cfg):
    """How many options each of the four choices has."""
    side = 1 + 2 * len(cfg.TRADE_AMOUNTS)
    return [N_ACT, 1 + cfg.N_SOUNDS * len(AUDIENCES), side * side, 2]


def offer_table(cfg):
    """Row o = (meat given, berries given, meat asked for, berries asked for) of offer option o.
    Option 0 gives and asks nothing: it means "no offer"."""
    side = [(0.0, 0.0)] + [(float(x), 0.0) for x in cfg.TRADE_AMOUNTS] + [(0.0, float(x)) for x in cfg.TRADE_AMOUNTS]
    return np.array([(gm, gb, km, kb) for (gm, gb) in side for (km, kb) in side])


def describe_offer(row):
    """'2 meat for 1 berry', '1 meat for nothing', ... (amounts are in meals)"""
    def part(m, b):
        return f"{m:g} meat" if m else (f"{b:g} {'berry' if b == 1 else 'berries'}" if b else "nothing")
    return f"{part(row[0], row[1])} for {part(row[2], row[3])}"


def clip(x, lo, hi):
    """np.clip, without its overhead on small arrays."""
    return np.minimum(np.maximum(x, lo), hi)


# Arrays with one entry per villager ("slot"). There is room for a few more people than are
# alive, and more is made when needed (up to MAX_POP), so a small village isn't slowed down by
# hundreds of empty places.
ROOM_STEP = 16
PER_SLOT = ("alive pid sex age energy stomach bag bag_berries hunt_skill growing ripe loc time_here mother father "
            "partner mother_pid father_pid preg preg_father gen curiosity0 neighbor offer_from offer_kind heard "
            "n_said n_trades n_offers traded_away traded_in prev_valid prev_obs prev_act prev_rew hist_obs hist_act "
            "hist_rew hist_len").split()
NOBODY = set("pid mother father partner mother_pid father_pid preg preg_father neighbor offer_from".split())


class Village:
    def __init__(self, cfg, seed=0):
        self.cfg = cfg
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        N = self.N = self._room_for(2 * cfg.START_COUPLES)
        self.TPY = cfg.TICKS_PER_YEAR
        self.alive = np.zeros(N, bool)
        self.pid = np.full(N, -1, np.int64)
        self.sex = np.zeros(N, np.int64)            # 0 = woman, 1 = man
        self.age = np.zeros(N, np.int64)            # in ticks
        self.energy = np.zeros(N)                   # body reserves (in meals)
        self.stomach = np.zeros(N)                  # food eaten but not yet digested
        # impression[p, c]: how hungry parent p last SAW child c to be (updated only when together)
        self.impression = np.zeros((N, N))
        self.bag = np.zeros(N)                      # all food carried (meals)...
        self.bag_berries = np.zeros(N)              # ...of which berries (the rest is meat)
        self.hunt_skill = np.zeros(N)               # learned from one's own kills: 0 = beginner, -> 1
        self.grow_ticks = int(cfg.GROW_DAYS * cfg.TICKS_PER_DAY)
        self.growing = np.zeros((N, self.grow_ticks))   # garden seed, by the tick it was planted
        self.ripe = np.zeros(N)                     # ripe crop waiting in one's garden
        self.loc = np.zeros(N, np.int64)
        self.time_here = np.zeros(N, np.int64)
        self.mother = np.full(N, -1, np.int64)      # slot of living mother, or -1
        self.father = np.full(N, -1, np.int64)
        self.partner = np.full(N, -1, np.int64)
        self.mother_pid = np.full(N, -1, np.int64)  # for kinship (survives death)
        self.father_pid = np.full(N, -1, np.int64)
        self.preg = np.full(N, -1, np.int64)        # ticks until birth, -1 = not pregnant
        self.preg_father = np.full(N, -1, np.int64)
        self.gen = np.zeros(N, np.int64)
        self.curiosity0 = np.zeros(N)

        # trade and talk
        NS = cfg.N_SOUNDS
        self.n_obs = len(sense_names(cfg))
        self.branches = branch_sizes(cfg)
        self.offers = offer_table(cfg)
        self.neighbor = np.full(N, -1, np.int64)     # "the person next to me" this turn (-1: nobody)
        self.offer_from = np.full(N, -1, np.int64)   # an offer waiting for me: who made it...
        self.offer_kind = np.zeros(N, np.int64)      # ...and which offer it is
        self.heard = np.zeros((N, NS * len(SOURCES)), np.float32)   # sounds heard last turn
        self.n_said = np.zeros((N, NS), np.int64)    # lifetime tallies (copied into the records)
        self.n_trades = np.zeros(N, np.int64)
        self.n_offers = np.zeros(N, np.int64)
        self.traded_away = np.zeros(N)
        self.traded_in = np.zeros(N)

        self_inputs = [i for i in range(self.n_obs) if i not in CHILD_SENSES]
        self.brains = Brains(cfg.MAX_POP, self.n_obs, self.branches, self_inputs, cfg, self.rng)
        NB = len(self.branches)
        self.prev_valid = np.zeros(N, bool)
        self.prev_obs = np.zeros((N, self.n_obs), np.float32)
        self.prev_act = np.zeros((N, NB), np.int64)
        self.prev_rew = np.zeros((N, 2), np.float32)   # feelings: [own hunger, children's hunger]
        n = cfg.N_STEP
        self.hist_obs = np.zeros((N, n, self.n_obs), np.float32)
        self.hist_act = np.zeros((N, n, NB), np.int64)
        self.hist_rew = np.zeros((N, n, 2), np.float32)
        self.hist_len = np.zeros(N, np.int64)

        self.berries = cfg.BERRY_CAPACITY
        self.game = 1.0
        self.tick = 0
        self.version = WORLD_VERSION
        self.people = []          # one record (dict) per person who ever lived
        self.events = []          # notable happenings, for the report
        self.year_log = []        # one dict of statistics per year
        self.early_log = []       # day-by-day record of the first months (learning from scratch)
        self._early_eaten = 0.0
        self._early_gath = 0.0
        self._new_year_stats()

        ages = cfg.START_AGE
        for i in range(cfg.START_COUPLES * 2):
            age = self.rng.uniform(ages[0], ages[1])
            self._spawn(sex=i % 2, age_ticks=int(age * self.TPY), mother=-1, father=-1,
                        gen=0, energy_frac=1.0, loc=VILLAGE,
                        curiosity=cfg.CURIOSITY_FIRST_GEN)

    def _room_for(self, people):
        return min(self.cfg.MAX_POP, -(-people // ROOM_STEP) * ROOM_STEP)

    def _resize(self, n):
        """Make room for n villagers (n must cover every occupied slot)."""
        k = min(n, self.N)
        for name in PER_SLOT:
            old = getattr(self, name)
            new = np.full((n,) + old.shape[1:], -1 if name in NOBODY else 0, old.dtype)
            new[:k] = old[:k]
            setattr(self, name, new)
        imp = np.zeros((n, n))
        imp[:k, :k] = self.impression[:k, :k]
        self.impression = imp
        self.N = n

    def _fit(self):
        """Give up room that nobody is using any more."""
        used = np.nonzero(self.alive)[0]
        n = self._room_for(int(used[-1]) + 1 if len(used) else 1)
        if n < self.N:
            self._resize(n)

    # ================================================================ bodies
    def years(self, ticks):
        return ticks / self.TPY

    def size(self, age_ticks):
        """Body size relative to an adult (babies are a quarter of an adult)."""
        a = age_ticks / self.TPY
        return 0.25 + 0.75 * np.minimum(a / self.cfg.ADULT_AGE, 1.0)

    def emax(self, age_ticks):
        return self.cfg.ENERGY_MAX * self.size(age_ticks)

    def gather_skill(self, age_ticks):
        a = age_ticks / self.TPY
        young = clip(0.3 + 0.7 * (a - 5) / 10, 0.3, 1.0)
        old = clip(1.0 - (a - 55) * 0.025, 0.4, 1.0)
        return np.minimum(young, old)

    def hunt_strength(self, age_ticks):
        """Physical ability to hunt by age (practice is separate: see hunt_skill)."""
        a = age_ticks / self.TPY
        young = clip((a - 7) / 9, 0.0, 1.0)
        old = clip(1.0 - (a - 50) * 0.03, 0.2, 1.0)
        return np.minimum(young, old)

    def smax(self, age_ticks):
        return self.cfg.STOMACH_SIZE * self.size(age_ticks)

    def hunt_odds(self, slots):
        """Chance of a kill per tick for a fully grown hunter in a forest full of game:
        a beginner's chance, improved by practice, times the hidden female factor."""
        cfg = self.cfg
        odds = cfg.HUNT_CHANCE + (cfg.HUNT_CHANCE_BEST - cfg.HUNT_CHANCE) * self.hunt_skill[slots]
        return odds * np.where(self.sex[slots] == 0, cfg.FEMALE_HUNT_FACTOR, 1.0)

    def plot_room(self):
        """Room left in each garden plot (a ripe crop still occupies the ground it grew on)."""
        cfg = self.cfg
        return cfg.GARDEN_PLOT_SIZE - self.growing.sum(1) - self.ripe / cfg.GROW_YIELD

    def _take_food(self, s, amt):
        """Take food out of a bag: meat first (it would spoil first), then berries."""
        meat = np.maximum(self.bag[s] - self.bag_berries[s], 0.0)
        self.bag_berries[s] = np.maximum(self.bag_berries[s] - np.maximum(amt - meat, 0.0), 0.0)
        self.bag[s] = self.bag[s] - amt

    def reserves(self):
        """Body reserves as a fraction of a full, healthy body (1 = full, 0 = starved)."""
        return clip(self.energy / self.emax(self.age), 0.0, 1.0)

    def hunger(self):
        """The hunger FEELING: partly an empty stomach (felt within hours),
        partly shrinking body reserves (felt over days and weeks)."""
        w = self.cfg.HUNGER_FROM_STOMACH
        empty = 1.0 - clip(self.stomach / self.smax(self.age), 0.0, 1.0)
        return clip(w * empty + (1 - w) * (1.0 - self.reserves()), 0.0, 1.0)

    def discomfort(self, h):
        return h + h * h

    # ============================================================== people
    def _name(self, sex):
        # (names used to be 2 or 3 random syllables out of 24. The same dice are still rolled, so
        # that changing the names doesn't change anybody's luck.)
        a, b = self.rng.choice(24, self.rng.integers(2, 4))[:2]
        return names.pick(sex == 0, int(a) * 24 + int(b), {p["name"] for p in self.people})

    def _spawn(self, sex, age_ticks, mother, father, gen, energy_frac, loc, curiosity):
        free = np.nonzero(~self.alive)[0]
        if len(free) == 0:
            return -1
        s = int(free[0])
        pid = len(self.people)
        self.alive[s] = True
        self.pid[s] = pid
        self.sex[s] = sex
        self.age[s] = age_ticks
        self.energy[s] = energy_frac * self.emax(age_ticks)
        self.stomach[s] = 0.5 * self.smax(age_ticks)
        self.bag[s] = 0.0
        self.bag_berries[s] = 0.0
        self.hunt_skill[s] = 0.0
        self.growing[s] = 0.0
        self.ripe[s] = 0.0
        self.loc[s] = loc
        self.time_here[s] = 0
        self.mother[s], self.father[s] = mother, father
        self.mother_pid[s] = self.pid[mother] if mother >= 0 else -1
        self.father_pid[s] = self.pid[father] if father >= 0 else -1
        self.partner[s] = -1
        self.preg[s] = -1
        self.preg_father[s] = -1
        self.gen[s] = gen
        self.curiosity0[s] = curiosity
        self.prev_valid[s] = False
        self.hist_len[s] = 0
        self.neighbor[s] = -1
        self.offer_from[s] = -1
        self.heard[s] = 0.0
        self.n_said[s] = 0
        self.n_trades[s] = self.n_offers[s] = 0
        self.traded_away[s] = self.traded_in[s] = 0.0
        self.impression[s, :] = 0.0
        self.impression[:, s] = 0.0
        h_new = self.hunger()[s]
        for par in (mother, father):
            if par >= 0:
                self.impression[par, s] = h_new   # parents learn of the birth
        self.brains.new_brain(s)
        rec = dict(pid=pid, name=self._name(sex), sex="F" if sex == 0 else "M", gen=gen,
                   born=self.tick - age_ticks, died=None, cause=None, age_at_death=None,
                   mother=int(self.mother_pid[s]), father=int(self.father_pid[s]),
                   children=[], adult_children=0, berries=0.0, meat=0.0, hunts=0,
                   kills=0, fed_children=0.0, first_meal_tick=None,
                   hunt_odds=float(self.hunt_odds(np.array([s]))[0]),
                   planted=0.0, harvested=0.0, first_plant_tick=None, first_harvest_tick=None,
                   reached_adulthood=age_ticks >= self.cfg.ADULT_AGE * self.TPY,
                   partner_names=[], food_by_age={}, food_first_adult_year=0.0,
                   sounds=[0] * self.cfg.N_SOUNDS, trades=0, offers=0, traded_away=0.0, traded_in=0.0,
                   first_trade_tick=None)
        self.people.append(rec)
        for par in (mother, father):
            if par >= 0:
                self.people[self.pid[par]]["children"].append(pid)
        return s

    def _sync_record(self, s):
        """Copy a villager's running tallies into their record."""
        r = self.people[self.pid[s]]
        r["sounds"] = [int(x) for x in self.n_said[s]]
        r["trades"], r["offers"] = int(self.n_trades[s]), int(self.n_offers[s])
        r["traded_away"], r["traded_in"] = float(self.traded_away[s]), float(self.traded_in[s])

    def _kill(self, s, cause):
        self._sync_record(s)
        self.offer_from[self.offer_from == s] = -1
        self.offer_from[s] = -1
        rec = self.people[self.pid[s]]
        rec["died"] = self.tick
        rec["cause"] = cause
        rec["age_at_death"] = self.years(self.age[s])
        self.alive[s] = False
        self.prev_valid[s] = False
        self.growing[s] = 0.0          # an untended garden goes to waste
        self.ripe[s] = 0.0
        for arr in (self.mother, self.father, self.partner, self.preg_father):
            arr[arr == s] = -1
        self.preg[s] = -1

    # ============================================================== senses
    def dependents(self):
        """dep[p, c] is True when c is a living child (under adult age) of p."""
        N = self.N
        dep = np.zeros((N, N), bool)
        child = self.alive & (self.age < self.cfg.ADULT_AGE * self.TPY)
        for par in (self.mother, self.father):
            cs = np.nonzero(child & (par >= 0))[0]
            dep[par[cs], cs] = True
        return dep

    def family(self):
        """fam[a, b] is True when a and b are close family: partners, or parent and child (any age)."""
        N = self.N
        fam = np.zeros((N, N), bool)
        for par in (self.mother, self.father):
            c = np.nonzero(self.alive & (par >= 0))[0]
            fam[par[c], c] = True
        p = np.nonzero(self.alive & (self.partner >= 0))[0]
        fam[p, self.partner[p]] = True
        return fam | fam.T

    def _pair_up(self):
        """Each turn, everyone old enough to decide is paired with a random other person in the
        same place: "the person next to me" (with an odd number, one person has nobody)."""
        actor = self.alive & (self.age >= self.cfg.WALK_AGE * self.TPY)
        self.neighbor[:] = -1
        for l in range(3):
            idx = self.rng.permutation(np.nonzero(actor & (self.loc == l))[0])
            m = len(idx) // 2 * 2
            a, b = idx[0:m:2], idx[1:m:2]
            self.neighbor[a], self.neighbor[b] = b, a

    def care_weight(self):
        """How strongly a parent feels a child's hunger: fully until INDEPENDENCE_START,
        fading to nothing at adulthood (teenagers gradually fend for themselves)."""
        cfg = self.cfg
        a = self.age / self.TPY
        return clip((cfg.ADULT_AGE - a) / (cfg.ADULT_AGE - cfg.INDEPENDENCE_START), 0.0, 1.0)

    def sense(self):
        cfg, N = self.cfg, self.N
        h = self.hunger()
        dep = self.dependents()
        same_place = self.loc[None, :] == self.loc[:, None]
        here = dep & same_place
        obs = np.zeros((N, self.n_obs), np.float32)
        obs[:, 0] = h
        obs[np.arange(N), 1 + self.loc] = 1.0
        obs[:, 4] = self.bag / cfg.BAG_CAPACITY
        obs[:, 5] = self.years(self.age) / 60.0
        cw = self.care_weight()[None, :]
        imp = np.where(here, h[None, :], self.impression)   # what I can see now, or remember
        obs[:, 6] = (imp * cw * dep).max(1)
        obs[:, 7] = (h[None, :] * cw * here).max(1)
        obs[:, 8] = np.minimum(self.time_here, 16) / 16.0
        obs[:, 9] = self.reserves()
        obs[:, 10] = self.bag_berries / cfg.BAG_CAPACITY
        obs[:, 11] = self.growing.sum(1) / cfg.GARDEN_PLOT_SIZE
        obs[:, 12] = self.ripe / (cfg.GARDEN_PLOT_SIZE * cfg.GROW_YIELD)
        # the person next to me, and any offer waiting for me
        cap = cfg.BAG_CAPACITY
        meat = np.maximum(self.bag - self.bag_berries, 0.0)
        nb = self.neighbor
        has_nb = nb >= 0
        nbs = np.maximum(nb, 0)
        fam = self.family()
        o = OBS_TRADE
        obs[:, o] = has_nb
        obs[:, o + 1] = np.where(has_nb, meat[nbs], 0.0) / cap
        obs[:, o + 2] = np.where(has_nb, self.bag_berries[nbs], 0.0) / cap
        obs[:, o + 3] = has_nb & fam[np.arange(N), nbs]
        of = self.offer_from
        ofs = np.maximum(of, 0)
        valid = self.alive & (of >= 0) & self.alive[ofs] & (self.loc[ofs] == self.loc)
        terms = self.offers[self.offer_kind] * valid[:, None]   # I'd get meat, berries; I'd give meat, berries
        obs[:, o + 4:o + 8] = terms / cap
        obs[:, OBS_HEARD:] = self.heard
        obs[~self.alive] = 0.0

        # What is physically possible right now
        mask = np.zeros((N, sum(self.branches)), bool)
        has_food = self.bag > 1e-6
        in_v = self.loc == VILLAGE
        mask[:, REST] = True
        mask[:, GO_VILLAGE] = self.loc != VILLAGE
        mask[:, GO_BUSHES] = self.loc != BUSHES
        mask[:, GO_FOREST] = self.loc != FOREST
        mask[:, FORAGE] = (self.loc != VILLAGE) | (in_v & (self.ripe > 1e-6))   # in the village: harvest
        mask[:, EAT] = in_v & has_food
        mask[:, FEED] = in_v & has_food & here.any(1)
        mask[:, PLANT] = in_v & (self.bag_berries > 1e-6) & (self.plot_room() > 1e-6)
        # what to say: silence, or a sound to someone who is there to hear it
        same = same_place & self.alive[None, :] & self.alive[:, None]
        np.fill_diagonal(same, False)
        o_s = N_ACT
        mask[:, o_s] = True
        audience_ok = np.stack([has_nb, (fam & same).any(1), same.any(1)], 1)
        mask[:, o_s + 1:o_s + self.branches[SPEAK]] = np.tile(audience_ok, cfg.N_SOUNDS)
        # what to offer the person next to me: only what I actually carry
        o_o = o_s + self.branches[SPEAK]
        tol = 1e-6
        can_give = ((self.offers[:, 0][None, :] <= meat[:, None] + tol)
                    & (self.offers[:, 1][None, :] <= self.bag_berries[:, None] + tol))
        mask[:, o_o:o_o + self.branches[OFFER]] = can_give & has_nb[:, None]
        mask[:, o_o] = True
        # accepting is possible when an offer is waiting and I have what it asks for
        o_a = o_o + self.branches[OFFER]
        mask[:, o_a] = True
        mask[:, o_a + 1] = valid & (terms[:, 2] <= meat + tol) & (terms[:, 3] <= self.bag_berries + tol)
        return obs, mask, dict(h=h, dep=dep, here=here, imp=imp, fam=fam, same=same, valid=valid)

    # ================================================================ saving
    def save(self, path):
        """Save the whole world (bodies, brains, memories, history and its luck) so it can be resumed."""
        cfg = self.cfg
        self.cfg = self.brains.cfg = None   # settings are read again from config.py on resume
        try:
            tmp = path + ".tmp"
            with gzip.open(tmp, "wb", compresslevel=1) as f:
                pickle.dump(self, f, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(tmp, path)
        finally:
            self.cfg = self.brains.cfg = cfg

    @staticmethod
    def load(path, cfg):
        """Load a world saved by save(). Only load files this program wrote itself."""
        with gzip.open(path, "rb") as f:
            v = pickle.load(f)
        if getattr(v, "version", 1) != WORLD_VERSION:
            raise ValueError("this world was saved by an older version of the simulation, "
                             "whose villagers have different senses and actions, so it can't be resumed")
        v.cfg = v.brains.cfg = cfg
        v._fit()
        return v

    # ================================================================ step
    def step(self):
        cfg, TPY, rng = self.cfg, self.TPY, self.rng
        B = self.brains
        # room for the babies due this turn (the room never changes in the middle of a turn)
        while (~self.alive).sum() < (self.preg == 1).sum() and self.N < cfg.MAX_POP:
            self._resize(self._room_for(self.N + 1))
        N = self.N
        self._pair_up()
        obs, mask, info = self.sense()
        h_before = info["h"]
        dep_before = info["dep"]
        cw_before = self.care_weight()
        imp_before = info["imp"]
        self.impression = imp_before

        # 1. finish older memories now that we know where actions led:
        #    "n ticks ago I was in situation s, did a, felt this along the way, and now I'm here"
        cont = np.nonzero(self.prev_valid & self.alive)[0]
        self._remember(cont, obs, mask)

        # 2. decide
        actor = self.alive & (self.age >= cfg.WALK_AGE * TPY)
        NB = len(self.branches)
        ch = np.zeros((N, NB), np.int64)    # every choice's option 0 = rest / silence / no offer / no
        a_slots = np.nonzero(actor)[0]
        if len(a_slots):
            exp_ = B.experience[a_slots]
            cur = np.maximum(cfg.CURIOSITY_MIN,
                             self.curiosity0[a_slots] * np.exp(-exp_ / cfg.CURIOSITY_FADE))
            # children are curious: it fades as they grow up
            ay = self.age[a_slots] / TPY
            kid = (self.gen[a_slots] > 0) & (ay < cfg.ADULT_AGE)
            cur = np.maximum(cur, kid * cfg.CURIOSITY_CHILD
                             * clip((cfg.ADULT_AGE - ay) / (cfg.ADULT_AGE - cfg.WALK_AGE), 0, 1))
            # distress (being very hungry) makes anyone less set in their ways
            distress = obs[a_slots, 0]
            desperate = cfg.DESPERATION * clip((distress - cfg.DESPERATION_FROM)
                                                  / (1 - cfg.DESPERATION_FROM), 0, 1) ** 2
            cur = np.maximum(cur, desperate)
            ch[a_slots] = B.choose(a_slots, obs[a_slots], mask[a_slots], cur)
            B.experience[a_slots] += 1

        # 3. children watch a parent who is in the same place
        watcher = self.alive & (self.age < cfg.ADULT_AGE * TPY)
        w = np.nonzero(watcher)[0]
        if len(w):
            m, f = self.mother[w], self.father[w]
            m_ok = (m >= 0) & actor[np.maximum(m, 0)] & (self.loc[np.maximum(m, 0)] == self.loc[w])
            f_ok = (f >= 0) & actor[np.maximum(f, 0)] & (self.loc[np.maximum(f, 0)] == self.loc[w])
            pick_f = f_ok & (~m_ok | (rng.random(len(w)) < 0.5))
            teacher = np.where(pick_f, f, np.where(m_ok, m, -1))
            ok = teacher >= 0
            ws, ts = w[ok], teacher[ok]
            B.watch(ws, obs[ts], ch[ts], mask[ts])
            # mimicry: a child who can walk sometimes simply does (or says, or offers) what the
            # parent is doing
            walkers = actor[ws]
            cs, ps = ws[walkers], ts[walkers]
            if len(cs):
                frac = clip((self.age[cs] / TPY - cfg.WALK_AGE) / (cfg.ADULT_AGE - cfg.WALK_AGE), 0, 1)
                p_mimic = cfg.MIMICRY_START + (cfg.MIMICRY_END - cfg.MIMICRY_START) * frac
                for b in range(NB):
                    copy = (rng.random(len(cs)) < p_mimic) & mask[cs, B.offsets[b] + ch[ps, b]]
                    ch[cs[copy], b] = ch[ps[copy], b]
                    if b == MAIN:
                        self.stats["mimicked"] += int(copy.sum())
        act = ch[:, MAIN]

        # 3b. dealing and talking (they take no time)
        self._trade(ch, actor, info)
        self._talk(ch, actor, info, h_before)

        # 4. act in the world
        st = self.stats
        loc0 = self.loc.copy()
        act_count = np.bincount(act[a_slots], minlength=N_ACT).tolist()
        for a_id, c in enumerate(act_count):
            st["actions"][a_id] += c

        moving = actor & ((act == GO_VILLAGE) | (act == GO_BUSHES) | (act == GO_FOREST))
        dest = np.where(act == GO_VILLAGE, VILLAGE, np.where(act == GO_BUSHES, BUSHES, FOREST))
        self.loc = np.where(moving, dest, self.loc)

        cap = cfg.BAG_CAPACITY * self.size(self.age)
        space = np.maximum(cap - self.bag, 0.0)

        gatherers = np.nonzero(actor & (act == FORAGE) & (loc0 == BUSHES))[0]
        if len(gatherers):
            richness = min(1.0, self.berries / (0.5 * cfg.BERRY_CAPACITY))
            want = cfg.BERRY_YIELD * self.gather_skill(self.age[gatherers]) * richness
            tot = want.sum()
            if tot > self.berries:
                want *= self.berries / tot
            got = np.minimum(want, space[gatherers])
            self.bag[gatherers] += got
            self.bag_berries[gatherers] += got
            self.berries -= got.sum()
            st["berries"] += got.sum()
            for s, g in zip(gatherers, got):
                r = self.people[self.pid[s]]
                r["berries"] += g
                self._credit_food(s, r, g)

        hunters = np.nonzero(actor & (act == FORAGE) & (loc0 == FOREST))[0]
        if len(hunters):
            p = self.hunt_odds(hunters) * self.hunt_strength(self.age[hunters]) * self.game
            kill = rng.random(len(hunters)) < p
            got = np.where(kill, np.minimum(cfg.MEAT_PER_KILL, space[hunters]), 0.0)
            self.bag[hunters] += got
            self.game = max(0.0, self.game - cfg.GAME_DEPLETION * kill.sum())
            # practice: every kill makes the next one a little more likely
            sk = self.hunt_skill[hunters]
            self.hunt_skill[hunters] = np.where(kill, sk + cfg.HUNT_LEARN * (1.0 - sk), sk)
            odds_now = self.hunt_odds(hunters)
            women = self.sex[hunters] == 0
            st["meat"] += got.sum()
            st["hunt_ticks"] += len(hunters)
            st["kills"] += int(kill.sum())
            st["hunt_ticks_f"] += int(women.sum())
            st["kills_f"] += int((kill & women).sum())
            for s, g, k, o in zip(hunters, got, kill, odds_now):
                r = self.people[self.pid[s]]
                r["hunts"] += 1
                r["kills"] += int(k)
                r["meat"] += g
                if k:
                    r["hunt_odds"] = float(o)
                    self._credit_food(s, r, g)

        # gardens: planted berries ripen after GROW_DAYS into GROW_YIELD times as much
        slot = self.tick % self.grow_ticks
        self.ripe += self.growing[:, slot] * cfg.GROW_YIELD
        self.growing[:, slot] = 0.0

        harvesters = np.nonzero(actor & (act == FORAGE) & (loc0 == VILLAGE))[0]
        if len(harvesters):
            got = np.minimum.reduce([self.ripe[harvesters],
                                     cfg.HARVEST_PER_TICK * self.gather_skill(self.age[harvesters]),
                                     space[harvesters]])
            self.ripe[harvesters] -= got
            self.bag[harvesters] += got
            self.bag_berries[harvesters] += got
            st["harvested"] += got.sum()
            for s, g in zip(harvesters, got):
                r = self.people[self.pid[s]]
                r["harvested"] += g
                if r["first_harvest_tick"] is None and g > 0:
                    r["first_harvest_tick"] = self.tick
                self._credit_food(s, r, g)

        planters = np.nonzero(actor & (act == PLANT))[0]
        if len(planters):
            amt = np.minimum.reduce([self.bag_berries[planters],
                                     np.full(len(planters), cfg.PLANT_PER_TICK),
                                     np.maximum(self.plot_room()[planters], 0.0)])
            self.bag_berries[planters] -= amt
            self.bag[planters] -= amt
            self.growing[planters, slot] += amt
            st["planted"] += amt.sum()
            for s, a_ in zip(planters, amt):
                r = self.people[self.pid[s]]
                r["planted"] += a_
                if a_ > 0:
                    st["farmers"].add(r["pid"])
                    if r["first_plant_tick"] is None:
                        r["first_plant_tick"] = self.tick

        emax = self.emax(self.age)
        smax = self.smax(self.age)
        eaters = np.nonzero(actor & (act == EAT))[0]
        if len(eaters):
            amt = np.minimum.reduce([self.bag[eaters],
                                     cfg.EAT_PER_TICK * self.size(self.age[eaters]),
                                     np.maximum(smax[eaters] - self.stomach[eaters], 0.0)])
            self.stomach[eaters] += amt
            self._take_food(eaters, amt)
            st["eaten"] += amt.sum()
            for s, a_ in zip(eaters, amt):
                r = self.people[self.pid[s]]
                if r["first_meal_tick"] is None and a_ > 0:
                    r["first_meal_tick"] = self.tick

        feeders = np.nonzero(actor & (act == FEED))[0]
        for p in rng.permutation(feeders):
            kids = np.nonzero(info["here"][p])[0]
            if len(kids) == 0:
                continue
            c = kids[h_before[kids].argmax()]
            amt = min(self.bag[p], cfg.FEED_PER_TICK, max(smax[c] - self.stomach[c], 0.0))
            self._take_food(p, amt)
            self.stomach[c] += amt
            st["fed"] += amt
            self.people[self.pid[p]]["fed_children"] += amt

        self.bag_berries = clip(self.bag_berries, 0.0, np.maximum(self.bag, 0.0))

        # 5. bodies burn energy
        rate = np.full(N, cfg.BURN_REST)
        rate[moving] = cfg.BURN_WALK
        rate[actor & (act == FORAGE) & (loc0 == BUSHES)] = cfg.BURN_GATHER
        rate[actor & (act == FORAGE) & (loc0 == FOREST)] = cfg.BURN_HUNT
        rate[actor & (((act == FORAGE) & (loc0 == VILLAGE)) | (act == PLANT))] = cfg.BURN_GATHER
        size = self.size(self.age)
        burn = rate * size * np.where(self.preg >= 0, 1 + cfg.PREGNANCY_EXTRA, 1.0)
        # the stomach digests into the body (a full body stops digesting: you feel full)
        digest = np.minimum.reduce([self.stomach, cfg.DIGEST_PER_TICK * size,
                                    np.maximum(emax - self.energy, 0.0)]) * self.alive
        self.stomach -= digest
        self.energy += digest - burn * self.alive

        # babies are breastfed by their mother (biology, not a decision)
        infant = np.nonzero(self.alive & (self.age < cfg.WEAN_AGE * TPY) & (self.mother >= 0))[0]
        if len(infant):
            mo = self.mother[infant]
            ay_i = self.age[infant] / TPY
            weaning = clip((cfg.WEAN_AGE - ay_i) / (cfg.WEAN_AGE - cfg.WEAN_START), 0.0, 1.0)
            m_res = clip(self.energy[mo] / emax[mo], 0.0, 1.0)
            milk = (np.minimum(smax[infant] - self.stomach[infant], cfg.DIGEST_PER_TICK * size[infant])
                    * weaning * clip(m_res / 0.3, 0.0, 1.0))
            milk = np.maximum(np.minimum(milk, np.maximum(self.energy[mo], 0) / cfg.NURSING_COST), 0.0)
            self.stomach[infant] += milk
            np.add.at(self.energy, mo, -milk * cfg.NURSING_COST)

        # 6. nature regrows
        K = cfg.BERRY_CAPACITY
        self.berries = min(K, max(0.0, self.berries) + cfg.BERRY_REGROW * self.berries * (1 - self.berries / K)
                           + cfg.BERRY_REGROW_BASE)
        self.game = min(1.0, self.game + cfg.GAME_REGROW * self.game * (1 - self.game) + cfg.GAME_REGROW_BASE)
        rot = self.ripe * (cfg.CROP_SPOIL_PER_DAY / cfg.TICKS_PER_DAY)
        self.ripe -= rot
        st["spoiled"] += rot.sum()
        if cfg.MEAT_SPOIL_PER_DAY > 0:   # meat in a bag goes bad (berries keep)
            meat = np.maximum(self.bag - self.bag_berries, 0.0)
            gone = meat * (1.0 - (1.0 - cfg.MEAT_SPOIL_PER_DAY) ** (1.0 / cfg.TICKS_PER_DAY))
            self.bag -= gone
            st["meat_spoiled"] += gone.sum()

        # 7. ageing; babies are carried, toddlers stay in the village
        self.age[self.alive] += 1
        moved = self.loc != loc0
        self.time_here = np.where(moved, 0, self.time_here + 1)
        infant_all = self.alive & (self.age < cfg.WEAN_AGE * TPY)
        mo = self.mother
        carried = infant_all & (mo >= 0)
        self.loc[carried] = self.loc[mo[carried]]
        self.loc[infant_all & (mo < 0)] = VILLAGE
        toddler = self.alive & (self.age >= cfg.WEAN_AGE * TPY) & (self.age < cfg.WALK_AGE * TPY)
        self.loc[toddler] = VILLAGE
        just_adult = np.nonzero(self.alive & (self.age == cfg.ADULT_AGE * TPY))[0]
        for s in just_adult:
            r = self.people[self.pid[s]]
            r["reached_adulthood"] = True
            st["came_of_age"] += 1
            for par in (r["mother"], r["father"]):
                if par >= 0:
                    self.people[par]["adult_children"] += 1

        # 8. deaths
        starved = self.alive & (self.energy <= 0)
        ay = self.years(self.age)
        q = cfg.OLD_AGE_BASE + cfg.OLD_AGE_A * np.exp(cfg.OLD_AGE_B * (ay - 15))
        old = self.alive & ~starved & (rng.random(cfg.MAX_POP)[:N] < q / TPY)
        h_after = self.hunger()
        h_after[starved] = 1.0
        for s in np.nonzero(starved)[0]:
            child = self.age[s] < cfg.ADULT_AGE * TPY
            st["starved_child" if child else "starved_adult"] += 1
            self._kill(s, "starvation")
        for s in np.nonzero(old)[0]:
            st["old_age"] += 1
            self._kill(s, "old age" if ay[s] >= cfg.OLD_AGE_FROM else "illness or accident")

        # 9. feelings: how much did discomfort drop (or rise) for me and my children?
        dD = self.discomfort(h_before) - self.discomfort(h_after)
        feel_self = dD
        # a parent feels a child's hunger only as far as it can perceive it: when they are together
        # (or when news of a child starving to death reaches it)
        together = dep_before & (self.loc[None, :] == self.loc[:, None])
        imp_after = np.where(together, h_after[None, :], imp_before)
        imp_after[:, starved] = np.where(dep_before[:, starved], 1.0, imp_after[:, starved])
        n_kids = np.maximum(dep_before.sum(1), 1)
        dDc = (self.discomfort(imp_before) - self.discomfort(imp_after)) * dep_before * cw_before[None, :]
        feel_care = cfg.EMPATHY * dDc.sum(1) / n_kids   # how are my children doing, on average
        self.impression = imp_after
        reward = (cfg.FEELING_SCALE * np.stack([feel_self, feel_care], 1)).astype(np.float32)
        self.prev_obs[:] = obs
        self.prev_act[:] = ch
        self.prev_rew[:] = reward
        self.prev_valid = actor & self.alive

        # 10. biology: couples, pregnancies, births
        self._births()
        self._conceptions(self.reserves())
        if self.tick % cfg.TICKS_PER_DAY == 0:
            self._pairing()

        # 11. learning
        adult_t = cfg.ADULT_AGE * TPY
        own = B.r_count[:N] >= cfg.MIN_MEMORIES
        watched = (B.d_count[:N] >= cfg.MIN_MEMORIES) & (self.age < adult_t)
        learners = np.nonzero(self.alive & (own | watched))[0]
        for step in range(cfg.LEARN_STEPS_PER_TICK):
            if step > 0:   # extra practice only while a brain is young and learning fast
                learners = learners[(B.experience[learners] < cfg.LEARN_EXTRA_UNTIL)
                                    & (B.r_count[learners] >= cfg.MIN_MEMORIES)]
            if len(learners):
                B.learn(learners, own[learners].astype(np.float32),
                        (watched[learners] * cfg.IMITATION_WEIGHT).astype(np.float32))

        # 12. statistics
        alive = self.alive
        st["pop_ticks"] += alive.sum()
        st["child_ticks"] += (alive & (self.age < adult_t)).sum()
        adults = alive & (self.age >= adult_t)
        st["adult_hunger"] += h_after[adults].sum()
        st["adult_reserves"] += self.reserves()[adults].sum()
        st["adult_ticks"] += adults.sum()
        kids = alive & (self.age < adult_t) & (self.age >= cfg.WEAN_AGE * TPY)
        st["kid_hunger"] += h_after[kids].sum()
        st["kid_ticks"] += kids.sum()
        for l, c in enumerate(np.bincount(self.loc[actor], minlength=3).tolist()):
            st["where"][l] += c
        st["berry_level"] += self.berries / K
        st["game_level"] += self.game
        if self.tick < cfg.EARLY_DAYS * cfg.TICKS_PER_DAY:
            day = self.tick // cfg.TICKS_PER_DAY
            if day >= len(self.early_log):
                self.early_log.append(dict(day=day, actions=[0] * N_ACT, eaten=0.0,
                                           gathered=0.0, hunger=0.0, n=0))
            e = self.early_log[day]
            for a_id, c in enumerate(act_count):
                e["actions"][a_id] += c
            e["hunger"] += float(h_after[self.alive].sum())
            e["n"] += int(self.alive.sum())
            e["eaten"] += float(self.stats["eaten"] - self._early_eaten)
            e["gathered"] += float(self.stats["berries"] + self.stats["meat"] - self._early_gath)
        self._early_eaten = self.stats["eaten"]
        self._early_gath = self.stats["berries"] + self.stats["meat"]

        self.tick += 1
        if self.tick % TPY == 0:
            self._close_year()

    def _trade(self, ch, actor, info):
        """Offers made last turn are accepted (or not) now; this turn's offers then wait for the
        person they were made to. A trade happens only if both still have the goods and room
        in their bags."""
        cfg, st, tol = self.cfg, self.stats, 1e-6
        cap = cfg.BAG_CAPACITY * self.size(self.age)
        fam = info["fam"]
        for b in self.rng.permutation(np.nonzero(actor & info["valid"] & (ch[:, ACCEPT] == 1))[0]):
            a, k = self.offer_from[b], self.offer_kind[b]
            gm, gb, km, kb = self.offers[k]        # a gives gm meat + gb berries, asks km meat + kb berries
            meat_a, meat_b = self.bag[a] - self.bag_berries[a], self.bag[b] - self.bag_berries[b]
            has_goods = (meat_a + tol >= gm and self.bag_berries[a] + tol >= gb
                         and meat_b + tol >= km and self.bag_berries[b] + tol >= kb)
            fits = (self.bag[a] - gm - gb + km + kb <= cap[a] + tol
                    and self.bag[b] - km - kb + gm + gb <= cap[b] + tol)
            if not (has_goods and fits):
                st["trades_failed"] += 1
                continue
            self.bag[a] += km + kb - gm - gb
            self.bag_berries[a] += kb - gb
            self.bag[b] += gm + gb - km - kb
            self.bag_berries[b] += gb - kb
            st["trades"] += 1
            st["trade_kinds"][k] += 1
            st["meals_traded"] += gm + gb + km + kb
            st["trade_family"] += int(fam[a, b])
            self.n_trades[[a, b]] += 1
            self.traded_away[a] += gm + gb
            self.traded_in[a] += km + kb
            self.traded_away[b] += km + kb
            self.traded_in[b] += gm + gb
            for x in (a, b):
                r = self.people[self.pid[x]]
                if r["first_trade_tick"] is None:
                    r["first_trade_tick"] = self.tick
        self.bag_berries = clip(self.bag_berries, 0.0, np.maximum(self.bag, 0.0))
        np.maximum(self.bag, 0.0, out=self.bag)
        # this turn's offers wait for the person next to me until their next turn
        self.offer_from[:] = -1
        off = np.nonzero(actor & (ch[:, OFFER] > 0) & (self.neighbor >= 0))[0]
        to = self.neighbor[off]
        self.offer_from[to] = off
        self.offer_kind[to] = ch[off, OFFER]
        self.n_offers[off] += 1
        st["offers"] += len(off)
        np.add.at(st["offers_made"], ch[off, OFFER], 1)

    def _talk(self, ch, actor, info, h):
        """Sounds are heard by the chosen audience in the same place, next turn. They do nothing
        else. Also keeps the tallies for the report's dictionary of sounds."""
        cfg, st, N, NS = self.cfg, self.stats, self.N, self.cfg.N_SOUNDS
        fam, same, loc = info["fam"], info["same"], self.loc
        act_slots = np.nonzero(actor)[0]
        # the usual behaviour to compare with: people who had someone else with them (alone, you
        # can neither be heard nor make an offer)
        base_slots = act_slots[same[act_slots].any(1)]
        # listeners: what did people do this turn, after hearing each sound last turn?
        react = np.zeros((N, N_ACT + 2))
        react[np.arange(N), ch[:, MAIN]] = 1.0
        react[:, N_ACT] = (ch[:, ACCEPT] == 1) & info["valid"]
        react[:, N_ACT + 1] = ch[:, OFFER] > 0
        np.add.at(st["listen_base"], loc[base_slots], react[base_slots])
        heard_any = self.heard.reshape(N, NS, len(SOURCES)).max(2) > 0
        for j in range(NS):
            rows = np.nonzero(actor & heard_any[:, j])[0]
            np.add.at(st["listen"][j], loc[rows], react[rows])
        # speakers: in what situation was each sound said?
        meat = self.bag - self.bag_berries
        ctx = np.stack([h > 0.25, loc == VILLAGE, loc == BUSHES, loc == FOREST, meat > 0.5,
                        self.bag_berries > 0.5, self.age < cfg.ADULT_AGE * self.TPY,
                        ch[:, OFFER] > 0], 1).astype(np.float64)
        st["ctx_base"] += ctx[base_slots].sum(0)
        st["ctx_base_n"] += len(base_slots)
        new = np.zeros_like(self.heard)
        spk = np.nonzero(actor & (ch[:, SPEAK] > 0))[0]
        if len(spk):
            code = ch[spk, SPEAK] - 1
            snd, aud = code // len(AUDIENCES), code % len(AUDIENCES)
            np.add.at(self.n_said, (spk, snd), 1)
            np.add.at(st["sounds"], (snd, aud), 1)
            np.add.at(st["speak_ctx"], snd, ctx[spk])
            nb = self.neighbor[spk]
            to_nb = np.zeros((len(spk), N), bool)
            has = nb >= 0
            to_nb[np.nonzero(has)[0], nb[has]] = True
            sm = same[spk]
            hears = np.where((aud == 0)[:, None], to_nb,
                             np.where((aud == 1)[:, None], fam[spk] & sm, sm))
            src = np.where(self.neighbor[None, :] == spk[:, None], 0, np.where(fam[spk], 1, 2))
            ii, ll = np.nonzero(hears)
            new[ll, snd[ii] * len(SOURCES) + src[ii, ll]] = 1.0
        self.heard = new

    def _credit_food(self, s, r, g):
        TPY, A = self.TPY, self.cfg.ADULT_AGE * self.TPY
        ya = int(self.age[s] // TPY)
        r["food_by_age"][ya] = r["food_by_age"].get(ya, 0.0) + float(g)
        # "first year as an adult": founders' first year in the world, others' year after coming of age
        if (r["gen"] == 0 and self.tick < TPY) or (r["gen"] > 0 and A <= self.age[s] < A + TPY):
            r["food_first_adult_year"] += float(g)

    def _remember(self, cont, obs, mask):
        n, g = self.cfg.N_STEP, self.cfg.DISCOUNT
        L = self.hist_len[cont]
        full, part = cont[L >= n], cont[L < n]
        if len(full):
            self.hist_obs[full, :-1] = self.hist_obs[full, 1:]
            self.hist_act[full, :-1] = self.hist_act[full, 1:]
            self.hist_rew[full, :-1] = self.hist_rew[full, 1:]
            self.hist_obs[full, -1] = self.prev_obs[full]
            self.hist_act[full, -1] = self.prev_act[full]
            self.hist_rew[full, -1] = self.prev_rew[full]
        if len(part):
            Lp = self.hist_len[part]
            self.hist_obs[part, Lp] = self.prev_obs[part]
            self.hist_act[part, Lp] = self.prev_act[part]
            self.hist_rew[part, Lp] = self.prev_rew[part]
            self.hist_len[part] += 1
        ready = cont[self.hist_len[cont] >= n]
        if len(ready):
            G = (self.hist_rew[ready] * (g ** np.arange(n))[None, :, None]).sum(1)
            self.brains.remember(ready, self.hist_obs[ready, 0], self.hist_act[ready, 0],
                                 G.astype(np.float32), obs[ready], mask[ready],
                                 np.full(len(ready), g ** n, np.float32))

    # ============================================================= biology
    def _births(self):
        cfg = self.cfg
        preg = np.nonzero(self.alive & (self.preg > 0))[0]
        self.preg[preg] -= 1
        for m in np.nonzero(self.alive & (self.preg == 0))[0]:
            f = self.preg_father[m]
            self.preg[m] = -1
            self.preg_father[m] = -1
            gen = 1 + max(self.gen[m], self.gen[f] if f >= 0 else 0)
            s = self._spawn(sex=int(self.rng.integers(2)), age_ticks=0, mother=m, father=f,
                            gen=gen, energy_frac=0.7, loc=self.loc[m],
                            curiosity=cfg.CURIOSITY_CHILD)
            if s >= 0:
                self.stats["births"] += 1

    def _conceptions(self, res):
        cfg, TPY = self.cfg, self.TPY
        ay = self.years(self.age)
        p = self.partner
        pp = np.maximum(p, 0)
        infant_mothers = self.mother[self.alive & (self.age < cfg.BIRTH_SPACING * TPY)]
        nursing = np.zeros(self.N, bool)
        nursing[infant_mothers[infant_mothers >= 0]] = True
        ok = (self.alive & (self.sex == 0) & (ay >= cfg.FERTILE_AGE[0]) & (ay < cfg.FERTILE_AGE[1])
              & (self.preg < 0) & (p >= 0) & ~nursing
              & (self.loc == VILLAGE) & (self.loc[pp] == VILLAGE)
              & (res > 0.6) & (res[pp] > 0.5))
        free = cfg.MAX_POP - self.alive.sum() - (self.preg >= 0).sum()
        cand = np.nonzero(ok)[0]
        if len(cand) == 0 or free <= 0:
            return
        hit = cand[self.rng.random(len(cand)) < 1.0 / 400]
        for w in hit[:free]:
            self.preg[w] = int(cfg.PREGNANCY_YEARS * TPY)
            self.preg_father[w] = self.partner[w]

    def _related(self, a, b):
        ma, fa, mb, fb = self.mother_pid[a], self.father_pid[a], self.mother_pid[b], self.father_pid[b]
        pa, pb = self.pid[a], self.pid[b]
        if (ma >= 0 and ma == mb) or (fa >= 0 and fa == fb):
            return True
        return pa in (mb, fb) or pb in (ma, fa)

    def _pairing(self):
        cfg = self.cfg
        adult = self.alive & (self.years(self.age) >= cfg.FERTILE_AGE[0]) & (self.partner < 0) \
            & (self.loc == VILLAGE)
        women = list(self.rng.permutation(np.nonzero(adult & (self.sex == 0))[0]))
        men = list(self.rng.permutation(np.nonzero(adult & (self.sex == 1))[0]))
        for w in women:
            for m in men:
                if not self._related(w, m) and abs(self.age[w] - self.age[m]) < 15 * self.TPY:
                    self.partner[w], self.partner[m] = m, w
                    rw, rm = self.people[self.pid[w]], self.people[self.pid[m]]
                    rw["partner_names"].append(rm["name"])
                    rm["partner_names"].append(rw["name"])
                    men.remove(m)
                    break

    # ========================================================== statistics
    def _new_year_stats(self):
        NS = self.cfg.N_SOUNDS
        self._early_eaten = 0.0
        self._early_gath = 0.0
        self.stats = dict(actions=[0] * N_ACT, where=[0, 0, 0], berries=0.0, meat=0.0, mimicked=0,
                          eaten=0.0, fed=0.0, hunt_ticks=0, kills=0, births=0,
                          starved_child=0, starved_adult=0, old_age=0, came_of_age=0,
                          pop_ticks=0, child_ticks=0, adult_hunger=0.0, adult_ticks=0,
                          kid_hunger=0.0, kid_ticks=0, adult_reserves=0.0, berry_level=0.0, game_level=0.0,
                          hunt_ticks_f=0, kills_f=0, planted=0.0, harvested=0.0, spoiled=0.0,
                          farmers=set(), meat_spoiled=0.0,
                          offers=0, trades=0, trades_failed=0, trade_family=0, meals_traded=0.0,
                          offers_made=np.zeros(self.branches[OFFER]),
                          trade_kinds=np.zeros(self.branches[OFFER]),
                          sounds=np.zeros((NS, len(AUDIENCES))),
                          speak_ctx=np.zeros((NS, len(CONTEXTS))),
                          ctx_base=np.zeros(len(CONTEXTS)), ctx_base_n=0,
                          listen=np.zeros((NS, 3, len(REACTIONS))),
                          listen_base=np.zeros((3, len(REACTIONS))))

    def _close_year(self):
        st, TPY = self.stats, self.TPY
        year = self.tick // TPY
        row = dict(year=year,
                   population=st["pop_ticks"] / TPY,
                   children=st["child_ticks"] / TPY,
                   births=st["births"], came_of_age=st["came_of_age"],
                   starved_child=st["starved_child"], starved_adult=st["starved_adult"],
                   old_age=st["old_age"],
                   adult_hunger=st["adult_hunger"] / max(st["adult_ticks"], 1),
                   adult_reserves=st["adult_reserves"] / max(st["adult_ticks"], 1),
                   kid_hunger=st["kid_hunger"] / max(st["kid_ticks"], 1) if st["kid_ticks"] else None,
                   berries=st["berries"], meat=st["meat"], eaten=st["eaten"], fed=st["fed"],
                   hunt_ticks=st["hunt_ticks"], kills=st["kills"], mimicked=st["mimicked"],
                   actions=list(st["actions"]), where=list(st["where"]),
                   berry_level=st["berry_level"] / TPY, game_level=st["game_level"] / TPY,
                   hunt_ticks_f=st["hunt_ticks_f"], kills_f=st["kills_f"],
                   planted=st["planted"], harvested=st["harvested"], spoiled=st["spoiled"],
                   farmers=len(st["farmers"]),
                   expert_hunters=int((self.alive & (self.hunt_odds(np.arange(self.N)) >= 0.8)).sum()),
                   garden_food=float(self.growing.sum() + self.ripe.sum()),
                   meat_spoiled=st["meat_spoiled"],
                   offers=st["offers"], trades=st["trades"], trades_failed=st["trades_failed"],
                   trade_family=st["trade_family"], meals_traded=st["meals_traded"],
                   offers_made=st["offers_made"].tolist(), trade_kinds=st["trade_kinds"].tolist(),
                   sounds=st["sounds"].tolist(), speak_ctx=st["speak_ctx"].tolist(),
                   ctx_base=st["ctx_base"].tolist(), ctx_base_n=st["ctx_base_n"],
                   listen=st["listen"].tolist(), listen_base=st["listen_base"].tolist(),
                   alive_now=int(self.alive.sum()))
        self.year_log.append(row)
        for s in np.nonzero(self.alive)[0]:
            self._sync_record(s)
        self._fit()
        self._new_year_stats()
