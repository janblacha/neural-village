"""Final-turn capture, checkpoint continuity and identity across slot reuse."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from village import config as cfg
from village.history_view import history_panel
from village.world import EAT, VILLAGE, Village


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.v = Village(cfg, seed=1)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def resume(self):
        path = str(self.folder / "world.sav")
        self.v.save(path)
        self.v = Village.load(path, cfg)
        return self.v

    def test_one_step_after_four_step_save(self):
        with patch.object(cfg, "N_STEP", 4):
            self.v = Village(cfg, seed=1)
            for _ in range(8):
                self.v.step()
        with patch.object(cfg, "N_STEP", 1):
            v = self.resume()
            for _ in range(3):
                slots = np.flatnonzero(v.prev_valid)
                pos = v.brains.r_pos[slots].copy()
                reward, action = v.prev_rew[slots].copy(), v.prev_act[slots].copy()
                v.step()
                np.testing.assert_array_equal(v.brains.r_rew[slots, pos], reward)
                np.testing.assert_array_equal(v.brains.r_act[slots, pos], action)
                np.testing.assert_allclose(v.brains.r_disc[slots, pos], cfg.DISCOUNT)

    def test_rollover_simultaneous_deaths_and_resume(self):
        v = self.v
        for _ in range(244):
            v.step()
        v = self.resume()
        v.stomach[:2], v.energy[:2] = 0, -1
        v.step()
        self.assertEqual(set(v.history.deaths), {0, 1})
        for pid in (0, 1):
            turns = list(v.history.records(v, pid))
            self.assertEqual([r["tick"] for r in turns], list(range(5, 245)))
            self.assertEqual(turns[-1]["tick"], v.people[pid]["died"])
            self.assertAlmostEqual(turns[-1]["bag_after"], v.people[pid]["food_left"][0], places=5)
            self.assertEqual(turns[-1]["hunger_after"], 1)
            for turn in turns:
                self.assertIn(turn["action"], turn["scores"])
                self.assertEqual(turn["best"], max(turn["scores"], key=turn["scores"].get))
                if turn["mode"] == "greedy":
                    self.assertEqual(turn["action"], turn["best"])
                if turn["place"] != "village":
                    self.assertNotIn("eat", turn["scores"])
        self.assertIn("Year 1", history_panel(v))
        v = self.resume()
        self.assertEqual(turns, list(v.history.records(v, 1)))
        raw = json.loads(Path(v.history.write(v, self.folder)).read_text(encoding="utf-8"))
        self.assertEqual(raw["deaths"][1]["turns"], turns)

    def test_reused_slot_and_dependent(self):
        v = self.v
        v.step()
        v._kill(0, "illness or accident")
        before = list(v.history.records(v, 0))
        slot = v._spawn(0, 0, -1, -1, 1, 1, VILLAGE, 0)
        self.assertEqual(slot, 0)
        child = int(v.pid[slot])
        v.energy[slot], v.stomach[slot] = 0, 0
        v.step()
        self.assertEqual(before, list(v.history.records(v, 0)))
        turn, = v.history.records(v, child)
        self.assertEqual(turn["mode"], "dependent")
        self.assertIsNone(turn["action"])
        self.assertEqual(turn["scores"], {})
        self.assertEqual(turn["tick"], 1)

    def test_legacy_save_and_one_turn(self):
        self.v.step()
        del self.v.history
        v = self.resume()
        self.assertEqual(v.history.start_tick, 1)
        v.energy[0], v.stomach[0] = -1, 0
        v.bag[0] = v.bag_berries[0] = 1.5
        v.loc[0] = VILLAGE

        def eat(slots, *args):
            choices = np.zeros((len(slots), len(v.branches)), dtype=int)
            choices[0, 0] = EAT
            return choices

        with patch.object(v.brains, "choose", eat):
            v.step()
        turn, = v.history.records(v, 0)
        self.assertEqual(turn["action"], "eat")
        self.assertEqual(turn["eaten"], 1.5)
        self.assertEqual(turn["bag_after"], 0)
        self.assertEqual(turn["tick"], 1)

    def test_mimic(self):
        v = self.v
        s = v._spawn(1, cfg.WALK_AGE * v.TPY, 0, -1, 1, 1, VILLAGE, 0)
        with patch.object(cfg, "MIMICRY_START", 1.0), patch.object(cfg, "MIMICRY_END", 1.0):
            v.step()
        v._kill(s, "illness or accident")
        turn, = v.history.records(v, int(v.pid[s]))
        self.assertEqual(turn["mode"], "copy")
        self.assertIn(turn["action"], turn["scores"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
