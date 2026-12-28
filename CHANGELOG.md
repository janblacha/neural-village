# Changelog

Every change to the Neural Village simulation, newest first. Each version lists what
was added, changed and fixed. It also shows how the test worlds did, so you can see
what each change did to the villages.

The version number is shown at the top of every report.

## v0.08 alpha · 2026-12-28

### Food forecasts and the default brain

**New worlds use Phase 7.** A planner in Phase 6 could imagine a trace of
food appearing in an empty bag during rest and then count it as a large meal.
Phase 7 tracks food through the bag, stomach and energy reserves across the
whole plan. Eating moves the same amount out of the bag and into the stomach.
Villagers still learn how much food an uncertain activity might yield.

Phase 8 remains available with `--phase 8`. As usable energy runs low,
villagers give less weight to learned long-term values. They can defer
random exploration when a forecast shows a safe recovery. Both phases
keep the same rewards and the same costs for hunger and cold.

### Six matched seeds through year 25

Each column covers seeds 1–6. Rates use the total time people lived across
all six villages. The Phase 6 village on seed 5 died out in year 20 and
contributed zero survivors and no further person-years.

| Measure | Phase 6 | Phase 7 | Phase 8 |
| --- | ---: | ---: | ---: |
| Alive at year 25 | 68 | 151 | 151 |
| Villages that died out | 1 | 0 | 0 |
| Births | 74 | 135 | 154 |
| Reached adulthood | 29 | 53 | 56 |
| Adults who starved | 35 | 12 | 20 |
| Children who starved | 13 | 11 | 18 |
| Total starvation deaths | 48 | 23 | 38 |
| Person-years | 1,465.3 | 2,653.3 | 2,866.7 |
| Starvation deaths per 1,000 person-years | 32.76 | 8.67 | 13.26 |
| Decisions at 75% hunger or higher per 1,000 decisions | 3.62 | 1.96 | 3.71 |

Phase 8 had fewer starvation deaths through year 20, with 11 against
Phase 7's 18. Over the last five years, Phase 8 added 27 deaths from
starvation and Phase 7 added five. Two villages accounted for 21 of those
27 deaths, with 13 on seed 2 in year 24 and eight on seed 6 in year 25.

Phase 7 had the lowest starvation rate and the fewest decisions under
severe hunger, so it is the default. Six seeds give a limited picture of
rare famines. Matching seeds aligns starting conditions, and later random
events can diverge as villagers make different choices.

### Viewing, comparing and resuming worlds

- Open `run_live.bat` for the Panda3D viewer. Choose a speed, pause, step
  through turns or inspect a villager. Stopping finishes the current year
  and saves the world.
- Resume a v0.07 or v0.08 world without specifying `--phase` to keep its
  original brain phase in either runner.
