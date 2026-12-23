# Neural Village · v0.06 alpha

A small village of people whose behaviour is driven by neural networks that start
out **completely random**. Nobody is told what to do, pre-trained, or rewarded for
doing anything. They feel their own hunger and cold and, as parents, their children's
hunger. They learn from changes in those feelings and from watching their parents.

## What this project is for

1. **Villagers have to stay capable of sensible behaviour in their world.** Hungry people with
   food in their bag should eat it. If they forget how, their brains are at fault, and that gets
   fixed. Every report starts with this check.
2. **Everything else is an experiment.** New mechanics are added to see what the villagers do
   with them. How does it change their lives? How do they use it, or do they at all? Do they
   find uses nobody thought of? Ignoring it, a famine or a village dying out is a result, and
   doesn't get tuned away.

What changed in each version, and what the villagers did with it: [CHANGELOG.md](CHANGELOG.md).

## Running it

Double-click **`run_simulation.bat`**. The first run sets up a private Python
environment (needs Python 3 installed). It then simulates the village, printing one
line per year, and opens a report in your browser when it's done (the default 100
years took roughly 10 to 20 minutes in v0.03; v0.04 takes longer, because brains practise all their lives). Reports are saved in the `results` folder.

While it runs, a **live progress page** opens in your browser
(`results/live_seed1.html` for world 1). It shows the year, who is alive and the totals
so far, and refreshes itself every 5 seconds.

Each seed is a different world (different people, different luck):

```
run_simulation.bat --seed 7
run_simulation.bat --years 60 --seed 3
run_simulation.bat --minutes 60 --seed 1 --out "results\v0.06 seed 1 - 60 minutes"
```

**Timed runs.** With `--minutes 60`, a new year can start only during the first hour.
The year in progress finishes normally, then the world and report are saved. The timer
starts just before simulation, includes checkpoints, and uses a monotonic clock.
There is no default year cap in timed mode. Add `--years` to set one. The run can
also end early if everyone dies. Use the same `--out` folder and seed with `--resume`
to continue for another interval. A fresh run replaces same-seed files in its output folder.
The new memory inputs change the saved network and replay shapes. Start fresh for
v0.06 and keep earlier worlds in their own folders. Use the same brain phase on resume.

The whole world (every body, brain and memory) is saved in `results` every 10 years
and at the end, as `world_seed<N>.sav`. To carry on where a world left off, add
`--resume`; `--years` then means how many *more* years:

```
run_simulation.bat --seed 1 --resume --years 100
```

The same seed always replays exactly the same history, as long as the version of the
simulation is the same too. If you change settings in
`village/config.py`, a resumed world continues under the new settings, but don't change
the brain or population sizes (`HIDDEN`, `MAX_POP`, the memory sizes) for a world
you want to resume. Only resume `.sav` files this program made: a saved world can carry
code, so never open one from someone you don't trust.

## Inspecting a death

Open **Final 30 days** near the top of the finished report. Select a person and
click any action to inspect the turn, including the final turn. The filters can
isolate missed eating opportunities, trips away from home, meals and copied
or exploratory decisions. A hungry turn with food means at least 50% hunger
and half a meal in the bag. Select **Hungry with food and able to eat** to see
when a villager could act on that hunger. The missed eating filter uses the actual action mask
at decision time, before trades. A trade can change how much is left to eat.

The simulation keeps the latest 240 turns per villager (30 days at eight turns
per day). Death freezes the record for any cause. Children too young to choose
are marked as dependent and their food intake includes milk and parental feeding.
The rolling records and completed histories survive saving and resuming.
A life shorter than 30 days has only the turns it experienced.

