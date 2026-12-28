"""Regression tests for the physical limits of phase 7's private forecasts."""
import tempfile
import unittest
from pathlib import Path

import numpy as np

from check_predictive_brain import force, world
from village.prediction import AGE, ENERGY, FOOD, PLACE, PROTECTED, habit_weight
from village.world import (BUSHES, EAT, FEED, FORAGE, FOREST, GO_BUSHES, GO_VILLAGE,
                           PLANT, PUT, REST, VILLAGE, Village, imagined_mask)


def project(v, obs, option, place=None, delta=1.0, destination=None):
    """Deliberately inject implausible neural estimates, including free food."""
    model = v.brains.model
    n = len(obs)
    if place is None:
        place = obs[:, PLACE].argmax(1)
    dest = place if destination is None else destination
    key = np.zeros(n, int), np.broadcast_to(place, n), np.broadcast_to(option, n)
    model.low[key], model.high[key] = -1, 1
    raw = np.zeros((n, model.d + len(PLACE) + 1), np.float32)
    raw[:, :3] = 1  # bag, reserves and stomach
    raw[:, 0] = delta
    raw[:, 8:14] = 1  # berries, garden, gold, granary
    raw[np.arange(n), model.d + np.asarray(dest)] = 1
    raw[:, -1] = 1
    return model.project(v.cfg, key, obs, raw)


class BudgetTests(unittest.TestCase):
    def test_rest_cannot_invent_a_meal(self):
        v = world(7)
        v.stomach[0] = v.granary[:] = 0
        v.energy[0] = 4
        obs = v.sense()[0][:1]
        original = obs.copy()
        m = v.brains.memory
        for i in range(v.cfg.PLAN_HORIZON):
            step = project(v, obs, REST, delta=0.001045)
            self.assertLess(step[0, ENERGY], obs[0, ENERGY])
            self.assertGreater(step[0, 0], obs[0, 0])
            self.assertGreater(step[0, m.elapsed], obs[0, m.elapsed])
            self.assertFalse(step[0, [FOOD, m.full, 10, 11, 12, 15, 16]].any())
            mask = imagined_mask(v.cfg, m, step, v.branches[0])
            self.assertFalse(mask[0, [EAT, FEED, FORAGE, PLANT, PUT+2, PUT+3]].any())
            obs = step
        np.testing.assert_array_equal(original, v.sense()[0][:1])

    def test_meals_match_real_body_including_growth_and_spoilage(self):
        for age, reserves, stomach, food in [(20, 4, 0, .00627), (20, 1, 0, 4),
                                             (7, 5, .2, 1.4), (30, 24, 1.6, 2)]:
            with self.subTest(age=age, food=food):
                v = world(7)
                v.age[0] = age * v.TPY
                v.energy[0], v.stomach[0] = reserves, stomach
                v.bag[0], v.bag_berries[0] = food, food / 3
                m = v.brains.memory
                obs = v.sense()[0][:1]
                projected = project(v, obs, EAT)
                force(v, EAT)
                real = v.sense()[0][:1]
                fields = [0, FOOD, AGE, ENERGY, 10, m.full, m.elapsed]
                np.testing.assert_allclose(projected[:, fields], real[:, fields], atol=2e-6)

    def test_granary_is_debited_by_type_and_only_when_visible(self):
        v = world(7, MEAT_SPOIL_PER_DAY=0)
        v.granary[:] = .35, .9
        original = v.sense()[0][:1]
        for kind, amount in enumerate(v.granary):
            taken = project(v, original, PUT + 2 + kind)
            self.assertAlmostEqual(taken[0, FOOD] * v.cfg.BAG_CAPACITY, amount, places=5)
            self.assertAlmostEqual(taken[0, 10] * v.cfg.BAG_CAPACITY, amount * kind, places=5)
            self.assertAlmostEqual(taken[0, 15 + kind], 0, places=5)
            stored = project(v, taken, PUT + kind, delta=-1)
            np.testing.assert_allclose(stored[0, [FOOD, 10, 15, 16]],
                                       original[0, [FOOD, 10, 15, 16]], atol=2e-6)
        away = project(v, original, GO_BUSHES, destination=BUSHES)
        self.assertFalse(away[0, 15:17].any())
        v.granary[:] = 1e6  # a remote agent has no access to the true stock
        home = project(v, away, GO_VILLAGE, destination=VILLAGE)
        self.assertFalse(home[0, 15:17].any())

    def test_garden_and_foraging_are_bounded(self):
        v = world(7, GRANARY=False)
        v.ripe[0] = .125
        obs = v.sense()[0][:1]
        harvested = project(v, obs, FORAGE)
        self.assertAlmostEqual(harvested[0, FOOD] * v.cfg.BAG_CAPACITY, .125)
        self.assertEqual(harvested[0, 12], 0)
        planted = project(v, harvested, PLANT)
        self.assertAlmostEqual(planted[0, 11] * v.cfg.GARDEN_PLOT_SIZE, .125)
        self.assertAlmostEqual(planted[0, FOOD], 0)
        self.assertEqual(project(v, planted, REST)[0, 12], 0)
        v.age[0] = 5 * v.TPY
        v.loc[0] = FOREST
        hunter = project(v, v.sense()[0][:1], FORAGE)
        self.assertLessEqual(hunter[0, FOOD], v.size(v.age[0]))
        self.assertEqual(hunter[0, 10], 0)
        v.loc[0] = BUSHES
        gatherer = project(v, v.sense()[0][:1], FORAGE)
        self.assertAlmostEqual(gatherer[0, FOOD] * v.cfg.BAG_CAPACITY, v.cfg.BERRY_YIELD)
        self.assertEqual(gatherer[0, FOOD], gatherer[0, 10])

    def test_feeding_costs_food_and_does_not_fill_parent(self):
        v = world(7)
        v.energy[0], v.stomach[0] = 5, 0
        v.bag[0] = v.bag_berries[0] = 4
        step = project(v, v.sense()[0][:1], FEED, delta=-1)
        self.assertAlmostEqual(step[0, FOOD] * v.cfg.BAG_CAPACITY, 4-v.cfg.FEED_PER_TICK)
        self.assertEqual(step[0, v.brains.memory.full], 0)
        self.assertLess(step[0, ENERGY], 5/v.cfg.ENERGY_MAX)

    def test_legacy_phase_and_resume(self):
        old = world(6)
        self.assertGreater(project(old, old.sense()[0][:1], REST)[0, FOOD], 0)
        v = world(7)
        for _ in range(100):
            v.step()
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "restart.sav")
            v.save(path)
            clone = Village.load(path, v.cfg)
        for _ in range(40):
            v.step()
            clone.step()
        for name in ("energy", "stomach", "bag", "age", "loc", "prev_act"):
            np.testing.assert_array_equal(getattr(v, name), getattr(clone, name))
        np.testing.assert_array_equal(v.brains.intentions.path, clone.brains.intentions.path)
        self.assertGreater(v.stats["planned"], 0)