- Use `tools/compare_survival.py` to pair saved villages by seed, export
  JSON and build an offline HTML dashboard with a year slider, selectable
  trends and per-village results. The [README](README.md#compare-saved-villages)
  includes the commands for generating a comparison and running the checks.

## v0.07 alpha · 2026-12-23

### Decisions and learning

Phase 6 is the default. Villagers can follow an imagined sequence across turns.
They reconsider when a step becomes impossible, the outcome differs from the
forecast or another option becomes more attractive. At 75% hunger or higher
they attempt a fresh search every turn. Exploration and copying remain possible.

Each brain keeps a sample of experiences involving severe hunger, a large
change in personal or child discomfort, or a surprising outcome. Up to four
of these memories enter each training batch with their original rewards.
The costs of hunger and cold are unchanged.

### Guardians and inheritance

Orphans under 15 can join another household, with priority for step-parents
and relatives. A guardian shares shelter and can learn to feed a ward. Families
can inherit houses, supplies, food, crops and gold. Biological parent records
survive deaths during pregnancy and the reuse of a villager's slot.

### Records

The runner saves a compressed decision log for everyone, including survivors.
Each fresh search records its best simulated path. The final-days explorer
compares the predictions with subsequent actions and outcomes. Run JSON includes
guardian appointments and estate transfers. Start a fresh v0.07 world because
the new memory and family records change the save format.

### Fresh 60-minute session

| Seed | Years | Births | Reached adulthood | Starved | Other deaths | Alive at end |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 78 | 16 | 13 | 20 | 4 | 0 |
| 2 | 38 | 18 | 8 | 11 | 3 | 12 |

Seed 2 used the remaining time after seed 1 died out. Its last year started
26.8 seconds before the shared cutoff and finished 7.0 seconds after it.
Across 2,798,709 decisions, villagers followed 1,005,578 steps from earlier
plans. All 10,402 turns at or above 75% hunger included a fresh search.
Guardians fed four children 202.6 meals across six assignments. Heirs took
over 27 houses.

When planning changed the decision to go home, villagers arrived at least
50% hungry with half a meal or more and had a next turn in 1,859 cases.
Of those, 1,059 forecasts specified eating next and villagers did so 978
times (92.4%). The two worlds ran for different lengths of time. This session
does not isolate the effect of any one change.

## v0.06 alpha · 2026-12-23

### The predictive brain

Each villager gets eight turns of private working memory and a neural network
that learns the physical outcomes of their own choices. Planning compares legal
sequences up to eight turns ahead. Experience and recent prediction errors
determine how much to trust a path. Settled habits are reconsidered periodically,
more often on close calls and after surprises. Hunger, cold, empathy, exploration
and the real rewards are unchanged.

The `--phase` switch selects a cumulative experiment from 0 to 5. The default is
5. Forecast errors, changed decisions, repeated travel, skipped meals, trip
balances and starvation rates appear in reports and run JSON. Death histories
distinguish the habitual favourite from the final scores. A fresh world is
required because the input and replay dimensions changed.

### First-year checks

Twelve fresh worlds ran for 2,920 turns each. Seed 1 exercised all phases.
Seeds 2 and 14 also exercised phases 0, 1 and 5. All original year-one statistics
for phase 0 matched the archived one-step runs. Seed 1 had identical behaviour
in phases 1 and 2, when the forecast model only learns and records predictions.

| Three matched seeds | Starved | Born | Alive | Repeated travel | Net meals per food trip |
|---|---:|---:|---:|---:|---:|
| Original learner | 9 | 4 | 19 | 1.30% | +0.303 |
| Working memory and additional senses | 1 | 4 | 27 | 0.57% | +0.194 |
| Full predictive brain | 0 | 3 | 27 | 0.36% | +0.026 |

Planning changed 6,485 of 70,080 decisions in phase 5. Hungry settlers had fewer
opportunities to eat with half a meal available, but skipped a larger fraction
of them (123/180 against 437/926 originally). Garden harvests rose from 8,089 to
10,361 meals. These runs cover startup behaviour only. The first generation of
children had yet to reach decision age.

## v0.05 alpha · 2026-12-23

### One-step learning, 20-minute session
Reduced the direct reward window from four ticks to one. The hunger weights are
now 30% stomach and 70% reserves. The prediction error limit rose from 1 to 2,
and desperation now contributes up to 30% exploration instead of 60%. The discount,
cold discomfort and cold energy cost stayed at 0.98, 0.11 and 6%.

Fresh seeds 1–16 shared the same deadline. Fifteen villages died out. Seed 16
finished year 11 with two males alive. Over 179 simulated years there were 71
births, four children reaching adulthood and 194 starvation deaths. Across seeds
1–3, six villagers survived to year 4 compared with 31 under the previous settings.

Among starvation victims aged five and older, eating occurred on 26.3% of final-month
turns with an empty stomach, at least half a meal and eating available, up from
15.7% in the previous session. Time carrying less than 0.01 meals also rose, from
31.4% to 51.6%. These groups cover different seeds and ages. The combined changes
do not establish which individual parameter affected survival.

### Final 30 days
- Every death now preserves up to 240 turns. The report lets you select a person,
  filter their turns and compare their actions with the available neural scores.
  The full records are in `death_history_seed<N>.json`.
- Includes location, hunger, cold, inventory, food intake, feeding, milk, exploration
  and copying. The recorder reuses the scores from the decision without extra draws.
- Existing v0.05 saves start recording on resume. New checkpoints also preserve
  partial histories. The tests in `tools/check_death_history.py` cover this,
  simultaneous deaths, slot reuse, dependent children and parental copying.

The first 20-minute session with recording continued seed 1 from year 100 to
extinction in year 133. Seed 2 died out in year 51. Seed 3 finished year 56
with five survivors. Each of the 68 new deaths had all 240 turns recorded.
Of 62 starvation victims, 52 were at least five and 35 carried half a meal or more.
In their final 30 days there were 1,625 turns with hunger at least 50%, at least
half a meal in the bag and eating available. They ate on 278 of those turns,
rested on 358 and built or repaired a house on 10.

### Houses and cold
- Villagers can gather wood in the forest and stone at the bushes. They build and
  maintain their own houses in the village. Children can share a parent's shelter.
- Houses lose warmth steadily. After 60 days they can be repaired, and after 120 days
  without upkeep they collapse. Cold increases discomfort and energy use.
- Four new senses and four main actions bring the default brain to 44 inputs and
  137 outputs. Older worlds cannot be resumed with these brains.
- The live page, yearly records and final report track housing and cold. The people
  table lists individual contributions to gathering, construction and repairs.

### Timed runs
- `--minutes 60` stops starting years after one hour. It finishes the current year,
  saves the world and writes the report. An explicit `--years` also limits the run.
- `tools/check_housing_and_timer.py` tests resource use, shelter, warmth, wear,
  repairs, persistence and the deadline.

### Twenty-minute session with lower cold penalties
Reduced full-exposure discomfort from 0.25 to 0.11 and the extra energy cost from
8% to 6%. House costs, wear, repair and the learning discount stayed the same.
Seed 1 finished 100 years with 13 people and 11 houses. Villagers had shelter
94.6% of the time. Of 31 starvation deaths, 28 were aged five or older, and 21
of those still carried at least half a meal.

Through year 26, this seed had 15 births and 8 starvation deaths, compared with
8 births and 15 starvation deaths in the earlier run. The earlier village died
out that year. This comparison covers only one seed.

### One-hour session with the original cold penalties
Started with seed 1 and used the time left after each extinction for a fresh seed.
Seeds 1–7 died out in years 26, 37, 34, 59, 68, 31 and 19. Seed 8 finished year 77
with 17 people and 14 houses. Its last year started less than a second before the
deadline and finished about 15 seconds after it. Year 78 never started.

Across 351 simulated years the villagers gathered 15,409 wood and 15,413 stone,
built 289 houses and made 14,270 repairs. Wear destroyed 138 houses. Villagers
had shelter for 97.5% of their time and felt 24.8% of maximum cold on average.
Of 167 deaths, 154 were from starvation. These runs had no control group to
separate the effects of housing, cold and the additional choices.

## v0.04 alpha · 2026-12-22

A communal granary, a gold mine, and brains that practise all their lives.

### New goals
Until v0.03 the goal was to tune the village until people lived full lives and raised children.
From now on:
1. **Villagers must stay capable of sensible behaviour.** If hungry people don't eat the food
   they have, their brains are at fault, and that gets fixed.
2. **New mechanics are experiments.** How do they affect the villagers, how are they used, if at
   all, and do villagers find uses nobody thought of? Ignoring a mechanic, or dying out because
   of it, is a result and isn't tuned away.

The report no longer says "Goal met" or "Goal not met". It says what became of the village, and
separately checks whether people act sensibly: how much time they spend badly hungry while
carrying food, and how many of those who starved still had food in their bag.

### Fixed (mostly): starving with food in hand
The new check showed that most people who starved had food in their bags. The founders were hit
worst, usually in years 4 to 6. Two changes helped:
- **Practice never stops.** Brains replay their memories three times a turn all their lives. Until
  v0.03 they dropped to one replay after their first year, and founders often starved soon after
  (`LEARN_EXTRA_UNTIL`).
- **No more pointless actions.** People could spend turns feeding a child that was already full, or
  gathering into a full bag. Eating now needs room in the stomach, feeding needs a child with room
  in its stomach, and gathering, hunting and harvesting need room in the bag.

| 8 villages without granary or mine, first 7 years | Starved (over 5 years old) | Alive in year 7, per village |
|---|---|---|
| Before (3 years of extra practice) | 8 | 14.1 |
| No pointless actions | 5 | 14.4 |
| **No pointless actions, practice never stops (kept)** | **1** | **15.4** |
| Hunger that hurts as long as it lasts (dropped) | 24 | 10.9 |
| ...and no pointless actions (dropped) | 22 | 9.9 |
| ...and practice never stops (dropped) | 5 | 14.4 |

### Added
- **The granary.** Food in it never goes bad, but it belongs to nobody.
  - Anyone in the village can put in or take out meat or berries, 1, 2 or 4 meals at a time or
    as much as possible, no matter who put it there.
  - Everyone in the village sees how much meat and how many berries are in it. Nobody can see
    it from elsewhere.
  - Using it takes a turn, like eating or planting. People use it one after the other in random
    order, so two people can't take the same food.
- **The gold mine**, a fourth place to go. Digging always gives gold: about one piece a turn for
  an adult, less for children and old people. The mine never runs out.
  - Gold can't be eaten and does nothing by itself. It never goes bad and takes up no room in a
    bag. When someone dies, their gold is lost with them.
  - It can be split: villagers can offer or ask for 0.25, 1 or 4 pieces in a trade.
  - Everyone can sense the gold they carry, the gold the person next to them carries, and the
    gold in an offer made to them. Going to the mine is a choice they always have, just like
    going to the bushes.
- **7 new senses** (40 in all).
- **Report:** "The granary" and "Gold" sections, charts for both, new tiles and highlights, and
  four new columns in the people table. **Live page:** two new tiles.
- `tools/check_granary_and_gold.py`: 48 checks of the new rules.

### Changed
The first version of this killed most founders. With random brains, every extra place to
wander to and every extra thing to do makes it less likely to stumble on food in time. With the
gold mine added, 116 of 128 founders starved in their first 120 days, against 8 without the new
places. Nobody is told what to do; these changes only make the start fairer:
- **Supplies.** The founders arrive with 100 meals of berries in the granary, about 12 days' worth
  (`GRANARY_START`).
- **Wandering.** When a curious villager tries something at random, "go somewhere else" now
  counts as one option shared by all places, instead of one option per place
  (`CURIOSITY_WANDER`). Adding a place no longer makes beginners wander more.
- **Digging is its own action**, separate from gathering food. At first they were the same
  action, and hungry villagers dug for gold as if it were food.
- **How much to put in or take out is a separate, fifth choice.** Together with the longer
  learning, this cut the number of founders who starved in their first 3 years from 25 to about
  10 of 80.
- **Brains:** 40 senses (33 before) and 133 outputs (72 before).
- **Old saves:** worlds saved by v0.03 can't be continued.
- `tools/check_fast_brain.py` now compares 60 lessons one by one. The two versions of the brain
  code can drift apart over many lessons when two options look equally good and rounding decides
  between them, so any larger difference must be traced to such a tie. Two of 1,920 were.

### How the test villages did
8 villages of each kind, 30 years, all with the final brains. "Before" is the same code with the
brains as they were in v0.03, for villages with neither new place.

| | Before, neither | Neither | Only the granary | Granary and mine | Only the mine |
|---|---|---|---|---|---|
| Alive at year 30 | 204 | **278** | 248 | 157 | 46 |
| Fewest to most in one village | 16 to 37 | 29 to 40 | 18 to 38 | 9 to 33 | 0 to 18 |
| Born and grew up | 97 | 117 | 109 | 88 | 35 |
| Starved, over 5 years old | 30 | 6 | 14 | 52 | 71 |
| ...with food in their bag | not recorded | 5 | 12 | 37 | 57 |
| Starved per 100 people a year, years 11-30 | | 0.1 | 0.2 | 1.4 | 2.8 |

- **The brains:** the best result of any version so far without the new places.
- **The granary** changes nothing that luck couldn't explain (248 against 278 alive).
  - It is a busy revolving door: about 0.4 meals per person per day go in and come straight out
    again. On average it holds less than 2 meals. Nobody ever saved up for bad times.
  - Food stays in it for 5 to 12 hours. About a quarter is taken out by the person who put it in,
    a tenth by their partner, and two thirds by somebody else. Almost nobody is hungry when they
    take it. (4 villages, 6 years)
  - It doesn't save meat either: half of all meat still rots.
- **The mine** does real harm, far beyond luck.
  - Everyone visits it all their lives, about 5% of their time, though gold does nothing.
  - They don't neglect their food for it. They harvest as much per person as villages without it.
  - People who starved had food with them 72% of the time, but you can only eat in the village. In
    their last three weeks they were at home 31% of the time, against 81% for everyone else, and
    at the mine 20% against 5%. (8 villages, 14 people, after year 1)
  - **Gold isn't the cause; the extra place is.** With a mine that holds no gold, 4.1 people starved
    per village in 14 years, against 2.0 with the real mine and 1.0 with no mine at all (8 villages
    each, all with a granary). The empty mine is worse than the real one by more than luck would
    explain; why is unknown. With gold that can't be traded it was 2.6, no clear difference.
  - Without the granary's starting supplies, 24 of 64 founders starved in their first 120 days.
- **Gold is worth nothing to them.** They give up a meal as readily for nothing (10.3% of such
  offers accepted) as for 4 pieces of gold (9.7%), even in years 21 to 30. It is passed around
  constantly, mostly to people outside the family, because giving it away costs nothing.

### Main world (seed 1), 300 years, everything on

Run on 2026-12-22 and 23 with default settings, paused and continued at year 20. About 3 hours 50
minutes in all. **This world is the luckiest of the 8 test villages with granary and mine:** it is the
same history as test village 1, which had 33 people in year 30, while the others had 9 to 28.

| | v0.02 | v0.03 | v0.04 | v0.04 |
|---|---|---|---|---|
| Years | 200 | 200 | first 200 | all 300 |
| Alive at the end | 21 | 5 | 96 | 133 |
| Most people alive | 49 | 36 | 129 | 159 |
| Born | 223 | 104 | 565 | 1,026 |
| Born and grew up | 144 | 76 | 410 | 741 |
| Reached 60 | 39 | 21 | 50 | 90 |
| Starved, over 5 years old, per 100 people a year | 2.0 | 1.8 | 2.1 | 2.2 |
| Median age at death of adults | 35 | 34 | 28 | 29 |

- **By far the biggest village so far,** but not a safer one. People starve about as often as before,
  and adults die younger. Nobody starved in the first 22 years, and births never dried up.
- **It ran into the program's ceiling.** The program allows 160 people (`MAX_POP`), and no new
  pregnancies start when the village is full. It had 155 or more in 12 of the 14 years from
  279 to 292, so nobody knows how far it would have grown.
- **Gardens feed them:** 85% of all food. The bushes are nearly always 98 to 99% full, and
  never averaged below 91% in any year.
- **752 people starved:** 613 were over 5 years old, and 437 of those had food in their bag. The
  report says something is wrong with how they act.
- **Seven bad years** (143, 159, 177, 211, 239, 273, 298) with 13 to 34 deaths each, 146 in all. In
  those years people hunted 50% more, success fell from 40% to 22%, and they planted and harvested
  a little less than usual. The bushes were still 95% full.
- **The granary was never used as a store.** 2.85 million meals went in and came out again, but on
  average it held 2.1 meals. In the bad years people put in less, not more.
- **Gold never gained any value.** In years 201-300 a meal was given up for nothing in 10.0% of such
  offers and for 4 gold in 9.6%. Each piece changed hands about 41 times, 96% outside the family.
- **Sounds:** still no meaning. Listeners reacted the same to all four, even less differently in the
  last 50 years than in the first 50.
- **No progress over the generations.** New adults bring home about as much in the 12th to 16th
  generation (0.93 meals a day) as in the 1st and 2nd (1.02).
- **Orphans:** of 131 children who lost both parents before age 10, 49 grew up (37%), against 94%
  of children who lost neither.

### Fixed
- The report's chart of births and deaths per decade no longer prints its labels on top of each
  other in long runs.

### Known issue
- A child whose father dies before the birth has no father on record (23 of 1,026 here).

### Tried and dropped
- **Hunger that hurts for as long as it lasts,** instead of only being felt when it changes. Over 3
  years it looked good: hungry people at home with food ate in 77% of turns instead of 39%. Over 7
  years it was harmful: people got badly hungry more often, and three times as many starved.
  The lesson: 3-year tests are too short, and eating when hungry matters less than not getting
  that hungry.
- **Learning "how bad is my situation" apart from "which option is best"** (a so-called dueling
  network): no better.
- **More decisive brains, steadier brains, stronger hunger:** all clearly worse over 3 years.
- **Bigger brains, more memories per lesson, less panic when starving:** no clear gain.
- **Remembering moments of great hunger for longer:** 26 adults starved in 10 worlds against 20
  without it, so no help.
- **Linking actions to the feelings of the next 8 ticks instead of 4:** much worse, 43 starved.
- **Learning twice as hard from the start:** worse, 19 starved, nearly all in year 1.
- **Twice the supplies:** no better than 100 meals.

## v0.03 alpha · 2026-12-21

Trade, sounds, and meat that goes bad.

### Added
- **Three quick choices every turn**, made alongside the main action and taking no
  time: what to say, what to offer, and whether to accept an offer.
- **"The person next to me."** Every turn, each villager aged 5 or older is paired at
  random with one other person in the same place.
- **Trade.** A villager can offer the person next to them any deal: give nothing, or
  1, 2 or 4 meals of meat or of berries, for nothing, or 1, 2 or 4 meals of meat or of
  berries. That makes 48 possible offers, gifts and requests included.
  - The other person senses the offer on their next turn and can accept it.
  - It happens only if both still have the goods, are still in the same place, and
    have room in their bags.
  - Nothing rewards trading. A deal only matters through how hungry it leaves someone.
- **Sounds.** Four sounds ("ba", "ki", "mu", "to" in the report) that can be said to
  the person next to me, my family here, or everyone here.
  - Listeners sense on their next turn which sound they heard, and whether it came
    from the person next to them, from family or from someone else.
  - Sounds do nothing by themselves.
- **Meat goes bad.** Half the meat in a bag spoils each day; berries keep. Set by
  `MEAT_SPOIL_PER_DAY` (0 switches it off).
- **20 new senses** (33 in all): who is next to me, what they carry, whether they are
  family, the offer waiting for me, and the sounds I just heard.
- **Children copy all four choices.** Watching and mimicry now cover talking and
  dealing too, so a child can pick up a parent's way of trading or talking.
- **Report:**
  - a "Trades" tile, and "Trading" and "Talking" charts;
  - highlights: meat gone bad, first trade, busiest trader, most common deal,
    most-used sound;
  - a "Trade and talk" section: which deals people said yes to, a dictionary of
    sounds (when each is said, and what listeners do next), and a family-habits check;
  - new columns in the people table: trades, meals traded away and got, favourite sound.
- **Live page:** a "Trades so far" tile.

### Changed
- **Brains** have one group of outputs per choice: 8 + 13 + 49 + 2 = 72 outputs instead
  of 8. Each choice is learned the same way, from the same feelings.
- **Memories** are stored more compactly, so the bigger brains fit in memory.
- **Old saves:** worlds saved by v0.02 can't be continued (the brains have new senses
  and outputs).

