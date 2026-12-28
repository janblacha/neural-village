"""Check matching, extinction handling and denominators in saved-run comparisons."""
import json
import tempfile
import unittest
from pathlib import Path

from compare_survival import compare, read_runs, timeline
from survival_view import report


def run(seed, populations, losses, exposure, phase=6):
    rows = []
    for year, (alive, starved, ticks) in enumerate(zip(populations, losses, exposure), 1):
        thinking = dict(exposure_ticks=ticks, decisions=ticks, eat_available=0, eat_skipped=0,
                        food_trips=0, trip_gain=0, loop_turns=0)
        rows.append(dict(year=year, alive_now=alive, starved_child=0, starved_adult=starved,
                         births=0, came_of_age=0, old_age=0, famished=0, famished_with_food=0,
                         thinking=thinking))
    return dict(seed=seed, brain_phase=phase, ticks_per_year=100, year_log=rows)


class ComparisonTests(unittest.TestCase):
    def test_interactive_report_tracks_the_matched_year(self):
        a = {1: run(1, [1, 0], [1, 1], [190, 75])}
        b = {1: run(1, [2, 1, 1], [0, 1, 0], [200, 150, 100], 8)}
        history = list(timeline(a, b, 3, None))
        self.assertEqual(history[0]["pairs"], [[1, 1, 2, 1, 0]])
        self.assertEqual(history[2]["pairs"], [[1, 0, 1, 2, 1]])
        self.assertEqual(history[2]["baseline"], compare(a, b, 3)["baseline"])
        html = report(history)
        self.assertNotIn("__HISTORY__", html)
        self.assertIn('type="range"', html)
        self.assertIn('"pairs":[[1,0,1,2,1]]', html)
        self.assertNotIn('src="http', html)

    def test_exact_horizon_and_early_extinction(self):
        old = {1: run(1, [0], [1], [50]), 2: run(2, [2, 1, 0], [0, 1, 1], [200, 150, 25])}
        new = {1: run(1, [1, 1], [0, 0], [100, 100], 7), 2: run(2, [2, 2], [0, 0], [200, 200], 7)}
        result = compare(old, new, 2)
        a = result["baseline"]
        self.assertEqual(a["person_years"], 4)
        self.assertEqual(a["starved"], 2)
        self.assertEqual(a["starvation_per_1000"], 500)
        self.assertEqual(a["alive"], 1)
        self.assertEqual(a["extinct"], 1)
        self.assertIsNone(a["skipped_share"])
        self.assertEqual(result["candidate"]["alive"], 3)
        self.assertEqual(result["candidate"]["starvation_per_1000"], 0)
        json.dumps(result, allow_nan=False)

    def test_no_silent_exclusions(self):
        a = {1: run(1, [1], [0], [100])}
        b = {**a, 2: run(2, [1], [0], [100])}
        with self.assertRaisesRegex(ValueError, "Seed sets"):
            compare(a, b, 1)
        self.assertEqual(compare(a, b, 1, [1])["seeds"], [1])
        with self.assertRaisesRegex(ValueError, "still alive"):
            compare(a, a, 2)
        with self.assertRaisesRegex(ValueError, "distinct seeds"):
            compare(a, a, 1, [1, 1])
        with self.assertRaisesRegex(ValueError, "both groups"):
            compare(a, b, 1, [2])
        with self.assertRaisesRegex(ValueError, "Mixed brain phases"):
            compare(b, {**b, 1: dict(b[1], brain_phase=7)}, 1)
        with self.assertRaisesRegex(ValueError, "different numbers"):
            compare(a, {1: dict(a[1], ticks_per_year=365)}, 1)

    def test_empty_and_duplicate_folders(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)
            with self.assertRaisesRegex(ValueError, "No run_seed"):
                read_runs([path])
            fixture = run(10, [2], [0], [200])
            (path / "run_seed10.json").write_text(json.dumps(fixture), encoding="utf-8")
            self.assertEqual(read_runs([path]), {10: fixture})
            with self.assertRaisesRegex(ValueError, "Duplicate seed"):
                read_runs([path, path])


if __name__ == "__main__":
    unittest.main(verbosity=2)
