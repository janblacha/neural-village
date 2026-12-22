"""
Every adjustable number in the simulation lives here.

Nothing in this file tells a villager WHAT to do. These numbers only describe
the world (how much food a bush gives, how fast a body burns energy, how long
people live) and how the brains learn (how big they are, how fast they adjust).
"""

# ---------------------------------------------------------------- time ---
TICKS_PER_DAY = 8            # one tick is roughly two waking hours
DAYS_PER_YEAR = 365
TICKS_PER_YEAR = TICKS_PER_DAY * DAYS_PER_YEAR
YEARS = 100                  # how long one run lasts
EARLY_DAYS = 120             # the report shows the first 120 days day by day

# ------------------------------------------------------------- people ---
MAX_POP = 160                # hard ceiling (only for computer memory; bigger villages run slower)
START_COUPLES = 4            # the first generation: 4 men and 4 women
START_AGE = (18, 24)         # ...aged 18-24, with blank (random) brains

WEAN_START = 0.5             # from this age milk is gradually replaced by other food...
WEAN_AGE = 2                 # ...until it stops completely at this age
WALK_AGE = 5                 # from this age a child makes its own decisions
INDEPENDENCE_START = 10      # parents' empathy for a child fades from this age...
ADULT_AGE = 15               # ...to nothing at this age, when you are an adult
FERTILE_AGE = (18, 42)       # women can conceive in this age range
PREGNANCY_YEARS = 0.75
BIRTH_SPACING = 3            # no new pregnancy while the youngest child is under this age

# Natural death (illness, accident, old age): yearly chance = BASE + A * exp(B * (age - 15))
# (about 2% a year at 60, 6% at 70, 17% at 80)
OLD_AGE_BASE = 0.002
OLD_AGE_A = 0.00025
OLD_AGE_B = 0.10
OLD_AGE_FROM = 50            # a natural death before this age is recorded as illness or accident

# --------------------------------------------------------------- body ---
# Food is measured in "meals". An adult burns roughly one meal a day.
ENERGY_MAX = 24.0            # a full adult body holds ~3 weeks of reserves
STOMACH_SIZE = 2.0           # an adult stomach holds about two meals...
DIGEST_PER_TICK = 0.25       # ...which it digests into the body over about a day
HUNGER_FROM_STOMACH = 0.5    # the hunger feeling: half "empty stomach", half "shrinking reserves"
BAG_CAPACITY = 6.0           # how much food an adult can carry
EAT_PER_TICK = 2.0           # how much an adult can eat in one tick
FEED_PER_TICK = 1.5          # how much a parent can hand to a child in one tick

# Energy burned per tick by an adult (children burn less, in proportion to body size)
BURN_REST = 0.09
BURN_WALK = 0.15
BURN_GATHER = 0.13
BURN_HUNT = 0.17
PREGNANCY_EXTRA = 0.15       # +15% burn while pregnant
NURSING_COST = 1.25          # making 1 meal of milk costs the mother 1.25 meals

# --------------------------------------------------------------- food ---
BERRY_YIELD = 0.50           # meals per tick of gathering (small but certain)
BERRY_CAPACITY = 400.0       # total berries the bushes can hold
BERRY_REGROW = 0.03          # regrowth speed of the bushes
BERRY_REGROW_BASE = 0.3

HUNT_CHANCE = 0.15           # a complete beginner's chance per tick of hunting to make a kill...
MEAT_PER_KILL = 5.0          # ...which is a big haul
HUNT_CHANCE_BEST = 0.99      # the best odds anyone can get with practice (never quite reached)
HUNT_LEARN = 0.03            # each kill closes this share of the gap between a hunter's skill and perfection
                             # (skill comes only from one's own kills: nobody is born with it)
FEMALE_HUNT_FACTOR = 0.85    # hidden: a woman's odds of a kill are multiplied by this
                             # (no villager can sense it; only the report reveals it)
# The forest is the limit: each kill makes game scarcer, and the odds of a kill
# (for beginners and experts alike) are multiplied by how much game is left.
GAME_DEPLETION = 0.01        # each kill makes game a little scarcer: a full forest holds about 100 kills.
                             # The forest regrows fastest when half full, and then feeds about 20 people.
                             # Set 0.02 for a forest half that size: expert hunters then empty it
                             # every 20 years or so, and the village starves (an overhunting famine)
GAME_REGROW = 0.02
GAME_REGROW_BASE = 0.001