### Names (2026-12-22)
- **Old Polish names.** Villagers now have real Slavic names from medieval Poland, such as
  Mieszko, Dobrogost, Świętosława and Rzepicha, instead of random syllables: 171 for men and
  128 for women, in `village/names.py`. Checked against Polish Wikipedia's lists of Slavic
  names, which also hold some later names made in the same style; six more, such as Wanda and
  Rzepicha, were added.
- **Nobody shares a name any more.** If a list runs out, names come back with a number, like
  kings: Mieszko II.
- **Nothing else changes.** The same seed gives the same history as before the new names, with
  the same people under different names (checked on 3 worlds). A world saved earlier keeps its
  old names; only children born after resuming it get new ones.

### Faster (2026-12-22)

Same rules, same learning, several times faster.

| Time per turn | Before | Now |
|---|---|---|
| 9 people | 5.6 ms | 1.6 ms |
| 17 people | 8.4 ms | 2.0 ms |
| 33 people | 19 ms | 2.8 ms |
| 61 people | 37 ms | 3.9 ms |

The first 30 years of world 1 took 13.9 minutes before and 3.1 minutes now (30 and 31
people alive in year 30).

- **Learning:** replaying memories took 70-90% of the time, on one processor core. It's now
  translated to machine code by Numba and shared over all cores (`village/fast.py`).
  `village/brain.py` stays as the reference and as the fallback.
