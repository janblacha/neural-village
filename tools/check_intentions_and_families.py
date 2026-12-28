"""Use real transitions to exercise continued plans, memory, estates and guardians."""
import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from check_predictive_brain import world, force
from village.history import plan_archive
from village.history_view import history_panel
from village.prediction import NEW, CONTINUE, ILLEGAL, MISMATCH, REVALUED, COPIED, EXPLORE
from village.world import Village, REST, GO_VILLAGE, GO_BUSHES, EAT, FEED, BUSHES, VILLAGE


class IntentTests(unittest.TestCase):
    def trained(self):
        v = world(6, PLAN_HORIZON=2, PLAN_WEIGHT=1, COLD_BURN=0)
        b, c = v.brains, v.cfg
        b.net.theta[:] = 0
        v.loc[0], v.energy[0], v.bag[0], v.bag_berries[0], v.stomach[0] = BUSHES, 12, 1, 1, 0
        before, mask, _ = v.sense()
        slots = np.array([0])
        for a in (GO_VILLAGE, EAT):
            obs = v.sense()[0][:1]
            force(v, a)
            nxt = v.sense()[0][:1]
            for _ in range(60):
                b.model.learn(c, slots, obs, np.array([a]), nxt, v.stats)
        b.experience[0] = 8
        chosen = b.choose(slots, before[:1], mask[:1], np.zeros(1))
        book = b.intentions
        self.assertEqual(chosen[0, 0], GO_VILLAGE)
        self.assertEqual(book.status[0], NEW)
        np.testing.assert_array_equal(book.path[0, :, 0], [GO_VILLAGE, EAT])
        self.assertLess(book.path[0, 1, 3], book.path[0, 0, 3])
        book.executed(slots, np.array([False]))
        b.experience[0] += 1
        return v, obs, slots

    def test_return_then_eat_and_cancel(self):
        for case in (CONTINUE, ILLEGAL, MISMATCH, REVALUED, EXPLORE):
            v, actual, slots = self.trained()
            b = v.brains
            mask = v.sense()[1][:1]
            mask[0, EAT] = case != ILLEGAL
            if case == MISMATCH:
                actual[0, 4] = 1
            if case == REVALUED:
                b.net.unpack(b.net.theta)[-1][0, REST] = 100
            choice = b.choose(slots, actual, mask, np.array([case == EXPLORE]))
            self.assertEqual(b.intentions.status[0], case)
            if case == CONTINUE:
                self.assertEqual(b.main_decision[1][0], REST)
                self.assertEqual(choice[0, 0], EAT)
                b.intentions.executed(slots, np.array([True]))
                self.assertEqual(b.intentions.status[0], COPIED)
                self.assertEqual(b.intentions.length[0], 0)
            elif case != EXPLORE:
                self.assertEqual(choice[0, 0], REST)

    def test_emergency_ignores_interval_even_on_exploration(self):
        v, obs, slots = self.trained()
        obs[:, 0] = .75
        mask = v.sense()[1][:1]
        mask[0, EAT] = True
        for n in range(9, 13):
            v.brains.experience[0] = n
            v.brains.choose(slots, obs, mask, np.array([n == 11]))
            self.assertTrue(v.brains.intentions.emergency[0])
            self.assertGreater(v.brains.planning[1][0], 0)

    def test_significant_memory_outlives_recent_and_replays_unchanged(self):
        v = world(6, SALIENT_CAPACITY=12, MEMORY_RECENT=4)
        b = v.brains
        slots = np.arange(4)
        obs, mask, _ = v.sense()
        act = np.zeros((4, 5), int)
        reward = np.zeros((4, 2), np.float32)
        for i in range(30):
            obs[0, 0] = .85
            reward[1, 0] = -1
            reward[2, 1] = 2
            b.model.surprise[3] = 1
            b.remember(slots, obs[:4], act, reward, obs[:4], mask[:4], np.full(4, .98))
        np.testing.assert_array_equal(b.significant[:4], np.eye(4)*30)
        reward[:] = obs[0, 0] = b.model.surprise[3] = 0
        for _ in range(5):
            b.remember(slots, obs[:4], act, reward, obs[:4], mask[:4], np.full(4, .98))
        indices = np.zeros((4, 32), int)
        b._replay_significant(slots, indices, np.ones(4))
        idx = indices[:, -4]
        self.assertTrue((idx >= b.CR+b.CL).all())
        self.assertGreater(b.r_obs[0, idx[0], 0], .8)
        self.assertEqual(b.r_rew[1, idx[1], 0], -1)
        self.assertEqual(b.r_rew[2, idx[2], 1], 2)
        b.new_brain(0)
        self.assertFalse(b.significant[0].any())
        self.assertEqual(b.replayed[0], 0)

    def test_archive_matches_checkpoint_and_history(self):
        v = world(6, TICKS_PER_YEAR=192)
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder)/"w.sav")
            with plan_archive(v, folder) as record:
                for i in range(192):
                    v.step()
                    record()
                    if i == 150:
                        v.save(path)
                        resumed = Village.load(path, v.cfg)
                    elif i > 150:
                        resumed.step()
            self.assertEqual(v.year_log, resumed.year_log)
            np.testing.assert_array_equal(v.brains.intentions.path, resumed.brains.intentions.path)
            archive = next(Path(folder).glob("*.jsonl.gz"))
            with gzip.open(archive, "rt", encoding="utf8") as f:
                header = json.loads(next(f))
                rows = [dict(zip(header["columns"], json.loads(line))) for line in f]
            self.assertEqual(len(rows), v.year_log[0]["thinking"]["decisions"])
            by_key = {(r["pid"], r["tick"]):r for r in rows}
            paths = [r for r in rows if r["status"] == CONTINUE]
            self.assertGreater(len(paths), 0)
            for r in paths:
                k = r["path_offset"]
                origin = by_key[r["pid"], r["tick"]-k]
                self.assertEqual(origin["forecast"][k][0], r["option"])
            for s in np.flatnonzero(v.alive):
                v._kill(s, "test")
            html = history_panel(v)
            self.assertIn("Predicted hunger", html)
            self.assertIn('"forecast"', html)