# Gardens: anyone can plant berries in their own plot in the village instead of eating them.
GARDEN_PLOT_SIZE = 6.0       # a plot has room for this many meals of berries (seed), growing or ripe
PLANT_PER_TICK = 2.0         # how much one can plant in one tick
GROW_DAYS = 5                # planted berries ripen after this many days...
GROW_YIELD = 4.0             # ...into this many times as much food
HARVEST_PER_TICK = 2.0       # how fast an adult picks their own ripe crop (children are slower)
CROP_SPOIL_PER_DAY = 0.02    # ripe crop left in the ground rots away at this rate
# Only the planter can harvest a plot; when they die, whatever is in it goes to waste.
# (The brains look only about a week ahead, so crops that took months to grow
#  could never be connected to the planting. See DISCOUNT below.)

MEAT_SPOIL_PER_DAY = 0.5     # share of the meat in a bag that goes bad each day (berries keep).
                             # A big kill is more than one person can eat before it spoils, which gives
                             # a reason to trade it. Set 0 and meat never spoils.

# ------------------------------------------------------ trade and talk ---
# Besides its main action, every turn a villager can say something, make an offer and
# accept an offer. These take no time. "The person next to me" is a random other villager
# in the same place, drawn again every turn.
TRADE_AMOUNTS = (1, 2, 4)    # an offer gives (and asks for) nothing, or one of these amounts, in meals,
                             # of meat or of berries. The person it is made to can accept it on their
                             # next turn; it happens only if both still have the goods.
N_SOUNDS = 4                 # sounds anyone can make, to the person next to them, their family there,
SOUND_NAMES = ("ba", "ki", "mu", "to")   # or everyone there. They do nothing by themselves: any
                             # meaning is up to the villagers. (The names are labels for the report.)

# --------------------------------------------------------------- mind ---
# The only "rewards" are feelings: the drop (or rise) of discomfort.
#   discomfort(hunger) = hunger + hunger**2   (hunger goes from 0 = full to 1 = starving;
#   the square makes being very hungry much worse than being a little hungry)
# where the hunger feeling mixes an empty stomach and depleted body reserves (see above).
# Each tick a villager feels  (discomfort before) - (discomfort after)
# for its own hunger, plus EMPATHY times the same, averaged over its children.
EMPATHY = 1.0
FEELING_SCALE = 5.0          # just a unit conversion for the learning maths

HIDDEN = (32, 32)            # neurons in the two hidden layers of each brain part (SELF and CARE)
DISCOUNT = 0.98              # how much the future matters (per tick): 0.98 means a brain looks
                             # about 50 ticks (~6 days) ahead; closer to 1 = more foresight, slower learning
LEARNING_RATE = 3e-3         # a young brain learns fast...
LEARNING_RATE_LATE = 1e-3    # ...and settles down with experience
LEARNING_RATE_FADE = 3000    # (ticks of own experience)
BATCH = 32                   # memories replayed per learning step
MEMORY_RECENT = 3000         # recent experiences each villager remembers...
MEMORY_LIFELONG = 3000       # ...plus a random sample of moments from its whole life
WATCH_MEMORY_SIZE = 4000     # recent things a child has watched its parents do
MIN_MEMORIES = 64            # learning starts once a villager has this many
LEARN_STEPS_PER_TICK = 3     # replays per tick while a brain is young...
LEARN_EXTRA_UNTIL = 3000     # ...after this much own experience, one per tick
N_STEP = 4                   # each memory links an action to the feelings of the next 4 ticks
TARGET_SMOOTHING = 0.01
GRAD_CLIP = 5.0
SURPRISE_LIMIT = 1.0          # how big a surprise (prediction error) can be counted in one lesson;
                              # bigger surprises are capped so one odd moment can't scramble a brain

# Curiosity: the chance of trying something random instead of the best-known
# option. It shrinks as a villager gains experience.
CURIOSITY_FIRST_GEN = 1.0    # the first villagers know nothing, so they try everything
CURIOSITY_CHILD = 0.3        # children are curious; it fades as they approach adulthood
CURIOSITY_MIN = 0.02
CURIOSITY_FADE = 300         # ticks of own experience for curiosity to fade by ~63%
# Desperation: when a villager gets very hungry, it becomes more willing
# to try something different. Nothing says WHAT to try. Above DESPERATION_FROM hunger
# the chance of an untested action climbs, up to DESPERATION at starvation.
DESPERATION = 0.6
DESPERATION_FROM = 0.6

# Learning by watching: while a child is with a parent, it learns
# "in that situation, do what they did".
IMITATION_WEIGHT = 0.5
IMITATION_MARGIN = 0.3
# Mimicry: a child who is with a parent sometimes just does what the parent is doing
# right now (tags along to the bushes, gathers when the parent gathers...). The child
# then feels the consequences itself. Chance per tick, from walking age to adulthood:
MIMICRY_START = 0.6
MIMICRY_END = 0.1