- **The world** keeps room for the people alive plus a few more, instead of always 160.
- **New package:** Numba. `run_simulation.bat` installs it by itself.
- **Seeds:** the same seed still replays the same history, but not the one it gave before
  this change, because tiny rounding differences grow over the years. To replay an older
  v0.03 history exactly, set the environment variable `VILLAGE_SLOW_BRAIN=1`.
- **Old saves:** worlds saved by v0.03 before this change can still be continued.

**Checks that nothing else changed**
- The world code gives an identical history to the old code, turn by turn.
- After the same lessons, the fast and plain brains differ by less than 0.002% of what was
  learned (`tools/check_fast_brain.py`).
- The history is the same with 1, 2 or 6 cores, and after saving and resuming.
- 8 worlds, 30 years each, compared with the same seeds before. No difference is bigger
  than luck would explain:

| | Meat spoils: before | now | Meat keeps: before | now |
|---|---|---|---|---|
| Alive at year 30 | 192 | 185 | 230 | 247 |
| Children who grew up | 90 | 90 | 112 | 115 |
| Starved | 33 | 45 | 27 | 24 |
| Founders starved in their first 120 days | 8 | 8 | 0 | 1 |

**Tried and not used**
- **Graphics card (RTX 2070):** 0.81 ms per lesson for 17 villagers, against 0.25 ms for
  compiled code on the processor (Ryzen 5600X). They draw level at about 160 villagers.
  Each job is so small that starting it costs more than doing it.
