"""
A small live progress page for a running simulation.

run_simulation.py rewrites it once per simulated year. While the run is going the page
reloads itself every few seconds, so it can be left open in a browser to follow along.
"""
import html
import os
import time

from . import VERSION
from .report import CSS, JS, fmt_num, line_chart, pct, tile

E = html.escape
REFRESH_SECONDS = 5

EXTRA_CSS = """
.bar{height:12px;border-radius:6px;background:var(--grid);overflow:hidden;margin:10px 0 6px}
.bar>div{height:100%;background:var(--s1);border-radius:6px}
.status{color:var(--ink2);margin:0 0 18px}
"""


def row_from_year_log(y):
    """One row of the page from an entry of Village.year_log."""
    return dict(year=y["year"], alive=y["alive_now"], children=y["children"], born=y["births"],
                grew=y["came_of_age"], starved=y["starved_child"] + y["starved_adult"],
                natural=y["old_age"], hunger=y["adult_hunger"], trades=y.get("trades", 0),
                granary=sum(y.get("granary_now", [0])), gold=y.get("gold_mined", 0.0),
                houses=y["houses"], repairs=y["repairs"], built=y["houses_built"],
                cold=y["cold"], sheltered=y["sheltered"])


def _minutes(s):
    m = s / 60
    return f"{m:.0f} min" if m >= 1 else "under a minute"


def write_live_page(path, seed, years_total, rows, elapsed_s=0.0, left_s=None, finished=False,
                    report_name=None, note="", budget=None):
    """rows: list of dicts made by row_from_year_log (or the same keys), oldest year first."""
    year = rows[-1]["year"] if rows else 0
    last = rows[-1] if rows else None
    total = lambda k: sum(r[k] for r in rows)
    done = min(year / years_total, 1.0) if years_total else 0.0
    target = f"{years_total} years" if years_total else "No time limit"
    if budget is not None:
        done = max(done, min(1.0, elapsed_s / budget)) if budget > 0 else 1.0
        target = f"{budget / 60:g} min limit · finishes the current year"

    if finished:
        done = 1.0
        status = f"Finished after {year} years. Ran for {_minutes(elapsed_s)}."
        if report_name:
            status += f" <a href='{E(report_name)}'>Open the full report</a>."
    else:
        status = f"Running · page updated {time.strftime('%H:%M:%S')} · {_minutes(elapsed_s)} so far"
        if left_s is not None and rows:
            status += f", about {_minutes(left_s)} left"
        status += f" · refreshes every {REFRESH_SECONDS} seconds"
    if note:
        status += " " + E(note)

    tiles = "".join([
        tile("Year", f"{year} of {years_total}" if years_total else str(year)),
        tile("Houses standing", fmt_num(last["houses"]) if last else "0"),
        tile("Built so far", fmt_num(total("built")), f'{total("repairs"):,} repairs'),
        tile("Sheltered", pct(last["sheltered"]) if last else "–", "share of time, last year"),
        tile("Cold", pct(last["cold"]) if last else "–", "average, last year"),
        tile("Alive now", fmt_num(last["alive"]) if last else "8", f"{last['children']:.0f} of them children" if last else "the founders"),
        tile("Born so far", fmt_num(total("born")) if rows else "0"),
        tile("Grew up so far", fmt_num(total("grew")) if rows else "0", "reached adulthood"),
        tile("Starved so far", fmt_num(total("starved")) if rows else "0"),
        tile("Died of illness or old age", fmt_num(total("natural")) if rows else "0"),
        tile("Adult hunger", pct(last["hunger"]) if last else "–", "average, last year"),
        tile("Trades so far", fmt_num(sum(r.get("trades", 0) for r in rows)) if rows else "0"),
        tile("In the granary now", fmt_num(last.get("granary", 0)) if last else "–", "meals"),
        tile("Gold mined so far", fmt_num(sum(r.get("gold", 0) for r in rows)) if rows else "0"),
    ])

    chart = ""
    if len(rows) >= 2:
        xs = [r["year"] for r in rows]
        chart = line_chart("People alive", "Number of villagers alive at the end of each year.",
                           xs, [("Alive", [r["alive"] for r in rows])])

    refresh = "" if finished else f"<meta http-equiv='refresh' content='{REFRESH_SECONDS}'>"
    progress = (f'<div class="bar"><div style="width:{100 * done:.1f}%"></div></div>'
                if years_total or budget is not None or finished else "")
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
{refresh}<title>{'Finished' if finished else f'Year {year}'} – village seed {seed}</title>
<style>{CSS}{EXTRA_CSS}</style></head>
<body><main>
<h1>Village v{E(VERSION)} · live</h1>
<p class="meta">World {seed} · {target}</p>
{progress}
<p class="status">{status}</p>
<div class="tiles">{tiles}</div>
{chart}
</main><div id="tip"></div><script>{JS}</script></body></html>
"""
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(page)
        os.replace(tmp, path)
    except OSError:
        pass   # the page is only a convenience: never let it stop the simulation
