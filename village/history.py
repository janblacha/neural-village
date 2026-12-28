"""Rolling records. Recording never calls a brain or touches the world's RNG."""
import gzip
import json
import os
from contextlib import contextmanager

import numpy as np
from .prediction import PATH_FIELDS, PATH_STATUS, CONTINUE, COPIED

MODES = ("dependent", "greedy", "explore", "copy", "scripted", "plan", "intent")


@contextmanager
def plan_archive(v, folder):
    """Stream actual choices and full winning paths without putting an open file in a save."""
    from .world import ACTION_NAMES, PLACE_NAMES, PUT, TAKE
    labels = [ACTION_NAMES[a] + ((" · meat", " · berries")[b] if a in (PUT, TAKE) else "")
              for a, b in v.main_options]
    path = os.path.join(folder, f"plans_seed{v.seed}_from{v.tick}.jsonl.gz")
    with gzip.open(path, "wt", encoding="utf-8", compresslevel=1) as stream:
        header = dict(seed=v.seed, start_tick=v.tick, options=labels, places=PLACE_NAMES,
                      modes=MODES, statuses=PATH_STATUS, forecast=PATH_FIELDS,
                      columns=["tick", "pid", "option", "habit", "mode", "status", "emergency",
                               "path_offset", "destination", "hunger_after", "bag_after", "energy_after",
                               "stomach_after", "cold_after", "eaten", "forecast"])
        print(json.dumps(header), file=stream)
        def append():
            row = v.history.ring[(v.tick-1) % v.history.window]
            for r in row[(row["tick"] == v.tick-1) & (row["mode"] > 0) & (row["pid"] >= 0)]:
                # Only fresh searches emit a full path. Subsequent choices reference its tick.
                length = r["path_length"] if r["plan_depth"] else 0
                forecast = r["path"][:length].astype(float).round(6).tolist() if length else []
                data = [v.tick-1, int(r["pid"]), int(r["choice"][0]), int(r["habit"]), int(r["mode"]),
                        int(r["status"]), bool(r["emergency"]), int(r["path_offset"]), int(r["destination"]),
                        *[round(float(r[k]), 6) for k in ("hunger_after", "bag_after", "energy_after",
                                                         "stomach_after", "cold_after", "eaten")], forecast]
                stream.write(json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n")
        yield append


class DeathHistory:
    def __init__(self, v):
        self.start_tick = v.tick
        self.ticks_per_day = v.cfg.TICKS_PER_DAY
        self.window = v.cfg.HISTORY_DAYS * self.ticks_per_day
        self.deaths = {}
        n = v.branches[0]
        self.fields = ("hunger cold energy stomach bag berries ripe granary gold house "
                       "bag_after_trade eaten given received milk hunger_after cold_after "
                       "energy_after stomach_after bag_after").split()
        dtype = [("pid", "i8"), ("tick", "i8"), ("place", "i1"), ("destination", "i1"),
                 ("wood", "i4"), ("stone", "i4"), ("choice", "i4", len(v.branches)),
                 ("mode", "i1"), ("best", "i4"), ("allowed", "?", n), ("scores", "f4", n),
                 ("habit", "i4"), ("plan_depth", "i4"), ("confidence", "f4"),
                 ("status", "i1"), ("emergency", "?"), ("path_offset", "i4"), ("path_length", "i4"),
                 ("path", "f4", (v.cfg.PLAN_HORIZON, len(PATH_FIELDS)))]
        # Match by permanent ID even if the village shrinks or a newborn reuses a slot.
        self.ring = np.zeros((self.window, v.cfg.MAX_POP), dtype=dtype + [(k, "f4") for k in self.fields])
        self.ring["pid"].fill(-1)

    def begin(self, v, info, actors, ch, mask, copied):
        row = self.ring[v.tick % self.window, :v.N]
        row["pid"] = np.where(v.alive, v.pid, -1)
        row["tick"] = v.tick
        row["place"] = v.loc
        row["hunger"], row["cold"] = info["h"], info["cold"]
        row["energy"], row["stomach"] = v.energy, v.stomach
        row["bag"], row["berries"] = v.bag, v.bag_berries
        row["ripe"], row["granary"] = v.ripe, v.granary.sum()
        row["gold"], row["wood"], row["stone"] = v.gold, v.wood, v.stone
        row["house"] = v.house / v.house_life
        for field in ("eaten", "given", "received", "milk"):
            row[field] = 0
        row["choice"] = ch
        row["mode"] = 0  # too young to choose
        row["mode"][actors] = 4  # forced choice in scripted checks
        row["best"] = -1
        row["habit"] = -1
        row["plan_depth"] = 0
        row["confidence"] = 0
        row["status"] = row["path_offset"] = row["path_length"] = 0
        row["emergency"] = False
        row["allowed"] = False
        row["allowed"][actors] = mask[actors, :v.branches[0]]
        row["scores"] = 0
        if v.brains.main_decision is not None:
            scores, best, explored = v.brains.main_decision
            row["scores"][actors] = scores
            row["best"][actors] = best
            row["mode"][actors] = np.where(explored, 2, 1)
            row["habit"][actors] = best
            if v.brains.planning is not None:
                habit, depth, confidence = v.brains.planning
                row["habit"][actors] = habit
                row["plan_depth"][actors] = depth
                row["confidence"][actors] = confidence
                row["mode"][actors[(depth > 0) & (habit != best) & ~explored]] = 5
                book = v.brains.intentions
                row["emergency"][actors] = book.emergency[actors]
                row["status"][actors] = book.status[actors]
                follow = book.status[actors] == CONTINUE
                row["mode"][actors[follow]] = 6
                row["status"][actors[copied[actors] & (follow | book.fresh[actors])]] = COPIED
                selected = actors[follow | book.fresh[actors]]
                row["path"][selected] = book.path[selected]
                row["path_length"][selected] = book.length[selected]
                row["path_offset"][selected] = book.cursor[selected]
        row["mode"][copied] = 3
        return row

    @staticmethod
    def finish(v, row, hunger, cold):
        row["destination"] = v.loc
        row["hunger_after"], row["cold_after"] = hunger, cold
        row["stomach_after"], row["energy_after"], row["bag_after"] = v.stomach, v.energy, v.bag

    def freeze(self, v, slot):
        pid = int(v.pid[slot])
        records = self.ring[:, slot]
        own = records[records["pid"] == pid]
        self.deaths[pid] = own[np.argsort(own["tick"])]

    def records(self, v, pid):
        """Expand one frozen history. Scores include planning when it ran."""
        from .world import (ACTION_NAMES, AUDIENCES, FORAGE, PLACE_NAMES, PUT, TAKE,
                            VILLAGE, BUSHES, FOREST, describe_offer)
        labels = [ACTION_NAMES[a] + ((" · meat", " · berries")[b] if a in (PUT, TAKE) else "")
                  for a, b in v.main_options]
        for r in self.deaths[pid]:
            t, loc = int(r["tick"]), int(r["place"])
            labels[FORAGE] = {VILLAGE: "harvest", BUSHES: "gather berries", FOREST: "hunt"}.get(loc, "forage")
            main, sound, offer, accept, amount = r["choice"]
            best = r["best"]
            turn = {key: round(float(r[key]), 6) for key in self.fields}
            turn.update(tick=t, year=t // v.TPY + 1, day=t % v.TPY // self.ticks_per_day + 1,
                        turn=t % self.ticks_per_day + 1, place=PLACE_NAMES[loc],
                        destination=PLACE_NAMES[r["destination"]], wood=int(r["wood"]), stone=int(r["stone"]),
                        mode=MODES[r["mode"]], action=labels[main] if r["mode"] else None,
                        emergency=bool(r["emergency"]), intention=PATH_STATUS[r["status"]],
                        path_offset=int(r["path_offset"]),
                        best=labels[best] if best >= 0 else None,
                        habit=labels[r["habit"]] if r["habit"] >= 0 else None,
                        plan_depth=int(r["plan_depth"]),
                        confidence=float(r["confidence"]) if r["plan_depth"] else None,
                        scores={labels[j]: float(r["scores"][j]) if best >= 0 else None
                                for j in np.flatnonzero(r["allowed"])})
            if r["path_length"]:
                turn["forecast"] = []
                for step in r["path"][r["path_offset"]:r["path_length"]]:
                    s = dict(zip(PATH_FIELDS, step.astype(float).round(6).tolist()))
                    s["option"] = int(s["option"])
                    s["action"] = labels[s["option"]]
                    if s["option"] == FORAGE:
                        s["action"] = {VILLAGE: "harvest", BUSHES: "gather berries",
                                       FOREST: "hunt"}.get(s["from_place"], "forage")
                    for field in ("from_place", "destination"):
                        s[field] = PLACE_NAMES[int(s[field])]
                    turn["forecast"].append(s)
            if r["mode"]:
                if sound:
                    syllable, audience = divmod(int(sound) - 1, len(AUDIENCES))
                    turn["sound"] = v.cfg.SOUND_NAMES[syllable] + " · " + AUDIENCES[audience]
                if offer:
                    turn["offer"] = describe_offer(v.offers[offer])
                turn["accept"] = bool(accept)
                if v.act_kind[main] in (PUT, TAKE):
                    limit = v.granary_amounts[amount]
                    turn["amount"] = float(limit) if np.isfinite(limit) else "all"
            yield turn

    def write(self, v, folder):
        path = os.path.join(folder, f"death_history_seed{v.seed}.json")
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            header = dict(seed=v.seed, recording_start_tick=self.start_tick, ticks_per_day=self.ticks_per_day,
                          ticks_per_year=v.TPY, window_ticks=self.window)
            f.write(json.dumps(header)[:-1] + ', "deaths": [\n')
            for index, pid in enumerate(self.deaths):
                p = v.people[pid]
                if index:
                    f.write(",\n")
                json.dump(dict(pid=pid, name=p["name"], cause=p["cause"], age=p["age_at_death"],
                               death_tick=p["died"], turns=list(self.records(v, pid))),
                          f, ensure_ascii=False, allow_nan=False)
            f.write("\n]}\n")
        os.replace(path + ".tmp", path)
        return path
