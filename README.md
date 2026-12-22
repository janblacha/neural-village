# Neural Village · v0.03 alpha

A small village of people whose behaviour is driven by neural networks that start
out **completely random**. Nobody is told what to do, pre-trained, or rewarded for
doing anything. They only feel their own hunger (and, as parents, their children's
hunger) going up or down, and they learn from that, and from watching their parents.

What changed in each version, and how the test villages did: [CHANGELOG.md](CHANGELOG.md).

## Running it

Double-click **`run_simulation.bat`**. The first run sets up a private Python
environment (needs Python 3 installed). It then simulates the village, printing one
line per year, and opens a report in your browser when it's done (the default 100
years take roughly 10 to 20 minutes, longer for a big village). Reports are saved in the `results` folder.

While it runs, a **live progress page** opens in your browser
(`results/live_seed1.html` for world 1). It shows the year, who is alive and the totals
so far, and refreshes itself every 5 seconds.

Each seed is a different world (different people, different luck):

```
run_simulation.bat --seed 7
run_simulation.bat --years 60 --seed 3
```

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

## The world

| Place | What you can do there |
|---|---|
| **Village** | eat the food you carry; hand food to your children; plant berries in your garden and harvest them |
| **Bushes** | gather berries: a little food, every time |
| **Forest** | hunt: a big haul, if you make a kill |

Each tick (about two waking hours) every villager aged 5 or older picks one main action:
rest, go to one of the three places, gather/hunt/harvest, eat, feed a child, or plant berries.
At the same time they make three quick choices that take no time: whether to say
something, whether to make an offer to the person next to them, and whether to accept
an offer made to them.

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

**Trade.** Every tick, each villager is next to one random other person in the same
place. They can offer that person any deal: give nothing, or 1, 2 or 4 meals of meat
or of berries, in exchange for nothing, or 1, 2 or 4 meals of meat or of berries. So
gifts and requests count as deals too. The other person senses the offer on their next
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
* **No rewards for actions.** Not for eating, hunting, planting or anything else. The only learning signal is a *feeling*: how much a
  villager's discomfort (hunger + hunger²) went down or up. Hunger comes from an empty
  stomach (felt within hours) and from shrinking body reserves (felt over days and
  weeks). Eating feels good only because it lowers hunger, and you can't eat once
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

Each villager's brain has two small neural networks: a **self** part that senses only
the villager's own body and surroundings, and a **care** part that also senses the
children. Each estimates how good every action will turn out to *feel* (Q-learning,
looking about a week ahead), and their estimates are added to choose an action.
Each of the four choices (main action, what to say, what to offer, whether to accept)
has its own outputs, learned the same way from the same feelings.
Learning comes from replaying memories: recent ones plus a random sample from the
villager's whole life. Young villagers are curious and try random things. That
curiosity fades with experience, but comes back when they are very hungry
("desperation": try *something* different, without being told what).

## Speed

Nearly all the work is the brains replaying memories. There are two versions of that code,
and both do the same sums:

* `village/brain.py`, the plain version, which is the reference;
* `village/fast.py`, the fast version, used automatically. It's translated to machine code
  by a package called Numba and shares the villagers out over the processor's cores.

If Numba is missing, the plain version is used instead: same rules, only slower. The first
line of a run says which one is in use. The first run after a change to `fast.py` starts
about 15 seconds later, while the code is translated.

* **After changing how brains learn,** change both files, then run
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
| `village/fast.py` | the fast version of the same brains (see Speed) |
| `village/names.py` | the villagers' names: real ones from medieval Poland. Add your own here |
| `village/report.py` | builds the HTML report |
| `village/live.py` | builds the live progress page |
| `tools/` | scripts used to test the simulation (checks of each rule, test-world runs and comparisons) |
| `results/` | reports, raw data and saved worlds from your runs. Made on your computer, not part of the repository |
