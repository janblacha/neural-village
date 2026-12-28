"""The simulation owns the world. The Panda3D window only sees finished turns."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Condition
from time import monotonic

import numpy as np

from .. import fast
from ..history import MODES
from ..world import ACTION_NAMES, FORAGE, MAIN, PUT, TAKE


@dataclass(frozen=True)
class Person:
    pid: int
    name: str
    age: float
    place: int
    action: str
    mode: str
    hunger: float
    cold: float
    food: float
    gold: float
    house: float
    wood: int
    stone: int


@dataclass(frozen=True)
class Frame:
    tick: int
    people: tuple[Person, ...]
    granary: float
    berries: float
    game: float
    crop: float


def snapshot(v):
    hunger, cold = v.hunger(), v.cold()
    people = []
    last = v.history.ring[(v.tick - 1) % v.history.window]
    for i in np.flatnonzero(v.alive):
        pid = int(v.pid[i])
        row = last[i]
        action, mode = "Settling in", ""
        if v.tick and row["pid"] == pid and row["tick"] == v.tick - 1 and row["mode"]:
            kind, food = v.main_options[row["choice"][MAIN]]
            action = ACTION_NAMES[kind].capitalize()
            if kind == FORAGE:
                action = ("Harvest crops", "Gather berries", "Hunt")[row["place"]]
            elif kind in (PUT, TAKE):
                action = ("Store " if kind == PUT else "Take ") + ("meat", "berries")[food]
            mode = MODES[row["mode"]]
        elif v.age[i] < v.cfg.WALK_AGE * v.TPY:
            action = "Dependent child"
        people.append(Person(pid, v.people[pid]["name"], v.age[i] / v.TPY, int(v.loc[i]),
                             action, mode, hunger[i], cold[i], v.bag[i], v.gold[i],
                             v.house[i] / v.house_life, int(v.wood[i]), int(v.stone[i])))
    return Frame(v.tick, tuple(people), v.granary.sum(), v.berries, v.game, v.ripe[v.alive].sum())


class Playback:
    """One replaceable frame, even when running hundreds of ticks per second."""
    def __init__(self, v):
        self.frame = snapshot(v)
        self.changed = Condition()
        self.paused = self.stopping = self.saving = False
        self.speed = 1  # 0 = as fast as possible
        self.steps = 0
        self.last_turn = self.last_frame = monotonic()

    def control(self, command):
        with self.changed:
            if self.stopping or self.saving:
                return
            if command == "finish":
                self.stopping = True
            elif command == "pause":
                self.paused = not self.paused
                self.steps = 0
            elif command == "step":
                self.paused = True
                self.steps += 1
            else:
                self.speed = command
                self.paused = False
                self.steps = 0
            self.changed.notify_all()

    def wait_for_turn(self, deadline):
        with self.changed:
            while not self.stopping:
                now = monotonic()
                if deadline is not None and now >= deadline:
                    self.stopping = True
                    break
                if self.steps:
                    self.steps -= 1
                    break
                if not self.paused:
                    if not self.speed:
                        break
                    delay = self.last_turn + 1 / self.speed - now
                    if delay <= 0:
                        break
                else:
                    delay = None
                if deadline is not None:
                    delay = min(delay or float("inf"), deadline - now)
                self.changed.wait(delay)
            self.last_turn = monotonic()

    def publish(self, v, force=False):
        now = monotonic()
        if force or self.paused or now - self.last_frame >= 1 / 24:
            self.frame = snapshot(v)
            self.last_frame = now


def watch(v, simulate, *, menu=False):
    from .window import Window
    view = Playback(v)
    window = Window(v.cfg, v.seed, view)

    def run():
        if fast.AVAILABLE:
            # Numba's thread count is local to the thread calling the compiled code.
            fast.numba.set_num_threads(fast._threads())
        view.last_turn = monotonic()
        simulate(view)

    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            while not menu or window.start_menu():
                worker = pool.submit(run)
                again = window.run(worker, allow_continue=menu)
                view.control("finish")
                worker.result()
                if not again:
                    break
                # Only reset after the save, report and archive are complete.
                view.stopping = view.saving = view.paused = False
                view.steps = 0
        finally:
            view.control("finish")
            window.close()
