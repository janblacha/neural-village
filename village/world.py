"""
The world: the village, the bushes, the forest, the gold mine, and the people in it.

The world only enforces physics and biology (bodies burn energy, bushes
regrow, babies are born to healthy couples, people age). Every choice a
villager makes comes out of its own brain.
"""
import gzip
import os
import pickle
from types import SimpleNamespace

import numpy as np

from . import names
from .brain import Brains
from .history import DeathHistory
from .household import assign_guardians, inherit
from .prediction import CONTINUE, ILLEGAL, MISMATCH, REVALUED, PROTECTED
from .prediction import PLACE as PLACE_SENSE, extra_senses

VILLAGE, BUSHES, FOREST, MINE = range(4)
PLACE_NAMES = ["village", "bushes", "forest", "gold mine"]
N_PLACES = len(PLACE_NAMES)

(REST, GO_VILLAGE, GO_BUSHES, GO_FOREST, FORAGE, EAT, FEED, PLANT, GO_MINE, DIG,
 CHOP, QUARRY, BUILD, REPAIR, PUT, TAKE) = range(16)
ACTION_NAMES = ["rest", "go to village", "go to bushes", "go to forest",
                "gather / hunt / harvest", "eat", "feed a child", "plant berries", "go to gold mine", "dig for gold",
                "cut wood", "collect stone", "build a house", "repair a house",
                "put food in the granary", "take food from the granary"]
N_ACT = len(ACTION_NAMES)    # kinds of main action. A brain chooses between two more options than this:
                             # putting food in and taking it out can each be meat or berries (see main_options)
GO_TO = {GO_VILLAGE: VILLAGE, GO_BUSHES: BUSHES, GO_FOREST: FOREST, GO_MINE: MINE}

# Every turn a villager makes five choices at once. Talking and dealing take no time. The last
# choice only matters when the main action is putting food in the granary or taking some out.
MAIN, SPEAK, OFFER, ACCEPT, AMOUNT = range(5)
CHOICE_NAMES = ["main action", "what to say", "what to offer", "whether to accept an offer",
                "how much to put in the granary or take out"]
AUDIENCES = ["the person next to me", "my family here", "everyone here"]
SOURCES = ["the person next to me", "my family", "someone else"]
# for the report's dictionary of sounds: situations of the speaker, and reactions of listeners
CONTEXTS = ["hungry", "in the village", "at the bushes", "in the forest", "carrying meat",
            "carrying berries", "a child (under 15)", "making an offer", "at the gold mine", "carrying gold"]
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
    "I am at the gold mine",
    "gold I am carrying",
    "meat in the granary (seen only in the village)",
    "berries in the granary (seen only in the village)",
    "my wood", "my stone", "condition of my house", "how cold I feel",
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
    "gold the person next to me is carrying",
    "an offer is waiting for me: gold I would get",
    "an offer is waiting for me: gold I would give",
]
OBS_TRADE = len(BASE_SENSES)
OBS_HEARD = OBS_TRADE + len(TRADE_SENSES)
CHILD_SENSES = [6, 7]   # only the CARE part of the brain sees the children's hunger
WORLD_VERSION = 7   # personal plans, significant memories and household links


def sense_names(cfg):
    """Everything a brain senses, in order."""
    return BASE_SENSES + TRADE_SENSES + [f'heard "{n}" from {src}'
                                         for n in cfg.SOUND_NAMES[:cfg.N_SOUNDS] for src in SOURCES] + extra_senses(cfg)


def branch_sizes(cfg):
    """How many options each of the five choices has."""
    return [len(main_options(cfg)), 1 + cfg.N_SOUNDS * len(AUDIENCES), len(offer_table(cfg)), 2,
            len(granary_amounts(cfg))]


def offer_table(cfg, gold=None):
    """Row o = (meat, berries, gold given, then meat, berries, gold asked for) of offer option o.
    Option 0 gives and asks nothing: it means "no offer". (Without trade there is no use for gold.)"""
    food = [float(x) for x in cfg.TRADE_AMOUNTS]
    gold = [float(x) for x in cfg.GOLD_AMOUNTS] if food and (cfg.GOLD_MINE if gold is None else gold) else []
    side = ([(0.0, 0.0, 0.0)] + [(x, 0.0, 0.0) for x in food] + [(0.0, x, 0.0) for x in food]
            + [(0.0, 0.0, x) for x in gold])
    return np.array([give + ask for give in side for ask in side])


def describe_offer(row):
    """'2 meat for 1 berry', '1 meat for nothing', '1 gold for 4 meat', ... (food is in meals)"""
    def part(m, b, g):
        if g:
            return f"{g:g} gold"
        return f"{m:g} meat" if m else (f"{b:g} {'berry' if b == 1 else 'berries'}" if b else "nothing")
    return f"{part(*row[:3])} for {part(*row[3:])}"


MEAT, BERRIES = 0, 1
AGE_GROUPS = ("children 5-9", "children 10-14", "adults")                    # who uses the granary (statistics only)
KIN = ("own child", "own parent", "partner", "other family", "not family")   # who gets the gold (statistics only)
HUNGRY = 0.5                 # fixed hunger thresholds for statistics, independent of stomach weight
VERY_HUNGRY = 0.75


def main_options(cfg):
    """The options of the main action: (kind of action, MEAT or BERRIES). Only putting food in the
    granary and taking it out use the second one."""
    rows = [(a, MEAT) for a in range(PUT)]
    if cfg.GRANARY:
        rows += [(way, kind) for way in (PUT, TAKE) for kind in (MEAT, BERRIES)]
    return np.array(rows)


def granary_amounts(cfg):
    """How many meals to put in or take out: up to this much. The last one is endless: "as much as
    possible"."""
    return np.array([float(x) for x in cfg.GRANARY_AMOUNTS] + [np.inf]) if cfg.GRANARY else np.zeros(1)


def big(x, full):
    """Squeezes an amount that has no upper limit into a sense: 0 for nothing, 1 for `full`,
    and a little more beyond that. Small amounts stay easy to tell apart."""
    return np.log1p(x) / np.log1p(full)


GOLD_FULL, GRANARY_FULL = 100.0, 200.0   # the amounts that feel like "a lot" (sense = 1)


