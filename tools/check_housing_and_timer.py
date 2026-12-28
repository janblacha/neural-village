"""Use real world steps for housing and a controlled clock for the year boundary."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from run_simulation import main, run_years
from village import config as cfg
from village.world import (Village, MAIN, REST, CHOP, QUARRY, BUILD, REPAIR,
                           GO_FOREST, GO_BUSHES, GO_VILLAGE, VILLAGE)


class Housing(unittest.TestCase):
    def setUp(self):
        self.v = Village(cfg, seed=2)

    def turn(self, action=REST):
        v = self.v
        def choices(slots, obs, mask, cur):
            self.assertEqual(slots[0], 0)
            self.assertTrue(mask[0, action])
            ch = np.zeros((len(slots), len(v.branches)), np.int64)
            ch[0, MAIN] = action
            return ch
        with patch.object(v.brains, "choose", choices):
            v.step()

    def test_build(self):
        v = self.v
        self.assertFalse(v.sense()[1][0, [CHOP, QUARRY, BUILD, REPAIR]].any())
        self.turn(GO_FOREST)
        for _ in range(cfg.MATERIAL_CAP):
            self.turn(CHOP)
        self.assertFalse(v.sense()[1][0, [CHOP, QUARRY, BUILD]].any())
        self.turn(GO_VILLAGE)
        self.assertFalse(v.sense()[1][0, BUILD])
        self.turn(GO_BUSHES)
        for _ in range(cfg.MATERIAL_CAP):
            self.turn(QUARRY)
        self.assertFalse(v.sense()[1][0, [QUARRY, BUILD]].any())
        self.turn(GO_VILLAGE)
        self.turn(BUILD)
        self.assertEqual(v.wood[0], cfg.MATERIAL_CAP - cfg.BUILD_WOOD)
        self.assertEqual(v.stone[0], cfg.MATERIAL_CAP - cfg.BUILD_STONE)
        obs, mask, _ = v.sense()
        self.assertFalse(mask[0, [BUILD, REPAIR]].any())
        self.assertEqual(v.house[0], v.house_life)
        np.testing.assert_allclose(obs[0, 19:21], [1, 0])
        self.assertGreater(v.prev_rew[0, 0], 0)
        self.assertEqual(v.people[0]["houses_built"], 1)

    def test_wear_repair_and_collapse(self):
        v = self.v
        v.house[0] = v.house_life - v.repair_life + 1
        self.turn()
        self.assertFalse(v.sense()[1][0, REPAIR])
        v.wood[0], v.stone[0] = cfg.REPAIR_WOOD, cfg.REPAIR_STONE
        self.turn(REPAIR)
        self.assertEqual(v.house[0], v.house_life - 1)
        self.assertEqual(v.wood[0] + v.stone[0], 0)
        self.assertEqual(v.people[0]["repairs"], 1)
        v.house[0] = 1
        self.turn()
        self.assertEqual(v.cold()[0], 1)
        self.assertEqual(v.stats["collapsed"], 1)
        self.assertFalse(v.sense()[1][0, REPAIR])

    def test_energy_and_family(self):
        v = self.v
        v.house[0] = v.house_life
        v.energy[:2], v.stomach[:2] = 20, 0
        self.turn()
        self.assertAlmostEqual(20 - v.energy[1], cfg.BURN_REST * (1 + cfg.COLD_BURN))
        self.assertGreater(v.energy[0], v.energy[1])
        child = v._spawn(0, 0, 0, 1, 1, 1, VILLAGE, 0)
        self.assertEqual(v.cold()[child], v.cold()[0])
        v.age[child] = cfg.ADULT_AGE * v.TPY
        self.assertEqual(v.cold()[child], 1)
        v._kill(0, "illness or accident")
        newborn = v._spawn(0, 0, -1, -1, 1, 1, VILLAGE, 0)
        self.assertEqual(newborn, 0)
        self.assertEqual(v.house[newborn], 0)

    def test_resize_and_save(self):
        v = self.v
        v.wood[0], v.stone[0], v.house[0] = 2, 1, 53
        v._resize(v.N + 16)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "world.sav")
            v.save(path)
            w = Village.load(path, cfg)
        self.assertEqual((w.wood[0], w.stone[0], w.house[0]), (2, 1, 53))
        v._fit()
        v.step()
        w.step()
        np.testing.assert_array_equal(v.house, w.house)
        np.testing.assert_array_equal(v.prev_rew, w.prev_rew)


class Timer(unittest.TestCase):
    def test_resume_uses_saved_phase_without_changing_defaults(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(cfg, "TICKS_PER_YEAR", 16), \
                patch.object(cfg, "BRAIN_PHASE", 8), contextlib.redirect_stdout(io.StringIO()):
            args = ["--years", "1", "--out", folder, "--no-report"]
            main(args + ["--phase", "6"])
            path = Path(folder)
            save = str(path / "world_seed1.sav")
            with self.assertRaisesRegex(ValueError, "saved phase 6"):
                Village.load(save, cfg)
            main(args + ["--resume"])
            data = json.loads((path / "run_seed1.json").read_text(encoding="utf-8"))
            self.assertEqual((data["brain_phase"], data["years"]), (6, 2))
            self.assertTrue((path / "plans_seed1_from16.jsonl.gz").is_file())
            self.assertEqual(cfg.BRAIN_PHASE, 8)
            main(args + ["--seed", "2"])
            new = json.loads((path / "run_seed2.json").read_text(encoding="utf-8"))
            self.assertEqual(new["brain_phase"], 8)

    def test_timed_save_report_and_resume(self):
        # A short calendar keeps this integration check cheap. Simulate the deadline
        # passing inside a year, then resume with a fresh budget and a year cap.
        with tempfile.TemporaryDirectory() as folder, patch.object(cfg, "TICKS_PER_YEAR", 32), \
                contextlib.redirect_stdout(io.StringIO()), patch("run_simulation.time") as clock:
            path = Path(folder)
            args = ["--minutes", "1", "--out", folder]
            clock.monotonic.side_effect = [0, 0, 61, 61, 61]
            main(args)
            saved = Village.load(str(path / "world_seed1.sav"), cfg)
            self.assertEqual(saved.tick, 32)
            self.assertEqual(len(saved.year_log), 1)
            self.assertIn("Time limit reached", (path / "live_seed1.html").read_text(encoding="utf-8"))
            self.assertIn("Shelter and cold", (path / "report_seed1.html").read_text(encoding="utf-8"))
            clock.monotonic.side_effect = [100, 100, 102, 102]
            main(args + ["--resume", "--years", "1"])
            data = json.loads((path / "run_seed1.json").read_text(encoding="utf-8"))
            self.assertEqual(data["years"], 2)
            self.assertEqual(data["year_log"][0], saved.year_log[0])

    def test_year_boundaries(self):
        class World:
            TPY = 3
            tick = 0
            alive = np.array([True])
            year_log = [1]
            def step(self):
                self.tick += 1

        for times, cap, expected in [([60], None, 0), ([0, 60], None, 1),
                                     ([0, 59.99, 83], None, 2), ([0], 1, 1)]:
            v = World()
            with patch("run_simulation.time.monotonic", side_effect=times):
                self.assertEqual(len(list(run_years(v, cap, 60))), expected)
            self.assertEqual(v.tick, v.TPY * expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