The file `death_history_seed<N>.json` lists deaths by permanent person ID, with each
person's turns in chronological order. Match `pid` to the people in `run_seed<N>.json`.
Ticks are zero-based. Year, day within the year and turn within the day start at 1.
State is measured before the turn unless a field ends in `_after` or `_after_trade`.
Food is measured in meals. House condition, cold and hunger range from 0 to 1.
The `scores` object gives the final scores of available main actions. The highest
combined self and care Q value determines `habit`. After any planning the winner
is `best`, while `action` includes exploration and copying. The `plan` mode means
planning changed the winner and the villager acted on it. The history also records
the deepest path searched and mean first-step confidence. Select **Planning
changed the decision** in the report to inspect these turns. An offer or
acceptance records intent and can still fall through.

## The world

| Place | What you can do there |
|---|---|
| **Village** | eat, feed children, tend gardens, use the granary, build or repair a house |
| **Bushes** | gather berries or collect stone |
| **Forest** | hunt or cut wood |
| **Gold mine** | dig for gold, which can't be eaten |

Each tick (about two waking hours) every villager aged 5 or older picks one main action:
rest, go to another place, gather/hunt/harvest, eat, feed a child, plant berries, dig for gold,
use the granary, collect wood or stone, build, or repair.
At the same time they make three quick choices that take no time: whether to say
something, whether to make an offer to the person next to them, and whether to accept
an offer made to them.

**Houses and cold.** One turn of gathering yields one wood or one stone. Each person can
keep four of each, separate from food. In the village, building costs two wood and two
stone and takes one turn. A new house gives full warmth. It wears out steadily over
120 days. At half condition or below, one wood, one stone and one turn of work restore
60 days of shelter. At zero, the house collapses and must be rebuilt.

Each villager owns at most one house. Children under 15 use the warmest of their own and
their living parents' homes. Nightly warmth is averaged over the day, so a trip into
the forest doesn't remove the benefit. The owner's house and materials are lost at death.
Cold runs from zero in a new home to one without shelter. Full exposure adds 0.11 to
discomfort and increases energy use by 6%. Both effects scale with exposure.
The brains can sense supplies, house condition and cold. They get no points for building.
The report tracks time with any shelter separately from average cold.