def main_mask(cfg, mask, loc, bag, berries, space, hollow, child_room, ripe, plot_room,
              wood, stone, house, granary):
    """Physical constraints only. Also applied to predicted senses during planning."""
    home = loc == VILLAGE
    has_food = bag > 1e-6
    mask[:, REST] = True
    mask[:, GO_VILLAGE] = ~home
    mask[:, GO_BUSHES] = loc != BUSHES
    mask[:, GO_FOREST] = loc != FOREST
    mask[:, GO_MINE] = (loc != MINE) & cfg.GOLD_MINE
    mask[:, FORAGE] = (space > 0.05) & ((loc == BUSHES) | (loc == FOREST) | (home & (ripe > 1e-6)))
    mask[:, DIG] = loc == MINE
    mask[:, CHOP] = (loc == FOREST) & (wood < cfg.MATERIAL_CAP)
    mask[:, QUARRY] = (loc == BUSHES) & (stone < cfg.MATERIAL_CAP)
    mask[:, BUILD] = home & (house == 0) & (wood >= cfg.BUILD_WOOD) & (stone >= cfg.BUILD_STONE)
    repair_at = (cfg.HOUSE_DAYS - cfg.REPAIR_DAYS) * cfg.TICKS_PER_DAY
    mask[:, REPAIR] = home & (house > 0) & (house <= repair_at) & (wood >= cfg.REPAIR_WOOD) & (stone >= cfg.REPAIR_STONE)
    mask[:, EAT] = home & has_food & hollow
    mask[:, FEED] = home & has_food & child_room
    mask[:, PLANT] = home & (berries > 1e-6) & (plot_room > 1e-6)
    if cfg.GRANARY:
        mask[:, PUT:PUT+2] = home[:, None] & (np.column_stack((bag - berries, berries)) >= 0.01)
        mask[:, PUT+2:PUT+4] = home[:, None] & (np.minimum(granary, space[:, None]) >= 0.01)
    return mask


def body_size(cfg, years):
    """Relative to an adult, from birth to physical maturity."""
    return 0.25 + 0.75 * np.minimum(years / cfg.ADULT_AGE, 1)


def activity_rate(cfg, act, loc):
    """Energy per adult before cold and pregnancy. Granary variants all cost rest."""
    rate = np.full(len(act), cfg.BURN_REST)
    rate[((act >= GO_VILLAGE) & (act <= GO_FOREST)) | (act == GO_MINE)] = cfg.BURN_WALK
    rate[(act == FORAGE) | (act == PLANT) | ((act >= CHOP) & (act <= REPAIR))] = cfg.BURN_GATHER
    rate[(act == FORAGE) & (loc == FOREST)] = cfg.BURN_HUNT
    rate[act == DIG] = cfg.BURN_MINE
    return rate


def mouthful(cfg, size, bag, stomach):
    return np.minimum.reduce([bag, cfg.EAT_PER_TICK * size,
                              np.maximum(cfg.STOMACH_SIZE * size - stomach, 0.0)])


def digested(cfg, size, stomach, energy):
    return np.minimum.reduce([stomach, cfg.DIGEST_PER_TICK * size,
                              np.maximum(cfg.ENERGY_MAX * size - energy, 0.0)])


def imagined_mask(cfg, m, obs, n_actions):
    """Convert public predicted senses back to the units used by the action mask."""
    size = body_size(cfg, obs[:, 5] * 60)
    bag = obs[:, 4] * cfg.BAG_CAPACITY
    room = (1 - obs[:, m.full]) * cfg.STOMACH_SIZE * size
    plot = (1 - obs[:, 11] - obs[:, 12]) * cfg.GARDEN_PLOT_SIZE
    return main_mask(cfg, np.zeros((len(obs), n_actions), bool), obs[:, PLACE_SENSE].argmax(1),
                     bag, obs[:, 10] * cfg.BAG_CAPACITY, size * cfg.BAG_CAPACITY - bag,
                     room > 0.05, obs[:, m.here] >= 0.5, obs[:, 12] * cfg.GARDEN_PLOT_SIZE * cfg.GROW_YIELD,
                     plot, np.rint(obs[:, 17]*cfg.MATERIAL_CAP), np.rint(obs[:, 18]*cfg.MATERIAL_CAP),
                     np.rint(obs[:, 19]*cfg.HOUSE_DAYS*cfg.TICKS_PER_DAY),
                     np.expm1(obs[:, 15:17]*np.log1p(GRANARY_FULL)))


def clip(x, lo, hi):
    """np.clip, without its overhead on small arrays."""
    return np.minimum(np.maximum(x, lo), hi)


# Arrays with one entry per villager ("slot"). There is room for a few more people than are
# alive, and more is made when needed (up to MAX_POP), so a small village isn't slowed down by
# hundreds of empty places.
ROOM_STEP = 16
PER_SLOT = ("alive pid sex age energy stomach bag bag_berries hunt_skill growing ripe loc time_here mother father "
            "partner mother_pid father_pid guardian preg preg_father preg_father_pid gen curiosity0 neighbor offer_from offer_kind heard "
            "n_said n_trades n_offers traded_away traded_in gold gold_mined gold_paid gold_got granary_in granary_out "
            "wood stone house prev_valid prev_obs prev_act prev_rew hist_obs hist_act "
            "hist_rew hist_len last_place reversals on_trip trip_forage trip_start").split()
