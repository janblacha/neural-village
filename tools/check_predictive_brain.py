"""Deterministic checks for memory, personal predictions, search and reporting."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from village import config
from village.prediction import TRACE, drive, plan, summary
from village.world import (Village, VILLAGE, BUSHES, REST, GO_BUSHES, GO_VILLAGE,
                           FORAGE, EAT, imagined_mask)


def world(phase=5, **changes):
    settings = {k: v for k, v in vars(config).items() if k.isupper()}
    settings.update(BRAIN_PHASE=phase, MAX_POP=16, START_COUPLES=2, MEMORY_RECENT=128,
                    MEMORY_LIFELONG=128, WATCH_MEMORY_SIZE=128)
    settings.update(changes)
    return Village(SimpleNamespace(**settings), seed=21)


def force(v, action):
    def choose(slots, obs, allowed, curiosity):
        assert allowed[0, action]
        a = np.zeros((len(slots), 5), int)
        a[0, 0] = action
        return a
    with patch.object(v.brains, "choose", choose):
        v.step()


class PredictionTests(unittest.TestCase):
    def test_matched_phases_and_watch_only_model(self):
        base, memory, model = world(0), world(1), world(2)
        self.assertIsNone(base.brains.memory)
        self.assertIsNone(memory.brains.model)
        self.assertEqual(base.people, model.people)
        self.assertEqual(base.rng.bit_generator.state, model.rng.bit_generator.state)
        for a, b in zip(base.brains.net.unpack(base.brains.net.theta),
                        model.brains.net.unpack(model.brains.net.theta)):
            np.testing.assert_array_equal(a, b[:, :a.shape[1]])
        for _ in range(90):
            memory.step()
            model.step()
        np.testing.assert_array_equal(memory.brains.net.theta, model.brains.net.theta)
        self.assertGreater(model.brains.model.count.sum(), 0)
        self.assertEqual(model.stats["planned"], 0)
        self.assertEqual(model.stats["forecasts"][2, 0], 89*4)

    def test_eight_turns_intake_and_trip_accounting(self):
        v = world()
        m = v.brains.memory
        v.stomach[0] = 0
        start = v.energy[0]
        for a in [GO_BUSHES, FORAGE, GO_VILLAGE]:
            force(v, a)
        self.assertEqual(v.stats["food_trips"], 1)
        self.assertAlmostEqual(v.stats["trip_gain"], v.energy[0] + v.bag[0] - start)
        force(v, EAT)
        o = v.sense()[0][0]
        self.assertEqual(o[m.elapsed], 0)
        recent = o[m.history:].reshape(-1, len(TRACE))
        self.assertEqual(len(recent), 8)
        np.testing.assert_array_equal(recent[:4, :5], m.actions[[EAT, GO_VILLAGE, FORAGE, GO_BUSHES]])
        np.testing.assert_array_equal(recent[:4, 5:7], m.places[[VILLAGE, BUSHES, BUSHES, VILLAGE]])
        self.assertLess(recent[0, 8], 0)
        self.assertGreater(recent[0, 9], 0)
        self.assertLess(recent[1, 7], 0)
        self.assertGreater(recent[2, 8], 0)
        for _ in range(8):
            force(v, REST)
        np.testing.assert_array_equal(m.recent[0, 1:].reshape(8, -1)[:, :5], m.actions[[REST]*8])
        self.assertAlmostEqual(m.recent[0, 0], 1/8)
        for a in [GO_BUSHES, GO_VILLAGE]*3:
            force(v, a)
        self.assertEqual(v.stats["loop_turns"], 3)

    def test_privacy_and_slot_reuse(self):
        v = world()
        b, m = v.brains, v.brains.memory
        for _ in range(6):
            force(v, REST)
        self.assertTrue(b.model.count[0].any())
        self.assertFalse(b.self_mask[[6, 7, m.care, m.here]].any())
        before = b.model.head[0].copy()
        obs, mask, _ = v.sense()
        b.watch(np.array([1]), obs[:1], v.prev_act[:1], mask[:1])
        self.assertFalse(b.d_obs[1, 0, m.elapsed:].any())
        v._kill(0, "illness or accident")
        self.assertEqual(v._spawn(0, 0, -1, -1, 1, 1, VILLAGE, 0), 0)
        self.assertFalse(m.recent[0].any())
        self.assertFalse(b.model.count[0].any())
        self.assertFalse(b.model.error[0].any())
        self.assertFalse(np.array_equal(before, b.model.head[0]))
        self.assertTrue(b.model.count[1].any())

    def test_legal_masks_and_forecast_isolation(self):
        v = world()
        for _ in range(32):
            v.step()
            o, mask, _ = v.sense()
            n = v.branches[0]
            imagined = imagined_mask(v.cfg, v.brains.memory, o, n)
            np.testing.assert_array_equal(imagined[v.alive], mask[v.alive, :n])
        b = v.brains
        old = b.model.head[1:].copy()
        inputs = v.prev_obs[:1]
        act = v.prev_act[:1, 0]
        b.model.learn(v.cfg, np.array([0]), inputs, act, o[:1], v.stats)
        np.testing.assert_array_equal(old, b.model.head[1:])

    def test_learned_sequence_confidence_and_selection(self):
        # With neutral Q, only looking through all four real lessons connects
        # walking to relief. The planner is never given a route or an action bonus.
        v = world(5, PLAN_WEIGHT=1, PLAN_HORIZON=4, COLD_BURN=0)
        v.energy[0], v.stomach[0] = 12, 0
        b, cfg = v.brains, v.cfg
        brain = np.array([0])
        b.net.theta[:] = 0
        o, mask, _ = v.sense()
        start, allowed = o[:1].copy(), mask[:1, :b.branches[0]]
        def think():
            scores = np.zeros(allowed.shape, np.float32)
            result = plan(b, brain, start, allowed, scores, np.array([False]))
            return scores[0, GO_BUSHES], result[1][0]
        self.assertEqual(think(), (0, 0))
        for action in [GO_BUSHES, FORAGE, GO_VILLAGE, EAT]:
            old = v.sense()[0][:1]
            force(v, action)
            nxt = v.sense()[0][:1]
            for _ in range(80):
                b.model.learn(cfg, brain, old, np.array([action]), nxt, v.stats)
        b.experience[0] = cfg.PLAN_INTERVAL
        old_rng = v.rng.bit_generator.state
        before = b.model.count.copy()
        value, depth = think()
        self.assertEqual(depth, 4)
        self.assertGreater(value, 0)
        self.assertEqual(old_rng, v.rng.bit_generator.state)
        np.testing.assert_array_equal(before, b.model.count)
        cfg.PLAN_HORIZON = 3
        self.assertLess(think()[0], 0)
        cfg.PLAN_HORIZON = 4
        b.model.error[0, VILLAGE, GO_BUSHES] = 10
        self.assertLess(think()[0], value / 10)
        b.experience[0] += 1
        self.assertEqual(think(), (0, 0))
        b.phase = 3
        self.assertGreater(think()[0], value)
        b.phase = 4
        b.model.error[0, VILLAGE, GO_BUSHES] = 0
        b.choose(brain, start, mask[:1], np.ones(1))
        self.assertEqual(b.planning[1][0], 0)

    def test_care_and_cold_in_imagined_drive(self):
        v = world()
        m = v.brains.memory
        o = v.sense()[0][:1]
        old = drive(v.cfg, m, o)
        o[:, m.care] += .4
        o[:, 20] -= .5
        np.testing.assert_allclose(drive(v.cfg, m, o) - old,
                                   v.cfg.EMPATHY*.4 - v.cfg.COLD_DISCOMFORT*.5, atol=1e-6)

    def test_resume_and_history(self):
        v = world(TICKS_PER_YEAR=192)
        for _ in range(152):
            v.step()
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "check.sav")
            v.save(path)
            w = Village.load(path, v.cfg)
            with self.assertRaises(ValueError):
                Village.load(path, world(1).cfg)
        for _ in range(40):
            v.step()
            w.step()
        self.assertEqual(v.year_log, w.year_log)
        for name in ("head", "hidden", "count", "error"):
            np.testing.assert_array_equal(getattr(v.brains.model, name), getattr(w.brains.model, name))
        metrics = summary(v.year_log, v.TPY)
        self.assertGreater(metrics["planned"], 0)
        self.assertLess(metrics["planned"], metrics["decisions"])
        self.assertLessEqual(metrics["changed"], metrics["planned"])
        self.assertLessEqual(metrics["average_depth"], v.cfg.PLAN_HORIZON)
        json.dumps(metrics, allow_nan=False)
        for s in np.flatnonzero(v.alive):
            v._kill(s, "illness or accident")
        turns = [t for pid in v.history.deaths for t in v.history.records(v, pid)]
        self.assertEqual(sum(t["mode"] == "plan" for t in turns), metrics["changed"])
        for t in turns:
            if t["mode"] == "plan":
                self.assertNotEqual(t["action"], t["habit"])
                self.assertEqual(t["action"], t["best"])
                self.assertGreater(t["confidence"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