class LowReserveTests(unittest.TestCase):
    def test_only_usable_fuel_counts(self):
        v = world(8, COLD_BURN=0)
        m = v.brains.memory
        x = v.sense()[0][:4]
        horizon = v.cfg.PLAN_HORIZON * v.cfg.BURN_HUNT
        x[:, ENERGY] = np.array([0, 1, 1.5, 2]) * horizon / v.cfg.ENERGY_MAX
        x[:, m.full] = 0
        x[:, FOOD] = 1
        np.testing.assert_allclose(habit_weight(v.cfg, m, x), [0, 0, .5, 1], atol=1e-6)
        x[1, m.full] = horizon / v.cfg.STOMACH_SIZE
        self.assertAlmostEqual(habit_weight(v.cfg, m, x)[1], 1, places=5)

    def test_protects_recovery_but_not_unsupported_or_satiated_choices(self):
        for bag, reserves, evidence, protect in [(2, .6, True, True), (0, .6, True, False),
                                                  (2, .6, False, False), (2, 8, True, False)]:
            with self.subTest(bag=bag, reserves=reserves, evidence=evidence):
                v = world(8, COLD_BURN=0)
                b = v.brains
                v.energy[0], v.stomach[0] = reserves, 0
                v.bag[0] = v.bag_berries[0] = bag
                b.net.theta[:] = 0
                b.net.unpack(b.net.theta)[-1][0, REST] = 100
                if evidence:
                    b.model.count[0, VILLAGE, [REST, EAT]] = 100
                obs, mask, _ = v.sense()
                choice = b.choose(np.array([0]), obs[:1], mask[:1], np.ones(1))
                self.assertEqual(b.intentions.status[0] == PROTECTED, protect)
                self.assertEqual(b.main_decision[2][0], not protect)
                self.assertTrue(np.isfinite(b.main_decision[0]).all())
                if protect:
                    self.assertEqual(b.planning[0][0], REST)
                    self.assertEqual(choice[0, 0], EAT)
                    b.intentions.executed(np.array([0]), np.array([False]))
                    self.assertEqual(b.intentions.cursor[0], 1)

    def test_full_tank_is_identical_to_phase_seven(self):
        a, b = world(7), world(8)
        for _ in range(84):
            a.step()
            b.step()
            np.testing.assert_array_equal(a.prev_act, b.prev_act)
        np.testing.assert_array_equal(a.brains.net.theta, b.brains.net.theta)
        self.assertEqual(b.stats["low_reserve_searches"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