NOBODY = set("pid mother father partner mother_pid father_pid guardian preg preg_father preg_father_pid neighbor offer_from".split())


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
        self.wood = np.zeros(N, np.int64)
        self.stone = np.zeros(N, np.int64)
        self.house = np.zeros(N, np.int64)          # ticks of shelter left, 0 = no house
        self.house_life = cfg.HOUSE_DAYS * cfg.TICKS_PER_DAY
        self.repair_life = cfg.REPAIR_DAYS * cfg.TICKS_PER_DAY
        self.loc = np.zeros(N, np.int64)
        self.time_here = np.zeros(N, np.int64)
        self.mother = np.full(N, -1, np.int64)      # slot of living mother, or -1
        self.father = np.full(N, -1, np.int64)
        self.guardian = np.full(N, -1, np.int64)
        self.partner = np.full(N, -1, np.int64)
        self.mother_pid = np.full(N, -1, np.int64)  # for kinship (survives death)
        self.father_pid = np.full(N, -1, np.int64)
        self.preg = np.full(N, -1, np.int64)        # ticks until birth, -1 = not pregnant
        self.preg_father = np.full(N, -1, np.int64)
        self.preg_father_pid = np.full(N, -1, np.int64)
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

        # gold and the granary
        self.gold = np.zeros(N)                      # gold carried (takes no room in the bag)
        self.gold_mined = np.zeros(N)                # lifetime tallies
        self.gold_paid = np.zeros(N)
        self.gold_got = np.zeros(N)
        self.main_options = main_options(cfg)
        self.act_kind = self.main_options[:, 0]
        self.granary_amounts = granary_amounts(cfg)
        self.granary = np.array([0.0, float(cfg.GRANARY_START) if cfg.GRANARY else 0.0])   # meals of meat, berries
        self.granary_in = np.zeros(N)                # lifetime tallies, in meals
        self.granary_out = np.zeros(N)

        child_senses = CHILD_SENSES.copy()
        if cfg.BRAIN_PHASE:
            start = self.n_obs - len(extra_senses(cfg))
            child_senses.extend([start + 1, start + 2])
        self_inputs = [i for i in range(self.n_obs) if i not in child_senses]
        self.brains = Brains(cfg.MAX_POP, self.n_obs, self.branches, self_inputs, cfg, self.rng)
        # curiosity: putting food in the granary counts as one option, whatever the food, and so does taking some out
        for way in (PUT, TAKE):
            options = np.nonzero(self.act_kind == way)[0]
            self.brains.appeal[options] = 1.0 / max(len(options), 1)
        if cfg.CURIOSITY_WANDER:
            open_places = N_PLACES if cfg.GOLD_MINE else N_PLACES - 1
            self.brains.appeal[list(GO_TO)] = cfg.CURIOSITY_WANDER / (open_places - 1)
        NB = len(self.branches)
        self.prev_valid = np.zeros(N, bool)
        self.prev_obs = np.zeros((N, self.n_obs), np.float32)
        self.prev_act = np.zeros((N, NB), np.int64)
        self.prev_rew = np.zeros((N, 2), np.float32)   # feelings: [own hunger and cold, children's hunger]
        n = cfg.N_STEP
        self.hist_obs = np.zeros((N, n, self.n_obs), np.float32)
        self.hist_act = np.zeros((N, n, NB), np.int64)
        self.hist_rew = np.zeros((N, n, 2), np.float32)
        self.hist_len = np.zeros(N, np.int64)
        self.last_place = np.full(N, -1, np.int64)
        self.reversals = np.zeros(N, np.int64)
        self.on_trip = np.zeros(N, bool)
        self.trip_forage = np.zeros(N, bool)
        self.trip_start = np.zeros(N)

        self.berries = cfg.BERRY_CAPACITY
        self.game = 1.0
        self.tick = 0
        self.version = WORLD_VERSION
        self.history = DeathHistory(self)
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
        return body_size(self.cfg, age_ticks / self.TPY)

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
        self.wood[s] = self.stone[s] = self.house[s] = 0
        self.loc[s] = loc
        self.time_here[s] = 0
        self.mother[s], self.father[s] = mother, father
        self.mother_pid[s] = self.pid[mother] if mother >= 0 else -1
        self.father_pid[s] = self.pid[father] if father >= 0 else -1
        self.partner[s] = -1
        self.preg[s] = -1
        self.preg_father[s] = -1
        self.preg_father_pid[s] = self.guardian[s] = -1
        self.gen[s] = gen
        self.curiosity0[s] = curiosity
        self.prev_valid[s] = False
        self.hist_len[s] = 0
        self.last_place[s] = -1
        self.reversals[s] = 0
        self.on_trip[s] = self.trip_forage[s] = False
        self.trip_start[s] = 0
        self.neighbor[s] = -1
        self.offer_from[s] = -1
        self.heard[s] = 0.0
        self.n_said[s] = 0
        self.n_trades[s] = self.n_offers[s] = 0
        self.traded_away[s] = self.traded_in[s] = 0.0
        self.gold[s] = self.gold_mined[s] = self.gold_paid[s] = self.gold_got[s] = 0.0
        self.granary_in[s] = self.granary_out[s] = 0.0
        self.impression[s, :] = 0.0
        self.impression[:, s] = 0.0
        h_new = self.hunger()[s]
        for par in (mother, father):
            if par >= 0:
                self.impression[par, s] = h_new   # parents learn of the birth
        self.brains.new_brain(s, np.random.default_rng([self.seed, pid, 6]))
        rec = dict(pid=pid, name=self._name(sex), sex="F" if sex == 0 else "M", gen=gen,
                   born=self.tick - age_ticks, died=None, cause=None, age_at_death=None,
                   mother=int(self.mother_pid[s]), father=int(self.father_pid[s]),
                   children=[], adult_children=0, berries=0.0, meat=0.0, hunts=0,
                   kills=0, fed_children=0.0, first_meal_tick=None,
                   hunt_odds=float(self.hunt_odds(np.array([s]))[0]),
                   planted=0.0, harvested=0.0, first_plant_tick=None, first_harvest_tick=None,
                   reached_adulthood=age_ticks >= self.cfg.ADULT_AGE * self.TPY,
                   partner_names=[], guardians=[], wards=[], step_parents=[], fed_wards=0.,
                   food_by_age={}, food_first_adult_year=0.0,
                   sounds=[0] * self.cfg.N_SOUNDS, trades=0, offers=0, traded_away=0.0, traded_in=0.0,
                   first_trade_tick=None,
                   houses_built=0, repairs=0, wood_gathered=0, stone_gathered=0,
                   gold=0.0, gold_mined=0.0, gold_paid=0.0, gold_got=0.0, first_mine_visit=None,
                   granary_in=0.0, granary_out=0.0, first_store_tick=None, first_take_tick=None)
        self.people.append(rec)
        for par in (mother, father):
            if par >= 0:
                self.people[self.pid[par]]["children"].append(pid)
        return s

    def _sync_record(self, s):
        """Copy a villager's running tallies into their record."""
        r = self.people[self.pid[s]]
        r["sounds"] = [int(x) for x in self.n_said[s]]
        r["significant_seen"] = self.brains.significant[s].tolist()
        r["significant_replays"] = int(self.brains.replayed[s])
        r["trades"], r["offers"] = int(self.n_trades[s]), int(self.n_offers[s])
        r["traded_away"], r["traded_in"] = float(self.traded_away[s]), float(self.traded_in[s])
        for k in ("gold", "gold_mined", "gold_paid", "gold_got", "granary_in", "granary_out"):
            r[k] = float(getattr(self, k)[s])

    def _kill(self, s, cause, survivors=None):
        self._sync_record(s)
        self.history.freeze(self, s)
        self.offer_from[self.offer_from == s] = -1
        self.offer_from[s] = -1
        rec = self.people[self.pid[s]]
        rec["died"] = self.tick
        rec["cause"] = cause
        rec["age_at_death"] = self.years(self.age[s])
        # food within reach when they died: in their bag, ripe in their garden, in the granary
        rec["food_left"] = [float(self.bag[s]), float(self.ripe[s]), float(self.granary.sum())]
        single = survivors is None
        if single:
            survivors = self.alive.copy()
            survivors[s] = False
        partner = self.partner[s]
        if partner >= 0 and survivors[partner]:
            for child in rec["children"]:
                self.people[child]["step_parents"].append(int(self.pid[partner]))
        inherit(self, s, survivors)
        self.bag[s] = self.bag_berries[s] = 0
        self.wood[s] = self.stone[s] = self.house[s] = 0
        self.alive[s] = False
        self.prev_valid[s] = False
        self.growing[s] = 0.0
        self.ripe[s] = 0.0
        self.gold[s] = 0.0
        for arr in (self.mother, self.father, self.guardian, self.partner, self.preg_father):
            arr[arr == s] = -1
        self.preg[s] = -1
        if single:
            assign_guardians(self)

    # ============================================================== senses
    def dependents(self):
        """dep[p, c] is True when c is a living child (under adult age) of p."""
        N = self.N
        dep = np.zeros((N, N), bool)
        child = self.alive & (self.age < self.cfg.ADULT_AGE * self.TPY)
        for par in (self.mother, self.father, self.guardian):
            cs = np.nonzero(child & (par >= 0))[0]
            dep[par[cs], cs] = True
        return dep

    def family(self):
        """fam[a, b] is True when a and b are close family: partners, or parent and child (any age)."""
        N = self.N
        fam = np.zeros((N, N), bool)
        for par in (self.mother, self.father, self.guardian):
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
        for l in range(N_PLACES):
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

    def cold(self):
        """Nightly shelter averaged over the day, even on trips to gather food."""
        warmth = self.house.copy()
        for parent in (self.mother, self.father, self.guardian):
            shares = (parent >= 0) & (self.age < self.cfg.ADULT_AGE * self.TPY)
            warmth[shares] = np.maximum(warmth[shares], self.house[parent[shares]])
        return 1.0 - warmth / self.house_life

    def _housing(self, act):
        """An existing house ages each tick. A repair on its final tick saves it."""
        cfg, st = self.cfg, self.stats
        st["collapsed"] += int(((self.house == 1) & (act != REPAIR)).sum())
        np.maximum(self.house - 1, 0, out=self.house)
        for s in np.flatnonzero((act >= CHOP) & (act <= REPAIR)):
            rec = self.people[self.pid[s]]
            if act[s] == CHOP:
                self.wood[s] += 1
                rec["wood_gathered"] += 1
            elif act[s] == QUARRY:
                self.stone[s] += 1
                rec["stone_gathered"] += 1
            elif act[s] == BUILD:
                self.wood[s] -= cfg.BUILD_WOOD
                self.stone[s] -= cfg.BUILD_STONE
                self.house[s] = self.house_life
                rec["houses_built"] += 1
            else:
                self.wood[s] -= cfg.REPAIR_WOOD
                self.stone[s] -= cfg.REPAIR_STONE
                self.house[s] += self.repair_life
                rec["repairs"] += 1

    def sense(self):
        cfg, N = self.cfg, self.N
        h = self.hunger()
        dep = self.dependents()
        same_place = self.loc[None, :] == self.loc[:, None]
        here = dep & same_place
        obs = np.zeros((N, self.n_obs), np.float32)
        obs[:, 0] = h
        obs[np.arange(N), PLACE_SENSE[self.loc]] = 1.0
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
        in_v = self.loc == VILLAGE
        obs[:, 14] = big(self.gold, GOLD_FULL)
        obs[in_v, 15:17] = big(self.granary, GRANARY_FULL)   # everyone in the village sees what's in it
        obs[:, 17] = self.wood / cfg.MATERIAL_CAP
        obs[:, 18] = self.stone / cfg.MATERIAL_CAP
        obs[:, 19] = self.house / self.house_life
        cold = self.cold()
        obs[:, 20] = cold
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
        terms = self.offers[self.offer_kind] * valid[:, None]   # I'd get meat, berries, gold; I'd give the same
        obs[:, o + 4:o + 8] = terms[:, [0, 1, 3, 4]] / cap
        obs[:, o + 8] = np.where(has_nb, big(self.gold[nbs], GOLD_FULL), 0.0)
        obs[:, o + 9:o + 11] = big(terms[:, [2, 5]], GOLD_FULL)
        obs[:, OBS_HEARD:OBS_HEARD+self.heard.shape[1]] = self.heard
        hollow = self.smax(self.age) - self.stomach > 0.05
        child_room = (here & hollow[None, :]).any(1)
        m = self.brains.memory
        if m is not None:
            obs[:, m.full] = clip(self.stomach / self.smax(self.age), 0, 1)
            obs[:, m.care] = (self.discomfort(imp) * cw * dep).sum(1) / np.maximum(dep.sum(1), 1)
            obs[:, m.here] = child_room
            obs[:, m.elapsed:] = m.recent[:N]
        obs[~self.alive] = 0.0

        # What is physically possible right now
        mask = np.zeros((N, sum(self.branches)), bool)
        main_mask(cfg, mask, self.loc, self.bag, self.bag_berries, cap*self.size(self.age) - self.bag,
                  hollow, child_room, self.ripe, self.plot_room(), self.wood, self.stone, self.house, self.granary)
        # what to say: silence, or a sound to someone who is there to hear it
        same = same_place & self.alive[None, :] & self.alive[:, None]
        np.fill_diagonal(same, False)
        o_s = self.branches[MAIN]
        mask[:, o_s] = True
        audience_ok = np.stack([has_nb, (fam & same).any(1), same.any(1)], 1)
        mask[:, o_s + 1:o_s + self.branches[SPEAK]] = np.tile(audience_ok, cfg.N_SOUNDS)
        # what to offer the person next to me: only what I actually carry
        o_o = o_s + self.branches[SPEAK]
        tol = 1e-6
        can_give = ((self.offers[:, 0][None, :] <= meat[:, None] + tol)
                    & (self.offers[:, 1][None, :] <= self.bag_berries[:, None] + tol)
                    & (self.offers[:, 2][None, :] <= self.gold[:, None] + tol))
        mask[:, o_o:o_o + self.branches[OFFER]] = can_give & has_nb[:, None]
        mask[:, o_o] = True
        # accepting is possible when an offer is waiting and I have what it asks for
        o_a = o_o + self.branches[OFFER]
        mask[:, o_a] = True
        mask[:, o_a + 1] = (valid & (terms[:, 3] <= meat + tol) & (terms[:, 4] <= self.bag_berries + tol)
                            & (terms[:, 5] <= self.gold + tol))
        o_g = o_a + self.branches[ACCEPT]
        mask[:, o_g] = True
        mask[:, o_g + 1:] = in_v[:, None]
        return obs, mask, dict(h=h, cold=cold, dep=dep, here=here, imp=imp, fam=fam, same=same, valid=valid)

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
    def load(path, cfg, *, use_saved_phase=False):
        """Load a world saved by save(). Only load files this program wrote itself."""
        with gzip.open(path, "rb") as f:
            v = pickle.load(f)
        if getattr(v, "version", 1) != WORLD_VERSION:
            raise ValueError("this world was saved by an older version of the simulation, "
                             "whose villagers have different senses and actions, so it can't be resumed")
        if use_saved_phase:
            # The CLI may have a newer default. Keep the saved learner without
            # changing the caller's settings for the next new village.
            cfg = SimpleNamespace(**{k: val for k, val in vars(cfg).items() if k.isupper()})
            cfg.BRAIN_PHASE = v.brains.phase
        if v.brains.phase != cfg.BRAIN_PHASE:
            raise ValueError(f"saved phase {v.brains.phase} differs from requested phase {cfg.BRAIN_PHASE}. "
                             "Omit --phase to use the saved phase")
        if (v.n_obs != len(sense_names(cfg))
                or v.branches != branch_sizes(cfg) or v.brains.N != cfg.MAX_POP
                or (v.brains.intentions is not None and v.brains.intentions.path.shape[1] != cfg.PLAN_HORIZON)
                or (v.brains.phase >= 6 and v.brains.CS != cfg.SALIENT_CAPACITY)
                or (v.brains.model is not None and v.brains.model.hidden.shape[-1] != cfg.MODEL_HIDDEN)):
            raise ValueError("the saved brain phase or dimensions differ from the current configuration")
        v.cfg = v.brains.cfg = cfg
        if not hasattr(v, "history"):
            v.history = DeathHistory(v)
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
        if B.model is not None and len(cont):
            B.model.learn(cfg, cont, self.prev_obs[cont], self.prev_act[cont, MAIN], obs[cont], self.stats)
        self._remember(cont, obs, mask)

        # 2. decide
        actor = self.alive & (self.age >= cfg.WALK_AGE * TPY)
        NB = len(self.branches)
        ch = np.zeros((N, NB), np.int64)    # every choice's option 0 = rest / silence / no offer / no
        a_slots = np.nonzero(actor)[0]
        B.main_decision = None
        B.planning = None
        copied = np.zeros(N, bool)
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
            m, f = np.maximum(self.mother[w], self.guardian[w]), self.father[w]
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
                        copied[cs[copy]] = True
                        self.stats["mimicked"] += int(copy.sum())
        act = self.act_kind[ch[:, MAIN]]
        self._decision_stats(a_slots, act, mask, copied, h_before, ch[:, MAIN])
        trace = self.history.begin(self, info, a_slots, ch, mask, copied)
        if B.planning is not None:
            B.intentions.executed(a_slots, copied[a_slots])

        # 3b. dealing and talking (they take no time)
        self._trade(ch, actor, info)
        trace["bag_after_trade"] = self.bag
        self._talk(ch, actor, info, h_before)

        # 4. act in the world
        st = self.stats
        loc0 = self.loc.copy()
        act_count = np.bincount(act[a_slots], minlength=N_ACT).tolist()
        for a_id, c in enumerate(act_count):
            st["actions"][a_id] += c
        # common sense: when hungry at home with food in the bag, do they eat it (or feed a child)?
        could_eat = actor & (loc0 == VILLAGE) & (self.bag >= 0.5) & (h_before >= HUNGRY)
        st["could_eat"] += int(could_eat.sum())
        famished = actor & (h_before >= VERY_HUNGRY)
        st["famished"] += int(famished.sum())
        st["famished_with_food"] += int((famished & (self.bag >= 0.5)).sum())
        st["did_eat"] += int((could_eat & ((act == EAT) | (act == FEED))).sum())

        for go, place in GO_TO.items():
            goes = actor & (act == go)
            self.loc = np.where(goes, place, self.loc)
        for s in np.nonzero(actor & (act == GO_MINE))[0]:
            r = self.people[self.pid[s]]
            if r["first_mine_visit"] is None:
                r["first_mine_visit"] = self.tick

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

        miners = np.nonzero(actor & (act == DIG) & (loc0 == MINE))[0]
        if len(miners):
            got = cfg.GOLD_PER_TICK * self.gather_skill(self.age[miners])
            self.gold[miners] += got
            self.gold_mined[miners] += got
            st["gold_mined"] += got.sum()
            st["mine_ticks"] += len(miners)
            st["miners"].update(self.pid[miners].tolist())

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
            amt = mouthful(cfg, self.size(self.age[eaters]), self.bag[eaters], self.stomach[eaters])
            self.stomach[eaters] += amt
            trace["eaten"][eaters] = amt
            self._take_food(eaters, amt)
            st["eaten"] += amt.sum()
            for s, a_ in zip(eaters, amt):
                r = self.people[self.pid[s]]
                if r["first_meal_tick"] is None and a_ > 0:
                    r["first_meal_tick"] = self.tick

        feeders = np.nonzero(actor & (act == FEED))[0]
        for p in rng.permutation(feeders):
            kids = np.nonzero(info["here"][p] & (smax - self.stomach > 0.05))[0]
            if len(kids) == 0:
                continue
            c = kids[h_before[kids].argmax()]
            amt = min(self.bag[p], cfg.FEED_PER_TICK, max(smax[c] - self.stomach[c], 0.0))
            self._take_food(p, amt)
            self.stomach[c] += amt
            trace["received"][c] += amt
            trace["given"][p] = amt
            st["fed"] += amt
            self.people[self.pid[p]]["fed_children"] += amt
            if self.guardian[c] == p:
                st["ward_meals"] += float(amt)
                self.people[self.pid[p]]["fed_wards"] += float(amt)

        self.bag_berries = clip(self.bag_berries, 0.0, np.maximum(self.bag, 0.0))
        self._use_granary(ch, np.nonzero(actor & ((act == PUT) | (act == TAKE)))[0], h_before)
        self._housing(act)
        cold = self.cold()
        st["cold_sum"] += cold[self.alive].sum()
        st["sheltered_ticks"] += int(((cold < 1) & self.alive).sum())
        st["exposure_ticks"] += int(self.alive.sum())

        # 5. bodies burn energy
        rate = activity_rate(cfg, act, loc0)
        size = self.size(self.age)
        burn = rate * size * np.where(self.preg >= 0, 1 + cfg.PREGNANCY_EXTRA, 1.0)
        burn *= 1 + cfg.COLD_BURN * cold
        # the stomach digests into the body (a full body stops digesting: you feel full)
        digest = digested(cfg, size, self.stomach, self.energy) * self.alive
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
            trace["milk"][infant] = milk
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
            self.guardian[s] = -1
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
        if B.memory is not None and len(a_slots):
            intake = trace["eaten"] + trace["received"] + trace["milk"]
            B.memory.record(a_slots, obs[a_slots], ch[a_slots, MAIN], loc0[a_slots],
                            self.reserves()[a_slots], self.bag[a_slots] / cfg.BAG_CAPACITY,
                            (self.stomach / self.smax(self.age))[a_slots], intake[a_slots] > 0)
        self._trip_stats(actor, loc0, moved)
        self.history.finish(self, trace, h_after, cold)
        survivors = self.alive & ~(starved | old)
        for s in np.nonzero(starved)[0]:
            child = self.age[s] < cfg.ADULT_AGE * TPY
            st["starved_child" if child else "starved_adult"] += 1
            self._kill(s, "starvation", survivors)
        for s in np.nonzero(old)[0]:
            st["old_age"] += 1
            self._kill(s, "old age" if ay[s] >= cfg.OLD_AGE_FROM else "illness or accident", survivors)
        if starved.any() or old.any() or len(just_adult):
            assign_guardians(self)

        # 9. feelings: how much did discomfort drop (or rise) for me and my children?
        dD = self.discomfort(h_before) - self.discomfort(h_after)
        feel_self = dD + cfg.COLD_DISCOMFORT * (info["cold"] - cold)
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
        st["ward_ticks"] += int((alive & (self.guardian >= 0)).sum())
        st["orphan_ticks"] += int((alive & (self.age < adult_t) & (self.age >= cfg.WALK_AGE * TPY)
                                   & (self.mother < 0) & (self.father < 0)).sum())
        adults = alive & (self.age >= adult_t)
        st["adult_hunger"] += h_after[adults].sum()
        st["adult_reserves"] += self.reserves()[adults].sum()
        st["adult_ticks"] += adults.sum()
        kids = alive & (self.age < adult_t) & (self.age >= cfg.WEAN_AGE * TPY)
        st["kid_hunger"] += h_after[kids].sum()
        st["kid_ticks"] += kids.sum()
        for l, c in enumerate(np.bincount(self.loc[actor], minlength=N_PLACES).tolist()):
            st["where"][l] += c
        st["berry_level"] += self.berries / K
        st["game_level"] += self.game
        st["granary_level"] += self.granary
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
        fam, gold = info["fam"], self.gold
        for b in self.rng.permutation(np.nonzero(actor & info["valid"] & (ch[:, ACCEPT] == 1))[0]):
            a, k = self.offer_from[b], self.offer_kind[b]
            # a gives gm meat, gb berries or gg gold, and asks for km meat, kb berries or kg gold
            gm, gb, gg, km, kb, kg = self.offers[k]
            meat_a, meat_b = self.bag[a] - self.bag_berries[a], self.bag[b] - self.bag_berries[b]
            has_goods = (meat_a + tol >= gm and self.bag_berries[a] + tol >= gb and gold[a] + tol >= gg
                         and meat_b + tol >= km and self.bag_berries[b] + tol >= kb and gold[b] + tol >= kg)
            fits = (self.bag[a] - gm - gb + km + kb <= cap[a] + tol
                    and self.bag[b] - km - kb + gm + gb <= cap[b] + tol)
            if not (has_goods and fits):
                st["trades_failed"] += 1
                continue
            self.bag[a] += km + kb - gm - gb
            self.bag_berries[a] += kb - gb
            self.bag[b] += gm + gb - km - kb
            self.bag_berries[b] += gb - kb
            gold[a] = max(gold[a] + kg - gg, 0.0)
            gold[b] = max(gold[b] + gg - kg, 0.0)
            self.gold_paid[a] += gg
            self.gold_got[a] += kg
            self.gold_paid[b] += kg
            self.gold_got[b] += gg
            for giver, getter, g in ((a, b, gg), (b, a, kg)):
                if g > 0:
                    st["gold_flow"][self._kin(giver, getter, fam)] += g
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

    def _kin(self, giver, getter, fam):
        """Which of KIN the one who gets something is to the one who gives it."""
        if giver in (self.mother[getter], self.father[getter]):
            return 0
        if getter in (self.mother[giver], self.father[giver]):
            return 1
        if self.partner[giver] == getter:
            return 2
        return 3 if fam[giver, getter] else 4

    def _use_granary(self, ch, users, hunger):
        """Villagers put food in the granary or take some out, one after the other in random
        order, so nobody can take what somebody else has just taken."""
        cfg, st = self.cfg, self.stats
        for s in self.rng.permutation(users):
            who = int(np.searchsorted((10 * self.TPY, cfg.ADULT_AGE * self.TPY), self.age[s], side="right"))
            orphan = who < 2 and self.mother[s] < 0 and self.father[s] < 0
            way, kind = self.main_options[ch[s, MAIN]]
            amount = self.granary_amounts[ch[s, AMOUNT]]
            r = self.people[self.pid[s]]
            if way == PUT:
                have = self.bag_berries[s] if kind == BERRIES else self.bag[s] - self.bag_berries[s]
                x = max(min(amount, have), 0.0)
                self.granary[kind] += x
                self.granary_in[s] += x
                st["granary_in"][kind] += x
                st["granary_who"][who, 0] += x
                st["granary_orphans"][0] += x if orphan else 0.0
                st["granary_hungry"][0] += x if hunger[s] >= HUNGRY else 0.0
                self.bag[s] -= x
                if kind == BERRIES:
                    self.bag_berries[s] -= x
                first, group = "first_store_tick", "storers"
            else:
                space = cfg.BAG_CAPACITY * self.size(self.age[s]) - self.bag[s]
                x = max(min(amount, self.granary[kind], space), 0.0)
                self.granary[kind] -= x
                self.granary_out[s] += x
                st["granary_out"][kind] += x
                st["granary_who"][who, 1] += x
                st["granary_orphans"][1] += x if orphan else 0.0
                st["granary_hungry"][1] += x if hunger[s] >= HUNGRY else 0.0
                self.bag[s] += x
                if kind == BERRIES:
                    self.bag_berries[s] += x
                first, group = "first_take_tick", "takers"
            if x > 0:
                st[group].add(r["pid"])
                if r[first] is None:
                    r[first] = self.tick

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
        react[np.arange(N), self.act_kind[ch[:, MAIN]]] = 1.0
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
                        ch[:, OFFER] > 0, loc == MINE, self.gold > 0], 1).astype(np.float64)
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
        if n == 1:
            # Use only the last turn, even when resuming a save with longer history buffers.
            self.brains.remember(cont, self.prev_obs[cont], self.prev_act[cont], self.prev_rew[cont],
                                 obs[cont], mask[cont], np.full(len(cont), g, np.float32))
            return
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
            fid = int(self.preg_father_pid[m])
            self.preg[m] = -1
            self.preg_father[m] = -1
            self.preg_father_pid[m] = -1
            father_gen = self.people[fid]["gen"] if fid >= 0 else (self.gen[f] if f >= 0 else 0)
            gen = 1 + max(self.gen[m], father_gen)
            s = self._spawn(sex=int(self.rng.integers(2)), age_ticks=0, mother=m, father=f,
                            gen=gen, energy_frac=0.7, loc=self.loc[m],
                            curiosity=cfg.CURIOSITY_CHILD)
            if s >= 0:
                if f < 0 and fid >= 0:
                    self.father_pid[s] = fid
                    self.people[self.pid[s]]["father"] = fid
                    self.people[fid]["children"].append(int(self.pid[s]))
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
            self.preg_father_pid[w] = self.pid[self.partner[w]]

    def _related(self, a, b):
        ma, fa, mb, fb = self.mother_pid[a], self.father_pid[a], self.mother_pid[b], self.father_pid[b]
        pa, pb = self.pid[a], self.pid[b]
        if (ma >= 0 and ma == mb) or (fa >= 0 and fa == fb):
            return True
        return (pa in (mb, fb) or pb in (ma, fa) or pa in self.people[pb]["guardians"]
                or pb in self.people[pa]["guardians"])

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
    def _decision_stats(self, actors, act, mask, copied, h, option):
        st, b = self.stats, self.brains
        st["decisions"] += len(actors)
        opportunity = actors[mask[actors, EAT] & (h[actors] >= HUNGRY) & (self.bag[actors] >= 0.5)]
        st["eat_available"] += len(opportunity)
        st["eat_skipped"] += int((act[opportunity] != EAT).sum())
        if b.planning is not None:
            habit, depth, trust = b.planning
            used = (depth > 0) & ~copied[actors] & ~b.main_decision[2]
            book = b.intentions
            emergency = book.emergency[actors]
            st["emergencies"] += int(emergency.sum())
            st["emergency_searches"] += int((emergency & (depth > 0)).sum())
            status = book.status[actors]
            if b.phase >= 8:
                st["low_reserve_searches"] += int(book.low_reserve[actors].sum())
                st["protected_plans"] += int(((status == PROTECTED) & ~copied[actors]).sum())
            continued = (status == CONTINUE) & ~copied[actors]
            st["continued"] += int(continued.sum())
            st["intent_changed"] += int((continued & (option[actors] != habit)).sum())
            st["abandoned"] += int(((status == ILLEGAL) | (status == MISMATCH) | (status == REVALUED)).sum())
            st["planned"] += int(used.sum())
            st["changed"] += int((used & (habit != b.main_decision[1])).sum())
            st["plan_depth"] += int(depth[used].sum())
            st["plan_confidence"] += float(trust[used].sum())
        # Measure a complete expedition from before the outbound turn (including
        # any trade) to after returning. An unsuccessful hunt still counts.
        leaving = actors[(self.loc[actors] == VILLAGE) & ((act[actors] == GO_BUSHES)
                         | (act[actors] == GO_FOREST) | (act[actors] == GO_MINE))]
        self.on_trip[leaving] = True
        self.trip_start[leaving] = self.energy[leaving] + self.stomach[leaving] + self.bag[leaving]
        self.trip_forage |= self.on_trip & (self.loc != VILLAGE) & (act == FORAGE)

    def _trip_stats(self, actor, loc0, moved):
        st = self.stats
        reverse = actor & moved & (self.loc == self.last_place)
        self.reversals = np.where(reverse, self.reversals + 1, 0)
        self.last_place[:] = loc0
        st["loop_turns"] += int((self.reversals >= 3).sum())
        home = self.on_trip & actor & (self.loc == VILLAGE)
        finished = home & self.trip_forage
        st["food_trips"] += int(finished.sum())
        st["trip_gain"] += float((self.energy + self.stomach + self.bag - self.trip_start)[finished].sum())
        self.trip_forage[home] = self.on_trip[home] = False

    def _new_year_stats(self):
        NS = self.cfg.N_SOUNDS
        self._early_eaten = 0.0
        self._early_gath = 0.0
        self.stats = dict(actions=[0] * N_ACT, where=[0] * N_PLACES, berries=0.0, meat=0.0, mimicked=0,
                          forecasts=np.zeros((3, 7)), decisions=0, planned=0, changed=0, plan_depth=0,
                          emergencies=0, emergency_searches=0, continued=0, intent_changed=0, abandoned=0,
                          low_reserve_searches=0, protected_plans=0,
                          placements=0, ward_meals=0., ward_ticks=0, inherited_houses=0, inherited_food=0.,
                          estate_deposits=0.,
                          plan_confidence=0., food_trips=0, trip_gain=0., loop_turns=0,
                          eat_available=0, eat_skipped=0,
                          eaten=0.0, fed=0.0, hunt_ticks=0, kills=0, births=0,
                          starved_child=0, starved_adult=0, old_age=0, came_of_age=0,
                          pop_ticks=0, child_ticks=0, adult_hunger=0.0, adult_ticks=0,
                          kid_hunger=0.0, kid_ticks=0, adult_reserves=0.0, berry_level=0.0, game_level=0.0,
                          hunt_ticks_f=0, kills_f=0, planted=0.0, harvested=0.0, spoiled=0.0,
                          farmers=set(), meat_spoiled=0.0,
                          collapsed=0, cold_sum=0.0, sheltered_ticks=0, exposure_ticks=0,
                          offers=0, trades=0, trades_failed=0, trade_family=0, meals_traded=0.0,
                          offers_made=np.zeros(self.branches[OFFER]),
                          trade_kinds=np.zeros(self.branches[OFFER]),
                          sounds=np.zeros((NS, len(AUDIENCES))),
                          speak_ctx=np.zeros((NS, len(CONTEXTS))),
                          ctx_base=np.zeros(len(CONTEXTS)), ctx_base_n=0,
                          listen=np.zeros((NS, N_PLACES, len(REACTIONS))),
                          listen_base=np.zeros((N_PLACES, len(REACTIONS))),
                          gold_mined=0.0, mine_ticks=0, miners=set(),
                          granary_in=np.zeros(2), granary_out=np.zeros(2), granary_level=np.zeros(2),
                          storers=set(), takers=set(), could_eat=0, did_eat=0, famished=0, famished_with_food=0,
                          # meals [put in, taken out]: by age group, by orphans, while hungry
                          granary_who=np.zeros((len(AGE_GROUPS), 2)), granary_orphans=np.zeros(2),
                          granary_hungry=np.zeros(2), orphan_ticks=0,
                          gold_flow=np.zeros(len(KIN)))      # gold handed over in trades, by who got it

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
                   houses=int((self.house > 0).sum()), houses_built=st["actions"][BUILD],
                   repairs=st["actions"][REPAIR], collapsed=st["collapsed"],
                   wood_gathered=st["actions"][CHOP], stone_gathered=st["actions"][QUARRY],
                   cold=st["cold_sum"] / max(1, st["exposure_ticks"]),
                   sheltered=st["sheltered_ticks"] / max(1, st["exposure_ticks"]),
                   expert_hunters=int((self.alive & (self.hunt_odds(np.arange(self.N)) >= 0.8)).sum()),
                   garden_food=float(self.growing.sum() + self.ripe.sum()),
                   meat_spoiled=st["meat_spoiled"],
                   offers=st["offers"], trades=st["trades"], trades_failed=st["trades_failed"],
                   trade_family=st["trade_family"], meals_traded=st["meals_traded"],
                   offers_made=st["offers_made"].tolist(), trade_kinds=st["trade_kinds"].tolist(),
                   sounds=st["sounds"].tolist(), speak_ctx=st["speak_ctx"].tolist(),
                   ctx_base=st["ctx_base"].tolist(), ctx_base_n=st["ctx_base_n"],
                   listen=st["listen"].tolist(), listen_base=st["listen_base"].tolist(),
                   could_eat=st["could_eat"], did_eat=st["did_eat"],
                   famished=st["famished"], famished_with_food=st["famished_with_food"],
                   gold_mined=st["gold_mined"], mine_ticks=st["mine_ticks"], miners=len(st["miners"]),
                   gold_held=float(self.gold.sum()),
                   # meals of [meat, berries]
                   granary_in=st["granary_in"].tolist(), granary_out=st["granary_out"].tolist(),
                   granary_level=(st["granary_level"] / TPY).tolist(), granary_now=self.granary.tolist(),
                   storers=len(st["storers"]), takers=len(st["takers"]),
                   granary_who=st["granary_who"].tolist(), granary_orphans=st["granary_orphans"].tolist(),
                   granary_hungry=st["granary_hungry"].tolist(), orphans=st["orphan_ticks"] / TPY,
                   gold_flow=st["gold_flow"].tolist(),
                   alive_now=int(self.alive.sum()))
        row["households"] = {k: st[k] for k in ("placements", "ward_meals", "ward_ticks", "inherited_houses",
                                              "inherited_food", "estate_deposits")}
        row["thinking"] = {k: st[k] for k in ("decisions", "planned", "changed", "plan_depth",
                           "emergencies", "emergency_searches", "continued", "intent_changed", "abandoned",
                           "plan_confidence", "food_trips", "trip_gain", "loop_turns", "eat_available",
                           "eat_skipped", "exposure_ticks")}
        row["thinking"]["forecasts"] = st["forecasts"].tolist()
        if self.brains.phase >= 8:
            row["thinking"].update(low_reserve_searches=st["low_reserve_searches"],
                                   protected_plans=st["protected_plans"])
        self.year_log.append(row)
        for s in np.nonzero(self.alive)[0]:
            self._sync_record(s)
        self._fit()
        self._new_year_stats()