- **A program compiled from C:** about twice as fast at learning as Numba, but Windows'
  Smart App Control blocks home-made program files. That protection stays on.

### Fixed
- **Wrong "Goal met" verdict (2026-12-22).** The report called a village alive as long as
  it had a man and a woman under 42. It now checks whether any two people left could
  actually become a couple: under 15 years apart, and not siblings or parent and child.
  This changes only the report, not the simulation.

### Known issue
- A baby born after its father has died is recorded with an unknown father. This happened
  once in the 200-year run (Enze). Half-siblings through that father wouldn't be recognised.

### Tests
- Scripted checks of every new rule pass: pairing, offers, accepting, failed trades
  (missing goods, walked away, full bag), gifts, requests, who hears which sound,
  sounds lasting one turn, meat spoiling. The v0.02 hunting and garden checks still pass.

### Test worlds: 8 worlds, 30 years each

| | v0.02 | v0.03, all off | trade only | sounds only | trade and sounds | trade, sounds, meat spoils (default) |
|---|---|---|---|---|---|---|
| Alive at year 30 | 171 | 134 | 178 | 173 | **230** | 192 |
| Children who grew up | 84 | 74 | 88 | 97 | **112** | 90 |
| Starved (of them children) | 46 (14) | 70 (22) | 38 (5) | 53 (16) | **27 (1)** | 33 (5) |
| Founders starved in their first 120 days | 1 | 1 | 2 | 0 | 0 | 8 |
| Years with 5+ people starving | 0 | 0 | 0 | 0 | 0 | 0 |