**Hunting is a skill.** A beginner makes a kill in 15% of tries. Every kill makes the
next one a little more likely, up to (but never quite) 99%. Nobody is born with the
skill and it isn't passed on. Women's odds are multiplied by a hidden 0.85: no
villager can sense this, only the report shows it. Each kill makes game scarcer, and
scarce game lowers everyone's odds, experts included.
The forest can feed about 20 people if it is hunted steadily; hunted harder than
that, it empties and the village goes hungry. (`GAME_DEPLETION` in
[village/config.py](village/config.py) sets the forest's size.)

**Gardens.** Berries brought home can be eaten, or planted in your own plot in the
village. Five days later each planted meal has become four, which only you can
harvest. Ripe crop left in the ground slowly rots, a plot has room for six meals of
seed, and when you die your garden goes to waste. Crops grow this fast because the
villagers' brains look only about a week ahead: a crop that took months would be
impossible for them to connect to the planting.

**The granary.** Food in the village granary never goes bad, but it belongs to nobody:
anyone in the village can take out as much as they can carry, no matter who put it in.
Everyone in the village sees how much is in it. Putting food in or taking it out is an
action like any other and takes a tick, in amounts of 1, 2 or 4 meals or as much as
possible. The founders arrive with 100 meals of berries in it, enough to feed them for
about 12 days while they work out how to live.

**Gold.** Digging in the mine always gives gold, about one piece a tick. Gold can't be
eaten and does nothing by itself. It never goes bad, takes up no room in a bag, and can be
split: a villager can offer or ask for 0.25, 1 or 4 pieces in a trade. When someone dies,
their gold is lost with them, like the food in their bag. Everybody can see the mine as a
place to go, and sees how much gold they and the person next to them carry. Whether gold
is worth anything is entirely up to them.

**Trade.** Every tick, each villager is next to one random other person in the same
place. They can offer that person any deal: give nothing, or 1, 2 or 4 meals of meat
or of berries, or some gold, in exchange for nothing, or 1, 2 or 4 meals of meat or of
berries, or some gold. So gifts and requests count as deals too. The other person senses the offer on their next
turn and can accept it. It only happens if both still have the goods and room in their
bags. Nothing rewards trading; a deal only matters through how hungry it leaves someone.

**Meat goes bad.** About half the meat in a bag spoils each day; berries keep. A kill
(5 meals) is more than one person can eat before it spoils, which gives hunters a reason
to trade it away. `MEAT_SPOIL_PER_DAY` in [village/config.py](village/config.py) sets
it; 0 switches spoiling off.

**Sounds.** Every tick a villager can also say one of four sounds (the report calls
them "ba", "ki", "mu" and "to") to the person next to them, to their family there, or
to everyone there. Listeners sense which sound they heard and whether it came from the
person next to them, from family or from someone else. Sounds do nothing by
themselves: if they come to mean anything, the villagers made it so. The report has a
"dictionary of sounds" that looks for patterns in when each sound is said and what
listeners do next.

## The rules I kept to

* **Nothing is scripted or pre-trained.** Every brain starts with random connections.
  The founders are dropped into the world knowing nothing and have to discover, by
  trial and error, that walking to the bushes, gathering, walking home and eating
  makes hunger go away.
* **No rewards for actions.** A villager learns from the change in discomfort
  (hunger + hunger² + 0.11 × cold). An empty stomach accounts for 30% of hunger
  and depleted body reserves account for 70%. Eating feels good only because it
  lowers hunger, and you can't eat once
  your stomach is full. Parents also
  feel their children's hunger (the empathy sense), which is the only reason they ever
  feed them. They feel it only as far as they can perceive it: when together they see
  how hungry the child is; when apart they carry their last impression. The feeling fades between a child's 10th and 15th birthday, so teenagers
  gradually learn to fend for themselves. Starving to death is the painful end of rising hunger, so "wanting to
  live" comes from the same feeling.
* **Children don't inherit brains.** Every baby gets a fresh, random brain. A baby is
  carried by its mother, and a child watches whichever parent it is with, learning
  "in that situation, do what they did". From age 5 the child also makes its own
  decisions. At first it often just copies whatever the parent beside it is doing,
  less and less as it grows up, while it learns more and more from its own experience.

## What is biology (not a choice)

Bodies burn energy (more when walking, working, pregnant or nursing). Babies are
breastfed, with milk tapering off between 6 months and 2 years. Toddlers stay in the
village until 5. Children are smaller and less skilled. Adults pair up from 18, and a child is
conceived only when the couple is healthy, well fed, and the youngest child is at
least 3. People can fall ill, and they age, weaken and die of old age. Bushes regrow, and game gets scarce
when over-hunted.

## How a brain works

Each villager has two small value networks, a **self** part that senses only
the villager's own body and surroundings, and a **care** part that also senses the
children. Each estimates how good every action will turn out to *feel* (Q-learning,
looking about a week ahead), and their estimates are added to form a preference.
Each of the five choices (main action, what to say, what to offer, whether to accept, how
much to put in the granary or take out) has its own outputs, learned the same way from the same feelings.
New memories use the change in discomfort over one turn plus 0.98 times the
estimated value of the next state. Each prediction error contributes at most 2
in magnitude to an update. Villagers replay recent experiences and a sample
from their whole life. Memories made before a settings change retain their
original rewards and discounts, so use fresh worlds to compare settings.
Curiosity fades with experience. Above 60% hunger, desperation can raise
exploration to 30% at starvation. Young villagers can still be more curious.

### The predictive brain

The default is phase 5. Each phase includes the preceding ones. Compare fresh
worlds using the same seeds and number of years, with a different folder per phase.

| `--phase` | What changes |
|---|---|
| 0 | Original v0.05 one-step learner and senses |
| 1 | Eight turns of working memory, explicit stomach fullness, perceived child discomfort and whether a child here has stomach room |
| 2 | Personal neural network learns one-turn outcomes. It only records forecasts in this phase |
| 3 | Compare sequences of main actions up to eight turns ahead |
| 4 | Give uncertain predictions less influence at every step |
| 5 | Reconsider established habits every eight decisions, or every four on close calls or surprising outcomes |

```
run_simulation.bat --seed 1 --years 1 --phase 0 --out "results\baseline"
run_simulation.bat --seed 1 --years 1 --phase 5 --out "results\predictive"
```

Working memory holds each recent main choice, starting place and changes in body
reserves, food carried and stomach fullness. A separate sense measures time since
intake, saturating at eight days. Observing a parent never copies this private history.

The predictor starts with fresh random weights. It learns from the villager's own
main choices, including copied and exploratory actions. Each place and action has
its own output weights. They predict destination, intake and changes in body,
supplies, garden, shelter, cold and perceived child needs. Predictions are scored
at the next observation before training. Only living villagers have a next
observation. Effects of concurrent trades, granary amounts and other people's
choices are learned in aggregate. The model cannot see hidden world variables.

The planner tries legal first actions with at least three experiences in that place.
At each subsequent step it uses predicted senses to check physical constraints
and keeps two promising paths per first action. It values the discounted drop in
discomfort, including empathy, plus the learned continuation value. At most 80%
of the first action's score comes from planning. From phase 4, few observations
or large recent errors reduce the weight of the forecast and every step beyond
it. Confidence is a reliability estimate, not a probability of success. Curiosity
and copying still apply. Imagined turns never enter the replay buffer.

**Decisions and predictions** in the report and `thinking` in the run JSON cover
planning frequency, changed decisions, forecast errors by age, repeated travel,
skipped meals, food expedition balances and starvation per 1,000 person-years.
Trip balances count reserves, stomach and carried food from departure through
return, including spoilage and trades. The repeated travel count starts on the
fourth consecutive crossing between the same two places. Skipped meals count
all other actions when eating was legal before trading with at least half a meal
and 50% hunger. Age groups in the JSON are under 10, 10 to under 15 and adults.

## Speed

Nearly all the work is the brains replaying memories. There are two versions of that code,
and both do the same sums:

* `village/brain.py`, the plain version, which is the reference;
* `village/fast.py`, the fast version, used automatically. It's translated to machine code
  by a package called Numba and shares the villagers out over the processor's cores.

If Numba is missing, the plain version is used instead: same rules, only slower. The first
line of a run says which one is in use. The first run after a change to `fast.py` starts
about 15 seconds later, while the code is translated.

* The predictor and search in `village/prediction.py` are shared by both versions.
  Run `.venv\Scripts\python tools\check_predictive_brain.py` to check them.
* **After changing the value network maths,** change both files, then run
  `.venv\Scripts\python tools\check_fast_brain.py`. It checks that they still agree.
* **To run many worlds side by side,** set `VILLAGE_THREADS=1` so each world uses one core
  (the test scripts already do).
* **A graphics card doesn't help** a village of this size: see v0.03 in the
  [changelog](CHANGELOG.md).

## Files

| File | What's in it |
|---|---|
| `run_simulation.bat` | double-click to run |
| `run_simulation.py` | runs the simulation and writes the report |
| `village/config.py` | **every adjustable number**, with explanations |
| `village/world.py` | the world: places, bodies, food, births, deaths, senses |
| `village/brain.py` | the brains: the neural networks and how they learn |
| `village/prediction.py` | working memory, the learned physical model, planning and diagnostics |
| `village/fast.py` | the fast version of the same brains (see Speed) |
| `village/names.py` | the villagers' names: real ones from medieval Poland. Add your own here |
| `village/report.py` | builds the HTML report |
| `village/history.py` | records turns and exports death histories |
| `village/history_view.py` | builds the interactive final days section |
| `village/live.py` | builds the live progress page |
| `tools/` | scripts used to test the simulation (checks of each rule, test-world runs and comparisons) |
| `results/` | reports, raw data and saved worlds from your runs. Made on your computer, not part of the repository |