class HouseholdTests(unittest.TestCase):
    def test_simultaneous_deaths_guardian_feeding_and_reassignment(self):
        v = world(6)
        kid = v._spawn(0, v.TPY*3, 0, 1, 1, 1, VILLAGE, 0)
        sibling = v._spawn(0, v.TPY*18, 0, 1, 1, 1, VILLAGE, 0)
        v.energy[:2], v.stomach[:2], v.stomach[kid] = 0, 0, 0
        v.gold[:2] = [3, 7]
        force(v, REST)
        self.assertEqual(v.guardian[kid], sibling)
        self.assertEqual(v.gold.sum(), 10)
        self.assertTrue(v.dependents()[sibling, kid] and v.family()[kid, sibling])
        v.house[sibling] = v.house_life
        self.assertEqual(v.cold()[kid], 0)
        v.bag[sibling] = v.bag_berries[sibling] = 1
        def choices(slots, obs, mask, cur):
            ch = np.zeros((len(slots), 5), int)
            self.assertTrue(mask[slots == sibling, FEED].all())
            ch[slots == sibling, 0] = FEED
            return ch
        with patch.object(v.brains, "choose", choices):
            v.step()
        self.assertGreater(v.stats["ward_meals"], 0)
        self.assertGreater(v.stomach[kid], 0)
        v._kill(sibling, "test")
        self.assertIn(v.guardian[kid], [2,3])
        self.assertEqual(len(v.people[v.pid[kid]]["guardians"]), 2)
        v.age[kid] = v.TPY*v.cfg.ADULT_AGE - 1
        force(v, REST)
        self.assertEqual(v.guardian[kid], -1)

    def test_estate_respects_limits_and_dates(self):
        v = world(6)
        v.partner[:2] = [1,0]
        v.house[0], v.gold[0], v.wood[0], v.wood[1] = 55, 5, 3, 3
        v.bag[:2], v.bag_berries[:2] = [3,5], [2,5]
        v.growing[0, 7], v.ripe[0] = 1, 4
        before = v.granary.copy()
        v._kill(0, "test")
        self.assertEqual((v.gold[1],v.wood[1],v.house[1],v.ripe[1],v.growing[1,7]),(5,4,55,4,1))
        self.assertEqual((v.bag[1],v.bag_berries[1]),(6,5))
        np.testing.assert_allclose(v.granary-before,[0,2])
        self.assertEqual(v.people[0]["food_left"][:2], [3,4])
        self.assertEqual(v.house[0]+v.bag[0]+v.gold[0],0)

    def test_posthumous_identity_with_reused_slot(self):
        v = world(6)
        v.preg[0], v.preg_father[0], v.preg_father_pid[0] = 1, 1, 1
        v._kill(1, "test")
        self.assertEqual(v._spawn(0, 0, -1, -1, 0, 1, VILLAGE, 0), 1)
        v._births()
        self.assertEqual(v.people[-1]["father"], 1)
        self.assertIn(v.people[-1]["pid"], v.people[1]["children"])
        self.assertEqual(v.father[np.flatnonzero(v.pid==v.people[-1]["pid"])[0]], -1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
