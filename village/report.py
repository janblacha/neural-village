"""
Turns a finished simulation into a single self-contained HTML report
(charts are drawn as inline SVG, so nothing needs to be installed to view it).
"""
import html
import json
import math
import os

import numpy as np

from . import VERSION
from .history_view import history_panel
from .prediction import PHASES, ERROR_FIELDS, summary
from .brain import SALIENT_KINDS
from .world import (ACTION_NAMES, REST, GO_VILLAGE, GO_BUSHES, GO_FOREST, GO_MINE, DIG, FORAGE, EAT, FEED, PLANT,
                    CHOP, QUARRY, BUILD, REPAIR, PUT, TAKE, N_ACT, AUDIENCES, CONTEXTS, REACTIONS,
                    sense_names, branch_sizes, offer_table, describe_offer)

E = html.escape
W, H = 760, 270
ML, MR, MT, MB = 52, 120, 14, 34
SERIES = [f"var(--s{i})" for i in range(1, 7)]


# =================================================================== helpers
def nice_ticks(vmax, n=4):
    if vmax <= 0:
        return [0, 1]
    raw = vmax / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    top = step * math.ceil(vmax / step - 1e-9)
    k = int(round(top / step))
    return [round(i * step, 10) for i in range(k + 1)]


def fmt_num(v, digits=0):
    if v is None:
        return "–"
    if digits == 0:
        return f"{v:,.0f}"
    return f"{v:,.{digits}f}"


def dec(v):
    """Axis label with up to two decimals: 0.25, 0.5, 1."""
    return f"{v:.2f}".rstrip("0").rstrip(".")


def pct(v):
    return "–" if v is None else f"{100 * v:.0f}%"