"All off" is the new code with trade, sounds and meat spoiling switched off. The
results and the scripts that made them are in `results/tests v0.03 (30 years)` (only on the
computer that ran them) and `tools`.

- **Trade and sounds together help most:** 230 alive against 134 with both off, and
  starvation down from 70 to 27, mostly among teenagers and adults. Each one alone helps
  about half as much. With 8 worlds per batch, only the combined effect is clearly
  more than luck.
- **Sounds have no meaning yet.** People babble: speaking costs nothing, so most turns
  someone says something (5.6 sounds per person per day). No sound is tied to a situation
  or a reaction by more than about 10%, and nobody has a strong favourite. So the help
  from sounds is most likely a learning side effect: every extra choice also trains the
  brain to predict how things will feel. It isn't communication.
- **Trade is mostly small berry deals:** about 100 trades per person per year, nearly all
  1–2 berries for 1–2 berries, or 1 berry given or asked for. About 1 offer in 20 is
  accepted.
  - Deals that leave the acceptor with more food are accepted about 2.5 times as often
    as deals that cost them food ("nothing for 4 berries": about 1%).
  - Little food changes hands overall: children and young adults gain a few meals a
    year and older people lose a few.
  - About 1 trade in 5 is between close family.
- **Meat spoiling backfired.** It was meant to get hunters swapping surplus meat for
  berries, but meat-for-berry deals were rarer with it (5% of trades) than without (9%).
  Half of all meat simply rotted, 8 founders starved in their first months, and the
  villages ended smaller (192 against 230).
- **v0.03 with everything off did worse than v0.02** (134 against 171 alive). That may be
  luck, or the 8 extra senses about the person next to me, which carry no useful
  information when trade is off. Not looked into.
- **Run time:** a 30-year world takes about 45 minutes with 16 running at once.

### Main world (seed 1), 100 years, after the speed-up and new names

Run on 2026-12-22 with default settings, meat spoiling on. It took 14.7 minutes. First 100
years of each main world:

| | v0.02 | v0.03, first run | v0.03, this run |
|---|---|---|---|
| Alive in year 100 | 41 | 15 | 35 |
| Most people alive | 47 | 36 | 52 |
| Average population | 31.5 | 21.2 | 30.2 |
| Children who grew up | 65 | 45 | 73 |
| Starved | 50 | 48 | 80 |
| Starved per 100 people per year | 1.6 | 2.3 | 2.6 |
| Reached 60 | 17 | 13 | 10 |

- **Luck matters a lot.** The two v0.03 runs have the same rules and seed; only rounding
  differs (see "Faster"). One had 15 people in year 100, the other 35.
- **Spoiling meat doesn't stop a village from growing.** 52 people is the most in any main
  world so far. 51% of all meat went bad.
- **Year 68 famine:** 17 of 52 people starved within about five months. Hunting turns per
  person rose by 40% and success fell from 40% to 21%, while garden harvests rose only 7%.
  Smaller famines came in years 45 (8 starved), 71 (7) and 79 (11).
- **Too few men in year 100:** all 5 adult men have a partner, and 5 of the 9 women aged
  18-41 have none. The next men are boys of 14 and 13.
- **Orphans:** 22 children lost both parents before age 10. 3 have grown up, 2 are still
  children and 17 starved.
- **Sounds:** still no meaning. **Trade:** 336,949 trades, 5.3% of offers accepted.

### Main world (seed 1), 200 years, run on 2026-12-22

Default settings, with meat spoiling on.

| | v0.01 | v0.02 | v0.03 |
|---|---|---|---|
| Alive in year 200 | 2, dying out | 21, can carry on | 5, dying out |
| People who ever lived | 148 | 231 | 112 |
| Children who grew up | 88 | 144 | 76 |
| Most people alive (yearly average) | 40 | 48 | 34 |
| Average population | 20 | 34 | 17.5 |
| Starved | 119 | 165 | 79 |
| Reached 60 | 18 | 39 | 21 |
| Oldest | 83 | 89 | 91 |

- **Year 51 famine:** 16 of about 34 people starved within three months. Hunting turns
  doubled, success fell from 47% to 26%, and garden harvests dropped by a fifth.
- **Year 150 famine:** 9 of 21 starved. Hunting turns nearly tripled, success fell from 55%
  to 27%, and garden harvests halved.
- **Too few couples, not hunger, ended the village.** Births per 50 years: 46, 24, 26, 8
  (v0.02: 47, 53, 65, 58). Women of childbearing age had a partner 100%, 43%, 74% and 22%
  of the time (v0.02: 98%, 100%, 77%, 84%), mostly because no single man was within 15 years
  of their age, and in the last 50 years also because the men left were their brothers.
- **Last birth:** year 177. The last four children all had the same mother, Anvosa.
- **Meat spoiling:** 52% of all meat hunted went bad. Gardens gave 65% of the food brought
  home (v0.02: 58%). The famines struck at 34 and 21 people, against 45-49 in v0.02. That
  fits spoiling making hunger harder to hunt out of, but one world can't prove it.
- **Trade:** 451,738 trades. The share of offers accepted rose from 4.8% in the first 20
  years to 7.5% in the last 20. Most common deal: "nothing for 1 berry", a plain request (19%).
- **Sounds:** still no meaning. All four are used equally, in the same situations.

## v0.02 alpha · 2026-12-21

Hunting skill and gardens.

### Added
- **Hunting skill.** A beginner makes a kill in 15% of tries. Each kill closes 3% of
  the gap to perfect, up to 99% in a forest full of game. The skill is personal:
  nobody is born with it and children don't inherit it.
- **Hidden female factor.** Women's hunting odds are multiplied by 0.85, so the best
  women reach 84%. No villager can sense it; only the report shows it.
- **Gardens.** A new action, *plant berries*. A villager can plant the berries they
  carry home in their own plot instead of eating them.
  - Five days later each planted meal has become four.
  - Only the person who planted it can harvest it.
  - Ripe crop rots at 2% a day.
  - A plot holds 6 meals of seed.
  - When its owner dies, the garden goes to waste.
- **Three new senses:** berries I am carrying, my garden's growing crop, my garden's
  ripe crop.
- **Report:**
  - a "Food from gardens" tile;
  - a gardens chart (planted vs harvested) and a men-vs-women hunting success chart;
  - highlights for the first planting, first harvest and best farmer;
  - kills, hunting odds and garden totals for every villager;
  - settings and explanations for both mechanics.
- **Live progress page.** While a run goes on, `results/live_seed<N>.html` opens in the
  browser and refreshes itself every 5 seconds. It shows the year, a progress bar, who
  is alive, totals so far and a population chart. When the run ends it links to the
  report.