def table(headers, rows):
    out = ["<div class='tablewrap'><table><thead><tr>"]
    out += [f"<th>{E(h)}</th>" for h in headers]
    out.append("</tr></thead><tbody>")
    for r in rows:
        out.append("<tr>" + "".join(f"<td>{E(str(c))}</td>" for c in r) + "</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def legend(names, kind="line"):
    items = []
    for i, n in enumerate(names):
        sw = (f"<span class='sw-line' style='background:{SERIES[i]}'></span>" if kind == "line"
              else f"<span class='sw-box' style='background:{SERIES[i]}'></span>")
        items.append(f"<span class='lg'>{sw}{E(n)}</span>")
    return "<div class='legend'>" + "".join(items) + "</div>"


def chart_block(title, subtitle, svg, data_table, names=None, kind="line"):
    lg = legend(names, kind) if names and len(names) >= 2 else ""
    return (f"<figure class='chart'><figcaption><h3>{E(title)}</h3>"
            f"<p class='sub'>{subtitle}</p></figcaption>{lg}{svg}"
            f"<details><summary>Show the numbers</summary>{data_table}</details></figure>")


def line_chart(title, subtitle, xs, series, y_fmt=lambda v: fmt_num(v), y_max=None,
               x_label="Year", ref=None, tip_fmt=None):
    """series: list of (name, ys). ys may contain None."""
    tip_fmt = tip_fmt or y_fmt
    pw, ph = W - ML - MR, H - MT - MB
    vals = [y for _, ys in series for y in ys if y is not None]
    if ref:
        vals.append(ref[0])
    vmax = y_max if y_max is not None else (max(vals) if vals else 1)
    ticks = nice_ticks(vmax)
    top = ticks[-1]
    x0, x1 = xs[0], xs[-1] if xs[-1] != xs[0] else xs[0] + 1

    def X(x):
        return ML + (x - x0) / (x1 - x0) * pw

    def Y(y):
        return MT + ph - (y / top) * ph

    s = [f"<svg viewBox='0 0 {W} {H}' role='img' aria-label='{E(title)}' class='plot'>"]
    for t in ticks:
        s.append(f"<line class='grid' x1='{ML}' x2='{ML + pw}' y1='{Y(t):.1f}' y2='{Y(t):.1f}'/>")
        s.append(f"<text class='tick' x='{ML - 8}' y='{Y(t) + 4:.1f}' text-anchor='end'>{E(y_fmt(t))}</text>")
    s.append(f"<line class='axis' x1='{ML}' x2='{ML + pw}' y1='{Y(0):.1f}' y2='{Y(0):.1f}'/>")
    xstep = max(1, nice_ticks(x1 - x0, 6)[1])
    xv = x0
    while xv <= x1 + 1e-9:
        if True:
            s.append(f"<text class='tick' x='{X(xv):.1f}' y='{MT + ph + 18}' text-anchor='middle'>{fmt_num(xv)}</text>")
        xv += xstep
    s.append(f"<text class='tick' x='{ML + pw}' y='{H - 2}' text-anchor='end'>{E(x_label)}</text>")
    if ref:
        s.append(f"<line class='ref' x1='{ML}' x2='{ML + pw}' y1='{Y(ref[0]):.1f}' y2='{Y(ref[0]):.1f}'/>")
        s.append(f"<text class='reflabel' x='{ML + 6}' y='{Y(ref[0]) - 6:.1f}'>{E(ref[1])}</text>")
    ends = []
    for i, (name, ys) in enumerate(series):
        segs, cur = [], []
        for x, y in zip(xs, ys):
            if y is None:
                if cur:
                    segs.append(cur)
                cur = []
            else:
                cur.append(f"{X(x):.1f},{Y(y):.1f}")
        if cur:
            segs.append(cur)
        for seg in segs:
            if len(seg) == 1:
                cx, cy = seg[0].split(",")
                s.append(f"<circle cx='{cx}' cy='{cy}' r='2' fill='{SERIES[i]}'/>")
            else:
                s.append(f"<polyline class='ln' stroke='{SERIES[i]}' points='{' '.join(seg)}'/>")
        last = next(((x, y) for x, y in zip(reversed(xs), reversed(ys)) if y is not None), None)
        if last:
            ends.append((Y(last[1]), name, i, last))
    # end dots + direct labels when they don't collide
    ends.sort()
    collide = any(b[0] - a[0] < 14 for a, b in zip(ends, ends[1:]))
    for yy, name, i, (lx, ly) in ends:
        s.append(f"<circle class='dot' cx='{X(lx):.1f}' cy='{yy:.1f}' r='4' fill='{SERIES[i]}'/>")
        if not collide and 2 <= len(series) <= 4:
            s.append(f"<text class='endlabel' x='{X(lx) + 8:.1f}' y='{yy + 4:.1f}'>{E(name)}</text>")
    # hover layer
    s.append(f"<line class='cross' x1='0' x2='0' y1='{MT}' y2='{MT + ph}' visibility='hidden'/>")
    step = pw / max(len(xs) - 1, 1)
    for j, x in enumerate(xs):
        lines = [f"{x_label} {fmt_num(x)}"] + [f"{n}: {tip_fmt(ys[j]) if ys[j] is not None else '–'}"
                                               for n, ys in series]
        s.append(f"<rect class='hit' x='{X(x) - step / 2:.1f}' y='{MT}' width='{step:.2f}' height='{ph}' "
                 f"data-x='{X(x):.1f}' data-tip='{E(json.dumps(lines))}'/>")
    s.append("</svg>")
    rows = [[fmt_num(x)] + [tip_fmt(ys[j]) if ys[j] is not None else "–" for _, ys in series]
            for j, x in enumerate(xs)]
    return chart_block(title, subtitle, "".join(s), table([x_label] + [n for n, _ in series], rows),
                       [n for n, _ in series])


def column_chart(title, subtitle, cats, series, stacked=False, y_fmt=lambda v: fmt_num(v),
                 tip_fmt=None, x_label=""):
    tip_fmt = tip_fmt or y_fmt
    pw, ph = W - ML - 20, H - MT - MB
    if stacked:
        vmax = max(sum(ys[j] for _, ys in series) for j in range(len(cats)))
    else:
        vmax = max(max(ys) for _, ys in series)
    ticks = nice_ticks(vmax if vmax > 0 else 1)
    top = ticks[-1]

    def Y(y):
        return MT + ph - (y / top) * ph

    s = [f"<svg viewBox='0 0 {W} {H}' role='img' aria-label='{E(title)}' class='plot'>"]
    for t in ticks:
        s.append(f"<line class='grid' x1='{ML}' x2='{ML + pw}' y1='{Y(t):.1f}' y2='{Y(t):.1f}'/>")
        s.append(f"<text class='tick' x='{ML - 8}' y='{Y(t) + 4:.1f}' text-anchor='end'>{E(y_fmt(t))}</text>")
    band = pw / len(cats)
    k = len(series)
    # with many columns only every 2nd, 3rd... is named, so the names don't run into each other
    every = max(1, math.ceil((max(len(str(c)) for c in cats) * 6.5 + 8) / band))
    for j, c in enumerate(cats):
        cx = ML + band * (j + 0.5)
        if j % every == 0:
            s.append(f"<text class='tick' x='{cx:.1f}' y='{MT + ph + 18}' text-anchor='middle'>{E(str(c))}</text>")
        lines = [f"{x_label}{c}"] + [f"{n}: {tip_fmt(ys[j])}" for n, ys in series]
        tip = E(json.dumps(lines))
        if stacked:
            bw = min(24 * 1.6, band * 0.6)
            base = 0.0
            for i, (n, ys) in enumerate(series):
                v = ys[j]
                if v <= 0:
                    continue
                y_top, y_bot = Y(base + v), Y(base)
                hgt = max(y_bot - y_top - 2, 0.5)
                s.append(f"<rect x='{cx - bw / 2:.1f}' y='{y_top:.1f}' width='{bw:.1f}' height='{hgt:.1f}' "
                         f"rx='2' fill='{SERIES[i]}'/>")
                base += v
            s.append(f"<rect class='hitbar' x='{ML + band * j:.1f}' y='{MT}' width='{band:.1f}' height='{ph}' "
                     f"data-tip='{tip}'/>")
        else:
            bw = min(24, (band * 0.8) / k - 2)
            gx = cx - (k * (bw + 2) - 2) / 2
            for i, (n, ys) in enumerate(series):
                v = ys[j]
                x = gx + i * (bw + 2)
                if v > 0:
                    y_top = Y(v)
                    hgt = Y(0) - y_top
                    r = min(4, hgt / 2, bw / 2)
                    # rounded top, square at the baseline
                    s.append(f"<path fill='{SERIES[i]}' d='M{x:.1f},{Y(0):.1f} V{y_top + r:.1f} "
                             f"Q{x:.1f},{y_top:.1f} {x + r:.1f},{y_top:.1f} H{x + bw - r:.1f} "
                             f"Q{x + bw:.1f},{y_top:.1f} {x + bw:.1f},{y_top + r:.1f} V{Y(0):.1f} Z'/>")
            s.append(f"<rect class='hitbar' x='{ML + band * j:.1f}' y='{MT}' width='{band:.1f}' height='{ph}' "
                     f"data-tip='{tip}'/>")
    s.append(f"<line class='axis' x1='{ML}' x2='{ML + pw}' y1='{Y(0):.1f}' y2='{Y(0):.1f}'/>")
    s.append("</svg>")
    rows = [[c] + [tip_fmt(ys[j]) for _, ys in series] for j, c in enumerate(cats)]
    return chart_block(title, subtitle, "".join(s),
                       table([x_label.strip() or "Group"] + [n for n, _ in series], rows),
                       [n for n, _ in series], kind="box")


def trade_type(row):
    """'gift' (one side gives nothing), 'gold' (gold for food or food for gold), 'swap' (meat for
    berries or the other way) or 'same' (like for like)."""
    gm, gb, gg, km, kb, kg = row
    if gm + gb + gg == 0 or km + kb + kg == 0:
        return "gift"
    if (gg > 0) != (kg > 0):
        return "gold"
    return "same" if (gm > 0) == (km > 0) else "swap"


TRADE_TYPES = [("swap", "Meat for berries, or berries for meat"),
               ("gift", "One-sided: a gift, or a request that was granted"),
               ("same", "Like for like (such as berries for berries)"),
               ("gold", "Gold for food, or food for gold")]


def tile(label, value, note=""):
    n = f"<div class='tnote'>{E(note)}</div>" if note else ""
    return f"<div class='tile'><div class='tlabel'>{E(label)}</div><div class='tval'>{E(value)}</div>{n}</div>"


def thinking_panel(v):
    a = summary(v.year_log, v.TPY)
    def share(value):
        return "–" if value is None else f"{100 * value:.2f}%"
    measures = [
        ["Planning changed the choice", share(a["changed_share"]), f'{a["changed"]:,} of {a["decisions"]:,} decisions'],
        ["Decisions using planning", f'{a["planned"]:,}', 'Excludes copying and exploration'],
        ["Emergency searches", f'{a["emergency_searches"]:,} / {a["emergencies"]:,}',
         f'At least {v.cfg.EMERGENCY_HUNGER:.0%} hunger, including exploratory turns'],
        ["Earlier intention followed", f'{a["continued"]:,}', f'{a["intent_changed"]:,} differed from habit'],
        ["Plans abandoned after checking", f'{a["abandoned"]:,}', "Illegal step, surprise or competing value"],
        ["Mean search depth", fmt_num(a["average_depth"], 2), "Longest path per decision, in turns"],
        ["Mean confidence", share(a["confidence"]), "Reliability of first steps considered"],
        ["Net meals per food trip", fmt_num(a["meals_per_trip"], 3), f'{a["food_trips"]:,} completed trips'],
        ["Repeated travel", share(a["loop_share"]), f'{a["loop_turns"]:,} turns from the fourth crossing onwards'],
        ["Skipped meals when hungry", share(a["skipped_share"]),
         f'{a["eat_skipped"]:,} of {a["eat_available"]:,} opportunities'],
        ["Severe hunger", fmt_num(a["severe_per_1000"], 2), "Turns at 75% hunger or higher per 1,000 decisions"],
        ["Severe hunger with food", f'{a["severe_with_food"]:,} / {a["severe_turns"]:,}',
         "At least half a meal carried after trading, in any location"],
        ["Starvation deaths", fmt_num(a["starvation_per_1000"], 1), "Per 1,000 person-years, all ages"]]
    if v.brains.phase >= 8:
        measures.extend([
            ["Low-reserve searches", f'{a["low_reserve_searches"]:,}', "Less reliance on long-term estimates"],
            ["Recovery plans protected", f'{a["protected_plans"]:,}', "Random main choice deferred at critical reserves"]])
    panel = (f'<p><b>Phase {v.brains.phase} · {PHASES[v.brains.phase]}</b></p>'
             + table(["Measure", "Result", "Coverage"], measures)
             + '<p>Food trips start at home, include gathering or hunting away and end on return. '
               'Net meals include changes in reserves, stomach and bag, including trades and spoilage. '
               'Repeated travel counts consecutive crossings back and forth between the same two places. '
               'Skipped meals count other choices, including feeding a child, when eating was legal '
               'before trade with at least half a meal and 50% hunger.</p>')
    if v.brains.phase >= 7:
        panel += ('<p>Forecasts track food through the bag, garden, granary, stomach and body reserves. '
                  'Villagers estimate uncertain gains from experience. They cannot count on unseen supplies, '
                  'other people feeding them, or gifts arriving during the plan.</p>')
    if v.brains.model is not None:
        rows = []
        for label, group in zip(("Under 10", f"10 to under {v.cfg.ADULT_AGE}", "Adults"), a["by_age"]):
            rows.append([label, fmt_num(group["samples"]), share(group["destination_accuracy"]),
                         *(fmt_num(group["mae"][name], 4) for name in ERROR_FIELDS)])
        panel += ('<h3>One-turn forecasts by age</h3><p>Each forecast is checked against the next '
                  'observation before learning from it. Destination shows the share correct. Other columns '
                  'show mean absolute error in normalized senses, so smaller is better. A dash means no samples.</p>'
                  + table(["Age", "Forecasts", "Destination", "Bag", "Reserves", "Stomach", "Cold",
                           "Child discomfort"], rows))
    if v.brains.phase >= 6:
        counts = np.sum([p["significant_seen"] for p in v.people], axis=0)
        replayed = sum(p["significant_replays"] for p in v.people)
        panel += ('<h3>Significant memories</h3>'
                  + table(["Experience", "Transitions seen"], [[k, fmt_num(n)] for k, n in zip(SALIENT_KINDS, counts)])
                  + f'<p>{replayed:,} replay samples came from these personal memories. '
                    'Each category retains a lifetime sample. Replays use the original feelings.</p>')
    total = lambda k: sum(y["households"][k] for y in v.year_log)
    panel += (f'<h3>Guardians and inheritance</h3><p>{total("placements"):,} guardianship assignments, '
              f'{total("ward_meals"):,.1f} meals given to wards, {total("inherited_houses"):,} houses transferred, '
              f'{total("inherited_food"):,.1f} meals passed directly to heirs and '
              f'{total("estate_deposits"):,.1f} meals deposited in the granary from estates.</p>')
    name = lambda pid: v.people[pid]["name"]
    events = []
    for event in v.events:
        year = event["tick"] // v.TPY + 1
        if event["kind"] == "guardian":
            events.append([year, "Guardian assigned", name(event["child"]), name(event["guardian"])])
        elif event["kind"] == "estate":
            for assets in event["transfers"]:
                items = ", ".join(f"{n:.2f} {k.replace('_', ' ')}" for k, n in assets.items() if k != "heir")
                events.append([year, items, name(event["person"]), name(assets["heir"])])
            if event["granary"]:
                events.append([year, f'{event["granary"]:.2f} meals', name(event["person"]), "Granary"])
    if events:
        panel += ('<details><summary>Household events</summary>'
                  + table(["Year", "Event or assets", "Child or deceased", "Guardian or recipient"], events)
                  + '</details>')
    return panel


# ==================================================================== report
def write_report(v, cfg, out_dir):
    TPY = cfg.TICKS_PER_YEAR
    people, ylog, early = v.people, v.year_log, v.early_log
    years_run = len(ylog)
    end_tick = v.tick

    def yr(t):
        return t / TPY

    def age_of(p):
        return p["age_at_death"] if p["died"] is not None else yr(end_tick - p["born"])

    first_gen = [p for p in people if p["gen"] == 0]
    born_here = [p for p in people if p["gen"] > 0]
    raised = [p for p in born_here if p["reached_adulthood"]]
    starved = [p for p in people if p["cause"] == "starvation"]
    starved_kids = [p for p in starved if p["age_at_death"] < cfg.ADULT_AGE]
    alive_end = [p for p in people if p["died"] is None]
    gens = max(p["gen"] for p in people) + 1
    peak = max((y["alive_now"] for y in ylog), default=len(alive_end))
    full_lives = [p for p in people if age_of(p) >= 60]
    # Include existing pregnancies and use the same family exclusions as pairing.
    women = np.flatnonzero(v.alive & (v.sex == 0) & (v.age < cfg.FERTILE_AGE[1] * TPY))
    men = np.flatnonzero(v.alive & (v.sex == 1))
    can_continue = np.any(v.alive & (v.preg >= 0)) or any(
        abs(v.age[w] - v.age[m]) < 15 * TPY and not v._related(w, m)
        for w in women for m in men)

    food_total = sum(y["berries"] + y["meat"] + y.get("harvested", 0.0) for y in ylog)
    garden_share = sum(y.get("harvested", 0.0) for y in ylog) / max(food_total, 1e-9)
    offers = offer_table(cfg)
    NS = cfg.N_SOUNDS
    SN = list(cfg.SOUND_NAMES[:NS])
    n_trades = sum(y.get("trades", 0) for y in ylog)
    fam_trades = sum(y.get("trade_family", 0) for y in ylog)
    deals = np.sum([y["trade_kinds"] for y in ylog], axis=0) if ylog else np.zeros(len(offers))   # by offer
    asked = np.sum([y["offers_made"] for y in ylog], axis=0) if ylog else np.zeros(len(offers))
    kind_of = [trade_type(r) for r in offers]
    n_gold_deals = int(sum(n for n, k in zip(deals, kind_of) if k == "gold"))
    gold_mined = sum(y["gold_mined"] for y in ylog)
    put_in, taken = sum(sum(y["granary_in"]) for y in ylog), sum(sum(y["granary_out"]) for y in ylog)

    # ------------------------------------------------------------- verdict
    # Two things: do villagers still act sensibly (if not, their brains are at fault), and what became
    # of the village. A village that dies out is a result, not a failure.
    lived = f"{len(raised)} children born here grew up and {len(full_lives)} people reached 60, over {gens} generations"
    if not alive_end:
        fate = f"<b>The village died out</b> in year {years_run}. Before that, {lived}."
    elif not can_continue:
        fate = (f"<b>The village is dying out.</b> {len(alive_end)} {'person is' if len(alive_end) == 1 else 'people are'} "
                f"left, and no two of them could have children together. So far, {lived}.")
    else:
        fate = f"<b>The village is alive</b> after {years_run} years, with {len(alive_end)} people. So far, {lived}."
    # Count the full run. A low rate of carrying food while hungry can also
    # indicate starvation with an empty bag, so report both outcomes.
    independent = [p for p in starved if p["age_at_death"] >= cfg.WALK_AGE]
    with_food = sum(p["food_left"][0] >= 0.5 for p in independent)
    exposure = sum(y["thinking"]["exposure_ticks"] for y in ylog) / TPY
    rate = 1000 * len(starved) / exposure if exposure else None
    sense = (f"<b>Starvation across all years</b> · {len(starved)} deaths in {exposure:,.1f} person-years "
             f"({fmt_num(rate, 1)} per 1,000).")
    if independent:
        sense += (f" Among those who starved at age {cfg.WALK_AGE} or older, "
                  f"{with_food} of {len(independent)} carried at least half a meal at death. "
                  "Food in a bag can only be eaten in the village.")
    verdict = (f"<div class='verdict'><div>{fate}</div></div>"
               f"<div class='verdict'><div>{sense}</div></div>")

    tiles = "".join([
        tile("Years simulated", fmt_num(years_run)),
        tile("People who ever lived", fmt_num(len(people)), f"{len(first_gen)} founders, {len(born_here)} born here"),
        tile("Children raised to adulthood", fmt_num(len(raised)),
             f"{pct(len(raised) / max(1, len([p for p in born_here if p['reached_adulthood'] or p['died'] is not None])))} of those whose childhood ended"),
        tile("Lived a full life", fmt_num(len(full_lives)), "reached the age of 60"),
        tile("Starved", fmt_num(len(starved)), f"{len(starved_kids)} children, {len(starved) - len(starved_kids)} adults"),
        tile("Generations", fmt_num(gens)),
        tile("Food from gardens", pct(garden_share), "of everything brought home"),
        tile("Houses standing", fmt_num(ylog[-1]["houses"] if ylog else 0), "at the end"),
        tile("Houses built", fmt_num(sum(y["houses_built"] for y in ylog)),
             f'{sum(y["repairs"] for y in ylog):,} repairs'),
        tile("Trades", fmt_num(n_trades), f"{pct(fam_trades / n_trades)} between family" if n_trades else "nobody ever traded"),
        *([tile("Meals put in the granary", fmt_num(put_in), f"{fmt_num(taken)} taken out")] if cfg.GRANARY else []),
        *([tile("Gold mined", fmt_num(gold_mined), f"{fmt_num(n_gold_deals)} deals of gold for food")] if cfg.GOLD_MINE else []),
        tile("Alive at the end", fmt_num(len(alive_end)), f"peak {peak}"),
    ])

    # ---------------------------------------------------------- highlights
    hl = []
    fm = [p for p in first_gen if p["first_meal_tick"] is not None]
    if fm:
        p = min(fm, key=lambda p: p["first_meal_tick"])
        hl.append(f"<b>First meal:</b> {E(p['name'])} ate for the first time on day "
                  f"{p['first_meal_tick'] // cfg.TICKS_PER_DAY + 1}, by chance, with a brain that knew nothing.")
        days = sorted(p["first_meal_tick"] / cfg.TICKS_PER_DAY for p in fm)
        hl.append(f"<b>All founders</b> who ever ate had their first meal by day {days[-1] + 1:.0f}.")
    if born_here:
        p = min(born_here, key=lambda p: p["born"])
        mum = people[p["mother"]]["name"] if p["mother"] >= 0 else "?"
        dad = people[p["father"]]["name"] if p["father"] >= 0 else "?"
        hl.append(f"<b>First baby:</b> {E(p['name'])}, born in year {yr(p['born']):.1f} to {E(mum)} and {E(dad)}.")
    if raised:
        p = min(raised, key=lambda p: p["born"])
        hl.append(f"<b>First child to grow up:</b> {E(p['name'])} became an adult in year "
                  f"{yr(p['born']) + cfg.ADULT_AGE:.1f}.")
    if people:
        p = max(people, key=age_of)
        hl.append(f"<b>Longest life:</b> {E(p['name'])} (generation {p['gen']}), "
                  f"{'died at' if p['died'] is not None else 'still alive at'} {age_of(p):.0f}.")
        p = max(people, key=lambda p: p["adult_children"])
        if p["adult_children"]:
            hl.append(f"<b>Most children raised:</b> {E(p['name'])} raised {p['adult_children']} children to adulthood.")
        p = max(people, key=lambda p: p["kills"])
        if p["kills"]:
            hl.append(f"<b>Best hunter:</b> {E(p['name'])} ({'woman' if p['sex'] == 'F' else 'man'}), "
                      f"{p['kills']:,} kills in {p['hunts']:,} ticks of hunting; by the end their odds in a forest "
                      f"full of game were {pct(p.get('hunt_odds', 0))}.")
        hm = [sum(p["hunts"] for p in people if p["sex"] == sx) for sx in ("M", "F")]
        km = [sum(p["kills"] for p in people if p["sex"] == sx) for sx in ("M", "F")]
        if min(hm) > 50:
            hl.append(f"<b>Hunting, men vs women:</b> men made a kill in {pct(km[0] / hm[0])} of their tries "
                      f"({hm[0]:,} tries), women in {pct(km[1] / hm[1])} ({hm[1]:,} tries).")
    planters = [p for p in people if p.get("first_plant_tick") is not None]
    if planters:
        p = min(planters, key=lambda p: p["first_plant_tick"])
        t = p["first_plant_tick"]
        hl.append(f"<b>First planting:</b> {E(p['name'])} put berries in the ground on day "
                  f"{t // cfg.TICKS_PER_DAY + 1} (year {t // TPY + 1}).")
        harv = [p for p in people if p.get("first_harvest_tick") is not None]
        if harv:
            p = min(harv, key=lambda p: p["first_harvest_tick"])
            t = p["first_harvest_tick"]
            hl.append(f"<b>First harvest:</b> {E(p['name'])} picked a ripe crop on day {t // cfg.TICKS_PER_DAY + 1} "
                      f"(year {t // TPY + 1}).")
        p = max(people, key=lambda p: p.get("harvested", 0.0))
        if p.get("harvested", 0.0) > 0:
            hl.append(f"<b>Best farmer:</b> {E(p['name'])}, who planted {fmt_num(p['planted'])} meals of berries "
                      f"and harvested {fmt_num(p['harvested'])}.")
        hl.append(f"<b>Farmers:</b> {len(planters)} of the {len(people)} people who ever lived planted at least once.")
    else:
        hl.append("<b>Farming:</b> nobody ever planted anything.")
    meat_total = sum(y["meat"] for y in ylog)
    spoiled_meat = sum(y.get("meat_spoiled", 0.0) for y in ylog)
    if cfg.MEAT_SPOIL_PER_DAY > 0 and meat_total > 0:
        hl.append(f"<b>Meat gone bad:</b> {fmt_num(spoiled_meat)} meals of meat spoiled in people's bags, "
                  f"{pct(spoiled_meat / meat_total)} of all the meat hunters brought in.")
    traders = [p for p in people if p.get("first_trade_tick") is not None]
    if traders:
        t0 = min(p["first_trade_tick"] for p in traders)
        names = [E(p["name"]) for p in traders if p["first_trade_tick"] == t0]
        hl.append(f"<b>First trade:</b> {' and '.join(names)}, on day {t0 // cfg.TICKS_PER_DAY + 1} "
                  f"(year {t0 // TPY + 1}).")
        p = max(people, key=lambda p: p.get("trades", 0))
        hl.append(f"<b>Busiest trader:</b> {E(p['name'])}, {p['trades']:,} trades: gave away "
                  f"{fmt_num(p['traded_away'])} meals and got {fmt_num(p['traded_in'])} back.")
        kinds = [sum(y["trade_kinds"][k] for y in ylog if "trade_kinds" in y) for k in range(len(offers))]
        k = max(range(len(kinds)), key=lambda k: kinds[k])
        hl.append(f"<b>Most common deal:</b> {E(describe_offer(offers[k]))}, {fmt_num(kinds[k])} times.")
    elif "trades" in (ylog[0] if ylog else {}):
        hl.append("<b>Trade:</b> no offer was ever accepted.")
    def when(t):
        return f"day {t // cfg.TICKS_PER_DAY + 1} (year {t // TPY + 1})"

    if cfg.GRANARY and put_in > 0:
        p = max(people, key=lambda p: p["granary_in"] - p["granary_out"])
        q = max(people, key=lambda p: p["granary_out"] - p["granary_in"])
        hl.append(f"<b>Most generous to the granary:</b> {E(p['name'])} put in "
                  f"{fmt_num(p['granary_in'] - p['granary_out'])} more meals than they took out.")
        hl.append(f"<b>Took the most:</b> {E(q['name'])} took out {fmt_num(q['granary_out'] - q['granary_in'])} "
                  f"more meals than they put in.")
    if cfg.GOLD_MINE and gold_mined > 0:
        p = max(people, key=lambda p: p["gold_mined"])
        hl.append(f"<b>Busiest miner:</b> {E(p['name'])} dug up {fmt_num(p['gold_mined'])} gold.")
        p = max(people, key=lambda p: p["gold"])
        hl.append(f"<b>Richest:</b> {E(p['name'])}, who {'had' if p['died'] is None else 'died with'} "
                  f"{fmt_num(p['gold'])} gold.")
    said = [sum(sum(y["sounds"][j]) for y in ylog if "sounds" in y) for j in range(NS)]
    if sum(said):
        j = max(range(NS), key=lambda j: said[j])
        hl.append(f"<b>Most-used sound:</b> \u201c{E(SN[j])}\u201d, said {fmt_num(said[j])} times "
                  f"({pct(said[j] / sum(said))} of everything said).")
    highlights = "<ul class='hl'>" + "".join(f"<li>{h}</li>" for h in hl) + "</ul>"

    # -------------------------------------------------------------- charts
    charts = []
    xs = [y["year"] for y in ylog]
    if xs:
        adults = [y["population"] - y["children"] for y in ylog]
        kids = [y["children"] for y in ylog]
        charts.append(line_chart("Population", "Average number of adults and children alive in each year.",
                                 xs, [("Adults", adults), ("Children", kids)],
                                 tip_fmt=lambda v: fmt_num(v, 1)))

    if early:
        bins = 10
        groups = [early[i:i + bins] for i in range(0, len(early), bins)]
        cats = [f"{g[0]['day'] + 1}–{g[-1]['day'] + 1}" for g in groups]

        def share(g, ids):
            tot = sum(sum(e["actions"]) for e in g)
            return sum(e["actions"][a] for e in g for a in ids) / max(tot, 1)

        ser = [("Resting", [share(g, [REST]) for g in groups]),
               ("Walking", [share(g, [GO_VILLAGE, GO_BUSHES, GO_FOREST, GO_MINE]) for g in groups]),
               ("Gathering, hunting, harvesting or digging gold" if cfg.GOLD_MINE else "Gathering, hunting or harvesting",
                [share(g, [FORAGE, DIG]) for g in groups]),
               ("Eating or feeding", [share(g, [EAT, FEED]) for g in groups]),
               ("Materials and houses", [share(g, [CHOP, QUARRY, BUILD, REPAIR]) for g in groups]),
               ("Planting or using the granary" if cfg.GRANARY else "Planting",
                [share(g, [PLANT, PUT, TAKE]) for g in groups])]
        charts.append(column_chart(
            "Learning from scratch: what the founders did in their first 120 days",
            "Share of all decisions in each 10-day period. At first the brains are random, so every option "
            "is tried about equally often; the pattern that follows is what they taught themselves.",
            cats, ser, stacked=True, y_fmt=pct, x_label="Days "))
        dx = [e["day"] + 1 for e in early]
        daily = [e["eaten"] / max(e["n"] / cfg.TICKS_PER_DAY, 1e-9) for e in early]
        eaten = [sum(daily[max(0, i - 4):i + 1]) / len(daily[max(0, i - 4):i + 1]) for i in range(len(daily))]
        hunger = [e["hunger"] / max(e["n"], 1) for e in early]
        charts.append(line_chart(
            "Learning from scratch: food eaten per person per day",
            "Founders only, with no one to learn from (5-day average). The dashed line is roughly what an active "
            "adult burns in a day.",
            dx, [("Meals eaten per person", eaten)], x_label="Day",
            ref=(8 * 0.13, "daily need"), tip_fmt=lambda v: fmt_num(v, 2), y_fmt=dec))
        charts.append(line_chart(
            "Learning from scratch: average hunger",
            f"0% = full, 100% = starving. An empty stomach alone is {pct(cfg.HUNGER_FROM_STOMACH)}.",
            dx, [("Hunger", hunger)], x_label="Day", y_max=1.0, y_fmt=pct, tip_fmt=pct))

    if xs:
        decades = sorted(set(x // 10 for x in xs))
        cats = [f"{d * 10}–{d * 10 + 9}" for d in decades]

        def dsum(key):
            return [sum(y[key] for y in ylog if (y["year"] - 1) // 10 == d) for d in decades]

        def dsum2(keys):
            return [sum(y[k] for y in ylog if (y["year"] - 1) // 10 == d for k in keys) for d in decades]

        decades = sorted(set((x - 1) // 10 for x in xs))
        cats = [f"{d * 10 + 1}–{d * 10 + 10}" for d in decades]
        charts.append(column_chart(
            "Births, growing up and deaths, per decade",
            "Counts per ten-year period.",
            cats, [("Born", dsum("births")), ("Reached adulthood", dsum("came_of_age")),
                   ("Starved", dsum2(["starved_child", "starved_adult"])), ("Died of old age or illness", dsum("old_age"))],
            x_label="Years "))

        per_head = [max(y["population"], 1e-9) for y in ylog]
        charts.append(line_chart(
            "Where the food came from",
            "Meals brought home per villager per day: wild berries (small but certain), meat (big; risky until "
            "a hunter is skilled) and garden harvest (berries that were planted instead of eaten).",
            xs, [("Wild berries", [y["berries"] / p / cfg.DAYS_PER_YEAR for y, p in zip(ylog, per_head)]),
                 ("Meat", [y["meat"] / p / cfg.DAYS_PER_YEAR for y, p in zip(ylog, per_head)]),
                 ("Gardens", [y.get("harvested", 0.0) / p / cfg.DAYS_PER_YEAR for y, p in zip(ylog, per_head)])],
            tip_fmt=lambda v: fmt_num(v, 2), y_fmt=dec))

        charts.append(line_chart(
            "Gardens: what went in and what came out",
            f"Meals of berries planted and harvested per villager per day. Planted berries come back "
            f"{fmt_num(cfg.GROW_YIELD)}-fold after {cfg.GROW_DAYS} days, if their planter is still alive to "
            f"harvest them before they rot.",
            xs, [("Planted", [y.get("planted", 0.0) / p / cfg.DAYS_PER_YEAR for y, p in zip(ylog, per_head)]),
                 ("Harvested", [y.get("harvested", 0.0) / p / cfg.DAYS_PER_YEAR for y, p in zip(ylog, per_head)])],
            tip_fmt=lambda v: fmt_num(v, 2), y_fmt=dec))

        def rate(k, t):
            return k / t if t >= 30 else None
        charts.append(line_chart(
            "Hunting success: men and women",
            "Share of hunting tries that ended in a kill, each year. Skill grows with every kill; women have a "
            "small hidden disadvantage that no villager can sense; and over-hunting makes game scarce for everyone.",
            xs, [("Men", [rate(y.get("kills", 0) - y.get("kills_f", 0), y.get("hunt_ticks", 0) - y.get("hunt_ticks_f", 0))
                          for y in ylog]),
                 ("Women", [rate(y.get("kills_f", 0), y.get("hunt_ticks_f", 0)) for y in ylog])],
            y_max=1.0, y_fmt=pct, tip_fmt=pct))

        charts.append(line_chart(
            "Shelter and cold",
            "Sheltered counts time with access to a house, even a worn one. Cold rises as houses wear out. "
            "Both lines average across all villagers and turns of each year.",
            xs, [("Sheltered", [y["sheltered"] for y in ylog]), ("Cold", [y["cold"] for y in ylog])],
            y_max=1.0, y_fmt=pct, tip_fmt=pct))
        charts.append(line_chart(
            "Construction and upkeep",
            "Each year’s building work and losses from wear. A house can pass to an heir.",
            xs, [("Built", [y["houses_built"] for y in ylog]), ("Repairs", [y["repairs"] for y in ylog]),
                 ("Collapsed", [y["collapsed"] for y in ylog])]))
        if cfg.GRANARY:
            charts.append(line_chart(
                "Food in the granary",
                "Average number of meals lying in the granary in each year. Food in it never goes bad, and anyone in "
                "the village can take it.",
                xs, [("Meat", [y["granary_level"][0] for y in ylog]), ("Berries", [y["granary_level"][1] for y in ylog])],
                tip_fmt=lambda v: fmt_num(v, 1), y_fmt=dec))
            charts.append(line_chart(
                "Using the granary",
                "Meals put in per villager per day. About as much is taken out again.",
                xs, [("Put in", [sum(y["granary_in"]) / p / cfg.DAYS_PER_YEAR for y, p in zip(ylog, per_head)])],
                tip_fmt=lambda v: fmt_num(v, 2), y_fmt=dec))
        if cfg.GOLD_MINE:
            charts.append(line_chart(
                "Gold",
                "Gold dug up per villager per year. It can't be eaten and does nothing by itself.",
                xs, [("Gold mined", [y["gold_mined"] / p for y, p in zip(ylog, per_head)])],
                tip_fmt=lambda v: fmt_num(v, 1), y_fmt=dec))

        if "trade_kinds" in ylog[0]:
            types = kind_of
            shown = [t for t in TRADE_TYPES if t[0] != "gold" or cfg.GOLD_MINE]
            charts.append(line_chart(
                "Trading",
                "Trades per villager per year, by kind. A trade happens only when someone makes an offer and the "
                "person it was made to accepts it on their next turn.",
                xs, [(label, [sum(n for n, t in zip(y["trade_kinds"], types) if t == key) / p
                              for y, p in zip(ylog, per_head)]) for key, label in shown],
                tip_fmt=lambda v: fmt_num(v, 1), y_fmt=dec))
        if "sounds" in ylog[0] and NS:
            charts.append(line_chart(
                "Talking",
                "How often each sound was said, per villager per day. The sounds do nothing by themselves.",
                xs, [(f"\u201c{n}\u201d", [sum(y["sounds"][j]) / p / cfg.DAYS_PER_YEAR for y, p in zip(ylog, per_head)])
                     for j, n in enumerate(SN)],
                tip_fmt=lambda v: fmt_num(v, 2), y_fmt=dec))

        def share_where(y, l):
            return y["where"][l] / max(sum(y["where"]), 1)

        charts.append(line_chart(
            "Where people spent their time",
            "Share of waking time (everyone aged 5+) spent in each place.",
            xs, [("Village", [share_where(y, 0) for y in ylog]), ("Bushes", [share_where(y, 1) for y in ylog]),
                 ("Forest", [share_where(y, 2) for y in ylog])]
            + ([("Gold mine", [share_where(y, 3) for y in ylog])] if cfg.GOLD_MINE else []),
            y_max=1.0, y_fmt=pct, tip_fmt=pct))

        charts.append(line_chart(
            "Hunger",
            f"Average hunger of adults and weaned children (0% = full; an empty stomach alone is {pct(cfg.HUNGER_FROM_STOMACH)}; "
            "100% = starving).",
            xs, [("Adults", [y["adult_hunger"] for y in ylog]), ("Children", [y["kid_hunger"] for y in ylog])],
            y_max=1.0, y_fmt=pct, tip_fmt=pct))

        charts.append(line_chart(
            "Parents feeding children",
            "Meals given by parents and guardians per child per day. Caregivers feel the child's hunger.",
            xs, [("Meals given per child", [y["fed"] / max(y["children"], 1e-9) / cfg.DAYS_PER_YEAR
                                            if y["children"] > 0.5 else None for y in ylog])],
            tip_fmt=lambda v: fmt_num(v, 2), y_fmt=dec))

    # ----------------------------------------------- learning from parents
    def full_first_year(p):
        if p["gen"] == 0:
            return p["died"] is None or p["died"] >= TPY
        end = p["born"] + (cfg.ADULT_AGE + 1) * TPY
        return end <= end_tick and (p["died"] is None or p["died"] >= end)

    fg_vals = [p["food_first_adult_year"] / cfg.DAYS_PER_YEAR for p in first_gen if full_first_year(p)]
    kid_vals = [p["food_first_adult_year"] / cfg.DAYS_PER_YEAR for p in born_here if full_first_year(p)]
    learn_html = "<p>Not enough data yet: no village-born child has completed a full first year as an adult.</p>"
    if fg_vals and kid_vals:
        a, b = sum(fg_vals) / len(fg_vals), sum(kid_vals) / len(kid_vals)
        learn_html = (
            "<p>Compare each person's <b>first year as an adult</b>. The founders spent theirs with blank brains "
            "and nobody to watch. Village-born children also started with random brains, but they spent their "
            f"childhood watching their parents, then practising themselves from age {cfg.WALK_AGE}.</p>"
            + table(["Group", "People", "Food brought home per day in their first adult year"],
                    [["Founders (learning from nothing)", len(fg_vals), fmt_num(a, 2)],
                     [f"Village-born (age {cfg.ADULT_AGE}–{cfg.ADULT_AGE + 1})", len(kid_vals), fmt_num(b, 2)]])
            + "<p class='sub'>An adult burns roughly one meal a day, so anything above that is surplus for "
              "children and for bad days. The two groups are not quite alike: the founders were driven by raw "
              "hunger that year, while new adults are often still fed now and then by their parents, so they "
              "need to bring home a little less. What this shows is that village-born children arrive at "
              "adulthood bringing home nearly as much as the founders did, without first going through the "
              "founders' weeks of near-starvation.</p>"
              "<p class='sub'>In testing during development, switching watching and copying off (8 worlds, 30 years each) "
              "left 14% fewer people alive and 41% more children starved, so learning from parents helps, "
              "but children also learn a great deal on their own.</p>")

    # --------------------------------------------------------- trade and talk
    trade_talk = "<p>This run had no trade or talk.</p>"
    if ylog and "trade_kinds" in ylog[0]:
        parts = []
        n_off = sum(y["offers"] for y in ylog)
        n_fail = sum(y.get("trades_failed", 0) for y in ylog)
        made = [sum(y["offers_made"][k] for y in ylog) for k in range(len(offers))]
        done = [sum(y["trade_kinds"][k] for y in ylog) for k in range(len(offers))]
        parts.append(
            f"<p><b>Trade.</b> {fmt_num(n_off)} offers were made and {fmt_num(n_trades)} trades happened "
            f"({pct(n_trades / max(n_off, 1))} of offers). Another {fmt_num(n_fail)} offers were accepted "
            f"but fell through, because one side no longer had the goods or the room. {pct(fam_trades / max(n_trades, 1))} "
            f"of trades were between close family (partners, parents and their children).</p>")
        top = sorted((k for k in range(1, len(offers)) if made[k]), key=lambda k: -done[k])[:12]
        parts.append(table(["Offer (what the offerer gives, for what; food in meals)", "Times offered", "Times it happened", "Accepted"],
                           [[describe_offer(offers[k]), fmt_num(made[k]), fmt_num(done[k]),
                             pct(done[k] / made[k])] for k in top]))
        parts.append("<p class='sub'>The 12 deals that happened most often. Most offers are made at random by "
                     "curious villagers, so a low acceptance rate is expected; what matters is which deals people "
                     "say yes to.</p>")

        # the dictionary of sounds, over the most recent years
        span = min(20, len(ylog))
        recent = ylog[-span:]
        if NS and sum(sum(sum(r) for r in y["sounds"]) for y in recent) > 0:
            def tot(key):
                return np.sum([np.array(y[key], float) for y in recent], axis=0)
            snd, sctx, lis, lbase = tot("sounds"), tot("speak_ctx"), tot("listen"), tot("listen_base")
            cbase = tot("ctx_base") / max(sum(y["ctx_base_n"] for y in recent), 1)
            base_n = lbase[:, :N_ACT].sum(1)
            rows_d = []
            for j in range(NS):
                n_j = snd[j].sum()
                if n_j < 100:
                    rows_d.append([f"\u201c{SN[j]}\u201d", fmt_num(n_j), "–", "too rarely said to tell", "–"])
                    continue
                aud = AUDIENCES[int(snd[j].argmax())] + f" ({pct(snd[j].max() / n_j)})"
                ratio = [(sctx[j][c] / n_j) / cbase[c] if cbase[c] > 0 else 1.0 for c in range(len(CONTEXTS))]
                ups = sorted([(r, c) for c, r in enumerate(ratio) if r >= 1.25 and sctx[j][c] >= 30], reverse=True)[:3]
                downs = sorted([(r, c) for c, r in enumerate(ratio) if r <= 0.8])[:2]
                when = ", ".join(f"{CONTEXTS[c]} (×{r:.1f})" for r, c in ups) or "no clear pattern"
                if downs:
                    when += "; rarely when " + ", ".join(f"{CONTEXTS[c]} (×{r:.1f})" for r, c in downs)
                # listeners: compare with what people in the same place usually do
                n_loc = lis[j][:, :N_ACT].sum(1)
                exp = sum(n_loc[l] * lbase[l] / base_n[l] for l in range(len(base_n)) if base_n[l] > 0)
                obs = lis[j].sum(0)
                rr = [(obs[r] / exp[r], r) for r in range(len(REACTIONS)) if exp[r] > 0 and obs[r] >= 30]
                rups = sorted([x for x in rr if x[0] >= 1.25], reverse=True)[:3]
                react = ", ".join(f"{REACTIONS[r]} (×{x:.1f})" for x, r in rups) or "nothing unusual"
                rows_d.append([f"\u201c{SN[j]}\u201d", fmt_num(n_j), aud, when, react])
            parts.append(f"<p><b>A dictionary of sounds</b> (the last {span} years). For each sound: how often it "
                         "was said, who it was mostly said to, the situations in which speakers said it more (or less) "
                         "often than usual, and what listeners did on their next turn more often than people in the "
                         "same place usually do (counting only moments when someone else was there). ×2.0 means twice as "
                         "often as usual.</p>")
            parts.append(table(["Sound", "Said", "Mostly to", "Said more often when the speaker is…",
                                "Listeners then…"], rows_d))
            parts.append("<p class='sub'>A pattern here is a hint, not proof: a sound that one forest-loving "
                         "villager likes will look like it \u201cmeans\u201d the forest. A sound is used for "
                         "something when the pattern holds across many speakers and listeners react to it.</p>")

        # family dialects: do children favour the same sound as a parent?
        def fav(p):
            sd = p.get("sounds") or []
            return max(range(len(sd)), key=lambda j: sd[j]) if sum(sd) >= 100 else None
        favs = [fav(p) for p in people]
        counted = [f for f in favs if f is not None]
        if len(counted) >= 10 and NS:
            freq = [counted.count(j) / len(counted) for j in range(NS)]
            match = expect = n_kids = 0
            for p, f in zip(people, favs):
                if p["gen"] == 0 or f is None:
                    continue
                par = [favs[q] for q in (p["mother"], p["father"]) if q >= 0 and favs[q] is not None]
                if not par:
                    continue
                n_kids += 1
                match += f in par
                expect += 1 - (1 - freq[f]) ** len(par)
            if n_kids >= 5:
                parts.append(f"<p><b>Family habits.</b> Of {n_kids} village-born people whose favourite sound is "
                             f"known, {match} ({pct(match / n_kids)}) share it with a parent. If favourites were "
                             f"handed out at random, about {expect:.0f} ({pct(expect / n_kids)}) would. "
                             + ("So children do pick up their parents\u2019 way of talking."
                                if match >= expect * 1.2 + 2 else "So there is no sign of family dialects yet.")
                             + "</p>")
        trade_talk = "".join(parts)

    # ----------------------------------------------------- granary and gold
    def decades_of(rows_of):
        """One table row per ten years (or per year in a short run)."""
        step = 10 if years_run > 20 else 1
        return [rows_of(ylog[i:i + step]) for i in range(0, years_run, step)]

    def span_name(ys):
        return f"{ys[0]['year']}–{ys[-1]['year']}" if len(ys) > 1 else str(ys[0]["year"])

    grown = [p for p in people if p["reached_adulthood"]]
    granary_html = "<p>This run had no granary.</p>"
    if cfg.GRANARY and ylog:
        pyears = sum(y["population"] for y in ylog)
        nets = [p["granary_in"] - p["granary_out"] for p in grown]
        givers, takers_ = [n for n in nets if n > 0], [n for n in nets if n < 0]
        empty_note = (f"By the end, {fmt_num(put_in)} meals had been put in ({fmt_num(put_in / max(food_total, 1e-9), 2)} for "
                      f"every meal brought home; the same food can go in and out many times) and {fmt_num(taken)} taken out.")
        granary_html = (
            f"<p><b>How much it was used.</b> {empty_note} That is "
            f"{fmt_num(put_in / max(pyears, 1e-9) / cfg.DAYS_PER_YEAR, 2)} meals put in per villager per day.</p>"
            f"<p><b>Givers and takers.</b> Of {len(grown)} villagers who reached adulthood, {len(givers)} put in more than "
            f"they took out over their life, and {len(takers_)} took out more than they put in. Nobody can sense who "
            f"does which.</p>"
            + table(["Years", "Put in: meat", "Put in: berries", "Taken out: meat", "Taken out: berries",
                     "In the granary (average)", "Starved"],
                    decades_of(lambda ys: [span_name(ys)]
                               + [fmt_num(sum(y[k][i] for y in ys)) for k in ("granary_in", "granary_out") for i in (0, 1)]
                               + [fmt_num(sum(sum(y["granary_level"]) for y in ys) / len(ys), 1),
                                  fmt_num(sum(y["starved_child"] + y["starved_adult"] for y in ys))])))
    gold_html = "<p>This run had no gold mine.</p>"
    if cfg.GOLD_MINE and ylog:
        where_mine = [y["where"][3] / max(sum(y["where"]), 1) for y in ylog]
        half = max(1, min(10, years_run // 2))
        first_n, last_n = (f"first {half} years", f"last {half}") if half > 1 else ("first year", "last")
        first, last = sum(where_mine[:half]) / half, sum(where_mine[-half:]) / half
        been = [p for p in grown if p["first_mine_visit"] is not None]
        parts_g = [f"<p><b>Do they know about it?</b> {len(been)} of the {len(grown)} villagers who reached adulthood went to "
                   f"the mine at least once. They spent {pct(first)} of their time there in the {first_n} and "
                   f"{pct(last)} in the {last_n}.</p>"]
        buys = [k for k, t in enumerate(kind_of) if t == "gold"]
        n_asked = sum(asked[k] for k in buys)
        food_for_gold = [(offers[k][:2].sum() + offers[k][3:5].sum(), offers[k][2] + offers[k][5], deals[k]) for k in buys]
        meals_g, gold_g = sum(f * n for f, g, n in food_for_gold), sum(g * n for f, g, n in food_for_gold)
        early_y, late_y = ylog[:half], ylog[-half:]

        def deal_rate(ys):
            m, d = (sum(y[key][k] for y in ys for k in buys) for key in ("offers_made", "trade_kinds"))
            return d / m if m else 0.0
        parts_g.append(
            f"<p><b>Is it worth anything?</b> Gold changed hands for food {fmt_num(n_gold_deals)} times, "
            f"{pct(n_gold_deals / max(n_trades, 1))} of all trades and {pct(n_gold_deals / max(n_asked, 1))} of such offers. "
            + (f"On average one piece of gold went for {fmt_num(meals_g / gold_g, 2)} meals. " if gold_g else "")
            + f"Offers of gold for food (or food for gold) were accepted {100 * deal_rate(early_y):.1f}% of the time in the "
              f"{first_n} and {100 * deal_rate(late_y):.1f}% in the {last_n}. If gold becomes a kind of money, "
              f"people should accept it more and more often, and in exchange for real amounts of food.</p>")
        # who gives up food for gold? the one who is offered gold, or the one who asks for it
        rows_g = []
        for k in sorted(buys, key=lambda k: -deals[k])[:8]:
            if asked[k]:
                rows_g.append([describe_offer(offers[k]), fmt_num(asked[k]), fmt_num(deals[k]), f"{100 * deals[k] / asked[k]:.1f}%"])
        if rows_g:
            parts_g.append(table(["Most common gold deals (what the offerer gives, for what)", "Times offered",
                                  "Times it happened", "Accepted"], rows_g))
        parts_g.append(table(["Years", "Time spent at the mine", "Gold mined", "Gold in people's hands at the end",
                              "Deals of gold for food"],
                             decades_of(lambda ys: [span_name(ys),
                                                    f"{100 * sum(y['where'][3] for y in ys) / max(sum(sum(y['where']) for y in ys), 1):.1f}%",
                                                    fmt_num(sum(y["gold_mined"] for y in ys)), fmt_num(ys[-1]["gold_held"]),
                                                    fmt_num(sum(y["trade_kinds"][k] for y in ys for k in buys))])))
        gold_html = "".join(parts_g)

    # --------------------------------------------------------- people list
    def fav_label(p):
        sd = p.get("sounds") or []
        if sum(sd) < 20:
            return "–"
        j = max(range(len(sd)), key=lambda j: sd[j])
        return f"{SN[j]} ({pct(sd[j] / sum(sd))})"

    rows = []
    for p in sorted(people, key=lambda p: p["born"]):
        rows.append([p["name"], p["gen"], p["sex"],
                     "founder" if p["gen"] == 0 else f"{yr(p['born']):.1f}",
                     "alive" if p["died"] is None else f"{yr(p['died']):.1f}",
                     f"{age_of(p):.0f}", p["cause"] or "–",
                     len(p["children"]), p["adult_children"],
                     fmt_num(p["berries"] + p["meat"] + p.get("harvested", 0.0)), fmt_num(p["fed_children"]),
                     f"{p['kills']:,}", pct(p.get("hunt_odds", 0.0)),
                     fmt_num(p.get("planted", 0.0)), fmt_num(p.get("harvested", 0.0)),
                     f"{p.get('trades', 0):,}", fmt_num(p.get("traded_away", 0.0)), fmt_num(p.get("traded_in", 0.0)),
                     fmt_num(p["granary_in"]), fmt_num(p["granary_out"]), fmt_num(p["gold_mined"]), fmt_num(p["gold"]),
                     p["wood_gathered"], p["stone_gathered"], p["houses_built"], p["repairs"], fav_label(p)])
    people_table = table(["Name", "Generation", "Sex", "Born (year)", "Died (year)", "Age", "Cause of death",
                          "Children born", "Raised to adulthood", "Meals brought home", "Meals given to children",
                          "Kills", "Hunting odds", "Meals planted", "Meals harvested",
                          "Trades", "Meals traded away", "Meals got by trade", "Meals put in granary",
                          "Meals taken from granary", "Gold mined", "Gold at the end",
                          "Wood cut", "Stone collected", "Houses built", "Repairs", "Favourite sound"],
                         rows)

    settings_rows = [
        ["Ticks per day / days per year", f"{cfg.TICKS_PER_DAY} / {cfg.DAYS_PER_YEAR}"],
        ["Founders", f"{cfg.START_COUPLES * 2} adults aged {cfg.START_AGE[0]}–{cfg.START_AGE[1]}, random brains"],
        ["Berries per tick of gathering", cfg.BERRY_YIELD],
        ["Hunting: beginner's / best possible chance of a kill per tick", f"{pct(cfg.HUNT_CHANCE)} / {pct(cfg.HUNT_CHANCE_BEST)}"],
        ["Hunting: meals per kill / skill gained per kill", f"{cfg.MEAT_PER_KILL} / {pct(cfg.HUNT_LEARN)} of the gap to perfect"],
        ["Hunting: hidden female factor", cfg.FEMALE_HUNT_FACTOR],
        ["Gardens: plot size / planting speed (meals)", f"{cfg.GARDEN_PLOT_SIZE} / {cfg.PLANT_PER_TICK} per tick"],
        ["Gardens: growing time / yield", f"{cfg.GROW_DAYS} days / {fmt_num(cfg.GROW_YIELD)}× what was planted"],
        ["Gardens: harvest speed / rotting", f"{cfg.HARVEST_PER_TICK} per tick / {pct(cfg.CROP_SPOIL_PER_DAY)} a day"],
        ["Meat going bad", f"{pct(cfg.MEAT_SPOIL_PER_DAY)} of the meat in a bag each day" if cfg.MEAT_SPOIL_PER_DAY > 0 else "off"],
        ["Trade: amounts that can be offered or asked for (meals)", ", ".join(str(a) for a in cfg.TRADE_AMOUNTS) or "trade off"],
        ["Granary", f"supplies at the start: {fmt_num(cfg.GRANARY_START)} meals of berries; amounts to put in or take out: "
                    f"{', '.join(str(a) for a in cfg.GRANARY_AMOUNTS)} or as much as possible" if cfg.GRANARY else "off"],
        ["Gold mine", f"{cfg.GOLD_PER_TICK} gold per tick of mining; amounts that can be traded: "
                      f"{', '.join(str(a) for a in cfg.GOLD_AMOUNTS)}" if cfg.GOLD_MINE else "off"],
        ["Sounds", ", ".join(SN) or "talk off"],
        ["Body reserves (adult, in meals)", cfg.ENERGY_MAX],
        ["Hunger from stomach / reserves", f"{pct(cfg.HUNGER_FROM_STOMACH)} / {pct(1 - cfg.HUNGER_FROM_STOMACH)}"],
        ["Direct reward window (ticks)", cfg.N_STEP],
        ["Future discount per tick", cfg.DISCOUNT],
        ["Prediction error limit", cfg.SURPRISE_LIMIT],
        ["Maximum exploration from hunger", pct(cfg.DESPERATION)],
        ["Weaning / own decisions / adulthood (age)", f"{cfg.WEAN_AGE} / {cfg.WALK_AGE} / {cfg.ADULT_AGE}"],
        ["Empathy (weight of a child's hunger)", cfg.EMPATHY],
        ["Brain phase", f"{cfg.BRAIN_PHASE} · {PHASES[cfg.BRAIN_PHASE]}"],
        ["Working memory", f"{cfg.WORKING_TURNS} turns" if cfg.BRAIN_PHASE else "off"],
        ["Predictive network", f"{cfg.MODEL_HIDDEN} hidden units" if cfg.BRAIN_PHASE >= 2 else "off"],
        ["Planning", f"up to {cfg.PLAN_HORIZON} turns, width {cfg.PLAN_WIDTH} per first action"
                     if cfg.BRAIN_PHASE >= 3 else "off"],
        ["Value networks", f"self and care, each {len(sense_names(cfg))} senses → {cfg.HIDDEN[0]} → {cfg.HIDDEN[1]} → "
                  f"{sum(branch_sizes(cfg))} outputs ({' + '.join(str(b) for b in branch_sizes(cfg))}: main action, "
                  f"what to say, what to offer, whether to accept, granary amount)"],
        ["Seed", v.seed],
    ]

    senses_list = "".join(f"<li>{E(s)}</li>" for s in sense_names(cfg))
    actions_list = "".join(f"<li>{E(a)}</li>" for a in ACTION_NAMES)

    doc = TEMPLATE.format(
        title=f"Village v{VERSION} – report (seed {v.seed})",
        seed=v.seed, years=years_run, verdict=verdict, tiles=tiles, highlights=highlights,
        charts="".join(charts), learn=learn_html, people=people_table, trade_talk=trade_talk,
        granary=granary_html, gold=gold_html,
        history=history_panel(v), thinking=thinking_panel(v),
        housing=(f'Villagers cut <b>{sum(y["wood_gathered"] for y in ylog):,} wood</b> in the forest '
                 f'and collected <b>{sum(y["stone_gathered"] for y in ylog):,} stone</b> near the bushes. '
                 f'They built {sum(y["houses_built"] for y in ylog):,} houses, made '
                 f'{sum(y["repairs"] for y in ylog):,} repairs and lost '
                 f'{sum(y["collapsed"] for y in ylog):,} houses to wear.</p><p>'
                 f'Building in the village costs {cfg.BUILD_WOOD} wood and {cfg.BUILD_STONE} stone. '
                 f'A house shelters its owner and their children under {cfg.ADULT_AGE}. '
                 f'Warmth fades over {cfg.HOUSE_DAYS} days. Once enough wear accumulates, '
                 f'{cfg.REPAIR_WOOD} wood and {cfg.REPAIR_STONE} stone restore {cfg.REPAIR_DAYS} days. '
                 f'Full exposure adds {cfg.COLD_DISCOMFORT:g} discomfort and raises energy use by {cfg.COLD_BURN:.0%}.'),
        or_gold=", or some gold" if cfg.GOLD_MINE else "",
        n_choices="five" if cfg.GRANARY else "four",
        amount_choice=", how much to put in the granary or take out" if cfg.GRANARY else "",
        village_uses=", tend your garden and use the granary" if cfg.GRANARY else " and tend your garden",
        forest_and_mine=("the <b>forest</b>, where hunting can bring home a big haul; and the <b>gold mine</b>" if cfg.GOLD_MINE
                         else "and the <b>forest</b>, where hunting can bring home a big haul"),
        granary_text=(f"Food in it never goes bad, but it belongs to nobody: anyone in the village can take out as much as "
                      f"they can carry. Everyone in the village sees how much is in it. Putting food in or taking it out takes "
                      f"a tick, in amounts of {', '.join(str(a) for a in cfg.GRANARY_AMOUNTS)} meals or as much as possible. The "
                      f"settlers arrived with {fmt_num(cfg.GRANARY_START)} meals of berries in it."
                      if cfg.GRANARY else "This run had no granary."),
        gold_text=(f"Mining always gives gold ({cfg.GOLD_PER_TICK:g} a tick for an adult). It can't be eaten and does nothing by "
                   f"itself. It never goes bad, takes up no room in a bag, and can be offered or asked for in a trade, in amounts "
                   f"of {', '.join(str(a) for a in cfg.GOLD_AMOUNTS)}. Gold can pass to an heir. Whether gold "
                   f"is worth anything is up to the villagers." if cfg.GOLD_MINE else "This run had no gold mine."),
        spoil_text=(f"About {pct(cfg.MEAT_SPOIL_PER_DAY)} of the meat in a bag goes bad each day, while berries keep. "
                    "A kill is more meat than one person can eat before it spoils, so a hunter who gets rid of the "
                    "surplus loses nothing." if cfg.MEAT_SPOIL_PER_DAY > 0 else "In this run meat does not go bad."),
        amounts=", ".join(str(a) for a in cfg.TRADE_AMOUNTS), nsounds=NS,
        sound_list=", ".join(f"\u201c{n}\u201d" for n in SN),
        settings=table(["Setting", "Value"], settings_rows),
        senses=senses_list, actions=actions_list, adult=cfg.ADULT_AGE, wean=cfg.WEAN_AGE, walk=cfg.WALK_AGE,
        indep=cfg.INDEPENDENCE_START, fertile=cfg.FERTILE_AGE[0], spacing=cfg.BIRTH_SPACING,
        version=VERSION,
        hunt0=pct(cfg.HUNT_CHANCE), hunt1=pct(cfg.HUNT_CHANCE_BEST), hlearn=pct(cfg.HUNT_LEARN),
        ffac=cfg.FEMALE_HUNT_FACTOR, grow=cfg.GROW_DAYS, yield_=fmt_num(cfg.GROW_YIELD), plot=fmt_num(cfg.GARDEN_PLOT_SIZE),
        css=CSS, js=JS)
    path = os.path.join(out_dir, f"report_seed{v.seed}.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)
    return path


CSS = """
:root{color-scheme:light;--bg:#f9f9f9;--surface:#ffffff;--ink:#191919;--ink2:#666666;--grid:#e7e7e7;
--axis:#c2c2c2;--border:rgba(11,11,11,0.10);--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600;--s5:#ee7fac;--s6:#8351cc;
--good:#0aac23;--good-ink:#006c10;--bad:#dc3c3d}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#0b0b0b;--surface:#191919;--ink:#efefef;
--ink2:#9c9c9c;--grid:#303030;--axis:#474747;--border:rgba(255,255,255,0.10);--s1:#338ced;--s2:#e76624;
--s3:#00a888;--s4:#d28e05;--s5:#e24d8b;--s6:#b794f5;--good-ink:#53c556}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:880px;margin:0 auto;padding:32px 20px 64px}
h1{font-size:28px;margin:0 0 4px}h2{font-size:20px;margin:40px 0 12px}h3{font-size:16px;margin:0}
.meta{color:var(--ink2);margin:0 0 20px}
.verdict{display:flex;gap:12px;align-items:flex-start;background:var(--surface);border:1px solid var(--border);
border-radius:10px;padding:14px 16px;margin:12px 0 20px}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
.tile{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:12px 14px}
.tlabel{color:var(--ink2);font-size:13px}.tval{font-size:26px;font-weight:600;margin-top:2px}
.tnote{color:var(--ink2);font-size:12px;margin-top:2px}
.hl{padding-left:20px}.hl li{margin:4px 0}
figure.chart{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:16px 16px 10px;
margin:16px 0;position:relative}
figcaption .sub{color:var(--ink2);margin:2px 0 6px;font-size:13.5px}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:13px;color:var(--ink2);margin:4px 0 2px}
.lg{display:inline-flex;align-items:center;gap:6px}
.sw-line{width:16px;height:2px;border-radius:1px;display:inline-block}
.sw-box{width:10px;height:10px;border-radius:2px;display:inline-block}
svg.plot{width:100%;height:auto;display:block;overflow:visible}
.grid{stroke:var(--grid);stroke-width:1}.axis{stroke:var(--axis);stroke-width:1}
.tick{fill:var(--ink2);font-size:11.5px;font-variant-numeric:tabular-nums}
.ln{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.dot{stroke:var(--surface);stroke-width:2}
.endlabel{fill:var(--ink);font-size:12.5px}
.ref{stroke:var(--ink2);stroke-width:1.5;stroke-dasharray:6 4}.reflabel{fill:var(--ink2);font-size:12px}
.cross{stroke:var(--axis);stroke-width:1}
.hit,.hitbar{fill:transparent;cursor:crosshair}.hitbar:hover{fill:var(--grid);fill-opacity:.35}
#tip{position:fixed;pointer-events:none;background:var(--surface);color:var(--ink);border:1px solid var(--border);
border-radius:8px;padding:8px 10px;font-size:12.5px;box-shadow:0 4px 14px rgba(0,0,0,.12);display:none;z-index:9;
white-space:nowrap;font-variant-numeric:tabular-nums}
#tip b{display:block;margin-bottom:2px}
details{margin-top:6px}summary{cursor:pointer;color:var(--ink2);font-size:13px}
.tablewrap{overflow-x:auto;max-height:420px;overflow-y:auto;margin-top:8px}
table{border-collapse:collapse;font-size:13px;width:100%}
th,td{text-align:left;padding:5px 10px;border-bottom:1px solid var(--grid);white-space:nowrap}
th{position:sticky;top:0;background:var(--surface);color:var(--ink2);font-weight:600}
td{font-variant-numeric:tabular-nums}
.box{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:4px 18px 10px}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:0 24px}@media(max-width:640px){.cols{grid-template-columns:1fr}}
"""

JS = """
(function(){
  var tip=document.getElementById('tip');
  function show(e,el){
    var lines=JSON.parse(el.getAttribute('data-tip'));
    tip.innerHTML='<b>'+lines[0]+'</b>'+lines.slice(1).join('<br>');
    tip.style.display='block';
    var x=e.clientX+14,y=e.clientY+14,r=tip.getBoundingClientRect();
    if(x+r.width>window.innerWidth-8)x=e.clientX-r.width-14;
    if(y+r.height>window.innerHeight-8)y=e.clientY-r.height-14;
    tip.style.left=x+'px';tip.style.top=y+'px';
    var svg=el.ownerSVGElement,c=svg&&svg.querySelector('.cross');
    if(c&&el.hasAttribute('data-x')){c.setAttribute('x1',el.getAttribute('data-x'));
      c.setAttribute('x2',el.getAttribute('data-x'));c.setAttribute('visibility','visible');}
  }
  function hide(el){tip.style.display='none';var svg=el.ownerSVGElement,c=svg&&svg.querySelector('.cross');
    if(c)c.setAttribute('visibility','hidden');}
  document.querySelectorAll('[data-tip]').forEach(function(el){
    el.addEventListener('mousemove',function(e){show(e,el)});
    el.addEventListener('mouseleave',function(){hide(el)});
  });
})();
"""

TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>{css}</style></head>
<body><main>
<h1>Village v{version}</h1>
<p class="meta">Simulation report · seed {seed} · {years} years simulated</p>
{verdict}
<div class="tiles">{tiles}</div>

{history}
<h2>Decisions and predictions</h2>
<div class="box">{thinking}</div>
<h2>Highlights</h2>
{highlights}

<h2>What happened</h2>
{charts}

<h2>Trade and talk</h2>
<div class="box">{trade_talk}</div>

<h2>Houses and materials</h2>
<div class="box"><p>{housing}</p></div>

<h2>The granary</h2>
<div class="box">{granary}</div>

<h2>Gold</h2>
<div class="box">{gold}</div>

<h2>Did children learn from their parents?</h2>
<div class="box">{learn}</div>

<h2>Everyone who lived</h2>
<details open><summary>All villagers, in order of birth</summary>{people}</details>

<h2>How this simulation works</h2>
<div class="box">
<p><b>Nothing is scripted or pre-trained.</b> Every villager, including the very first ones, starts with a
neural network whose connections are random. Whatever they end up doing, they worked out within the simulation.</p>

<p><b>The world.</b> The places are the <b>village</b>, where you can eat, feed your children{village_uses};
the <b>bushes</b>, where gathering gives a little food every time; {forest_and_mine}. Each tick (about two waking hours) a villager picks one main action:</p>
<div class="cols"><ul>{actions}</ul></div>
<p>At the same time it makes three quick choices that take no time: whether to say something, whether to make an
offer to the person next to it, and whether to accept an offer that was made to it.</p>

<p><b>Hunting is a skill.</b> A beginner makes a kill in {hunt0} of tries. Every kill makes the next one a
little more likely (each closes {hlearn} of the gap to perfect), so a practised hunter succeeds almost every time,
but never quite {hunt1}. Nobody is born with the skill, and it is not passed on: children have to make their own
kills. Women's odds are multiplied by a hidden factor of {ffac}. No villager can sense it; they only notice
whether hunting tends to work out for them. Every kill also makes game scarcer, and the odds of everyone,
experts included, shrink with it.</p>

<p><b>Gardens.</b> Instead of eating the berries they bring home, villagers can plant them in their own plot in
the village. After {grow} days a planted meal of berries has become {yield_} meals, which the owner can
harvest. Ripe crop left in the ground slowly rots. A plot has room for {plot} meals of seed. When its owner
dies, crops can transfer to heirs with plot space. Planting means less food now, in exchange for
more food in a few days.</p>

<p><b>Trade.</b> Every tick, each villager is next to one random other person in the same place. It can offer
that person a deal: give nothing, or {amounts} meals of meat or of berries{or_gold}, in exchange for nothing,
or {amounts} meals of meat or of berries{or_gold}. So gifts and requests are deals too. The other person senses
the offer on their next turn and can accept it or not, and it happens only if both still have the goods and room in their bags. Nothing
rewards trading: a deal only matters through how hungry it leaves someone, or their child.</p>

<p><b>Meat goes bad.</b> {spoil_text}</p>

<p><b>The granary.</b> {granary_text}</p>

<p><b>Gold.</b> {gold_text}</p>

<p><b>Sounds.</b> Every tick a villager can also say one of {nsounds} sounds ({sound_list}): to the person next to
it, to its family there, or to everyone there. Listeners sense on their next turn which sound they heard, and
whether it came from the person next to them, from family or from someone else. Sounds do nothing by themselves:
if they come to mean anything, the villagers made it so. The names are only labels for this report.</p>

<p><b>Senses.</b> What a brain gets to see each tick:</p>
<div class="cols"><ul>{senses}</ul></div>

<p><b>Feelings are the only reward.</b> A villager is never rewarded for doing something. It only feels its
hunger and cold getting better or worse. Hunger, as in real life, comes from two things: an empty stomach (felt within
hours; the stomach holds about two meals and digests them over a day) and shrinking body reserves (felt over days
and weeks; a full body can survive about three weeks without food). Discomfort grows faster than hunger itself
(hunger + hunger²), so being very hungry is much worse than being a little hungry. Eating only feels good because it lowers hunger: you cannot
eat more once your stomach is full. A parent also feels the change in each of its children's hunger (the empathy
sense), but only as far as it can perceive it: when they are together it sees how hungry the child is; when
apart it carries its last impression, and finds out how the child is doing when it gets back. This feeling is full-strength for young children and fades between ages {indep} and {adult}, so teenagers
gradually have to fend for themselves. Feeding a hungry child makes that discomfort go away, and that is the
only reason to do it. Starving is
the slow, painful end of rising hunger, so the drive to stay alive comes from the same feeling.</p>

<p><b>The brain.</b> Each villager has two value networks that start out random. The
<b>self</b> part senses only the villager's own body and surroundings and learns from its own hunger and cold. The
<b>care</b> part also senses the children and learns from the empathy feeling. Each part estimates how good every
possible action will turn out to feel. Their sum gives a habitual preference. When planning is enabled,
the villager can reconsider the main action by imagining the consequences of several choices in sequence.
Each of the
{n_choices} choices (main action, what to say, what to offer, whether to accept{amount_choice}) has its own outputs, all learned the same
way from the same feelings. Keeping them separate
means that a new worry, such as a hungry child, cannot scramble what the villager already knows about feeding
itself.</p>

<p><b>Learning by doing.</b> A brain learns from memories: "I was at the bushes with an empty bag, I gathered,
and a few hours later my hunger went down." It keeps its recent memories plus a random sample from its whole
life, so early hard-won lessons are not forgotten. A young brain learns fast and an experienced one settles down.
Early in life a villager is curious and tries random things, and the curiosity fades with experience. Distress
brings it back: when a villager is getting very hungry, it becomes increasingly willing to try
something different. Nothing tells it <i>what</i> to try, only that the current way is not working.</p>

<p><b>Learning by watching.</b> Children never inherit a brain: every baby gets a fresh, random one. But while a
child is with a parent (a baby is carried everywhere by its mother), it watches what the parent does in the
parent's situation and nudges its own brain toward doing the same. Once a child starts making its own decisions
(age {walk}), it often simply copies what the parent beside it is doing ("mimicry"), less and less as it grows
up, while its own experience takes over. Watching stops at adulthood ({adult}).</p>

<p><b>What is biology, not choice.</b> Bodies burn energy, faster when working, pregnant or nursing. Babies are
breastfed by their mother, with milk tapering off between 6 months and age {wean}. Toddlers stay in the village until {walk}. Children are smaller and
less skilled. Adults pair up from {fertile}, and a child is conceived only when the couple is healthy and well
fed and their youngest child is at least {spacing}.
People can fall ill or have accidents, and they grow old, lose strength and eventually die. Bushes regrow, and game becomes scarcer when it is
over-hunted.</p>
</div>

<h2>Settings used</h2>
{settings}
</main><div id="tip"></div><script>{js}</script></body></html>
"""