### Changed
- **Forest twice as big** (`GAME_DEPLETION` 0.02 → 0.01). The old forest was sized
  for 15% hunters and fed about 10 people. Experts emptied it every 20 years or so, and
  the village starved next to full berry bushes. The new forest feeds about 20. Set it
  back to 0.02 to watch overhunting famines.
- **Room for more villagers:** `MAX_POP` 64 → 160, so gardens can grow the village.
- **The bag tracks berries and meat separately**, since only berries can be planted.
  Eating and feeding use meat first.

### Fixed
- Resuming a world saved by an older version now gives a plain message instead of an
  error.

### Note
- Worlds saved by v0.01 can't be resumed, because villagers now have new senses and
  actions.

### Test results (8 worlds, 30 years each)

| | v0.01 | v0.02, original forest | v0.02, bigger forest |
|---|---|---|---|
| Alive at year 30 | 187 | 105 | 171 |
| Children who grew up | 96 | 75 | 84 |
| Starved | 54 | 107 | 46 |
| Years with 5+ people starving | 0 | 7 | 0 |

- The founders started planting in year 1 in every world. Gardens supplied 58% of the
  food, meat 38% and wild berries 4%.
- The best men reached 99% and the best women 84%. Across all tries, men made a kill
  60% of the time and women 53%.

### Main world (seed 1), 100 years

| | v0.01 | v0.02 |
|---|---|---|
| Alive in year 100 | 26 | 41 |
| Most alive at once | 41 | 47 |
| Born / grew up | 101 / 61 | 100 / 65 |
| Starved | 72 | 50 |
| Reached 60 / oldest | 9 / 79 | 17 / 87 |

- The village first grew past 37 people in year 44 and peaked at 47 in year 74.
- The forest became the new limit. In year 76, with 47 people, hunting turns doubled,
  game ran low and 18 people starved. Survivors then leaned more on their gardens.
- Gardens supplied 58% of the food over the century. The berry bushes stayed almost
  untouched.
- The best hunter was a woman, Magosa: 4,270 kills, despite the hidden handicap.

### Main world (seed 1), continued to 200 years

| | v0.01 | v0.02 |
|---|---|---|
| Alive in year 200 | 2 (died out) | 21 (can carry on) |
| People who ever lived / grew up | 148 / 88 | 231 / 144 |
| Generations | 9 | 10 |
| Reached 60 / oldest | 18 / 83 | 39 / 89 |
| Starved | 119 | 165 |

- A boom-and-bust cycle about 36 years long. The village grew to 45–49, then
  an overhunting famine cut it to 21–27 (years 123, 159 and 196, with 19, 22 and 25
  starved). Each time hunting doubled as success fell to about 20%. The forest
  recovered within a year.
- Villagers never shifted to farming for good. Garden food stayed at about half a meal
  per person per day and meat at about a third.
- Women did 53% of all hunting in the second century (41% in the first). The two best
  hunters of all 200 years were women: Ulon (4,416 kills) and Magosa (4,299).

## v0.01 alpha · 2026-12-21

The first version.

### The world
- Three places:
  - **village:** eat, and feed children;
  - **bushes:** up to half a meal of berries per turn, every time;
  - **forest:** 5 meals per kill, at a 15% chance per turn.
- Eight founders with random brains. One turn ("tick") is about two waking hours.

### Brains and learning
- Each villager has a two-part neural network. The *self* part learns from their own
  hunger. The *care* part learns from the empathy feeling: their children's hunger.
- No rewards for actions. The only learning signal is a feeling: discomfort
  (hunger + hunger²) going down or up.
- Children get fresh, random brains. They learn by watching their parents (babies
  are carried) and, from age 5 to 15, by copying the parent beside them, less as they
  grow up.
- Curiosity fades with experience; being very hungry brings it back.

### Biology (not choices)
- Stomach and body reserves, pregnancy, breastfeeding (tapering off between 6 months
  and 2 years). Toddlers stay in the village until 5.
- Couples pair from 18, for life: never siblings or parent and child, and under 15
  years apart. A child is conceived only when both are well fed.
- Illness, accidents and ageing.

### Later additions
- **Saving and resuming.** Worlds are saved every 10 years and at the end, and
  `--resume` continues one. The same seed always replays the same history.
- **Causes of death.** Natural deaths under 50 are labelled "illness or accident"
  (they were all called "old age"). "Lived a full life" now means reaching 60.
- **Report verdict.** The report now says when a village is dying out because the
  people left can no longer have children.

### Test results
- **Main world (seed 1), 100 years:** 101 born, 61 grew up, 6 generations, 26 alive at
  the end, 9 reached 60.
- **Seven more worlds, 100 years each:** all lasted 6 generations. Each grew to about
  37 people, what the bushes can feed, and then had a famine.
- **Learning from parents switched off (30 years):** 14% fewer people alive, 41% more
  children starved.
- **Main world continued to 200 years:** it died out after a famine in year 123 and a
  shortage of young men. By year 200 only a father and his son were left.
